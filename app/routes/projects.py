from datetime import datetime
from flask import Blueprint, flash, redirect, render_template, request, url_for, abort, Response
from flask_login import login_required, current_user
from app.models import db, User, Projet, Invitation, Tache
from app.routes.helpers import verifier_acces_projet, enregistrer_activite
from services.posta import send_invitation_email
from services.calendar import generate_project_ical

projects_bp = Blueprint("projects", __name__)


@projects_bp.route("/")
def index():
    if not current_user.is_authenticated:
        return render_template("welcome.html")

    # Filtres optionnels
    filtre_promo = request.args.get("promo", "").strip()
    filtre_majeure = request.args.get("majeure", "").strip()

    query_admin = Projet.query.filter_by(admin_id=current_user.id)
    if filtre_promo:
        query_admin = query_admin.filter_by(promotion=filtre_promo)
    if filtre_majeure:
        query_admin = query_admin.filter_by(majeure=filtre_majeure)

    projets_administres = query_admin.order_by(Projet.date_creation.desc()).all()

    invitations_en_attente = [
        inv for inv in current_user.participations if inv.statut == "en_attente"
    ]

    participations_acceptees = [
        inv for inv in current_user.participations if inv.statut == "accepte"
    ]

    # Calcul des collaborateurs uniques
    collab_ids = set()
    for p in Projet.query.filter_by(admin_id=current_user.id).all():
        for inv in p.invitations:
            if inv.user_id != current_user.id:
                collab_ids.add(inv.user_id)
    for part in participations_acceptees:
        if part.projet.admin_id != current_user.id:
            collab_ids.add(part.projet.admin_id)
        for inv in part.projet.invitations:
            if inv.user_id != current_user.id:
                collab_ids.add(inv.user_id)

    total_collaborateurs = len(collab_ids)

    return render_template(
        "index.html",
        projets_administres=projets_administres,
        invitations_en_attente=invitations_en_attente,
        participations_acceptees=participations_acceptees,
        total_collaborateurs=total_collaborateurs,
        filtre_promo=filtre_promo,
        filtre_majeure=filtre_majeure,
    )


@projects_bp.route("/creer-devoir", methods=["GET", "POST"])
@login_required
def creer_devoir():
    if request.method == "POST":
        titre = request.form.get("titre", "").strip()
        description = request.form.get("description", "").strip()
        promotion = request.form.get("promotion", "").strip()
        majeure = request.form.get("majeure", "").strip()
        matiere = request.form.get("matiere", "").strip()
        depot_git = request.form.get("depot_git", "").strip()
        lien_drive = request.form.get("lien_drive", "").strip()
        date_rendu_str = request.form.get("date_rendu", "").strip()
        emails_invites = request.form.get("emails", "").strip()
        emails_tuteurs = request.form.get("tuteurs_emails", "").strip()

        if not titre:
            flash("Le titre du projet est obligatoire.", "error")
            return render_template("creer_devoir.html")

        date_rendu = None
        if date_rendu_str:
            try:
                date_rendu = datetime.strptime(date_rendu_str, "%Y-%m-%d").date()
            except ValueError:
                date_rendu = None

        nouveau_projet = Projet(
            titre=titre,
            description=description,
            promotion=promotion if promotion else None,
            majeure=majeure if majeure else None,
            matiere=matiere if matiere else None,
            depot_git=depot_git if depot_git else None,
            lien_drive=lien_drive if lien_drive else None,
            date_rendu=date_rendu,
            admin_id=current_user.id,
        )
        db.session.add(nouveau_projet)
        db.session.commit()

        enregistrer_activite(nouveau_projet.id, current_user.id, f"Création du projet '{titre}'")

        # Traitement des invitations camarades (membres)
        def inviter_emails(chaine_emails, role="membre"):
            count = 0
            if not chaine_emails:
                return count
            liste_emails = [e.strip().lower() for e in chaine_emails.split(",") if e.strip()]
            liste_emails = list(dict.fromkeys(liste_emails))

            for email in liste_emails:
                if email == current_user.email:
                    continue

                user_cible = User.query.filter_by(email=email).first()
                if not user_cible:
                    user_cible = User(nom=email.split("@")[0], email=email)
                    db.session.add(user_cible)
                    db.session.commit()

                invitation_existante = Invitation.query.filter_by(
                    projet_id=nouveau_projet.id, user_id=user_cible.id
                ).first()

                if not invitation_existante:
                    invit = Invitation(
                        projet_id=nouveau_projet.id,
                        user_id=user_cible.id,
                        role=role,
                        statut="en_attente",
                    )
                    db.session.add(invit)
                    count += 1
                    send_invitation_email(
                        destinataire_email=user_cible.email,
                        projet_titre=nouveau_projet.titre,
                        admin_nom=current_user.nom,
                        invite_url=url_for("projects.devoirs_partages", _external=True),
                        logo_url=url_for("static", filename="images/ece-paris-wordmark.png", _external=True),
                    )
            db.session.commit()
            return count

        invit_membres = inviter_emails(emails_invites, role="membre")
        invit_tuteurs = inviter_emails(emails_tuteurs, role="tuteur")

        msg = f"Projet '{titre}' créé avec succès !"
        if invit_membres + invit_tuteurs > 0:
            msg += f" {invit_membres + invit_tuteurs} invitation(s) envoyée(s)."
        flash(msg, "success")

        return redirect(url_for("projects.detail_projet", projet_id=nouveau_projet.id))

    return render_template("creer_devoir.html")


@projects_bp.route("/creer_projet", methods=["POST"])
@login_required
def creer_projet():
    """Alias rétro-compatible."""
    return creer_devoir()


@projects_bp.route("/mes-devoirs")
@login_required
def mes_devoirs():
    projets = (
        Projet.query.filter_by(admin_id=current_user.id)
        .order_by(Projet.date_creation.desc())
        .all()
    )
    return render_template("mes_devoirs.html", projets=projets)


@projects_bp.route("/devoirs-partages")
@login_required
def devoirs_partages():
    invitations_en_attente = [
        inv for inv in current_user.participations if inv.statut == "en_attente"
    ]
    participations_acceptees = [
        inv for inv in current_user.participations if inv.statut == "accepte"
    ]
    return render_template(
        "devoirs_partages.html",
        invitations_en_attente=invitations_en_attente,
        participations_acceptees=participations_acceptees,
    )


@projects_bp.route("/devoir/<int:projet_id>")
@login_required
def detail_projet(projet_id):
    projet, is_admin, role = verifier_acces_projet(projet_id, current_user.id)
    membres = projet.membres_actifs()

    # Statistiques et progression par membre
    stats_membres = []
    for m in membres:
        t_m = [t for t in projet.taches if t.assigne_a_id == m.id]
        done = len([t for t in t_m if t.statut == "termine"])
        in_progress = len([t for t in t_m if t.statut == "en_cours"])
        in_review = len([t for t in t_m if t.statut == "en_revue"])
        todo = len([t for t in t_m if t.statut == "a_faire"])
        stats_membres.append({
            "user": m,
            "total": len(t_m),
            "done": done,
            "in_progress": in_progress,
            "in_review": in_review,
            "todo": todo,
            "is_admin": m.id == projet.admin_id,
            "progression": int(round((done / len(t_m)) * 100)) if t_m else 0,
        })

    # Tâches non assignées
    taches_non_assignees = [t for t in projet.taches if t.assigne_a_id is None]

    # Découpage des tâches par statut pour le Kanban (4 colonnes)
    taches_a_faire = [t for t in projet.taches if t.statut == "a_faire"]
    taches_en_cours = [t for t in projet.taches if t.statut == "en_cours"]
    taches_en_revue = [t for t in projet.taches if t.statut == "en_revue"]
    taches_terminees = [t for t in projet.taches if t.statut == "termine"]

    return render_template(
        "detail_devoir.html",
        projet=projet,
        is_admin=is_admin,
        role=role,
        membres=membres,
        stats_membres=stats_membres,
        taches_non_assignees=taches_non_assignees,
        taches_a_faire=taches_a_faire,
        taches_en_cours=taches_en_cours,
        taches_en_revue=taches_en_revue,
        taches_terminees=taches_terminees,
    )


@projects_bp.route("/devoir/<int:projet_id>/modifier", methods=["POST"])
@login_required
def modifier_projet(projet_id):
    projet, is_admin, role = verifier_acces_projet(projet_id, current_user.id)
    if not is_admin:
        abort(403)

    titre = request.form.get("titre", "").strip()
    description = request.form.get("description", "").strip()
    promotion = request.form.get("promotion", "").strip()
    majeure = request.form.get("majeure", "").strip()
    matiere = request.form.get("matiere", "").strip()
    depot_git = request.form.get("depot_git", "").strip()
    lien_drive = request.form.get("lien_drive", "").strip()
    date_rendu_str = request.form.get("date_rendu", "").strip()

    if titre:
        projet.titre = titre
    projet.description = description
    projet.promotion = promotion if promotion else None
    projet.majeure = majeure if majeure else None
    projet.matiere = matiere if matiere else None
    projet.depot_git = depot_git if depot_git else None
    projet.lien_drive = lien_drive if lien_drive else None

    if date_rendu_str:
        try:
            projet.date_rendu = datetime.strptime(date_rendu_str, "%Y-%m-%d").date()
        except ValueError:
            pass

    db.session.commit()
    enregistrer_activite(projet.id, current_user.id, "Mise à jour des informations du projet")
    flash("Informations du projet mises à jour avec succès !", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet.id))


@projects_bp.route("/devoir/<int:projet_id>/export-ical")
@login_required
def export_ical(projet_id):
    """Télécharge le fichier iCalendar (.ics) pour synchroniser avec Outlook/Teams."""
    projet, _, _ = verifier_acces_projet(projet_id, current_user.id)
    ical_data = generate_project_ical(projet)

    filename = f"ece_projet_{projet.id}_{projet.titre.lower().replace(' ', '_')}.ics"
    return Response(
        ical_data,
        mimetype="text/calendar",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@projects_bp.route("/supprimer_projet/<int:projet_id>", methods=["POST"])
@login_required
def supprimer_projet(projet_id):
    projet = db.session.get(Projet, projet_id)
    if not projet:
        abort(404)

    if projet.admin_id != current_user.id:
        abort(403)

    titre = projet.titre
    db.session.delete(projet)
    db.session.commit()
    flash(f"Projet '{titre}' supprimé avec succès.", "success")
    return redirect(request.referrer or url_for("projects.mes_devoirs"))
