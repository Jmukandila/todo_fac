import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, User
from services.posta import send_activation_email

auth_bp = Blueprint("auth", __name__)


def _activation_digest(user_id, code):
    secret = str(current_app.secret_key).encode("utf-8")
    payload = f"ece-email-activation:{user_id}:{code}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _issue_activation_code(user):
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

    activation_url = url_for("auth.activate", email=user.email, _external=True)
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


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("projects.index"))

    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        promotion = request.form.get("promotion", "").strip()
        majeure = request.form.get("majeure", "").strip()
        role = request.form.get("role", "etudiant").strip()

        if not nom or not email or not password:
            flash("Tous les champs obligatoires doivent être renseignés.", "error")
            return render_template("register.html", nom=nom, email=email)

        # Validation du domaine si la politique stricte ECE est activée
        if current_app.config.get("RESTRICT_EMAIL_DOMAIN", False):
            allowed_domains = current_app.config.get("ALLOWED_EMAIL_DOMAINS", [])
            domain = email.split("@")[-1] if "@" in email else ""
            if domain not in allowed_domains:
                domains_str = ", ".join([f"@{d}" for d in allowed_domains])
                flash(f"Seules les adresses institutionnelles ({domains_str}) sont autorisées.", "error")
                return render_template("register.html", nom=nom, email=email)

        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", "error")
            return render_template("register.html", nom=nom, email=email)

        if len(password) < 6:
            flash("Le mot de passe doit contenir au moins 6 caractères.", "error")
            return render_template("register.html", nom=nom, email=email)

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            if existing_user.password_hash:
                if not existing_user.email_verified:
                    if _activation_cooldown_remaining(existing_user) > 0:
                        flash("Un code a déjà été envoyé. Vérifiez votre boîte e-mail.", "info")
                    elif not _issue_activation_code(existing_user):
                        flash("Le code n'a pas pu être envoyé. Vous pourrez le redemander dans quelques instants.", "error")
                    else:
                        flash("Un nouveau code d'activation vient de vous être envoyé.", "success")
                    return redirect(url_for("auth.activate", email=email))
                flash("Un compte existe déjà avec cette adresse e-mail. Veuillez vous connecter.", "error")
                return redirect(url_for("auth.login"))
            else:
                existing_user.nom = nom
                existing_user.promotion = promotion or existing_user.promotion
                existing_user.majeure = majeure or existing_user.majeure
                existing_user.role = role if role in ["etudiant", "enseignant"] else "etudiant"
                existing_user.set_password(password)
                existing_user.email_verified = False
                db.session.commit()
                if not _issue_activation_code(existing_user):
                    flash("Votre compte est créé, mais le code n'a pas pu être envoyé. Vous pourrez le redemander.", "error")
                else:
                    flash("Votre compte est créé. Saisissez le code envoyé à votre adresse e-mail.", "success")
                return redirect(url_for("auth.activate", email=email))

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

        if not _issue_activation_code(new_user):
            flash("Votre compte est créé, mais le code n'a pas pu être envoyé. Vous pourrez le redemander.", "error")
        else:
            flash("Un code d'activation vient d'être envoyé à votre adresse e-mail.", "success")
        return redirect(url_for("auth.activate", email=email))

    return render_template("register.html")


@auth_bp.route("/activate", methods=["GET", "POST"])
def activate():
    if current_user.is_authenticated:
        return redirect(url_for("projects.index"))

    email = request.values.get("email", "").strip().lower()
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        user = User.query.filter_by(email=email).first()

        if not user or not user.password_hash or user.email_verified:
            flash("Ce code ou cette adresse e-mail n'est pas valide.", "error")
            return render_template("activate.html", email=email), 400

        expires_at = user.activation_expires_at
        if (
            not expires_at
            or _as_utc(expires_at) <= datetime.now(timezone.utc)
            or not user.activation_code_hash
        ):
            flash("Ce code a expiré. Demandez-en un nouveau pour confirmer votre compte.", "error")
            return render_template("activate.html", email=email, code_expired=True)

        if user.activation_attempts >= current_app.config["ACTIVATION_CODE_MAX_ATTEMPTS"]:
            flash("Trop de tentatives. Demandez un nouveau code d'activation.", "error")
            return render_template("activate.html", email=email, code_expired=True), 429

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
                return render_template("activate.html", email=email, code_expired=True), 429
            flash("Le code saisi est incorrect. Vérifiez l'e-mail reçu et réessayez.", "error")
            return render_template("activate.html", email=email), 400

        user.email_verified = True
        user.activation_code_hash = None
        user.activation_expires_at = None
        user.activation_attempts = 0
        user.activation_sent_at = None
        db.session.commit()
        login_user(user)
        flash("Adresse e-mail confirmée. Bienvenue sur ECE Project Hub !", "success")
        return redirect(url_for("projects.index"))

    return render_template("activate.html", email=email)


@auth_bp.route("/activate/resend", methods=["POST"])
def resend_activation_code():
    email = request.form.get("email", "").strip().lower()
    user = User.query.filter_by(email=email).first()
    generic_message = "Si un compte est en attente pour cette adresse, un code d'activation sera envoyé."

    if user and user.password_hash and not user.email_verified:
        cooldown = _activation_cooldown_remaining(user)
        if cooldown > 0:
            flash("Un code vient d'être envoyé. Patientez avant d'en demander un autre.", "info")
        elif not _issue_activation_code(user):
            current_app.logger.error("Activation email could not be sent to a pending account.")
            flash("Le code n'a pas pu être envoyé. Réessayez plus tard.", "error")
        else:
            flash(generic_message, "success")
    else:
        flash(generic_message, "info")

    return redirect(url_for("auth.activate", email=email))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("projects.index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        login_template = (
            "welcome.html" if request.form.get("from_welcome") == "1" else "login.html"
        )

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Identifiants incorrects. Veuillez vérifier votre email et mot de passe.", "error")
            return render_template(login_template, email=email)

        if not user.email_verified:
            flash("Confirmez votre adresse e-mail avec le code d'activation reçu.", "warning")
            return redirect(url_for("auth.activate", email=email))

        login_user(user, remember=remember)
        flash(f"Ravi de vous revoir, {user.nom} !", "success")
        next_page = request.args.get("next")
        return redirect(next_page if next_page else url_for("projects.index"))

    return render_template("login.html")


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

    return render_template("profil.html")
