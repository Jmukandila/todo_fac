import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Configuration de base pour ECE Project Hub."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "ece_project_hub_secret_key_2026_paris")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 7200  # 2 heures
    ACTIVATION_CODE_TTL_MINUTES = 10
    ACTIVATION_CODE_MAX_ATTEMPTS = 5
    ACTIVATION_RESEND_COOLDOWN_SECONDS = 60
    PASSWORD_RESET_TOKEN_TTL_MINUTES = 30
    PASSWORD_RESET_RESEND_COOLDOWN_SECONDS = 60
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024

    # Domaines autorisés (si activé, seuls ces emails peuvent s'inscrire)
    # Par défaut à False pour permettre le test libre, activable via RESTRICT_EMAIL_DOMAIN=True
    RESTRICT_EMAIL_DOMAIN = os.environ.get("RESTRICT_EMAIL_DOMAIN", "false").lower() in ("true", "1", "yes")
    ALLOWED_EMAIL_DOMAINS = ["edu.ece.fr", "ece.fr", "omneseducation.com"]

    # Base de données (PostgreSQL si DATABASE_URL est fournie, sinon SQLite local)
    db_url = os.environ.get("DATABASE_URL")
    if db_url and db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = db_url or "sqlite:///todo_fac.db"

    # Application branding
    APP_NAME = "ECE Project Hub"
    CAMPUS_NAME = "ECE Paris &bull; École d'Ingénieurs"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = True  # Activé en HTTPS
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = True


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
