-- ============================================================
-- Schema del Database SQLite — Diario Alimentare
-- ============================================================
-- Utilizzo:
--   sqlite3 /home/danym/Desktop/nutrition_agent/diario_alimentare.db < init_db.sql
--
-- Per re-inizializzare da zero (cancella tutti i dati!):
--   sqlite3 diario_alimentare.db "DROP TABLE IF EXISTS diario_alimentare;" && \
--   sqlite3 diario_alimentare.db < init_db.sql
-- ============================================================

-- Abilita il Write-Ahead Logging: migliora le performance in scrittura
-- e protegge il DB in caso di crash o interruzioni di corrente.
PRAGMA journal_mode = WAL;

-- Abilita l'integrità referenziale (non usata ora ma buona prassi)
PRAGMA foreign_keys = ON;

-- Imposta la codifica UTF-8 (fondamentale per nomi con accenti o emoji)
PRAGMA encoding = 'UTF-8';


-- ============================================================
-- TABELLA PRINCIPALE: diario_alimentare
-- ============================================================
CREATE TABLE IF NOT EXISTS diario_alimentare (

    -- Chiave primaria auto-incrementale
    id               INTEGER  PRIMARY KEY AUTOINCREMENT,

    -- Timestamp esatto dell'inserimento nel DB (generato automaticamente).
    -- Usiamo 'localtime' per avere il fuso orario del Raspberry Pi.
    inserito_il      DATETIME NOT NULL
                     DEFAULT (datetime('now', 'localtime')),

    -- Data del pasto nel formato YYYY-MM-DD.
    -- Può differire da inserito_il (es. se inserisci un pasto a posteriori).
    data_pasto       DATE     NOT NULL,

    -- Tipo di pasto: valore controllato tramite CHECK constraint.
    -- L'LLM deve restituire esattamente uno di questi valori.
    tipo_pasto       TEXT     NOT NULL
                     CHECK(tipo_pasto IN ('Colazione', 'Pranzo', 'Cena', 'Snack')),

    -- Nome dell'alimento o del prodotto commerciale (es. "Petto di pollo", "Barilla Fusilli")
    nome_alimento    TEXT     NOT NULL,

    -- Quantità consumata, in grammi. Deve essere un numero positivo.
    quantita_grammi  REAL     NOT NULL
                     CHECK(quantita_grammi > 0),

    -- Valori nutrizionali TOTALI per la quantità indicata (non per 100g).
    -- L'LLM deve già aver scalato i valori sulla base della quantità.
    -- Es.: se mangi 200g di un alimento che ha 150kcal/100g → calorie = 300.
    calorie          REAL     NOT NULL CHECK(calorie >= 0),      -- kcal totali
    proteine         REAL     NOT NULL CHECK(proteine >= 0),     -- grammi di proteine totali
    carboidrati      REAL     NOT NULL CHECK(carboidrati >= 0),  -- grammi di carboidrati totali
    grassi           REAL     NOT NULL CHECK(grassi >= 0),       -- grammi di grassi totali

    -- Fonte dei dati nutrizionali utilizzata per questo inserimento.
    -- 'OpenFoodFacts' = da API pubblica | 'LLM' = stima del modello | 'Manuale' = inserito dall'utente
    fonte_dati       TEXT     NOT NULL DEFAULT 'LLM'
                     CHECK(fonte_dati IN ('OpenFoodFacts', 'LLM', 'Manuale')),

    -- Campo libero per annotazioni extra (es. "cottura al vapore", "marca Esselunga")
    note             TEXT     DEFAULT NULL

);


-- ============================================================
-- INDICI — Velocizzano le query più frequenti
-- ============================================================

-- Indice sulla data del pasto: ottimizza tutte le query "ultimi N giorni"
CREATE INDEX IF NOT EXISTS idx_data_pasto
    ON diario_alimentare (data_pasto);

-- Indice composto su data + tipo: ottimizza i raggruppamenti per pasto/giorno
CREATE INDEX IF NOT EXISTS idx_data_tipo
    ON diario_alimentare (data_pasto, tipo_pasto);

-- Indice sul nome dell'alimento: utile per ricerche/deduplicazione
CREATE INDEX IF NOT EXISTS idx_nome_alimento
    ON diario_alimentare (nome_alimento COLLATE NOCASE);


-- ============================================================
-- VISTA: riepilogo_giornaliero
-- Aggrega i macronutrienti per ogni giorno.
-- Utile per report rapidi e debug, senza dover scrivere SQL ogni volta.
-- ============================================================
DROP VIEW IF EXISTS riepilogo_giornaliero;
CREATE VIEW riepilogo_giornaliero AS
SELECT
    data_pasto,
    COUNT(*)                        AS num_voci,        -- quante righe inserite quel giorno
    ROUND(SUM(calorie), 1)          AS calorie_tot,
    ROUND(SUM(proteine), 1)         AS proteine_tot,
    ROUND(SUM(carboidrati), 1)      AS carboidrati_tot,
    ROUND(SUM(grassi), 1)           AS grassi_tot,
    ROUND(SUM(calorie) / COUNT(DISTINCT tipo_pasto), 1) AS calorie_per_pasto_medio
FROM
    diario_alimentare
GROUP BY
    data_pasto
ORDER BY
    data_pasto DESC;


-- ============================================================
-- VISTA: ultimi_14_giorni
-- Usata dal tool `analizza_storico_sqlite` come shortcut.
-- ============================================================
DROP VIEW IF EXISTS ultimi_14_giorni;
CREATE VIEW ultimi_14_giorni AS
SELECT *
FROM riepilogo_giornaliero
WHERE data_pasto >= date('now', 'localtime', '-14 days');


-- ============================================================
-- TABELLA: profilo_utente
-- ============================================================
-- Contiene i dati anagrafici e gli obiettivi nutrizionali
-- dell'utente. È sempre UNA SOLA RIGA (id = 1).
-- L'LLM la legge all'inizio di ogni sessione per avere
-- "memoria permanente" nonostante il window buffer limitato.
-- L'LLM può aggiornarla via tool quando l'utente comunica
-- nuovi dati (peso, obiettivi, ecc.).
-- ============================================================
CREATE TABLE IF NOT EXISTS profilo_utente (

    id                    INTEGER  PRIMARY KEY CHECK(id = 1),  -- Sempre e solo id=1 (un profilo unico)

    -- Dati anagrafici
    nome                  TEXT     NOT NULL DEFAULT 'Utente',
    cognome               TEXT     DEFAULT NULL,
    data_nascita          DATE     DEFAULT NULL,              -- Formato YYYY-MM-DD
    sesso                 TEXT     DEFAULT NULL
                          CHECK(sesso IS NULL OR sesso IN ('M', 'F', 'Altro')),

    -- Dati fisici (aggiornabili nel tempo)
    peso_kg               REAL     DEFAULT NULL CHECK(peso_kg IS NULL OR peso_kg > 0),
    altezza_cm            REAL     DEFAULT NULL CHECK(altezza_cm IS NULL OR altezza_cm > 0),

    -- Obiettivi nutrizionali giornalieri (personalizzabili dall'LLM)
    obiettivo_calorie     REAL     NOT NULL DEFAULT 2000,
    obiettivo_proteine_g  REAL     NOT NULL DEFAULT 120,
    obiettivo_carb_g      REAL     NOT NULL DEFAULT 225,
    obiettivo_grassi_g    REAL     NOT NULL DEFAULT 67,

    -- Livello di attività fisica (usato per calcolo TDEE)
    -- Valori: sedentario | leggero | moderato | attivo | molto_attivo
    livello_attivita      TEXT     NOT NULL DEFAULT 'moderato'
                          CHECK(livello_attivita IN ('sedentario','leggero','moderato','attivo','molto_attivo')),

    -- Obiettivo principale della dieta
    -- Valori: mantenimento | perdita_peso | aumento_massa | definizione
    obiettivo_dieta       TEXT     NOT NULL DEFAULT 'mantenimento'
                          CHECK(obiettivo_dieta IN ('mantenimento','perdita_peso','aumento_massa','definizione')),

    -- Restrizioni, allergie o note mediche rilevanti
    -- Es. "celiaco", "intollerante lattosio", "ipertensione - basso sodio"
    note_mediche          TEXT     DEFAULT NULL,

    -- Alimenti che l'utente non mangia (per scelta o necessità)
    alimenti_esclusi      TEXT     DEFAULT NULL,

    -- Timestamp dell'ultimo aggiornamento del profilo
    aggiornato_il         DATETIME NOT NULL DEFAULT (datetime('now', 'localtime'))

);

-- Inserisce il profilo di default se non esiste ancora.
-- 'INSERT OR IGNORE' garantisce che il re-init non sovrascriva dati esistenti.
INSERT OR IGNORE INTO profilo_utente (id, nome) VALUES (1, 'Utente');


-- ============================================================
-- VISTA: profilo_completo
-- ============================================================
-- Restituisce il profilo con campi derivati calcolati:
-- età (in anni), BMI, e TDEE stimato secondo Harris-Benedict.
-- L'LLM può leggere questa vista invece della tabella grezza
-- per avere già i calcoli pronti.
-- ============================================================
DROP VIEW IF EXISTS profilo_completo;
CREATE VIEW profilo_completo AS
SELECT
    p.*,

    -- Età calcolata in anni dalla data di nascita
    CASE
        WHEN p.data_nascita IS NOT NULL
        THEN CAST((julianday('now') - julianday(p.data_nascita)) / 365.25 AS INTEGER)
        ELSE NULL
    END AS eta_anni,

    -- BMI = peso(kg) / (altezza(m))²
    CASE
        WHEN p.peso_kg IS NOT NULL AND p.altezza_cm IS NOT NULL
        THEN ROUND(p.peso_kg / ((p.altezza_cm / 100.0) * (p.altezza_cm / 100.0)), 1)
        ELSE NULL
    END AS bmi,

    -- TDEE (Total Daily Energy Expenditure) stimato con Harris-Benedict
    -- Moltiplicatori attività: sedentario=1.2, leggero=1.375, moderato=1.55, attivo=1.725, molto_attivo=1.9
    CASE
        WHEN p.peso_kg IS NOT NULL AND p.altezza_cm IS NOT NULL AND p.data_nascita IS NOT NULL AND p.sesso IS NOT NULL
        THEN ROUND(
            -- BMR base (formula Harris-Benedict revisata da Mifflin-St Jeor)
            (CASE p.sesso
                WHEN 'M' THEN (10 * p.peso_kg) + (6.25 * p.altezza_cm) - (5 * CAST((julianday('now') - julianday(p.data_nascita)) / 365.25 AS INTEGER)) + 5
                WHEN 'F' THEN (10 * p.peso_kg) + (6.25 * p.altezza_cm) - (5 * CAST((julianday('now') - julianday(p.data_nascita)) / 365.25 AS INTEGER)) - 161
                ELSE         (10 * p.peso_kg) + (6.25 * p.altezza_cm) - (5 * CAST((julianday('now') - julianday(p.data_nascita)) / 365.25 AS INTEGER)) - 78
            END)
            *
            -- Moltiplicatore attività
            (CASE p.livello_attivita
                WHEN 'sedentario'   THEN 1.2
                WHEN 'leggero'      THEN 1.375
                WHEN 'moderato'     THEN 1.55
                WHEN 'attivo'       THEN 1.725
                WHEN 'molto_attivo' THEN 1.9
                ELSE 1.55
            END)
        , 0)
        ELSE NULL
    END AS tdee_stimato_kcal

FROM profilo_utente p
WHERE p.id = 1;


-- ============================================================
-- Verifica finale
-- ============================================================
SELECT
    'Tabella creata: ' || name AS stato
FROM
    sqlite_master
WHERE
    type = 'table' AND name IN ('diario_alimentare', 'profilo_utente')
UNION ALL
SELECT
    'Vista creata: ' || name
FROM
    sqlite_master
WHERE
    type = 'view';
