package metrics

import (
	"testing"
	"time"

	"github.com/kbl-analytics/kbl/internal/domain"
)

func TestCalculator_ZeroDivisionGuards(t *testing.T) {
	calc := NewCalculator()

	// 1. 슈팅 시도가 0인 경우 (벤치 수비 전용 선수)
	zeroShotBox := domain.GameBoxScore{
		Points:        0,
		FGA:           0,
		FGM:           0,
		FTA:           0,
		FTM:           0,
		MinutesPlayed: 5.0,
		TOV:           0,
		AST:           2,
	}

	teamBox := domain.TeamBoxScore{
		TotalMinutes: 200.0,
		FGA:          60,
		FTA:          20,
		TOV:          12,
		ORB:          10,
	}

	ctx := domain.MetricContext{
		PlayerBox: zeroShotBox,
		TeamBox:   teamBox,
	}

	res := calc.CalculateAdvancedMetrics(ctx)

	if res.TSPercentage != 0.0 {
		t.Errorf("expected TS%% to be 0.0, got %f", res.TSPercentage)
	}
	if res.EFGPercentage != 0.0 {
		t.Errorf("expected eFG%% to be 0.0, got %f", res.EFGPercentage)
	}
	if res.ASTtoTORatio != 2.0 {
		t.Errorf("expected AST/TO to clamp TOV to 1.0 giving 2.0, got %f", res.ASTtoTORatio)
	}
}

func TestCalculator_NormalMetrics(t *testing.T) {
	calc := NewCalculator()

	playerBox := domain.GameBoxScore{
		GameID:        "2024_01_001",
		Season:        2024,
		GameDate:      time.Now(),
		PlayerID:      "p1",
		MinutesPlayed: 30.0,
		Points:        20,
		FGA:           14,
		FGM:           7,
		FG3A:          6,
		FG3M:          3,
		FTA:           4,
		FTM:           3,
		TRB:           5,
		AST:           6,
		STL:           2,
		BLK:           1,
		TOV:           2,
		PF:            3,
	}

	teamBox := domain.TeamBoxScore{
		TotalMinutes: 200.0,
		FGA:          70,
		FTA:          20,
		ORB:          12,
		TOV:          14,
	}

	ctx := domain.MetricContext{
		PlayerBox: playerBox,
		TeamBox:   teamBox,
	}

	res := calc.CalculateAdvancedMetrics(ctx)

	// TS% = 20 / (2 * (14 + 0.44*4)) = 20 / (2 * 15.76) = 20 / 31.52 ≈ 0.6345
	if res.TSPercentage < 0.63 || res.TSPercentage > 0.64 {
		t.Errorf("unexpected TS%%: %f", res.TSPercentage)
	}

	// eFG% = (7 + 0.5*3) / 14 = 8.5 / 14 ≈ 0.6071
	if res.EFGPercentage < 0.60 || res.EFGPercentage > 0.61 {
		t.Errorf("unexpected eFG%%: %f", res.EFGPercentage)
	}

	// AST/TO = 6 / 2 = 3.0
	if res.ASTtoTORatio != 3.0 {
		t.Errorf("expected AST/TO 3.0, got %f", res.ASTtoTORatio)
	}

	// RatePerMinPTS = 20 / 30 = 0.6667
	if res.RatePerMinPTS < 0.66 || res.RatePerMinPTS > 0.67 {
		t.Errorf("unexpected RatePerMinPTS: %f", res.RatePerMinPTS)
	}
}
