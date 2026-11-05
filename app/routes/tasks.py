from datetime import datetime
from flask import Blueprint, flash, redirect, request, url_for, abort
from flask_login import login_required, current_user
from app.models import db, Tache
from app.routes.helpers import verifier_acces_projet, enregistrer_activite

tasks_bp = Blueprint("tasks", __name__)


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

    if not titre:
        flash("Le titre de la tâche est obligatoire.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet_id))

    date_echeance = None
    if date_str:
        try:
            date_echeance = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            date_echeance = None

    # Vérification que l'assigné est bien membre actif du projet
    if assigne_a_id:
        membres_ids = [m.id for m in projet.membres_actifs()]
        if assigne_a_id not in membres_ids:
            assigne_a_id = None

    nouvelle_tache = Tache(
        projet_id=projet.id,
        titre=titre,
        description=description,
        priorite=priorite if priorite in ["basse", "moyenne", "haute"] else "moyenne",
        date_echeance=date_echeance,
        createur_id=current_user.id,
        assigne_a_id=assigne_a_id,
        statut="a_faire",
    )
    db.session.add(nouvelle_tache)
    db.session.commit()

    enregistrer_activite(projet.id, current_user.id, f"Ajout de la tâche '{titre}'")
    flash(f"Tâche '{titre}' ajoutée avec succès au projet !", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet_id))


@tasks_bp.route("/tache/<int:tache_id>/changer_statut", methods=["POST"])
@login_required
def changer_statut_tache(tache_id):
    tache = db.session.get(Tache, tache_id)
    if not tache:
        abort(404)

    projet, is_admin, role = verifier_acces_projet(tache.projet_id, current_user.id)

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

    assigne_a_id = request.form.get("assigne_a_id", type=int)
    if assigne_a_id:
        membres_ids = [m.id for m in projet.membres_actifs()]
        if assigne_a_id in membres_ids:
            tache.assigne_a_id = assigne_a_id
        else:
            tache.assigne_a_id = None
    else:
        tache.assigne_a_id = None

    db.session.commit()
    assigne_nom = tache.assigne_a.nom if tache.assigne_a else "Non assignée"
    enregistrer_activite(tache.projet_id, current_user.id, f"Tâche '{tache.titre}' assignée à {assigne_nom}")
    flash(f"Affectation de la tâche '{tache.titre}' mise à jour !", "success")
    return redirect(request.referrer or url_for("projects.detail_projet", projet_id=tache.projet_id))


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
