from datetime import datetime, timezone
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for, abort
from flask_login import login_required, current_user
from email_validator import EmailNotValidError, validate_email
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from app.models import db, Invitation, Notification, Tache, User
from app.routes.helpers import verifier_acces_projet, enregistrer_activite
from services.posta import (
    send_task_assignment_email,
    send_task_assignment_update_email,
)

tasks_bp = Blueprint("tasks", __name__)


def _task_form_error(projet_id, message):
    flash(message, "error")
    session["task_form_data"] = {
        "projet_id": projet_id,
        "values": request.form.to_dict(),
    }
    return redirect(url_for("projects.detail_projet", projet_id=projet_id))


def _task_invitation_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="ece-task-assignment")


def _task_invitation_url(tache):
    token = _task_invitation_serializer().dumps({
        "task_id": tache.id,
        "user_id": tache.assigne_a_id,
    })
    return url_for("tasks.invitation_tache", token=token, _external=True)


def _record_notification(user, tache, message):
    db.session.add(Notification(user_id=user.id, task_id=tache.id, message=message))


def _notify_task_assignment(tache):
    if not tache.assigne_a or tache.assigne_a_id == current_user.id:
        return
    message = f"Une tâche vous a été attribuée : « {tache.titre} » ({tache.projet.titre})."
    _record_notification(tache.assigne_a, tache, message)
    if not send_task_assignment_email(
        tache.assigne_a.email,
        tache.assigne_a.nom,
        tache.titre,
        tache.projet.titre,
        _task_invitation_url(tache),
    ):
        current_app.logger.error("Task assignment email could not be sent for task %s", tache.id)
        flash("La tâche est créée, mais l’e-mail de notification n’a pas pu être envoyé.", "warning")


def _notify_task_decision(tache, decision):
    recipients = {tache.createur.id: tache.createur, tache.projet.admin.id: tache.projet.admin}
    actor = current_user.nom
    label = "acceptée" if decision == "accepte" else "déclinée"
    for recipient in recipients.values():
        if recipient.id == current_user.id:
            continue
        _record_notification(
            recipient,
            tache,
            f"{actor} a {label} la tâche « {tache.titre} » ({tache.projet.titre}).",
        )
        if not send_task_assignment_update_email(
            recipient.email,
            recipient.nom,
            actor,
            tache.titre,
            tache.projet.titre,
            decision,
        ):
            current_app.logger.error(
                "Task decision email could not be sent for task %s to user %s",
                tache.id,
                recipient.id,
            )


@tasks_bp.route("/devoir/<int:projet_id>/ajouter_tache", methods=["POST"])
@login_required
def ajouter_tache(projet_id):
    projet, is_admin, role = verifier_acces_projet(projet_id, current_user.id)

    # Les tuteurs en simple supervision ne peuvent pas ajouter de tâches directement
    if role == "tuteur":
        flash("Les tuteurs sont en mode consultation et évaluation.", "warning")
        return redirect(url_for("projects.detail_projet", projet_id=projet_id))

    titre = request.form.get("titre", "").strip()
    description = request.form.get("description", "").strip()
    priorite = request.form.get("priorite", "moyenne").strip().lower()
    assigne_a_id = request.form.get("assigne_a_id", type=int)
    date_str = request.form.get("date_echeance", "").strip()
    assigne_email = request.form.get("assigne_email", "").strip().lower()

    if not titre:
        return _task_form_error(projet_id, "Le titre de la tâche est obligatoire.")

    date_echeance = None
    if date_str:
        try:
            date_echeance = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return _task_form_error(projet_id, "La date limite de la tâche est invalide.")

    assigne_a = None
    nouvelle_invitation = None
    if assigne_email:
        try:
            assigne_email = validate_email(assigne_email, check_deliverability=False).normalized
        except EmailNotValidError:
            return _task_form_error(projet_id, "L’adresse e-mail du destinataire n’est pas valide.")
        assigne_a = User.query.filter_by(email=assigne_email).first()
        if not assigne_a:
            assigne_a = User(
                nom=assigne_email.split("@")[0],
                email=assigne_email,
                email_verified=False,
            )
            db.session.add(assigne_a)
            db.session.flush()
        if assigne_a.id == projet.admin_id:
            nouvelle_invitation = None
        else:
            nouvelle_invitation = Invitation.query.filter_by(
                projet_id=projet.id, user_id=assigne_a.id
            ).first()
            if nouvelle_invitation and nouvelle_invitation.role == "tuteur":
                return _task_form_error(projet_id, "Un tuteur ne peut pas recevoir une tâche d’équipe.")
            if nouvelle_invitation is None:
                nouvelle_invitation = Invitation(
                    projet_id=projet.id,
                    user_id=assigne_a.id,
                    role="membre",
                    statut="en_attente",
                )
                db.session.add(nouvelle_invitation)
            elif nouvelle_invitation.statut == "refuse":
                nouvelle_invitation.statut = "en_attente"
    elif assigne_a_id:
        membres = {m.id: m for m in projet.membres_actifs()}
        assigne_a = membres.get(assigne_a_id)
        if assigne_a is None:
            return _task_form_error(projet_id, "Le destinataire doit faire partie de ce projet.")

    nouvelle_tache = Tache(
        projet_id=projet.id,
        titre=titre,
        description=description,
        priorite=priorite if priorite in ["basse", "moyenne", "haute"] else "moyenne",
        date_echeance=date_echeance,
        createur_id=current_user.id,
        assigne_a=assigne_a,
        statut_affectation=(
            "accepte" if not assigne_a or assigne_a.id == current_user.id else "en_attente"
        ),
        statut="a_faire",
    )
    db.session.add(nouvelle_tache)
    if assigne_a and assigne_a.id != current_user.id:
        _record_notification(
            assigne_a,
            nouvelle_tache,
            f"Une tâche vous a été attribuée : « {titre} » ({projet.titre}).",
        )
    db.session.commit()

    enregistrer_activite(projet.id, current_user.id, f"Ajout de la tâche '{titre}'")
    if assigne_a and assigne_a.id != current_user.id:
        if not send_task_assignment_email(
            assigne_a.email,
            assigne_a.nom,
            nouvelle_tache.titre,
            projet.titre,
            _task_invitation_url(nouvelle_tache),
        ):
            current_app.logger.error("Task assignment email could not be sent for task %s", nouvelle_tache.id)
            flash(f"Tâche créée et notification disponible dans l’application, mais l’e-mail n’a pas pu être envoyé.", "warning")
        else:
            flash(f"Tâche '{titre}' attribuée. Un e-mail a été envoyé à {assigne_a.email}.", "success")
    else:
        flash(f"Tâche '{titre}' ajoutée avec succès au projet !", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet_id))


@tasks_bp.route("/tache/<int:tache_id>/changer_statut", methods=["POST"])
@login_required
def changer_statut_tache(tache_id):
    tache = db.session.get(Tache, tache_id)
    if not tache:
        abort(404)

    projet, is_admin, role = verifier_acces_projet(tache.projet_id, current_user.id)

    if tache.statut_affectation == "en_attente":
        flash("Acceptez d’abord la tâche avant d’en modifier l’avancement.", "warning")
        return redirect(request.referrer or url_for("projects.detail_projet", projet_id=tache.projet_id))

    nouveau_statut = request.form.get("nouveau_statut", "").strip()
    if nouveau_statut in ["a_faire", "en_cours", "en_revue", "termine"]:
        tache.statut = nouveau_statut
        db.session.commit()

        labels = {
            "a_faire": "À faire",
            "en_cours": "En cours",
            "en_revue": "En revue",
            "termine": "Terminé",
        }
        label_text = labels.get(nouveau_statut, nouveau_statut)
        enregistrer_activite(tache.projet_id, current_user.id, f"Tâche '{tache.titre}' passée à '{label_text}'")
        flash(f"Statut de '{tache.titre}' mis à jour : {label_text}", "info")

    return redirect(request.referrer or url_for("projects.detail_projet", projet_id=tache.projet_id))


@tasks_bp.route("/tache/<int:tache_id>/assigner", methods=["POST"])
@login_required
def assigner_tache(tache_id):
    tache = db.session.get(Tache, tache_id)
    if not tache:
        abort(404)

    projet, is_admin, role = verifier_acces_projet(tache.projet_id, current_user.id)
    if not is_admin and role == "tuteur":
        abort(403)

    assigne_a_id = request.form.get("assigne_a_id", type=int)
    ancienne_assignee_id = tache.assigne_a_id
    if assigne_a_id:
        membres = {m.id: m for m in projet.membres_actifs()}
        nouvelle_assignee = membres.get(assigne_a_id)
        if nouvelle_assignee is None:
            flash("Le destinataire doit faire partie de ce projet.", "error")
            return redirect(request.referrer or url_for("projects.detail_projet", projet_id=tache.projet_id))
        tache.assigne_a = nouvelle_assignee
        if nouvelle_assignee.id != ancienne_assignee_id:
            tache.statut_affectation = (
                "accepte" if nouvelle_assignee.id == current_user.id else "en_attente"
            )
    else:
        tache.assigne_a = None
        tache.statut_affectation = "accepte"

    db.session.commit()
    assigne_nom = tache.assigne_a.nom if tache.assigne_a else "Non assignée"
    enregistrer_activite(tache.projet_id, current_user.id, f"Tâche '{tache.titre}' assignée à {assigne_nom}")
    if tache.assigne_a_id and tache.assigne_a_id != current_user.id and tache.assigne_a_id != ancienne_assignee_id:
        _notify_task_assignment(tache)
        db.session.commit()
        flash(f"Tâche attribuée à {assigne_nom}.", "success")
    else:
        flash(f"Affectation de la tâche '{tache.titre}' mise à jour !", "success")
    return redirect(request.referrer or url_for("projects.detail_projet", projet_id=tache.projet_id))


@tasks_bp.route("/tache-invitation/<token>")
def invitation_tache(token):
    try:
        payload = _task_invitation_serializer().loads(token, max_age=7 * 24 * 60 * 60)
    except (BadSignature, SignatureExpired):
        abort(404)
    tache = db.session.get(Tache, payload.get("task_id"))
    if not tache or tache.assigne_a_id != payload.get("user_id"):
        abort(404)
    assignee = tache.assigne_a
    if not assignee:
        abort(404)

    invitation_url = url_for("tasks.invitation_tache", token=token)
    if not assignee.password_hash:
        if current_user.is_authenticated and current_user.id != assignee.id:
            abort(403)
        if not current_user.is_authenticated:
            return redirect(url_for(
                "auth.register",
                email=assignee.email,
                next=invitation_url,
            ))
    elif not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=invitation_url))
    if current_user.is_authenticated and current_user.id != assignee.id:
        abort(403)

    return render_template("invitation_tache.html", tache=tache)


@tasks_bp.route("/notifications")
@login_required
def notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.date_creation.desc()
    ).all()
    return render_template("notifications.html", notifications=items)


@tasks_bp.route("/notifications/<int:notification_id>/ouvrir")
@login_required
def ouvrir_notification(notification_id):
    notification = db.session.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        abort(404)
    if notification.date_lue is None:
        notification.date_lue = datetime.now(timezone.utc)
        db.session.commit()

    tache = notification.task
    if not tache:
        return redirect(url_for("tasks.notifications"))
    if tache.assigne_a_id == current_user.id and tache.statut_affectation in {
        "en_attente", "refuse"
    }:
        return redirect(url_for(
            "tasks.invitation_tache",
            token=_task_invitation_serializer().dumps({
                "task_id": tache.id,
                "user_id": current_user.id,
            }),
        ))
    return redirect(url_for("projects.detail_projet", projet_id=tache.projet_id))


@tasks_bp.route("/tache/<int:tache_id>/repondre", methods=["POST"])
@login_required
def repondre_affectation(tache_id):
    tache = db.session.get(Tache, tache_id)
    if not tache:
        abort(404)
    if tache.assigne_a_id != current_user.id:
        abort(403)
    if tache.statut_affectation != "en_attente":
        flash("Vous avez déjà répondu à cette affectation.", "info")
        return redirect(url_for("projects.detail_projet", projet_id=tache.projet_id))

    decision = request.form.get("decision", "").strip()
    if decision not in {"accepte", "refuse"}:
        abort(400)
    invitation = Invitation.query.filter_by(
        projet_id=tache.projet_id, user_id=current_user.id, statut="en_attente"
    ).first()
    if decision == "accepte":
        tache.statut_affectation = "accepte"
        if invitation and invitation.role == "membre":
            invitation.statut = "accepte"
    else:
        tache.statut_affectation = "refuse"
        if invitation and invitation.role == "membre":
            invitation.statut = "refuse"

    db.session.commit()
    _notify_task_decision(tache, decision)
    db.session.commit()
    label = "acceptée" if decision == "accepte" else "déclinée"
    enregistrer_activite(tache.projet_id, current_user.id, f"Tâche « {tache.titre} » {label} par {current_user.nom}")
    flash(f"Vous avez {label} la tâche « {tache.titre} ».", "success")
    return redirect(url_for("projects.detail_projet", projet_id=tache.projet_id))


@tasks_bp.route("/tache/<int:tache_id>/supprimer", methods=["POST"])
@login_required
def supprimer_tache(tache_id):
    tache = db.session.get(Tache, tache_id)
    if not tache:
        abort(404)

    projet, is_admin, role = verifier_acces_projet(tache.projet_id, current_user.id)

    if not is_admin and tache.createur_id != current_user.id:
        abort(403)

    titre = tache.titre
    projet_id = tache.projet_id
    db.session.delete(tache)
    db.session.commit()

    enregistrer_activite(projet_id, current_user.id, f"Suppression de la tâche '{titre}'")
    flash(f"Tâche '{titre}' supprimée.", "info")
    return redirect(request.referrer or url_for("projects.detail_projet", projet_id=projet_id))
