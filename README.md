Application de Supervision Memotec CX900s

Cette application web professionnelle permet de superviser les équipements Memotec CX900s utilisés dans les communications aéronautiques (sol-sol, sol-bord), de façon automatisée et graphiquement claire, sans taper manuellement les commandes.

🧰 Fonctionnalités principales


Supervision en temps réel

Envoi de commandes via Telnet, analyse intelligente des réponses

Historique des analyses

Insertion des logs en base MySQL

Analyse automatisée avec IA

Interprétation des résultats (OK, Erreur, Attention)

Interface Web moderne (Chart.js)

Dashboard avec graphiques, tables, statistiques

Tâches planifiées (30 min)

Relance automatique des commandes toutes les 30 minutes

Mode simulation

Mode hors-ligne pour tester l'interface sans Memotec

Authentification JWT

Connexion sécurisée utilisateur/admin

Double interface : client / admin

Interface différente selon le rôle

📁 Structure des fichiers
memotec-supervision/
├── backend/
│   ├── main.py                # API principale (FastAPI)
│   ├── auth.py                # Login, vérification JWT
│   ├── telnet_client.py       # Connexion au Memotec via Telnet
│   ├── analyseurs.py          # Analyse des réponses Memotec
│   ├── simulate_all.py        # Exécution automatique ou test local
│   ├── database.py            # Connexion à la base et opérations MySQL
│   ├── create_user.py         # Création manuelle d’un utilisateur
│   └── .env                   # Variables d'environnement (MySQL, Telnet)
│
├── frontend/
│   ├── login.html             # Formulaire de connexion
│   ├── index.html             # Dashboard utilisateur
│   └── admin.html             # Interface d’administration
│
├── simulations/               # Fichiers .txt pour les réponses simulées
├── requirements.txt           # Liste des dépendances Python

 Configuration (.env)

 MEMOTEC_IP=192.168.10.101
MEMOTEC_PORT=23
MEMOTEC_USER=supervisor
MEMOTEC_PASS=motdepasse

DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=memotec_db

 Lancer le projet

1. Activer ton environnement : conda activate memotecenv

conda activate memotecenv

2. Lancer FastAPI

cd backend
uvicorn main:app --reload

3. Accéder à l’interface :

http://127.0.0.1:8000/docs (Swagger)

Ouvrir frontend/index.html ou login.html

🔐 Ajouter un utilisateur (admin/client)

Lance le fichier create_user.py pour ajouter un utilisateur sécurisé (bcrypt) :

python create_user.py

📊 Exemple d'analyse générée automatiquement

Commande

Port

État

Commentaire

vchnlstat

8.1

OK

Port actif et recevant des paquets

frpvc

N/A

Erreur

DLCI inactif

 Remarques finales

Tu peux désactiver le SIMULATION_MODE dans main.py pour le déploiement en réseau réel.

Tu peux programmer des alertes (notif mail/SMS) si erreurs récurrentes.

