import os
from datetime import datetime, timezone
from flask import Flask, redirect, url_for
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFProtect

from config import config_by_name
from app.models import db, User, Invitation, Notification, safe_migrate_schema

login_manager = LoginManager()
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(config_by_name.get(config_name, config_by_name["default"]))
    app.config["PROJECT_UPLOAD_FOLDER"] = os.environ.get(
        "PROJECT_UPLOAD_FOLDER",
        app.config.get("PROJECT_UPLOAD_FOLDER")
        or os.path.join(app.instance_path, "project_uploads"),
    )

    # Initialisation des extensions
    db.init_app(app)
    csrf.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Veuillez vous connecter pour accéder à cette page."
    login_manager.login_message_category = "warning"

    # Enregistrement des Blueprints
    from app.routes.auth import auth_bp
    from app.routes.projects import projects_bp
    from app.routes.tasks import tasks_bp
    from app.routes.collaborators import collaborators_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(collaborators_bp)

    # Initialisation et migration douce de la base de données
    with app.app_context():
        db.create_all()
        safe_migrate_schema(db.engine)

    # Context processors pour les templates Jinja2
    @app.context_processor
    def inject_globals():
        pending_count = 0
        unread_notifications_count = 0
        if current_user.is_authenticated:
            pending_count = Invitation.query.filter_by(
                user_id=current_user.id, statut="en_attente"
            ).count()
            unread_notifications_count = Notification.query.filter_by(
                user_id=current_user.id, date_lue=None
            ).count()

        return {
            "pending_invitations_count": pending_count,
            "unread_notifications_count": unread_notifications_count,
            "APP_NAME": app.config.get("APP_NAME", "ECE Project Hub"),
            "CAMPUS_NAME": app.config.get("CAMPUS_NAME", "ECE Paris &bull; École d'Ingénieurs"),
            "current_year": datetime.now(timezone.utc).year,
        }

    # Gestionnaire d'alias pour url_for afin de supporter les templates sans préfixe
    compat_map = {
        "index": "projects.index",
        "login": "auth.login",
        "logout": "auth.logout",
        "register": "auth.register",
        "creer_devoir": "projects.creer_devoir",
        "creer_projet": "projects.creer_projet",
        "mes_devoirs": "projects.mes_devoirs",
        "devoirs_partages": "projects.devoirs_partages",
        "collaborateurs": "collaborators.collaborateurs",
        "detail_projet": "projects.detail_projet",
        "ajouter_tache": "tasks.ajouter_tache",
        "changer_statut_tache": "tasks.changer_statut_tache",
        "assigner_tache": "tasks.assigner_tache",
        "supprimer_tache": "tasks.supprimer_tache",
        "inviter_collaborateur": "collaborators.inviter_collaborateur",
        "inviter_collaborateur_generique": "collaborators.inviter_collaborateur_generique",
        "relancer_invitation": "collaborators.relancer_invitation",
        "supprimer_collaborateur": "collaborators.supprimer_collaborateur",
        "accepter_invitation": "collaborators.accepter_invitation",
        "refuser_invitation": "collaborators.refuser_invitation",
        "quitter_projet": "collaborators.quitter_projet",
        "supprimer_projet": "projects.supprimer_projet",
    }

    def url_build_error_handler(error, endpoint, values):
        if endpoint in compat_map:
            return url_for(compat_map[endpoint], **values)
        raise error

    app.url_build_error_handlers.append(url_build_error_handler)

    return app
