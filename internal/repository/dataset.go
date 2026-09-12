package repository

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/domain"
	"sort"
	"strings"
	"time"
)

type executor interface {
	ExecContext(context.Context, string, ...any) (sql.Result, error)
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
}

func (r *SQLiteRepository) executor() executor {
	if r.tx != nil {
		return r.tx
	}
	return r.db
}

func (r *SQLiteRepository) SaveSeason(ctx context.Context, s domain.Season) error {
	_, err := r.db.ExecContext(ctx, `INSERT INTO seasons(season,name,source_code,start_date,end_date,expected_games,complete) VALUES(?,?,?,?,?,?,?) ON CONFLICT(season) DO UPDATE SET name=excluded.name,source_code=excluded.source_code,start_date=excluded.start_date,end_date=excluded.end_date,expected_games=excluded.expected_games,complete=excluded.complete`, s.Year, s.Name, s.SourceCode, s.Start.Format("2006-01-02"), s.End.Format("2006-01-02"), s.ExpectedGames, s.Complete)
	return err
}
func (r *SQLiteRepository) SavePlayerInfo(ctx context.Context, p domain.PlayerInfo) error {
	_, err := r.executor().ExecContext(ctx, `INSERT INTO players(player_id,name,birth_date,birth_source) VALUES(?,?,?,?) ON CONFLICT(player_id) DO UPDATE SET name=excluded.name,birth_date=CASE WHEN excluded.birth_date<>'' THEN excluded.birth_date ELSE players.birth_date END,birth_source=CASE WHEN excluded.birth_source<>'' THEN excluded.birth_source ELSE players.birth_source END`, p.ID, p.Name, p.BirthDate, p.BirthSource)
	return err
}

type PlayerListItem struct {
	ID             string  `json:"id"`
	Name           string  `json:"name"`
	TeamID         string  `json:"team_id"`
	TeamName       string  `json:"team_name"`
	Position       string  `json:"position"`
	PositionName   string  `json:"position_name"`
	BackNum        string  `json:"back_num,omitempty"`
	Height         string  `json:"height,omitempty"`
	Univ           string  `json:"univ,omitempty"`
	PlayerKind     string  `json:"player_kind"`
	PlayerKindName string  `json:"player_kind_name"`
	ProjectedPPG   float64 `json:"projected_ppg,omitempty"`
	ProjectedMPG   float64 `json:"projected_mpg,omitempty"`
}

var kblTeamNameMap = map[string]string{
	"06": "수원 KT 소닉붐",
	"10": "울산 현대모비스 피버스",
	"16": "원주 DB 프로미",
	"35": "서울 삼성 썬더스",
	"50": "창원 LG 세이커스",
	"55": "서울 SK 나이츠",
	"60": "부산 KCC 이지스",
	"64": "대구 한국가스공사 페가수스",
	"66": "고양 소노 스카이거너스",
	"70": "안양 정관장 레드부스터스",
}

func (r *SQLiteRepository) ListActivePlayers(ctx context.Context, season int) ([]PlayerListItem, error) {
	// First check player_season_context for future/target season rosters
	contextQuery := `
	SELECT p.player_id, p.name, c.payload_json
	FROM players p
	JOIN player_season_context c ON p.player_id = c.player_id
	WHERE c.target_season = ?
	ORDER BY p.name ASC;
	`
	cRows, err := r.db.QueryContext(ctx, contextQuery, season)
	if err == nil {
		var list []PlayerListItem
		for cRows.Next() {
			var pid, name, pjson string
			if err := cRows.Scan(&pid, &name, &pjson); err == nil {
				item := PlayerListItem{
					ID:   pid,
					Name: name,
				}
				var meta struct {
					TeamID         string `json:"team_id"`
					TeamName       string `json:"team_name"`
					Position       string `json:"position"`
					PositionName   string `json:"position_name"`
					BackNum        string `json:"back_num"`
					Height         string `json:"height"`
					Univ           string `json:"univ"`
					PlayerKind     string `json:"player_kind"`
					PlayerKindName string `json:"player_kind_name"`
				}
				if err := json.Unmarshal([]byte(pjson), &meta); err == nil {
					item.TeamID = meta.TeamID
					item.TeamName = meta.TeamName
					if item.TeamName == "" {
						item.TeamName = kblTeamNameMap[meta.TeamID]
					}
					item.Position = meta.Position
					item.PositionName = meta.PositionName
					item.BackNum = meta.BackNum
					item.Height = meta.Height
					item.Univ = meta.Univ
					item.PlayerKind = meta.PlayerKind
					item.PlayerKindName = meta.PlayerKindName
				}
				list = append(list, item)
			}
		}
		cRows.Close()
		if len(list) > 0 {
			return list, nil
		}
	}

	query := `
	SELECT DISTINCT p.player_id, p.name, COALESCE(b.team_id, '')
	FROM players p
	JOIN player_game_box_scores b ON p.player_id = b.player_id
	WHERE b.season = ?
	ORDER BY p.name ASC;
	`
	rows, err := r.db.QueryContext(ctx, query, season)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var list []PlayerListItem
	for rows.Next() {
		var item PlayerListItem
		if err := rows.Scan(&item.ID, &item.Name, &item.TeamID); err != nil {
			return nil, err
		}
		item.TeamName = kblTeamNameMap[item.TeamID]
		list = append(list, item)
	}
	if len(list) == 0 {
		fallbackQuery := `SELECT player_id, name, '' FROM players ORDER BY name ASC LIMIT 300;`
		fRows, fErr := r.db.QueryContext(ctx, fallbackQuery)
		if fErr == nil {
			defer fRows.Close()
			for fRows.Next() {
				var item PlayerListItem
				if err := fRows.Scan(&item.ID, &item.Name, &item.TeamID); err == nil {
					list = append(list, item)
				}
			}
		}
	}
	return list, rows.Err()
}

func (r *SQLiteRepository) SaveContext(ctx context.Context, c domain.SeasonContext) error {
	if c.PlayerID == "" || c.Source == "" || c.KnownAt.IsZero() {
		return fmt.Errorf("player_id, source and known_at are required")
	}
	b, err := json.Marshal(c)
	if err != nil {
		return err
	}
	_, err = r.db.ExecContext(ctx, `INSERT INTO player_season_context VALUES(?,?,?,?) ON CONFLICT(player_id,target_season,known_at) DO UPDATE SET payload_json=excluded.payload_json`, c.PlayerID, c.TargetSeason, c.KnownAt.UTC().Format(time.RFC3339), string(b))
	return err
}
func (r *SQLiteRepository) GetContext(ctx context.Context, id string, target int, cutoff time.Time) (domain.SeasonContext, error) {
	var c domain.SeasonContext
	var b string
	err := r.db.QueryRowContext(ctx, `SELECT payload_json FROM player_season_context WHERE player_id=? AND target_season=? AND known_at<? ORDER BY known_at DESC LIMIT 1`, id, target, cutoff.UTC().Format(time.RFC3339)).Scan(&b)
	if err == sql.ErrNoRows {
		return c, nil
	}
	if err != nil {
		return c, err
	}
	err = json.Unmarshal([]byte(b), &c)
	return c, err
}
func (r *SQLiteRepository) LoadDataset(ctx context.Context, years []int) (domain.Dataset, error) {
	d := domain.Dataset{Seasons: map[int]domain.Season{}, Players: map[string]domain.PlayerInfo{}, Stats: map[string]map[int]domain.SeasonStats{}, Teams: map[int]map[string]domain.TeamSeason{}}
	if len(years) == 0 {
		return d, fmt.Errorf("empty season selection")
	}
	q := strings.TrimSuffix(strings.Repeat("?,", len(years)), ",")
	args := make([]any, len(years))
	for i, y := range years {
		args[i] = y
	}
	rows, err := r.db.QueryContext(ctx, `SELECT season,name,source_code,start_date,end_date,expected_games,complete FROM seasons WHERE season IN (`+q+`)`, args...)
	if err != nil {
		return d, err
	}
	for rows.Next() {
		var s domain.Season
		var start, end string
		if err = rows.Scan(&s.Year, &s.Name, &s.SourceCode, &start, &end, &s.ExpectedGames, &s.Complete); err != nil {
			rows.Close()
			return d, err
		}
		s.Start, _ = time.Parse("2006-01-02", start)
		s.End, _ = time.Parse("2006-01-02", end)
		d.Seasons[s.Year] = s
	}
	err = rows.Err()
	rows.Close()
	if err != nil {
		return d, err
	}
	rows, err = r.db.QueryContext(ctx, `SELECT t.season,t.team_id,COUNT(*),SUM(t.estimated_poss),SUM(t.total_minutes),SUM(t.points),SUM(CASE WHEN g.home_team_id = t.team_id THEN g.away_score ELSE g.home_score END) FROM team_game_box_scores t JOIN games g ON g.game_id=t.game_id WHERE t.season IN (`+q+`) GROUP BY t.season,t.team_id`, args...)
	if err != nil {
		return d, err
	}
	for rows.Next() {
		var t domain.TeamSeason
		if err = rows.Scan(&t.Season, &t.TeamID, &t.Games, &t.Possessions, &t.Minutes, &t.Points, &t.OppPoints); err != nil {
			rows.Close()
			return d, err
		}
		if d.Teams[t.Season] == nil {
			d.Teams[t.Season] = map[string]domain.TeamSeason{}
		}
		d.Teams[t.Season][t.TeamID] = t
	}
	err = rows.Err()
	rows.Close()
	if err != nil {
		return d, err
	}
	rows, err = r.db.QueryContext(ctx, `SELECT b.player_id,b.player_name,b.season,b.team_id,b.game_date,b.minutes_played,b.points,b.trb,b.ast,b.stl,b.blk,b.tov,b.fga,b.fgm,b.fg3a,b.fg3m,b.fta,b.ftm,b.collected_at,
 COALESCE(i.position,''),COALESCE(i.player_kind,''),COALESCE(p.birth_date,''),COALESCE(p.birth_source,''),
 t.estimated_poss,t.total_minutes,t.fga,t.fta,t.tov,
 b.orb,b.drb,b.pf
 FROM player_game_box_scores b JOIN team_game_box_scores t ON t.game_id=b.game_id AND t.team_id=b.team_id
 LEFT JOIN player_game_info i ON i.game_id=b.game_id AND i.player_id=b.player_id LEFT JOIN players p ON p.player_id=b.player_id
 WHERE b.season IN (`+q+`) AND b.minutes_played>0 ORDER BY b.game_date,b.game_id,b.player_id`, args...)
	if err != nil {
		return d, err
	}
	for rows.Next() {
		var s domain.SeasonStats
		var date, birth, src string
		var teamPoss, teamMin float64
		var tfga, tfta, ttov int
		if err = rows.Scan(&s.PlayerID, &s.Name, &s.Season, &s.TeamID, &date, &s.Minutes, &s.Points, &s.REB, &s.AST, &s.STL, &s.BLK, &s.TOV, &s.FGA, &s.FGM, &s.FG3A, &s.FG3M, &s.FTA, &s.FTM, &s.CollectedAt, &s.Position, &s.PlayerKind, &birth, &src, &teamPoss, &teamMin, &tfga, &tfta, &ttov, &s.ORB, &s.DRB, &s.PF); err != nil {
			rows.Close()
			return d, err
		}
		s.LastGame, _ = time.Parse("2006-01-02", date)
		s.GP = 1
		if teamMin <= 0 {
			rows.Close()
			return d, fmt.Errorf("zero team minutes")
		}
		s.Possessions = teamPoss * s.Minutes / (teamMin / 5)
		s.UsageDenominator = (float64(tfga) + 0.44*float64(tfta) + float64(ttov)) * s.Minutes / (teamMin / 5)
		s.TeamGames = d.Teams[s.Season][s.TeamID].Games
		if d.Stats[s.PlayerID] == nil {
			d.Stats[s.PlayerID] = map[int]domain.SeasonStats{}
		}
		a := d.Stats[s.PlayerID][s.Season]
		if a.GP == 0 {
			a = s
		} else {
			a.GP++
			a.Minutes += s.Minutes
			a.Points += s.Points
			a.REB += s.REB
			a.AST += s.AST
			a.STL += s.STL
			a.BLK += s.BLK
			a.TOV += s.TOV
			a.FGA += s.FGA
			a.FGM += s.FGM
			a.FG3A += s.FG3A
			a.FG3M += s.FG3M
			a.FTA += s.FTA
			a.FTM += s.FTM
			a.ORB += s.ORB
			a.DRB += s.DRB
			a.PF += s.PF
			a.Possessions += s.Possessions
			a.UsageDenominator += s.UsageDenominator
			a.LastGame = s.LastGame
			a.TeamID = s.TeamID
			a.TeamGames = s.TeamGames
			a.Position = s.Position
			a.PlayerKind = s.PlayerKind
			if s.CollectedAt.After(a.CollectedAt) {
				a.CollectedAt = s.CollectedAt
			}
		}
		d.Stats[s.PlayerID][s.Season] = a
		d.Players[s.PlayerID] = domain.PlayerInfo{ID: s.PlayerID, Name: s.Name, BirthDate: birth, BirthSource: src}
	}
	err = rows.Err()
	rows.Close()
	if err != nil {
		return d, err
	}
	pRows, pErr := r.db.QueryContext(ctx, `SELECT player_id, name, birth_date, birth_source FROM players`)
	if pErr == nil {
		defer pRows.Close()
		for pRows.Next() {
			var pi domain.PlayerInfo
			if err := pRows.Scan(&pi.ID, &pi.Name, &pi.BirthDate, &pi.BirthSource); err == nil {
				if _, exists := d.Players[pi.ID]; !exists {
					d.Players[pi.ID] = pi
				}
			}
		}
	}
	return d, nil
}

type QualityReport struct {
	Seasons   []map[string]any `json:"seasons"`
	Issues    []map[string]any `json:"issues"`
	Integrity string           `json:"integrity"`
}

func (r *SQLiteRepository) Quality(ctx context.Context) (QualityReport, error) {
	report := QualityReport{Seasons: []map[string]any{}, Issues: []map[string]any{}}
	if err := r.db.QueryRowContext(ctx, "PRAGMA integrity_check").Scan(&report.Integrity); err != nil {
		return report, err
	}
	rows, err := r.db.QueryContext(ctx, `SELECT s.season,s.name,s.expected_games,s.complete,(SELECT COUNT(*) FROM games g WHERE g.season=s.season),(SELECT COUNT(*) FROM player_game_box_scores p WHERE p.season=s.season),(SELECT COUNT(DISTINCT player_id) FROM player_game_box_scores p WHERE p.season=s.season AND minutes_played>0),(SELECT COUNT(*) FROM team_game_box_scores t WHERE t.season=s.season) FROM seasons s ORDER BY s.season`)
	if err != nil {
		return report, err
	}
	for rows.Next() {
		var year, expected, complete, games, boxes, players, teams int
		var name string
		if err = rows.Scan(&year, &name, &expected, &complete, &games, &boxes, &players, &teams); err != nil {
			rows.Close()
			return report, err
		}
		report.Seasons = append(report.Seasons, map[string]any{"season": year, "name": name, "expected_games": expected, "games": games, "player_records": boxes, "active_players": players, "team_records": teams, "complete": complete == 1})
	}
	rows.Close()
	rows, err = r.db.QueryContext(ctx, `SELECT season,game_id,code,detail FROM quality_issues ORDER BY season,game_id,code`)
	if err != nil {
		return report, err
	}
	defer rows.Close()
	for rows.Next() {
		var y int
		var id, code, detail string
		if err = rows.Scan(&y, &id, &code, &detail); err != nil {
			return report, err
		}
		report.Issues = append(report.Issues, map[string]any{"season": y, "game_id": id, "code": code, "detail": detail})
	}
	return report, rows.Err()
}
func SortedPlayerIDs(d domain.Dataset) []string {
	ids := make([]string, 0, len(d.Stats))
	for id := range d.Stats {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	return ids
}
