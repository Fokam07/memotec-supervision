# telnet_access.py
import subprocess
import os

# Affichez le PATH que Python utilise
print(f"Python's PATH: {os.environ.get('PATH')}")

try:
    # Tentez d'exécuter 'telnet -h' pour voir si l'exécutable est trouvé
    # Utilisez le chemin complet si 'which telnet' vous a donné un chemin, sinon 'telnet'
    telnet_path = "telnet" # Laissez 'telnet' si which telnet a affiché /usr/bin/telnet
                           # Ou mettez le chemin complet si 'which telnet' n'a rien affiché

    result = subprocess.run([telnet_path, '-h'], capture_output=True, text=True, check=True, timeout=5)
    print("\nTelnet est exécutable via subprocess.run. Sortie :")
    print(result.stdout)
except FileNotFoundError:
    print("\nErreur : La commande 'telnet' n'a pas été trouvée par subprocess.run.")
except subprocess.CalledProcessError as e:
    print(f"\nErreur lors de l'exécution de telnet via subprocess.run: {e}")
    print(f"Stderr: {e.stderr}")
except subprocess.TimeoutExpired:
    print("\nTimeout lors de l'exécution de telnet via subprocess.run. Il a peut-être démarré mais ne s'est pas terminé.")
except Exception as e:
    print(f"\nUne erreur inattendue s'est produite lors du test subprocess.run: {e}")