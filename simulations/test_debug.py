import pexpect
import time
import re

def send_memotec_cmd(command):
    child = None
    try:
        # Lancer une session Telnet vers l’IP du Memotec
        # Ajouter l'environnement pour définir le type de terminal
        env = {"TERM": "vt100"} # Essayer vt100 ou xterm. vt100 est très courant.
        # DEBUG: Increase searchwindowsize to capture more potential data
        child = pexpect.spawn("telnet 10.37.141.80", timeout=60, searchwindowsize=4096, env=env) 

        # Activer un logfile pour Pexpect pour voir TOUT ce qui est reçu, y compris les caractères non-imprimables.
        logfile_path = '/mnt/c/Users/PRINCE/Documents/memotec-supervision/backend/pexpect_debug.log'
        child.logfile_read = open(logfile_path, 'wb') # 'wb' pour écrire les octets bruts

        # Attendre soit "login:" soit "Password:" en premier.
        i = child.expect(["login:", "Password:"], timeout=10)

        if i == 0: # Si c'est "login:"
            print("Found login: prompt, sending username.")
            child.sendline("supervisor")
            child.expect("Password:", timeout=10)
            print("Found Password: prompt, sending password.")
            child.sendline("supervisor") # Remplace par le vrai mot de passe
        elif i == 1: # Si c'est "Password:" directement
            print("Found Password: prompt directly, sending password.")
            child.sendline("supervisor") # Remplace par le vrai mot de passe

        time.sleep(0.5) # Délai un peu plus long après le login

        # Attendre le prompt du Memotec après la connexion
        try:
            # Note: The prompt is MUX_DLA_950e: (no space)
            # We are now also trying to expect a single space or the prompt
            # in case the device sends a space then the prompt.
            child.expect([r"MUX_DLA_950e:|#|>|%|\\$", r" "], timeout=30) 
            # If it found the space, wait for the actual prompt
            if child.match.group(0) == b' ':
                print("DEBUG: Received a space after password, waiting for prompt...")
                child.expect(r"MUX_DLA_950e:|#|>|%|\\$", timeout=15) # Wait for prompt after space
            print("Logged in successfully and prompt detected. Sending command.")
        except pexpect.exceptions.TIMEOUT:
            print(f"DEBUG: Timeout while waiting for initial prompt after login. Buffer before timeout: {child.before!r}")
            raise # Relaunch the timeout to be caught by the outer block for full error reporting.
        except Exception as e:
            print(f"DEBUG: Error while waiting for initial prompt after login: {e}. Buffer before error: {child.before!r}")
            raise

        # Vider le buffer juste avant d'envoyer la commande pour ne pas capter l'ancien prompt
        child.buffer = b'' 
        child.before = b''

        # Envoyer la commande réelle, en essayant un simple \r au lieu de \r\n (sendline)
        print(f"Sending command: {command!r} with only carriage return.")
        child.send(command.encode('ascii') + b'\r') # Use .send() for precise character control

        # DEBUG: Tenter une lecture immédiate et massive après l'envoi de la commande
        time.sleep(2) # Laissez un peu plus de temps pour que la sortie puisse commencer
        initial_read_data = ""
        full_command_output = []
        try:
            initial_read_data = child.read_nonblocking(size=65535, timeout=5).decode("utf-8", errors='ignore')
            print(f"DEBUG: Initial non-blocking read after sending command (len={len(initial_read_data)}):\n---\n{initial_read_data[:500]}\n---")
            if initial_read_data:
                full_command_output.append(initial_read_data)
        except pexpect.exceptions.TIMEOUT:
            print("DEBUG: Initial non-blocking read timed out (no immediate data).")
        except pexpect.exceptions.EOF:
            print("DEBUG: Initial non-blocking read hit EOF.")
            child.close()
            if child.logfile_read:
                child.logfile_read.close()
                child.logfile_read = None
            return f"❌ Erreur : La session a été fermée inopinément après envoi de la commande (initial read).\nSortie partielle:\n{''.join(full_command_output).strip()}"
        except Exception as e:
            print(f"DEBUG: Error during initial non-blocking read: {e}")

        prompt_found = False
        
        # Motifs à chercher : le prompt final.
        prompt_patterns = [
            re.compile(b"MUX_DLA_950e:|#|>|%|\\$")
        ]

        # Boucle pour lire la sortie jusqu'au prompt ou un timeout prolongé
        start_time = time.time()
        max_output_time = 60 

        while not prompt_found and (time.time() - start_time < max_output_time):
            try:
                # Attendre le prompt ou un timeout si rien n'arrive.
                index = child.expect([
                    r'([\s\S]*?)(?:MUX_DLA_950e:|#|>|%|\\$)', # Pattern: Capture any character non-greedy until a prompt
                    pexpect.TIMEOUT,
                    pexpect.EOF
                ], timeout=10) 

                if index == 0: 
                    current_chunk = child.match.group(1).decode("utf-8", errors='ignore')
                    full_command_output.append(current_chunk)
                    print(f"DEBUG: Prompt found. Output captured via regex group. Chunk (len={len(current_chunk)}): {current_chunk[:100]}...")
                    prompt_found = True
                elif index == 1: 
                    current_chunk = child.before.decode("utf-8", errors='ignore')
                    full_command_output.append(current_chunk)
                    print("DEBUG: Expect timeout. Reading available buffer and continuing loop.")
                    time.sleep(0.5) 
                    
                elif index == 2: 
                    current_chunk = child.before.decode("utf-8", errors='ignore')
                    full_command_output.append(current_chunk)
                    print("DEBUG: EOF reached during output reading. Session closed early.")
                    child.close()
                    if child.logfile_read:
                        child.logfile_read.close()
                        child.logfile_read = None
                    return f"❌ Erreur : La session a été fermée inopinément durant l'exécution de la commande.\nSortie partielle:\n{''.join(full_command_output).strip()}"

            except pexpect.exceptions.TIMEOUT:
                print("DEBUG: Max output time reached or no data received for a long time in the loop.")
                break 

            except Exception as e:
                print(f"DEBUG: Unexpected error during output loop: {e}")
                break

        raw_output = "".join(full_command_output).strip()
        print(f"DEBUG: Raw output after command:\n---\n{raw_output}\n---") 

        # Après la boucle de capture, si le prompt n'a pas été trouvé, on force le prompt
        if not prompt_found:
            try:
                print("DEBUG: Prompt not found after output reading. Attempting to force it.")
                # Essayer d'envoyer un simple \r pour forcer le prompt
                child.send(b'\r') 
                child.expect(r"MUX_DLA_950e:|#|>|%|\\$", timeout=5)
                print("DEBUG: Prompt confirmed after empty line sent.")
            except pexpect.exceptions.TIMEOUT:
                print("DEBUG: No prompt confirmed even after sending empty line.")
            except Exception as e:
                print(f"DEBUG: Error forcing prompt: {e}")

        # --- LOGIQUE DE NETTOYAGE ---
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        cleaned_output = ansi_escape.sub('', raw_output)

        final_lines = []
        general_prompt_regex = r"MUX_DLA_950e:|#|>|%|\\$|\s*$"

        lines_to_process = cleaned_output.splitlines()
        output_start_index = -1

        for i, line in enumerate(lines_to_process):
            # Check for command line with the exact prompt format
            if re.search(f"{re.escape(command)}", line) and re.search(r"MUX_DLA_950e:", line):
                output_start_index = i + 1 
                break
        
        if output_start_index != -1:
            for line in lines_to_process[output_start_index:]:
                stripped_line = line.strip()
                if re.search(general_prompt_regex, stripped_line) and not stripped_line.strip() == "":
                    break
                final_lines.append(line)
        else:
            for line in lines_to_process:
                stripped_line = line.strip()
                if not re.search(general_prompt_regex, stripped_line) and stripped_line.strip() != command:
                    final_lines.append(line)


        final_output = "\n".join(final_lines).strip()
        while final_output.splitlines() and not final_output.splitlines()[0].strip():
            final_output = "\n".join(final_output.splitlines()[1:]).strip()
        while final_output.splitlines() and not final_output.splitlines()[-1].strip():
            final_output = "\n".join(final_output.splitlines()[:-1]).strip()

        print(f"DEBUG: Cleaned output:\n---\n{final_output}\n---")

        # Fermer la session
        print("Sending exit command.")
        child.send(b"exit\r") # Use .send() for consistency
        try:
            child.expect(r"MUX_DLA_950e:|#|>|%|\\$", timeout=5)
        except:
            pass

        child.close()
        print("Session closed.")

        # Ferme le logfile à la fin de la session normale
        if child.logfile_read:
            child.logfile_read.close()
            child.logfile_read = None

        return final_output
    except pexpect.exceptions.TIMEOUT as e:
        error_message = f"❌ Erreur : Timeout général Pexpect. Le délai pour obtenir une réponse a été dépassé."
        if child:
            error_message += f"\nBuffer avant le timeout: {child.before!r}" 
            try:
                error_message += f"\nContenu restant dans le buffer (non-bloquant): {child.read_nonblocking(size=1000, timeout=1).decode('utf-8', errors='ignore')!r}"
            except pexpect.exceptions.TIMEOUT:
                error_message += "\nAucune donnée supplémentaire reçue."
            error_message += f"\nDernier motif recherché: {child.searcher}"
        
        if child and child.logfile_read:
            child.logfile_read.close()
            child.logfile_read = None
        return error_message
    except Exception as e:
        error_message = f"❌ Erreur générale inattendue : {e}"
        if child:
            error_message += f"\nInformations de debug (child.before): {child.before!r}" 
        
        if child and child.logfile_read:
            child.logfile_read.close()
            child.logfile_read = None
        return error_message

# 🔽 Test
if __name__ == "__main__":
    res = send_memotec_cmd("frcircuit")
    print("----- SORTIE MEMOTEC -----")
    print(res)