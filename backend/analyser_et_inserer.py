import os
import re
import json
from datetime import datetime

from database import DatabaseManager
from analyseurs import (
    parse_module, parse_sysinfo, parse_bopoprsap, parse_asyoprsap,
    parse_frsap, parse_frpvc, parse_frcircuit, parse_vdspstat,
    parse_vchnlstat, parse_vchnl, parse_vrping,
    parse_vhiststat
)

# Initialisation du gestionnaire de base de données
db_manager = DatabaseManager()

# --- Configuration des chemins ---
REPONSES_DIR = os.path.join(os.path.dirname(__file__), "reponses")

# --- Mappage des parseurs par nom de commande ---
PARSERS = {
    "module": parse_module,
    "sysinfo": parse_sysinfo,
    "bopoprsap": parse_bopoprsap,
    "asyoprsap": parse_asyoprsap,
    "frsap": parse_frsap,
    "frpvc": parse_frpvc,
    "frcircuit": parse_frcircuit,
    "vdspstat": parse_vdspstat,
    "vchnlstat": parse_vchnlstat,
    "vchnl": parse_vchnl,
    "vrping": parse_vrping,
    "vhiststat": parse_vhiststat
}

def traiter_donnees_parsees(parsed_data, nom_commande, port_identifier_from_filename):
    """Traite les données parsées qu'elles soient un dict ou une liste."""
    if isinstance(parsed_data, dict):
        # Cas normal - un seul dictionnaire
        final_port_id = parsed_data.get("port_identifier", port_identifier_from_filename)
        
        commands_with_na_fallback = ["frcircuit", "frpvc", "frsap", "module"]
        
        if nom_commande.lower() in commands_with_na_fallback:
            if not final_port_id or final_port_id == "N/A":
                final_port_id = "N/A"
        else:
            if not final_port_id or final_port_id == "N/A":
                final_port_id = port_identifier_from_filename
                if not final_port_id or final_port_id == "N/A":
                    final_port_id = "UNKNOWN_PORT"
        
        return [{
            "port_identifier": str(final_port_id),
            "etat": parsed_data.get("etat", "ERREUR"),
            "commentaire": parsed_data.get("commentaire", "Aucun commentaire."),
            "analyse_json": parsed_data
        }]
    elif isinstance(parsed_data, list):
        # Cas où le parseur retourne une liste de résultats
        resultats = []
        for item in parsed_data:
            if isinstance(item, dict):
                port_id = item.get("port_identifier", port_identifier_from_filename)
                
                # Appliquer les mêmes règles de fallback pour le port_identifier
                if nom_commande.lower() in ["frcircuit", "frpvc", "frsap", "module"]:
                    if not port_id or port_id == "N/A":
                        port_id = "N/A"
                else:
                    if not port_id or port_id == "N/A":
                        port_id = port_identifier_from_filename
                        if not port_id or port_id == "N/A":
                            port_id = "UNKNOWN_PORT"
                
                resultats.append({
                    "port_identifier": str(port_id),
                    "etat": item.get("etat", "ERREUR"),
                    "commentaire": item.get("commentaire", "Aucun commentaire."),
                    "analyse_json": item
                })
            else:
                # Si l'item n'est pas un dict, on crée un résultat par défaut
                resultats.append({
                    "port_identifier": str(port_identifier_from_filename),
                    "etat": "ERREUR",
                    "commentaire": "Format de données inattendu du parseur",
                    "analyse_json": {"raw_data": str(item)}
                })
        return resultats
    else:
        # Cas par défaut pour les autres types
        return [{
            "port_identifier": str(port_identifier_from_filename),
            "etat": "ERREUR",
            "commentaire": "Format de données inconnu du parseur",
            "analyse_json": {"raw_data": str(parsed_data)}
        }]

# --- Fonction principale d'analyse et d'insertion ---
def analyser_et_inserer():
    print(f"[{datetime.now()}] Début de l'analyse des fichiers de réponse...")
    db_manager.connect()

    if not db_manager.connection:
        print("❌ Impossible de se connecter à la base de données. Abandon de l'analyse.")
        return

    # Parcourir tous les fichiers dans le dossier 'reponses'
    for filename in os.listdir(REPONSES_DIR):
        if not filename.endswith(".txt"):
            continue

        filepath = os.path.join(REPONSES_DIR, filename)
        clean_filename = filename.strip()

        # Regex améliorée pour capturer les noms de fichiers
        match = re.match(r"([a-zA-Z0-9]+)[_\-](.*)\.txt$", clean_filename)
        if not match:
            # Essai sans séparateur après le nom de commande
            match = re.match(r"([a-zA-Z0-9]+)\.txt$", clean_filename)
            if not match:
                print(f"⚠️ Nom de fichier non reconnu: {filename}. Ignoré.")
                continue

        nom_commande = match.group(1)
        port_identifier_from_filename = match.group(2) if len(match.groups()) > 1 else "GLOBAL"
        type_commande = nom_commande 

        parser_func = PARSERS.get(nom_commande.lower())  # Conversion en minuscule pour plus de robustesse

        if not parser_func:
            print(f"❌ Aucun parseur trouvé pour la commande: {nom_commande}. Ignoré.")
            continue

        try:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                reponse_brute = f.read()
            
            parsed_data = parser_func(reponse_brute)
            
            # Traitement des données parsées (gestion à la fois des dict et list)
            resultats = traiter_donnees_parsees(parsed_data, nom_commande, port_identifier_from_filename)
            
            # Insérer chaque résultat dans la base de données
            for resultat in resultats:
                db_manager.insert_log(
                    nom_commande=nom_commande,
                    type_commande=type_commande,
                    port_identifier=resultat["port_identifier"],
                    etat_calcule=resultat["etat"],
                    commentaire=resultat["commentaire"],
                    analyse_json=resultat["analyse_json"],
                    reponse_brute=reponse_brute
                )

        except Exception as e:
            print(f"❌ Erreur lors du traitement du fichier {filename}: {e}")
            db_manager.insert_log(
                nom_commande=nom_commande,
                type_commande=type_commande,
                port_identifier=port_identifier_from_filename,
                etat_calcule="ERREUR",
                commentaire=f"Erreur de parsing pour le fichier {filename}: {e}",
                analyse_json={},
                reponse_brute=reponse_brute if 'reponse_brute' in locals() else "N/A"
            )

    db_manager.close()
    print(f"[{datetime.now()}] Analyse des fichiers terminée.")

if __name__ == "__main__":
    analyser_et_inserer()