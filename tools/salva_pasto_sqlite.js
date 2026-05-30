// ============================================================
// TOOL: salva_pasto_sqlite
// ============================================================
// Scopo: Valida i dati nutrizionali ricevuti dall'LLM e li salva
// nel database SQLite tramite db_helper.py.
//
// ARCHITETTURA IN N8N (2 soli nodi nel sub-workflow):
//   [Execute Sub-Workflow Trigger] → [Nodo Code: questo file]
//
// Prerequisiti:
//   - NODE_FUNCTION_ALLOW_BUILTIN=child_process nel servizio n8n (già configurato)
//   - db_helper.py in /home/danym/Desktop/nutrition_agent/
//
// PARAMETRI ATTESI DALL'LLM:
//   {
//     "data_pasto":      "2026-05-25",        (YYYY-MM-DD)
//     "tipo_pasto":      "Pranzo",            (Colazione|Pranzo|Cena|Snack)
//     "nome_alimento":   "Petto di pollo",
//     "quantita_grammi": 180,
//     "calorie":         297.0,               (già scalato sulla quantità, non per 100g)
//     "proteine":        55.8,
//     "carboidrati":     0.0,
//     "grassi":          9.5,
//     "fonte_dati":      "OpenFoodFacts",     (OpenFoodFacts|LLM|Manuale)
//     "note":            "cottura al forno"   (opzionale)
//   }
// ============================================================

const { execSync } = require('child_process');

// n8n toolWorkflow v1.2 può passare l'input come { query: '{"tipo_pasto":...}' }
// oppure direttamente come oggetto — gestiamo entrambi i casi
function parseToolInput() {
  const raw = $input.first().json || {};
  if (typeof raw === 'string') { try { return JSON.parse(raw); } catch(e) { return {}; } }
  if (raw.query !== undefined) { return typeof raw.query === 'string' ? JSON.parse(raw.query) : (raw.query || {}); }
  return raw;
}
const input = parseToolInput();

// Validazione rapida del tipo pasto (check enum)
const tipiOk = ["Colazione", "Pranzo", "Cena", "Snack"];
if (!tipiOk.includes(input.tipo_pasto)) {
  return [{ json: {
    successo: false,
    errore: `tipo_pasto non valido: "${input.tipo_pasto}". Valori accettati: ${tipiOk.join(", ")}`
  }}];
}

// Arrotonda al primo decimale
const r = n => Math.round(parseFloat(n || 0) * 10) / 10;

// Costruisci il payload per db_helper.py
const args = {
  azione:          "insert_pasto",
  data_pasto:      input.data_pasto,
  tipo_pasto:      input.tipo_pasto,
  nome_alimento:   String(input.nome_alimento || "").trim().substring(0, 200),
  quantita_grammi: r(input.quantita_grammi),
  calorie:         r(input.calorie),
  proteine:        r(input.proteine),
  carboidrati:     r(input.carboidrati),
  grassi:          r(input.grassi),
  fonte_dati:      ["OpenFoodFacts","LLM","Manuale"].includes(input.fonte_dati) ? input.fonte_dati : "LLM",
  note:            input.note || null
};

// Chiama db_helper.py via stdin (nessun problema di quoting con nomi come "McDonald's")
try {
  const output = execSync(
    'python3 /home/danym/Desktop/nutrition_agent/db_helper.py',
    { input: JSON.stringify(args), encoding: 'utf8', timeout: 8000 }
  );
  return [{ json: JSON.parse(output) }];
} catch (e) {
  return [{ json: { successo: false, errore: e.message } }];
}
