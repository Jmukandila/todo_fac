# 🎓 ECE Project Hub &bull; Plateforme Collaborative des Projets ECE Paris

Application web institutionnelle conçue pour les élèves-ingénieurs et enseignants de l'**ECE Paris**, permettant de piloter visuellement les projets de majeure, transversaux et livrables de promotion, d'aligner les équipes agiles et de centraliser les ressources techniques.

---

## 🚀 Fonctionnalités Clés

- **Tableau Kanban Agile (4 flux)** : *À faire*, *En cours*, *En revue / Test*, *Terminé* avec priorités, assignations et dates limites.
- **Hub des Livrables Techniques** : Accès direct en 1 clic aux dépôts **GitLab ECE / GitHub**, aux partages **Teams / OneDrive** et date limite de soutenance.
- **Rôle Enseignant / Tuteur** : Supervision et évaluation en lecture seule pour les professeurs sans perturber le tableau des étudiants.
- **Organisation Académique ECE** : Filtres par promotions (**ING1, ING2, ING3, Bachelor, MSc**) et par majeures (**Cybersécurité, Data & IA, Systèmes Embarqués, Cloud, Santé, Finance, Énergie**).
- **Synchronisation Outlook / iCal** : Export en 1 clic d'un fichier `.ics` pour synchroniser les jalons et deadlines avec l'agenda Office 365.
- **Journal d'Activité (Audit Trail)** : Historique horodaté des actions pour une transparence totale au sein de l'équipe.
- **Sécurité & Intégration ECE** : Protection CSRF globale, validation stricte, architecture prête pour le SSO Microsoft 365 (Entra ID).
- **Activation des comptes** : Code de confirmation envoyé par e-mail, valable 10 minutes, avec limitation des tentatives et renvoi temporisé.
- **Réinitialisation du mot de passe** : Lien ECE à usage unique, envoyé par e-mail et valable 30 minutes.
- **Accueil public ECE** : Page de bienvenue avec accès direct à la connexion, adaptée aux mobiles.
- **Suppression du compte** : Suppression après confirmation du mot de passe ; les projets administrés sont transférés à un autre compte ECE vérifié choisi par l'utilisateur.

---

## 🛠️ Stack Technique

- **Backend** : Python 3.11+, Flask (Architecture modulaire en Blueprints)
- **Base de données** : PostgreSQL en production / SQLite en développement (migration automatique douce du schéma)
- **Sécurité** : Flask-Login, Flask-WTF (CSRF), hachage Werkzeug sécurisé (PBKDF2/SHA256)
- **Calendrier & Intégrations** : `icalendar` (génération de flux `.ics` Outlook/Apple Calendar)
- **Emailing** : Service Posta avec notifications stylisées aux couleurs de l'ECE Paris
- **Frontend** : Jinja2, Tailwind CSS (Palette officielle ECE Navy & Sky Blue), Lucide Icons
- **Conteneurisation & Production** : Docker, Docker Compose, Gunicorn, Nginx

---

## 📁 Structure du Projet

```text
todo_fac/
├── app/                        # Application modulaire
│   ├── __init__.py             # Factory pattern create_app() & extensions
│   ├── models.py               # Modèles SQLAlchemy & migrations automatiques
│   └── routes/
│       ├── auth.py             # Authentification, inscription & profil ECE
│       ├── projects.py         # Gestion des projets, Kanban & export iCal
│       ├── tasks.py            # Cycle de vie des tâches
│       ├── collaborators.py    # Invitations, rôles membres & tuteurs
│       └── helpers.py          # Permissions & journal d'audit
├── services/
│   ├── calendar.py             # Générateur iCalendar (.ics) pour Outlook
│   └── posta.py                # Service d'envoi d'emails transactionnels
├── templates/                  # Templates Jinja2 stylisés ECE Paris
│   ├── base.html               # Layout global, navbar ECE & protection CSRF
│   ├── index.html              # Tableau de bord & filtres académiques
│   ├── detail_devoir.html      # Espace projet Kanban & livrables
│   ├── creer_devoir.html       # Formulaire de création de projet
│   ├── mes_devoirs.html        # Projets administrés
│   ├── devoirs_partages.html   # Projets partagés & invitations
│   ├── collaborateurs.html     # Annuaire d'équipe & tuteurs
│   ├── profil.html             # Profil étudiant & choix de promo/majeure
│   ├── welcome.html            # Accueil public et connexion
│   ├── activate.html           # Confirmation de l'adresse e-mail
│   ├── request_password_reset.html # Demande de réinitialisation
│   ├── reset_password.html     # Choix du nouveau mot de passe
│   ├── login.html              # Connexion standard
│   └── register.html           # Inscription avec choix promo/majeure
├── Dockerfile                  # Image Docker de production (non-root appuser)
├── docker-compose.yml          # Stack complète Flask + PostgreSQL
├── DEPLOYMENT.md               # Guide de déploiement en ligne & serveurs ECE
├── DOSSIER_PRESENTATION_ECE.md # Dossier de présentation pour la Directrice
├── config.py                   # Configurations Dev / Prod
├── app.py                      # Point d'entrée de développement
├── wsgi.py                     # Point d'entrée WSGI de production (Gunicorn)
└── requirements.txt            # Dépendances Python
```

---

## 💻 Démarrage Local Rapide

1. **Activer l'environnement virtuel :**
   ```bash
   source venv/bin/activate
   ```

2. **Installer les dépendances :**
   ```bash
   pip install -r requirements.txt
   ```

3. **Lancer le serveur :**
   ```bash
   python3 app.py
   ```
   L'application est accessible à l'adresse : `http://127.0.0.1:5000`

### Activation et e-mails

Après l'inscription, un code à 6 chiffres est envoyé à l'adresse saisie. Il expire au bout de 10 minutes ; cinq codes incorrects au maximum sont acceptés par code, et un délai d'une minute s'applique entre deux renvois.

Depuis la connexion, le lien « Mot de passe oublié ? » envoie un lien de réinitialisation à usage unique, valable 30 minutes. La réponse affichée ne révèle pas si l'adresse existe. En développement sans clé Posta, le lien de test est écrit dans les journaux locaux de l'application.

Configurez l'envoi réel dans le fichier `.env` avec `POSTA_API_KEY`, `POSTA_API_URL` et `POSTA_FROM_EMAIL` (voir `.env.example`). En développement, sans clé Posta, le code est simulé et inscrit dans les journaux de l'application ; en production, une clé Posta est nécessaire pour envoyer le message.

---

## 🐳 Déploiement Docker en 1 ligne

Pour déployer avec PostgreSQL en production :
```bash
docker compose up -d --build
```
Consultez le guide complet [DEPLOYMENT.md](file:///home/josh-kaninda/Projects%20ece/todo_fac/DEPLOYMENT.md) pour la configuration avec nom de domaine et certificat SSL HTTPS Let's Encrypt.

---

## 📄 Dossier Institutionnel

Consultez le [DOSSIER_PRESENTATION_ECE.md](file:///home/josh-kaninda/Projects%20ece/todo_fac/DOSSIER_PRESENTATION_ECE.md) contenant la proposition formelle, l'analyse d'impact et la stratégie de déploiement pilote à présenter à la Direction de l'ECE Paris.
