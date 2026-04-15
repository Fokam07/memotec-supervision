from analyseurs import *
from database import insert_log
import os

def lire_reponse(cmd):
    with open(f"reponses/{cmd}.txt", "r", encoding="utf-8") as f:
        return f.read()

def simulate_et_enregistre(cmd, parser_func, port="N/A"):
    print(f"\n📡 Simulation : {cmd}")
    response = lire_reponse(cmd)
    analyse = parser_func(response)
    insert_log(cmd, port, analyse["etat"], analyse, response)
    print(f"✅ Analyse : {analyse['etat']} - {analyse['commentaire']}")

if __name__ == "__main__":
    simulate_et_enregistre("vchnlstat", parse_vchnlstat, port="8.1")
    simulate_et_enregistre("frpvc", parse_frpvc)
    simulate_et_enregistre("frsap", parse_frsap)
    simulate_et_enregistre("frcircuit", parse_frcircuit)
    simulate_et_enregistre("vdspstat", parse_vdspstat)
    simulate_et_enregistre("vhiststat", parse_vhiststat)
    simulate_et_enregistre("vrping", parse_vrping)
