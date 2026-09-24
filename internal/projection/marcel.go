package projection

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	"github.com/kbl-analytics/kbl/internal/metrics"
	"math"
	"sort"
	"sync"
	"time"
)

const ModelVersion = "marcel-kbl-v2.0-holdout"

var ErrNoHistory = errors.New("no historical appearances; rookie status requires dated evidence")

type DataRepository interface {
	LoadDataset(context.Context, []int) (domain.Dataset, error)
	GetContext(context.Context, string, int, time.Time) (domain.SeasonContext, error)
}
type MarcelEngine struct {
	repo              DataRepository
	params            *config.Params
	calMu             sync.RWMutex
	calibrators       map[int]*ConformalCalibrator
	defaultCalibrator *ConformalCalibrator
}

func NewMarcelEngine(repo DataRepository, p *config.Params) *MarcelEngine {
	return &MarcelEngine{
		repo:        repo,
		params:      p,
		calibrators: make(map[int]*ConformalCalibrator),
	}
}

func (e *MarcelEngine) SetCalibrator(c *ConformalCalibrator) {
	e.calMu.Lock()
	defer e.calMu.Unlock()
	e.defaultCalibrator = c
	e.calibrators = make(map[int]*ConformalCalibrator)
}

func (e *MarcelEngine) Calibrator() *ConformalCalibrator {
	e.calMu.RLock()
	defer e.calMu.RUnlock()
	return e.defaultCalibrator
}

func (e *MarcelEngine) CalibratorForSeason(target int) *ConformalCalibrator {
	e.calMu.RLock()
	defer e.calMu.RUnlock()
	if c, ok := e.calibrators[target]; ok {
		return c
	}
	return e.defaultCalibrator
}

func (e *MarcelEngine) getOrCalibrate(ctx context.Context, target int) (*ConformalCalibrator, error) {
	e.calMu.RLock()
	if c, ok := e.calibrators[target]; ok {
		e.calMu.RUnlock()
		return c, nil
	}
	if e.defaultCalibrator != nil {
		e.calMu.RUnlock()
		return e.defaultCalibrator, nil
	}
	e.calMu.RUnlock()

	e.calMu.Lock()
	defer e.calMu.Unlock()
	if c, ok := e.calibrators[target]; ok {
		return c, nil
	}
	if e.defaultCalibrator != nil {
		return e.defaultCalibrator, nil
	}
	if e.repo == nil {
		return nil, nil
	}
	cal, err := CalibrateHoldouts(ctx, e.repo, e.params, target)
	if err == nil {
		e.calibrators[target] = cal
		return cal, nil
	}
	return nil, err
}

func Hash(v any) string {
	b, _ := json.Marshal(v)
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}
func TrainingYears(target int) []int { return []int{target - 3, target - 2, target - 1} }
func (e *MarcelEngine) cutoff(target int) time.Time {
	t, _ := time.Parse("2006-01-02", fmt.Sprintf("%d-%s", target, e.params.Model.AgeDate))
	return t
}
func (e *MarcelEngine) ProjectPlayer(ctx context.Context, id string, target int) (domain.PlayerProjectionResult, error) {
	return e.ProjectPlayerForTeam(ctx, id, target, "")
}
func (e *MarcelEngine) ProjectPlayerForTeam(ctx context.Context, id string, target int, team string) (domain.PlayerProjectionResult, error) {
	d, err := e.repo.LoadDataset(ctx, TrainingYears(target))
	if err != nil {
		return domain.PlayerProjectionResult{}, err
	}
	if err = validateTraining(d, target); err != nil {
		return domain.PlayerProjectionResult{}, err
	}
	c, err := e.repo.GetContext(ctx, id, target, e.cutoff(target))
	if err != nil {
		return domain.PlayerProjectionResult{}, err
	}
	_, _ = e.getOrCalibrate(ctx, target)
	if team != "" {
		if _, ok := d.Teams[target-1][team]; !ok {
			return domain.PlayerProjectionResult{}, fmt.Errorf("unknown target team %s", team)
		}
		c.TeamID = team
	}
	result, err := e.project(d, id, target, c)
	if team != "" && err == nil {
		result.Metadata.Limitations = append(result.Metadata.Limitations, "TARGET_TEAM_IS_USER_SCENARIO")
	}
	return result, err
}
func validateTraining(d domain.Dataset, target int) error {
	for _, y := range TrainingYears(target) {
		s, ok := d.Seasons[y]
		if !ok || !s.Complete {
			return fmt.Errorf("training season %d is not completely ingested", y)
		}
	}
	return nil
}
func ageOn(birthday string, day time.Time) *int {
	b, err := time.Parse("2006-01-02", birthday)
	if err != nil {
		return nil
	}
	age := day.Year() - b.Year()
	if day.Month() < b.Month() || (day.Month() == b.Month() && day.Day() < b.Day()) {
		age--
	}
	return &age
}
func clamp(v, lo, hi float64) float64 { return math.Max(lo, math.Min(v, hi)) }
func div(a, b float64) float64        { return metrics.SafeDiv(a, b, 0) }

type rates struct{ pts, reb, ast, stl, blk, tov, fga, fgm, fg3a, fg3m, fta, ftm float64 }

func ratesOf(s domain.SeasonStats) rates {
	return rates{float64(s.Points), float64(s.REB), float64(s.AST), float64(s.STL), float64(s.BLK), float64(s.TOV), float64(s.FGA), float64(s.FGM), float64(s.FG3A), float64(s.FG3M), float64(s.FTA), float64(s.FTM)}
}
func (a rates) scale(w float64) rates {
	return rates{a.pts * w, a.reb * w, a.ast * w, a.stl * w, a.blk * w, a.tov * w, a.fga * w, a.fgm * w, a.fg3a * w, a.fg3m * w, a.fta * w, a.ftm * w}
}
func (a rates) add(b rates) rates {
	return rates{a.pts + b.pts, a.reb + b.reb, a.ast + b.ast, a.stl + b.stl, a.blk + b.blk, a.tov + b.tov, a.fga + b.fga, a.fgm + b.fgm, a.fg3a + b.fg3a, a.fg3m + b.fg3m, a.fta + b.fta, a.ftm + b.ftm}
}

type pool struct {
	stats                      rates
	poss, min, gp, seasonCount float64
}

func (p pool) per100() rates { return p.stats.scale(div(100, p.poss)) }
func position(p string) string {
	switch p {
	case "GD", "G":
		return "G"
	case "FD", "F":
		return "F"
	case "C":
		return "C"
	}
	return "UNKNOWN"
}

// Historical position and nationality category only; Asia quota has its own pool.
func (e *MarcelEngine) prior(d domain.Dataset, target int, kind, pos string) pool {
	var exact, byKind, league pool
	add := func(p *pool, s domain.SeasonStats) {
		p.stats = p.stats.add(ratesOf(s))
		p.poss += s.Possessions
		p.min += s.Minutes
		p.gp += float64(s.GP)
		p.seasonCount++
	}
	for _, id := range sortedIDs(d) {
		for _, y := range TrainingYears(target) {
			s := d.Stats[id][y]
			if s.GP == 0 {
				continue
			}
			add(&league, s)
			if s.PlayerKind == kind {
				add(&byKind, s)
				if position(s.Position) == position(pos) {
					add(&exact, s)
				}
			}
		}
	}
	if exact.min >= e.params.Model.MinGroupMinutes {
		return exact
	}
	if byKind.min >= e.params.Model.MinGroupMinutes {
		return byKind
	}
	return league
}
func sortedIDs(d domain.Dataset) []string {
	ids := make([]string, 0, len(d.Stats))
	for id := range d.Stats {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	return ids
}
func leaguePace(d domain.Dataset, y int) float64 {
	var poss, min float64
	ids := []string{}
	for id := range d.Teams[y] {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, id := range ids {
		t := d.Teams[y][id]
		poss += t.Possessions
		min += t.Minutes
	}
	return div(poss, min/5) * 40
}
func (e *MarcelEngine) teamPace(d domain.Dataset, target int, team string, coachChange bool) float64 {
	recent := d.Teams[target-1][team].Pace()
	older := d.Teams[target-2][team].Pace()
	league := leaguePace(d, target-1)
	if recent == 0 {
		return league
	}
	if coachChange {
		w := e.params.Adjustments.CoachChangePaceReversion
		return recent*(1-w) + league*w
	}
	if older == 0 {
		return recent
	}
	return 0.7*recent + 0.3*older
}
func (e *MarcelEngine) ability(age int) float64 {
	if age <= 24 {
		return math.Pow(1+e.params.Aging.DevRateU24, float64(age-24))
	}
	if age > 30 {
		return math.Pow(1-e.params.Aging.DeclineRate31p, float64(age-30))
	}
	return 1
}
func (e *MarcelEngine) minutesAge(age int) float64 {
	if age > 30 {
		return math.Pow(1-e.params.Aging.MPGDecline31p, float64(age-30))
	}
	return 1
}
func historical(s domain.SeasonStats) domain.AdvancedStats {
	histGameScore := float64(s.Points) +
		0.4*float64(s.FGM) -
		0.7*float64(s.FGA) -
		0.4*float64(s.FTA-s.FTM) +
		0.7*float64(s.ORB) +
		0.3*float64(s.DRB) +
		float64(s.STL) +
		0.7*float64(s.AST) +
		0.7*float64(s.BLK) -
		0.4*float64(s.PF) -
		float64(s.TOV)
	gp := math.Max(1, float64(s.GP))
	return domain.AdvancedStats{
		TSPercentage:   div(float64(s.Points), 2*(float64(s.FGA)+0.44*float64(s.FTA))),
		EFGPercentage:  div(float64(s.FGM)+0.5*float64(s.FG3M), float64(s.FGA)),
		USGPercentage:  100 * div(float64(s.FGA)+0.44*float64(s.FTA)+float64(s.TOV), s.UsageDenominator),
		ASTtoTORatio:   div(float64(s.AST), math.Max(1, float64(s.TOV))),
		Per100PTS:      100 * div(float64(s.Points), s.Possessions),
		Per100REB:      100 * div(float64(s.REB), s.Possessions),
		Per100AST:      100 * div(float64(s.AST), s.Possessions),
		Per100STL:      100 * div(float64(s.STL), s.Possessions),
		Per100BLK:      100 * div(float64(s.BLK), s.Possessions),
		Per100TOV:      100 * div(float64(s.TOV), s.Possessions),
		RatePerMinPTS:  div(float64(s.Points), s.Minutes),
		GameScore:      div(histGameScore, gp),
		GameScorePer40: div(40.0*histGameScore, s.Minutes),
	}
}
func (e *MarcelEngine) project(d domain.Dataset, id string, target int, c domain.SeasonContext) (domain.PlayerProjectionResult, error) {
	var out domain.PlayerProjectionResult
	if !c.KnownAt.IsZero() && !c.KnownAt.Before(e.cutoff(target)) {
		return out, fmt.Errorf("future season context rejected")
	}
	var recent domain.SeasonStats
	history := d.Stats[id]
	first := target
	for _, y := range TrainingYears(target) {
		s := history[y]
		if s.GP > 0 {
			if first == target {
				first = y
			}
			recent = s
		}
	}
	if recent.GP == 0 && !c.Rookie && c.PlayerKind != "1" && c.PlayerKind != "2" {
		return out, ErrNoHistory
	}
	kind, pos, team := recent.PlayerKind, recent.Position, recent.TeamID
	if c.PlayerKind != "" {
		kind = c.PlayerKind
	}
	if c.Position != "" {
		pos = c.Position
	}
	if c.TeamID != "" {
		team = c.TeamID
	}
	prior := e.prior(d, target, kind, pos)
	if prior.poss <= 0 {
		return out, fmt.Errorf("no league prior data")
	}
	age := ageOn(d.Players[id].BirthDate, e.cutoff(target))
	flags := []string{}
	limitations := []string{"RETROSPECTIVE_CORRECTED_RECORDS_NOT_VINTAGE_SNAPSHOTS"}
	if age == nil {
		flags = append(flags, "FLAG_AGE_UNKNOWN")
		limitations = append(limitations, "AGE_ADJUSTMENT_SKIPPED")
	}
	if c.Source == "" {
		limitations = append(limitations, "NO_DATED_INJURY_MILITARY_COACH_OR_TRANSFER_CONTEXT")
	}
	transfer := recent.GP > 0 && team != recent.TeamID
	if transfer {
		flags = append(flags, domain.FlagTeamTransferred)
	}
	if c.CoachChanged {
		flags = append(flags, domain.FlagCoachChanged)
	}
	if c.MilitaryReturn {
		flags = append(flags, domain.FlagMilitaryReturn)
	}
	if c.InjuryRisk {
		flags = append(flags, domain.FlagInjuryRisk)
	}
	if age != nil && *age >= 32 {
		flags = append(flags, domain.FlagVeteran32P)
	}
	weights := []float64{e.params.Marcel.WeightT3, e.params.Marcel.WeightT2, e.params.Marcel.WeightT1}
	var weighted rates
	var weightedPoss, weightedMin, totalMin, mpgSum, mpgW, gpSum, gpW, usageSum float64
	observedSeasons := 0
	for i, y := range TrainingYears(target) {
		s := history[y]
		w := weights[i]
		if y >= first {
			gpW += w
			gpSum += w * float64(s.GP)
		}
		if s.GP == 0 {
			continue
		}
		observedSeasons++
		totalMin += s.Minutes
		factor, mpgFactor := 1.0, 1.0
		if age != nil {
			pastAge := ageOn(d.Players[id].BirthDate, e.cutoff(y))
			factor = div(e.ability(*age), e.ability(*pastAge))
			mpgFactor = div(e.minutesAge(*age), e.minutesAge(*pastAge))
		}
		weighted = weighted.add(ratesOf(s).scale(w * factor))
		weightedPoss += w * s.Possessions
		weightedMin += w * s.Minutes
		mpgSum += w * s.MPG() * mpgFactor
		mpgW += w
		usageSum += w * s.UsageDenominator
	}
	low := totalMin < e.params.Model.LowSampleMinutes
	if low {
		flags = append(flags, domain.FlagLowSample)
	}
	priorRates := prior.per100()
	priorMPG := div(prior.min, prior.gp)
	priorGP := div(prior.gp, prior.seasonCount)
	mpg := div(mpgSum, mpgW)
	gp := div(gpSum, gpW)
	wGP := div(float64(observedSeasons), float64(observedSeasons)+e.params.Model.GPRegressionSeasons)
	gp = wGP*gp + (1-wGP)*priorGP
	// Normalize recency weights so C retains its unit of actual minutes.
	effectiveMin := div(weightedMin, (weights[0]+weights[1]+weights[2])/3)
	playerWeight := div(effectiveMin, effectiveMin+e.params.Marcel.CCounting)
	if low {
		playerWeight = math.Min(playerWeight, 1-e.params.Model.LowSamplePriorWeight)
	}
	raw := weighted.scale(div(100, weightedPoss))
	pred := raw.scale(playerWeight).add(priorRates.scale(1 - playerWeight))
	if recent.GP == 0 {
		coldProfile := ComputeColdStart(kind, pos, c, e.params)
		flags = append(flags, coldProfile.Flags...)
		limitations = append(limitations, coldProfile.Limitations...)
		mpg = coldProfile.MPG
		gp = coldProfile.GP
		pred = priorRates.scale(coldProfile.RateScale)
	}
	if transfer {
		w := e.params.Model.TransferMPGReversion
		mpg = mpg*(1-w) + priorMPG*w
		crowded := false
		if team != "" {
			for otherID, otherHistory := range d.Stats {
				if otherID == id {
					continue
				}
				sPrev := otherHistory[target-1]
				if sPrev.TeamID == team && position(sPrev.Position) == position(pos) && sPrev.MPG() >= 24.0 {
					crowded = true
					break
				}
			}
		}
		if crowded {
			mpg *= (1.0 - e.params.Roles.UsageCrowdingDiscount)
			flags = append(flags, "FLAG_ROLE_DEPTH_CROWDED")
		}
	}
	if c.MilitaryReturn {
		mpg *= e.params.Adjustments.MilitaryReturnMPGFactor
		pred = pred.scale(e.params.Adjustments.MilitaryReturnRateFactor)
	}
	if c.InjuryRisk {
		gp *= e.params.Model.InjuryGPFactor
	}
	// Attempt pseudo-counts correspond to CRate minutes, with all priors trained on T-3..T-1.
	shotPct := func(made, attempt, priorMade, priorAttempt float64) float64 {
		pseudo := e.params.Marcel.CRate * div(priorAttempt, prior.min)
		return clamp(div(made+pseudo*div(priorMade, priorAttempt), attempt+pseudo), 0, 1)
	}
	twoPct := shotPct(weighted.fgm-weighted.fg3m, weighted.fga-weighted.fg3a, prior.stats.fgm-prior.stats.fg3m, prior.stats.fga-prior.stats.fg3a)
	threePct := shotPct(weighted.fg3m, weighted.fg3a, prior.stats.fg3m, prior.stats.fg3a)
	ftPct := shotPct(weighted.ftm, weighted.fta, prior.stats.ftm, prior.stats.fta)
	pred.fg3m = pred.fg3a * threePct
	pred.fgm = math.Max(0, pred.fga-pred.fg3a)*twoPct + pred.fg3m
	pred.ftm = pred.fta * ftPct
	pred.pts = 2*pred.fgm + pred.fg3m + pred.ftm
	mpg = clamp(mpg, 0, 40)
	gp = clamp(gp, 0, float64(e.params.Benchmarks.LeagueGPLimit))
	pace := e.teamPace(d, target, team, c.CoachChanged)
	if pace <= 0 {
		return out, fmt.Errorf("no historical team pace")
	}
	perGame := pred.scale(pace / 100 * mpg / 40)
	ratePerMinPTS := pred.pts * pace / 4000
	conditionalMPG := mpg
	conditionalGP := gp

	opp := EstimateOpportunity(history, target, kind, c, conditionalGP, conditionalMPG, ratePerMinPTS, e.params)
	probActive := opp.ProbActive
	projectedGP := probActive * conditionalGP
	projectedTotalPTS := projectedGP * perGame.pts

	teamUsagePerPoss := div(usageSum, weightedPoss)
	if teamUsagePerPoss == 0 {
		teamUsagePerPoss = 1 / 0.96
	}
	pfRate := 0.10
	if recent.Minutes > 0 {
		pfRate = div(float64(recent.PF), recent.Minutes)
	}
	projPF := pfRate * mpg
	projGameScore := perGame.pts +
		0.4*perGame.fgm -
		0.7*perGame.fga -
		0.4*(perGame.fta-perGame.ftm) +
		0.42*perGame.reb +
		perGame.stl +
		0.7*perGame.ast +
		0.7*perGame.blk -
		0.4*projPF -
		perGame.tov
	projGameScorePer40 := div(40.0*projGameScore, mpg)

	projectedAdvanced := domain.AdvancedStats{
		TSPercentage:   div(pred.pts, 2*(pred.fga+0.44*pred.fta)),
		EFGPercentage:  div(pred.fgm+0.5*pred.fg3m, pred.fga),
		USGPercentage:  div(pred.fga+0.44*pred.fta+pred.tov, teamUsagePerPoss),
		ASTtoTORatio:   div(pred.ast, pred.tov),
		Per100PTS:      pred.pts,
		Per100REB:      pred.reb,
		Per100AST:      pred.ast,
		Per100STL:      pred.stl,
		Per100BLK:      pred.blk,
		Per100TOV:      pred.tov,
		RatePerMinPTS:  ratePerMinPTS,
		GameScore:      projGameScore,
		GameScorePer40: projGameScorePer40,
	}
	grade := domain.ConfidenceGradeB
	twoMin := history[target-1].Minutes + history[target-2].Minutes
	if c.Rookie || c.MilitaryReturn || recent.Minutes < 200 || recent.GP < recent.TeamGames/2 {
		grade = domain.ConfidenceGradeC
	} else if totalMin >= 1800 && observedSeasons == 3 && div(float64(recent.GP), float64(recent.TeamGames)) > 0.85 && !transfer && !c.CoachChanged && !c.InjuryRisk {
		grade = domain.ConfidenceGradeA
	} else if twoMin < 800 {
		grade = domain.ConfidenceGradeC
	}
	if age == nil && grade == domain.ConfidenceGradeA {
		grade = domain.ConfidenceGradeB
	}
	name := recent.Name
	if name == "" {
		name = d.Players[id].Name
	}
	if name == "" {
		name = id
	}

	var ppgIntervals, rpgIntervals, apgIntervals *domain.PredictionIntervals
	intervalMethod := "unavailable_not_calibrated"
	residualSampleSize := 0
	cal := e.CalibratorForSeason(target)
	if cal != nil && cal.SampleSize() > 0 {
		ppgIntervals = cal.Intervals("ppg", perGame.pts, mpg)
		rpgIntervals = cal.Intervals("rpg", perGame.reb, mpg)
		apgIntervals = cal.Intervals("apg", perGame.ast, mpg)
		intervalMethod = e.params.Intervals.Method
		if intervalMethod == "" {
			intervalMethod = "conformal_empirical_quantile"
		}
		residualSampleSize = cal.SampleSize()
	} else {
		limitations = append(limitations, "INTERVALS_NOT_CALIBRATED")
	}

	return domain.PlayerProjectionResult{
		PlayerID:           id,
		PlayerName:         name,
		TeamID:             team,
		TargetSeason:       target,
		AgeAtSeason:        age,
		ProbActive:         probActive,
		ConditionalGP:      conditionalGP,
		ConditionalMPG:     conditionalMPG,
		RatePerMinutePTS:   ratePerMinPTS,
		ProjectedGP:        projectedGP,
		ProjectedMPG:       mpg,
		ProjectedPPG:       perGame.pts,
		ProjectedRPG:       perGame.reb,
		ProjectedAPG:       perGame.ast,
		ProjectedSPG:       perGame.stl,
		ProjectedBPG:       perGame.blk,
		Projected3PM:       perGame.fg3m,
		ProjectedTotalPTS:  projectedTotalPTS,
		PPGIntervals:       ppgIntervals,
		RPGIntervals:       rpgIntervals,
		APGIntervals:       apgIntervals,
		HistoricalAdvanced: historical(recent),
		ProjectedAdvanced:  projectedAdvanced,
		Metadata: domain.ProjectionMetadata{
			ConfidenceGrade:    grade,
			StatusFlags:        flags,
			ModelVersion:       ModelVersion,
			GeneratedAt:        time.Now().UTC(),
			TrainingWindow:     TrainingYears(target),
			DataAsOf:           recent.LastGame,
			ForecastCutoff:     e.cutoff(target),
			IntervalMethod:     intervalMethod,
			ResidualSampleSize: residualSampleSize,
			Limitations:        limitations,
			ParamsHash:         Hash(e.params),
			ProjectedTeamPace:  pace,
		},
	}, nil
}
