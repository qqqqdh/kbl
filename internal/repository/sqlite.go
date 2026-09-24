package repository

import (
	"context"
	"database/sql"
	"fmt"
	"time"

	"github.com/kbl-analytics/kbl/internal/domain"
	_ "modernc.org/sqlite"
)

type SQLiteRepository struct {
	db *sql.DB
	tx *sql.Tx
}

// NewSQLiteRepository는 SQLite DB 연결을 초기화합니다.
func NewSQLiteRepository(dsn string) (*SQLiteRepository, error) {
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("failed to open sqlite database: %w", err)
	}

	// SQLite 외래키 활성화 및 커넥션 풀 설정
	if _, err := db.Exec("PRAGMA foreign_keys = ON; PRAGMA busy_timeout = 10000; PRAGMA journal_mode = WAL;"); err != nil {
		return nil, fmt.Errorf("failed to configure sqlite pragma: %w", err)
	}
	db.SetMaxOpenConns(1) // SQLite 파일 락 방지

	return &SQLiteRepository{db: db}, nil
}

// Close는 DB 커넥션을 닫습니다.
func (r *SQLiteRepository) Close() error {
	return r.db.Close()
}

// Ping은 DB 연결 상태를 확인합니다.
func (r *SQLiteRepository) Ping(ctx context.Context) error {
	return r.db.PingContext(ctx)
}

// Migrate는 DDL SQL 스크립트를 실행하여 스키마를 초기화합니다.
func (r *SQLiteRepository) Migrate(migrationSQL string) error {
	_, err := r.db.Exec(migrationSQL)
	if err != nil {
		return fmt.Errorf("migration failed: %w", err)
	}
	return nil
}

// SaveGame은 경기 기본 정보를 저장합니다.
func (r *SQLiteRepository) SaveGame(ctx context.Context, game domain.GameBoxScore) error {
	query := `
	INSERT OR REPLACE INTO games (game_id, season, game_date, home_team_id, away_team_id, home_score, away_score, status)
	VALUES (?, ?, ?, ?, ?, ?, ?, 'FINAL');
	`
	_, err := r.executor().ExecContext(ctx, query,
		game.GameID, game.Season, game.GameDate.Format("2006-01-02"),
		game.TeamID, "AWAY", game.Points, 0,
	)
	return err
}

// SavePlayerBoxScore는 선수 박스스코어를 멱등(INSERT OR REPLACE)하게 저장합니다.
func (r *SQLiteRepository) SavePlayerBoxScore(ctx context.Context, b domain.GameBoxScore) error {
	query := `
	INSERT OR REPLACE INTO player_game_box_scores (
		game_id, season, game_date, team_id, player_id, player_name,
		is_starter, minutes_played, points, fga, fgm, fg3a, fg3m, fta, ftm,
		orb, drb, trb, ast, stl, blk, tov, pf, plus_minus,
		record_version, source_hash, raw_payload_path, supersedes_version,
		is_estimated, is_corrected, quality_flags, collected_at
	) VALUES (
		?, ?, ?, ?, ?, ?,
		?, ?, ?, ?, ?, ?, ?, ?, ?,
		?, ?, ?, ?, ?, ?, ?, ?, ?,
		?, ?, ?, ?,
		?, ?, ?, ?
	);
	`
	var supersedesVal sql.NullInt64
	if b.SupersedesVersion != nil {
		supersedesVal = sql.NullInt64{Int64: int64(*b.SupersedesVersion), Valid: true}
	}

	collectedAt := b.CollectedAt
	if collectedAt.IsZero() {
		collectedAt = time.Now()
	}

	_, err := r.executor().ExecContext(ctx, query,
		b.GameID, b.Season, b.GameDate.Format("2006-01-02"), b.TeamID, b.PlayerID, b.PlayerName,
		b.IsStarter, b.MinutesPlayed, b.Points, b.FGA, b.FGM, b.FG3A, b.FG3M, b.FTA, b.FTM,
		b.ORB, b.DRB, b.TRB, b.AST, b.STL, b.BLK, b.TOV, b.PF, b.PlusMinus,
		b.RecordVersion, b.SourceHash, b.RawPayloadPath, supersedesVal,
		b.IsEstimated, b.IsCorrected, b.QualityFlags, collectedAt,
	)
	return err
}

// SaveTeamBoxScore는 팀 박스스코어를 저장합니다.
func (r *SQLiteRepository) SaveTeamBoxScore(ctx context.Context, t domain.TeamBoxScore) error {
	query := `
	INSERT OR REPLACE INTO team_game_box_scores (
		game_id, season, team_id, is_home, total_minutes, points,
		fga, fgm, fg3a, fg3m, fta, ftm, orb, drb, trb, ast, stl, blk, tov, pf, estimated_poss
	) VALUES (
		?, ?, ?, ?, ?, ?,
		?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
	);
	`
	_, err := r.executor().ExecContext(ctx, query,
		t.GameID, t.Season, t.TeamID, t.IsHome, t.TotalMinutes, t.Points,
		t.FGA, t.FGM, t.FG3A, t.FG3M, t.FTA, t.FTM, t.ORB, t.DRB, t.TRB, t.AST, t.STL, t.BLK, t.TOV, t.PF, t.EstimatedPoss,
	)
	return err
}

// SaveRecordVersion은 사후 정정 이력을 불변 감사 테이블에 기록합니다.
func (r *SQLiteRepository) SaveRecordVersion(ctx context.Context, v domain.BoxScoreRecordVersion) error {
	query := `
	INSERT INTO box_score_record_versions (
		game_id, team_id, player_id, record_version, source_hash,
		raw_payload_path, supersedes_version, is_stale, quality_flags, payload_json, collected_at
	) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
	`
	var supersedesVal sql.NullInt64
	if v.SupersedesVersion != nil {
		supersedesVal = sql.NullInt64{Int64: int64(*v.SupersedesVersion), Valid: true}
	}

	collectedAt := v.CollectedAt
	if collectedAt.IsZero() {
		collectedAt = time.Now()
	}

	_, err := r.executor().ExecContext(ctx, query,
		v.GameID, v.TeamID, v.PlayerID, v.RecordVersion, v.SourceHash,
		v.RawPayloadPath, supersedesVal, v.IsStale, v.QualityFlags, v.PayloadJSON, collectedAt,
	)
	return err
}

// GetRecordVersions는 특정 선수/경기의 전체 정정 이력을 조회합니다.
func (r *SQLiteRepository) GetRecordVersions(ctx context.Context, gameID, playerID string) ([]domain.BoxScoreRecordVersion, error) {
	query := `
	SELECT version_id, game_id, team_id, player_id, record_version, source_hash,
	       raw_payload_path, supersedes_version, is_stale, quality_flags, payload_json, collected_at
	FROM box_score_record_versions
	WHERE game_id = ? AND player_id = ?
	ORDER BY record_version ASC;
	`
	rows, err := r.executor().QueryContext(ctx, query, gameID, playerID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var versions []domain.BoxScoreRecordVersion
	for rows.Next() {
		var v domain.BoxScoreRecordVersion
		var supersedesVal sql.NullInt64
		err := rows.Scan(
			&v.VersionID, &v.GameID, &v.TeamID, &v.PlayerID, &v.RecordVersion, &v.SourceHash,
			&v.RawPayloadPath, &supersedesVal, &v.IsStale, &v.QualityFlags, &v.PayloadJSON, &v.CollectedAt,
		)
		if err != nil {
			return nil, err
		}
		if supersedesVal.Valid {
			s := int(supersedesVal.Int64)
			v.SupersedesVersion = &s
		}
		versions = append(versions, v)
	}
	return versions, rows.Err()
}

// GetPlayerHistory는 지정된 과거 시즌들에 대한 선수의 박스스코어 리스트를 조회합니다.
func (r *SQLiteRepository) GetPlayerHistory(ctx context.Context, playerID string, seasons []int) ([]domain.GameBoxScore, error) {
	if len(seasons) == 0 {
		return nil, nil
	}

	// IN (?, ?, ?) 쿼리 바인딩
	query := `
	SELECT game_id, season, game_date, team_id, player_id, player_name,
	       is_starter, minutes_played, points, fga, fgm, fg3a, fg3m, fta, ftm,
	       orb, drb, trb, ast, stl, blk, tov, pf, plus_minus,
	       record_version, source_hash, raw_payload_path, supersedes_version,
	       is_estimated, is_corrected, quality_flags, collected_at
	FROM player_game_box_scores
	WHERE player_id = ? AND season IN (`
	args := []interface{}{playerID}
	for i, s := range seasons {
		if i > 0 {
			query += ", "
		}
		query += "?"
		args = append(args, s)
	}
	query += `) ORDER BY game_date ASC;`

	rows, err := r.executor().QueryContext(ctx, query, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var history []domain.GameBoxScore
	for rows.Next() {
		var b domain.GameBoxScore
		var dateStr string
		var supersedesVal sql.NullInt64

		err := rows.Scan(
			&b.GameID, &b.Season, &dateStr, &b.TeamID, &b.PlayerID, &b.PlayerName,
			&b.IsStarter, &b.MinutesPlayed, &b.Points, &b.FGA, &b.FGM, &b.FG3A, &b.FG3M, &b.FTA, &b.FTM,
			&b.ORB, &b.DRB, &b.TRB, &b.AST, &b.STL, &b.BLK, &b.TOV, &b.PF, &b.PlusMinus,
			&b.RecordVersion, &b.SourceHash, &b.RawPayloadPath, &supersedesVal,
			&b.IsEstimated, &b.IsCorrected, &b.QualityFlags, &b.CollectedAt,
		)
		if err != nil {
			return nil, err
		}
		b.GameDate, _ = time.Parse("2006-01-02", dateStr)
		if supersedesVal.Valid {
			s := int(supersedesVal.Int64)
			b.SupersedesVersion = &s
		}
		history = append(history, b)
	}
	return history, rows.Err()
}

// GetTeamHistory는 팀의 특정 시즌 박스스코어를 조회합니다.
func (r *SQLiteRepository) GetTeamHistory(ctx context.Context, teamID string, season int) ([]domain.TeamBoxScore, error) {
	query := `
	SELECT game_id, season, team_id, is_home, total_minutes, points,
	       fga, fgm, fg3a, fg3m, fta, ftm, orb, drb, trb, ast, stl, blk, tov, pf, estimated_poss
	FROM team_game_box_scores
	WHERE team_id = ? AND season = ?;
	`
	rows, err := r.executor().QueryContext(ctx, query, teamID, season)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var list []domain.TeamBoxScore
	for rows.Next() {
		var t domain.TeamBoxScore
		err := rows.Scan(
			&t.GameID, &t.Season, &t.TeamID, &t.IsHome, &t.TotalMinutes, &t.Points,
			&t.FGA, &t.FGM, &t.FG3A, &t.FG3M, &t.FTA, &t.FTM, &t.ORB, &t.DRB, &t.TRB,
			&t.AST, &t.STL, &t.BLK, &t.TOV, &t.PF, &t.EstimatedPoss,
		)
		if err != nil {
			return nil, err
		}
		list = append(list, t)
	}
	return list, rows.Err()
}

// SaveLineupStint는 라인업 마스터와 1:N 플레이어 관계를 트랜잭션으로 저장합니다.
func (r *SQLiteRepository) SaveLineupStint(ctx context.Context, s domain.LineupStint, playersA, playersB []string) error {
	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	insertMaster := `
	INSERT INTO lineup_stints (game_id, period, duration_sec, team_a_id, team_b_id, team_a_points, team_b_points, team_a_poss, team_b_poss)
	VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING stint_id;
	`
	var stintID int64
	err = tx.QueryRowContext(ctx, insertMaster,
		s.GameID, s.Period, s.DurationSec, s.TeamAID, s.TeamBID, s.TeamAPoints, s.TeamBPoints, s.TeamAPoss, s.TeamBPoss,
	).Scan(&stintID)
	if err != nil {
		return err
	}

	insertPlayer := `INSERT INTO lineup_stint_players (stint_id, team_side, player_id) VALUES (?, ?, ?);`
	for _, pid := range playersA {
		if _, err := tx.ExecContext(ctx, insertPlayer, stintID, "A", pid); err != nil {
			return err
		}
	}
	for _, pid := range playersB {
		if _, err := tx.ExecContext(ctx, insertPlayer, stintID, "B", pid); err != nil {
			return err
		}
	}

	return tx.Commit()
}

// GetPlayerStints는 특정 선수가 출전한 라인업 구간을 조회합니다.
func (r *SQLiteRepository) GetPlayerStints(ctx context.Context, playerID string, season int) ([]domain.LineupStint, error) {
	query := `
	SELECT s.stint_id, s.game_id, s.period, s.duration_sec, s.team_a_id, s.team_b_id,
	       s.team_a_points, s.team_b_points, s.team_a_poss, s.team_b_poss
	FROM lineup_stints s
	JOIN lineup_stint_players p ON s.stint_id = p.stint_id
	JOIN games g ON s.game_id = g.game_id
	WHERE p.player_id = ? AND g.season = ?;
	`
	rows, err := r.executor().QueryContext(ctx, query, playerID, season)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var list []domain.LineupStint
	for rows.Next() {
		var s domain.LineupStint
		err := rows.Scan(
			&s.StintID, &s.GameID, &s.Period, &s.DurationSec, &s.TeamAID, &s.TeamBID,
			&s.TeamAPoints, &s.TeamBPoints, &s.TeamAPoss, &s.TeamBPoss,
		)
		if err != nil {
			return nil, err
		}
		list = append(list, s)
	}
	return list, rows.Err()
}
