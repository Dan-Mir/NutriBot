#!/usr/bin/env python3
"""
NutriBot — Setup automatico workflow n8n
=========================================
Crea tutti i workflow necessari via API REST di n8n.

PREREQUISITI:
  1. Crea un API Key in n8n:
     → Vai su http://192.168.1.147:5678
     → Menu in basso a sinistra → Settings → n8n API → Create API Key
     → Copia la chiave mostrata UNA SOLA VOLTA

  2. Assicurati di avere una credenziale OpenAI configurata in n8n.

USO:
  python3 setup_n8n.py <TUA_API_KEY>

OUTPUT:
  - 3 sub-workflow creati e attivati
  - 1 workflow principale creato
  - Istruzioni finali per collegare Telegram
"""

import sys
import json
import uuid
import urllib.request
import urllib.error

# ============================================================
# CONFIGURAZIONE
# ============================================================
N8N_URL      = "http://localhost:5678"
PROMPT_FILE  = "/home/danym/Desktop/nutrition_agent/system_prompt.md"
CERCA_FILE   = "/home/danym/Desktop/nutrition_agent/tools/cerca_open_food_facts.js"
OPENAI_MODEL = "gpt-4o-mini"   # Cambia con il modello OpenAI che preferisci


# ============================================================
# HELPERS API
# ============================================================
def uid():
    return str(uuid.uuid4())

def api_call(api_key, method, path, data=None):
    url = f"{N8N_URL}/api/v1{path}"
    body = json.dumps(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("X-N8N-API-KEY", api_key)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8")
        print(f"  ✗ HTTP {e.code}: {err[:300]}")
        raise

def load_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def strip_prompt_header(text):
    """Rimuove il blocco commento iniziale (# ...) dal system_prompt.md"""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip() == "---":
            return "\n".join(lines[i+1:]).strip()
    return text.strip()


# ============================================================
# DEFINIZIONI WORKFLOW
# ============================================================

def mk_subworkflow(name, code_js):
    """Crea un sub-workflow con 2 nodi: Trigger + Code"""
    trigger_id = uid()
    code_id    = uid()

    return {
        "name": name,
        "nodes": [
            {
                "parameters": {},
                "id": trigger_id,
                "name": "Execute Sub-Workflow Trigger",
                "type": "n8n-nodes-base.executeWorkflowTrigger",
                "typeVersion": 1,
                "position": [240, 300]
            },
            {
                "parameters": {
                    "jsCode": code_js
                },
                "id": code_id,
                "name": "Code",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [480, 300]
            }
        ],
        "connections": {
            "Execute Sub-Workflow Trigger": {
                "main": [[{"node": "Code", "type": "main", "index": 0}]]
            }
        },
        "settings": {"executionOrder": "v1"}
    }


def mk_main_workflow(sub_ids, system_prompt, cerca_js):
    """
    Crea il workflow principale:
    Telegram Trigger → IF (filtro chat_id) → AI Agent
                                                ├── Ollama Model
                                                ├── Window Buffer Memory
                                                ├── Code Tool (cerca_open_food_facts)
                                                ├── Sub-Workflow Tool (salva_pasto)
                                                ├── Sub-Workflow Tool (analizza_storico)
                                                └── Sub-Workflow Tool (gestisci_profilo)
    AI Agent → Telegram Send Message
    """
    telegram_id = uid()
    if_id       = uid()
    agent_id    = uid()
    ollama_id   = uid()
    memory_id   = uid()
    tool_cerca_id    = uid()
    tool_salva_id    = uid()
    tool_analizza_id = uid()
    tool_profilo_id  = uid()
    telegram_send_id = uid()

    salva_id, analizza_id, profilo_id = sub_ids

    return {
        "name": "NutriBot — Main",
        "nodes": [
            # --- Telegram Trigger ---
            {
                "parameters": {
                    "updates": ["message"]
                },
                "id": telegram_id,
                "name": "Telegram Trigger",
                "type": "n8n-nodes-base.telegramTrigger",
                "typeVersion": 1,
                "position": [240, 300]
            },
            # --- IF: filtra solo il tuo chat_id ---
            {
                "parameters": {
                    "conditions": {
                        "options": {
                            "caseSensitive": True,
                            "leftValue": "",
                            "typeValidation": "strict"
                        },
                        "conditions": [
                            {
                                "id": uid(),
                                "leftValue": "={{ $json.message.chat.id.toString() }}",
                                "rightValue": "={{ $env.TELEGRAM_ALLOWED_USER_ID }}",
                                "operator": {
                                    "type": "string",
                                    "operation": "equals"
                                }
                            }
                        ],
                        "combinator": "and"
                    },
                    "options": {}
                },
                "id": if_id,
                "name": "Solo utente autorizzato",
                "type": "n8n-nodes-base.if",
                "typeVersion": 2,
                "position": [480, 300]
            },
            # --- AI Agent ---
            {
                "parameters": {
                    "promptType": "define",
                    "text": "={{ $json.message.text }}",
                    "options": {
                        "systemMessage": system_prompt,
                        "maxIterations": 10,
                        "returnIntermediateSteps": False
                    }
                },
                "id": agent_id,
                "name": "AI Agent",
                "type": "@n8n/n8n-nodes-langchain.agent",
                "typeVersion": 1.7,
                "position": [760, 300]
            },
            # --- OpenAI Chat Model ---
            {
                "parameters": {
                    "model": OPENAI_MODEL,
                    "options": {}
                },
                "id": ollama_id,
                "name": "OpenAI Chat Model",
                "type": "@n8n/n8n-nodes-langchain.lmChatOpenAi",
                "typeVersion": 1,
                "position": [560, 520]
            },
            # --- Window Buffer Memory ---
            {
                "parameters": {
                    "sessionIdType": "fromInput",
                    "sessionKey": "={{ $json.message.chat.id }}",
                    "contextWindowLength": 20
                },
                "id": memory_id,
                "name": "Window Buffer Memory",
                "type": "@n8n/n8n-nodes-langchain.memoryBufferWindow",
                "typeVersion": 1.3,
                "position": [760, 520]
            },
            # --- Code Tool: cerca_open_food_facts ---
            {
                "parameters": {
                    "name": "cerca_open_food_facts",
                    "description": "Cerca un prodotto alimentare su Open Food Facts e restituisce i valori nutrizionali per 100g. Usalo quando l'utente menziona un prodotto commerciale specifico (es. 'Barilla Fusilli', 'Mulino Bianco Fette Biscottate'). Input: { prodotto: 'nome del prodotto' }",
                    "language": "javaScript",
                    "jsCode": cerca_js,
                    "specifyInputSchema": True,
                    "inputSchema": json.dumps({"type": "object", "properties": {"prodotto": {"type": "string", "description": "Nome del prodotto alimentare da cercare su Open Food Facts"}}, "required": ["prodotto"]})
                },
                "id": tool_cerca_id,
                "name": "Tool: Cerca OpenFoodFacts",
                "type": "@n8n/n8n-nodes-langchain.toolCode",
                "typeVersion": 1.1,
                "position": [960, 520]
            },
            # --- Execute Workflow Tool: salva_pasto ---
            {
                "parameters": {
                    "name": "salva_pasto",
                    "description": "Salva un pasto nel DB. Usalo DOPO aver scalato i valori nutrizionali sulla quantita consumata. Input: { data_pasto, tipo_pasto, nome_alimento, quantita_grammi, calorie, proteine, carboidrati, grassi, fonte_dati }",
                    "workflowId": salva_id,
                    "options": {}
                },
                "id": tool_salva_id,
                "name": "Tool: Salva Pasto",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 1.2,
                "position": [1160, 520]
            },
            # --- Execute Workflow Tool: analizza_storico ---
            {
                "parameters": {
                    "name": "analizza_storico",
                    "description": "Analizza lo storico nutrizionale degli ultimi N giorni. Restituisce medie e dettaglio giornaliero. Usalo per report o analisi proattiva. Input: { giorni: 14 }",
                    "workflowId": analizza_id,
                    "options": {}
                },
                "id": tool_analizza_id,
                "name": "Tool: Analizza Storico",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 1.2,
                "position": [1360, 520]
            },
            # --- Execute Workflow Tool: gestisci_profilo ---
            {
                "parameters": {
                    "name": "gestisci_profilo_utente",
                    "description": "Legge o aggiorna il profilo utente (nome, peso, obiettivi, restrizioni). LEGGI al primo messaggio di ogni sessione. AGGIORNA quando l'utente comunica nuovi dati. Input: { azione: 'leggi' } o { azione: 'aggiorna', campo: 'peso_kg', valore: 74.5 }",
                    "workflowId": profilo_id,
                    "options": {}
                },
                "id": tool_profilo_id,
                "name": "Tool: Gestisci Profilo",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 1.2,
                "position": [1560, 520]
            },
            # --- Telegram Send ---
            {
                "parameters": {
                    "chatId": "={{ $('Telegram Trigger').item.json.message.chat.id }}",
                    "text": "={{ $json.output }}",
                    "additionalFields": {"parse_mode": "Markdown"}
                },
                "id": telegram_send_id,
                "name": "Invia Risposta Telegram",
                "type": "n8n-nodes-base.telegram",
                "typeVersion": 1,
                "position": [1000, 300]
            }
        ],
        "connections": {
            # Main flow
            "Telegram Trigger": {
                "main": [[{"node": "Solo utente autorizzato", "type": "main", "index": 0}]]
            },
            "Solo utente autorizzato": {
                "main": [
                    [{"node": "AI Agent", "type": "main", "index": 0}],  # TRUE
                    []                                                     # FALSE (stop)
                ]
            },
            "AI Agent": {
                "main": [[{"node": "Invia Risposta Telegram", "type": "main", "index": 0}]]
            },
            # LangChain connections
            "OpenAI Chat Model": {
                "ai_languageModel": [[{"node": "AI Agent", "type": "ai_languageModel", "index": 0}]]
            },
            "Window Buffer Memory": {
                "ai_memory": [[{"node": "AI Agent", "type": "ai_memory", "index": 0}]]
            },
            "Tool: Cerca OpenFoodFacts": {
                "ai_tool": [[{"node": "AI Agent", "type": "ai_tool", "index": 0}]]
            },
            "Tool: Salva Pasto": {
                "ai_tool": [[{"node": "AI Agent", "type": "ai_tool", "index": 0}]]
            },
            "Tool: Analizza Storico": {
                "ai_tool": [[{"node": "AI Agent", "type": "ai_tool", "index": 0}]]
            },
            "Tool: Gestisci Profilo": {
                "ai_tool": [[{"node": "AI Agent", "type": "ai_tool", "index": 0}]]
            }
        },
        "settings": {"executionOrder": "v1"}
    }


# ============================================================
# MAIN
# ============================================================
def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("Uso: python3 setup_n8n.py <TUA_API_KEY>")
        sys.exit(1)

    api_key = sys.argv[1].strip()

    # --- Test connessione ---
    print("Connessione a n8n...")
    try:
        existing = api_call(api_key, "GET", "/workflows?limit=5")
        print(f"  ✓ n8n raggiungibile — {len(existing.get('data', []))} workflow esistenti")
    except Exception:
        print("  ✗ Impossibile connettersi a n8n. Verifica che sia in esecuzione e che l'API key sia corretta.")
        sys.exit(1)

    # --- Carica file sorgente ---
    print("\nCaricamento file sorgente...")
    system_prompt = strip_prompt_header(load_text(PROMPT_FILE))
    cerca_js      = load_text(CERCA_FILE)
    print(f"  ✓ system_prompt.md ({len(system_prompt)} chars)")
    print(f"  ✓ cerca_open_food_facts.js ({len(cerca_js)} chars)")

    # Leggi i codici JS dei 3 tool SQLite
    salva_js    = load_text("/home/danym/Desktop/nutrition_agent/tools/salva_pasto_sqlite.js")
    analizza_js = load_text("/home/danym/Desktop/nutrition_agent/tools/analizza_storico_sqlite.js")
    profilo_js  = load_text("/home/danym/Desktop/nutrition_agent/tools/gestisci_profilo_utente.js")

    # --- Pulizia workflow NutriBot esistenti ---
    print("\nPulizia workflow NutriBot esistenti...")
    all_wfs = api_call(api_key, "GET", "/workflows?limit=100")
    deleted = 0
    for wf in all_wfs.get("data", []):
        if wf["name"].startswith("NutriBot"):
            try:
                api_call(api_key, "POST", f"/workflows/{wf['id']}/deactivate", {})
            except Exception:
                pass
            api_call(api_key, "DELETE", f"/workflows/{wf['id']}")
            print(f"  ✗ Eliminato: '{wf['name']}' (id={wf['id']})")
            deleted += 1
    if deleted == 0:
        print("  (nessun workflow NutriBot trovato)")

    # --- Crea sub-workflow ---
    print("\nCreazione sub-workflow...")
    sub_ids = []
    sub_defs = [
        ("NutriBot — Sub: Salva Pasto",       salva_js),
        ("NutriBot — Sub: Analizza Storico",   analizza_js),
        ("NutriBot — Sub: Gestisci Profilo",   profilo_js),
    ]

    for name, code_js in sub_defs:

        wf_data = mk_subworkflow(name, code_js)
        created = api_call(api_key, "POST", "/workflows", wf_data)
        wf_id = created["id"]
        # Attiva il sub-workflow
        try:
            api_call(api_key, "POST", f"/workflows/{wf_id}/activate", {})
            print(f"  ✓ '{name}' creato e attivato (id={wf_id})")
        except Exception:
            print(f"  ✓ '{name}' creato (id={wf_id}) — attivazione manuale necessaria")
        sub_ids.append(wf_id)

    salva_id, analizza_id, profilo_id = sub_ids

    # --- Crea workflow principale ---
    print("\nCreazione workflow principale...")
    main_name = "NutriBot — Main"

    main_wf = mk_main_workflow(sub_ids, system_prompt, cerca_js)
    created_main = api_call(api_key, "POST", "/workflows", main_wf)
    main_id = created_main["id"]
    print(f"  ✓ '{main_name}' creato (id={main_id})")
    print("    ⚠ NON attivato: configura prima la credenziale Telegram")

    # --- Riepilogo finale ---
    print(f"""
╔══════════════════════════════════════════════════════════╗
║              SETUP COMPLETATO ✓                          ║
╠══════════════════════════════════════════════════════════╣
║  Sub: Salva Pasto      → id {salva_id[:8]}...           ║
║  Sub: Analizza Storico → id {analizza_id[:8]}...        ║
║  Sub: Gestisci Profilo → id {profilo_id[:8]}...         ║
║  Main Workflow         → id {main_id[:8]}...            ║
╠══════════════════════════════════════════════════════════╣
║  PASSI FINALI (interfaccia n8n):                         ║
║                                                          ║
║  1. Credentials → Add → OpenAI                          ║
║     → incolla API Key → salva "OpenAI NutriBot"          ║
║                                                          ║
║  2. Credentials → Add → Telegram                        ║
║     → incolla Bot Token → salva "NutriBot Telegram"      ║
║                                                          ║
║  3. Apri "NutriBot — Main":                              ║
║     → nodo "OpenAI Chat Model" → seleziona credenziale   ║
║     → nodi Telegram → seleziona credenziale Telegram     ║
║                                                          ║
║  4. Attiva il workflow e scrivi al bot!                  ║
╚══════════════════════════════════════════════════════════╝
""")


if __name__ == "__main__":
    main()
