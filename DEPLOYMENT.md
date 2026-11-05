# Guide de Déploiement & Mise en Ligne &bull; ECE Project Hub

Ce guide détaille deux scénarios de déploiement :
1. **Déploiement immédiat sur votre domaine de test** (VPS distant avec Docker et HTTPS automatique).
2. **Déploiement institutionnel sur les serveurs de l'ECE Paris** (DSI / infrastructure OMNES).

---

## Scénario 1 : Déploiement sur votre nom de domaine de test

### Pré-requis
- Un serveur VPS (Ubuntu / Debian / AlmaLinux chez OVH, Hetzner, Scaleway, DigitalOcean ou AWS).
- Docker et Docker Compose installés :
  ```bash
  sudo apt update && sudo apt install -y docker.io docker-compose-plugin
  ```
- Un nom de domaine dont la zone DNS (enregistrement `A`) pointe vers l'adresse IP de votre VPS.

### 1. Cloner le projet sur votre VPS
```bash
git clone <votre-depot-git> /opt/ece-project-hub
cd /opt/ece-project-hub
```

### 2. Configurer les variables d'environnement
Copiez le modèle d'environnement :
```bash
cp .env.example .env
```
Éditez le fichier `.env` :
```env
FLASK_ENV=production
SECRET_KEY=generer_une_chaine_aleatoire_securisee
RESTRICT_EMAIL_DOMAIN=false # mettre à true si vous testez uniquement avec des adresses @edu.ece.fr
POSTA_API_KEY=votre_cle_posta
```

### 3. Lancer l'application avec Docker Compose
```bash
docker compose up -d --build
```
L'application démarre sur le port `5000` et la base PostgreSQL est automatiquement initialisée et sécurisée.

### 4. Configurer Nginx & HTTPS (Certificat SSL Gratuit Let's Encrypt)

1. Installez Nginx et Certbot sur le VPS :
   ```bash
   sudo apt install -y nginx certbot python3-certbot-nginx
   ```
2. Créez la configuration Nginx `/etc/nginx/sites-available/ece-hub` :
   ```nginx
   server {
       server_name votre-domaine.com www.votre-domaine.com;

       location / {
           proxy_pass http://127.0.0.1:5000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
3. Activez le site et testez la syntaxe :
   ```bash
   sudo ln -s /etc/nginx/sites-available/ece-hub /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```
4. Obtenez le certificat HTTPS gratuit en 1 commande :
   ```bash
   sudo certbot --nginx -d votre-domaine.com -d www.votre-domaine.com
   ```
   Votre plateforme est accessible mondialement en **`https://votre-domaine.com`** avec cadenas vert !

---

## Scénario 2 : Déploiement sur les serveurs de l'ECE Paris (DSI)

Pour l'équipe infrastructure / DSI de l'ECE :

- **Conteneurisation standard** : L'image `Dockerfile` respecte les normes de sécurité (utilisateur non-root `appuser`, pas de binaires inutiles, base légère Python Debian slim).
- **Base de données** : Compatible avec les instances PostgreSQL managées de l'école via `DATABASE_URL`.
- **SSO Microsoft Entra ID (Azure AD)** : La DSI peut enregistrer l'application dans le portail Azure ECE (`App Registrations`) et injecter les identifiants Client ID / Tenant ID pour activer la connexion avec les comptes Office 365 de l'école.
- **Ressources requises** :
  - CPU : 1 vCPU suffisant pour 1 000 connexions quotidiennes.
  - RAM : 1 Go à 2 Go (Gunicorn + workers + Postgres).
  - Disque : 10 Go SSD.
