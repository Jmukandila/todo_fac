from datetime import datetime, timezone
from urllib.parse import urlsplit
from flask import (
    Blueprint, current_app, flash, redirect, render_template, request, session, url_for,
    abort, Response, send_from_directory,
)
from flask_login import login_required, current_user
from sqlalchemy.exc import SQLAlchemyError
from app.models import db, User, Projet, Invitation, Etape, VersionRendu
from app.routes.helpers import verifier_acces_projet, enregistrer_activite
from services.posta import send_invitation_email
from services.calendar import generate_project_ical
from services.project_files import (
    DELIVERABLE_EXTENSIONS, UploadValidationError, remove_project_file,
    store_project_file,
)

projects_bp = Blueprint("projects", __name__)


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return False


def _valid_external_url(value):
    if not value:
        return True
    parsed = urlsplit(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _render_project_form():
    form_data = request.form if request.method == "POST" else {}
    titres = form_data.getlist("etape_titre") if request.method == "POST" else []
    consignes = form_data.getlist("etape_consigne") if request.method == "POST" else []
    dates = form_data.getlist("etape_date") if request.method == "POST" else []
    row_count = max(3, len(titres))
    etapes_form = [
        {
            "titre": titres[index] if index < len(titres) else "",
            "consigne": consignes[index] if index < len(consignes) else "",
            "date_echeance": dates[index] if index < len(dates) else "",
        }
        for index in range(row_count)
    ]
    return render_template(
        "creer_devoir.html", form_data=form_data, etapes_form=etapes_form
    )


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


@projects_bp.route("/tuteur")
@login_required
def dashboard_tuteur():
    invitations = Invitation.query.filter_by(
        user_id=current_user.id, statut="accepte", role="tuteur"
    ).all()
    projets = [invitation.projet for invitation in invitations]
    etapes_a_revoir = []
    etapes_en_retard = []
    versions_recentes = []
    for projet in projets:
        for etape in projet.etapes:
            version = etape.derniere_version
            if version and version.statut == "en_revue":
                etapes_a_revoir.append((projet, etape, version))
            if etape.en_retard:
                etapes_en_retard.append((projet, etape))
            versions_recentes.extend(
                (projet, etape, rendu) for rendu in etape.rendus
            )

    versions_recentes.sort(key=lambda item: item[2].date_creation, reverse=True)
    etapes_a_revoir.sort(key=lambda item: item[2].date_creation)
    etapes_en_retard.sort(key=lambda item: item[1].date_echeance)
    return render_template(
        "dashboard_tuteur.html",
        projets=projets,
        etapes_a_revoir=etapes_a_revoir,
        etapes_en_retard=etapes_en_retard,
        versions_recentes=versions_recentes[:10],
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
        brief_url = request.form.get("brief_url", "").strip()
        date_rendu_str = request.form.get("date_rendu", "").strip()
        emails_invites = request.form.get("emails", "").strip()
        emails_tuteurs = request.form.get("tuteurs_emails", "").strip()
        brief = request.files.get("brief")
        etapes_titres = request.form.getlist("etape_titre")
        etapes_consignes = request.form.getlist("etape_consigne")
        etapes_dates = request.form.getlist("etape_date")

        if not titre:
            flash("Le titre du projet est obligatoire.", "error")
            return _render_project_form()

        date_rendu = _parse_date(date_rendu_str)
        if date_rendu is False:
            flash("La date de rendu final est invalide.", "error")
            return _render_project_form()

        for value in (depot_git, lien_drive, brief_url):
            if not _valid_external_url(value):
                flash("Les liens du projet doivent être des adresses http:// ou https:// valides.", "error")
                return _render_project_form()

        etapes_a_creer = []
        for index, etape_titre in enumerate(etapes_titres):
            consigne = etapes_consignes[index] if index < len(etapes_consignes) else ""
            date_value = etapes_dates[index] if index < len(etapes_dates) else ""
            if not etape_titre.strip():
                continue
            echeance = _parse_date(date_value)
            if echeance is False:
                flash(f"La date limite de l'étape « {etape_titre.strip()} » est invalide.", "error")
                return _render_project_form()
            etapes_a_creer.append((etape_titre.strip(), consigne.strip(), echeance))

        if brief and brief.filename and brief_url:
            flash("Choisissez soit un document de sujet, soit un lien externe.", "error")
            return _render_project_form()

        brief_filename = brief_storage_name = None
        if brief and brief.filename:
            try:
                brief_filename, brief_storage_name = store_project_file(
                    brief, {"doc", "docx", "pdf", "ppt", "pptx"},
                    require_pdf_signature=brief.filename.lower().endswith(".pdf"),
                )
            except UploadValidationError as error:
                flash(str(error), "error")
                return _render_project_form()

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
            brief_filename=brief_filename,
            brief_storage_name=brief_storage_name,
            brief_url=brief_url or None,
            brief_uploaded_by_id=current_user.id if brief_storage_name else None,
            brief_uploaded_at=datetime.now(timezone.utc) if brief_storage_name else None,
        )
        db.session.add(nouveau_projet)
        for ordre, (etape_titre, consigne, echeance) in enumerate(etapes_a_creer, start=1):
            nouveau_projet.etapes.append(Etape(
                titre=etape_titre,
                consigne=consigne or None,
                date_echeance=echeance,
                ordre=ordre,
            ))
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            remove_project_file(brief_storage_name)
            raise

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
        if etapes_a_creer:
            msg += f" {len(etapes_a_creer)} étape(s) pédagogique(s) créée(s)."
        if invit_membres + invit_tuteurs > 0:
            msg += f" {invit_membres + invit_tuteurs} invitation(s) envoyée(s)."
        flash(msg, "success")

        return redirect(url_for("projects.detail_projet", projet_id=nouveau_projet.id))

    return _render_project_form()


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
    task_form_state = session.get("task_form_data")
    task_form = {}
    if task_form_state and task_form_state.get("projet_id") == projet_id:
        task_form = task_form_state.get("values", {})
        session.pop("task_form_data", None)

    # Statistiques et progression par membre
    stats_membres = []
    for m in membres:
        t_m = [t for t in projet.taches if t.assigne_a_id == m.id]
        rendus_membre = [
            rendu for etape in projet.etapes for rendu in etape.rendus
            if rendu.auteur_id == m.id
        ]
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
            "rendus_soumis": len([r for r in rendus_membre if r.statut != "brouillon"]),
            "retours_recus": len([r for r in rendus_membre if r.commentaire_tuteur]),
            "derniere_activite": max(
                [t.date_mise_a_jour for t in t_m]
                + [r.date_creation for r in rendus_membre]
                + [r.date_relecture for r in rendus_membre if r.date_relecture],
                key=lambda activity: (
                    activity.replace(tzinfo=timezone.utc)
                    if activity.tzinfo is None else activity
                ),
                default=None,
            ),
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
        etapes=projet.etapes,
        etape_active_id=next(
            (etape.id for etape in projet.etapes if etape.statut != "valide"),
            None,
        ),
        task_form=task_form,
        task_form_open=bool(task_form),
    )


@projects_bp.route("/devoir/<int:projet_id>/etape", methods=["POST"])
@login_required
def ajouter_etape(projet_id):
    projet, is_admin, _ = verifier_acces_projet(projet_id, current_user.id)
    if not is_admin:
        abort(403)

    titre = request.form.get("titre", "").strip()
    consigne = request.form.get("consigne", "").strip()
    date_echeance = _parse_date(request.form.get("date_echeance", "").strip())
    if not titre:
        flash("Le titre de l'étape est obligatoire.", "error")
    elif date_echeance is False:
        flash("La date limite de l'étape est invalide.", "error")
    else:
        etape = Etape(
            projet_id=projet.id,
            titre=titre,
            consigne=consigne or None,
            date_echeance=date_echeance,
            ordre=max((etape.ordre for etape in projet.etapes), default=0) + 1,
        )
        db.session.add(etape)
        db.session.commit()
        enregistrer_activite(projet.id, current_user.id, f"Étape pédagogique créée : « {titre} »")
        flash(f"Étape « {titre} » ajoutée au parcours.", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet.id))


@projects_bp.route("/etape/<int:etape_id>/rendu", methods=["POST"])
@login_required
def enregistrer_rendu(etape_id):
    etape = db.session.get(Etape, etape_id)
    if not etape:
        abort(404)
    projet, _, role = verifier_acces_projet(etape.projet_id, current_user.id)
    if role == "tuteur":
        abort(403)
    if etape.derniere_version and etape.derniere_version.statut == "valide":
        flash("Cette étape est déjà validée.", "warning")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))
    etapes_precedentes = projet.etapes[:projet.etapes.index(etape)]
    if any(etape_precedente.statut != "valide" for etape_precedente in etapes_precedentes):
        flash("L’étape précédente doit être validée avant de commencer celle-ci.", "warning")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    lien = request.form.get("lien_externe", "").strip()
    reponse = request.form.get("reponse", "").strip()
    upload = request.files.get("fichier")
    if lien and not _valid_external_url(lien):
        flash("Le lien du rendu doit commencer par http:// ou https://.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))
    if not (upload and upload.filename) and not lien and not reponse:
        flash("Ajoutez un fichier, un lien ou une réponse avant d'enregistrer le rendu.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    nom_fichier = stockage_fichier = None
    if upload and upload.filename:
        try:
            nom_fichier, stockage_fichier = store_project_file(
                upload, DELIVERABLE_EXTENSIONS
            )
        except UploadValidationError as error:
            flash(str(error), "error")
            return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    numero = max((rendu.numero for rendu in etape.rendus), default=0) + 1
    statut = "soumis" if request.form.get("action") == "soumettre" else "brouillon"
    rendu = VersionRendu(
        etape_id=etape.id,
        numero=numero,
        auteur_id=current_user.id,
        nom_fichier=nom_fichier,
        stockage_fichier=stockage_fichier,
        lien_externe=lien or None,
        reponse=reponse or None,
        statut=statut,
    )
    db.session.add(rendu)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        remove_project_file(stockage_fichier)
        raise
    libelle = "soumis" if statut == "soumis" else "enregistré comme brouillon"
    enregistrer_activite(
        projet.id, current_user.id,
        f"Rendu v{numero} de « {etape.titre} » {libelle}",
    )
    flash(f"Version {numero} {libelle}.", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet.id))


@projects_bp.route("/rendu/<int:rendu_id>/relecture", methods=["POST"])
@login_required
def relire_rendu(rendu_id):
    rendu = db.session.get(VersionRendu, rendu_id)
    if not rendu:
        abort(404)
    projet, is_admin, role = verifier_acces_projet(rendu.etape.projet_id, current_user.id)
    if not is_admin and role != "tuteur":
        abort(403)
    if rendu.etape.derniere_version != rendu:
        abort(409)
    if rendu.statut != "soumis":
        flash("Seuls les rendus soumis peuvent être relus.", "warning")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    decision = request.form.get("decision", "").strip()
    commentaire = request.form.get("commentaire", "").strip()
    if decision not in {"valider", "correction"} or not commentaire:
        flash("Choisissez une décision et rédigez un commentaire de relecture.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    rendu.statut = "valide" if decision == "valider" else "correction"
    rendu.commentaire_tuteur = commentaire
    rendu.relecteur_id = current_user.id
    rendu.date_relecture = datetime.now(timezone.utc)
    db.session.commit()
    action = "validé" if decision == "valider" else "renvoyé pour correction"
    enregistrer_activite(
        projet.id, current_user.id,
        f"Rendu v{rendu.numero} de « {rendu.etape.titre} » {action}",
    )
    flash(f"Le rendu a été {action}.", "success")
    return redirect(url_for("projects.detail_projet", projet_id=projet.id))


@projects_bp.route("/fichier-projet/<string:storage_name>")
@login_required
def fichier_projet(storage_name):
    projet = Projet.query.filter_by(brief_storage_name=storage_name).first()
    rendu = None
    if projet is None:
        rendu = VersionRendu.query.filter_by(stockage_fichier=storage_name).first()
        if not rendu:
            abort(404)
        projet = rendu.etape.projet

    verifier_acces_projet(projet.id, current_user.id)
    nom_fichier = projet.brief_filename if rendu is None else rendu.nom_fichier
    inline_pdf = rendu is None and (nom_fichier or "").lower().endswith(".pdf")
    response = send_from_directory(
        current_app.config["PROJECT_UPLOAD_FOLDER"],
        storage_name,
        as_attachment=not inline_pdf or request.args.get("download") == "1",
        download_name=nom_fichier,
        mimetype="application/pdf" if inline_pdf else None,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@projects_bp.route("/devoir/<int:projet_id>/modifier", methods=["POST"])
@login_required
def modifier_projet(projet_id):
    projet, is_admin, _ = verifier_acces_projet(projet_id, current_user.id)
    if not is_admin:
        abort(403)

    titre = request.form.get("titre", "").strip()
    description = request.form.get("description", "").strip()
    promotion = request.form.get("promotion", "").strip()
    majeure = request.form.get("majeure", "").strip()
    matiere = request.form.get("matiere", "").strip()
    depot_git = request.form.get("depot_git", "").strip()
    lien_drive = request.form.get("lien_drive", "").strip()
    brief_url = request.form.get("brief_url", "").strip()
    date_rendu_str = request.form.get("date_rendu", "").strip()
    brief = request.files.get("brief")

    if titre:
        projet.titre = titre
    projet.description = description
    projet.promotion = promotion if promotion else None
    projet.majeure = majeure if majeure else None
    projet.matiere = matiere if matiere else None
    projet.depot_git = depot_git if depot_git else None
    projet.lien_drive = lien_drive if lien_drive else None

    date_rendu = _parse_date(date_rendu_str)
    if date_rendu is False:
        flash("La date limite de rendu final est invalide.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))
    projet.date_rendu = date_rendu

    if not all(_valid_external_url(value) for value in (depot_git, lien_drive, brief_url)):
        flash("Les liens du projet doivent être des adresses http:// ou https:// valides.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))
    if brief and brief.filename and brief_url:
        flash("Choisissez soit un document de sujet, soit un lien externe.", "error")
        return redirect(url_for("projects.detail_projet", projet_id=projet.id))

    ancien_brief = projet.brief_storage_name
    nouveau_brief = None
    if brief and brief.filename:
        try:
            nom, stockage = store_project_file(
                brief, {"doc", "docx", "pdf", "ppt", "pptx"},
                require_pdf_signature=brief.filename.lower().endswith(".pdf"),
            )
        except UploadValidationError as error:
            flash(str(error), "error")
            return redirect(url_for("projects.detail_projet", projet_id=projet.id))
        projet.brief_filename = nom
        projet.brief_storage_name = stockage
        projet.brief_url = None
        nouveau_brief = stockage
        projet.brief_uploaded_by_id = current_user.id
        projet.brief_uploaded_at = datetime.now(timezone.utc)
    elif brief_url:
        projet.brief_url = brief_url
        projet.brief_filename = None
        projet.brief_storage_name = None
        projet.brief_uploaded_by_id = current_user.id
        projet.brief_uploaded_at = datetime.now(timezone.utc)

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        remove_project_file(nouveau_brief)
        raise
    if ancien_brief and ((brief and brief.filename) or brief_url):
        remove_project_file(ancien_brief)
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
    fichiers = [projet.brief_storage_name]
    fichiers.extend(
        rendu.stockage_fichier
        for etape in projet.etapes
        for rendu in etape.rendus
    )
    db.session.delete(projet)
    db.session.commit()
    for storage_name in fichiers:
        remove_project_file(storage_name)
    flash(f"Projet '{titre}' supprimé avec succès.", "success")
    return redirect(request.referrer or url_for("projects.mes_devoirs"))
