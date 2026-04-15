

# Fichier server.py ou simulation_server.py
import os
import json
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.staticfiles import StaticFiles # Utiliser starlette.staticfiles directement
from pydantic import BaseModel

# Imports pour le planificateur (scheduler)
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import atexit

# Assurez-vous que ces imports sont corrects et que les modules existent
from auth import get_current_user, authenticate_user, create_access_token, get_db_manager
from database import DatabaseManager # Gardez cet import pour les types hints
from analyser_et_inserer import analyser_et_inserer

app = FastAPI()

# --- Modèles Pydantic ---
class CommandRequest(BaseModel):
    command: str

class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "superviseur"

class SchedulerInterval(BaseModel): # Nouveau modèle pour l'intervalle du scheduler
    seconds: int

# --- GESTION DU MODE SIMULATION / PLANIFICATEUR ---
SIMULATION_MODE_ENABLED = True

def run_scheduled_analysis():
    """
    Fonction exécutée par le planificateur.
    Elle déclenche l'analyse des fichiers de réponse si le mode simulation est activé.
    """
    global SIMULATION_MODE_ENABLED
    # Créer une nouvelle instance de DatabaseManager pour la tâche planifiée
    # Cela évite les problèmes de connexion globale dans un thread séparé et assure une connexion propre.
    db_manager_scheduler = DatabaseManager()
    try:
        if not db_manager_scheduler.connect():
            print("❌ Impossible de se connecter à la base de données pour la tâche planifiée.")
            return # Sortir si la connexion échoue
            
        if SIMULATION_MODE_ENABLED:
            print(f"⏰ [{datetime.now()}] Lancement automatique de l'analyse des données simulées...")
            try:
                analyser_et_inserer() # Cette fonction lira les fichiers du dossier 'reponses'
                # Enregistrez l'événement dans l'historique d'analyse
                db_manager_scheduler.log_simulation_event("Analyse Automatique", "SUCCESS", "Analyse automatique terminée.")
                print(f"✅ [{datetime.now()}] Analyse automatique des données simulées terminée avec succès.")
            except Exception as e:
                db_manager_scheduler.log_simulation_event("Analyse Automatique", "ERROR", f"Erreur: {e}")
                print(f"❌ [{datetime.now()}] Erreur lors de l'analyse automatique des données simulées : {e}")
        else:
            print(f"⏸️ [{datetime.now()}] Analyse automatique en pause (mode simulation désactivé).")
    finally:
        db_manager_scheduler.close() # S'assurer que la connexion est fermée

# Initialisation et démarrage du planificateur
scheduler = BackgroundScheduler()
scheduler.start()

# Ajout de la tâche planifiée (par exemple, toutes les 30 minutes par défaut)
scheduler.add_job(
    run_scheduled_analysis,
    trigger=IntervalTrigger(minutes=30), # Intervalle par défaut
    id='scheduled_analysis',
    name='Analyse automatique des données Memotec',
    replace_existing=True
)

# S'assurer que le planificateur s'arrête proprement à la sortie de l'application
atexit.register(lambda: scheduler.shutdown())

# --- CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- ROUTES API ---

@app.get("/api/dashboard")
def get_dashboard_data(current_user: dict = Depends(get_current_user), db: DatabaseManager = Depends(get_db_manager)):
    """
    Récupère les données pour le tableau de bord global.
    L'état global de l'équipement est dérivé des logs récents.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé au dashboard")

    all_recent_logs = db.get_logs(limit=200) # Utilise l'instance db injectée

    latest_port_status = {}
    for log in all_recent_logs:
        key = f"{log['nom_commande']}_{log['port_identifier']}"
        # Les timestamps sont déjà des chaînes ISO grâce à database.py
        log_timestamp_str = log['timestamp'] 
        log_timestamp = datetime.fromisoformat(log_timestamp_str) # Convertir pour la comparaison

        if key not in latest_port_status or log_timestamp > datetime.fromisoformat(latest_port_status[key]['timestamp']):
            latest_port_status[key] = log

    global_etat = "OK"
    global_commentaire = "Tous les services sont opérationnels."
    
    for key, log in latest_port_status.items():
        if log['etat_calcule'] == "ERREUR":
            global_etat = "ERREUR"
            global_commentaire = "Des erreurs critiques ont été détectées sur un ou plusieurs services."
            break
        elif log['etat_calcule'] == "ATTENTION" and global_etat != "ERREUR":
            global_etat = "ATTENTION"
            global_commentaire = "Des avertissements ont été détectés sur un ou plusieurs services."

    sysinfo_data = db.get_latest_supervision_log_for_command("sysinfo")
    module_data = db.get_latest_supervision_log_for_command("module")
    vrping_data = db.get_latest_supervision_log_for_command("vrping")

    return {
        "global_status": {
            "etat": global_etat,
            "commentaire": global_commentaire,
            "horodatage": datetime.now().isoformat() # L'horodatage ici est pour le status global de la réponse API
        },
        "sysinfo": sysinfo_data.get("analyse_json") if sysinfo_data else {},
        "module": module_data.get("analyse_json") if module_data else {},
        "vrping": vrping_data.get("analyse_json") if vrping_data else {},
        "erreurs_recentes": db.get_logs(etat="ERREUR", limit=10),
        "attentions_recentes": db.get_logs(etat="ATTENTION", limit=10),
        "logs_recents": db.get_logs(limit=10)
    }

@app.get("/api/status/{type_commande}")
def get_status_by_command_type(type_commande: str, current_user: dict = Depends(get_current_user), db: DatabaseManager = Depends(get_db_manager)):
    """
    Récupère le dernier état pour chaque port/entité d'un type de commande donné.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé")
    
    latest_statuses = db.get_latest_port_status_by_type(type_commande)
    return JSONResponse(content=latest_statuses)

@app.get("/api/history/{nom_commande}/{port_identifier}")
def get_port_history(nom_commande: str, port_identifier: str, current_user: dict = Depends(get_current_user), db: DatabaseManager = Depends(get_db_manager)):
    """
    Récupère l'historique des logs pour un port_identifier spécifique d'une commande donnée.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé")
    
    history_logs = db.get_port_history_by_command_and_port(nom_commande, port_identifier, limit=100)
    return JSONResponse(content=history_logs)

@app.get("/api/recent_logs/{command_name}")
def get_recent_command_logs(command_name: str, current_user: dict = Depends(get_current_user), db: DatabaseManager = Depends(get_db_manager)):
    """
    Récupère les N logs les plus récents pour une commande spécifique.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé")

    # Définir les limites spécifiques pour chaque commande
    limits = {
        "frcircuit": 42,
        "frpvc": 18,
        "frsap": 10,
        "bopoprsap": 10,
        "sysinfo": 1, # Pour sysinfo, on veut le dernier log global
        "module": 1,  # Pour module, on veut le dernier log global
        "vchnl": 12,
        "vchnlstat": 12,
        "vdspstat": 2
    }
    
    limit = limits.get(command_name.lower(), 50) # Limite par défaut si non spécifié

    if command_name.lower() in ["sysinfo", "module"]:
        # Pour sysinfo et module, on veut le dernier log global, pas par port
        data = db.get_latest_supervision_log_for_command(command_name)
        return JSONResponse(content=[data] if data else []) # Retourne une liste pour consistance
    else:
        # Pour les autres commandes, on veut les N logs les plus récents
        data = db.get_logs(nom_commande=command_name, limit=limit)
        return JSONResponse(content=data)

# --- AUTHENTIFICATION ---
@app.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return {"username": current_user["username"], "role": current_user["role"]}

@app.get("/admin-only")
def admin_only(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Accès réservé à l'admin")
    return {"message": f"Bienvenue, admin {current_user['username']}"}

@app.get("/superviseur-view")
def superviseur_view(current_user: dict = Depends(get_current_user)):
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé")
    return {"message": f"Bienvenue, utilisateur {current_user['username']}"}

@app.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db_manager_instance: DatabaseManager = Depends(get_db_manager)):
    user = authenticate_user(form_data.username, form_data.password, db_manager_instance)
    if not user:
        raise HTTPException(status_code=401, detail="Identifiants invalides")
    token = create_access_token(data={"sub": user["username"], "role": user["role"]})
    return {"access_token": token, "token_type": "bearer"}

# --- Routes d'Administration (Accès Admin uniquement) ---
@app.get("/api/admin/users", dependencies=[Depends(admin_only)], response_model=list[dict])
def get_users(db: DatabaseManager = Depends(get_db_manager)):
    users = db.get_all_users()
    return JSONResponse(content=users)

@app.get("/api/admin/equipements", dependencies=[Depends(admin_only)], response_model=list[dict])
def get_equipements(db: DatabaseManager = Depends(get_db_manager)):
    # Assurez-vous d'avoir une fonction get_all_equipements dans DatabaseManager
    # ou de supprimer cette route si la table 'equipement' n'existe plus.
    raise HTTPException(status_code=501, detail="Récupération des équipements non implémentée")

@app.get("/api/admin/analyse_historique", dependencies=[Depends(admin_only)], response_model=list[dict])
def get_analyse_historique(db: DatabaseManager = Depends(get_db_manager)):
    history = db.get_all_analyse_historique()
    return JSONResponse(content=history)

@app.get("/api/admin/supervision_logs", dependencies=[Depends(admin_only)], response_model=list[dict])
def get_supervision_logs(db: DatabaseManager = Depends(get_db_manager)):
    logs = db.get_logs(limit=500) # Récupérer un nombre suffisant de logs pour l'admin
    return JSONResponse(content=logs)

# --- Routes pour la gestion du mode simulation ---
@app.get("/api/simulation-status", dependencies=[Depends(admin_only)]) # Protégé par admin_only
def simulation_status():
    global SIMULATION_MODE_ENABLED
    return {"active": SIMULATION_MODE_ENABLED}

@app.post("/api/toggle-simulation", dependencies=[Depends(admin_only)])
def toggle_simulation():
    global SIMULATION_MODE_ENABLED
    SIMULATION_MODE_ENABLED = not SIMULATION_MODE_ENABLED
    status_message = "activé" if SIMULATION_MODE_ENABLED else "désactivé"
    print(f"🔄 Mode simulation {status_message}.")
    return {"active": SIMULATION_MODE_ENABLED, "message": f"Mode simulation {status_message}."}

@app.post("/api/scheduler/interval", dependencies=[Depends(admin_only)])
def set_scheduler_interval(interval: SchedulerInterval): # Utilise le modèle Pydantic
    global scheduler
    # Supprime la tâche existante si elle existe
    if scheduler.get_job('scheduled_analysis'):
        scheduler.remove_job('scheduled_analysis')
    
    # Ajoute une nouvelle tâche avec le nouvel intervalle
    scheduler.add_job(
        run_scheduled_analysis,
        trigger=IntervalTrigger(seconds=interval.seconds),
        id='scheduled_analysis',
        name='Analyse automatique des données Memotec',
        replace_existing=True
    )
    print(f"🔄 Fréquence d'analyse automatique mise à jour à {interval.seconds} secondes.")
    return {"message": f"Fréquence d'analyse automatique mise à jour à {interval.seconds} secondes."}

@app.post("/api/analyser-etat", dependencies=[Depends(admin_only)])
def lancer_analyse_fichiers(db: DatabaseManager = Depends(get_db_manager)): # Injecte db_manager ici
    print(f"🚀 [{datetime.now()}] Lancement manuel de l'analyse des données...")
    try:
        analyser_et_inserer()
        db.log_simulation_event("Analyse Manuelle", "SUCCESS", "Analyse manuelle terminée.")
        return {"message": "✅ Analyse exécutée et insérée avec succès."}
    except Exception as e:
        db.log_simulation_event("Analyse Manuelle", "ERROR", f"Erreur: {e}")
        print(f"❌ [{datetime.now()}] Erreur lors de l'analyse manuelle des données simulées : {e}")
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'analyse et de l'insertion : {e}")
    
@app.get("/")
def root():
    return RedirectResponse(url="/login.html")

# Répertoire du frontend
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "../frontend")

# Classe pour forcer le non-cache
class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

# Montage unique (remplace l'ancien)
app.mount("/", NoCacheStaticFiles(directory=FRONTEND_DIR, html=True), name="static")