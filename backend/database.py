import mysql.connector
import os
import json
from dotenv import load_dotenv
from datetime import datetime, date # Import date aussi pour la conversion

load_dotenv()

class DatabaseManager:
    def __init__(self):
        self.connection = None
        self.host = os.getenv("DB_HOST", "localhost")
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "")
        self.database = os.getenv("DB_NAME", "memotec_supervision")
        self.port = int(os.getenv("DB_PORT", 3306))

    def connect(self):
        """Établit ou vérifie la connexion persistante à la base MySQL."""
        try:
            if self.connection and self.connection.is_connected():
                # Vérifie si la connexion est toujours utilisable
                self.connection.ping(reconnect=True, attempts=3, delay=5)
                return True
            self.connection = mysql.connector.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database,
                port=self.port,
                connection_timeout=10 # Timeout pour la connexion initiale
            )
            # print("✅ Connecté à la base de données MySQL.") # Commenté pour réduire le spam dans les logs
            return True
        except mysql.connector.Error as err:
            print(f"❌ Erreur de connexion MySQL: {err}")
            self.connection = None
            return False

    def get_cursor(self):
        """Retourne un curseur valide avec reconnexion automatique."""
        if not self.connect():
            raise Exception("Impossible de se connecter à la base MySQL.")
        return self.connection.cursor(dictionary=True)
        
    def close(self):
        """Ferme la connexion à la base de données si elle est ouverte."""
        if self.connection and self.connection.is_connected():
            self.connection.close()
            self.connection = None
            # print("🔌 Connexion MySQL fermée.") # Commenté pour réduire le spam dans les logs

    def _serialize_row(self, row):
        """Convertit les objets datetime/date dans un dictionnaire en chaînes ISO."""
        if not row:
            return row
        serialized_row = {}
        for key, value in row.items():
            if isinstance(value, (datetime, date)):
                serialized_row[key] = value.isoformat()
            else:
                serialized_row[key] = value
        return serialized_row

    def _serialize_rows(self, rows):
        """Convertit une liste de dictionnaires (lignes) en sérialisant les datetimes."""
        return [self._serialize_row(row) for row in rows]

    def insert_log(self, nom_commande: str, type_commande: str,
                   port_identifier: str, etat_calcule: str, commentaire: str,
                   analyse_json: dict, reponse_brute: str):
        """
        Insère une nouvelle entrée de log de supervision dans la table supervision_logs.
        """
        if not self.connect():
            print("Impossible d'insérer le log: connexion DB échouée.")
            return False

        cursor = self.connection.cursor()
        try:
            query = """
            INSERT INTO supervision_logs
            (nom_commande, type_commande, port_identifier, timestamp, etat_calcule, commentaire, analyse_json, reponse_brute)
            VALUES (%s, %s, %s, NOW(), %s, %s, %s, %s)
            """
            json_data = json.dumps(analyse_json)
            
            cursor.execute(query, (
                nom_commande, type_commande, port_identifier,
                etat_calcule, commentaire, json_data, reponse_brute
            ))
            self.connection.commit()
            print(f"➕ Log inséré pour Commande: {nom_commande}, Port: {port_identifier}, Type: {type_commande}")
            return True
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de l'insertion du log: {err}")
            self.connection.rollback()
            return False
        finally:
            cursor.close()

    # --- Fonctions de récupération pour l'API FastAPI ---

    def get_logs(self, nom_commande: str = None, etat: str = None, limit: int = None):
        """
        Récupère les logs de supervision avec filtres.
        Peut filtrer par nom de commande, état et limiter le nombre de résultats.
        """
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        query = "SELECT * FROM supervision_logs WHERE 1=1"
        params = []
        
        if nom_commande:
            query += " AND nom_commande = %s"
            params.append(nom_commande)
        if etat:
            query += " AND etat_calcule = %s"
            params.append(etat)
            
        query += " ORDER BY timestamp DESC" 
        
        if limit:
            query += " LIMIT %s"
            params.append(limit)
            
        try:
            cursor.execute(query, params)
            logs = cursor.fetchall()
            return self._serialize_rows(logs) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération des logs: {err}")
            return []
        finally:
            cursor.close()

    def get_latest_supervision_log_for_command(self, command_name: str):
        """
        Récupère le log le plus récent pour une commande donnée.
        """
        if not self.connect(): return None
        cursor = self.connection.cursor(dictionary=True)
        query = """
        SELECT * FROM supervision_logs
        WHERE nom_commande = %s
        ORDER BY timestamp DESC
        LIMIT 1
        """
        try:
            cursor.execute(query, (command_name,))
            log = cursor.fetchone()
            return self._serialize_row(log) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération du dernier log pour {command_name}: {err}")
            return None
        finally:
            cursor.close()
            
    def get_all_users(self):
        """Récupère tous les utilisateurs depuis la table users."""
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        query = "SELECT id, username, role FROM users" 
        try:
            cursor.execute(query)
            users = cursor.fetchall()
            return self._serialize_rows(users) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération des utilisateurs: {err}")
            return []
        finally:
            cursor.close()

    def get_all_analyse_historique(self):
        """Récupère toutes les entrées d'analyse historique."""
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        query = "SELECT * FROM analyse_historique ORDER BY timestamp DESC"
        try:
            cursor.execute(query)
            history = cursor.fetchall()
            return self._serialize_rows(history) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération de l'historique d'analyse: {err}")
            return []
        finally:
            cursor.close()

    def log_simulation_event(self, event_type, status="SUCCESS", message=""):
        """Enregistre un événement de simulation avec statut et message."""
        if not self.connect(): return False
        cursor = self.connection.cursor()
        query = "INSERT INTO analyse_historique (type_analyse, status, message, timestamp) VALUES (%s, %s, %s, NOW())"
        try:
            cursor.execute(query, (event_type, status, message))
            self.connection.commit()
            return True
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de l'enregistrement de l'événement de simulation: {err}")
            self.connection.rollback()
            return False
        finally:
            cursor.close()

    def get_simulation_history(self, limit=20):
        """Récupère l'historique des événements de simulation."""
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        query = "SELECT * FROM analyse_historique ORDER BY timestamp DESC LIMIT %s"
        try:
            cursor.execute(query, (limit,))
            results = cursor.fetchall()
            return self._serialize_rows(results) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération de l'historique de simulation: {err}")
            return []
        finally:
            cursor.close()

    def get_latest_port_status_by_type(self, type_commande: str):
        """
        Récupère le dernier état pour chaque port_identifier d'un type de commande donné.
        """
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        
        query = """
        SELECT sl1.*
        FROM supervision_logs sl1
        INNER JOIN (
            SELECT nom_commande, port_identifier, MAX(timestamp) AS max_timestamp
            FROM supervision_logs
            WHERE type_commande = %s
            GROUP BY nom_commande, port_identifier
        ) AS sl2
        ON sl1.nom_commande = sl2.nom_commande
        AND sl1.port_identifier = sl2.port_identifier
        AND sl1.timestamp = sl2.max_timestamp
        WHERE sl1.type_commande = %s
        ORDER BY sl1.port_identifier ASC;
        """
        try:
            cursor.execute(query, (type_commande, type_commande))
            logs = cursor.fetchall()
            return self._serialize_rows(logs) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération du dernier statut par port pour {type_commande}: {err}")
            return []
        finally:
            cursor.close()

    def get_port_history_by_command_and_port(self, nom_commande: str, port_identifier: str, limit: int = None):
        """
        Récupère l'historique des logs pour un port_identifier spécifique d'une commande donnée.
        """
        if not self.connect(): return []
        cursor = self.connection.cursor(dictionary=True)
        query = """
        SELECT * FROM supervision_logs
        WHERE nom_commande = %s AND port_identifier = %s
        ORDER BY timestamp DESC
        """
        params = [nom_commande, port_identifier]
        if limit:
            query += " LIMIT %s"
            params.append(limit)
            
        try:
            cursor.execute(query, params)
            logs = cursor.fetchall()
            return self._serialize_rows(logs) # Applique la sérialisation
        except mysql.connector.Error as err:
            print(f"❌ Erreur lors de la récupération de l'historique du port {port_identifier} pour {nom_commande}: {err}")
            return []
        finally:
            cursor.close()
