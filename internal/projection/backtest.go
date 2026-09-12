package projection

import (
	"context"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/domain"
	"math"
	"time"
)

var modelNames = []string{"marcel", "mean_3yr", "carryover", "naive_marcel"}

func values(p domain.PlayerProjectionResult) domain.PredictionValues {
	return domain.PredictionValues{GP: p.ProjectedGP, MPG: p.ProjectedMPG, PPG: p.ProjectedPPG, RPG: p.ProjectedRPG, APG: p.ProjectedAPG, SPG: p.ProjectedSPG, BPG: p.ProjectedBPG, FG3M: p.Projected3PM, TotalPTS: p.ProjectedTotalPTS}
}
func observed(s domain.SeasonStats) domain.PredictionValues {
	gp := float64(s.GP)
	return domain.PredictionValues{GP: gp, MPG: s.MPG(), PPG: div(float64(s.Points), gp), RPG: div(float64(s.REB), gp), APG: div(float64(s.AST), gp), SPG: div(float64(s.STL), gp), BPG: div(float64(s.BLK), gp), FG3M: div(float64(s.FG3M), gp), TotalPTS: float64(s.Points)}
}
func valueMap(v domain.PredictionValues) map[string]float64 {
	return map[string]float64{"gp": v.GP, "mpg": v.MPG, "ppg": v.PPG, "rpg": v.RPG, "apg": v.APG, "spg": v.SPG, "bpg": v.BPG, "3pm": v.FG3M, "total_pts": v.TotalPTS}
}
func plus(a, b domain.PredictionValues, w float64) domain.PredictionValues {
	return domain.PredictionValues{GP: a.GP + b.GP*w, MPG: a.MPG + b.MPG*w, PPG: a.PPG + b.PPG*w, RPG: a.RPG + b.RPG*w, APG: a.APG + b.APG*w, SPG: a.SPG + b.SPG*w, BPG: a.BPG + b.BPG*w, FG3M: a.FG3M + b.FG3M*w, TotalPTS: a.TotalPTS + b.TotalPTS*w}
}

// Missing seasons after debut count as zero GP but not as a defined per-game mean.
// Carryover is strictly T-1, including zero when no appearance exists then.
func baselines(h map[int]domain.SeasonStats, target int) map[string]domain.PredictionValues {
	out := map[string]domain.PredictionValues{"carryover": observed(h[target-1])}
	var mean, weighted domain.PredictionValues
	var n, wSum, gpWeight, gpTotal float64
	first := target
	for _, y := range TrainingYears(target) {
		if h[y].GP > 0 && first == target {
			first = y
		}
	}
	for _, y := range TrainingYears(target) {
		s := h[y]
		w := float64(y - (target - 3) + 3)
		if y >= first {
			gpWeight += w
			gpTotal += float64(s.GP) * w
		}
		if s.GP == 0 {
			continue
		}
		v := observed(s)
		mean = plus(mean, v, 1)
		weighted = plus(weighted, v, w)
		n++
		wSum += w
	}
	mean = plus(domain.PredictionValues{}, mean, div(1, n))
	weighted = plus(domain.PredictionValues{}, weighted, div(1, wSum))
	if first < target {
		var gp float64
		for y := first; y < target; y++ {
			gp += float64(h[y].GP)
		}
		mean.GP = gp / float64(target-first)
	}
	weighted.GP = div(gpTotal, gpWeight)
	mean.TotalPTS = mean.GP * mean.PPG
	weighted.TotalPTS = weighted.GP * weighted.PPG
	out["mean_3yr"] = mean
	out["naive_marcel"] = weighted
	return out
}
func evaluate(rows []domain.PlayerEvaluation, filter func(domain.PlayerEvaluation) bool, conditional bool) map[string]domain.ModelEvaluation {
	result := map[string]domain.ModelEvaluation{}
	for _, name := range modelNames {
		metrics := map[string]domain.ErrorMetrics{}
		for _, row := range rows {
			if !filter(row) {
				continue
			}
			pred, ok := row.Predictions[name]
			if !ok {
				continue
			}
			actual := valueMap(row.Actual)
			for key, p := range valueMap(pred) {
				if conditional && row.Actual.GP == 0 && key != "gp" && key != "total_pts" {
					continue
				}
				err := p - actual[key]
				m := metrics[key]
				m.N++
				m.MAE += math.Abs(err)
				m.RMSE += err * err
				m.Bias += err
				if math.Abs(err) <= 1 {
					m.Within1++
				}
				if math.Abs(err) <= 2 {
					m.Within2++
				}
				metrics[key] = m
			}
		}
		for key, m := range metrics {
			if m.N > 0 {
				n := float64(m.N)
				m.MAE /= n
				m.RMSE = math.Sqrt(m.RMSE / n)
				m.Bias /= n
				m.Within1 = 100 * m.Within1 / n
				m.Within2 = 100 * m.Within2 / n
			}
			metrics[key] = m
		}
		result[name] = domain.ModelEvaluation{Metrics: metrics}
	}
	base := result["carryover"].Metrics["ppg"].MAE
	if base > 0 {
		for name, m := range result {
			v := 100 * (base - m.Metrics["ppg"].MAE) / base
			m.PPGImprovementPct = &v
			result[name] = m
		}
	}
	return result
}
func (e *MarcelEngine) BacktestSeason(ctx context.Context, target int) (domain.BacktestReport, error) {
	report := domain.BacktestReport{TargetSeason: target, TrainingSeasons: TrainingYears(target), Cutoff: e.cutoff(target), GeneratedAt: time.Now().UTC(), ModelVersion: ModelVersion, ParamsHash: Hash(e.params), Players: []domain.PlayerEvaluation{}}
	// Target rows are not present in the dataset supplied to project/prior/baselines.
	train, err := e.repo.LoadDataset(ctx, TrainingYears(target))
	if err != nil {
		return report, err
	}
	if err = validateTraining(train, target); err != nil {
		return report, err
	}
	report.TrainingDataHash = Hash(train)
	// P2: Conformal empirical calibration using pre-target holdout seasons (strictly < target)
	if e.calibrator == nil {
		cal, err := CalibrateHoldouts(ctx, e.repo, e.params, target)
		if err == nil {
			e.calibrator = cal
		}
	}

	ids := sortedIDs(train)
	predictions := map[string]domain.PlayerProjectionResult{}
	for _, id := range ids {
		c, err := e.repo.GetContext(ctx, id, target, e.cutoff(target))
		if err != nil {
			return report, err
		}
		p, err := e.project(train, id, target, c)
		if err != nil {
			return report, fmt.Errorf("project %s: %w", id, err)
		}
		predictions[id] = p
	}
	actual, err := e.repo.LoadDataset(ctx, []int{target})
	if err != nil {
		return report, err
	}
	if s, ok := actual.Seasons[target]; !ok || !s.Complete {
		return report, fmt.Errorf("test season %d is not completely ingested", target)
	}
	report.ActivePlayers = len(actual.Stats)
	for id := range actual.Stats {
		if _, ok := predictions[id]; !ok {
			report.UnseenPlayers++
		}
	}
	hits80 := 0
	hits90 := 0
	for _, id := range ids {
		p := predictions[id]
		a := actual.Stats[id][target]
		preds := baselines(train.Stats[id], target)
		preds["marcel"] = values(p)
		count := 0
		minutes := 0.0
		for _, y := range TrainingYears(target) {
			s := train.Stats[id][y]
			if s.GP > 0 {
				count++
			}
			minutes += s.Minutes
		}
		if a.GP == 0 {
			report.NoTargetGames++
		} else {
			report.ReturningPlayers++
			if p.PPGIntervals != nil {
				actPPG := float64(a.Points) / float64(a.GP)
				if actPPG >= p.PPGIntervals.Interval80.Lower && actPPG <= p.PPGIntervals.Interval80.Upper {
					hits80++
				}
				if actPPG >= p.PPGIntervals.Interval90.Lower && actPPG <= p.PPGIntervals.Interval90.Upper {
					hits90++
				}
			}
		}
		report.Players = append(report.Players, domain.PlayerEvaluation{PlayerID: id, Name: p.PlayerName, TrainingSeasons: count, TrainingMinutes: minutes, Actual: observed(a), Predictions: preds, Flags: p.Metadata.StatusFlags})
	}
	report.SamplePlayers = report.ReturningPlayers
	if report.ReturningPlayers > 0 {
		report.Coverage80Pct = 100.0 * float64(hits80) / float64(report.ReturningPlayers)
		report.Coverage90Pct = 100.0 * float64(hits90) / float64(report.ReturningPlayers)
	}
	report.Models = evaluate(report.Players, func(r domain.PlayerEvaluation) bool { return r.Actual.GP > 0 }, true)

	// P1-2: Evaluate Cold-Start for unseen players
	coldStartPlayers := []domain.PlayerEvaluation{}
	for id, sMap := range actual.Stats {
		if _, ok := predictions[id]; !ok {
			a := sMap[target]
			if a.GP > 0 {
				c, _ := e.repo.GetContext(ctx, id, target, e.cutoff(target))
				c.Rookie = true
				if c.PlayerKind == "" {
					c.PlayerKind = a.PlayerKind
				}
				if c.Position == "" {
					c.Position = a.Position
				}
				p, err := e.project(train, id, target, c)
				if err == nil {
					preds := map[string]domain.PredictionValues{
						"marcel": values(p),
					}
					coldStartPlayers = append(coldStartPlayers, domain.PlayerEvaluation{
						PlayerID:        id,
						Name:            p.PlayerName,
						TrainingSeasons: 0,
						TrainingMinutes: 0,
						Actual:          observed(a),
						Predictions:     preds,
						Flags:           p.Metadata.StatusFlags,
					})
				}
			}
		}
	}

	report.Cohorts = map[string]map[string]domain.ModelEvaluation{
		"all_training_players":      evaluate(report.Players, func(r domain.PlayerEvaluation) bool { return true }, true),
		"three_seasons_history":     evaluate(report.Players, func(r domain.PlayerEvaluation) bool { return r.Actual.GP > 0 && r.TrainingSeasons == 3 }, true),
		"training_minutes_600_plus": evaluate(report.Players, func(r domain.PlayerEvaluation) bool { return r.Actual.GP > 0 && r.TrainingMinutes >= 600 }, true),
		"cold_start_unseen_players": evaluate(coldStartPlayers, func(r domain.PlayerEvaluation) bool { return r.Actual.GP > 0 }, true),
	}
	report.Notes = []string{
		"Regular season only. Season key is starting year. Forecast cutoff is the configured October reference date.",
		"Main per-game accuracy is conditional on players with historical AND target-season appearances; unseen target players are excluded and counted explicitly.",
		"All-training-player cohort includes zero GP and zero total points for players without target appearances; per-game metrics remain undefined and excluded for them.",
		"One final season is held out. Model parameters were fixed before observing its errors; this is not three rolling validation seasons.",
		"No target statistics, target team labels, future injury/transfer labels, or current profile team labels enter predictions.",
		"Birth dates are time-invariant attributes retrieved today. Historical records are the latest corrected snapshots, not contemporaneous archived vintages.",
		"Conformal prediction intervals (80% and 90%) are empirically calibrated using historical out-of-sample residuals strictly prior to the target season, stratified by Starter and Bench minutes tiers with zero look-ahead data leakage.",
	}
	return report, nil
}
