package projection

import (
	"context"
	"math"
	"path/filepath"
	"testing"

	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	"github.com/kbl-analytics/kbl/internal/repository"
)

func TestBalanceRosterMinutes(t *testing.T) {
	// 1. 빈 로스터 방어
	if res := BalanceRosterMinutes(nil, 200.0); res != nil {
		t.Errorf("expected nil for empty roster, got %v", res)
	}

	// 2. 12명 모의 로스터 (출전시간 원합계 = 230분으로 과초과된 상태)
	mockRaw := []domain.PlayerProjectionResult{
		{PlayerID: "p1", PlayerName: "에이스 가드", ProjectedMPG: 34.0, RatePerMinutePTS: 0.55, ProjectedRPG: 4.0, ProjectedAPG: 6.0, ProjectedGP: 50},
		{PlayerID: "p2", PlayerName: "주전 센터", ProjectedMPG: 32.0, RatePerMinutePTS: 0.50, ProjectedRPG: 9.0, ProjectedAPG: 1.5, ProjectedGP: 52},
		{PlayerID: "p3", PlayerName: "주전 포워드", ProjectedMPG: 29.0, RatePerMinutePTS: 0.45, ProjectedRPG: 5.0, ProjectedAPG: 2.0, ProjectedGP: 48},
		{PlayerID: "p4", PlayerName: "슈팅 가드", ProjectedMPG: 26.0, RatePerMinutePTS: 0.42, ProjectedRPG: 3.0, ProjectedAPG: 2.5, ProjectedGP: 50},
		{PlayerID: "p5", PlayerName: "파워 포워드", ProjectedMPG: 24.0, RatePerMinutePTS: 0.38, ProjectedRPG: 6.0, ProjectedAPG: 1.0, ProjectedGP: 45},
		{PlayerID: "p6", PlayerName: "식스맨 가드", ProjectedMPG: 20.0, RatePerMinutePTS: 0.35, ProjectedRPG: 2.0, ProjectedAPG: 3.0, ProjectedGP: 40},
		{PlayerID: "p7", PlayerName: "식스맨 빅맨", ProjectedMPG: 18.0, RatePerMinutePTS: 0.32, ProjectedRPG: 4.5, ProjectedAPG: 0.8, ProjectedGP: 42},
		{PlayerID: "p8", PlayerName: "로테이션 윙", ProjectedMPG: 14.0, RatePerMinutePTS: 0.30, ProjectedRPG: 2.5, ProjectedAPG: 1.0, ProjectedGP: 35},
		{PlayerID: "p9", PlayerName: "백업 가드", ProjectedMPG: 12.0, RatePerMinutePTS: 0.28, ProjectedRPG: 1.5, ProjectedAPG: 1.8, ProjectedGP: 30},
		{PlayerID: "p10", PlayerName: "백업 빅맨", ProjectedMPG: 10.0, RatePerMinutePTS: 0.25, ProjectedRPG: 3.0, ProjectedAPG: 0.5, ProjectedGP: 25},
		{PlayerID: "p11", PlayerName: "가비지 가드", ProjectedMPG: 6.0, RatePerMinutePTS: 0.20, ProjectedRPG: 1.0, ProjectedAPG: 0.8, ProjectedGP: 15},
		{PlayerID: "p12", PlayerName: "가비지 포워드", ProjectedMPG: 5.0, RatePerMinutePTS: 0.18, ProjectedRPG: 1.0, ProjectedAPG: 0.4, ProjectedGP: 10},
	}

	roster := BalanceRosterMinutes(mockRaw, 200.0)
	if len(roster) != len(mockRaw) {
		t.Fatalf("expected %d players, got %d", len(mockRaw), len(roster))
	}

	var sumNorm float64
	for _, p := range roster {
		sumNorm += p.NormalizedMPG
		// 개별 출전시간 36분 상한 검증
		if p.NormalizedMPG > 36.01 {
			t.Errorf("player %s exceeded 36.0 min cap: got %.2f", p.PlayerName, p.NormalizedMPG)
		}
		// 출전시간 1.0분 하한 검증
		if p.NormalizedMPG < 0.99 {
			t.Errorf("player %s below 1.0 min floor: got %.2f", p.PlayerName, p.NormalizedMPG)
		}
		// 득점이 NormalizedMPG * RatePerMinutePTS와 일치하는지 검증
		expectedPPG := round2(p.NormalizedMPG * p.RatePerMinutePTS)
		if math.Abs(p.NormalizedPPG-expectedPPG) > 0.05 {
			t.Errorf("player %s PPG mismatch: got %.2f, expected %.2f", p.PlayerName, p.NormalizedPPG, expectedPPG)
		}
	}

	// 로스터 전체 출전시간 총합이 200.0분에 수렴하는지 검증 (오차 0.05 이내)
	if math.Abs(sumNorm-200.0) > 0.05 {
		t.Errorf("total normalized minutes expected 200.0, got %.2f", sumNorm)
	}
}

func TestPythagoreanWinPct(t *testing.T) {
	// 동점일 때 0.500
	if pct := PythagoreanWinPct(80.0, 80.0); math.Abs(pct-0.500) > 0.001 {
		t.Errorf("expected 0.500, got %.3f", pct)
	}
	// 득점이 월등히 높을 때 승률 > 0.70
	if pct := PythagoreanWinPct(84.0, 76.0); pct < 0.70 {
		t.Errorf("expected > 0.70 for +8 net pts, got %.3f", pct)
	}
	// 득점이 0일 때 0.0
	if pct := PythagoreanWinPct(0.0, 80.0); pct != 0.0 {
		t.Errorf("expected 0.0, got %.3f", pct)
	}
	// 실점이 0일 때 1.0
	if pct := PythagoreanWinPct(80.0, 0.0); pct != 1.0 {
		t.Errorf("expected 1.0, got %.3f", pct)
	}
}

func setupTestEngine(t *testing.T) (*MarcelEngine, *repository.SQLiteRepository) {
	root := filepath.Join("..", "..")
	dbPath := filepath.Join(root, "kbl_analytics.db")
	paramsPath := filepath.Join(root, "configs", "projection_params.json")

	repo, err := repository.NewSQLiteRepository(dbPath)
	if err != nil {
		t.Skipf("skipping test requiring DB: %v", err)
	}
	p, err := config.LoadParams(paramsPath)
	if err != nil {
		t.Skipf("skipping test requiring params: %v", err)
	}
	return NewMarcelEngine(repo, p), repo
}

func TestProjectTeam_KT(t *testing.T) {
	engine, repo := setupTestEngine(t)
	defer repo.Close()

	ctx := context.Background()
	// 수원 KT (Team 06) 2025시즌 프로젝션
	team, err := engine.ProjectTeam(ctx, "06", 2025)
	if err != nil {
		t.Fatalf("ProjectTeam failed: %v", err)
	}

	if team.TeamID != "06" {
		t.Errorf("expected team 06, got %s", team.TeamID)
	}
	if team.TeamName != "수원 KT 소닉붐" {
		t.Errorf("expected 수원 KT 소닉붐, got %s", team.TeamName)
	}
	if math.Abs(team.TotalRosterMinutes-200.0) > 0.5 {
		t.Errorf("expected 200.0 total minutes, got %.1f", team.TotalRosterMinutes)
	}
	if team.ProjectedPace <= 0 {
		t.Errorf("invalid team pace: %.1f", team.ProjectedPace)
	}
	if team.ProjectedPPG <= 50 || team.ProjectedPPG >= 120 {
		t.Errorf("unrealistic team PPG: %.1f", team.ProjectedPPG)
	}
	if math.Abs((team.ProjectedWins+team.ProjectedLosses)-54.0) > 0.5 {
		t.Errorf("wins + losses must equal 54, got %.1f + %.1f", team.ProjectedWins, team.ProjectedLosses)
	}
	if len(team.Roster) == 0 {
		t.Errorf("expected non-empty roster")
	}
}

func TestProjectStandings_10Teams(t *testing.T) {
	engine, repo := setupTestEngine(t)
	defer repo.Close()

	ctx := context.Background()
	standings, err := engine.ProjectStandings(ctx, 2025)
	if err != nil {
		t.Fatalf("ProjectStandings failed: %v", err)
	}

	if standings.TargetSeason != 2025 {
		t.Errorf("expected target season 2025, got %d", standings.TargetSeason)
	}
	if len(standings.Teams) != 10 {
		t.Fatalf("expected 10 teams in KBL standings, got %d", len(standings.Teams))
	}
	if len(standings.PlayoffSeeds) != 10 {
		t.Fatalf("expected 10 playoff seeds, got %d", len(standings.PlayoffSeeds))
	}

	// 1, 2위 4강 직행 시드 검증
	if standings.PlayoffSeeds[0].Round != "SEMIFINALS_BYE" || standings.PlayoffSeeds[1].Round != "SEMIFINALS_BYE" {
		t.Errorf("seeds 1 and 2 must have SEMIFINALS_BYE")
	}
	// 3~6위 6강 플레이오프 시드 검증
	for i := 2; i <= 5; i++ {
		if standings.PlayoffSeeds[i].Round != "QUARTERFINALS" {
			t.Errorf("seed %d must have QUARTERFINALS", i+1)
		}
	}
	// 7~10위 탈락 시드 검증
	for i := 6; i <= 9; i++ {
		if standings.PlayoffSeeds[i].Round != "ELIMINATED" {
			t.Errorf("seed %d must be ELIMINATED", i+1)
		}
	}

	// 예상 승수 내림차순 정렬 검증
	for i := 0; i < len(standings.Teams)-1; i++ {
		if standings.Teams[i].ProjectedWins < standings.Teams[i+1].ProjectedWins {
			t.Errorf("standings not sorted by wins: team %s (%.1f) < team %s (%.1f)",
				standings.Teams[i].TeamName, standings.Teams[i].ProjectedWins,
				standings.Teams[i+1].TeamName, standings.Teams[i+1].ProjectedWins)
		}
	}
}