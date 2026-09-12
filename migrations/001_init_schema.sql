-- 001_init_schema.sql
-- KBL Analytics SQLite Database Migration Schema (v2.2.1 Final)

CREATE TABLE IF NOT EXISTS games (
    game_id TEXT PRIMARY KEY,
    season INTEGER NOT NULL,
    game_date DATE NOT NULL,
    home_team_id TEXT NOT NULL,
    away_team_id TEXT NOT NULL,
    home_score INTEGER NOT NULL,
    away_score INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'FINAL'
);
CREATE INDEX IF NOT EXISTS idx_games_season ON games(season);

CREATE TABLE IF NOT EXISTS player_game_box_scores (
    game_id TEXT NOT NULL,
    season INTEGER NOT NULL,
    game_date DATE NOT NULL,
    team_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    is_starter BOOLEAN NOT NULL DEFAULT 0,
    minutes_played REAL NOT NULL DEFAULT 0.0,
    
    -- Shooting Stats
    points INTEGER NOT NULL DEFAULT 0,
    fga INTEGER NOT NULL DEFAULT 0,
    fgm INTEGER NOT NULL DEFAULT 0,
    fg3a INTEGER NOT NULL DEFAULT 0,
    fg3m INTEGER NOT NULL DEFAULT 0,
    fta INTEGER NOT NULL DEFAULT 0,
    ftm INTEGER NOT NULL DEFAULT 0,

    -- Rebounds, Playmaking, Defense
    orb INTEGER NOT NULL DEFAULT 0,
    drb INTEGER NOT NULL DEFAULT 0,
    trb INTEGER NOT NULL DEFAULT 0,
    ast INTEGER NOT NULL DEFAULT 0,
    stl INTEGER NOT NULL DEFAULT 0,
    blk INTEGER NOT NULL DEFAULT 0,
    tov INTEGER NOT NULL DEFAULT 0,
    pf INTEGER NOT NULL DEFAULT 0,
    plus_minus INTEGER NOT NULL DEFAULT 0,

    -- Production Metadata & Audit
    record_version INTEGER NOT NULL DEFAULT 1,
    source_hash TEXT NOT NULL DEFAULT '',
    raw_payload_path TEXT NOT NULL DEFAULT '',
    supersedes_version INTEGER,
    is_estimated BOOLEAN NOT NULL DEFAULT 0,
    is_corrected BOOLEAN NOT NULL DEFAULT 0,
    quality_flags TEXT NOT NULL DEFAULT '',
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (game_id, player_id),
    FOREIGN KEY (game_id) REFERENCES games(game_id)
);
CREATE INDEX IF NOT EXISTS idx_player_box_season ON player_game_box_scores(season, player_id);
CREATE INDEX IF NOT EXISTS idx_player_box_player ON player_game_box_scores(player_id);

-- Box Score Record Versions: 사후 정정 이력 감사 전용 불변(Immutable) 테이블 (UNIQUE 제약 추가)
CREATE TABLE IF NOT EXISTS box_score_record_versions (
    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    team_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    record_version INTEGER NOT NULL,
    source_hash TEXT NOT NULL,
    raw_payload_path TEXT NOT NULL,
    supersedes_version INTEGER,
    is_stale BOOLEAN NOT NULL DEFAULT 0,
    quality_flags TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL,
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (game_id) REFERENCES games(game_id),
    UNIQUE (game_id, player_id, record_version)
);
CREATE INDEX IF NOT EXISTS idx_audit_player_game ON box_score_record_versions(game_id, player_id, record_version);

CREATE TABLE IF NOT EXISTS team_game_box_scores (
    game_id TEXT NOT NULL,
    season INTEGER NOT NULL,
    team_id TEXT NOT NULL,
    is_home BOOLEAN NOT NULL,
    total_minutes REAL NOT NULL DEFAULT 200.0,
    points INTEGER NOT NULL,
    fga INTEGER NOT NULL,
    fgm INTEGER NOT NULL,
    fg3a INTEGER NOT NULL,
    fg3m INTEGER NOT NULL,
    fta INTEGER NOT NULL,
    ftm INTEGER NOT NULL,
    orb INTEGER NOT NULL,
    drb INTEGER NOT NULL,
    trb INTEGER NOT NULL,
    ast INTEGER NOT NULL,
    stl INTEGER NOT NULL,
    blk INTEGER NOT NULL,
    tov INTEGER NOT NULL,
    pf INTEGER NOT NULL,
    estimated_poss REAL NOT NULL,

    PRIMARY KEY (game_id, team_id),
    FOREIGN KEY (game_id) REFERENCES games(game_id)
);
CREATE INDEX IF NOT EXISTS idx_team_box_season ON team_game_box_scores(season, team_id);

-- Lineup Stints Master Table (Tier 2)
CREATE TABLE IF NOT EXISTS lineup_stints (
    stint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    period INTEGER NOT NULL,
    duration_sec INTEGER NOT NULL,
    team_a_id TEXT NOT NULL,
    team_b_id TEXT NOT NULL,
    team_a_points INTEGER NOT NULL DEFAULT 0,
    team_b_points INTEGER NOT NULL DEFAULT 0,
    team_a_poss REAL NOT NULL DEFAULT 0.0,
    team_b_poss REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (game_id) REFERENCES games(game_id)
);
CREATE INDEX IF NOT EXISTS idx_stints_game ON lineup_stints(game_id);

-- Lineup Stint Players Relation Table (1:N 정규화)
CREATE TABLE IF NOT EXISTS lineup_stint_players (
    stint_id INTEGER NOT NULL,
    team_side TEXT NOT NULL CHECK(team_side IN ('A', 'B')),
    player_id TEXT NOT NULL,
    PRIMARY KEY (stint_id, player_id),
    FOREIGN KEY (stint_id) REFERENCES lineup_stints(stint_id)
);
CREATE INDEX IF NOT EXISTS idx_stint_player ON lineup_stint_players(player_id);
