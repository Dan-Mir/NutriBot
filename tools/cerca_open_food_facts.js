// ============================================================
// TOOL: cerca_open_food_facts
// ============================================================
// Scopo: Cerca un prodotto alimentare su Open Food Facts e
// restituisce i valori nutrizionali per 100g.
//
// CONFIGURAZIONE IN N8N:
//   - Tipo nodo: "Code Tool" (dentro AI Agent) OPPURE nodo "Code"
//     in un sub-workflow collegato all'AI Agent come Tool.
//   - Il parametro in ingresso (definito nello schema del Tool) è:
//       prodotto (string) — es. "Barilla Penne Rigate"
//
// PARAMETRO ATTESO DALL'LLM:
//   { "prodotto": "nome del prodotto da cercare" }
// ============================================================

// --- Leggi il parametro passato dall'LLM ---
// Gestisce i vari formati di input di n8n toolCode/toolWorkflow:
// { prodotto: "..." } diretto, { query: '{"prodotto":"..."}' } wrapped, o stringa grezza
function parseToolInput() {
  const raw = $input.first().json;
  if (!raw) return {};
  if (typeof raw === 'string') {
    try { return JSON.parse(raw); } catch(e) { return { prodotto: raw }; }
  }
  if (raw.query !== undefined) {
    if (typeof raw.query === 'string') {
      try { return JSON.parse(raw.query); } catch(e) { return { prodotto: raw.query }; }
    }
    return raw.query || {};
  }
  return raw;
}
const toolInput = parseToolInput();
const nomeProdotto = toolInput.prodotto || "";

// Validazione: se il nome è vuoto, esci subito con un errore chiaro
if (!nomeProdotto || nomeProdotto.trim() === "") {
  return JSON.stringify({
    successo: false,
    errore: "Parametro 'prodotto' mancante o vuoto. L'LLM deve fornire un nome di prodotto.",
    dati: null
  });
}

// --- Costruisci l'URL di ricerca per Open Food Facts ---
// Usiamo l'endpoint di ricerca testuale con output JSON.
// Limitiamo a 5 risultati (page_size=5) per prendere il più rilevante.
// "lc=it" → lingua italiana preferita nei risultati
const urlEncoded = encodeURIComponent(nomeProdotto.trim());
const apiUrl = `https://world.openfoodfacts.org/cgi/search.pl?search_terms=${urlEncoded}&search_simple=1&action=process&json=1&page_size=5&lc=it`;

// --- Esegui la richiesta HTTP GET all'API pubblica ---
// $helpers.httpRequest è il metodo nativo di n8n per le chiamate HTTP
// nei nodi Code. Non richiede librerie esterne.
let risposta;
try {
  risposta = await $helpers.httpRequest({
    method: "GET",
    url: apiUrl,
    headers: {
      // È buona prassi identificare la propria applicazione con uno User-Agent
      "User-Agent": "NutriAgente-n8n/1.0 (Raspberry Pi; automazione personale)"
    },
    // returnFullResponse: false → ottieni direttamente il body già parsato come JSON
    returnFullResponse: false
  });
} catch (erroreRete) {
  // Se la chiamata HTTP fallisce (es. nessuna connessione), restituisci l'errore
  return JSON.stringify({
    successo: false,
    errore: `Errore di rete durante la chiamata a Open Food Facts: ${erroreRete.message}`,
    dati: null
  });
}

// --- Verifica che la risposta contenga prodotti ---
if (!risposta.products || risposta.products.length === 0) {
  return JSON.stringify({
    successo: false,
    errore: `Nessun prodotto trovato su Open Food Facts per: "${nomeProdotto}". Usa una stima LLM.`,
    dati: null
  });
}

// --- Estrai il primo risultato (il più rilevante) ---
const prodotto = risposta.products[0];

// Il sotto-oggetto 'nutriments' contiene tutti i valori nutrizionali.
// I campi terminano con '_100g' per i valori per 100g di prodotto.
const nutriments = prodotto.nutriments || {};

// Estrai i 4 macronutrienti principali per 100g.
// Usa parseFloat con fallback a 0 se il campo non esiste.
const caloriePer100g    = parseFloat(nutriments["energy-kcal_100g"] || nutriments["energy_100g"] || 0);
const proteinePer100g   = parseFloat(nutriments["proteins_100g"]    || 0);
const carboidratiPer100g = parseFloat(nutriments["carbohydrates_100g"] || 0);
const grassiPer100g     = parseFloat(nutriments["fat_100g"]         || 0);

// Estrai il nome del prodotto trovato per trasparenza verso l'LLM
const nomeTrovato = prodotto.product_name_it   // Preferisci il nome in italiano
                 || prodotto.product_name      // Fallback al nome generico
                 || nomeProdotto;              // Fallback al termine di ricerca

// Arrotonda i valori al primo decimale per pulizia
const arrotonda = (n) => Math.round(n * 10) / 10;

// --- Restituisci il risultato strutturato all'LLM ---
return JSON.stringify({
  successo: true,
  errore: null,
  dati: {
    nome_trovato:        nomeTrovato,
    calorie_100g:        arrotonda(caloriePer100g),
    proteine_100g:       arrotonda(proteinePer100g),
    carboidrati_100g:    arrotonda(carboidratiPer100g),
    grassi_100g:         arrotonda(grassiPer100g),
    fonte:               "OpenFoodFacts",
    nota_per_llm: `Valori per 100g. Ricorda di moltiplicare per (quantita_grammi / 100) prima di salvare.`
  }
});
