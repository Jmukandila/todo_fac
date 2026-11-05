from flask import Blueprint, flash, redirect, render_template, request, url_for, abort
from flask_login import login_required, current_user
from app.models import db, User, Projet, Invitation
from app.routes.helpers import enregistrer_activite
from services.posta import send_invitation_email

collaborators_bp = Blueprint("collaborators", __name__)


@collaborators_bp.route("/collaborateurs")
@login_required
def collaborateurs():
    mes_projets = (
        Projet.query.filter_by(admin_id=current_user.id)
        .order_by(Projet.date_creation.desc())
        .all()
    )

    participations_acceptees = [
        inv for inv in current_user.participations if inv.statut == "accepte"
    ]

    collabs = {}

    for p in mes_projets:
        for invit in p.invitations:
            u = invit.user
            if u.id == current_user.id:
                continue
            if u.id not in collabs:
                collabs[u.id] = {
                    "user": u,
                    "projets": [],
                    "has_active": False,
                    "has_pending": False,
                }
            collabs[u.id]["projets"].append({
                "projet": p,
                "statut": invit.statut,
                "role": "admin",
                "invitation_id": invit.id,
            })
            if invit.statut == "accepte":
                collabs[u.id]["has_active"] = True
            elif invit.statut == "en_attente":
                collabs[u.id]["has_pending"] = True

    for part in participations_acceptees:
        proj = part.projet
        admin_u = proj.admin
        if admin_u.id != current_user.id:
            if admin_u.id not in collabs:
                collabs[admin_u.id] = {
                    "user": admin_u,
                    "projets": [],
                    "has_active": True,
                    "has_pending": False,
                }
            if not any(r["projet"].id == proj.id for r in collabs[admin_u.id]["projets"]):
                collabs[admin_u.id]["projets"].append({
                    "projet": proj,
                    "statut": "accepte",
                    "role": "admin_du_projet",
                    "invitation_id": None,
                })

        for other_invit in proj.invitations:
            ou = other_invit.user
            if ou.id != current_user.id:
                if ou.id not in collabs:
                    collabs[ou.id] = {
                        "user": ou,
                        "projets": [],
                        "has_active": other_invit.statut == "accepte",
                        "has_pending": other_invit.statut == "en_attente",
                    }
                if not any(r["projet"].id == proj.id for r in collabs[ou.id]["projets"]):
                    collabs[ou.id]["projets"].append({
                        "projet": proj,
                        "statut": other_invit.statut,
                        "role": "membre",
                        "invitation_id": other_invit.id,
                    })
                if other_invit.statut == "accepte":
                    collabs[ou.id]["has_active"] = True
                elif other_invit.statut == "en_attente":
                    collabs[ou.id]["has_pending"] = True

    collaborateurs_liste = list(collabs.values())
    collaborateurs_liste.sort(key=lambda x: x["user"].nom.lower())

    return render_template(
        "collaborateurs.html",
        collaborateurs_liste=collaborateurs_liste,
        mes_projets=mes_projets,
    )


@collaborators_bp.route("/inviter_collaborateur/<int:projet_id>", methods=["POST"])
@login_required
def inviter_collaborateur(projet_id):
    projet = db.session.get(Projet, projet_id)
    if not projet:
        abort(404)
    if projet.admin_id != current_user.id:
        abort(403)

    email = request.form.get("email", "").strip().lower()
    role = request.form.get("role", "membre").strip()

    if not email:
        flash("Veuillez renseigner une adresse email valide.", "error")
        return redirect(request.referrer or url_for("projects.mes_devoirs"))

    if email == current_user.email:
        flash("Vous ne pouvez pas vous inviter vous-même.", "warning")
        return redirect(request.referrer or url_for("projects.mes_devoirs"))

    user_cible = User.query.filter_by(email=email).first()
    if not user_cible:
        user_cible = User(nom=email.split("@")[0], email=email)
        db.session.add(user_cible)
        db.session.commit()

    invit = Invitation.query.filter_by(projet_id=projet.id, user_id=user_cible.id).first()
    if invit:
        flash(f"{user_cible.nom} est déjà invité(e) sur ce projet (statut : {invit.statut}).", "info")
    else:
        invit = Invitation(
            projet_id=projet.id,
            user_id=user_cible.id,
            role=role if role in ["membre", "tuteur"] else "membre",
            statut="en_attente"
        )
        db.session.add(invit)
        db.session.commit()

        enregistrer_activite(projet.id, current_user.id, f"Invitation envoyée à {user_cible.email} ({role})")

        email_ok = send_invitation_email(
            destinataire_email=user_cible.email,
            projet_titre=projet.titre,
            admin_nom=current_user.nom,
            invite_url=url_for("projects.devoirs_partages", _external=True),
            logo_url=url_for("static", filename="images/ece-paris-wordmark.png", _external=True),
        )
        if email_ok:
            flash(f"Invitation transmise avec succès à {user_cible.email} !", "success")
        else:
            flash(f"Invitation créée pour {user_cible.email}.", "info")

    return redirect(request.referrer or url_for("projects.mes_devoirs"))


@collaborators_bp.route("/inviter_collaborateur_generique", methods=["POST"])
@login_required
def inviter_collaborateur_generique():
    projet_id = request.form.get("projet_id", type=int)
    if not projet_id:
        flash("Veuillez sélectionner un projet.", "error")
        return redirect(url_for("collaborators.collaborateurs"))
    return inviter_collaborateur(projet_id)


@collaborators_bp.route("/relancer_invitation/<int:invit_id>", methods=["POST"])
@login_required
def relancer_invitation(invit_id):
    invit = db.session.get(Invitation, invit_id)
    if not invit:
        abort(404)
    if invit.projet.admin_id != current_user.id:
        abort(403)

    email_ok = send_invitation_email(
        destinataire_email=invit.user.email,
        projet_titre=invit.projet.titre,
        admin_nom=current_user.nom,
        invite_url=url_for("projects.devoirs_partages", _external=True),
        logo_url=url_for("static", filename="images/ece-paris-wordmark.png", _external=True),
    )
    if email_ok:
        flash(f"L'invitation pour {invit.user.email} a été relancée par e-mail.", "success")
    else:
        flash(f"Relance effectuée pour {invit.user.email}.", "info")
    return redirect(request.referrer or url_for("projects.mes_devoirs"))


@collaborators_bp.route("/supprimer_collaborateur/<int:invit_id>", methods=["POST"])
@login_required
def supprimer_collaborateur(invit_id):
    invit = db.session.get(Invitation, invit_id)
    if not invit:
        abort(404)
    if invit.projet.admin_id != current_user.id:
        abort(403)

    user_nom = invit.user.nom
    projet_id = invit.projet_id
    db.session.delete(invit)
    db.session.commit()

    enregistrer_activite(projet_id, current_user.id, f"{user_nom} a été retiré(e) du projet")
    flash(f"{user_nom} a été retiré(e) du projet.", "info")
    return redirect(request.referrer or url_for("projects.mes_devoirs"))


@collaborators_bp.route("/accepter_invitation/<int:invit_id>", methods=["POST"])
@login_required
def accepter_invitation(invit_id):
    invit = db.session.get(Invitation, invit_id)
    if not invit:
        abort(404)

    if invit.user_id != current_user.id:
        abort(403)

    invit.statut = "accepte"
    db.session.commit()

    enregistrer_activite(invit.projet_id, current_user.id, f"{current_user.nom} a rejoint le projet")
    flash(f"Vous avez rejoint le projet '{invit.projet.titre}' avec succès !", "success")
    return redirect(url_for("projects.detail_projet", projet_id=invit.projet_id))


@collaborators_bp.route("/refuser_invitation/<int:invit_id>", methods=["POST"])
@login_required
def refuser_invitation(invit_id):
    invit = db.session.get(Invitation, invit_id)
    if not invit:
        abort(404)

    if invit.user_id != current_user.id:
        abort(403)

    db.session.delete(invit)
    db.session.commit()
    flash(f"Invitation au projet '{invit.projet.titre}' déclinée.", "info")
    return redirect(url_for("projects.devoirs_partages"))


@collaborators_bp.route("/quitter_projet/<int:invit_id>", methods=["POST"])
@login_required
def quitter_projet(invit_id):
    invit = db.session.get(Invitation, invit_id)
    if not invit:
        abort(404)

    if invit.user_id != current_user.id:
        abort(403)

    projet_id = invit.projet_id
    projet_titre = invit.projet.titre
    db.session.delete(invit)
    db.session.commit()

    enregistrer_activite(projet_id, current_user.id, f"{current_user.nom} a quitté le projet")
    flash(f"Vous vous êtes retiré(e) du projet '{projet_titre}'.", "info")
    return redirect(url_for("projects.devoirs_partages"))
