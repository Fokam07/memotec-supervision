import telnetlib
import os

# Chargement des variables sensibles
MEMOTEC_IP = os.getenv("MEMOTEC_IP", "192.168.10.101")
MEMOTEC_PORT = int(os.getenv("MEMOTEC_PORT", "23"))
MEMOTEC_USER = os.getenv("MEMOTEC_USER", "supervisor")
MEMOTEC_PASS = os.getenv("MEMOTEC_PASS", "motdepasse")


def send_command(command: str) -> str:
    try:
        # Connexion Telnet
        tn = telnetlib.Telnet(MEMOTEC_IP, MEMOTEC_PORT, timeout=10)
        tn.read_until(b"login: ")
        tn.write(MEMOTEC_USER.encode("ascii") + b"\n")

        tn.read_until(b"Password: ")
        tn.write(MEMOTEC_PASS.encode("ascii") + b"\n")

        # Envoi de la commande
        tn.write(command.encode("ascii") + b"\n")
        tn.write(b"\n")  # On ajoute une ligne vide pour terminer

        # Attente de la fin de la réponse
        output = tn.read_until(b"1-CX:").decode("utf-8")

        # Déconnexion propre
        tn.write(b"exit\n")
        tn.close()

        return output.strip()

    except Exception as e:
        return f"Erreur lors de l'exécution de la commande : {str(e)}"
