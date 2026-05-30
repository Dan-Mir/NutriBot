// ============================================================
// TOOL: gestisci_profilo_utente  ★ MEMORIA PERMANENTE
// ============================================================
// Scopo: Legge o aggiorna il profilo dell'utente nel DB SQLite.
// È la "memoria a lungo termine" dell'agente: sopravvive a
// riavvii e reset della window buffer di n8n.
//
// ARCHITETTURA IN N8N (2 soli nodi nel sub-workflow):
//   [Execute Sub-Workflow Trigger] → [Nodo Code: questo file]
//
// QUANDO USARLO:
//   - LEGGI: obbligatorio al primo messaggio di ogni sessione
//   - AGGIORNA: ogni volta che l'utente comunica nuovo peso,
//     obiettivi, restrizioni, o dati anagrafici
//
// PARAMETRI ATTESI DALL'LLM:
//   Leggere:   { "azione": "leggi" }
//   Aggiornare un campo:
//              { "azione": "aggiorna", "campo": "peso_kg", "valore": 74.5 }
//   Aggiornare più campi:
//              { "azione": "aggiorna_multiplo",
//                "aggiornamenti": { "peso_kg": 74.5, "obiettivo_calorie": 1900 } }
//
// Campi aggiornabili: nome, cognome, data_nascita, sesso,
//   peso_kg, altezza_cm, obiettivo_calorie, obiettivo_proteine_g,
//   obiettivo_carb_g, obiettivo_grassi_g, livello_attivita,
//   obiettivo_dieta, note_mediche, alimenti_esclusi
// ============================================================

const { execSync } = require('child_process');

function parseToolInput() {
  const raw = $input.first().json || {};
  if (typeof raw === 'string') { try { return JSON.parse(raw); } catch(e) { return {}; } }
  if (raw.query !== undefined) { return typeof raw.query === 'string' ? JSON.parse(raw.query) : (raw.query || {}); }
  return raw;
}
const params = parseToolInput();
const azione = (params.azione || "leggi").toLowerCase();

// Mappa l'azione verso il formato atteso da db_helper.py
let args;
if (azione === "leggi") {
  args = { azione: "leggi_profilo" };
} else if (azione === "aggiorna") {
  args = { azione: "aggiorna_profilo", campo: params.campo, valore: params.valore };
} else if (azione === "aggiorna_multiplo") {
  args = { azione: "aggiorna_profilo", aggiornamenti: params.aggiornamenti };
} else {
  return [{ json: {
    successo: false,
    errore: `Azione "${azione}" non valida. Usa: leggi | aggiorna | aggiorna_multiplo`
  }}];
}

// Chiama db_helper.py via stdin
try {
  const output = execSync(
    'python3 /home/danym/Desktop/nutrition_agent/db_helper.py',
    { input: JSON.stringify(args), encoding: 'utf8', timeout: 8000 }
  );
  return [{ json: JSON.parse(output) }];
} catch (e) {
  return [{ json: { successo: false, errore: e.message } }];
}
