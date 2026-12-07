import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from flask import g
from app import create_app
from app.models import db, Etape, Invitation, Notification, Projet, Tache, User, VersionRendu
from config import Config, config_by_name


class WorkflowTestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProjectWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        WorkflowTestConfig.PROJECT_UPLOAD_FOLDER = self.uploads.name
        config_by_name["workflow_test"] = WorkflowTestConfig
        self.app = create_app("workflow_test")
        self.assertEqual(self.app.config["SQLALCHEMY_DATABASE_URI"], "sqlite:///:memory:")
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()

        self.owner = self._user("owner@example.edu")
        self.member = self._user("member@example.edu")
        self.tutor = self._user("tutor@example.edu")
        self.outsider = self._user("outsider@example.edu")
        self.project = Projet(titre="Projet mobilité", admin_id=self.owner.id)
        db.session.add(self.project)
        db.session.flush()
        db.session.add_all([
            Invitation(projet_id=self.project.id, user_id=self.member.id, statut="accepte", role="membre"),
            Invitation(projet_id=self.project.id, user_id=self.tutor.id, statut="accepte", role="tuteur"),
        ])
        self.stage = Etape(projet_id=self.project.id, titre="Analyse du besoin")
        db.session.add(self.stage)
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()
        self.uploads.cleanup()

    @staticmethod
    def _user(email):
        user = User(nom=email.split("@")[0], email=email)
        user.set_password("test-password")
        db.session.add(user)
        db.session.flush()
        return user

    def _login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
            session["_fresh"] = True
        g.pop("_login_user", None)

    def test_member_submission_review_and_new_version(self):
        next_stage = Etape(
            projet_id=self.project.id,
            titre="Prototype",
            ordre=2,
        )
        db.session.add(next_stage)
        db.session.commit()

        self._login(self.member)
        blocked = self.client.post(
            f"/etape/{next_stage.id}/rendu",
            data={"action": "soumettre", "reponse": "prototype"},
        )
        self.assertEqual(blocked.status_code, 302)
        self.assertEqual(VersionRendu.query.count(), 0)

        response = self.client.post(
            f"/etape/{self.stage.id}/rendu",
            data={"action": "soumettre", "reponse": "Notre analyse initiale"},
        )
        self.assertEqual(response.status_code, 302)
        first = VersionRendu.query.one()
        self.assertEqual(first.statut, "soumis")
        self.assertEqual(first.numero, 1)

        self._login(self.tutor)
        dashboard = self.client.get("/tuteur")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Projet mobilit", dashboard.data)
        review = self.client.post(
            f"/rendu/{first.id}/relecture",
            data={"decision": "correction", "commentaire": "Justifiez le choix technique."},
        )
        self.assertEqual(review.status_code, 302)
        db.session.refresh(first)
        self.assertEqual(first.statut, "correction")
        self.assertEqual(first.commentaire_tuteur, "Justifiez le choix technique.")

        self._login(self.member)
        self.client.post(
            f"/etape/{self.stage.id}/rendu",
            data={"action": "soumettre", "reponse": "Analyse corrigée"},
        )
        versions = VersionRendu.query.order_by(VersionRendu.numero).all()
        first_stage_versions = [
            version for version in versions if version.etape_id == self.stage.id
        ]
        self.assertEqual([version.numero for version in first_stage_versions], [1, 2])
        self.assertEqual(first_stage_versions[1].statut, "soumis")

        self._login(self.tutor)
        self.client.post(
            f"/rendu/{first_stage_versions[1].id}/relecture",
            data={"decision": "valider", "commentaire": "Analyse validée."},
        )
        self._login(self.member)
        unlocked = self.client.post(
            f"/etape/{next_stage.id}/rendu",
            data={"action": "soumettre", "reponse": "Prototype soumis"},
        )
        self.assertEqual(unlocked.status_code, 302)
        self.assertEqual(
            VersionRendu.query.filter_by(etape_id=next_stage.id).one().statut,
            "soumis",
        )

        detail = self.client.get(f"/devoir/{self.project.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Justifiez le choix technique.", detail.data)
        self.assertIn(b"Analyse corrig", detail.data)

    def test_tutor_cannot_submit_and_outsider_cannot_read_project(self):
        self._login(self.tutor)
        forbidden_submission = self.client.post(
            f"/etape/{self.stage.id}/rendu",
            data={"action": "soumettre", "reponse": "not allowed"},
        )
        self.assertEqual(forbidden_submission.status_code, 403)

        self._login(self.outsider)
        self.assertEqual(self.client.get(f"/devoir/{self.project.id}").status_code, 403)

    def test_brief_upload_and_stage_creation_on_project_setup(self):
        self._login(self.owner)
        response = self.client.post(
            "/creer-devoir",
            data={
                "titre": "Conception mobilité",
                "description": "Objectif du projet",
                "etape_titre": ["Analyse du besoin", "Prototype"],
                "etape_consigne": ["Question 1", "Prototype cliquable"],
                "etape_date": ["2030-01-15", "2030-02-15"],
                "brief": (io.BytesIO(b"%PDF-1.4\nSujet"), "Sujet.pdf"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        project = Projet.query.filter_by(titre="Conception mobilité").one()
        self.assertEqual(project.brief_filename, "Sujet.pdf")
        self.assertEqual(len(project.etapes), 2)
        stored_path = os.path.join(self.uploads.name, project.brief_storage_name)
        self.assertTrue(os.path.isfile(stored_path))

        detail = self.client.get(f"/devoir/{project.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Sujet.pdf", detail.data)
        brief_response = self.client.get(f"/fichier-projet/{project.brief_storage_name}")
        self.assertEqual(brief_response.status_code, 200)
        self.assertEqual(brief_response.mimetype, "application/pdf")
        brief_response.close()

    def test_brief_download_is_scoped_to_project_access(self):
        self.project.brief_filename = "Sujet.pdf"
        self.project.brief_storage_name = "brief-file-id"
        db.session.commit()
        with open(os.path.join(self.uploads.name, "brief-file-id"), "wb") as file:
            file.write(b"%PDF-1.4\nSujet")

        self._login(self.outsider)
        response = self.client.get("/fichier-projet/brief-file-id")
        self.assertEqual(response.status_code, 403)

    def test_replacing_brief_with_external_link_removes_old_upload(self):
        self.project.brief_filename = "Sujet.pdf"
        self.project.brief_storage_name = "old-brief"
        old_path = os.path.join(self.uploads.name, "old-brief")
        with open(old_path, "wb") as file:
            file.write(b"%PDF-1.4\nSujet")
        db.session.commit()

        self._login(self.owner)
        response = self.client.post(
            f"/devoir/{self.project.id}/modifier",
            data={
                "titre": self.project.titre,
                "brief_url": "https://example.edu/new-subject",
            },
        )
        self.assertEqual(response.status_code, 302)
        db.session.refresh(self.project)
        self.assertEqual(self.project.brief_url, "https://example.edu/new-subject")
        self.assertIsNone(self.project.brief_storage_name)
        self.assertFalse(os.path.exists(old_path))

    def test_invalid_pdf_is_rejected_and_overdue_stage_is_visible(self):
        self._login(self.owner)
        response = self.client.post(
            "/creer-devoir",
            data={
                "titre": "Projet avec PDF invalide",
                "brief": (io.BytesIO(b"not a PDF"), "Sujet.pdf"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Projet avec PDF invalide", [p.titre for p in Projet.query.all()])
        self.assertIn("PDF valide", response.get_data(as_text=True))

        self.stage.date_echeance = date.today() - timedelta(days=1)
        db.session.commit()
        self.assertTrue(self.stage.en_retard)

    def test_project_form_preserves_values_and_stages_are_optional(self):
        self._login(self.owner)
        invalid = self.client.post(
            "/creer-devoir",
            data={
                "titre": "Projet conservé",
                "description": "Description intacte",
                "brief_url": "https://example.edu/sujet",
                "date_rendu": "date-invalide",
                "etape_titre": ["Étape conservée"],
                "etape_consigne": ["Consigne conservée"],
                "etape_date": [""],
            },
        )
        self.assertEqual(invalid.status_code, 200)
        html = invalid.get_data(as_text=True)
        for value in ("Projet conservé", "Description intacte", "https://example.edu/sujet", "Étape conservée", "Consigne conservée"):
            self.assertIn(value, html)

        valid = self.client.post(
            "/creer-devoir",
            data={
                "titre": "Projet sans étape",
                "brief_url": "https://example.edu/sujet",
            },
        )
        self.assertEqual(valid.status_code, 302)
        project = Projet.query.filter_by(titre="Projet sans étape").one()
        self.assertEqual(project.brief_url, "https://example.edu/sujet")
        self.assertEqual(project.etapes, [])

    def test_invalid_task_form_preserves_values_and_stays_open(self):
        self._login(self.owner)
        response = self.client.post(
            f"/devoir/{self.project.id}/ajouter_tache",
            data={
                "titre": "Tâche à conserver",
                "description": "Description intacte",
                "assigne_a_id": str(self.member.id),
                "priorite": "haute",
                "date_echeance": "date-invalide",
            },
        )
        self.assertEqual(response.status_code, 302)
        g.pop("_login_user", None)
        detail = self.client.get(response.location)
        self.assertEqual(detail.status_code, 200)
        html = detail.get_data(as_text=True)
        self.assertIn('id="task-modal" class="fixed', html)
        for value in ("Tâche à conserver", "Description intacte", "date-invalide"):
            self.assertIn(value, html)
        self.assertIn(f'value="{self.member.id}" selected', html)

    @patch("app.routes.auth.send_activation_email", return_value=True)
    @patch("app.routes.tasks.send_task_assignment_email", return_value=True)
    @patch("app.routes.tasks.send_task_assignment_update_email", return_value=True)
    def test_new_assignee_registers_accepts_and_notifies_project_owner(
        self, send_update, send_assignment, send_activation
    ):
        self._login(self.owner)
        created = self.client.post(
            f"/devoir/{self.project.id}/ajouter_tache",
            data={
                "titre": "Réaliser le prototype",
                "description": "Créer un prototype cliquable.",
                "assigne_email": "new.member@example.edu",
            },
        )
        self.assertEqual(created.status_code, 302)
        task = Tache.query.filter_by(titre="Réaliser le prototype").one()
        assignee = User.query.filter_by(email="new.member@example.edu").one()
        self.assertIsNone(assignee.password_hash)
        self.assertEqual(task.statut_affectation, "en_attente")
        self.assertEqual(Notification.query.filter_by(user_id=assignee.id).count(), 1)
        send_assignment.assert_called_once()

        invite_url = send_assignment.call_args.args[-1]
        invite_path = urlparse(invite_url).path
        member_client = self.app.test_client()
        g.pop("_login_user", None)
        register_page = member_client.get(invite_url)
        self.assertEqual(
            register_page.status_code,
            302,
            f"{register_page.location!r}: {register_page.get_data(as_text=True)!r}",
        )
        self.assertIn("/register?", register_page.location)
        register_query = parse_qs(urlparse(register_page.location).query)
        self.assertEqual(register_query["email"], ["new.member@example.edu"])
        self.assertEqual(register_query["next"], [invite_path])

        g.pop("_login_user", None)
        register_response = member_client.post(
            "/register",
            data={
                "nom": "Nouveau membre",
                "email": "new.member@example.edu",
                "password": "test-password",
                "confirm_password": "test-password",
                "next": invite_path,
            },
        )
        self.assertEqual(register_response.status_code, 302)
        self.assertIn("/activate?", register_response.location)
        code = send_activation.call_args.kwargs["code"]
        g.pop("_login_user", None)
        activated = member_client.post(
            "/activate",
            data={
                "email": "new.member@example.edu",
                "code": code,
                "next": invite_path,
            },
        )
        self.assertEqual(activated.status_code, 302)
        self.assertEqual(urlparse(activated.location).path, invite_path)
        g.pop("_login_user", None)
        self.assertEqual(member_client.get(invite_url).status_code, 200)

        g.pop("_login_user", None)
        decision = member_client.post(
            f"/tache/{task.id}/repondre",
            data={"decision": "accepte"},
        )
        self.assertEqual(decision.status_code, 302)
        db.session.refresh(task)
        self.assertEqual(task.statut_affectation, "accepte")
        self.assertEqual(
            Invitation.query.filter_by(
                projet_id=self.project.id, user_id=assignee.id
            ).one().statut,
            "accepte",
        )
        self.assertEqual(Notification.query.filter_by(user_id=self.owner.id).count(), 1)
        send_update.assert_called_once()
        self.assertEqual(send_update.call_args.args[2], "Nouveau membre")
        self.assertEqual(send_update.call_args.args[-1], "accepte")

        assignment_notification = Notification.query.filter_by(user_id=assignee.id).one()
        g.pop("_login_user", None)
        notification_page = member_client.get("/notifications")
        self.assertEqual(notification_page.status_code, 200)
        self.assertIn(b"R\xc3\xa9aliser le prototype", notification_page.data)
        g.pop("_login_user", None)
        opened = member_client.get(
            f"/notifications/{assignment_notification.id}/ouvrir"
        )
        self.assertEqual(opened.status_code, 302)
        db.session.refresh(assignment_notification)
        self.assertIsNotNone(assignment_notification.date_lue)

    def test_login_rejects_external_next_url(self):
        response = self.client.post(
            "/login?next=https://outside.example/",
            data={"email": self.owner.email, "password": "test-password"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlparse(response.location).path, "/")


    def test_collaborator_list_excludes_other_teams(self):
        other_owner = self._user("other-owner@example.edu")
        external = self._user("unrelated-person@example.edu")
        other_project = Projet(titre="Autre équipe", admin_id=other_owner.id)
        db.session.add(other_project)
        db.session.flush()
        db.session.add(Invitation(
            projet_id=other_project.id,
            user_id=external.id,
            statut="en_attente",
            role="membre",
        ))
        db.session.commit()

        self._login(self.owner)
        owner_page = self.client.get("/collaborateurs")
        self.assertEqual(owner_page.status_code, 200)
        self.assertNotIn(b"unrelated-person", owner_page.data)

        self._login(self.member)
        member_page = self.client.get("/collaborateurs")
        self.assertEqual(member_page.status_code, 200)
        self.assertNotIn(b"unrelated-person", member_page.data)
        self.assertIn(b"owner@example.edu", member_page.data)


if __name__ == "__main__":
    unittest.main()
