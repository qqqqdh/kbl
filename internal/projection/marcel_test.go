package projection

import (
	"context"
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	"math"
	"testing"
	"time"
)

type fakeRepo struct{ d domain.Dataset }

func (f *fakeRepo) LoadDataset(_ context.Context, years []int) (domain.Dataset, error) {
	d := domain.Dataset{Seasons: map[int]domain.Season{}, Players: f.d.Players, Stats: map[string]map[int]domain.SeasonStats{}, Teams: map[int]map[string]domain.TeamSeason{}}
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
func (f *fakeRepo) GetContext(context.Context, string, int, time.Time) (domain.SeasonContext, error) {
	return domain.SeasonContext{}, nil
}
func dataset() domain.Dataset {
	d := domain.Dataset{Seasons: map[int]domain.Season{}, Players: map[string]domain.PlayerInfo{"p": {ID: "p", BirthDate: "1990-10-02"}}, Stats: map[string]map[int]domain.SeasonStats{"p": {}}, Teams: map[int]map[string]domain.TeamSeason{}}
	for y := 2022; y <= 2025; y++ {
		d.Seasons[y] = domain.Season{Year: y, Complete: true}
		d.Teams[y] = map[string]domain.TeamSeason{"A": {TeamID: "A", Games: 54, Minutes: 10800, Possessions: 4000}, "B": {TeamID: "B", Games: 54, Minutes: 10800, Possessions: 5000}}
		d.Stats["p"][y] = domain.SeasonStats{PlayerID: "p", Name: "P", Season: y, TeamID: "A", Position: "GD", PlayerKind: "0", GP: 50, TeamGames: 54, Minutes: 1500, Points: 700, REB: 200, AST: 250, STL: 60, BLK: 10, TOV: 100, FGA: 600, FGM: 250, FG3A: 200, FG3M: 80, FTA: 150, FTM: 120, Possessions: 2800, UsageDenominator: 2900, LastGame: time.Date(y+1, 4, 1, 0, 0, 0, 0, time.UTC)}
	}
	return d
}
func params(t *testing.T) *config.Params {
	t.Helper()
	p, err := config.LoadParams("../../configs/projection_params.json")
	if err != nil {
		t.Fatal(err)
	}
	return p
}
func TestHoldoutDoesNotAffectPredictions(t *testing.T) {
	f := &fakeRepo{dataset()}
	e := NewMarcelEngine(f, params(t))
	a, err := e.BacktestSeason(context.Background(), 2025)
	if err != nil {
		t.Fatal(err)
	}
	s := f.d.Stats["p"][2025]
	s.Points = 5000
	s.TeamID = "FUTURE"
	s.PlayerKind = "1"
	s.Position = "C"
	f.d.Stats["p"][2025] = s
	b, err := e.BacktestSeason(context.Background(), 2025)
	if err != nil {
		t.Fatal(err)
	}
	if a.Players[0].Predictions["marcel"] != b.Players[0].Predictions["marcel"] || a.TrainingDataHash != b.TrainingDataHash {
		t.Fatal("target leaked into training")
	}
	if a.Models["marcel"].Metrics["ppg"].MAE == b.Models["marcel"].Metrics["ppg"].MAE {
		t.Fatal("target change did not affect evaluation")
	}
}
func TestBaselinesAndSignedImprovement(t *testing.T) {
	h := map[int]domain.SeasonStats{}
	for i, y := range []int{2022, 2023, 2024} {
		h[y] = domain.SeasonStats{GP: 10, Points: (i + 1) * 100, Minutes: 100}
	}
	b := baselines(h, 2025)
	if b["carryover"].PPG != 30 || b["mean_3yr"].PPG != 20 || math.Abs(b["naive_marcel"].PPG-260.0/12) > 1e-9 {
		t.Fatalf("wrong baselines: %+v", b)
	}
	row := domain.PlayerEvaluation{Actual: domain.PredictionValues{GP: 1, PPG: 10}, Predictions: map[string]domain.PredictionValues{"marcel": {PPG: 14}, "carryover": {PPG: 12}}}
	m := evaluate([]domain.PlayerEvaluation{row}, func(domain.PlayerEvaluation) bool { return true }, true)
	if m["marcel"].PPGImprovementPct == nil || *m["marcel"].PPGImprovementPct != -100 {
		t.Fatal("worse models must report negative improvement")
	}
}
func TestAgeTeamAndEvidence(t *testing.T) {
	d := dataset()
	e := NewMarcelEngine(&fakeRepo{d}, params(t))
	a, err := e.project(d, "p", 2025, domain.SeasonContext{})
	if err != nil {
		t.Fatal(err)
	}
	if *a.AgeAtSeason != 34 {
		t.Fatalf("birthday boundary: %d", *a.AgeAtSeason)
	}
	b, err := e.project(d, "p", 2025, domain.SeasonContext{TeamID: "B"})
	if err != nil {
		t.Fatal(err)
	}
	if b.ProjectedPPG == a.ProjectedPPG || b.Metadata.ProjectedTeamPace <= a.Metadata.ProjectedTeamPace {
		t.Fatal("team scenario only changed label")
	}
	c, err := e.project(d, "p", 2025, domain.SeasonContext{InjuryRisk: true})
	if err != nil {
		t.Fatal(err)
	}
	if c.ProjectedGP >= a.ProjectedGP || c.ProjectedMPG != a.ProjectedMPG || c.ProjectedPPG != a.ProjectedPPG {
		t.Fatal("injury must affect GP only")
	}
	if _, err = e.project(d, "missing", 2025, domain.SeasonContext{}); err != ErrNoHistory {
		t.Fatal("unknown player silently treated as rookie")
	}
	if _, err = e.project(d, "p", 2025, domain.SeasonContext{KnownAt: time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC)}); err == nil {
		t.Fatal("future context accepted")
	}
	if a.PPGIntervals != nil || a.Metadata.ResidualSampleSize != 0 {
		t.Fatal("fabricated prediction interval")
	}
}
