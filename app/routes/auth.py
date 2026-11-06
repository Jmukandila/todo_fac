import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, Invitation, JournalActivite, Projet, Tache, User
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from services.posta import send_activation_email, send_password_reset_email

auth_bp = Blueprint("auth", __name__)


def _activation_digest(user_id, code):
    secret = str(current_app.secret_key).encode("utf-8")
    payload = f"ece-email-activation:{user_id}:{code}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def _password_reset_digest(user_id, token):
    secret = str(current_app.secret_key).encode("utf-8")
    payload = f"ece-password-reset:{user_id}:{token}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _safe_local_next(candidate):
    if not candidate:
        return None
    parsed = urlsplit(candidate)
    if (
        "\\" in candidate
        or parsed.scheme
        or parsed.netloc
        or not parsed.path.startswith("/")
        or parsed.path.startswith("//")
    ):
        return None
    return candidate


def _issue_activation_code(user, next_url=None):
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    user.email_verified = False
    user.activation_code_hash = _activation_digest(user.id, code)
    user.activation_expires_at = now + timedelta(
        minutes=current_app.config["ACTIVATION_CODE_TTL_MINUTES"]
    )
    user.activation_attempts = 0
    user.activation_sent_at = now
    db.session.commit()

    activation_url = url_for("auth.activate", email=user.email, next=next_url, _external=True)
    logo_url = url_for("static", filename="images/ece-paris-wordmark.png", _external=True)
    return send_activation_email(
        destinataire_email=user.email,
        nom=user.nom,
        code=code,
        activation_url=activation_url,
        logo_url=logo_url,
        expiry_minutes=current_app.config["ACTIVATION_CODE_TTL_MINUTES"],
        debug=current_app.debug,
    )


def _activation_cooldown_remaining(user):
    if not user.activation_sent_at:
        return 0
    sent_at = _as_utc(user.activation_sent_at)
    elapsed = (datetime.now(timezone.utc) - sent_at).total_seconds()
    cooldown = current_app.config["ACTIVATION_RESEND_COOLDOWN_SECONDS"]
    return max(0, cooldown - elapsed)


def _password_reset_cooldown_remaining(user):
    if not user.password_reset_sent_at:
        return 0
    sent_at = _as_utc(user.password_reset_sent_at)
    elapsed = (datetime.now(timezone.utc) - sent_at).total_seconds()
    cooldown = current_app.config["PASSWORD_RESET_RESEND_COOLDOWN_SECONDS"]
    return max(0, cooldown - elapsed)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        next_url = _safe_local_next(request.values.get("next", ""))
        return redirect(next_url or url_for("projects.index"))

    if request.method == "POST":
        next_url = _safe_local_next(request.form.get("next", ""))
        nom = request.form.get("nom", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        promotion = request.form.get("promotion", "").strip()
        majeure = request.form.get("majeure", "").strip()
        role = request.form.get("role", "etudiant").strip()

        if not nom or not email or not password:
            flash("Tous les champs obligatoires doivent être renseignés.", "error")
            return render_template("register.html", nom=nom, email=email, next_url=next_url)

        # Validation du domaine si la politique stricte ECE est activée
        if current_app.config.get("RESTRICT_EMAIL_DOMAIN", False):
            allowed_domains = current_app.config.get("ALLOWED_EMAIL_DOMAINS", [])
            domain = email.split("@")[-1] if "@" in email else ""
            if domain not in allowed_domains:
                domains_str = ", ".join([f"@{d}" for d in allowed_domains])
                flash(f"Seules les adresses institutionnelles ({domains_str}) sont autorisées.", "error")
                return render_template("register.html", nom=nom, email=email, next_url=next_url)

        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", "error")
            return render_template("register.html", nom=nom, email=email, next_url=next_url)

        if len(password) < 6:
            flash("Le mot de passe doit contenir au moins 6 caractères.", "error")
            return render_template("register.html", nom=nom, email=email, next_url=next_url)

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            if existing_user.password_hash:
                if not existing_user.email_verified:
                    if _activation_cooldown_remaining(existing_user) > 0:
                        flash("Un code a déjà été envoyé. Vérifiez votre boîte e-mail.", "info")
                    elif not _issue_activation_code(existing_user, next_url=next_url):
                        flash("Le code n'a pas pu être envoyé. Vous pourrez le redemander dans quelques instants.", "error")
                    else:
                        flash("Un nouveau code d'activation vient de vous être envoyé.", "success")
                    return redirect(url_for("auth.activate", email=email, next=next_url))
                flash("Un compte existe déjà avec cette adresse e-mail. Veuillez vous connecter.", "error")
                return redirect(url_for("auth.login", next=next_url))
            else:
                existing_user.nom = nom
                existing_user.promotion = promotion or existing_user.promotion
                existing_user.majeure = majeure or existing_user.majeure
                existing_user.role = role if role in ["etudiant", "enseignant"] else "etudiant"
                existing_user.set_password(password)
                existing_user.email_verified = False
                db.session.commit()
                if not _issue_activation_code(existing_user, next_url=next_url):
                    flash("Votre compte est créé, mais le code n'a pas pu être envoyé. Vous pourrez le redemander.", "error")
                else:
                    flash("Votre compte est créé. Saisissez le code envoyé à votre adresse e-mail.", "success")
                return redirect(url_for("auth.activate", email=email, next=next_url))

        new_user = User(
            nom=nom,
            email=email,
            promotion=promotion if promotion else None,
            majeure=majeure if majeure else None,
            role=role if role in ["etudiant", "enseignant"] else "etudiant",
        )
        new_user.set_password(password)
        new_user.email_verified = False
        db.session.add(new_user)
        db.session.commit()

        if not _issue_activation_code(new_user, next_url=next_url):
            flash("Votre compte est créé, mais le code n'a pas pu être envoyé. Vous pourrez le redemander.", "error")
        else:
            flash("Un code d'activation vient d'être envoyé à votre adresse e-mail.", "success")
        return redirect(url_for("auth.activate", email=email, next=next_url))

    return render_template(
        "register.html",
        email=request.args.get("email", ""),
        next_url=_safe_local_next(request.args.get("next", "")),
    )


@auth_bp.route("/activate", methods=["GET", "POST"])
def activate():
    if current_user.is_authenticated:
        next_url = _safe_local_next(request.values.get("next", ""))
        return redirect(next_url or url_for("projects.index"))

    email = request.values.get("email", "").strip().lower()
    next_url = _safe_local_next(request.values.get("next", ""))
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        user = User.query.filter_by(email=email).first()

        if not user or not user.password_hash or user.email_verified:
            flash("Ce code ou cette adresse e-mail n'est pas valide.", "error")
            return render_template("activate.html", email=email, next_url=next_url), 400

        expires_at = user.activation_expires_at
        if (
            not expires_at
            or _as_utc(expires_at) <= datetime.now(timezone.utc)
            or not user.activation_code_hash
        ):
            flash("Ce code a expiré. Demandez-en un nouveau pour confirmer votre compte.", "error")
            return render_template("activate.html", email=email, code_expired=True, next_url=next_url)

        if user.activation_attempts >= current_app.config["ACTIVATION_CODE_MAX_ATTEMPTS"]:
            flash("Trop de tentatives. Demandez un nouveau code d'activation.", "error")
            return render_template("activate.html", email=email, code_expired=True, next_url=next_url), 429

        valid_code = len(code) == 6 and code.isascii() and code.isdigit()
        if not valid_code or not hmac.compare_digest(
            user.activation_code_hash, _activation_digest(user.id, code)
        ):
            user.activation_attempts += 1
            locked = user.activation_attempts >= current_app.config["ACTIVATION_CODE_MAX_ATTEMPTS"]
            if locked:
                user.activation_code_hash = None
                user.activation_expires_at = None
            db.session.commit()
            if locked:
                flash("Trop de tentatives. Demandez un nouveau code d'activation.", "error")
                return render_template("activate.html", email=email, code_expired=True, next_url=next_url), 429
            flash("Le code saisi est incorrect. Vérifiez l'e-mail reçu et réessayez.", "error")
            return render_template("activate.html", email=email, next_url=next_url), 400

        user.email_verified = True
        user.activation_code_hash = None
        user.activation_expires_at = None
        user.activation_attempts = 0
        user.activation_sent_at = None
        db.session.commit()
        login_user(user)
        flash("Adresse e-mail confirmée. Bienvenue sur ECE Project Hub !", "success")
        return redirect(next_url or url_for("projects.index"))

    return render_template("activate.html", email=email, next_url=next_url)


@auth_bp.route("/activate/resend", methods=["POST"])
def resend_activation_code():
    email = request.form.get("email", "").strip().lower()
    next_url = _safe_local_next(request.form.get("next", ""))
    user = User.query.filter_by(email=email).first()
    generic_message = "Si un compte est en attente pour cette adresse, un code d'activation sera envoyé."

    if user and user.password_hash and not user.email_verified:
        cooldown = _activation_cooldown_remaining(user)
        if cooldown > 0:
            flash("Un code vient d'être envoyé. Patientez avant d'en demander un autre.", "info")
        elif not _issue_activation_code(user, next_url=next_url):
            current_app.logger.error("Activation email could not be sent to a pending account.")
            flash("Le code n'a pas pu être envoyé. Réessayez plus tard.", "error")
        else:
            flash(generic_message, "success")
    else:
        flash(generic_message, "info")

    return redirect(url_for("auth.activate", email=email, next=next_url))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        next_url = _safe_local_next(request.values.get("next", ""))
        return redirect(next_url or url_for("projects.index"))

    if request.method == "POST":
        next_page = _safe_local_next(request.form.get("next") or request.args.get("next", ""))
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        login_template = (
            "welcome.html" if request.form.get("from_welcome") == "1" else "login.html"
        )

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Identifiants incorrects. Veuillez vérifier votre email et mot de passe.", "error")
            return render_template(login_template, email=email, next_url=next_page)

        if not user.email_verified:
            flash("Confirmez votre adresse e-mail avec le code d'activation reçu.", "warning")
            return redirect(url_for("auth.activate", email=email, next=next_page))

        login_user(user, remember=remember)
        flash(f"Ravi de vous revoir, {user.nom} !", "success")
        return redirect(next_page if next_page else url_for("projects.index"))

    return render_template(
        "login.html", next_url=_safe_local_next(request.args.get("next", ""))
    )


@auth_bp.route("/mot-de-passe-oublie", methods=["GET", "POST"])
def demander_reinitialisation_mot_de_passe():
    if current_user.is_authenticated:
        return redirect(url_for("projects.index"))

    generic_message = (
        "Si cette adresse correspond à un compte actif, "
        "un lien de réinitialisation sera envoyé."
    )
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()

        if user and user.password_hash and user.email_verified:
            if _password_reset_cooldown_remaining(user) == 0:
                token = secrets.token_urlsafe(32)
                now = datetime.now(timezone.utc)
                expiry_minutes = current_app.config["PASSWORD_RESET_TOKEN_TTL_MINUTES"]
                user.password_reset_token_hash = _password_reset_digest(user.id, token)
                user.password_reset_expires_at = now + timedelta(minutes=expiry_minutes)
                user.password_reset_sent_at = now
                db.session.commit()

                reset_url = url_for(
                    "auth.reinitialiser_mot_de_passe",
                    user_id=user.id,
                    token=token,
                    _external=True,
                )
                logo_url = url_for(
                    "static", filename="images/ece-paris-wordmark.png", _external=True
                )
                sent = send_password_reset_email(
                    destinataire_email=user.email,
                    nom=user.nom,
                    reset_url=reset_url,
                    logo_url=logo_url,
                    expiry_minutes=expiry_minutes,
                    debug=current_app.debug,
                )
                if not sent:
                    user.password_reset_token_hash = None
                    user.password_reset_expires_at = None
                    user.password_reset_sent_at = None
                    db.session.commit()
                    current_app.logger.error(
                        "Password reset email could not be sent for user id %s.", user.id
                    )

        flash(generic_message, "success")
        return redirect(url_for("auth.demander_reinitialisation_mot_de_passe"))

    return render_template("request_password_reset.html")


@auth_bp.route(
    "/reinitialiser-mot-de-passe/<int:user_id>/<token>", methods=["GET", "POST"]
)
def reinitialiser_mot_de_passe(user_id, token):
    if current_user.is_authenticated:
        return redirect(url_for("projects.index"))

    user = db.session.get(User, user_id)
    if (
        not user
        or not user.password_hash
        or not user.email_verified
        or not user.password_reset_token_hash
        or not user.password_reset_expires_at
        or _as_utc(user.password_reset_expires_at) <= datetime.now(timezone.utc)
        or not hmac.compare_digest(
            user.password_reset_token_hash, _password_reset_digest(user.id, token)
        )
    ):
        flash("Ce lien de réinitialisation est invalide ou a expiré. Demandez-en un nouveau.", "error")
        return redirect(url_for("auth.demander_reinitialisation_mot_de_passe"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if len(password) < 8:
            flash("Le nouveau mot de passe doit contenir au moins 8 caractères.", "error")
            return render_template("reset_password.html", token=token, user_id=user_id), 400
        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", "error")
            return render_template("reset_password.html", token=token, user_id=user_id), 400

        user.set_password(password)
        user.password_reset_token_hash = None
        user.password_reset_expires_at = None
        user.password_reset_sent_at = None
        db.session.commit()
        flash("Votre mot de passe a été modifié. Vous pouvez maintenant vous connecter.", "success")
        return redirect(url_for("auth.login"))

    return render_template("reset_password.html", token=token, user_id=user_id)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Vous avez été déconnecté(e) avec succès.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profil", methods=["GET", "POST"])
@login_required
def profil():
    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        promotion = request.form.get("promotion", "").strip()
        majeure = request.form.get("majeure", "").strip()

        if nom:
            current_user.nom = nom
        current_user.promotion = promotion
        current_user.majeure = majeure
        db.session.commit()
        flash("Vos informations de profil ont été mises à jour.", "success")
        return redirect(url_for("auth.profil"))

    owned_projects_count = Projet.query.filter_by(admin_id=current_user.id).count()
    return render_template("profil.html", owned_projects_count=owned_projects_count)


@auth_bp.route("/supprimer-compte", methods=["POST"])
@login_required
def supprimer_compte():
    user = db.session.get(User, current_user.id)
    if not user:
        logout_user()
        flash("Ce compte n'existe plus.", "warning")
        return redirect(url_for("projects.index"))

    password = request.form.get("password", "")
    if not user.check_password(password):
        flash("Le mot de passe est incorrect. Le compte n'a pas été supprimé.", "error")
        return redirect(url_for("auth.profil"))

    owned_project_ids = {
        project_id
        for (project_id,) in db.session.query(Projet.id).filter_by(admin_id=user.id).all()
    }
    recipient = None
    recipient_email = request.form.get("transfer_email", "").strip().lower()

    if owned_project_ids:
        if not recipient_email:
            flash("Indiquez l'adresse e-mail du compte qui reprendra vos projets.", "error")
            return redirect(url_for("auth.profil"))
        recipient = User.query.filter_by(email=recipient_email).first()
        allowed_domains = current_app.config.get(
            "ALLOWED_EMAIL_DOMAINS", ["edu.ece.fr", "ece.fr", "omneseducation.com"]
        )
        recipient_domain = recipient_email.rsplit("@", 1)[-1] if "@" in recipient_email else ""
        if (
            not recipient
            or recipient.id == user.id
            or not recipient.email_verified
            or not recipient.password_hash
            or recipient_domain not in allowed_domains
        ):
            flash(
                "L'adresse doit appartenir à un autre compte ECE vérifié et actif.",
                "error",
            )
            return redirect(url_for("auth.profil"))

    try:
        if recipient:
            db.session.execute(
                update(Projet)
                .where(Projet.admin_id == user.id)
                .values(admin_id=recipient.id)
            )

            Invitation.query.filter(
                Invitation.projet_id.in_(owned_project_ids),
                Invitation.user_id == recipient.id,
            ).delete(synchronize_session=False)

        created_tasks = Tache.query.filter_by(createur_id=user.id).all()
        for task in created_tasks:
            if recipient and task.projet_id in owned_project_ids:
                task.createur_id = recipient.id
            else:
                project_admin_id = db.session.query(Projet.admin_id).filter_by(
                    id=task.projet_id
                ).scalar()
                if project_admin_id is not None:
                    task.createur_id = project_admin_id

        Tache.query.filter_by(assigne_a_id=user.id).update(
            {Tache.assigne_a_id: None}, synchronize_session=False
        )
        Invitation.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        JournalActivite.query.filter_by(user_id=user.id).delete(synchronize_session=False)

        db.session.delete(user)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Account deletion failed for user id %s", user.id)
        flash("La suppression du compte a échoué. Réessayez ou contactez le support.", "error")
        return redirect(url_for("auth.profil"))

    transferred_count = len(owned_project_ids)
    deleted_email = user.email
    logout_user()
    if transferred_count:
        project_label = "projet" if transferred_count == 1 else "projets"
        flash(
            f"Le compte {deleted_email} a été supprimé. "
            f"{transferred_count} {project_label} "
            f"{'a été transféré' if transferred_count == 1 else 'ont été transférés'} à {recipient.email}.",
            "info",
        )
    else:
        flash(f"Le compte {deleted_email} a été supprimé.", "info")
    return redirect(url_for("projects.index"))
