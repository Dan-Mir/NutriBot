# NutriBot

NutriBot è un agente AI nutrizionale autonomo basato su n8n, progettato per assistere utenti e Personal Trainer nel monitoraggio delle abitudini alimentari.

## Funzionalità
- 🗣️ **Interfaccia Naturale**: Inserisci i pasti semplicemente parlando all'Agente.
- 🔍 **Integrazione Open Food Facts**: Recupero accurato dei dati nutrizionali di migliaia di prodotti.
- 📊 **Tracciamento Multi-Tenant**: Gestione di molteplici profili utente e statistiche tramite Telegram (In Sviluppo).
- 🧠 **AI Agent**: Autonomia nell'estrazione e associazione dei parametri (Proteine, Grassi, Carboidrati, Kcal).

## Setup e Architettura
- **Database**: SQLite locale
- **Logica Core**: Workflow e Nodi Custom su n8n
- **AI**: Integrabile sia con modelli locali (es. Ollama) che esterni (OpenAI / Anthropic).

Per maggiori dettagli sui progressi e sull'architettura, consulta i file `CLAUDE.md` e `brainstorming_e_sviluppo.md`.