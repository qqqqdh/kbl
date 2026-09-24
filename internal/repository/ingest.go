package repository

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/domain"
	"github.com/kbl-analytics/kbl/internal/ingestion"
	"github.com/kbl-analytics/kbl/internal/metrics"
	"math"
	"strings"
	"time"
)

func digest(v any) string {
	b, _ := json.Marshal(v)
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

func ValidateOfficialGame(m ingestion.Match, players []ingestion.PlayerRecord, teams []ingestion.TeamRecord) ([]string, error) {
	if m.ID == "" || m.Home == m.Away || m.Ended != 1 {
		return nil, fmt.Errorf("invalid completed match %s", m.ID)
	}
	if len(teams) != 2 || len(players) == 0 {
		return nil, fmt.Errorf("incomplete game %s", m.ID)
	}
	issues := []string{}
	seen := map[string]bool{}
	sums := map[string]ingestion.Stats{}
	checkShooting := func(s ingestion.Stats) error {
		for _, n := range []int{s.PTS, s.FGM, s.FGA, s.FG3A, s.FG3M, s.FTA, s.FTM} {
			if n < 0 {
				return fmt.Errorf("negative shooting box score")
			}
		}
		if s.FGM > s.FGA || s.FG3M > s.FG3A || s.FTM > s.FTA || s.FG3M > s.FGM || s.FG3A > s.FGA {
			return fmt.Errorf("made/attempt integrity")
		}
		if s.PTS != 2*s.FGM+s.FG3M+s.FTM {
			return fmt.Errorf("points do not match shooting")
		}
		return nil
	}
	check := func(s ingestion.Stats) error {
		if s.Min < 0 || s.Sec < 0 || s.Sec >= 60 {
			return fmt.Errorf("invalid minutes")
		}
		for _, n := range []int{s.AST, s.BLK, s.DRB, s.ORB, s.TRB, s.PF, s.STL, s.TOV} {
			if n < 0 {
				return fmt.Errorf("negative box score")
			}
		}
		if err := checkShooting(s); err != nil {
			return err
		}
		if s.TRB != s.ORB+s.DRB {
			return fmt.Errorf("rebound total mismatch")
		}
		return nil
	}
	for _, p := range players {
		if p.Player.ID == "" || seen[p.Player.ID] {
			return nil, fmt.Errorf("missing/duplicate player in %s", m.ID)
		}
		seen[p.Player.ID] = true
		if p.Player.Team != m.Home && p.Player.Team != m.Away {
			return nil, fmt.Errorf("unexpected team in %s", m.ID)
		}
		if err := check(p.Stats); err != nil {
			return nil, fmt.Errorf("%s player %s: %w", m.ID, p.Player.ID, err)
		}
		if p.Stats.Min == 0 && p.Stats.Sec == 0 && (p.Stats.PTS+p.Stats.FGA+p.Stats.FTA+p.Stats.AST+p.Stats.TRB+p.Stats.TOV) > 0 {
			issues = append(issues, fmt.Sprintf("NONZERO_STATS_ZERO_SECONDS:%s:%s", p.Player.Team, p.Player.ID))
		}
		a := sums[p.Player.Team]
		a.PTS += p.Stats.PTS
		a.FGA += p.Stats.FGA
		a.FGM += p.Stats.FGM
		a.FG3A += p.Stats.FG3A
		a.FG3M += p.Stats.FG3M
		a.FTA += p.Stats.FTA
		a.FTM += p.Stats.FTM
		a.ORB += p.Stats.ORB
		a.DRB += p.Stats.DRB
		a.TRB += p.Stats.TRB
		a.AST += p.Stats.AST
		a.STL += p.Stats.STL
		a.BLK += p.Stats.BLK
		a.TOV += p.Stats.TOV
		a.PF += p.Stats.PF
		a.Min += p.Stats.Min
		a.Sec += p.Stats.Sec
		sums[p.Player.Team] = a
	}
	seenTeams := map[string]bool{}
	for i, t := range teams {
		if seenTeams[t.ID] || (t.ID != m.Home && t.ID != m.Away) {
			return nil, fmt.Errorf("invalid team records %s", m.ID)
		}
		seenTeams[t.ID] = true
		score := m.HomeScore
		if t.ID == m.Away {
			score = m.AwayScore
		}
		a := sums[t.ID]
		for _, n := range []int{t.Stats.PTS, t.Stats.AST, t.Stats.BLK, t.Stats.DRB, t.Stats.ORB, t.Stats.TRB, t.Stats.FGM, t.Stats.FGA, t.Stats.FG3A, t.Stats.FG3M, t.Stats.FTA, t.Stats.FTM, t.Stats.PF, t.Stats.STL, t.Stats.TOV} {
			if n < 0 {
				return nil, fmt.Errorf("negative team box score")
			}
		}
		if t.Stats.TRB != t.Stats.ORB+t.Stats.DRB {
			return nil, fmt.Errorf("%s team %s rebound total mismatch", m.ID, t.ID)
		}
		if err := checkShooting(t.Stats); err != nil {
			if a.PTS == score && checkShooting(a) == nil {
				issues = append(issues, fmt.Sprintf("TEAM_RECORD_DISCREPANCY:%s:%v", t.ID, err))
				t.Stats.FGA = a.FGA
				t.Stats.FGM = a.FGM
				t.Stats.FG3A = a.FG3A
				t.Stats.FG3M = a.FG3M
				t.Stats.FTA = a.FTA
				t.Stats.FTM = a.FTM
				t.Stats.PTS = a.PTS
				teams[i] = t
			} else {
				return nil, fmt.Errorf("%s team %s: %w", m.ID, t.ID, err)
			}
		}
		if t.Stats.PTS != score || a.PTS != score || a.FGA != t.Stats.FGA || a.FGM != t.Stats.FGM || a.FG3M != t.Stats.FG3M || a.FG3A != t.Stats.FG3A || a.FTA != t.Stats.FTA || a.FTM != t.Stats.FTM {
			if a.PTS == score && checkShooting(a) == nil {
				issues = append(issues, fmt.Sprintf("TEAM_PLAYER_RECONCILED:%s", t.ID))
				t.Stats.FGA = a.FGA
				t.Stats.FGM = a.FGM
				t.Stats.FG3A = a.FG3A
				t.Stats.FG3M = a.FG3M
				t.Stats.FTA = a.FTA
				t.Stats.FTM = a.FTM
				t.Stats.PTS = a.PTS
				teams[i] = t
			} else if t.Stats.PTS == score && checkShooting(t.Stats) == nil {
				issues = append(issues, fmt.Sprintf("PLAYER_SUM_MISMATCH:%s:player_pts=%d_team_pts=%d", t.ID, a.PTS, score))
			} else {
				return nil, fmt.Errorf("%s team %s shooting/score reconciliation failed", m.ID, t.ID)
			}
		}
		mins := float64(t.Stats.Min) + float64(t.Stats.Sec)/60
		playerMins := float64(a.Min) + float64(a.Sec)/60
		if mins < 199 || mins > 400 {
			if playerMins >= 199 && playerMins <= 400 {
				issues = append(issues, fmt.Sprintf("TEAM_MINUTES_RECONCILED:%s:raw_team=%.2f_player=%.2f", t.ID, mins, playerMins))
				t.Stats.Min = int(math.Round(playerMins))
				t.Stats.Sec = 0
				mins = float64(t.Stats.Min)
				teams[i] = t
			} else {
				return nil, fmt.Errorf("%s impossible team minutes %.2f", m.ID, mins)
			}
		}
		if math.Abs(playerMins-mins) > 0.1 {
			issues = append(issues, "PLAYER_TEAM_MINUTES_ROUNDING:"+t.ID)
		}
	}
	return issues, nil
}

func (r *SQLiteRepository) SaveOfficialGame(ctx context.Context, s ingestion.Season, m ingestion.Match, players []ingestion.PlayerRecord, teams []ingestion.TeamRecord, sources []ingestion.Source) error {
	issues, err := ValidateOfficialGame(m, players, teams)
	if err != nil {
		return err
	}
	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	tr := &SQLiteRepository{db: r.db, tx: tx}
	date, err := time.Parse("20060102", m.Date)
	if err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, `INSERT INTO games VALUES(?,?,?,?,?,?,?, 'FINAL') ON CONFLICT(game_id) DO UPDATE SET season=excluded.season,game_date=excluded.game_date,home_team_id=excluded.home_team_id,away_team_id=excluded.away_team_id,home_score=excluded.home_score,away_score=excluded.away_score`, m.ID, s.Year(), date.Format("2006-01-02"), m.Home, m.Away, m.HomeScore, m.AwayScore)
	if err != nil {
		return err
	}
	for _, src := range sources {
		_, err = tx.ExecContext(ctx, `INSERT INTO raw_sources VALUES(?,?,?,?) ON CONFLICT(source_hash) DO NOTHING`, src.SHA256, src.URL, src.Path, src.CollectedAt.Format(time.RFC3339))
		if err != nil {
			return err
		}
	}
	bundle := struct {
		Match   ingestion.Match
		Players []ingestion.PlayerRecord
		Teams   []ingestion.TeamRecord
	}{m, players, teams}
	hash := digest(bundle)
	var previousHash string
	var version int
	err = tx.QueryRowContext(ctx, `SELECT version,source_hash FROM game_ingestion_versions WHERE game_id=? ORDER BY version DESC LIMIT 1`, m.ID).Scan(&version, &previousHash)
	if err != nil && err != sql.ErrNoRows {
		return err
	}
	if hash == previousHash {
		return tx.Commit()
	}
	payload, _ := json.Marshal(bundle)
	_, err = tx.ExecContext(ctx, `INSERT INTO game_ingestion_versions VALUES(?,?,?,?,?)`, m.ID, version+1, hash, string(payload), time.Now().UTC().Format(time.RFC3339))
	if err != nil {
		return err
	}
	// A vanished player row is not silently deleted: it needs explicit reconciliation.
	oldRows, err := tx.QueryContext(ctx, `SELECT player_id FROM player_game_box_scores WHERE game_id=?`, m.ID)
	if err != nil {
		return err
	}
	present := map[string]bool{}
	for _, p := range players {
		present[p.Player.ID] = true
	}
	for oldRows.Next() {
		var id string
		if err = oldRows.Scan(&id); err != nil {
			oldRows.Close()
			return err
		}
		if !present[id] {
			oldRows.Close()
			return fmt.Errorf("source removed player %s in %s; explicit reconciliation required", id, m.ID)
		}
	}
	oldRows.Close()
	_, err = tx.ExecContext(ctx, `DELETE FROM quality_issues WHERE game_id=?`, m.ID)
	if err != nil {
		return err
	}
	for _, issue := range issues {
		category := "MINUTES_ROUNDING"
		if strings.HasPrefix(issue, "TEAM_RECORD_DISCREPANCY") || strings.HasPrefix(issue, "TEAM_PLAYER_RECONCILED") || strings.HasPrefix(issue, "PLAYER_SUM_MISMATCH") || strings.HasPrefix(issue, "TEAM_MINUTES_RECONCILED") || strings.HasPrefix(issue, "NONZERO_STATS_ZERO_SECONDS") {
			category = "RECORD_DISCREPANCY"
		}
		_, err = tx.ExecContext(ctx, `INSERT OR IGNORE INTO quality_issues VALUES(?,?,?,?)`, s.Year(), m.ID, category, issue)
		if err != nil {
			return err
		}
	}
	calc := metrics.NewCalculator()
	for _, v := range teams {
		b := v.Stats
		t := domain.TeamBoxScore{GameID: m.ID, Season: s.Year(), TeamID: v.ID, IsHome: v.ID == m.Home, TotalMinutes: float64(b.Min) + float64(b.Sec)/60, Points: b.PTS, FGA: b.FGA, FGM: b.FGM, FG3A: b.FG3A, FG3M: b.FG3M, FTA: b.FTA, FTM: b.FTM, ORB: b.ORB, DRB: b.DRB, TRB: b.TRB, AST: b.AST, STL: b.STL, BLK: b.BLK, TOV: b.TOV, PF: b.PF}
		t.EstimatedPoss = calc.CalculatePossessions(t)
		if err = tr.SaveTeamBoxScore(ctx, t); err != nil {
			return err
		}
	}
	for _, p := range players {
		b := p.Stats
		flags := []string{}
		if b.Min == 0 && b.Sec == 0 {
			if (b.PTS + b.FGA + b.FTA + b.AST + b.TRB + b.TOV) > 0 {
				flags = append(flags, "ZERO_MINUTES_WITH_STATS")
			} else {
				flags = append(flags, "DNP")
			}
		}
		pm := b.PlusMinus
		if pm == 999 {
			pm = 0
			flags = append(flags, "PLUS_MINUS_MISSING")
		}
		box := domain.GameBoxScore{GameID: m.ID, Season: s.Year(), GameDate: date, TeamID: p.Player.Team, PlayerID: p.Player.ID, PlayerName: p.Player.Name, IsStarter: p.Starter == 1, MinutesPlayed: float64(b.Min) + float64(b.Sec)/60, Points: b.PTS, FGA: b.FGA, FGM: b.FGM, FG3A: b.FG3A, FG3M: b.FG3M, FTA: b.FTA, FTM: b.FTM, ORB: b.ORB, DRB: b.DRB, TRB: b.TRB, AST: b.AST, STL: b.STL, BLK: b.BLK, TOV: b.TOV, PF: b.PF, PlusMinus: pm, QualityFlags: strings.Join(flags, ";")}
		recordHash := digest(p)
		var oldHash string
		var oldVersion int
		err = tx.QueryRowContext(ctx, `SELECT record_version,source_hash FROM player_game_box_scores WHERE game_id=? AND player_id=?`, m.ID, box.PlayerID).Scan(&oldVersion, &oldHash)
		if err != nil && err != sql.ErrNoRows {
			return err
		}
		if oldHash == recordHash {
			continue
		}
		box.SourceHash = recordHash
		box.RecordVersion = oldVersion + 1
		box.IsCorrected = oldVersion > 0
		box.RawPayloadPath = sources[1].Path
		box.CollectedAt = sources[1].CollectedAt
		if oldVersion > 0 {
			v := oldVersion
			box.SupersedesVersion = &v
		}
		if err = tr.SavePlayerBoxScore(ctx, box); err != nil {
			return err
		}
		_, err = tx.ExecContext(ctx, `INSERT INTO player_game_info VALUES(?,?,?,?) ON CONFLICT(game_id,player_id) DO UPDATE SET position=excluded.position,player_kind=excluded.player_kind`, m.ID, box.PlayerID, p.Player.Position, p.Player.Kind)
		if err != nil {
			return err
		}
		if err = tr.SavePlayerInfo(ctx, domain.PlayerInfo{ID: box.PlayerID, Name: box.PlayerName}); err != nil {
			return err
		}
		data, _ := json.Marshal(box)
		if err = tr.SaveRecordVersion(ctx, domain.BoxScoreRecordVersion{GameID: m.ID, TeamID: box.TeamID, PlayerID: box.PlayerID, RecordVersion: box.RecordVersion, SourceHash: recordHash, RawPayloadPath: box.RawPayloadPath, SupersedesVersion: box.SupersedesVersion, QualityFlags: box.QualityFlags, PayloadJSON: string(data), CollectedAt: box.CollectedAt}); err != nil {
			return err
		}
	}
	return tx.Commit()
}
