# ✅ Mise à jour de server.py avec routes d'accès à toutes les commandes et leurs états
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse, JSONResponse # Ajout de JSONResponse
from pydantic import BaseModel
from datetime import datetime # Ajout de datetime pour l'horodatage du dashboard
import os

# Assurez-vous que ces imports sont corrects et que les modules existent
from auth import get_current_user, authenticate_user, create_access_token
from database import ( # Mise à jour des imports de database.py
    DatabaseManager # Importez la classe DatabaseManager
)
from analyser_et_inserer import analyser_et_inserer

app = FastAPI()

# Initialisation du gestionnaire de base de données
db_manager = DatabaseManager()

# --- CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Modèles Pydantic ---
class CommandRequest(BaseModel):
    command: str

class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "superviseur"

# --- ROUTES API ---

@app.get("/api/dashboard")
def get_dashboard_data(current_user: dict = Depends(get_current_user)):
    """
    Récupère les données pour le tableau de bord global.
    L'état global de l'équipement est dérivé des logs récents.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé au dashboard")

    # Récupérer les logs les plus récents pour toutes les commandes
    # Utilise get_logs() qui récupère les logs les plus récents de supervision_logs
    all_recent_logs = db_manager.get_logs(limit=200) # Récupérer suffisamment de logs pour un aperçu

    # Dictionnaire pour stocker le dernier état de chaque port/entité
    latest_port_status = {}
    for log in all_recent_logs:
        # Utilise nom_commande et port_identifier pour une clé unique par entité
        key = f"{log['nom_commande']}_{log['port_identifier']}"
        # Assurez-vous que le timestamp est un objet datetime pour la comparaison
        log_timestamp = log['timestamp']
        if isinstance(log_timestamp, str):
            try:
                log_timestamp = datetime.fromisoformat(log_timestamp)
            except ValueError:
                # Gérer le cas où le format n'est pas ISO, ou ignorer si non essentiel
                pass 
        
        if key not in latest_port_status or log_timestamp > latest_port_status[key]['timestamp']:
            latest_port_status[key] = log

    # Dériver l'état global de l'équipement à partir des logs agrégés
    global_etat = "OK"
    global_commentaire = "Tous les services sont opérationnels."
    
    for key, log in latest_port_status.items():
        if log['etat_calcule'] == "ERREUR":
            global_etat = "ERREUR"
            global_commentaire = "Des erreurs critiques ont été détectées sur un ou plusieurs services."
            break # Une seule erreur suffit pour que l'état global soit ERREUR
        elif log['etat_calcule'] == "ATTENTION" and global_etat != "ERREUR":
            global_etat = "ATTENTION"
            global_commentaire = "Des avertissements ont été détectés sur un ou plusieurs services."

    # Récupérer les informations spécifiques pour le dashboard (sysinfo, module, vrping)
    sysinfo_data = db_manager.get_latest_supervision_log_for_command("sysinfo")
    module_data = db_manager.get_latest_supervision_log_for_command("module")
    vrping_data = db_manager.get_latest_supervision_log_for_command("vrping")

    return {
        "global_status": {
            "etat": global_etat,
            "commentaire": global_commentaire,
            "horodatage": datetime.now().isoformat() # Utilisez l'heure actuelle du serveur API
        },
        "sysinfo": sysinfo_data.get("analyse_json") if sysinfo_data else {},
        "module": module_data.get("analyse_json") if module_data else {},
        "vrping": vrping_data.get("analyse_json") if vrping_data else {},
        "erreurs_recentes": db_manager.get_logs(etat="ERREUR", limit=10),
        "attentions_recentes": db_manager.get_logs(etat="ATTENTION", limit=10),
        "logs_recents": db_manager.get_logs(limit=10)
    }

# --- NOUVELLES ROUTES POUR LES PAGES DÉDIÉES PAR TYPE DE COMMANDE ---

@app.get("/api/status/{type_commande}")
def get_status_by_command_type(type_commande: str, current_user: dict = Depends(get_current_user)):
    """
    Récupère le dernier état pour chaque port/entité d'un type de commande donné.
    Parfait pour afficher les "cartes" sur une page dédiée (ex: /frcircuit, /bopoprsap).
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé aux statuts par type de commande")
    
    # Appel à la nouvelle fonction dans DatabaseManager
    latest_statuses = db_manager.get_latest_port_status_by_type(type_commande)
    return JSONResponse(content=latest_statuses)

@app.get("/api/history/{nom_commande}/{port_identifier}")
def get_port_history(nom_commande: str, port_identifier: str, current_user: dict = Depends(get_current_user)):
    """
    Récupère l'historique des logs pour un port_identifier spécifique d'une commande donnée.
    Utilisé pour les graphiques et les vues détaillées d'un port.
    """
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé à l'historique des ports")
    
    # Appel à la nouvelle fonction dans DatabaseManager
    history_logs = db_manager.get_port_history_by_command_and_port(nom_commande, port_identifier, limit=100) # Limite par défaut
    return JSONResponse(content=history_logs)

# --- AUTHENTIFICATION ---
@app.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    """Récupère les informations de l'utilisateur connecté."""
    return {"username": current_user["username"], "role": current_user["role"]}

@app.get("/admin-only")
def admin_only(current_user: dict = Depends(get_current_user)):
    """Exemple de route réservée aux administrateurs."""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Accès réservé à l'admin")
    return {"message": f"Bienvenue, admin {current_user['username']}"}

@app.get("/superviseur-view") # Renommé de "client-view"
def superviseur_view(current_user: dict = Depends(get_current_user)):
    """Exemple de route accessible aux superviseurs."""
    if current_user["role"] not in ["superviseur", "admin"]:
        raise HTTPException(status_code=403, detail="Accès non autorisé")
    return {"message": f"Bienvenue, utilisateur {current_user['username']}"}

@app.post("/login") # Chemin de login standard
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """Authentifie un utilisateur et retourne un jeton d'accès."""
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Identifiants invalides")
    token = create_access_token(data={"sub": user["username"], "role": user["role"]})
    return {"access_token": token, "token_type": "bearer"}

# --- Route pour déclencher l'analyse manuellement (Admin ou rôle spécifique) ---
@app.post("/api/analyser-etat", dependencies=[Depends(admin_only)]) # Chemin API et dépendance admin
def lancer_analyse_fichiers():
    """Déclenche manuellement le processus d'analyse et d'insertion des données."""
    try:
        analyser_et_inserer()
        return {"message": "✅ Analyse exécutée et insérée avec succès."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'analyse et de l'insertion : {e}")

# --- MONTAGE DES FICHIERS STATIQUES (Gardez ces lignes en bas) ---
# Chemin absolu vers le frontend
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "../frontend")

# Monter les fichiers statiques (HTML, CSS, JS, images, etc.)
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")

# Redirection automatique de "/" vers "/login.html"
@app.get("/")
def root():
    return RedirectResponse(url="/login.html")