# CLAUDE.md — Assistente Nutrizionale Autonomo (n8n)
> File di tracking per continuità tra sessioni AI.
> Aggiorna questo file a ogni sessione di sviluppo significativa.

---

## Stato del Progetto

**Fase attuale**: Refactoring Multi-Tenant in corso ✅ — Repository inizializzata su Git (Branch: `main` e `dev`). Abbiamo delineato nuove funzionalità per supportare Personal Trainer e Clienti multipli.

**Ultimo aggiornamento**: 30 maggio 2026

---

## Struttura dei File

```
nutrition_agent/
├── .env.example                    ✅  Template variabili d'ambiente
├── .env                            ✅  File reale (non su Git — compilato dall'utente)
├── init_db.sql                     ✅  Schema SQLite (2 tabelle, 3 viste)
├── system_prompt.md                ✅  System message per il nodo AI Agent di n8n
├── diario_alimentare.db            ✅  Database SQLite inizializzato
└── tools/
    ├── cerca_open_food_facts.js    ✅  Tool 1: ricerca Open Food Facts
    ├── salva_pasto_sqlite.js       ✅  Tool 2: salvataggio pasto nel DB
    ├── analizza_storico_sqlite.js  ✅  Tool 3: analisi storico N giorni
    └── gestisci_profilo_utente.js  ✅  Tool 4: lettura/aggiornamento profilo
```

---

## Schema Database (SQLite)

**File**: `/home/danym/Desktop/nutrition_agent/diario_alimentare.db`

### Tabelle
| Tabella | Scopo |
|---------|-------|
| `diario_alimentare` | Una riga per ogni alimento registrato. Chiave: `id` (autoincrement). |
| `profilo_utente` | Profilo singolo (id=1 always). Nome, anagrafica, peso, obiettivi, restrizioni. |

### Viste
| Vista | Scopo |
|-------|-------|
| `riepilogo_giornaliero` | SUM macro per data, ordinato DESC |
| `ultimi_14_giorni` | Shortcut di `riepilogo_giornaliero` filtrato agli ultimi 14gg |
| `profilo_completo` | `profilo_utente` + campi calcolati: età, BMI, TDEE (Mifflin-St Jeor) |

### Campi chiave `diario_alimentare`
`id, inserito_il, data_pasto, tipo_pasto, nome_alimento, quantita_grammi, calorie, proteine, carboidrati, grassi, fonte_dati, note`

### Campi chiave `profilo_utente`
`id=1, nome, cognome, data_nascita, sesso, peso_kg, altezza_cm, obiettivo_calorie, obiettivo_proteine_g, obiettivo_carb_g, obiettivo_grassi_g, livello_attivita, obiettivo_dieta, note_mediche, alimenti_esclusi, aggiornato_il`

---

## Architettura dei Tool in n8n

Ogni tool è un **sub-workflow** collegato all'AI Agent come "Execute Sub-Workflow Tool".

### Tool 1: `cerca_open_food_facts`
- **Nodi**: Code (1 nodo, autocontenuto)
- **HTTP**: `$helpers.httpRequest()` → `world.openfoodfacts.org/cgi/search.pl`
- **Output LLM**: `{ successo, dati: { nome_trovato, calorie_100g, proteine_100g, carboidrati_100g, grassi_100g } }`

### Tool 2: `salva_pasto_sqlite`
- **Nodi**: Code (valida) → SQLite (INSERT) → Code (conferma)
- **Nodo SQLite**: modalità "Insert", tabella `diario_alimentare`
- **Whitelist campi**: validazione esplicita di tipo_pasto e fonte_dati via enum

### Tool 3: `analizza_storico_sqlite`
- **Nodi**: Code (genera query SQL) → SQLite (Execute Query) → Code (formatta report)
- **SQL**: `SELECT ... GROUP BY data_pasto WHERE data_pasto >= date('now', '-N days')`
- **Output LLM**: report testuale + dati grezzi + statistiche aggregate (media, max, min)
- ⚠️ Il codice del Nodo 2 (formatter) è nel file commentato — de-commentare nel secondo nodo

### Tool 4: `gestisci_profilo_utente`
- **Nodi**: Code (prepara query) → SQLite (Execute Query) → Code (formatta risposta)
- **Azioni**: `leggi` | `aggiorna` | `aggiorna_multiplo`
- **Sicurezza**: whitelist esplicita dei campi aggiornabili, escape apici, validazione enum
- ⚠️ Il codice del Nodo 3 (formatter) è nel file commentato — de-commentare nel terzo nodo
- **CRITICO**: L'LLM deve chiamare `leggi` al primo messaggio di ogni sessione (carica il "profilo account")

---

## Memoria della Conversazione — Come Funziona

n8n AI Agent usa un **Window Buffer Memory** (di default 10-20 messaggi).

**Implicazioni**:
- ✅ La conversazione corrente è disponibile per ragionamento multi-turno
- ❌ Non persiste tra sessioni diverse (riavvio del workflow = memoria azzerata)
- ❌ Non scala per conversazioni molto lunghe (messaggi troppo vecchi vengono dimenticati)

**Soluzione implementata — Memoria a 2 livelli**:
1. **Volatile (Window Buffer)**: accumulo intra-sessione (combina "ho mangiato pasta" + "150g")
2. **Persistente (SQLite `profilo_utente`)**: "account" dell'utente — nome, peso, obiettivi, restrizioni

Il System Prompt istruisce l'LLM a:
1. Caricare il profilo al PRIMO messaggio di ogni sessione
2. Aggiornare il profilo immediatamente quando arrivano nuovi dati
3. Non chiedere mai informazioni già presenti nel profilo

---

## TODO — Prossimi Passi di Sviluppo

### Alta priorità (Refactoring Architetturale Multi-Tenant)
- [ ] Modificare `init_db.sql` introducendo identificativi per multi-utente (es. `telegram_chat_id` al posto di `id=1`).
- [ ] Creare tabella per gli account "Personal Trainer" per associare gli utenti ai rispettivi professionisti.
- [ ] Aggiornare i vari tools `.js` per usare dinamicamente il `chat_id` e non valori hardcoded.

### Media priorità
- [ ] Generazione deterministica di grafici (script per produrre grafici sulle assunzioni nutrizionali e invio via Telegram).
- [ ] Lettura dei Barcode dalle immagini inviate dagli utenti, sfruttando Open Food Facts (senza o con appoggio di modelli LLM Vision).
- [ ] Implementare conferme e verifiche se le kcal riconosciute eccedono soglie irragionevoli (prevenzione allucinazioni dell'AI).
- [ ] Configurare il bot Telegram in n8n (Trigger: Telegram, Webhook mode) per iniziare i test.
- [ ] Scegliere il provider LLM: Ollama locale vs OpenAI/Anthropic.

### Bassa priorità / Idee future
- [ ] Gestione ripresa di sessione sicura qualora l'utente perda il `telegram_chat_id`.
- [ ] Passaggio da SQLite a PostgreSQL se sale il carico e per evitare problemi di lock in scrittura.
- [ ] Export CSV del diario alimentare per Personal Trainer
- [ ] Reminder automatici via Telegram (es. "non hai ancora inserito la cena")

---

## Comandi Utili

```bash
# Percorso base
cd /home/danym/Desktop/nutrition_agent

# Verifica DB
sqlite3 diario_alimentare.db ".tables"
sqlite3 -column -header diario_alimentare.db "SELECT * FROM profilo_completo;"
sqlite3 -column -header diario_alimentare.db "SELECT * FROM riepilogo_giornaliero;"

# Aggiorna profilo manualmente (prima di far girare il bot)
sqlite3 diario_alimentare.db "UPDATE profilo_utente SET nome='Mario', cognome='Rossi', peso_kg=78, altezza_cm=178, data_nascita='1990-03-15', sesso='M', livello_attivita='moderato', obiettivo_dieta='mantenimento' WHERE id=1;"

# Re-inizializza DB (ATTENZIONE: cancella tutti i dati!)
# sqlite3 diario_alimentare.db < init_db.sql

# Backup DB
cp diario_alimentare.db diario_alimentare.db.bak

# Test API Open Food Facts da terminale
curl -s "https://world.openfoodfacts.org/cgi/search.pl?search_terms=barilla+penne&search_simple=1&action=process&json=1&page_size=1" | python3 -m json.tool | grep -A5 '"energy-kcal_100g"'
```

---

## Note Architetturali

- **SQLite su Raspberry Pi**: il file `.db` vive in `/home/danym/Desktop/nutrition_agent/`. Assicurarsi che il processo n8n abbia i permessi di lettura/scrittura su quella path.
- **n8n SQLite node**: usa il percorso assoluto al file `.db` nella configurazione del nodo. In Docker, montare il volume corrispondente.
- **Valori nutrizionali**: sempre salvati per la quantità effettiva consumata (non per 100g). La scalatura avviene nel Code node del tool `salva_pasto_sqlite`.
- **TDEE**: calcolato con la formula di Mifflin-St Jeor nella vista `profilo_completo`. Richiede peso, altezza, data_nascita e sesso compilati nel profilo.
- **Re-init DB**: `init_db.sql` usa `CREATE TABLE IF NOT EXISTS` e `INSERT OR IGNORE` → sicuro da rieseguire senza perdere dati esistenti. Le viste usano `DROP VIEW IF EXISTS` → vengono ricreate ad ogni esecuzione.
