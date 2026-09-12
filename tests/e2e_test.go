package tests

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	api "github.com/kbl-analytics/kbl/internal/http"
	"github.com/kbl-analytics/kbl/internal/ingestion"
	"github.com/kbl-analytics/kbl/internal/projection"
	"github.com/kbl-analytics/kbl/internal/repository"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func fixture(year int) (ingestion.Season, ingestion.Match, []ingestion.PlayerRecord, []ingestion.TeamRecord) {
	s := ingestion.Season{Name: fmt.Sprintf("%d-%d", year, year+1), Code: 41 + 2*(year-2022), Start: fmt.Sprintf("%d1001", year), End: fmt.Sprintf("%d0401", year+1), Grade: 1, Category: "R"}
	m := ingestion.Match{ID: fmt.Sprintf("G%d", year), Date: fmt.Sprintf("%d1020", year), Home: "A", Away: "B", HomeScore: 50, AwayScore: 50, Ended: 1}
	players := []ingestion.PlayerRecord{}
	teams := []ingestion.TeamRecord{}
	for _, team := range []string{"A", "B"} {
		for i := 0; i < 5; i++ {
			players = append(players, ingestion.PlayerRecord{Player: ingestion.Player{ID: fmt.Sprintf("%s%d", team, i), Name: fmt.Sprintf("Player %s%d", team, i), Team: team, Position: "GD", Kind: "0"}, Starter: 1, Stats: ingestion.Stats{Min: 40, PTS: 10, FG2M: 3, FG2A: 7, FGM: 4, FGA: 10, FG3M: 1, FG3A: 3, FTM: 1, FTA: 2, ORB: 1, DRB: 4, TRB: 5, AST: 3, TOV: 1}})
		}
		teams = append(teams, ingestion.TeamRecord{ID: team, Stats: ingestion.Stats{Min: 200, PTS: 50, FG2M: 15, FG2A: 35, FGM: 20, FGA: 50, FG3M: 5, FG3A: 15, FTM: 5, FTA: 10, ORB: 5, DRB: 20, TRB: 25, AST: 15, TOV: 5}})
	}
	return s, m, players, teams
}
func TestEndToEnd_RealCalculationsAndAtomicAudit(t *testing.T) {
	ctx := context.Background()
	repo, err := repository.NewSQLiteRepository(filepath.Join(t.TempDir(), "test.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer repo.Close()
	paths, _ := filepath.Glob("../migrations/*.sql")
	for _, p := range paths {
		b, err := os.ReadFile(p)
		if err != nil {
			t.Fatal(err)
		}
		if err = repo.Migrate(string(b)); err != nil {
			t.Fatal(err)
		}
	}
	source := []ingestion.Source{{SHA256: "schedule", URL: "https://example.test/schedule", Path: "raw/schedule.json", CollectedAt: time.Now()}, {SHA256: "players", URL: "https://example.test/players", Path: "raw/players.json", CollectedAt: time.Now()}, {SHA256: "teams", URL: "https://example.test/teams", Path: "raw/teams.json", CollectedAt: time.Now()}}
	for y := 2022; y <= 2025; y++ {
		s, m, ps, ts := fixture(y)
		if err = repo.SaveOfficialGame(ctx, s, m, ps, ts, source); err != nil {
			t.Fatal(err)
		}
		if err = repo.SaveSeason(ctx, domain.Season{Year: y, Name: s.Name, SourceCode: s.Code, Start: time.Date(y, 10, 1, 0, 0, 0, 0, time.UTC), End: time.Date(y+1, 4, 1, 0, 0, 0, 0, time.UTC), ExpectedGames: 1, Complete: true}); err != nil {
			t.Fatal(err)
		}
	}
	s, m, ps, ts := fixture(2024)
	if err = repo.SaveOfficialGame(ctx, s, m, ps, ts, source); err != nil {
		t.Fatal(err)
	}
	versions, err := repo.GetRecordVersions(ctx, m.ID, "A0")
	if err != nil || len(versions) != 1 {
		t.Fatalf("idempotent replay: %v %v", versions, err)
	}
	ps[0].Stats.PTS += 2
	ps[0].Stats.FGM++
	ps[0].Stats.FG2M++
	ts[0].Stats.PTS += 2
	ts[0].Stats.FGM++
	ts[0].Stats.FG2M++
	m.HomeScore += 2
	if err = repo.SaveOfficialGame(ctx, s, m, ps, ts, source); err != nil {
		t.Fatal(err)
	}
	versions, err = repo.GetRecordVersions(ctx, m.ID, "A0")
	if err != nil || len(versions) != 2 || versions[1].SupersedesVersion == nil || *versions[1].SupersedesVersion != 1 {
		t.Fatalf("correction audit: %v %v", versions, err)
	}
	if err = repo.Migrate("UPDATE box_score_record_versions SET source_hash='tampered'"); err == nil {
		t.Fatal("audit mutation allowed")
	}
	ps[0].Stats.PTS = 999
	if err = repo.SaveOfficialGame(ctx, s, m, ps, ts, source); err == nil {
		t.Fatal("invalid score accepted")
	}
	history, err := repo.GetPlayerHistory(ctx, "A0", []int{2024})
	if err != nil || history[0].Points != 12 {
		t.Fatalf("failed correction changed current data: %v %v", history, err)
	}

	// Verify Data Quality Reconciliation:
	// 1. Team shooting discrepancy reconciled from player sums
	sDisc, mDisc, psDisc, tsDisc := fixture(2023)
	mDisc.ID = "G_DISC_1"
	tsDisc[0].Stats.FGM = 19 // clerical team shooting mismatch (48 vs 50)
	if err = repo.SaveOfficialGame(ctx, sDisc, mDisc, psDisc, tsDisc, source); err != nil {
		t.Fatalf("expected reconciliation of shooting discrepancy, got: %v", err)
	}
	// 2. Player sum mismatch recorded in quality issues when team box score is intact
	sDisc2, mDisc2, psDisc2, tsDisc2 := fixture(2023)
	mDisc2.ID = "G_DISC_2"
	psDisc2[0].Stats.PTS = 0
	psDisc2[0].Stats.FGM = 0
	psDisc2[0].Stats.FG2M = 0
	psDisc2[0].Stats.FG3M = 0
	psDisc2[0].Stats.FTM = 0
	if err = repo.SaveOfficialGame(ctx, sDisc2, mDisc2, psDisc2, tsDisc2, source); err != nil {
		t.Fatalf("expected PLAYER_SUM_MISMATCH logging without hard fail, got: %v", err)
	}
	// 3. Team minutes distorted reconciled from players
	sDisc3, mDisc3, psDisc3, tsDisc3 := fixture(2023)
	mDisc3.ID = "G_DISC_3"
	tsDisc3[1].Stats.Min = 172
	tsDisc3[1].Stats.Sec = 46
	if err = repo.SaveOfficialGame(ctx, sDisc3, mDisc3, psDisc3, tsDisc3, source); err != nil {
		t.Fatalf("expected TEAM_MINUTES_RECONCILED logging without hard fail, got: %v", err)
	}
	qualityIssues, err := repo.Quality(ctx)
	if err != nil || len(qualityIssues.Issues) < 3 {
		t.Fatalf("expected at least 3 quality issues logged, got: %v %v", qualityIssues, err)
	}
	if err = repo.SavePlayerInfo(ctx, domain.PlayerInfo{ID: "A0", Name: "Player A0", BirthDate: "1995-03-02", BirthSource: "fixture"}); err != nil {
		t.Fatal(err)
	}
	params, err := config.LoadParams("../configs/projection_params.json")
	if err != nil {
		t.Fatal(err)
	}
	engine := projection.NewMarcelEngine(repo, params)
	p, err := engine.ProjectPlayer(ctx, "A0", 2025)
	if err != nil {
		t.Fatal(err)
	}
	if p.AgeAtSeason == nil || *p.AgeAtSeason != 30 || p.PPGIntervals == nil || p.Metadata.ResidualSampleSize == 0 {
		t.Fatalf("expected calibrated intervals in e2e: %+v", p)
	}
	if p.PPGIntervals.Interval80.Lower < 0 || p.PPGIntervals.Interval80.Upper <= p.PPGIntervals.Interval80.Lower {
		t.Fatalf("invalid ppg intervals: %+v", p.PPGIntervals)
	}
	if p.ProjectedAdvanced.GameScore <= 0 || p.ProjectedAdvanced.GameScorePer40 <= 0 {
		t.Fatalf("invalid gamescore in e2e: %+v", p.ProjectedAdvanced)
	}
	report, err := engine.BacktestSeason(ctx, 2025)
	if err != nil {
		t.Fatal(err)
	}
	if report.SamplePlayers != 10 || report.Models["carryover"].Metrics["ppg"].MAE != 0.2 {
		t.Fatalf("actual baseline MAE should be 2/10, report: %+v", report.Models)
	}
	server := api.NewServer(repo, engine).Handler()
	for _, test := range []struct {
		url    string
		status int
	}{{"/health", 200}, {"/version", 200}, {"/api/v1/players/A0/projection?season=2025", 200}, {"/api/v1/players/missing/projection?season=2025", 404}, {"/api/v1/players/A0/projection?season=oops", 400}, {"/api/v1/players/A0/shot-zones?season=2025", 404}, {"/api/v1/backtest/summary?season=2025", 200}} {
		rec := httptest.NewRecorder()
		server.ServeHTTP(rec, httptest.NewRequest("GET", test.url, nil))
		if rec.Code != test.status {
			t.Errorf("%s: %d %s", test.url, rec.Code, rec.Body)
		}
		if test.status == 200 {
			var obj map[string]any
			if err = json.Unmarshal(rec.Body.Bytes(), &obj); err != nil {
				t.Fatal(err)
			}
		}
	}
}
