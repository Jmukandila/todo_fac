from flask import abort
from app.models import db, Projet, Invitation, JournalActivite


def verifier_acces_projet(projet_id, user_id):
    """
    Vérifie l'accès au projet et retourne (projet, is_admin, role).
    Rôles possibles : 'admin', 'membre', 'tuteur'.
    """
    projet = db.session.get(Projet, projet_id)
    if not projet:
        abort(404)

    if projet.admin_id == user_id:
        return projet, True, "admin"

    invit = Invitation.query.filter_by(
        projet_id=projet_id, user_id=user_id, statut="accepte"
    ).first()
    if invit:
        return projet, False, getattr(invit, "role", "membre")

    abort(403)


def enregistrer_activite(projet_id, user_id, action):
    """Enregistre un événement dans le journal d'activité du projet."""
    try:
        activite = JournalActivite(
            projet_id=projet_id,
            user_id=user_id,
            action=action
        )
        db.session.add(activite)
        db.session.commit()
    except Exception:
        db.session.rollback()
