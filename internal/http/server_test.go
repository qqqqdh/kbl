package http_test

import (
	"context"
	"encoding/json"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	api "github.com/kbl-analytics/kbl/internal/http"
	"github.com/kbl-analytics/kbl/internal/projection"
	"github.com/kbl-analytics/kbl/internal/repository"
)

type mockProjector struct {
	projection.Projector
}

func (m *mockProjector) SimulateGame(ctx context.Context, homeID, awayID string, season int, neutral bool) (domain.GameSimulationResult, error) {
	return domain.GameSimulationResult{
		Season:             season,
		HomeTeamID:         homeID,
		HomeTeamName:       "Home Team",
		AwayTeamID:         awayID,
		AwayTeamName:       "Away Team",
		NeutralSite:        neutral,
		ExpectedPace:       72.0,
		ExpectedHomeScore:  82.5,
		ExpectedAwayScore:  78.0,
		ExpectedTotalScore: 160.5,
		ExpectedMargin:     4.5,
		HomeWinProbability: 0.635,
		AwayWinProbability: 0.365,
		RecommendedSpread:  -4.5,
		OverUnderLine:      160.5,
	}, nil
}

func (m *mockProjector) SimulateSeasonMonteCarlo(ctx context.Context, season int, nSims int) (domain.SeasonSimulationResult, error) {
	return domain.SeasonSimulationResult{
		TargetSeason:     season,
		TotalSimulations: nSims,
		Teams: []domain.TeamSimSummary{
			{
				TeamID:           "55",
				TeamName:         "서울 SK",
				ExpectedWins:     35.0,
				ExpectedLosses:   19.0,
				ChampionshipProb: 45.0,
				PlayoffProb:      98.0,
			},
		},
	}, nil
}

func TestServer_SimulationEndpoints(t *testing.T) {
	repo, err := repository.NewSQLiteRepository(filepath.Join(t.TempDir(), "test.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer repo.Close()

	params := &config.Params{}
	baseEngine := projection.NewMarcelEngine(repo, params)
	mock := &mockProjector{Projector: baseEngine}

	server := api.NewServer(repo, mock).Handler()

	// 1. GET /api/v1/simulate/game (Valid)
	req := httptest.NewRequest("GET", "/api/v1/simulate/game?season=2025&home=55&away=60", nil)
	rec := httptest.NewRecorder()
	server.ServeHTTP(rec, req)
	if rec.Code != 200 {
		t.Fatalf("expected 200, got %d: %s", rec.Code, rec.Body.String())
	}
	var gameRes domain.GameSimulationResult
	if err := json.Unmarshal(rec.Body.Bytes(), &gameRes); err != nil {
		t.Fatalf("unmarshal error: %v", err)
	}
	if gameRes.HomeTeamID != "55" || gameRes.AwayTeamID != "60" {
		t.Errorf("unexpected game result: %+v", gameRes)
	}

	// 2. GET /api/v1/simulate/game (Missing home/away)
	reqBad := httptest.NewRequest("GET", "/api/v1/simulate/game?season=2025", nil)
	recBad := httptest.NewRecorder()
	server.ServeHTTP(recBad, reqBad)
	if recBad.Code != 400 {
		t.Fatalf("expected 400 for missing teams, got %d", recBad.Code)
	}

	// 3. GET /api/v1/simulate/season (Valid)
	reqSim := httptest.NewRequest("GET", "/api/v1/simulate/season?season=2025&sims=1000", nil)
	recSim := httptest.NewRecorder()
	server.ServeHTTP(recSim, reqSim)
	if recSim.Code != 200 {
		t.Fatalf("expected 200, got %d: %s", recSim.Code, recSim.Body.String())
	}
	var seasonRes domain.SeasonSimulationResult
	if err := json.Unmarshal(recSim.Body.Bytes(), &seasonRes); err != nil {
		t.Fatalf("unmarshal error: %v", err)
	}
	if seasonRes.TotalSimulations != 1000 || len(seasonRes.Teams) != 1 {
		t.Errorf("unexpected season result: %+v", seasonRes)
	}

	// 4. GET /api/v1/simulate/season (Invalid season)
	reqBadSeason := httptest.NewRequest("GET", "/api/v1/simulate/season?season=invalid", nil)
	recBadSeason := httptest.NewRecorder()
	server.ServeHTTP(recBadSeason, reqBadSeason)
	if recBadSeason.Code != 400 {
		t.Fatalf("expected 400 for bad season, got %d", recBadSeason.Code)
	}

	// 5. GET / (Dashboard HTML)
	reqRoot := httptest.NewRequest("GET", "/", nil)
	recRoot := httptest.NewRecorder()
	server.ServeHTTP(recRoot, reqRoot)
	if recRoot.Code != 200 {
		t.Fatalf("expected 200 for root dashboard, got %d", recRoot.Code)
	}
	if recRoot.Header().Get("Content-Type") != "text/html; charset=utf-8" {
		t.Errorf("expected text/html for dashboard, got %s", recRoot.Header().Get("Content-Type"))
	}

	// 6. GET /api/v1/teams
	reqTeams := httptest.NewRequest("GET", "/api/v1/teams", nil)
	recTeams := httptest.NewRecorder()
	server.ServeHTTP(recTeams, reqTeams)
	if recTeams.Code != 200 {
		t.Fatalf("expected 200 for teams, got %d", recTeams.Code)
	}
	var teams []map[string]string
	if err := json.Unmarshal(recTeams.Body.Bytes(), &teams); err != nil || len(teams) != 10 {
		t.Errorf("expected 10 teams, got %d (err: %v)", len(teams), err)
	}

	// 7. CORS OPTIONS check
	reqOptions := httptest.NewRequest("OPTIONS", "/api/v1/standings", nil)
	recOptions := httptest.NewRecorder()
	server.ServeHTTP(recOptions, reqOptions)
	if recOptions.Code != 200 {
		t.Errorf("expected 200 for CORS preflight, got %d", recOptions.Code)
	}
	if recOptions.Header().Get("Access-Control-Allow-Origin") != "*" {
		t.Errorf("expected CORS header, got %s", recOptions.Header().Get("Access-Control-Allow-Origin"))
	}
}
