// ============================================================
// TOOL: analizza_storico_sqlite
// ============================================================
// Scopo: Legge gli ultimi N giorni dal database SQLite,
// aggrega i macronutrienti per giorno, e restituisce un report
// testuale strutturato che l'LLM interpreta e commenta.
//
// ARCHITETTURA IN N8N (2 soli nodi nel sub-workflow):
//   [Execute Sub-Workflow Trigger] → [Nodo Code: questo file]
//
// PARAMETRI ATTESI DALL'LLM:
//   { "giorni": 14 }     (number, 1-90; default 14)
// ============================================================

const { execSync } = require('child_process');

function parseToolInput() {
  const raw = $input.first().json || {};
  if (typeof raw === 'string') { try { return JSON.parse(raw); } catch(e) { return {}; } }
  if (raw.query !== undefined) { return typeof raw.query === 'string' ? JSON.parse(raw.query) : (raw.query || {}); }
  return raw;
}
const inputJson = parseToolInput();

// Numero di giorni (validato: 1-90, default 14)
let giorni = parseInt(inputJson.giorni, 10);
if (isNaN(giorni) || giorni <= 0) giorni = 14;
if (giorni > 90) giorni = 90;

const args = { azione: "query_storico", giorni };

try {
  const output = execSync(
    'python3 /home/danym/Desktop/nutrition_agent/db_helper.py',
    { input: JSON.stringify(args), encoding: 'utf8', timeout: 8000 }
  );
  return [{ json: JSON.parse(output) }];
} catch (e) {
  return [{ json: { successo: false, errore: e.message } }];
}
