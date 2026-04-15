import telnetlib
import os
from dotenv import load_dotenv

load_dotenv()

HOST = os.getenv("MEMOTEC_IP")
PORT = int(os.getenv("MEMOTEC_PORT", 23))
USER = os.getenv("MEMOTEC_USER")
PASS = os.getenv("MEMOTEC_PASS")

try:
    print(f"🔌 Tentative de connexion à {HOST}:{PORT}...")
    tn = telnetlib.Telnet(HOST, PORT, timeout=10)

    tn.read_until(b"login: ")
    tn.write(USER.encode("utf-8") + b"\n")

    tn.read_until(b"Password: ")
    tn.write(PASS.encode("utf-8") + b"\n")

    output = tn.read_until(b"\n", timeout=3).decode("utf-8")
    print("✅ Connexion réussie. Réponse :", output.strip())

    tn.close()
except Exception as e:
    print("❌ Échec de la connexion Telnet :", str(e))
