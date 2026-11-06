from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(30), default="etudiant")  # 'etudiant', 'enseignant', 'admin'
    promotion = db.Column(db.String(50), nullable=True)  # ex: 'ING1', 'ING2', 'ING3', 'Bachelor', 'MSc'
    majeure = db.Column(db.String(100), nullable=True)  # ex: 'Cybersécurité', 'Data & IA', etc.
    date_creation = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    email_verified = db.Column(db.Boolean, nullable=False, default=True, server_default=text("TRUE"))
    activation_code_hash = db.Column(db.String(64), nullable=True)
    activation_expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    activation_attempts = db.Column(db.Integer, nullable=False, default=0, server_default=text("0"))
    activation_sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    password_reset_token_hash = db.Column(db.String(64), nullable=True)
    password_reset_expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    password_reset_sent_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Relations
    projets_administres = db.relationship(
        "Projet", backref="admin", lazy=True, cascade="all, delete-orphan",
        foreign_keys="Projet.admin_id",
    )
    participations = db.relationship(
        "Invitation", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    @property
    def is_ece_student(self):
        return self.email.endswith("@edu.ece.fr")

    @property
    def is_ece_staff(self):
        return self.email.endswith("@ece.fr") or self.email.endswith("@omneseducation.com")

    def __repr__(self):
        return f"<User {self.nom} ({self.email})>"


class Projet(db.Model):
    __tablename__ = "projet"

    id = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    date_creation = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Métadonnées académiques ECE
    promotion = db.Column(db.String(50), nullable=True)  # 'ING1', 'ING2', 'ING3', 'Bachelor', 'MSc'
    majeure = db.Column(db.String(100), nullable=True)  # 'Cybersécurité', 'Data & IA', 'Systèmes Embarqués'...
    matiere = db.Column(db.String(100), nullable=True)  # ex: 'Projet Transversal', 'Algorithmique'
    depot_git = db.Column(db.String(255), nullable=True)  # URL GitLab ECE / GitHub
    lien_drive = db.Column(db.String(255), nullable=True)  # URL Teams / OneDrive / Notion
    date_rendu = db.Column(db.Date, nullable=True)  # Date limite du rendu final
    brief_filename = db.Column(db.String(255), nullable=True)
    brief_storage_name = db.Column(db.String(36), nullable=True, unique=True)
    brief_url = db.Column(db.String(2048), nullable=True)
    brief_uploaded_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    brief_uploaded_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Relations
    invitations = db.relationship(
        "Invitation", backref="projet", lazy=True, cascade="all, delete-orphan"
    )
    activites = db.relationship(
        "JournalActivite", backref="projet", lazy=True, cascade="all, delete-orphan",
        order_by="JournalActivite.date_action.desc()"
    )
    etapes = db.relationship(
        "Etape", backref="projet", lazy=True, cascade="all, delete-orphan",
        order_by="Etape.ordre, Etape.id"
    )

    @property
    def total_taches(self):
        return len(self.taches)

    @property
    def taches_terminees(self):
        return len([t for t in self.taches if t.statut == "termine"])

    @property
    def taches_en_revue(self):
        return len([t for t in self.taches if t.statut == "en_revue"])

    @property
    def taches_en_cours(self):
        return len([t for t in self.taches if t.statut == "en_cours"])

    @property
    def taches_a_faire(self):
        return len([t for t in self.taches if t.statut == "a_faire"])

    @property
    def pourcentage_progression(self):
        if not self.taches:
            return 0
        return int(round((self.taches_terminees / len(self.taches)) * 100))

    def membres_actifs(self):
        """Retourne les membres pouvant recevoir des tâches : admin + invités acceptés."""
        membres = [self.admin]
        for inv in self.invitations:
            if inv.statut == "accepte" and inv.user not in membres:
                membres.append(inv.user)
        return membres

    def tuteurs(self):
        """Retourne les tuteurs ou enseignants associés en supervision."""
        return [inv.user for inv in self.invitations if inv.statut == "accepte" and inv.role == "tuteur"]

    def __repr__(self):
        return f"<Projet {self.titre}>"


class Invitation(db.Model):
    __tablename__ = "invitation"

    id = db.Column(db.Integer, primary_key=True)
    projet_id = db.Column(db.Integer, db.ForeignKey("projet.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    statut = db.Column(db.String(20), default="en_attente")  # 'en_attente', 'accepte', 'refuse'
    role = db.Column(db.String(20), default="membre")  # 'membre', 'tuteur'
    date_invitation = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Invitation Projet:{self.projet_id} User:{self.user_id} ({self.statut})>"


class Tache(db.Model):
    __tablename__ = "tache"

    id = db.Column(db.Integer, primary_key=True)
    projet_id = db.Column(db.Integer, db.ForeignKey("projet.id"), nullable=False)
    titre = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    statut = db.Column(db.String(30), default="a_faire")  # 'a_faire', 'en_cours', 'en_revue', 'termine'
    priorite = db.Column(db.String(20), default="moyenne")  # 'basse', 'moyenne', 'haute'
    date_echeance = db.Column(db.Date, nullable=True)
    statut_affectation = db.Column(
        db.String(20), nullable=False, default="accepte", server_default="accepte"
    )

    # Auteur et assignation
    createur_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    assigne_a_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    date_creation = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    date_mise_a_jour = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relations
    projet = db.relationship(
        "Projet",
        backref=db.backref("taches", lazy=True, cascade="all, delete-orphan", order_by="Tache.date_creation.desc()"),
    )
    createur = db.relationship("User", foreign_keys=[createur_id], backref="taches_creees")
    assigne_a = db.relationship("User", foreign_keys=[assigne_a_id], backref="taches_assignees")

    def __repr__(self):
        return f"<Tache {self.titre} ({self.statut})>"


class Notification(db.Model):
    __tablename__ = "notification"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tache.id", ondelete="SET NULL"), nullable=True)
    message = db.Column(db.String(500), nullable=False)
    date_creation = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    date_lue = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("User", backref=db.backref("notifications", lazy=True, cascade="all, delete-orphan"))
    task = db.relationship("Tache", backref=db.backref("notifications", lazy=True))

    def __repr__(self):
        return f"<Notification User:{self.user_id} {self.message}>"


class Etape(db.Model):
    __tablename__ = "etape"

    id = db.Column(db.Integer, primary_key=True)
    projet_id = db.Column(db.Integer, db.ForeignKey("projet.id"), nullable=False, index=True)
    titre = db.Column(db.String(150), nullable=False)
    consigne = db.Column(db.Text, nullable=True)
    date_echeance = db.Column(db.Date, nullable=True)
    ordre = db.Column(db.Integer, nullable=False, default=0)
    date_creation = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    rendus = db.relationship(
        "VersionRendu", backref="etape", lazy=True, cascade="all, delete-orphan",
        order_by="VersionRendu.numero"
    )

    @property
    def derniere_version(self):
        return self.rendus[-1] if self.rendus else None

    @property
    def en_retard(self):
        if not self.date_echeance or self.date_echeance >= datetime.now(timezone.utc).date():
            return False
        derniere = self.derniere_version
        if not derniere:
            return True
        if derniere.statut == "valide":
            return False
        if derniere.statut == "soumis":
            return derniere.date_creation.date() > self.date_echeance
        return True

    @property
    def statut(self):
        derniere = self.derniere_version
        if derniere:
            return derniere.statut
        if self.en_retard:
            return "en_retard"
        return "a_faire"

    def __repr__(self):
        return f"<Etape {self.titre} ({self.statut})>"


class VersionRendu(db.Model):
    __tablename__ = "version_rendu"

    id = db.Column(db.Integer, primary_key=True)
    etape_id = db.Column(db.Integer, db.ForeignKey("etape.id"), nullable=False, index=True)
    numero = db.Column(db.Integer, nullable=False)
    auteur_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    nom_fichier = db.Column(db.String(255), nullable=True)
    stockage_fichier = db.Column(db.String(36), nullable=True, unique=True)
    lien_externe = db.Column(db.String(2048), nullable=True)
    reponse = db.Column(db.Text, nullable=True)
    statut = db.Column(db.String(20), nullable=False, default="brouillon")
    commentaire_tuteur = db.Column(db.Text, nullable=True)
    relecteur_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    date_relecture = db.Column(db.DateTime(timezone=True), nullable=True)
    date_creation = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    auteur = db.relationship("User", foreign_keys=[auteur_id])
    relecteur = db.relationship("User", foreign_keys=[relecteur_id])
    __table_args__ = (
        db.UniqueConstraint("etape_id", "numero", name="uq_version_rendu_etape_numero"),
    )

    def __repr__(self):
        return f"<VersionRendu Etape:{self.etape_id} v{self.numero} ({self.statut})>"


class JournalActivite(db.Model):
    __tablename__ = "journal_activite"

    id = db.Column(db.Integer, primary_key=True)
    projet_id = db.Column(db.Integer, db.ForeignKey("projet.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    date_action = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User")

    def __repr__(self):
        return f"<JournalActivite Projet:{self.projet_id} {self.action}>"


def safe_migrate_schema(engine):
    """
    Migration douce automatique pour préserver la base SQLite existante :
    ajoute les nouvelles colonnes si elles n'existent pas encore.
    """
    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()

    # Mises à jour de la table 'user'
    if "user" in existing_tables:
        user_cols = [c["name"] for c in inspector.get_columns("user")]
        with engine.begin() as conn:
            if "role" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN role VARCHAR(30) DEFAULT 'etudiant'"))
            if "promotion" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN promotion VARCHAR(50)"))
            if "majeure" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN majeure VARCHAR(100)"))
            if "email_verified" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT TRUE"))
            if "activation_code_hash" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN activation_code_hash VARCHAR(64)"))
            if "activation_expires_at" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN activation_expires_at TIMESTAMP"))
            if "activation_attempts" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN activation_attempts INTEGER NOT NULL DEFAULT 0"))
            if "activation_sent_at" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN activation_sent_at TIMESTAMP"))
            if "password_reset_token_hash" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN password_reset_token_hash VARCHAR(64)"))
            if "password_reset_expires_at" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN password_reset_expires_at TIMESTAMP"))
            if "password_reset_sent_at" not in user_cols:
                conn.execute(text("ALTER TABLE user ADD COLUMN password_reset_sent_at TIMESTAMP"))

    # Mises à jour de la table 'projet'
    if "projet" in existing_tables:
        projet_cols = [c["name"] for c in inspector.get_columns("projet")]
        with engine.begin() as conn:
            if "promotion" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN promotion VARCHAR(50)"))
            if "majeure" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN majeure VARCHAR(100)"))
            if "matiere" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN matiere VARCHAR(100)"))
            if "depot_git" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN depot_git VARCHAR(255)"))
            if "lien_drive" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN lien_drive VARCHAR(255)"))
            if "date_rendu" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN date_rendu DATE"))
            if "brief_filename" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN brief_filename VARCHAR(255)"))
            if "brief_storage_name" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN brief_storage_name VARCHAR(36)"))
            if "brief_url" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN brief_url VARCHAR(2048)"))
            if "brief_uploaded_by_id" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN brief_uploaded_by_id INTEGER REFERENCES user(id)"))
            if "brief_uploaded_at" not in projet_cols:
                conn.execute(text("ALTER TABLE projet ADD COLUMN brief_uploaded_at TIMESTAMP"))

    if "tache" in existing_tables:
        task_cols = [c["name"] for c in inspector.get_columns("tache")]
        if "statut_affectation" not in task_cols:
            with engine.begin() as conn:
                conn.execute(text(
                    "ALTER TABLE tache ADD COLUMN statut_affectation "
                    "VARCHAR(20) NOT NULL DEFAULT 'accepte'"
                ))

    # Mises à jour de la table 'invitation'
    if "invitation" in existing_tables:
        invit_cols = [c["name"] for c in inspector.get_columns("invitation")]
        with engine.begin() as conn:
            if "role" not in invit_cols:
                conn.execute(text("ALTER TABLE invitation ADD COLUMN role VARCHAR(20) DEFAULT 'membre'"))
