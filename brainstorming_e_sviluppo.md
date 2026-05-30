# Brainstorming e Sviluppo: NutriBot AI in n8n

## 1. Architettura Attuale vs Necessità
Al momento, il progetto è disegnato per l'utilizzo su "utente singolo" (`id=1 always` nel database per il profilo).
Per rilasciare il prodotto a Personal Trainer (PT), Nutrizionisti e ai loro clienti, **il refactoring lato Database e Logica Tools è strettamente necessario prima di andare troppo avanti in produzione.** 

### Refactoring Multi-Tenant (Necessario Ora)
- **Telegram Chat ID**: L'utente su Telegram e il cliente nel DB devono essere allineati usando il `telegram_chat_id`. Quando un utente scrive, n8n deve passare questo chat ID al Database per caricare o creare il profilo corrispondente.
- **Relazione PT-Clienti**: 
  - Vanno create due tabelle separate per i permessi o i ruoli (es. `utenti` con campo `ruolo: 'pt' | 'cliente'`).
  - L'utente `cliente` deve avere un campo `pt_id` per legarsi al proprio Personal Trainer.
- **Tools n8n**: I tool (`gestisci_profilo_utente.js`, `salva_pasto_sqlite.js`, ecc.) devono smettere di aggiornare hard-coded l'id 1, e dinamizzare gli input prendendo il `chat_id`.

## 2. Nuove Feature Emerse (Use Cases)

### A. Grafici e Reportistica (Vison PT e Cliente)
- **Determinismo nei Grafici**: n8n o un microservizio Python devono usare i dati dal db SQLite per generare un'immagine png (tramite Chart.js, QuickChart, o matplotlib su python via "Execute Command") e rimandarla su Telegram al posto di un riassunto a testo.
- **Accesso PT**: Un PT nel suo canale chat con il bot potrebbe usare dei comandi particolari come `/report @mario_rossi` per ricevere il report di un suo cliente e commentarlo. Il sistema deve validare che `@mario_rossi` è registrato e legato al PT in questione.

### B. Barcode Scanning
- L'utente può scattare la foto di un prodotto alimentare/etichetta dal telefono e mandarla via Telegram al Bot.
- n8n scarica l'immagine:
  - Fase 1: Estrazione codice a barre tramite un nodo n8n (API terza o script python con `pyzbar`). 
    - _Vantaggio_: Se estratto il barcode, l'API OpenFoodFacts è deterministica e facile.
  - Fase 2 (Fallback): Se il codice non è a barre ma sono scritte, l'AGENTE (Multimodal) legge la scatola e i valori nutrizionali, salvando in formato JSON il prodotto.

### C. Analisi Foto Piatto (Vision)
- I clienti spesso dimenticano le grammature. Mandando un'immagine del piatto ("piatto di pasta al sugo, circa 200g"), un LLM Vision integrato in n8n identifica i cibi, fa una stima e aggiorna lo storico.

## 3. Vulnerabilità, Limitazioni e Rischi

1. **Sicurezza e Privacy (GDPR)**:
   - Contiene dati di peso, età, intolleranze/patologie (dati sensibili sanitari).
   - In un ambiente multi-tenant SQLite in locale, attenzione alle injection. Un payload malizioso da Telegram non deve compromettere il DB.
2. **Concurrency SQLite**:
   - Qualora NutriBot fosse utilizzato da dozzine di clienti nello stesso istante, i lock in scrittura di SQLite in n8n potrebbero generare errori di timeout. Prevedere migration a PostgreSQL prima di lanciare il servizio a un numero consistente di utenti.
3. **Ghosting / Perdita del Thread LLM**: 
   - Se un utente cambia account o resetta la chat di Telegram perderà i vecchi thread n8n window_buffer, ma i dati nutrizionali sono sani e salvi su the SQLite. L'agente dovrà caricare lo storico del nuovo utente associando il nuovo chat ID mediante codice OTP o mail.
4. **Allucinazioni LLM sulle Quantità**:
   - L'LLM potrebbe segnare 1000 Kcal invece di 100 Kcal per sviste sui pesi (mg vs grammi vs kg). Bisogna implementare un meccanismo di "Confirm" ("Vuoi che registro 1000 Kcal? Sì/No") ai valori out-of-scale dei soliti range giornalieri.
5. **Rate Limiting (OpenFoodFacts API)**:
   - Ricerche multiple o massicce potrebbero portare a temporanee restrizioni. Importante un eventuale caching dei prodotti (tabella `prodotti_cache`).