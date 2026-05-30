-- Usage: sqlite3 diario_alimentare.db < clean_db.sql
DELETE FROM diario_alimentare;
DELETE FROM sqlite_sequence WHERE name='diario_alimentare';
DELETE FROM profilo_utente;
DELETE FROM sqlite_sequence WHERE name='profilo_utente';
VACUUM;