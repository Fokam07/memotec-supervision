import re

def safe_int(value):
    """Convertit une valeur en entier, retourne None si la conversion échoue."""
    try:
        return int(value)
    except (ValueError, TypeError):
        return None

# --- parse_module ---
def parse_module(response: str) -> list[dict]: # Modifié pour retourner une liste
    """
    Analyse la sortie de la commande 'module'.
    Peut retourner une liste de modules si la sortie contient plusieurs blocs de modules,
    ou une liste avec un seul élément 'GLOBAL' si la sortie est agrégée.
    """
    parsed_modules = []
    
    # Tente de diviser la réponse en blocs par module.
    # Ex: "Module:1-1 alias=MAIN_CPU..." ou "Module 1-1: alias=MAIN_CPU..."
    # Si la sortie est un bloc unique sans identifiants de module répétés,
    # cette regex ne trouvera qu'un seul bloc.
    module_blocks = re.split(r'(?=\s*Module[:\s]*\d+[\.\-]\d+)', response, flags=re.IGNORECASE | re.MULTILINE)
    
    # Filtrer les blocs vides résultant du split (le premier peut être vide si le match est au début)
    module_blocks = [block.strip() for block in module_blocks if block.strip()]

    if not module_blocks: # Si aucune division par module n'est possible, traiter comme un bloc global
        module_blocks = [response] # Traiter toute la réponse comme un seul bloc global

    for block in module_blocks:
        resultats = {
            "port_identifier": "GLOBAL", # Valeur par défaut si aucun identifiant spécifique n'est trouvé
            "alias": "N/A",
            "sysram": None,
            "dataram": None,
            "swrev": "N/A", # Software Revision / Firmware
            "configid": "N/A",
            "etat": "ERREUR",
            "commentaire": "Informations module manquantes ou invalides."
        }

        # Extraire l'identifiant du module du début du bloc si présent
        module_id_match = re.search(r'Module[:\s]*(\d+[\.\-]\d+)', block, re.IGNORECASE)
        if module_id_match:
            resultats["port_identifier"] = module_id_match.group(1)
        
        # Extraction des paires clé=valeur dans le bloc actuel
        matches = re.findall(r'(\w+)\s*=\s*([\w\d\.\-]+)', block)
        for key, value in matches:
            key_lower = key.lower()
            if key_lower in resultats:
                if key_lower in ["sysram", "dataram"]:
                    resultats[key_lower] = safe_int(value)
                else:
                    resultats[key_lower] = value.strip() # Nettoyer les espaces

        # Dérivation de l'état
        if resultats["swrev"] != "N/A" and resultats["alias"] != "N/A":
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"Module {resultats['port_identifier']} ({resultats['alias']}) : Opérationnel (Firmware: {resultats['swrev']})."
        else:
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Module {resultats['port_identifier']} : Informations partielles ou manquantes."

        parsed_modules.append(resultats)
    
    return parsed_modules

# --- parse_sysinfo ---
def parse_sysinfo(response: str) -> dict:
    """Analyse la sortie de la commande 'sysinfo'."""
    resultats = {
        "cpu_frequency": None,
        "system_memory_mb": None,
        "flash_memory_mb": None,
        "application_version": "N/A",
        "etat": "ERREUR",
        "commentaire": "Informations système manquantes ou invalides."
    }

    # Extraction de la fréquence CPU
    cpu_freq_match = re.search(r"CPU Name:.*Frequency:(\d+)MHz", response)
    if cpu_freq_match:
        resultats["cpu_frequency"] = safe_int(cpu_freq_match.group(1))

    # Extraction de la mémoire système et flash
    sys_mem_match = re.search(r"System memory:(\d+)\s*MB", response)
    if sys_mem_match:
        resultats["system_memory_mb"] = safe_int(sys_mem_match.group(1))
    flash_mem_match = re.search(r"FLASH memory:(\d+)\s*MB", response)
    if flash_mem_match:
        resultats["flash_memory_mb"] = safe_int(flash_mem_match.group(1))

    # Extraction de la version de l'application
    app_version_match = re.search(r"Application Version:\s*([\w\d\.\-\s\(\)]+)", response)
    if app_version_match:
        resultats["application_version"] = app_version_match.group(1).strip()

    # Dérivation de l'état
    if all(v is not None for k, v in resultats.items() if k in ["cpu_frequency", "system_memory_mb"]):
        resultats["etat"] = "OK"
        resultats["commentaire"] = f"Système OK. CPU: {resultats['cpu_frequency']}MHz, RAM: {resultats['system_memory_mb']}MB."
    else:
        resultats["etat"] = "ATTENTION"
        resultats["commentaire"] = "Informations système partielles ou manquantes."

    # Pour les commandes globales, on peut utiliser "GLOBAL" comme port_identifier
    resultats["port_identifier"] = "GLOBAL"
    return resultats

def parse_bopoprsap(response: str) -> dict:
    """Analyse la sortie de la commande 'bopoprsap' pour un bloc de port."""
    resultats = {
        "port_identifier": "N/A",  # Ex: 1.1, 2.5 (slot.port)
        "prtstate": "N/A",         # Valeur numérique (1-5)
        "prtstate_text": "N/A",    # Texte descriptif de l'état
        "speed": "N/A",            # Vitesse du port
        "mode": "N/A",             # Mode de fonctionnement
        "prttype": "N/A",          # Type de port
        "pkttx": None,             # Paquets transmis
        "pktrx": None,             # Paquets reçus
        "etat": "ERREUR",          # État calculé (OK, ATTENTION, ERREUR)
        "commentaire": "Informations de port manquantes ou invalides."
    }

    # Dictionnaire de correspondance pour les états numériques
    PRTSTATE_MAP = {
        '1': 'DOWN',
        '2': 'ACTIVE',
        '3': 'LOOPBACK',
        '4': 'DIAGNOSTICS',
        '5': 'SHUTDOWN'
    }

    # Tenter d'extraire l'identifiant du port
    port_id_match = re.search(r"(Port|bopoprsap)[:\s]*(\d+)[\.\-](\d+)", response, re.IGNORECASE)
    if port_id_match:
        resultats["port_identifier"] = f"{port_id_match.group(2)}.{port_id_match.group(3)}"

    # Extraction des paramètres
    matches = re.finditer(
        r'(?P<key>prtstate|speed|mode|type|pkts\s*tx|pkts\s*rx)\s*[:=]\s*(?P<value>[\w\.\-]+)',
        response,
        re.IGNORECASE
    )

    for match in matches:
        key = match.group('key').lower().replace(' ', '')  # Normalise la clé
        value = match.group('value').strip()

        if key == 'prtstate':
            resultats["prtstate"] = value
            resultats["prtstate_text"] = PRTSTATE_MAP.get(value, 'INCONNU')
        elif key == 'speed':
            resultats["speed"] = value
        elif key == 'mode':
            resultats["mode"] = value
        elif key == 'type':
            resultats["prttype"] = value
        elif key == 'pktstx':
            resultats["pkttx"] = safe_int(value)
        elif key == 'pktsrx':
            resultats["pktrx"] = safe_int(value)

    # Dérivation de l'état et commentaire
    port_id = resultats["port_identifier"]
    prtstate = resultats["prtstate"]
    prtstate_text = resultats["prtstate_text"]

    if prtstate == '2':  # ACTIVE
        resultats["etat"] = "OK"
        resultats["commentaire"] = (
            f"Port {port_id} : Actif ({prtstate_text}). "
            f"Type: {resultats['prttype']}, Vitesse: {resultats['speed']}. "
            f"Paquets TX: {resultats['pkttx']}, RX: {resultats['pktrx']}"
        )
    elif prtstate == '1':  # DOWN
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = (
            f"Port {port_id} : Inactif ({prtstate_text}). "
            f"Vérifier câblage/strapping. Type: {resultats['prttype']}"
        )
    elif prtstate in ['3', '4']:  # LOOPBACK ou DIAGNOSTICS
        resultats["etat"] = "ATTENTION"
        resultats["commentaire"] = (
            f"Port {port_id} : Mode spécial ({prtstate_text}). "
            f"Peut affecter le trafic normal. Type: {resultats['prttype']}"
        )
    elif prtstate == '5':  # SHUTDOWN
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = f"Port {port_id} : Arrêté administrativement ({prtstate_text})."
    else:
        resultats["etat"] = "ATTENTION"
        resultats["commentaire"] = f"Port {port_id} : État inconnu ({prtstate})."

    return resultats

# --- parse_asyoprsap --- (Similaire à bopoprsap, ajustez si des champs sont différents)
def parse_asyoprsap(response: str) -> dict:
    """Analyse la sortie de la commande 'asyoprsap' pour un bloc de port."""
    resultats = {
        "port_identifier": "N/A", # Ex: 1.1, 2.5 (slot.port)
        "prtstate": "N/A", # Ex: ACTIVE, DOWN
        "mode": "N/A",
        "prttype": "N/A",
        "pkttx": None,
        "pktrx": None,
        "etat": "ERREUR",
        "commentaire": "Informations de port manquantes ou invalides."
    }

    # Tenter d'extraire l'identifiant du port (ex: "Port 1-1" ou "asyoprsap:1.1")
    port_id_match = re.search(r"Port (\d+\.\d+)", response) # Si format "Port X.Y"
    if not port_id_match:
        port_id_match = re.search(r"asyoprsap:(\d+\.\d+)", response) # Si format "asyoprsap:X.Y"
    if port_id_match:
        resultats["port_identifier"] = port_id_match.group(1)

    # Extraction des paires clé=valeur (Status, Mode, Type, Pkts Tx, Pkts Rx)
    matches = re.findall(r'(\w+):\s*([\w\.\-]+)', response)
    for key, value in matches:
        key_lower = key.lower()
        if key_lower == "status":
            resultats["prtstate"] = value.strip().upper()
        elif key_lower == "mode":
            resultats["mode"] = value.strip()
        elif key_lower == "type":
            resultats["prttype"] = value.strip()
        elif key_lower == "pkts tx":
            resultats["pkttx"] = safe_int(value)
        elif key_lower == "pkts rx":
            resultats["pktrx"] = safe_int(value)
    
    # Dérivation de l'état
    port_id = resultats["port_identifier"]
    if resultats["prtstate"] == "ACTIVE":
        resultats["etat"] = "OK"
        resultats["commentaire"] = f"Port {port_id} : Actif ({resultats['prtstate']})."
    elif resultats["prtstate"] == "DOWN":
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = f"Port {port_id} : Inactif ({resultats['prtstate']}). Vérifier câblage/strapping."
    else:
        resultats["etat"] = "ATTENTION"
        resultats["commentaire"] = f"Port {port_id} : État inconnu ({resultats['prtstate']})."

    return resultats

# --- parse_frsap ---
def parse_frsap(response: str) -> list[dict]:
    """Analyse la sortie complète de la commande 'frsap' et retourne une liste de dictionnaires."""
    parsed_entities = []
    # Diviser la réponse en blocs logiques, chaque bloc commençant par "sap = X"
    # Utilise un lookahead négatif pour ne pas consommer le début du prochain bloc
    blocks = re.split(r'(?=\s*sap\s*=\s*\d+)', response, flags=re.IGNORECASE | re.MULTILINE)
    
    for block in blocks:
        if not block.strip(): # Ignorer les blocs vides résultant du split
            continue

        resultats = {
            "sap_id": "N/A",
            "lmstate": None,
            "alias": "N/A", # Ajout de l'alias
            "etat": "ERREUR",
            "commentaire": "Valeur lmstate non trouvée ou invalide"
        }
        
        # Extraire les paires clé=valeur dans le bloc actuel
        matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', block)
        for key, value in matches:
            key_lower = key.lower()
            if key_lower == "sap":
                resultats["sap_id"] = safe_int(value)
            elif key_lower == "lmstate":
                resultats["lmstate"] = safe_int(value)
            elif key_lower == "alias": # Capture l'alias s'il est présent
                resultats["alias"] = value.strip()

        lmstate = resultats.get("lmstate")
        sap_id = resultats["sap_id"]
        alias = resultats["alias"]

        if lmstate == 2:
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"SAP {sap_id} ({alias}) : Lien Frame Relay opérationnel (lmstate = 2)."
        elif lmstate is not None:
            resultats["etat"] = "ERREUR"
            resultats["commentaire"] = f"SAP {sap_id} ({alias}) : Lien inactif (lmstate = {lmstate} ≠ 2)."
        else:
            resultats["etat"] = "ERREUR"
            resultats["commentaire"] = f"SAP {sap_id} ({alias}) : État lmstate manquant/invalide."
        
        resultats["port_identifier"] = f"SAP_{sap_id}" # Pour l'enregistrement en BDD
        parsed_entities.append(resultats)
    return parsed_entities

# --- parse_frpvc ---
def parse_frpvc(response: str) -> list[dict]:
    """Analyse la sortie complète de la commande 'frpvc' et retourne une liste de dictionnaires."""
    parsed_entities = []
    # Diviser la réponse en blocs logiques, chaque bloc commençant par "dlci = X"
    blocks = re.split(r'(?=\s*dlci\s*=\s*\d+)', response, flags=re.IGNORECASE | re.MULTILINE)

    for block in blocks:
        if not block.strip():
            continue

        resultats = {
            "dlci": "N/A",
            "sap": "N/A", # SAP associé au DLCI
            "pvcstat": None,
            "etat": "ERREUR",
            "commentaire": "Valeurs manquantes"
        }
        
        matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', block)
        for key, value in matches:
            key_lower = key.lower()
            if key_lower == "dlci":
                resultats["dlci"] = safe_int(value)
            elif key_lower == "sap":
                resultats["sap"] = safe_int(value)
            elif key_lower == "pvcstat":
                resultats["pvcstat"] = safe_int(value)

        pvcstat = resultats.get("pvcstat")
        dlci = resultats["dlci"]
        sap = resultats["sap"]

        if pvcstat == 2:
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"DLCI {dlci} (SAP {sap}) actif."
        elif pvcstat is not None:
            resultats["etat"] = "ERREUR"
            resultats["commentaire"] = f"DLCI {dlci} (SAP {sap}) inactif (pvcstat = {pvcstat})."
        else:
            resultats["etat"] = "ERREUR"
            resultats["commentaire"] = f"DLCI {dlci} (SAP {sap}) : État PVC (pvcstat) manquant/invalide."
        
        resultats["port_identifier"] = f"DLCI_{dlci}" # Pour l'enregistrement en BDD
        parsed_entities.append(resultats)
    return parsed_entities

# --- parse_frcircuit ---
def parse_frcircuit(response: str) -> list[dict]:
    """Analyse la sortie complète de la commande 'frcircuit' et retourne une liste de dictionnaires."""
    parsed_entities = []
    # Diviser la réponse en blocs logiques, chaque bloc commençant par "dlci = X"
    blocks = re.split(r'(?=\s*dlci\s*=\s*\d+)', response, flags=re.IGNORECASE | re.MULTILINE)

    for block in blocks:
        if not block.strip():
            continue

        resultats = {
            "dlci": "N/A",
            "alias": "N/A",
            "repstate": None,
            "rtstate": None,
            "etat": "ERREUR",
            "commentaire": "Valeurs repstate/rtstate manquantes ou invalides"
        }
        
        matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', block)
        for key, value in matches:
            key_lower = key.lower()
            if key_lower == "dlci":
                resultats["dlci"] = safe_int(value)
            elif key_lower == "alias":
                resultats["alias"] = value.strip()
            elif key_lower == "repstate":
                resultats["repstate"] = safe_int(value)
            elif key_lower == "rtstate":
                resultats["rtstate"] = safe_int(value)

        repstate = resultats.get("repstate")
        rtstate = resultats.get("rtstate")
        dlci = resultats["dlci"]
        alias = resultats["alias"]
        
        if repstate == 2 and rtstate == 3:
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"Circuit DLCI {dlci} ({alias}) : Opérationnel."
        elif repstate is not None or rtstate is not None: # Si au moins un état est présent mais pas OK
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Problème circuit DLCI {dlci} ({alias}). (repstate={repstate}, rtstate={rtstate})"
        else:
            resultats["etat"] = "ERREUR"
            resultats["commentaire"] = f"Circuit DLCI {dlci} ({alias}) : repstate ou rtstate manquants/invalides."

        resultats["port_identifier"] = f"DLCI_{dlci}" # Pour l'enregistrement en BDD
        parsed_entities.append(resultats)
    return parsed_entities

# --- parse_vdspstat ---
def parse_vdspstat(response: str) -> dict:
    """Analyse la sortie de la commande 'vdspstat' pour un bloc de port DSP/Codec Voix."""
    resultats = {
        "port_identifier": "N/A", # Ex: 4.2 (card.chnl)
        "card": None,
        "chnl": None,
        "dsp": None,
        "state": None,
        "vchnl": None,
        "dcpwr": None,
        "ringpwr": None,
        "dspiotest": None,
        "cpudpramtest": None,
        "dspmemtest": None,
        "samplingtest": None,
        "physit": None,
        "physimp": None,
        "physemtype": None,
        "physem24w": None,
        "hwversion": "N/A",
        "softversion": "N/A",
        "totnbpktvrx": None, # Total received voice packets
        "totnbpktvtx": None, # Total transmitted voice packets
        "crtbwrx": None,    # Current bandwidth received
        "maxbwrx": None,    # Max bandwidth received
        "etat": "ERREUR",
        "commentaire": "Informations vdspstat manquantes ou invalides."
    }
    
    # Extraire l'identifiant du port (ex: "vdspstat:4.2" ou "[4.2]")
    port_id_match = re.search(r"vdspstat:(\d+\.\d+)", response)
    if not port_id_match:
        port_id_match = re.search(r"\[(\d+\.\d+)\]", response) # Capture from [X.Y] format
    if port_id_match:
        resultats["port_identifier"] = port_id_match.group(1)
    
    # Extraction de toutes les paires clé=valeur
    matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', response)
    for key, value in matches:
        key_lower = key.lower()
        # Mappage des clés aux champs du dictionnaire de résultats
        if key_lower in resultats:
            if key_lower in ["hwversion", "softversion"]:
                resultats[key_lower] = value.strip()
            else:
                resultats[key_lower] = safe_int(value)

    # Dérivation de l'état
    port_id = resultats["port_identifier"]
    state = resultats.get("state")
    totnbpktvrx = resultats.get("totnbpktvrx")
    totnbpktvtx = resultats.get("totnbpktvtx")

    commentaire_parts = []

    if state == 2: # Assuming state 2 means active/operational
        commentaire_parts.append(f"Port {port_id} : Actif (state={state}).")
        if isinstance(totnbpktvrx, int) and totnbpktvrx > 0:
            commentaire_parts.append(f"Paquets vocaux reçus: {totnbpktvrx}.")
        else:
            commentaire_parts.append("Aucun paquet vocal reçu.")
            resultats["etat"] = "ATTENTION" # Si actif mais pas de paquets reçus

        if isinstance(totnbpktvtx, int) and totnbpktvtx > 0:
            commentaire_parts.append(f"Paquets vocaux transmis: {totnbpktvtx}.")
        else:
            commentaire_parts.append("Aucun paquet vocal transmis.")
            if resultats["etat"] != "ATTENTION": # Ne pas écraser une alerte plus grave
                resultats["etat"] = "ATTENTION" # Si actif mais pas de paquets transmis

        # Vérifier les tests DSP/CPU/Memoire (assumant 2 = OK)
        if not all(resultats.get(test) == 2 for test in ["dspiotest", "cpudpramtest", "dspmemtest", "samplingtest"]):
            commentaire_parts.append("Tests DSP/CPU/Mémoire non tous OK.")
            resultats["etat"] = "ATTENTION" if resultats["etat"] == "OK" else resultats["etat"] # Passer à ATTENTION si OK, sinon garder l'état actuel

        if resultats["etat"] == "ERREUR": # Si déjà ERREUR par défaut, et qu'on n'a pas mis ATTENTION ou OK
             resultats["etat"] = "OK" # Si les conditions ci-dessus n'ont pas dégradé l'état, c'est OK par default pour state=2
    elif state is not None and state != 2:
        resultats["etat"] = "ERREUR"
        commentaire_parts.append(f"Port {port_id} : Inactif (state = {state} ≠ 2).")
    else:
        resultats["etat"] = "ERREUR"
        commentaire_parts.append(f"Port {port_id} : État (state) manquant ou invalide.")

    resultats["commentaire"] = " ".join(commentaire_parts)
    return resultats


# --- parse_vhiststat ---
def parse_vhiststat(response: str) -> dict:
    """Analyse la sortie de la commande 'vhiststat' pour un bloc d'historique."""
    resultats = {
        "channel_identifier": "N/A", # Ex: 15.1
        "total_appels": 0,
        "etat": "ATTENTION",
        "commentaire": "Aucun appel enregistré."
    }
    
    # Extraire l'identifiant du canal si présent dans l'en-tête ou le contenu
    channel_id_match = re.search(r"vhiststat:(\d+\.\d+)", response)
    if channel_id_match:
        resultats["channel_identifier"] = channel_id_match.group(1)

    # Compter les occurrences de "appel"
    appels = sum(1 for line in response.splitlines() if "appel" in line.lower())
    resultats["total_appels"] = appels

    channel_id = resultats["channel_identifier"]
    if appels > 0:
        resultats["etat"] = "OK"
        resultats["commentaire"] = f"Canal {channel_id} : {appels} appels enregistrés."
    else:
        resultats["etat"] = "ATTENTION"
        resultats["commentaire"] = f"Canal {channel_id} : Aucun appel enregistré."

    resultats["port_identifier"] = f"CHNL_{channel_id}" # Pour l'enregistrement en BDD
    return resultats

# --- parse_vrping ---
def parse_vrping(response: str) -> dict:
    """Analyse la sortie de la commande 'vrping'."""
    resultats = {
        "tdv": None,
        "round_trip_min": None,
        "round_trip_max": None,
        "etat": "ERREUR",
        "commentaire": "Valeur TDV manquante ou invalide"
    }
    matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', response)
    for key, value in matches:
        key_lower = key.lower()
        if key_lower in resultats:
            resultats[key_lower] = safe_int(value)

    tdv = resultats.get("tdv")
    
    if isinstance(tdv, int):
        if tdv <= 250:
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"Latence correcte (TDV = {tdv}ms)."
        else:
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Latence élevée (TDV = {tdv}ms)."
    else:
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = "Valeur TDV (Time Delay Variation) manquante ou invalide."

    # Ajouter les min/max au commentaire si présents
    if isinstance(resultats.get("round_trip_min"), int) and isinstance(resultats.get("round_trip_max"), int):
        resultats["commentaire"] += f" RTT: Min={resultats['round_trip_min']}ms, Max={resultats['round_trip_max']}ms."

    resultats["port_identifier"] = "GLOBAL" # Pour l'enregistrement en BDD
    return resultats

# --- parse_vchnl ---
def parse_vchnl(response: str) -> dict:
    """Analyse la sortie de la commande 'vchnl' (pour les gains, etc.)."""
    resultats = {
        "channel_identifier": "N/A", # Ex: 15.1
        "state": None,
        "txgain": None,
        "rxgain": None,
        "etat": "ERREUR",
        "commentaire": "Valeurs manquantes"
    }

    # Extraire l'identifiant du canal (ex: "vchnl:15.1" ou "line = X channel = Y")
    channel_id_match = re.search(r"vchnl:(\d+\.\d+)", response)
    if channel_id_match:
        resultats["channel_identifier"] = channel_id_match.group(1)
    else: # Fallback si l'ID n'est pas dans l'en-tête de la commande
        line_match = re.search(r"line\s*=\s*(\d+)", response)
        channel_num_match = re.search(r"channel\s*=\s*(\d+)", response)
        if line_match and channel_num_match:
            resultats["channel_identifier"] = f"{line_match.group(1)}.{channel_num_match.group(1)}"

    matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', response)
    for key, value in matches:
        key_lower = key.lower()
        if key_lower in ["state", "txgain", "rxgain"]:
            resultats[key_lower] = safe_int(value)

    channel_id = resultats["channel_identifier"]
    if resultats.get("state") == 2:
        resultats["etat"] = "OK"
        resultats["commentaire"] = f"Canal {channel_id} activé. TxGain: {resultats['txgain']}, RxGain: {resultats['rxgain']}."
    else:
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = f"Canal {channel_id} inactif."
    
    resultats["port_identifier"] = f"CHNL_{channel_id}" # Pour l'enregistrement en BDD
    return resultats

# --- parse_vchnlstat ---
def parse_vchnlstat(response: str) -> dict:
    """Analyse la sortie de la commande 'vchnlstat' pour un bloc de canal voix."""
    resultats = {
        "channel_identifier": "N/A", # Ex: 15.1 (line.channel)
        "state": None,
        "txgain": None,
        "rxgain": None,
        "pkttx": None,
        "pktrx": None,
        "etat": "ERREUR",
        "commentaire": "Valeurs manquantes ou invalides"
    }

    # Extraire l'identifiant du canal (ex: "vchnlstat:15.1" ou "line = X channel = Y")
    channel_id_match = re.search(r"vchnlstat:(\d+\.\d+)", response)
    if channel_id_match:
        resultats["channel_identifier"] = channel_id_match.group(1)
    else: # Fallback si l'ID n'est pas dans l'en-tête de la commande
        line_match = re.search(r"line\s*=\s*(\d+)", response)
        channel_num_match = re.search(r"channel\s*=\s*(\d+)", response)
        if line_match and channel_num_match:
            resultats["channel_identifier"] = f"{line_match.group(1)}.{channel_num_match.group(1)}"

    matches = re.findall(r'(\w+)\s*=\s*([\w\.\-]+)', response)
    for key, value in matches:
        key_lower = key.lower()
        if key_lower in ["state", "txgain", "rxgain", "pkttx", "pktrx"]:
            resultats[key_lower] = safe_int(value)

    state = resultats.get("state")
    pktrx = resultats.get("pktrx")
    rxgain = resultats.get("rxgain")
    channel_id = resultats["channel_identifier"]
    
    if state == 2 and isinstance(pktrx, int):
        if pktrx == 0:
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Canal {channel_id} : Aucun paquet reçu."
        elif isinstance(rxgain, int) and rxgain < -5:
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Canal {channel_id} : Signal faible (rxgain = {rxgain} < -5)."
        elif pktrx < 100: # Seuil arbitraire pour "peu de paquets"
            resultats["etat"] = "ATTENTION"
            resultats["commentaire"] = f"Canal {channel_id} : Très peu de paquets reçus (< 100)."
        else:
            resultats["etat"] = "OK"
            resultats["commentaire"] = f"Canal {channel_id} : Actif et recevant des paquets."
    elif state is not None and state != 2:
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = f"Canal {channel_id} : Inactif (state = {state} ≠ 2)."
    else:
        resultats["etat"] = "ERREUR"
        resultats["commentaire"] = f"Canal {channel_id} : État (state) ou pkts reçus (pktrx) manquants/invalides."

    resultats["port_identifier"] = f"CHNL_{channel_id}" # Pour l'enregistrement en BDD
    return resultats
