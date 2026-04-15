import os
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from dotenv import load_dotenv # Assurez-vous que python-dotenv est installé

# Import DatabaseManager depuis votre database.py
from database import DatabaseManager

load_dotenv() # Charge les variables d'environnement du fichier .env

# --- Configuration ---
# Utilisez une clé secrète forte et aléatoire en production !
SECRET_KEY = os.getenv("SECRET_KEY", "votre-cle-secrete-par-defaut-tres-secrete")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")

# --- Fonctions d'aide ---
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Vérifie si le mot de passe en clair correspond au hachage."""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """Génère le hachage d'un mot de passe."""
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Crée un jeton d'accès JWT."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# --- Dépendance pour la gestion de la base de données (pour les routes FastAPI) ---
def get_db_manager():
    """
    Fournit une instance de DatabaseManager pour les routes FastAPI.
    Gère la connexion et la fermeture.
    """
    db_manager = DatabaseManager()
    try:
        if not db_manager.connect():
            # Si la connexion échoue, lever une HTTPException 500
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Erreur de connexion à la base de données pour l'authentification."
            )
        yield db_manager # Fournit l'instance db_manager à la fonction de route
    finally:
        # S'assure que la connexion est fermée après la requête
        db_manager.close()

# --- Fonctions d'authentification ---

# NOTE: authenticate_user ne prend PAS Depends() ici, il est injecté par la route /login
def authenticate_user(username: str, password: str, db_manager: DatabaseManager):
    """
    Authentifie un utilisateur par rapport à la base de données.
    Prend une instance de DatabaseManager directement.
    """
    cursor = None
    try:
        cursor = db_manager.connection.cursor(dictionary=True)
        # Assurez-vous que 'password_hash' est le nom correct de votre colonne
        query = "SELECT username, password_hash, role FROM users WHERE username = %s"
        cursor.execute(query, (username,))
        user = cursor.fetchone()

        if not user:
            # Utilisateur non trouvé
            return None
        
        # Utilisez .get() pour accéder à 'password_hash' en toute sécurité
        stored_password_hash = user.get('password_hash')
        
        # Si la colonne n'existe pas ou est vide, ou si le hachage est invalide
        if not stored_password_hash or not isinstance(stored_password_hash, str):
            print(f"DEBUG: Utilisateur '{username}' trouvé, mais 'password_hash' est manquant, vide ou invalide dans la DB.")
            return None 

        if not verify_password(password, stored_password_hash):
            # Mot de passe incorrect
            return None
        
        # Retourne un dictionnaire avec les informations de l'utilisateur nécessaires
        return {"username": user["username"], "role": user["role"]}

    except Exception as e:
        # Capture toute autre exception et la loggue pour le débogage
        print(f"Erreur inattendue lors de l'authentification de l'utilisateur '{username}': {e}")
        # Relance une HTTPException générique pour l'utilisateur final
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Erreur interne du serveur lors de l'authentification.")
    finally:
        if cursor:
            cursor.close()

def get_current_user(token: str = Depends(oauth2_scheme), db_manager: DatabaseManager = Depends(get_db_manager)):
    """
    Récupère l'utilisateur actuel à partir du jeton JWT.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Impossible de valider les identifiants",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        user_role: str = payload.get("role")

        if username is None or user_role is None:
            raise credentials_exception
        
        # Optionnel: Vérifier que l'utilisateur existe toujours dans la base de données
        # (décommenter si nécessaire pour une sécurité accrue, mais cela ajoute une requête DB)
        # cursor = db_manager.connection.cursor(dictionary=True)
        # query = "SELECT username, role FROM users WHERE username = %s"
        # cursor.execute(query, (username,))
        # user_in_db = cursor.fetchone()
        # if not user_in_db:
        #     raise credentials_exception
        # cursor.close()
        # return {"username": user_in_db["username"], "role": user_in_db["role"]}

        return {"username": username, "role": user_role}

    except JWTError:
        raise credentials_exception
    except Exception as e:
        print(f"Erreur lors de la récupération de l'utilisateur actuel: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Erreur interne du serveur lors de la validation du jeton.")
