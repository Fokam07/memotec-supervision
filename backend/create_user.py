import mysql.connector
from passlib.context import CryptContext
import os
from dotenv import load_dotenv

load_dotenv()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

db = mysql.connector.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME"),
    port=int(os.getenv("DB_PORT", 3306))
)

def create_user(username, password, role="admin"):
    hashed = pwd_context.hash(password)
    cursor = db.cursor()
    cursor.execute("INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)", (username, hashed, role))
    db.commit()
    cursor.close()
    print(f"✅ Utilisateur '{username}' créé avec succès.")

# 🔐 Exemple :
create_user("admin", "adminpass", "admin")
