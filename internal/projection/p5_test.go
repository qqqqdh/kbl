package projection

import (
	"context"
	"math"
	"testing"
)

func TestNormalCDF(t *testing.T) {
	// 1. Phi(0) = 0.5
	if math.Abs(normalCDF(0)-0.5) > 1e-9 {
		t.Errorf("expected normalCDF(0) == 0.5, got %f", normalCDF(0))
	}

	// 2. 대칭성: Phi(x) + Phi(-x) = 1.0
	for _, x := range []float64{0.1, 0.5, 1.0, 1.96, 2.58, 3.0} {
		sum := normalCDF(x) + normalCDF(-x)
		if math.Abs(sum-1.0) > 1e-9 {
			t.Errorf("symmetry failed for x=%f: sum=%f", x, sum)
		}
	}

	// 3. KBL 실측 HCA 파라미터 점검 (Margin = +1.25, Sigma = 12.90)
	zHCA := 1.25 / 12.90
	probHCA := normalCDF(zHCA)
	if probHCA < 0.535 || probHCA > 0.545 {
		t.Errorf("expected HCA win prob around 0.539, got %f", probHCA)
	}

	// 4. 극한값 점검
	if normalCDF(10.0) < 0.99999 || normalCDF(-10.0) > 0.00001 {
		t.Errorf("extreme normalCDF values incorrect: %f, %f", normalCDF(10.0), normalCDF(-10.0))
	}
}

func TestSimulateGame_MatchupAndHCA(t *testing.T) {
	engine, repo := setupTestEngine(t)
	defer repo.Close()

	ctx := context.Background()

	// 1. 동일 구단 경기 시뮬레이션 불가 에러 검증
	_, err := engine.SimulateGame(ctx, "55", "55", 2025, false)
	if err == nil {
		t.Errorf("expected error for same home and away team")
	}

	// 2. 홈경기 시뮬레이션 (서울 SK vs 부산 KCC)
	resHome, err := engine.SimulateGame(ctx, "55", "60", 2025, false)
	if err != nil {
		t.Fatalf("SimulateGame home failed: %v", err)
	}

	if resHome.HomeTeamID != "55" || resHome.AwayTeamID != "60" {
		t.Errorf("unexpected team IDs: home=%s away=%s", resHome.HomeTeamID, resHome.AwayTeamID)
	}
	if math.Abs((resHome.HomeWinProbability+resHome.AwayWinProbability)-1.0) > 0.002 {
		t.Errorf("win probabilities must sum to 1.0, got %.3f + %.3f", resHome.HomeWinProbability, resHome.AwayWinProbability)
	}
	if math.Abs(resHome.ExpectedMargin-(resHome.ExpectedHomeScore-resHome.ExpectedAwayScore)) > 0.2 {
		t.Errorf("margin mismatch: %.1f vs (%.1f - %.1f)", resHome.ExpectedMargin, resHome.ExpectedHomeScore, resHome.ExpectedAwayScore)
	}
	if math.Abs(resHome.RecommendedSpread - (-resHome.ExpectedMargin)) > 0.1 {
		t.Errorf("spread mismatch: %.1f vs %.1f", resHome.RecommendedSpread, -resHome.ExpectedMargin)
	}
	if math.Abs(resHome.OverUnderLine-resHome.ExpectedTotalScore) > 0.1 {
		t.Errorf("over-under mismatch: %.1f vs %.1f", resHome.OverUnderLine, resHome.ExpectedTotalScore)
	}
	if len(resHome.KeyMatchups) == 0 {
		t.Errorf("expected non-empty key matchups")
	}

	// 3. 중립 구장(Neutral Site) 시뮬레이션 비교
	resNeutral, err := engine.SimulateGame(ctx, "55", "60", 2025, true)
	if err != nil {
		t.Fatalf("SimulateGame neutral failed: %v", err)
	}

	// 중립 구장에서는 홈 어드밴티지(+1.25점)가 제거되므로 홈 예상 득점 및 홈 승률이 낮아져야 함
	if resNeutral.ExpectedHomeScore >= resHome.ExpectedHomeScore {
		t.Errorf("neutral home score should be less than home score: %.1f vs %.1f", resNeutral.ExpectedHomeScore, resHome.ExpectedHomeScore)
	}
	if resNeutral.HomeWinProbability >= resHome.HomeWinProbability {
		t.Errorf("neutral home win prob should be less than home win prob: %.3f vs %.3f", resNeutral.HomeWinProbability, resHome.HomeWinProbability)
	}
}

func TestSimulateSeasonMonteCarlo_Invariants(t *testing.T) {
	engine, repo := setupTestEngine(t)
	defer repo.Close()

	ctx := context.Background()

	const nSims = 2000
	res, err := engine.SimulateSeasonMonteCarlo(ctx, 2025, nSims)
	if err != nil {
		t.Fatalf("SimulateSeasonMonteCarlo failed: %v", err)
	}

	if res.TargetSeason != 2025 {
		t.Errorf("expected season 2025, got %d", res.TargetSeason)
	}
	if res.TotalSimulations != nSims {
		t.Errorf("expected %d sims, got %d", nSims, res.TotalSimulations)
	}
	if len(res.Teams) != 10 {
		t.Fatalf("expected 10 teams, got %d", len(res.Teams))
	}

	var sumWins float64
	var sumLosses float64
	var sumChampProb float64
	var sumByeProb float64
	var sumPlayoffProb float64

	for _, tm := range res.Teams {
		sumWins += tm.ExpectedWins
		sumLosses += tm.ExpectedLosses
		sumChampProb += tm.ChampionshipProb
		sumByeProb += tm.SemifinalsByeProb
		sumPlayoffProb += tm.PlayoffProb

		// 불변식 1: 90% 신뢰구간 유효성
		if tm.WinInterval90[0] > tm.ExpectedWins || tm.ExpectedWins > tm.WinInterval90[1] {
			t.Errorf("team %s expected wins %.1f outside interval [%.1f, %.1f]",
				tm.TeamID, tm.ExpectedWins, tm.WinInterval90[0], tm.WinInterval90[1])
		}

		// 불변식 2: 순위 확률 분포 합 = 100%
		var rankSum float64
		for _, p := range tm.RankDistribution {
			rankSum += p
		}
		if math.Abs(rankSum-100.0) > 1.0 {
			t.Errorf("team %s rank distribution sum mismatch: %.1f%%", tm.TeamID, rankSum)
		}

		// 불변식 3: 구단당 경기수 합 = 54경기
		if math.Abs((tm.ExpectedWins+tm.ExpectedLosses)-54.0) > 0.5 {
			t.Errorf("team %s wins + losses != 54: %.1f + %.1f", tm.TeamID, tm.ExpectedWins, tm.ExpectedLosses)
		}
	}

	// 불변식 4: 리그 총 승수 = 270승 (54경기 x 10팀 / 2)
	if math.Abs(sumWins-270.0) > 2.0 {
		t.Errorf("league total wins must equal 270, got %.1f", sumWins)
	}
	if math.Abs(sumLosses-270.0) > 2.0 {
		t.Errorf("league total losses must equal 270, got %.1f", sumLosses)
	}

	// 불변식 5: 우승 확률 총합 = 100%
	if math.Abs(sumChampProb-100.0) > 1.5 {
		t.Errorf("league championship prob sum must equal 100%%, got %.1f%%", sumChampProb)
	}

	// 불변식 6: 4강 직행(1~2위) 확률 총합 = 200%
	if math.Abs(sumByeProb-200.0) > 2.0 {
		t.Errorf("league semifinals bye prob sum must equal 200%%, got %.1f%%", sumByeProb)
	}

	// 불변식 7: 6강 플레이오프(1~6위) 확률 총합 = 600%
	if math.Abs(sumPlayoffProb-600.0) > 3.0 {
		t.Errorf("league playoff prob sum must equal 600%%, got %.1f%%", sumPlayoffProb)
	}
}
