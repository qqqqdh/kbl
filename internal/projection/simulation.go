package projection

import (
	"context"
	"fmt"
	"math"
	"math/rand"
	"runtime"
	"sort"
	"sync"
	"time"

	"github.com/kbl-analytics/kbl/internal/domain"
)

// KBL empirical simulation parameters (derived from 1,620 historical games)
const (
	// KBLHomeCourtAdvantage는 KBL 통산 실측 홈 어드밴티지(+1.25점)입니다.
	KBLHomeCourtAdvantage = 1.25

	// KBLGameMarginStdDev는 KBL 통산 실측 경기 득실차 표준편차(sqrt(166.48) = 12.90점)입니다.
	KBLGameMarginStdDev = 12.90

	// KBLLeagueAveragePace는 KBL 통산 실측 리그 평균 페이스(71.6회 포제션)입니다.
	KBLLeagueAveragePace = 71.6

	// KBLMatchupsPerDirectedPair는 정규시즌 라운드로빈 공식 규정상 각 팀 홈에서 대결하는 경기 수(3경기)입니다.
	KBLMatchupsPerDirectedPair = 3
)

// normalCDF는 표준정규분포의 누적분포함수 Phi(x)를 오차함수(Erf)를 통해 정밀 산출합니다.
func normalCDF(x float64) float64 {
	return 0.5 * (1.0 + math.Erf(x/math.Sqrt2))
}

// buildKeyMatchups는 두 구단 로스터의 핵심 주전 매치업 쌍을 추출합니다.
func buildKeyMatchups(homeTeam, awayTeam domain.TeamProjectionResult) []domain.MatchupPair {
	if len(homeTeam.Roster) == 0 || len(awayTeam.Roster) == 0 {
		return nil
	}

	// 1차: 포지션별(GD, FD, C) 매칭 시도
	posOrder := []string{"GD", "GD", "FD", "FD", "C"}
	homeUsed := make(map[string]bool)
	awayUsed := make(map[string]bool)
	var pairs []domain.MatchupPair

	findBestPlayer := func(roster []domain.PlayerRosterProjection, pos string, used map[string]bool) *domain.PlayerRosterProjection {
		for i := range roster {
			p := &roster[i]
			if used[p.PlayerID] {
				continue
			}
			if pos == "" || p.Position == pos {
				used[p.PlayerID] = true
				return p
			}
		}
		return nil
	}

	for _, pos := range posOrder {
		h := findBestPlayer(homeTeam.Roster, pos, homeUsed)
		a := findBestPlayer(awayTeam.Roster, pos, awayUsed)
		if h != nil && a != nil {
			adv := "EVEN"
			if h.NormalizedPPG > a.NormalizedPPG+0.5 {
				adv = homeTeam.TeamName
			} else if a.NormalizedPPG > h.NormalizedPPG+0.5 {
				adv = awayTeam.TeamName
			}
			posLabel := pos
			if pos == "GD" {
				posLabel = "GUARD"
			} else if pos == "FD" {
				posLabel = "FORWARD"
			} else if pos == "C" {
				posLabel = "CENTER"
			}
			pairs = append(pairs, domain.MatchupPair{
				Position:      posLabel,
				HomePlayer:    h.PlayerName,
				HomeProjPPG:   round1(h.NormalizedPPG),
				AwayPlayer:    a.PlayerName,
				AwayProjPPG:   round1(a.NormalizedPPG),
				AdvantageTeam: adv,
			})
		}
	}

	// 포지션 매칭이 부족할 경우 출전시간 상위 순차 보충
	maxPairs := 5
	for len(pairs) < maxPairs {
		h := findBestPlayer(homeTeam.Roster, "", homeUsed)
		a := findBestPlayer(awayTeam.Roster, "", awayUsed)
		if h == nil || a == nil {
			break
		}
		adv := "EVEN"
		if h.NormalizedPPG > a.NormalizedPPG+0.5 {
			adv = homeTeam.TeamName
		} else if a.NormalizedPPG > h.NormalizedPPG+0.5 {
			adv = awayTeam.TeamName
		}
		pairs = append(pairs, domain.MatchupPair{
			Position:      fmt.Sprintf("ROTATION-%d", len(pairs)+1),
			HomePlayer:    h.PlayerName,
			HomeProjPPG:   round1(h.NormalizedPPG),
			AwayPlayer:    a.PlayerName,
			AwayProjPPG:   round1(a.NormalizedPPG),
			AdvantageTeam: adv,
		})
	}

	return pairs
}

// calculateGameMatchup은 두 구단의 프로젝션 데이터를 기반으로 단일 경기 예상치 및 승률을 계산합니다.
func calculateGameMatchup(homeProj, awayProj domain.TeamProjectionResult, targetSeason int, neutralSite bool) domain.GameSimulationResult {
	lgPace := KBLLeagueAveragePace
	expPace := lgPace
	if homeProj.ProjectedPace > 0 && awayProj.ProjectedPace > 0 {
		expPace = (homeProj.ProjectedPace * awayProj.ProjectedPace) / lgPace
	}

	hca := KBLHomeCourtAdvantage
	if neutralSite {
		hca = 0.0
	}

	avgTeamPace := (homeProj.ProjectedPace + awayProj.ProjectedPace) / 2.0
	paceRatio := 1.0
	if avgTeamPace > 0 {
		paceRatio = expPace / avgTeamPace
	}

	baseHome := ((homeProj.ProjectedPPG + awayProj.ProjectedOppPPG) / 2.0) * paceRatio
	baseAway := ((awayProj.ProjectedPPG + homeProj.ProjectedOppPPG) / 2.0) * paceRatio

	expHomeScore := baseHome + (hca / 2.0)
	expAwayScore := baseAway - (hca / 2.0)
	expMargin := expHomeScore - expAwayScore
	expTotalScore := expHomeScore + expAwayScore

	z := expMargin / KBLGameMarginStdDev
	homeWinProb := normalCDF(z)
	awayWinProb := 1.0 - homeWinProb

	spread := -round1(expMargin)
	ouLine := round1(expTotalScore)

	keyMatchups := buildKeyMatchups(homeProj, awayProj)

	return domain.GameSimulationResult{
		Season:             targetSeason,
		HomeTeamID:         homeProj.TeamID,
		HomeTeamName:       homeProj.TeamName,
		AwayTeamID:         awayProj.TeamID,
		AwayTeamName:       awayProj.TeamName,
		NeutralSite:        neutralSite,
		ExpectedPace:       round1(expPace),
		ExpectedHomeScore:  round1(expHomeScore),
		ExpectedAwayScore:  round1(expAwayScore),
		ExpectedTotalScore: round1(expTotalScore),
		ExpectedMargin:     round1(expMargin),
		HomeWinProbability: round3(homeWinProb),
		AwayWinProbability: round3(awayWinProb),
		RecommendedSpread:  spread,
		OverUnderLine:      ouLine,
		KeyMatchups:        keyMatchups,
	}
}

// SimulateGame은 두 구단 간의 단일 경기 시뮬레이션을 수행합니다.
func (e *MarcelEngine) SimulateGame(ctx context.Context, homeID, awayID string, targetSeason int, neutralSite bool) (domain.GameSimulationResult, error) {
	if homeID == awayID {
		return domain.GameSimulationResult{}, fmt.Errorf("home and away teams must be different (got %s)", homeID)
	}

	d, err := e.repo.LoadDataset(ctx, TrainingYears(targetSeason))
	if err != nil {
		return domain.GameSimulationResult{}, err
	}
	if err = validateTraining(d, targetSeason); err != nil {
		return domain.GameSimulationResult{}, err
	}

	homeProj, err := e.projectTeamWithDataset(ctx, d, homeID, targetSeason)
	if err != nil {
		return domain.GameSimulationResult{}, fmt.Errorf("failed to project home team %s: %w", homeID, err)
	}

	awayProj, err := e.projectTeamWithDataset(ctx, d, awayID, targetSeason)
	if err != nil {
		return domain.GameSimulationResult{}, fmt.Errorf("failed to project away team %s: %w", awayID, err)
	}

	return calculateGameMatchup(homeProj, awayProj, targetSeason, neutralSite), nil
}

type scheduledMatch struct {
	homeIdx     int
	awayIdx     int
	homeWinProb float64
}

// SimulateSeasonMonteCarlo는 10개 구단의 270경기 정규시즌을 N회(기본 10,000회) 몬테카를로 시뮬레이션합니다.
func (e *MarcelEngine) SimulateSeasonMonteCarlo(ctx context.Context, targetSeason int, nSims int) (domain.SeasonSimulationResult, error) {
	if nSims <= 0 {
		nSims = 10000
	}
	if nSims > 100000 {
		nSims = 100000
	}

	d, err := e.repo.LoadDataset(ctx, TrainingYears(targetSeason))
	if err != nil {
		return domain.SeasonSimulationResult{}, err
	}
	if err = validateTraining(d, targetSeason); err != nil {
		return domain.SeasonSimulationResult{}, err
	}

	numTeams := len(KBLTeamIDs) // 10
	teamProjs := make([]domain.TeamProjectionResult, numTeams)
	for i, tid := range KBLTeamIDs {
		proj, err := e.projectTeamWithDataset(ctx, d, tid, targetSeason)
		if err != nil {
			return domain.SeasonSimulationResult{}, fmt.Errorf("failed to project team %s: %w", tid, err)
		}
		teamProjs[i] = proj
	}

	// 270경기 정규시즌 공식 대진표 생성 (10팀 x 9상대 x 3회 홈경기 = 270경기)
	var schedule []scheduledMatch
	for i := 0; i < numTeams; i++ {
		for j := 0; j < numTeams; j++ {
			if i == j {
				continue
			}
			matchup := calculateGameMatchup(teamProjs[i], teamProjs[j], targetSeason, false)
			for k := 0; k < KBLMatchupsPerDirectedPair; k++ {
				schedule = append(schedule, scheduledMatch{
					homeIdx:     i,
					awayIdx:     j,
					homeWinProb: matchup.HomeWinProbability,
				})
			}
		}
	}

	// 멀티 고루틴 병렬 몬테카를로 실행
	workers := runtime.GOMAXPROCS(0)
	if workers <= 0 {
		workers = 4
	}
	if workers > 16 {
		workers = 16
	}
	if nSims < workers {
		workers = 1
	}

	type workerResult struct {
		winCounts  [10][55]int // 팀별 승수(0..54) 빈도
		rankCounts [10][10]int // 팀별 최종순위(0..9) 빈도
		totalWins  [10]int     // 팀별 총 승수 합계
	}

	simsPerWorker := nSims / workers
	remSims := nSims % workers

	resChan := make(chan workerResult, workers)
	var wg sync.WaitGroup

	for w := 0; w < workers; w++ {
		curSims := simsPerWorker
		if w == 0 {
			curSims += remSims
		}
		wg.Add(1)
		go func(workerID, simCount int) {
			defer wg.Done()
			rng := rand.New(rand.NewSource(time.Now().UnixNano() + int64(workerID*100003)))
			var wRes workerResult

			for s := 0; s < simCount; s++ {
				var wins [10]int
				var h2h [10][10]int

				for _, g := range schedule {
					if rng.Float64() < g.homeWinProb {
						wins[g.homeIdx]++
						h2h[g.homeIdx][g.awayIdx]++
					} else {
						wins[g.awayIdx]++
						h2h[g.awayIdx][g.homeIdx]++
					}
				}

				order := [10]int{0, 1, 2, 3, 4, 5, 6, 7, 8, 9}
				sort.Slice(order[:], func(a, b int) bool {
					idxA, idxB := order[a], order[b]
					if wins[idxA] != wins[idxB] {
						return wins[idxA] > wins[idxB]
					}
					if h2h[idxA][idxB] != h2h[idxB][idxA] {
						return h2h[idxA][idxB] > h2h[idxB][idxA]
					}
					if teamProjs[idxA].ProjectedNetRating != teamProjs[idxB].ProjectedNetRating {
						return teamProjs[idxA].ProjectedNetRating > teamProjs[idxB].ProjectedNetRating
					}
					return teamProjs[idxA].ProjectedPPG > teamProjs[idxB].ProjectedPPG
				})

				for rank := 0; rank < numTeams; rank++ {
					tIdx := order[rank]
					wRes.rankCounts[tIdx][rank]++
				}

				for tIdx := 0; tIdx < numTeams; tIdx++ {
					w := wins[tIdx]
					wRes.winCounts[tIdx][w]++
					wRes.totalWins[tIdx] += w
				}
			}
			resChan <- wRes
		}(w, curSims)
	}

	wg.Wait()
	close(resChan)

	var aggWinCounts [10][55]int
	var aggRankCounts [10][10]int
	var aggTotalWins [10]int

	for r := range resChan {
		for t := 0; t < numTeams; t++ {
			aggTotalWins[t] += r.totalWins[t]
			for w := 0; w < 55; w++ {
				aggWinCounts[t][w] += r.winCounts[t][w]
			}
			for rank := 0; rank < 10; rank++ {
				aggRankCounts[t][rank] += r.rankCounts[t][rank]
			}
		}
	}

	summaries := make([]domain.TeamSimSummary, numTeams)
	fSims := float64(nSims)

	for t := 0; t < numTeams; t++ {
		meanWins := float64(aggTotalWins[t]) / fSims
		meanLosses := 54.0 - meanWins

		// 90% 신뢰구간 (5th, 95th 백분위수)
		p05Target := int(fSims * 0.05)
		p95Target := int(fSims * 0.95)
		p05Val := -1
		p95Val := -1
		cum := 0
		for w := 0; w < 55; w++ {
			cum += aggWinCounts[t][w]
			if cum >= p05Target && p05Val == -1 {
				p05Val = w
			}
			if cum >= p95Target && p95Val == -1 {
				p95Val = w
			}
		}
		if p05Val == -1 {
			p05Val = 0
		}
		if p95Val == -1 {
			p95Val = 54
		}

		champProb := round2(float64(aggRankCounts[t][0]) / fSims * 100.0)
		semisByeProb := round2(float64(aggRankCounts[t][0]+aggRankCounts[t][1]) / fSims * 100.0)
		var playoffCount int
		for rank := 0; rank < 6; rank++ {
			playoffCount += aggRankCounts[t][rank]
		}
		playoffProb := round2(float64(playoffCount) / fSims * 100.0)

		rankDist := make([]float64, 10)
		for rank := 0; rank < 10; rank++ {
			rankDist[rank] = round2(float64(aggRankCounts[t][rank]) / fSims * 100.0)
		}

		summaries[t] = domain.TeamSimSummary{
			TeamID:            KBLTeamIDs[t],
			TeamName:          KBLTeamNames[KBLTeamIDs[t]],
			ExpectedWins:      round1(meanWins),
			ExpectedLosses:    round1(meanLosses),
			WinInterval90:     [2]float64{float64(p05Val), float64(p95Val)},
			ChampionshipProb:  champProb,
			SemifinalsByeProb: semisByeProb,
			PlayoffProb:       playoffProb,
			RankDistribution:  rankDist,
		}
	}

	// 예상 승수 내림차순 정렬 (동률 시 우승 확률, 플레이오프 확률 순)
	sort.Slice(summaries, func(i, j int) bool {
		if summaries[i].ExpectedWins != summaries[j].ExpectedWins {
			return summaries[i].ExpectedWins > summaries[j].ExpectedWins
		}
		if summaries[i].ChampionshipProb != summaries[j].ChampionshipProb {
			return summaries[i].ChampionshipProb > summaries[j].ChampionshipProb
		}
		return summaries[i].PlayoffProb > summaries[j].PlayoffProb
	})

	return domain.SeasonSimulationResult{
		TargetSeason:     targetSeason,
		TotalSimulations: nSims,
		Teams:            summaries,
	}, nil
}
