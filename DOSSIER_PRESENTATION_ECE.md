# Dossier de Présentation &bull; ECE Project Hub
### Proposition d'une plateforme souveraine de gestion collaborative des projets d'ingénieurs pour l'ECE Paris

**Auteur :** Josh Kaninda &bull; Étudiant Ingénieur ECE Paris  
**Destinataires :** Direction Générale de l'ECE Paris &bull; Direction des Études &bull; DSI ECE  
**Date :** Novembre 2026  
**Statut du projet :** PoC opérationnel &bull; Prêt pour phase pilote  

---

## 1. Résumé Exécutif (Executive Summary)

Au cours de leur cursus à l'ECE (Cycle Préparatoire, Cycle Ingénieur ING1/ING2/ING3, Bachelors et MSc), les étudiants réalisent chaque semestre de nombreux **projets en équipe** : Projets Transversaux, Projets Majeure, TPs de groupe, projets associatifs et hackathons.

Aujourd'hui, ces groupes d'ingénieurs utilisent des outils dispersés et non institutionnels (groupes WhatsApp informels, Trello personnels, Discord, Notion fragmentés), ce qui entraîne :
- Une perte d'informations et des retards sur les jalons de livrables.
- Une absence totale de visibilité pour les enseignants et tuteurs de projets sur l'avancement réel et la contribution de chaque étudiant.
- Des problématiques de souveraineté des données et de non-conformité RGPD.

**ECE Project Hub** est une plateforme web conçue par et pour les élèves-ingénieurs de l'ECE, hébergeable sur les serveurs de l'école, interconnectée à l'écosystème Microsoft 365, permettant de piloter visuellement les projets, d'aligner les équipes et de valoriser le travail d'ingénierie.

---

## 2. Les Défis Résolus

| Situation Actuelle | Apport d'ECE Project Hub |
| :--- | :--- |
| **Dispersion des canaux** : Liens de code (Git), dossiers partagés (Teams/Drive) et consignes sont éparpillés. | **Hub centralisé** : Chaque projet rassemble en 1 clic le dépôt Git, le dossier Teams et la date de soutenance. |
| **Suivi opaque des contributions** : *"Qui a réellement travaillé dans le groupe ?"* | **Mesure d'implication & Audit Trail** : Jauges de progression individuelles et historique d'activité horodaté. |
| **Gestion des deadlines** : Oublis fréquents de jalons intermédiaires. | **Synchronisation Calendrier Outlook** : Export iCal natif pour intégrer les échéances dans l'agenda Office 365. |
| **Données hébergées à l'étranger** : Utilisation de services SaaS tiers hors de contrôle de l'école. | **Souveraineté & RGPD** : Déploiement sur l'infrastructure ECE, données maîtrisées et sécurisées. |

---

## 3. Fonctionnalités Clés Développées

### A. Espace de Travail & Kanban d'Ingénierie
- Tableau Kanban à 4 flux adapté aux méthodes agiles enseignées à l'ECE :
  1. **À faire** (Backlog)
  2. **En cours** (Développement / Rédaction)
  3. **En revue** (Validation par les pairs ou relecture de code)
  4. **Terminé** (Livrable validé)
- Affectation nominative des tâches, gestion des priorités (Basse, Moyenne, Urgente) et dates d'échéance.

### B. Hub des Livrables Techniques
- Intégration directe des URLs des dépôts **GitLab ECE / GitHub**.
- Intégration des liens vers les partages **Teams / OneDrive / SharePoint** de l'école.
- Affichage du compte à rebours avant la date de rendu ou la soutenance.

### C. Rôle Enseignant / Tuteur de Projet
- Possibilité pour un groupe d'inviter son professeur référent avec le rôle **"Tuteur"** :
  - Consultation en direct de la progression de l'équipe (sans polluer le tableau de travail).
  - Accès immédiat aux livrables et au code sans devoir relancer les étudiants par email.

### D. Organisation par Promotion & Majeure
- Catégorisation officielle : **ING1, ING2, ING3, Bachelor, MSc**.
- Filtres par spécialités : **Cybersécurité, Data & IA, Systèmes Embarqués, Cloud & Réseaux, Santé & Tech, Énergie, Finance**.

---

## 4. Garanties Techniques & Sécurité pour la DSI ECE

La plateforme a été pensée dès le départ pour une intégration fluide avec la Direction des Systèmes d'Information :

1. **Architecture Modulaire (Python / Flask / PostgreSQL)** :
   - Découpage en Blueprints indépendants (Auth, Projets, Tâches, Collaborateurs, API).
   - Base de données PostgreSQL avec indexation optimisée pour des milliers d'utilisateurs simultanés.
2. **Prête pour le SSO Microsoft 365 (Entra ID / Azure AD)** :
   - Interfaçage prévu pour authentifier les utilisateurs directement avec leur identifiant `@edu.ece.fr`.
3. **Sécurité Web Stricte** :
   - Protection anti-CSRF active sur 100 % des formulaires (`Flask-WTF`).
   - Hachage de mots de passe conforme aux recommandations ANSSI (PBKDF2/Werkzeug).
   - Cookies de session sécurisés (`HttpOnly`, `Secure`, `SameSite=Lax`).
4. **Conteneurisation Docker Clé en Main** :
   - `Dockerfile` durci avec exécution sous utilisateur non-root (`appuser`).
   - `docker-compose.yml` prêt pour déploiement en 1 ligne sur les serveurs Linux ou Kubernetes de l'école.

---

## 5. Proposition de Déploiement : Phase Pilote

Plutôt qu'un basculement global immédiat, nous préconisons une démarche pragmatique et rassurante en 3 étapes :

```mermaid
flowchart LR
    P1["Étape 1 : Démo Live & Validation Technique<br/>(DSI & Direction des Études)"] --> P2["Étape 2 : Promotion Pilote<br/>(1 promo / 1 majeure - ex: ING2)"]
    P2 --> P3["Étape 3 : Généralisation Campus<br/>(Paris Eiffel & autres campus)"]
```

1. **Étape 1 : Démonstration live (30 minutes)**
   - Présentation de la plateforme en ligne sur le domaine de test.
   - Revue de conformité et validation des prérequis avec la DSI.
2. **Étape 2 : Projet Pilote sur 1 Semestre**
   - Test grandeur nature sur une cohorte ciblée (par exemple une majeure de l'ECE ou les projets transversaux ING2, ~100 à 200 étudiants).
   - Questionnaire de satisfaction auprès des étudiants et des professeurs tuteurs.
3. **Étape 3 : Déploiement institutionnel complet**
   - Migration sur l'infrastructure ECE et communication officielle dans la vie étudiante.

---

## 6. Prochaines Étapes Suggérées

- [ ] Programmer un échange de 20 minutes avec la Direction pour une démonstration de l'outil en situation réelle.
- [ ] Mettre en relation avec l'équipe technique DSI pour valider les modalités d'hébergement.
- [ ] Lancer la session de test sur le serveur de pré-production.
