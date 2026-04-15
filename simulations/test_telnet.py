# test_telnetlib.py
import telnetlib
import time

HOST = "10.37.141.80"
USER = "supervisor"
PASSWORD = "your_password" # <<< REMPLACEZ PAR LE VRAI MOT DE PASSE DU MEMOTEC >>>

tn = None
try:
    print(f"Connecting to {HOST}...")
    tn = telnetlib.Telnet(HOST, timeout=10) # Timeout de connexion initial

    # Lecture jusqu'à "login:" ou "Password:"
    # D'après votre vidéo, c'est directement "Password:"
    output = tn.read_until(b"Password:", timeout=5).decode('utf-8', errors='ignore')
    print(f"Initial buffer content: {output}")

    if "login:" in output: # Au cas où un login: apparaîtrait
        print("Found login: prompt, sending username.")
        tn.write(USER.encode('ascii') + b"\n")
        output = tn.read_until(b"Password:", timeout=5).decode('utf-8', errors='ignore')
        print(f"After username, buffer content: {output}")
    
    print("Found Password: prompt, sending password.")
    tn.write(PASSWORD.encode('ascii') + b"\n")
    
    # Attendre le prompt principal après la connexion
    # Le prompt est "MUX_DLA_950e:"
    time.sleep(1) # Laissez un peu de temps au Memotec pour afficher le prompt
    output_after_login = tn.read_until(b"MUX_DLA_950e:", timeout=20).decode('utf-8', errors='ignore') # Augmenté le timeout ici aussi
    print(f"Logged in. Output after login (until prompt): {output_after_login}")

    if not "MUX_DLA_950e:" in output_after_login:
        print("WARNING: Prompt not found after login, but continuing anyway.")
    
    # Envoyer la commande frcircuit
    command_to_send = b"frcircuit\n"
    print(f"Sending command: {command_to_send.strip().decode('ascii')}")
    tn.write(command_to_send)
    
    # Lire la sortie de la commande jusqu'à la réapparition du prompt
    # Donnez suffisamment de temps pour la sortie (e.g., 15-20 secondes)
    print("Attempting to read command output...")
    command_output = tn.read_until(b"MUX_DLA_950e:", timeout=20).decode('utf-8', errors='ignore')
    
    print("\n--- TELNETLIB OUTPUT FOR frcircuit ---")
    print(command_output)
    print("--- END TELNETLIB OUTPUT ---")

    # Envoyer la commande exit
    print("\nSending exit command.")
    tn.write(b"exit\n")
    tn.close()
    print("Connection closed.")

except Exception as e:
    print(f"\n❌ Une erreur s'est produite: {e}")
    if tn:
        try:
            print(f"Contenu du buffer avant l'erreur: {tn.read_very_eager().decode('utf-8', errors='ignore')}")
        except Exception as read_e:
            print(f"Erreur lors de la lecture du buffer restant: {read_e}")
        finally:
            if not tn.closed:
                tn.close()
    print("Connection closed (due to error).")