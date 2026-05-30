#!/usr/bin/env python3
"""
NutriBot — DB Helper
====================
Interfaccia Python per SQLite, chiamata dai nodi Code di n8n via child_process.

Utilizzo (da n8n Code node via execSync con stdin):
    const { execSync } = require('child_process');
    const out = execSync('python3 /home/danym/Desktop/nutrition_agent/db_helper.py',
                         { input: JSON.stringify(args), encoding: 'utf8', timeout: 5000 });
    return [{ json: JSON.parse(out) }];

Azioni supportate (campo "azione" nel JSON di input):
    insert_pasto      — Inserisce una voce in diario_alimentare
    query_storico     — Aggrega macro per gli ultimi N giorni
    leggi_profilo     — Restituisce il profilo completo (vista profilo_completo)
    aggiorna_profilo  — Aggiorna uno o più campi di profilo_utente
"""

import sys
import json
import sqlite3

DB_PATH = "/home/danym/Desktop/nutrition_agent/diario_alimentare.db"

CAMPI_PROFILO_CONSENTITI = [
    "nome", "cognome", "data_nascita", "sesso",
    "peso_kg", "altezza_cm",
    "obiettivo_calorie", "obiettivo_proteine_g", "obiettivo_carb_g", "obiettivo_grassi_g",
    "livello_attivita", "obiettivo_dieta",
    "note_mediche", "alimenti_esclusi"
]

ENUM_VALIDI = {
    "sesso":            ["M", "F", "Altro"],
    "livello_attivita": ["sedentario", "leggero", "moderato", "attivo", "molto_attivo"],
    "obiettivo_dieta":  ["mantenimento", "perdita_peso", "aumento_massa", "definizione"],
    "fonte_dati":       ["OpenFoodFacts", "LLM", "Manuale"],
}

TIPI_PASTO_VALIDI = ["Colazione", "Pranzo", "Cena", "Snack"]


def out(data):
    """Stampa JSON su stdout e termina."""
    print(json.dumps(data, ensure_ascii=False))


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ----------------------------------------------------------------
# ACTION: insert_pasto
# ----------------------------------------------------------------
def insert_pasto(p):
    required = ["data_pasto", "tipo_pasto", "nome_alimento",
                "quantita_grammi", "calorie", "proteine", "carboidrati", "grassi"]
    for f in required:
        if p.get(f) is None:
            return {"successo": False, "errore": f"Campo obbligatorio mancante: '{f}'"}

    if p["tipo_pasto"] not in TIPI_PASTO_VALIDI:
        return {"successo": False, "errore": f"tipo_pasto non valido: '{p['tipo_pasto']}'. Valori: {TIPI_PASTO_VALIDI}"}

    def to_pos_float(val, name):
        try:
            n = float(val)
        except (TypeError, ValueError):
            raise ValueError(f"'{name}' non è un numero: {val!r}")
        if n < 0:
            raise ValueError(f"'{name}' deve essere >= 0")
        return round(n, 1)

    try:
        qg  = to_pos_float(p["quantita_grammi"], "quantita_grammi")
        cal = to_pos_float(p["calorie"],         "calorie")
        pro = to_pos_float(p["proteine"],        "proteine")
        car = to_pos_float(p["carboidrati"],     "carboidrati")
        gra = to_pos_float(p["grassi"],          "grassi")
    except ValueError as e:
        return {"successo": False, "errore": str(e)}

    if qg <= 0:
        return {"successo": False, "errore": "'quantita_grammi' deve essere > 0"}

    fonte = p.get("fonte_dati", "LLM")
    if fonte not in ENUM_VALIDI["fonte_dati"]:
        fonte = "LLM"

    nome = str(p["nome_alimento"]).strip()[:255]
    note = str(p["note"]).strip()[:500] if p.get("note") else None

    conn = get_conn()
    conn.execute(
        """INSERT INTO diario_alimentare
           (data_pasto, tipo_pasto, nome_alimento, quantita_grammi,
            calorie, proteine, carboidrati, grassi, fonte_dati, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (p["data_pasto"], p["tipo_pasto"], nome, qg, cal, pro, car, gra, fonte, note)
    )
    conn.commit()
    last_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()

    return {
        "successo": True,
        "id_inserito": last_id,
        "messaggio": f"✅ Salvato: {nome} ({qg}g) — {cal} kcal [id={last_id}]"
    }


# ----------------------------------------------------------------
# ACTION: query_storico
# ----------------------------------------------------------------
def query_storico(p):
    try:
        giorni = int(p.get("giorni", 14))
    except (TypeError, ValueError):
        giorni = 14
    giorni = max(1, min(giorni, 90))

    conn = get_conn()
    rows = conn.execute(
        """SELECT data_pasto,
                  COUNT(*) AS num_voci,
                  ROUND(SUM(calorie), 1)      AS calorie_tot,
                  ROUND(SUM(proteine), 1)     AS proteine_tot,
                  ROUND(SUM(carboidrati), 1)  AS carboidrati_tot,
                  ROUND(SUM(grassi), 1)       AS grassi_tot,
                  GROUP_CONCAT(DISTINCT tipo_pasto ORDER BY tipo_pasto) AS pasti_del_giorno
           FROM diario_alimentare
           WHERE data_pasto >= date('now', 'localtime', ? || ' days')
           GROUP BY data_pasto
           ORDER BY data_pasto DESC""",
        (f"-{giorni}",)
    ).fetchall()
    conn.close()

    dati = [dict(r) for r in rows]

    if not dati:
        return {
            "successo": True,
            "report": "Nessun dato trovato nel periodo richiesto. Inizia a registrare i tuoi pasti!",
            "dati": [], "statistiche": None
        }

    n = len(dati)
    mc  = round(sum(r["calorie_tot"]     for r in dati) / n, 1)
    mp  = round(sum(r["proteine_tot"]    for r in dati) / n, 1)
    mca = round(sum(r["carboidrati_tot"] for r in dati) / n, 1)
    mg  = round(sum(r["grassi_tot"]      for r in dati) / n, 1)

    gmax = max(dati, key=lambda r: r["calorie_tot"])
    gmin = min(dati, key=lambda r: r["calorie_tot"])

    report  = f"=== REPORT NUTRIZIONALE — ULTIMI {giorni} GIORNI ({n} giorni con dati) ===\n\n"
    report += f"📊 MEDIE: {mc} kcal | P:{mp}g  C:{mca}g  G:{mg}g\n"
    report += f"📌 Giorno più calorico:  {gmax['data_pasto']} — {gmax['calorie_tot']} kcal\n"
    report += f"📌 Giorno meno calorico: {gmin['data_pasto']} — {gmin['calorie_tot']} kcal\n\n"
    report += "📅 DETTAGLIO:\n"
    for r in dati:
        report += (f"  [{r['data_pasto']}] {r['calorie_tot']} kcal | "
                   f"P:{r['proteine_tot']}g C:{r['carboidrati_tot']}g G:{r['grassi_tot']}g | "
                   f"{r['pasti_del_giorno']}\n")

    return {
        "successo": True,
        "report": report,
        "dati": dati,
        "statistiche": {
            "giorni_con_dati": n,
            "media_calorie": mc, "media_proteine": mp,
            "media_carboidrati": mca, "media_grassi": mg
        }
    }


# ----------------------------------------------------------------
# ACTION: leggi_profilo
# ----------------------------------------------------------------
def leggi_profilo():
    conn = get_conn()
    row = conn.execute("SELECT * FROM profilo_completo WHERE id = 1").fetchone()
    conn.close()

    if not row:
        return {"successo": False, "errore": "Profilo non trovato nel database."}

    p = dict(row)

    t  = "=== PROFILO UTENTE ===\n"
    t += f"Nome: {p.get('nome','')}"
    if p.get("cognome"): t += f" {p['cognome']}"
    t += "\n"
    if p.get("data_nascita"):
        t += f"Data nascita: {p['data_nascita']}"
        if p.get("eta_anni"): t += f" ({p['eta_anni']} anni)"
        t += "\n"
    if p.get("sesso"):      t += f"Sesso: {p['sesso']}\n"
    if p.get("peso_kg"):    t += f"Peso: {p['peso_kg']} kg"
    if p.get("altezza_cm"): t += f"  Altezza: {p['altezza_cm']} cm"
    if p.get("peso_kg") or p.get("altezza_cm"): t += "\n"
    if p.get("bmi"):              t += f"BMI: {p['bmi']}\n"
    if p.get("tdee_stimato_kcal"): t += f"TDEE stimato: {p['tdee_stimato_kcal']} kcal/giorno\n"
    t += (f"\nOBIETTIVI: {p.get('obiettivo_calorie')} kcal | "
          f"P:{p.get('obiettivo_proteine_g')}g  C:{p.get('obiettivo_carb_g')}g  G:{p.get('obiettivo_grassi_g')}g\n")
    t += f"Attività: {p.get('livello_attivita')} | Obiettivo: {p.get('obiettivo_dieta')}\n"
    if p.get("note_mediche"):     t += f"Note mediche: {p['note_mediche']}\n"
    if p.get("alimenti_esclusi"): t += f"Alimenti esclusi: {p['alimenti_esclusi']}\n"
    t += f"Aggiornato: {p.get('aggiornato_il')}\n"
    t += "======================\n"
    t += ("ISTRUZIONE: usa questi dati per personalizzare ogni risposta. "
          "Rivolgiti per nome. Adatta consigli agli obiettivi e restrizioni.\n")

    return {"successo": True, "profilo": p, "profilo_testuale": t}


# ----------------------------------------------------------------
# ACTION: aggiorna_profilo
# ----------------------------------------------------------------
def aggiorna_profilo(p):
    # Supporta sia singolo campo che dict multiplo
    aggiornamenti = p.get("aggiornamenti") or {}
    if not aggiornamenti and p.get("campo"):
        aggiornamenti = {p["campo"]: p.get("valore")}

    campi_validi = {k: v for k, v in aggiornamenti.items() if k in CAMPI_PROFILO_CONSENTITI}
    if not campi_validi:
        return {"successo": False, "errore": f"Nessun campo valido. Consentiti: {CAMPI_PROFILO_CONSENTITI}"}

    # Validazione enum e tipi
    for campo, valore in list(campi_validi.items()):
        if campo in ENUM_VALIDI and valore not in ENUM_VALIDI[campo]:
            return {"successo": False, "errore": f"'{valore}' non valido per '{campo}'. Valori: {ENUM_VALIDI[campo]}"}
        if campo in ("peso_kg", "altezza_cm", "obiettivo_calorie",
                     "obiettivo_proteine_g", "obiettivo_carb_g", "obiettivo_grassi_g"):
            try:
                campi_validi[campo] = float(valore)
            except (TypeError, ValueError):
                return {"successo": False, "errore": f"'{campo}' richiede un numero. Ricevuto: {valore!r}"}

    set_clause = ", ".join(f"{k} = ?" for k in campi_validi)
    valori = list(campi_validi.values()) + [1]

    conn = get_conn()
    # Prima garantisci che la riga esista
    conn.execute("INSERT OR IGNORE INTO profilo_utente (id) VALUES (1)")
    # Poi aggiorna
    conn.execute(
        f"UPDATE profilo_utente SET {set_clause}, aggiornato_il = datetime('now','localtime') WHERE id = ?",
        valori
    )
    conn.commit()
    conn.close()

    return {
        "successo": True,
        "messaggio": f"✅ Profilo aggiornato: {', '.join(campi_validi.keys())}"
    }


# ----------------------------------------------------------------
# ENTRY POINT
# ----------------------------------------------------------------
def main():
    try:
        raw = sys.stdin.read()
        params = json.loads(raw)
    except json.JSONDecodeError as e:
        out({"successo": False, "errore": f"JSON di input non valido: {e}"})
        sys.exit(1)
    except Exception as e:
        out({"successo": False, "errore": f"Errore lettura input: {e}"})
        sys.exit(1)

    azione = params.get("azione", "")

    try:
        if   azione == "insert_pasto":     result = insert_pasto(params)
        elif azione == "query_storico":    result = query_storico(params)
        elif azione == "leggi_profilo":    result = leggi_profilo()
        elif azione == "aggiorna_profilo": result = aggiorna_profilo(params)
        else:
            result = {"successo": False, "errore": f"Azione '{azione}' non riconosciuta. "
                      "Valori: insert_pasto, query_storico, leggi_profilo, aggiorna_profilo"}
    except Exception as e:
        result = {"successo": False, "errore": f"Errore interno: {e}"}

    out(result)


if __name__ == "__main__":
    main()
