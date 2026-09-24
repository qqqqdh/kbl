package projection

import (
	"math"
	"testing"
	"time"

	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
)

func TestP2_ConformalQuantilesAndClamping(t *testing.T) {
	params := &config.Params{}
	params.Intervals.StarterMPGThreshold = 20.0
	params.Intervals.MinTierSamples = 5
	params.Intervals.Method = "conformal_empirical_quantile"

	// Create 10 residuals: errors from -5 to +4
	residuals := []PlayerResidual{}
	for i := 0; i < 10; i++ {
		errVal := float64(i - 5) // -5, -4, -3, -2, -1, 0, 1, 2, 3, 4
		residuals = append(residuals, PlayerResidual{
			PlayerID:     "p",
			Season:       2024,
			ProjectedMPG: 25.0, // Starter
			ActualPPG:    10.0 + errVal,
			PredictedPPG: 10.0,
			ActualRPG:    5.0 + errVal*0.5,
			PredictedRPG: 5.0,
			ActualAPG:    3.0 + errVal*0.3,
			PredictedAPG: 3.0,
		})
	}

	calibrator := NewConformalCalibratorFromResiduals(params, residuals)
	if calibrator.SampleSize() != 10 {
		t.Fatalf("expected sample size 10, got %d", calibrator.SampleSize())
	}

	// Test starter prediction intervals
	iv80 := calibrator.Intervals("ppg", 2.0, 25.0)
	if iv80 == nil {
		t.Fatal("expected non-nil intervals")
	}

	// Since predVal is 2.0 and lower quantile error is negative (around -4.1), lower bound must clamp to 0.0
	if iv80.Interval50.Lower < 0.0 {
		t.Fatalf("expected lower 50 clamped >= 0, got %f", iv80.Interval50.Lower)
	}
	if iv80.Interval80.Lower < 0.0 {
		t.Fatalf("expected lower bound clamped >= 0, got %f", iv80.Interval80.Lower)
	}
	if iv80.Interval90.Lower < 0.0 {
		t.Fatalf("expected lower 90 clamped >= 0, got %f", iv80.Interval90.Lower)
	}
	if iv80.Interval50.Upper <= iv80.Interval50.Lower {
		t.Fatalf("upper 50 bound (%f) must exceed lower bound (%f)", iv80.Interval50.Upper, iv80.Interval50.Lower)
	}
	if iv80.Interval80.Upper <= iv80.Interval80.Lower {
		t.Fatalf("upper bound (%f) must exceed lower bound (%f)", iv80.Interval80.Upper, iv80.Interval80.Lower)
	}

	// Nested hierarchy: Interval50 width <= Interval80 width <= Interval90 width
	w50 := iv80.Interval50.Upper - iv80.Interval50.Lower
	w80 := iv80.Interval80.Upper - iv80.Interval80.Lower
	w90 := iv80.Interval90.Upper - iv80.Interval90.Lower
	if w50 > w80 || w80 > w90 {
		t.Fatalf("expected nested widths w50 (%f) <= w80 (%f) <= w90 (%f)", w50, w80, w90)
	}
}

func TestP2_StarterVsBenchStratification(t *testing.T) {
	params := &config.Params{}
	params.Intervals.StarterMPGThreshold = 20.0
	params.Intervals.MinTierSamples = 5

	residuals := []PlayerResidual{}
	// Starters have larger variance (-6 to +6)
	for i := 0; i < 10; i++ {
		errVal := float64(i-5) * 1.2
		residuals = append(residuals, PlayerResidual{
			ProjectedMPG: 28.0,
			ActualPPG:    15.0 + errVal,
			PredictedPPG: 15.0,
		})
	}
	// Bench players have smaller variance (-2 to +2)
	for i := 0; i < 10; i++ {
		errVal := float64(i-5) * 0.4
		residuals = append(residuals, PlayerResidual{
			ProjectedMPG: 12.0,
			ActualPPG:    5.0 + errVal,
			PredictedPPG: 5.0,
		})
	}

	calibrator := NewConformalCalibratorFromResiduals(params, residuals)

	starterIV := calibrator.Intervals("ppg", 15.0, 25.0)
	benchIV := calibrator.Intervals("ppg", 5.0, 10.0)

	starterWidth := starterIV.Interval80.Upper - starterIV.Interval80.Lower
	benchWidth := benchIV.Interval80.Upper - benchIV.Interval80.Lower

	if benchWidth >= starterWidth {
		t.Fatalf("bench interval width (%f) should be narrower than starter interval width (%f)", benchWidth, starterWidth)
	}
}

func TestP2_GameScoreCalculationAndPer40(t *testing.T) {
	s := domain.SeasonStats{
		PlayerID:      "p1",
		GP:            10,
		Minutes:       200.0,
		Points:        120,
		FGM:           45,
		FGA:           100,
		FG3M:          10,
		FG3A:          30,
		FTM:           20,
		FTA:           25,
		ORB:           15,
		DRB:           35,
		REB:           50,
		AST:           30,
		STL:           10,
		BLK:           5,
		TOV:           15,
		PF:            20,
		Possessions:   380.0,
		UsageDenominator: 400.0,
	}

	adv := historical(s)
	// PTS(120) + 0.4*FGM(18) - 0.7*FGA(70) - 0.4*(FTA-FTM)(2) + 0.7*ORB(10.5) + 0.3*DRB(10.5) + STL(10) + 0.7*AST(21) + 0.7*BLK(3.5) - 0.4*PF(8) - TOV(15)
	// = 120 + 18 - 70 - 2 + 10.5 + 10.5 + 10 + 21 + 3.5 - 8 - 15 = 98.5
	// Per game = 98.5 / 10 = 9.85
	// Per 40 min = 40 * 98.5 / 200 = 19.7
	if math.Abs(adv.GameScore-9.85) > 1e-4 {
		t.Fatalf("expected GameScore 9.85, got %f", adv.GameScore)
	}
	if math.Abs(adv.GameScorePer40-19.7) > 1e-4 {
		t.Fatalf("expected GameScorePer40 19.7, got %f", adv.GameScorePer40)
	}
}

func TestP2_ZeroSampleFallbackGuard(t *testing.T) {
	params := &config.Params{}
	calibrator := NewConformalCalibratorFromResiduals(params, nil)
	if calibrator.SampleSize() != 0 {
		t.Fatalf("expected 0 sample size, got %d", calibrator.SampleSize())
	}
	if calibrator.Intervals("ppg", 10.0, 25.0) != nil {
		t.Fatal("expected nil intervals for empty calibrator")
	}

	// Empty calibrator engine check
	e := NewMarcelEngine(nil, params)
	d := domain.Dataset{
		Seasons: map[int]domain.Season{2022: {Complete: true}, 2023: {Complete: true}, 2024: {Complete: true}},
		Players: map[string]domain.PlayerInfo{"p": {ID: "p", BirthDate: "1995-01-01"}},
		Stats: map[string]map[int]domain.SeasonStats{
			"p": {
				2024: {PlayerID: "p", GP: 50, TeamGames: 54, Minutes: 1000, Points: 500, Possessions: 2000, UsageDenominator: 2000, LastGame: time.Date(2025, 4, 1, 0, 0, 0, 0, time.UTC)},
			},
		},
		Teams: map[int]map[string]domain.TeamSeason{
			2024: {"A": {TeamID: "A", Games: 54, Minutes: 2160, Possessions: 4000}},
		},
	}
	res, err := e.project(d, "p", 2025, domain.SeasonContext{TeamID: "A"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if res.PPGIntervals != nil || res.Metadata.ResidualSampleSize != 0 {
		t.Fatal("intervals should remain uncalibrated when no calibrator is supplied")
	}
}
