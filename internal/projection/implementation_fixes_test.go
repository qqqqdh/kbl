package projection

import (
	"context"
	"math"
	"sync"
	"testing"
	"time"

	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
)

// 1. 보정값 시즌 격리 및 순서 불변성 테스트
func TestCalibratorSeasonIsolationAndOrderInvariance(t *testing.T) {
	params := &config.Params{}
	params.Intervals.Enabled = true
	params.Intervals.StarterMPGThreshold = 20.0
	params.Intervals.MinTierSamples = 5
	params.Model.AgeDate = "10-01"

	engine := NewMarcelEngine(nil, params)

	// 가상 캘리브레이터 2개 주입 (시즌별로 다른 잔차)
	residuals2023 := []PlayerResidual{
		{ProjectedMPG: 25.0, ActualPPG: 12.0, PredictedPPG: 10.0}, // error +2
		{ProjectedMPG: 25.0, ActualPPG: 8.0, PredictedPPG: 10.0},  // error -2
	}
	residuals2025 := []PlayerResidual{
		{ProjectedMPG: 25.0, ActualPPG: 20.0, PredictedPPG: 10.0}, // error +10
		{ProjectedMPG: 25.0, ActualPPG: 0.0, PredictedPPG: 10.0},  // error -10
	}
	cal2023 := NewConformalCalibratorFromResiduals(params, residuals2023)
	cal2025 := NewConformalCalibratorFromResiduals(params, residuals2025)

	engine.calibrators[2023] = cal2023
	engine.calibrators[2025] = cal2025

	// 2025 조회 후 2023 조회
	c25 := engine.CalibratorForSeason(2025)
	c23 := engine.CalibratorForSeason(2023)

	iv25 := c25.Intervals("ppg", 15.0, 25.0)
	iv23 := c23.Intervals("ppg", 15.0, 25.0)

	if iv25 == nil || iv23 == nil {
		t.Fatal("expected non-nil intervals for both seasons")
	}

	w25 := iv25.Interval90.Upper - iv25.Interval90.Lower
	w23 := iv23.Interval90.Upper - iv23.Interval90.Lower

	if w25 <= w23 {
		t.Fatalf("2025 intervals (w=%.2f) must be wider than 2023 (w=%.2f) due to different residuals", w25, w23)
	}

	// 동시성 테스트 (Race Condition 방지)
	var wg sync.WaitGroup
	for i := 0; i < 20; i++ {
		wg.Add(2)
		go func() {
			defer wg.Done()
			_ = engine.CalibratorForSeason(2023)
		}()
		go func() {
			defer wg.Done()
			_ = engine.CalibratorForSeason(2025)
		}()
	}
	wg.Wait()
}

// 2. 개인 예측과 팀 로스터의 출전경기수(GP) 및 총득점 정의 일치 테스트
func TestConsistentGPAndTotalPTS(t *testing.T) {
	p := params(t)
	d := dataset()
	engine := NewMarcelEngine(&fakeRepo{d}, p)

	// 미계약 외국인 선수 시나리오: ProbActive = 0.05
	c := domain.SeasonContext{
		PlayerKind: "1",
		TeamID:     "", // 미계약
	}

	res, err := engine.project(d, "p", 2025, c)
	if err != nil {
		t.Fatalf("project error: %v", err)
	}

	if res.ProbActive != 0.05 {
		t.Fatalf("expected ProbActive 0.05, got %f", res.ProbActive)
	}

	// ProjectedGP는 기대 경기수 (= ProbActive * ConditionalGP)
	expectedExpectedGP := res.ProbActive * res.ConditionalGP
	if math.Abs(res.ProjectedGP-expectedExpectedGP) > 0.01 {
		t.Fatalf("ProjectedGP (%.2f) must equal ProbActive (%.2f) * ConditionalGP (%.2f) = %.2f",
			res.ProjectedGP, res.ProbActive, res.ConditionalGP, expectedExpectedGP)
	}

	// ProjectedTotalPTS는 기대 총득점 (= ProjectedGP * ProjectedPPG)
	expectedTotalPTS := res.ProjectedGP * res.ProjectedPPG
	if math.Abs(res.ProjectedTotalPTS-expectedTotalPTS) > 0.1 {
		t.Fatalf("ProjectedTotalPTS (%.2f) must equal ProjectedGP (%.2f) * ProjectedPPG (%.2f) = %.2f",
			res.ProjectedTotalPTS, res.ProjectedGP, res.ProjectedPPG, expectedTotalPTS)
	}

	// 팀 로스터 스케일링 시에도 일치하는지 검증
	normMPG := res.ProjectedMPG // 스케일 1:1 유지
	rosterPlayer := scalePlayerRoster(res, normMPG)

	if math.Abs(rosterPlayer.ProjectedGP-res.ProjectedGP) > 0.05 {
		t.Fatalf("roster player ProjectedGP (%.2f) must match individual ProjectedGP (%.2f)",
			rosterPlayer.ProjectedGP, res.ProjectedGP)
	}
	if math.Abs(rosterPlayer.ProjectedTotalPTS-res.ProjectedTotalPTS) > 0.2 {
		t.Fatalf("roster player ProjectedTotalPTS (%.2f) must match individual ProjectedTotalPTS (%.2f)",
			rosterPlayer.ProjectedTotalPTS, res.ProjectedTotalPTS)
	}
}

// 3. 로스터 완전성 관리: 1명 부분 입력 시 나머지 선수 유지 및 확정 명단 감사 테스트
func TestRosterCompletenessManagement(t *testing.T) {
	d := domain.Dataset{
		Seasons: map[int]domain.Season{
			2022: {Complete: true}, 2023: {Complete: true}, 2024: {Complete: true},
		},
		Players: map[string]domain.PlayerInfo{},
		Stats:   map[string]map[int]domain.SeasonStats{},
		Teams: map[int]map[string]domain.TeamSeason{
			2024: {"A": {TeamID: "A", Games: 54, Minutes: 10800, Possessions: 4000}},
		},
	}

	// 10명의 선수가 2024년 Team A에서 활약
	for i := 1; i <= 10; i++ {
		pid := string(rune('a' + i - 1))
		d.Players[pid] = domain.PlayerInfo{ID: pid, Name: "Player " + pid}
		d.Stats[pid] = map[int]domain.SeasonStats{
			2024: {
				PlayerID: pid, Season: 2024, TeamID: "A", PlayerKind: "0", Position: "GD",
				GP: 50, Minutes: 1000, Points: 500, Possessions: 2000, UsageDenominator: 2000,
				LastGame: time.Date(2025, 4, 1, 0, 0, 0, 0, time.UTC),
			},
		}
	}

	// 1명(선수 a)만 공식 이적/계약 Context 등록 (부분 입력 시나리오)
	fake := &fakeContextRepo{
		d: d,
		contexts: map[string]domain.SeasonContext{
			"a": {PlayerID: "a", TargetSeason: 2025, TeamID: "A", Source: "FA_SIGNING", KnownAt: time.Date(2025, 8, 1, 0, 0, 0, 0, time.UTC)},
		},
	}

	engine := NewMarcelEngine(fake, params(t))
	res, err := engine.projectTeamWithDataset(context.Background(), d, "A", 2025)
	if err != nil {
		t.Fatalf("project team error: %v, warnings: %v, exclusions: %+v", err, res.RosterWarnings, res.ExcludedPlayers)
	}

	// 1명만 입력되었으므로 OFFICIAL_CONFIRMED가 아니라 PARTIAL_INFERRED 여야 함
	if res.RosterStatus != "PARTIAL_INFERRED" {
		t.Errorf("expected RosterStatus PARTIAL_INFERRED, got %s", res.RosterStatus)
	}

	// 나머지 9명의 선수가 사라지지 않고 로스터에 유지되어야 함
	if len(res.Roster) < 10 {
		t.Fatalf("expected at least 10 players in roster, got %d", len(res.Roster))
	}
}

type fakeContextRepo struct {
	d        domain.Dataset
	contexts map[string]domain.SeasonContext
}

func (f *fakeContextRepo) LoadDataset(_ context.Context, years []int) (domain.Dataset, error) {
	d := domain.Dataset{
		Seasons: map[int]domain.Season{},
		Players: f.d.Players,
		Stats:   map[string]map[int]domain.SeasonStats{},
		Teams:   map[int]map[string]domain.TeamSeason{},
	}
	for _, y := range years {
		d.Seasons[y] = f.d.Seasons[y]
		d.Teams[y] = f.d.Teams[y]
		for id, h := range f.d.Stats {
			if s, ok := h[y]; ok {
				if d.Stats[id] == nil {
					d.Stats[id] = map[int]domain.SeasonStats{}
				}
				d.Stats[id][y] = s
			}
		}
	}
	return d, nil
}

func (f *fakeContextRepo) GetContext(_ context.Context, pid string, target int, _ time.Time) (domain.SeasonContext, error) {
	if c, ok := f.contexts[pid]; ok && c.TargetSeason == target {
		return c, nil
	}
	return domain.SeasonContext{}, nil
}

// 4. 출전시간 배분 상·하한 엄격 준수 및 외인 잔여 시간 국내 선수 이관 테스트
func TestBalanceRosterMinutes_ConstraintsAndForeignOverflow(t *testing.T) {
	// 1. 1인 로스터 상한 테스트: 200분을 주어도 36.0분을 초과할 수 없음
	single := []domain.PlayerProjectionResult{
		{PlayerID: "solo", PlayerName: "독고다이", ProjectedMPG: 35.0, RatePerMinutePTS: 0.5, ProjectedGP: 50},
	}
	r1 := BalanceRosterMinutes(single, 200.0)
	if len(r1) != 1 || r1[0].NormalizedMPG > 36.01 {
		t.Fatalf("single player roster must not exceed 36.0 minutes, got %.2f", r1[0].NormalizedMPG)
	}

	// 2. 외인 1명(상한 36.0분) + 국내 선수 9명 로스터
	foreignProjs := []domain.PlayerProjectionResult{
		{PlayerID: "f1", PlayerName: "외인1", ProjectedMPG: 34.0, RatePerMinutePTS: 0.6, ProjectedGP: 50},
	}
	domesticProjs := []domain.PlayerProjectionResult{}
	for i := 1; i <= 9; i++ {
		domesticProjs = append(domesticProjs, domain.PlayerProjectionResult{
			PlayerID: string(rune('d' + i)), PlayerName: "국내선수", ProjectedMPG: 20.0, RatePerMinutePTS: 0.4, ProjectedGP: 50,
		})
	}

	// 외국인 1명에게 최대 40.0분을 주려 해도 상한(36.0분)이 적용됨
	maxForeignCapacity := float64(len(foreignProjs)) * 36.0
	foreignTarget := math.Min(40.0, maxForeignCapacity)
	fRoster := BalanceRosterMinutes(foreignProjs, foreignTarget)

	if fRoster[0].NormalizedMPG > 36.01 {
		t.Fatalf("foreign player must not exceed 36.0 min: got %.2f", fRoster[0].NormalizedMPG)
	}

	// 남은 시간(200.0 - fRoster 시간)을 국내 선수에게 넘김
	var actualForeignMin float64
	for _, fp := range fRoster {
		actualForeignMin += fp.NormalizedMPG
	}
	domesticTarget := 200.0 - actualForeignMin

	dRoster := BalanceRosterMinutes(domesticProjs, domesticTarget)

	var actualDomesticMin float64
	for _, dp := range dRoster {
		actualDomesticMin += dp.NormalizedMPG
		if dp.NormalizedMPG > 36.01 {
			t.Errorf("domestic player exceeded 36.0 min: got %.2f", dp.NormalizedMPG)
		}
		if dp.NormalizedMPG < 0.99 {
			t.Errorf("domestic player below 1.0 min: got %.2f", dp.NormalizedMPG)
		}
	}

	totalRosterMinutes := actualForeignMin + actualDomesticMin
	if math.Abs(totalRosterMinutes-200.0) > 0.05 {
		t.Fatalf("total roster minutes must equal 200.0, got %.2f (foreign: %.2f, domestic: %.2f)",
			totalRosterMinutes, actualForeignMin, actualDomesticMin)
	}
}

// 5. 시뮬레이터 시드 재현성, 3팀 순환 동률 정렬 결정론성, 소표본 90% 신뢰구간 검증
func TestSimulationSeedTiebreakerAndQuantile(t *testing.T) {
	// A. 3팀 순환 동률 정렬 검증 (A beat B, B beat C, C beat A)
	wins := [10]int{30, 30, 30, 25, 25, 20, 20, 15, 10, 5}
	var h2h [10][10]int
	// Team 0 beat Team 1 (4-2)
	h2h[0][1] = 4
	h2h[1][0] = 2
	// Team 1 beat Team 2 (4-2)
	h2h[1][2] = 4
	h2h[2][1] = 2
	// Team 2 beat Team 0 (4-2)
	h2h[2][0] = 4
	h2h[0][2] = 2

	teamProjs := make([]domain.TeamProjectionResult, 10)
	teamProjs[0] = domain.TeamProjectionResult{TeamID: "0", ProjectedNetRating: 3.5, ProjectedPPG: 82.0}
	teamProjs[1] = domain.TeamProjectionResult{TeamID: "1", ProjectedNetRating: 2.5, ProjectedPPG: 80.0}
	teamProjs[2] = domain.TeamProjectionResult{TeamID: "2", ProjectedNetRating: 1.5, ProjectedPPG: 78.0}

	order := rankTeamsInSimulation(wins, h2h, teamProjs)

	// 3팀 순환 시 miniWins는 각각 6승씩(4+2)으로 동일 -> NetRating으로 동률이 결정론적으로 해소되어야 함
	// Team 0 (NetRating 3.5) > Team 1 (2.5) > Team 2 (1.5)
	if order[0] != 0 || order[1] != 1 || order[2] != 2 {
		t.Fatalf("expected tie-breaker order [0, 1, 2], got [%d, %d, %d]", order[0], order[1], order[2])
	}

	// B. 소표본(N=10) 분위수 0승 버그 검증
	aggWinCounts := [10][55]int{}
	// Team 0: 모든 10번의 시뮬레이션에서 35승 기록
	aggWinCounts[0][35] = 10
	fSims := 10.0

	p05Target := int(math.Max(1, math.Ceil(fSims*0.05)))
	p05Val := -1
	cum := 0
	for w := 0; w < 55; w++ {
		cum += aggWinCounts[0][w]
		if cum >= p05Target && p05Val == -1 {
			p05Val = w
		}
	}
	if p05Val != 35 {
		t.Fatalf("expected 5th percentile to be 35, got %d", p05Val)
	}
}

// 6. 신규 선수 백테스트 사전 예측 전환 및 미래 정보 누수 차단 테스트
func TestBacktestColdStart_NoFutureLeakageAndEvaluatesNonPlayers(t *testing.T) {
	p := params(t)
	d := dataset()

	// 1. 기존 학습 선수 p
	// 2. 신규 루키 (실제 출전자): r_active (드래프트 1순위)
	d.Players["r_active"] = domain.PlayerInfo{ID: "r_active", Name: "루키1"}
	// 3. 신규 루키 (실제 미출전자): r_inactive (드래프트 8순위)
	d.Players["r_inactive"] = domain.PlayerInfo{ID: "r_inactive", Name: "루키2"}
	// 4. 은퇴 선수 (컨텍스트 없음): r_retired
	d.Players["r_retired"] = domain.PlayerInfo{ID: "r_retired", Name: "은퇴선수"}

	// 2025년 실제 성적 주입
	d.Stats["r_active"] = map[int]domain.SeasonStats{
		2025: {PlayerID: "r_active", Season: 2025, GP: 30, Points: 300, Minutes: 600},
	}
	// r_inactive는 2025년에 출전하지 않음 (GP: 0)
	d.Stats["r_inactive"] = map[int]domain.SeasonStats{
		2025: {PlayerID: "r_inactive", Season: 2025, GP: 0, Points: 0, Minutes: 0},
	}

	fake := &fakeContextRepo{
		d: d,
		contexts: map[string]domain.SeasonContext{
			"r_active": {
				PlayerID:     "r_active",
				TargetSeason: 2025,
				TeamID:       "A",
				Rookie:       true,
				DraftPick:    1,
				Source:       "DRAFT",
				KnownAt:      time.Date(2025, 9, 1, 0, 0, 0, 0, time.UTC),
			},
			"r_inactive": {
				PlayerID:     "r_inactive",
				TargetSeason: 2025,
				TeamID:       "A",
				Rookie:       true,
				DraftPick:    8,
				Source:       "DRAFT",
				KnownAt:      time.Date(2025, 9, 1, 0, 0, 0, 0, time.UTC),
			},
		},
	}

	engine := NewMarcelEngine(fake, p)
	report, err := engine.BacktestSeason(context.Background(), 2025)
	if err != nil {
		t.Fatalf("BacktestSeason failed: %v", err)
	}

	unseenCohort, ok := report.Cohorts["cold_start_unseen_players"]
	if !ok {
		t.Fatal("expected cold_start_unseen_players cohort in report")
	}

	// r_active와 r_inactive 2명 모두 포함되어야 함 (r_retired는 컨텍스트가 없으므로 제외)
	gpMetrics := unseenCohort["marcel"].Metrics["gp"]
	if gpMetrics.N != 2 {
		t.Fatalf("expected 2 candidates in cold_start_unseen_players (including 0 GP player), got N=%d", gpMetrics.N)
	}

	// active 선수 코호트에서는 1명(r_active)만 평가되어야 함
	activeCohort, ok := report.Cohorts["cold_start_active_players"]
	if !ok {
		t.Fatal("expected cold_start_active_players cohort in report")
	}
	actGPMetrics := activeCohort["marcel"].Metrics["gp"]
	if actGPMetrics.N != 1 {
		t.Fatalf("expected 1 active player in cold_start_active_players, got N=%d", actGPMetrics.N)
	}
}

// 7. 시뮬레이터 시드 고정 시 100% 동일 결과 재현 검증
func TestSimulationSeedReproducibility(t *testing.T) {
	engine, repo := setupTestEngine(t)
	defer repo.Close()

	ctx := context.Background()
	const seed int64 = 42
	const nSims = 500

	res1, err := engine.SimulateSeasonMonteCarloWithSeed(ctx, 2025, nSims, seed)
	if err != nil {
		t.Fatalf("sim 1 failed: %v", err)
	}
	res2, err := engine.SimulateSeasonMonteCarloWithSeed(ctx, 2025, nSims, seed)
	if err != nil {
		t.Fatalf("sim 2 failed: %v", err)
	}

	if len(res1.Teams) != len(res2.Teams) {
		t.Fatalf("teams length mismatch")
	}

	for i := range res1.Teams {
		t1 := res1.Teams[i]
		t2 := res2.Teams[i]

		if t1.TeamID != t2.TeamID {
			t.Errorf("team[%d] ID mismatch: %s vs %s", i, t1.TeamID, t2.TeamID)
		}
		if t1.ExpectedWins != t2.ExpectedWins {
			t.Errorf("team %s ExpectedWins mismatch: %.2f vs %.2f", t1.TeamID, t1.ExpectedWins, t2.ExpectedWins)
		}
		if t1.RegularSeasonWinnerProb != t2.RegularSeasonWinnerProb {
			t.Errorf("team %s RegularSeasonWinnerProb mismatch: %.2f vs %.2f", t1.TeamID, t1.RegularSeasonWinnerProb, t2.RegularSeasonWinnerProb)
		}
		if t1.WinInterval90 != t2.WinInterval90 {
			t.Errorf("team %s WinInterval90 mismatch: %v vs %v", t1.TeamID, t1.WinInterval90, t2.WinInterval90)
		}
	}
}
