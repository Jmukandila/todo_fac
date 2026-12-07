# Guide de déploiement & mise en ligne &bull; TodoFac

Ce guide détaille deux scénarios de déploiement :
1. **Déploiement immédiat sur votre domaine de test** (VPS distant avec Docker et HTTPS automatique).
2. **Déploiement sur une infrastructure institutionnelle privée**.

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
git clone <votre-depot-git> /opt/todofac
cd /opt/todofac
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
RESTRICT_EMAIL_DOMAIN=false # mettre à true uniquement si les domaines autorisés sont configurés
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
2. Créez la configuration Nginx `/etc/nginx/sites-available/todofac` :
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
   sudo ln -s /etc/nginx/sites-available/todofac /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```
4. Obtenez le certificat HTTPS gratuit en 1 commande :
   ```bash
   sudo certbot --nginx -d votre-domaine.com -d www.votre-domaine.com
   ```
   Votre plateforme est accessible mondialement en **`https://votre-domaine.com`** avec cadenas vert !

---

## Scénario 2 : Déploiement sur une infrastructure privée

Pour l'équipe en charge de l'infrastructure :

- **Conteneurisation standard** : L'image `Dockerfile` respecte les normes de sécurité (utilisateur non-root `appuser`, pas de binaires inutiles, base légère Python Debian slim).
- **Base de données** : Compatible avec les instances PostgreSQL managées via `DATABASE_URL`.
- **Authentification fédérée** : Un fournisseur d'identité compatible peut être configuré selon les besoins de l'organisation.
- **Ressources requises** :
  - CPU : 1 vCPU suffisant pour 1 000 connexions quotidiennes.
  - RAM : 1 Go à 2 Go (Gunicorn + workers + Postgres).
  - Disque : 10 Go SSD.
