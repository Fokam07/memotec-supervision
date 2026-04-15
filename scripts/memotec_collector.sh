#!/bin/bash
# 📅 Date du jour
DATE=$(date '+%Y-%m-%d')
NOW=$(date '+%Y-%m-%d %H:%M:%S')

# 📁 Dossier et fichier de log par jour
LOG_DIR="/mnt/c/Users/PRINCE/Documents/memotec-supervision/backend/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/supervision_$DATE.log"

# Limite de taille en octets (5 Mo = 5242880)
MAX_SIZE=5242880

# 🎯 Rotation si trop gros
if [ -f "$LOG_FILE" ] && [ $(stat -c%s "$LOG_FILE") -gt $MAX_SIZE ]; then
    mv "$LOG_FILE" "$LOG_FILE.bak"
    echo "💾 [$NOW] Log trop gros, fichier sauvegardé en .bak" > "$LOG_FILE"
fi

# 🛰️ Supervision Memotec
echo "🔄 [$NOW] Lancement de la supervision Memotec" | tee -a $LOG_FILE
IP="10.37.141.80"
PASS="supervisor"

echo "📡 [$NOW] Connexion Telnet..." | tee -a $LOG_FILE
/usr/bin/expect /mnt/c/Users/PRINCE/Documents/memotec-supervision/backend/run_memotec_command.exp $IP $PASS >> $LOG_FILE 2>&1

if [ $? -eq 0 ]; then
    echo "✅ [$NOW] Données récupérées" | tee -a $LOG_FILE
else
    echo "❌ [$NOW] Erreur Telnet" | tee -a $LOG_FILE
    exit 1
fi

echo "🧠 [$NOW] Analyse Python..." | tee -a $LOG_FILE
python3 /mnt/c/Users/PRINCE/Documents/memotec-supervision/backend/analyser_et_inserer.py >> $LOG_FILE 2>&1

if [ $? -eq 0 ]; then
    echo "📊 [$NOW] Analyse terminée" | tee -a $LOG_FILE
else
    echo "⚠️ [$NOW] Erreur d’analyse" | tee -a $LOG_FILE
fi

# 🧹 Suppression des archives de +7 jours
find /mnt/c/Users/PRINCE/Documents/memotec-supervision/backend/reponses_archive/ -type f -mtime +7 -exec rm {} \;
echo "🧹 [$NOW] Archives de +7 jours supprimées" | tee -a $LOG_FILE


