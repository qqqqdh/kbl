CREATE TABLE IF NOT EXISTS seasons (
 season INTEGER PRIMARY KEY, name TEXT NOT NULL, source_code INTEGER NOT NULL,
 start_date TEXT NOT NULL, end_date TEXT NOT NULL, expected_games INTEGER NOT NULL,
 complete INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS players (
 player_id TEXT PRIMARY KEY, name TEXT NOT NULL, birth_date TEXT NOT NULL DEFAULT '',
 birth_source TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS player_game_info (
 game_id TEXT NOT NULL, player_id TEXT NOT NULL, position TEXT NOT NULL,
 player_kind TEXT NOT NULL, PRIMARY KEY(game_id,player_id),
 FOREIGN KEY(game_id,player_id) REFERENCES player_game_box_scores(game_id,player_id)
);
CREATE TABLE IF NOT EXISTS raw_sources (
 source_hash TEXT PRIMARY KEY, url TEXT NOT NULL, raw_path TEXT NOT NULL, collected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS game_ingestion_versions (
 game_id TEXT NOT NULL, version INTEGER NOT NULL, source_hash TEXT NOT NULL,
 payload_json TEXT NOT NULL, collected_at TEXT NOT NULL,
 PRIMARY KEY(game_id,version), FOREIGN KEY(game_id) REFERENCES games(game_id)
);
CREATE TABLE IF NOT EXISTS player_season_context (
 player_id TEXT NOT NULL, target_season INTEGER NOT NULL, known_at TEXT NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(player_id,target_season,known_at)
);
CREATE TABLE IF NOT EXISTS quality_issues (
 season INTEGER NOT NULL, game_id TEXT NOT NULL, code TEXT NOT NULL,
 detail TEXT NOT NULL, PRIMARY KEY(season,game_id,code,detail)
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON box_score_record_versions BEGIN SELECT RAISE(ABORT,'audit records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON box_score_record_versions BEGIN SELECT RAISE(ABORT,'audit records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS game_audit_no_update BEFORE UPDATE ON game_ingestion_versions BEGIN SELECT RAISE(ABORT,'audit records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS game_audit_no_delete BEFORE DELETE ON game_ingestion_versions BEGIN SELECT RAISE(ABORT,'audit records are immutable'); END;
