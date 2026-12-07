import os
import requests
import logging
from html import escape
from dotenv import load_dotenv

# Chargement automatique des variables d'environnement (.env)
load_dotenv()

# Configuration par défaut de l'API Posta
DEFAULT_POSTA_API_URL = "https://api.goposta.dev/api/v1/emails/send"
DEFAULT_POSTA_FROM_EMAIL = "joshkaninda@gmail.com"

POSTA_API_URL = os.environ.get("POSTA_API_URL", DEFAULT_POSTA_API_URL)
POSTA_API_KEY = os.environ.get("POSTA_API_KEY", "")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("posta_service")


def _send_email(destinataires, subject, text_content, html_content):
    load_dotenv()
    api_key = os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip()
    api_url = os.environ.get("POSTA_API_URL", POSTA_API_URL).strip()
    from_email = os.environ.get("POSTA_FROM_EMAIL", DEFAULT_POSTA_FROM_EMAIL).strip()
    if not api_key:
        return False

    payload = {
        "to": destinataires,
        "subject": subject,
        "text": text_content,
        "html": html_content,
        "from": from_email,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    headers["Authorization"] = f"Bearer {api_key}"

    try:
        response = requests.post(api_url, json=payload, headers=headers, timeout=10)
        if response.status_code >= 400:
            logger.error("[POSTA ERROR] Code %s - Détails : %s", response.status_code, response.text)
        response.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        logger.error("[POSTA ERROR] Échec de l'envoi du courriel : %s", e)
        return False


def send_activation_email(
    destinataire_email,
    nom,
    code,
    activation_url,
    logo_url,
    expiry_minutes=10,
    debug=False,
):
    """Send an expiring TodoFac email-confirmation code."""
    subject = "TodoFac - Confirmez votre adresse e-mail"
    text_content = (
        f"Bonjour {nom},\n\n"
        f"Votre code d'activation TodoFac est : {code}\n"
        f"Il expire dans {expiry_minutes} minutes.\n\n"
        f"Confirmez votre adresse : {activation_url}\n"
    )
    html_content = f"""<!doctype html>
<html lang="fr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:32px 16px;background:#f2f7f7;font-family:Arial,Helvetica,sans-serif;color:#183337">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;margin:0 auto;background:#fff;border:1px solid #dce9e9;border-radius:16px">
    <tr><td style="padding:28px 28px 20px;border-bottom:3px solid #007179;text-align:center">
      <strong style="color:#00545b;font-size:22px">TodoFac</strong>
      <p style="margin:12px 0 0;color:#007179;font-size:11px;font-weight:bold">Project Hub - Plateforme collaborative étudiante</p>
    </td></tr>
    <tr><td style="padding:28px">
      <p style="margin:0 0 12px;font-size:16px">Bonjour {escape(nom)},</p>
      <h1 style="margin:0 0 12px;color:#00545b;font-size:22px">Confirmez votre adresse e-mail</h1>
      <p style="margin:0 0 22px;color:#536a6d;font-size:15px;line-height:1.6">Saisissez ce code dans TodoFac pour activer votre compte. Il est valable pendant {expiry_minutes} minutes.</p>
      <p style="margin:0 0 22px;padding:18px;border-radius:12px;background:#edf6f6;color:#007179;text-align:center;font-size:34px;font-weight:bold;letter-spacing:10px">{escape(code)}</p>
      <p style="margin:0 0 12px;text-align:center">
        <a href="{escape(activation_url, quote=True)}" style="display:inline-block;padding:12px 20px;border-radius:8px;background:#007179;color:#fff;text-decoration:none;font-weight:bold">Activer mon compte</a>
      </p>
      <p style="margin:18px 0 0;color:#718487;font-size:12px;line-height:1.6">Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail.</p>
    </td></tr>
    <tr><td style="padding:16px 28px;border-top:1px solid #e8eeee;color:#718487;font-size:12px;text-align:center">Project Hub - Plateforme collaborative étudiante</td></tr>
  </table>
</body>
</html>"""

    if not os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip() and debug:
        logger.info(
            "[POSTA DEV MOCK] Code d'activation pour %s : %s (expire dans %s minutes)",
            destinataire_email,
            code,
            expiry_minutes,
        )
        return True

    sent = _send_email([destinataire_email], subject, text_content, html_content)
    if sent:
        logger.info("[POSTA] E-mail d'activation envoyé à %s", destinataire_email)
    return sent


def send_password_reset_email(
    destinataire_email,
    nom,
    reset_url,
    logo_url,
    expiry_minutes=30,
    debug=False,
):
    """Send a single-use TodoFac password reset link."""
    subject = "TodoFac - Réinitialisation de votre mot de passe"
    text_content = (
        f"Bonjour {nom},\n\n"
        "Une demande de réinitialisation du mot de passe de votre compte TodoFac a été reçue.\n"
        f"Utilisez ce lien dans les {expiry_minutes} prochaines minutes : {reset_url}\n\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail."
    )
    html_content = f"""<!doctype html>
<html lang="fr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:32px 16px;background:#f2f7f7;font-family:Arial,Helvetica,sans-serif;color:#183337">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;margin:0 auto;background:#fff;border:1px solid #dce9e9;border-radius:16px">
    <tr><td style="padding:28px 28px 20px;border-bottom:3px solid #007179;text-align:center">
      <strong style="color:#00545b;font-size:22px">TodoFac</strong>
      <p style="margin:12px 0 0;color:#007179;font-size:11px;font-weight:bold">Project Hub - Plateforme collaborative étudiante</p>
    </td></tr>
    <tr><td style="padding:28px">
      <p style="margin:0 0 12px;font-size:16px">Bonjour {escape(nom)},</p>
      <h1 style="margin:0 0 12px;color:#00545b;font-size:22px">Réinitialisez votre mot de passe</h1>
      <p style="margin:0 0 22px;color:#536a6d;font-size:15px;line-height:1.6">Une demande de modification du mot de passe de votre compte a été reçue. Le lien ci-dessous est à usage unique et expire dans {expiry_minutes} minutes.</p>
      <p style="margin:0 0 18px;text-align:center">
        <a href="{escape(reset_url, quote=True)}" style="display:inline-block;padding:12px 20px;border-radius:8px;background:#007179;color:#fff;text-decoration:none;font-weight:bold">Choisir un nouveau mot de passe</a>
      </p>
      <p style="margin:0 0 12px;color:#718487;font-size:12px;line-height:1.6">Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :<br><a href="{escape(reset_url, quote=True)}" style="color:#007179;word-break:break-all">{escape(reset_url)}</a></p>
      <p style="margin:18px 0 0;color:#718487;font-size:12px;line-height:1.6">Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail. Votre mot de passe ne sera pas modifié.</p>
    </td></tr>
    <tr><td style="padding:16px 28px;border-top:1px solid #e8eeee;color:#718487;font-size:12px;text-align:center">Project Hub - Plateforme collaborative étudiante</td></tr>
  </table>
</body>
</html>"""

    if not os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip() and debug:
        logger.info("[POSTA DEV MOCK] Demande de réinitialisation émise.")
        logger.info("[POSTA DEV MOCK] Lien de réinitialisation : %s", reset_url)
        return True

    sent = _send_email([destinataire_email], subject, text_content, html_content)
    if sent:
        logger.info("[POSTA] E-mail de réinitialisation envoyé.")
    return sent


def send_invitation_email(destinataire_email, projet_titre, admin_nom, invite_url=None, logo_url=None):
    """
    Envoie un email d'invitation à collaborer sur un projet via l'API de l'outil Posta.
    
    Args:
        destinataire_email (str): Adresse email de l'invité.
        projet_titre (str): Titre du devoir/projet.
        admin_nom (str): Nom de l'utilisateur qui invite.
        invite_url (str, optional): Lien direct pour accéder à la plateforme.
        
    Returns:
        bool: True si l'envoi a réussi (ou simulation réussie), False en cas d'erreur.
    """
    load_dotenv()
    api_key = os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip()
    api_url = os.environ.get("POSTA_API_URL", POSTA_API_URL).strip()
    from_email = os.environ.get("POSTA_FROM_EMAIL", DEFAULT_POSTA_FROM_EMAIL).strip()

    subject = f"Invitation TodoFac au projet : {projet_titre}"
    
    body = (
        f"Bonjour,\n\n"
        f"{admin_nom} vous a invité(e) à collaborer sur le projet : '{projet_titre}'.\n\n"
    )
    if invite_url:
        body += f"Accédez dès maintenant à votre espace de travail :\n{invite_url}\n\n"
    else:
        body += "Connectez-vous à votre espace TodoFac pour accepter l'invitation.\n\n"
        
    body += "À bientôt sur TodoFac !"

    # Si aucune clé API n'est configurée (environnement de développement/test)
    if not api_key:
        logger.info(
            "[POSTA DEV MOCK] Email simulé avec succès vers %s pour le projet '%s' (Admin: %s)",
            destinataire_email,
            projet_titre,
            admin_nom,
        )
        return True

    # Génération du contenu HTML stylisé
    action_html = ""
    if invite_url:
        safe_invite_url = escape(invite_url, quote=True)
        action_html = f"""
        <div style="margin: 25px 0;">
            <a href="{safe_invite_url}" style="background-color: #007179; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 8px; font-weight: 600; display: inline-block;">
                Accepter l'invitation
            </a>
        </div>
        """
    else:
        action_html = """
        <p style="color: #64748b; font-size: 14px;">Connectez-vous à votre espace TodoFac pour accepter l'invitation.</p>
        """

    brand_html = '<strong style="font-size:22px;color:#00545b">TodoFac</strong>'
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f2f7f7; padding: 30px; margin: 0;">
    <div style="max-width: 560px; margin: 0 auto; background-color: #ffffff; border-radius: 16px; padding: 32px; border: 1px solid #dce9e9; border-top: 4px solid #007179;">
        <div style="margin-bottom: 20px;">{brand_html}
            <span style="display: block; font-size: 11px; color: #007179; font-weight: 700; margin-top: 8px;">Project Hub - Plateforme collaborative étudiante</span>
        </div>
        <h2 style="font-size: 18px; color: #00545b; margin-top: 0;">Invitation à un projet d'ingénierie</h2>
        <p style="color: #334155; font-size: 15px; line-height: 1.6;">Bonjour,</p>
        <p style="color: #334155; font-size: 15px; line-height: 1.6;">
            <strong>{escape(admin_nom)}</strong> vous a invité(e) à collaborer sur le projet : <strong>« {escape(projet_titre)} »</strong>.
        </p>
        {action_html}
        <hr style="border: none; border-top: 1px solid #f1f5f9; margin: 25px 0;">
        <p style="color: #94a3b8; font-size: 12px; margin: 0;">Project Hub - Plateforme collaborative étudiante</p>
    </div>
</body>
</html>"""

    # L'API Posta attend 'to' sous forme de liste de destinataires
    recipients = [destinataire_email] if isinstance(destinataire_email, str) else list(destinataire_email)

    payload = {
        "to": recipients,
        "subject": subject,
        "text": body,
        "html": html_content,
        "from": from_email,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(api_url, json=payload, headers=headers, timeout=10)
        if response.status_code >= 400:
            logger.error("[POSTA ERROR] Code %s - Détails : %s", response.status_code, response.text)
        response.raise_for_status()
        logger.info("[POSTA] Invitation envoyée avec succès à %s", destinataire_email)
        return True
    except requests.exceptions.RequestException as e:
        logger.error("[POSTA ERROR] Échec de l'envoi de l'invitation à %s : %s", destinataire_email, e)
        return False


def send_task_assignment_email(
    destinataire_email, destinataire_nom, task_title, project_title, assignee_url
):
    subject = f"TodoFac - Nouvelle tâche : {task_title}"
    text_content = (
        f"Bonjour {destinataire_nom},\n\n"
        f"{project_title} : la tâche « {task_title} » vous a été attribuée.\n"
        f"Consultez-la et acceptez ou déclinez l'affectation : {assignee_url}\n"
        "Si vous n'avez pas encore de compte, créez-en un avec cette adresse e-mail pour continuer.\n"
    )
    safe_url = escape(assignee_url, quote=True)
    html_content = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"></head>
<body style="font-family:Arial,Helvetica,sans-serif;background:#f2f7f7;padding:24px;color:#183337">
  <main style="max-width:560px;margin:auto;background:#fff;padding:28px;border:1px solid #dce9e9;border-radius:16px">
    <header style="margin-bottom:20px;color:#00545b;font-weight:bold;font-size:22px">TodoFac</header>
    <p>Bonjour {escape(destinataire_nom)},</p>
    <h1 style="color:#00545b;font-size:21px">Une tâche vous a été attribuée</h1>
    <p>Projet : <strong>{escape(project_title)}</strong></p>
    <p>Tâche : <strong>{escape(task_title)}</strong></p>
    <p>Ouvrez l’application pour consulter les détails et accepter ou décliner cette tâche.</p>
    <p><a href="{safe_url}" style="display:inline-block;background:#007179;color:#fff;padding:12px 18px;border-radius:8px;text-decoration:none;font-weight:bold">Voir la tâche</a></p>
    <p style="font-size:12px;color:#64748b">Si vous n’avez pas de compte, vous pourrez en créer un avec cette adresse avant de répondre.</p>
    <footer style="margin-top:24px;padding-top:16px;border-top:1px solid #e8eeee;color:#64748b;font-size:12px;text-align:center">Project Hub - Plateforme collaborative étudiante</footer>
  </main>
</body></html>"""

    if not os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip():
        logger.info("[POSTA DEV MOCK] Tâche '%s' adressée à %s : %s", task_title, destinataire_email, assignee_url)
        return True
    return _send_email([destinataire_email], subject, text_content, html_content)


def send_task_assignment_update_email(
    destinataire_email, destinataire_nom, actor_name, task_title, project_title, status
):
    label = "acceptée" if status == "accepte" else "déclinée"
    subject = f"TodoFac - Tâche {label} : {task_title}"
    text_content = (
        f"Bonjour {destinataire_nom},\n\n"
        f"{actor_name} a {label} la tâche « {task_title} » "
        f"du projet « {project_title} »."
    )
    html_content = (
        "<!doctype html><html lang=\"fr\"><meta charset=\"utf-8\"><body "
        "style=\"font-family:Arial,Helvetica,sans-serif;color:#183337\">"
        "<main style=\"max-width:560px;margin:auto;padding:24px\">"
        "<header style=\"margin-bottom:20px;color:#00545b;font-weight:bold;font-size:22px\">TodoFac</header>"
        f"<p>{escape(actor_name)} a {label} la tâche <strong>{escape(task_title)}</strong> du projet "
        f"<strong>{escape(project_title)}</strong>.</p>"
        "<footer style=\"margin-top:24px;padding-top:16px;border-top:1px solid #e8eeee;color:#64748b;font-size:12px;text-align:center\">"
        "Project Hub - Plateforme collaborative étudiante</footer>"
        "</main></body></html>"
    )
    if not os.environ.get("POSTA_API_KEY", POSTA_API_KEY).strip():
        logger.info("[POSTA DEV MOCK] Mise à jour de la tâche '%s' vers %s", task_title, destinataire_email)
        return True
    return _send_email([destinataire_email], subject, text_content, html_content)
