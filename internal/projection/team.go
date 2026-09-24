package projection

import (
	"context"
	"fmt"
	"math"
	"sort"

	"github.com/kbl-analytics/kbl/internal/domain"
)

// KBLTeamNames는 KBL 10개 구단의 공식 국문 명칭 매핑입니다.
var KBLTeamNames = map[string]string{
	"06": "수원 KT 소닉붐",
	"10": "울산 현대모비스 피버스",
	"16": "원주 DB 프로미",
	"35": "서울 삼성 썬더스",
	"50": "창원 LG 세이커스",
	"55": "서울 SK 나이츠",
	"60": "부산 KCC 이지스",
	"64": "대구 한국가스공사 페가수스",
	"66": "고양 소노 스카이거너스",
	"70": "안양 정관장 레드부스터스",
}

// KBLTeamIDs는 KBL 정규 10개 구단 코드 목록입니다.
var KBLTeamIDs = []string{"06", "10", "16", "35", "50", "55", "60", "64", "66", "70"}

// KBLPythagoreanGamma는 KBL 40분 경기 환경에 최적화된 실측 피타고리안 승률 지수입니다. (N=1,620경기 실측)
const KBLPythagoreanGamma = 11.30

// KBLSeasonGames는 KBL 정규시즌 구단당 공식 경기 수입니다.
const KBLSeasonGames = 54.0

// BalanceRosterMinutes는 로스터 전체의 예상 출전시간을 200.0분(40분 x 5명) 제약으로 균형화(Normalization)합니다.
// 개별 선수의 상한(36.0분)과 하한(1.0분)을 엄격히 준수하며, 상·하한에 도달한 선수를 고정하고 비고정 선수들 간에 반복 재분배합니다.
func BalanceRosterMinutes(rawPlayers []domain.PlayerProjectionResult, targetTotal float64) []domain.PlayerRosterProjection {
	if len(rawPlayers) == 0 {
		return nil
	}
	if targetTotal <= 0 {
		targetTotal = 200.0
	}

	out := make([]domain.PlayerRosterProjection, len(rawPlayers))
	const maxMPG = 36.0
	const minMPG = 1.0
	const power = 1.35

	if len(rawPlayers) == 1 {
		// 1인 로스터인 경우 선수 상한(maxMPG)을 초과할 수 없음
		out[0] = scalePlayerRoster(rawPlayers[0], math.Min(maxMPG, targetTotal))
		return out
	}

	weights := make([]float64, len(rawPlayers))
	var sumWeights float64
	for i, p := range rawPlayers {
		if p.ProjectedMPG > 0 {
			weights[i] = math.Pow(p.ProjectedMPG, power)
			sumWeights += weights[i]
		}
	}

	if sumWeights <= 0 {
		equalMin := math.Min(maxMPG, targetTotal/float64(len(rawPlayers)))
		for i, p := range rawPlayers {
			out[i] = scalePlayerRoster(p, equalMin)
		}
		return out
	}

	mins := make([]float64, len(rawPlayers))
	clamped := make([]bool, len(rawPlayers))

	// 반복 유계 재분배 알고리즘: 상/하한에 도달한 선수를 고정하고 비고정 선수에게 잔여 시간 반복 배분
	for iter := 0; iter < len(rawPlayers)+2; iter++ {
		var fixedSum float64
		var freeWeightSum float64
		for i := range rawPlayers {
			if clamped[i] {
				fixedSum += mins[i]
			} else {
				freeWeightSum += weights[i]
			}
		}

		remTotal := targetTotal - fixedSum
		if freeWeightSum <= 0 || remTotal <= 0 {
			break
		}

		newlyClamped := false
		for i := range rawPlayers {
			if clamped[i] {
				continue
			}
			scaled := remTotal * (weights[i] / freeWeightSum)
			if scaled >= maxMPG {
				mins[i] = maxMPG
				clamped[i] = true
				newlyClamped = true
			} else if scaled <= minMPG && weights[i] > 0 {
				mins[i] = minMPG
				clamped[i] = true
				newlyClamped = true
			} else {
				mins[i] = scaled
			}
		}

		if !newlyClamped {
			break
		}
	}

	// 미세 오차 보정 (합계가 정확히 targetTotal이 되도록 상/하한 여유분이 있는 선수에게 분배)
	var currentSum float64
	for _, m := range mins {
		currentSum += m
	}
	diff := targetTotal - currentSum

	// 여유분이 있는 선수 위주로 diff 분배
	if math.Abs(diff) > 0.001 {
		if diff > 0 {
			// 시간이 부족하므로 상한에 도달하지 않은 선수에게 추가
			for iter := 0; iter < 10 && diff > 0.001; iter++ {
				var availHeadroom float64
				for i := range mins {
					if mins[i] < maxMPG {
						availHeadroom += maxMPG - mins[i]
					}
				}
				if availHeadroom <= 0 {
					break // 모든 선수가 maxMPG에 도달함
				}
				addFraction := math.Min(1.0, diff/availHeadroom)
				for i := range mins {
					if mins[i] < maxMPG {
						room := maxMPG - mins[i]
						toAdd := math.Min(room, room*addFraction)
						toAdd = math.Min(toAdd, diff)
						mins[i] += toAdd
						diff -= toAdd
					}
				}
			}
		} else if diff < 0 {
			// 시간이 초과되었으므로 하한보다 큰 선수에서 삭감
			absDiff := -diff
			for iter := 0; iter < 10 && absDiff > 0.001; iter++ {
				var availFloorRoom float64
				for i := range mins {
					if mins[i] > minMPG {
						availFloorRoom += mins[i] - minMPG
					}
				}
				if availFloorRoom <= 0 {
					break
				}
				subFraction := math.Min(1.0, absDiff/availFloorRoom)
				for i := range mins {
					if mins[i] > minMPG {
						room := mins[i] - minMPG
						toSub := math.Min(room, room*subFraction)
						toSub = math.Min(toSub, absDiff)
						mins[i] -= toSub
						absDiff -= toSub
					}
				}
			}
		}
	}

	for i, p := range rawPlayers {
		out[i] = scalePlayerRoster(p, mins[i])
	}

	// 정규화 출전시간 내림차순 정렬
	sort.Slice(out, func(i, j int) bool {
		return out[i].NormalizedMPG > out[j].NormalizedMPG
	})

	return out
}

func scalePlayerRoster(p domain.PlayerProjectionResult, normMPG float64) domain.PlayerRosterProjection {
	ratio := 1.0
	if p.ProjectedMPG > 0 {
		ratio = normMPG / p.ProjectedMPG
	}

	normPPG := normMPG * p.RatePerMinutePTS
	normRPG := p.ProjectedRPG * ratio
	normAPG := p.ProjectedAPG * ratio
	normSPG := p.ProjectedSPG * ratio
	normBPG := p.ProjectedBPG * ratio
	norm3PM := p.Projected3PM * ratio
	normGS := (normMPG / 40.0) * p.ProjectedAdvanced.GameScorePer40
	totalPTS := p.ProjectedGP * normPPG

	return domain.PlayerRosterProjection{
		PlayerID:            p.PlayerID,
		PlayerName:          p.PlayerName,
		Position:            "UNKNOWN",
		PlayerKind:          "DOMESTIC",
		ProbActive:          round2(p.ProbActive),
		ConditionalGP:       round1(p.ConditionalGP),
		RawMPG:              round2(p.ProjectedMPG),
		NormalizedMPG:       round2(normMPG),
		NormalizedPPG:       round2(normPPG),
		NormalizedRPG:       round2(normRPG),
		NormalizedAPG:       round2(normAPG),
		NormalizedSPG:       round2(normSPG),
		NormalizedBPG:       round2(normBPG),
		Normalized3PM:       round2(norm3PM),
		NormalizedGameScore: round2(normGS),
		RatePerMinutePTS:    round3(p.RatePerMinutePTS),
		ProjectedGP:         round1(p.ProjectedGP),
		ProjectedTotalPTS:   round1(totalPTS),
		ConfidenceGrade:     p.Metadata.ConfidenceGrade,
	}
}

// PythagoreanWinPct는 KBL 실측 지수(11.30)를 기반으로 승률을 계산합니다.
func PythagoreanWinPct(pts, oppPts float64) float64 {
	if pts <= 0 && oppPts <= 0 {
		return 0.500
	}
	if pts <= 0 {
		return 0.000
	}
	if oppPts <= 0 {
		return 1.000
	}
	powPts := math.Pow(pts, KBLPythagoreanGamma)
	powOpp := math.Pow(oppPts, KBLPythagoreanGamma)
	denom := powPts + powOpp
	if denom <= 0 {
		return 0.500
	}
	return powPts / denom
}

// ProjectTeam은 특정 구단의 로스터 선수들을 집계하고 200분 균형화를 적용하여 팀 종합 성적을 예측합니다.
func (e *MarcelEngine) ProjectTeam(ctx context.Context, teamID string, target int) (domain.TeamProjectionResult, error) {
	d, err := e.repo.LoadDataset(ctx, TrainingYears(target))
	if err != nil {
		return domain.TeamProjectionResult{}, err
	}
	if err = validateTraining(d, target); err != nil {
		return domain.TeamProjectionResult{}, err
	}
	return e.projectTeamWithDataset(ctx, d, teamID, target)
}

func (e *MarcelEngine) projectTeamWithDataset(ctx context.Context, d domain.Dataset, teamID string, target int) (domain.TeamProjectionResult, error) {
	teamName := KBLTeamNames[teamID]
	if teamName == "" {
		teamName = fmt.Sprintf("Team %s", teamID)
	}

	// 1. 구단 로스터 후보군 식별 (직전 시즌 해당 팀 소속 또는 해당 팀 이적/계약자)
	prevYear := target - 1
	var candidateIDs []string
	seen := map[string]bool{}

	// 선행 구단 코드 처리 (예: 2022년 '73' 고양 캐롯 -> 2023년 '66' 고양 소노)
	checkTeamIDs := map[string]bool{teamID: true}
	antecedentID := teamID
	if teamID == "66" && prevYear == 2022 {
		checkTeamIDs["73"] = true
		antecedentID = "73"
	} else if teamID == "64" && prevYear == 2020 {
		checkTeamIDs["65"] = true
		antecedentID = "65"
	}

	// 1. 확정 맥락(Context) 확인 및 로스터 완전성 판단
	var confirmedContextIDs []string
	for pid := range d.Stats {
		c, err := e.repo.GetContext(ctx, pid, target, e.cutoff(target))
		if err == nil && c.TeamID == teamID {
			confirmedContextIDs = append(confirmedContextIDs, pid)
		}
	}
	for pid := range d.Players {
		c, err := e.repo.GetContext(ctx, pid, target, e.cutoff(target))
		if err == nil && c.TeamID == teamID {
			confirmedContextIDs = append(confirmedContextIDs, pid)
		}
	}

	confirmedMap := map[string]bool{}
	for _, id := range confirmedContextIDs {
		confirmedMap[id] = true
	}

	const minOfficialRosterSize = 10
	isOfficialConfirmed := len(confirmedMap) >= minOfficialRosterSize
	rosterStatus := "PARTIAL_INFERRED"
	if isOfficialConfirmed {
		rosterStatus = "OFFICIAL_CONFIRMED"
	}
	var rosterWarnings []string
	var excludedPlayers []domain.RosterExclusion

	// 1-1. 공식 확정 로스터인 경우: 확정된 선수만 후보로 등록하고 미포함된 기존 선수는 제외 기록
	if isOfficialConfirmed {
		for pid := range confirmedMap {
			if !seen[pid] {
				seen[pid] = true
				candidateIDs = append(candidateIDs, pid)
			}
		}
		for pid, seasons := range d.Stats {
			sPrev, hasPrev := seasons[prevYear]
			if hasPrev && checkTeamIDs[sPrev.TeamID] && !confirmedMap[pid] {
				name := sPrev.Name
				if name == "" {
					name = d.Players[pid].Name
				}
				excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
					PlayerID:   pid,
					PlayerName: name,
					Reason:     "NOT_IN_OFFICIAL_CONFIRMED_ROSTER",
				})
			}
		}
	} else {
		// 1-2. 부분 입력(PARTIAL_INFERRED)인 경우: 확정된 선수 + 기존 직전 시즌 잔류 선수 유지
		for pid := range confirmedMap {
			if !seen[pid] {
				seen[pid] = true
				candidateIDs = append(candidateIDs, pid)
			}
		}
		for pid, seasons := range d.Stats {
			sPrev, hasPrev := seasons[prevYear]
			c, _ := e.repo.GetContext(ctx, pid, target, e.cutoff(target))

			name := sPrev.Name
			if name == "" {
				name = d.Players[pid].Name
			}

			// 타 구단으로 이적한 선수는 제외
			if c.TeamID != "" && c.TeamID != teamID {
				if hasPrev && checkTeamIDs[sPrev.TeamID] {
					excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
						PlayerID:   pid,
						PlayerName: name,
						Reason:     "TRANSFERRED_TO_" + c.TeamID,
					})
				}
				continue
			}

			// 외국인 선수는 재계약(c.TeamID == teamID)이 없으면 미계약 방출로 간주
			if sPrev.PlayerKind == "1" && c.TeamID == "" {
				if hasPrev && checkTeamIDs[sPrev.TeamID] {
					excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
						PlayerID:   pid,
						PlayerName: name,
						Reason:     "UNCONTRACTED_FOREIGN",
					})
				}
				continue
			}

			// 잔류 국내 선수 또는 해당 팀 이적 선수
			if (c.TeamID == teamID) || (hasPrev && checkTeamIDs[sPrev.TeamID] && c.TeamID == "") {
				if !seen[pid] {
					seen[pid] = true
					candidateIDs = append(candidateIDs, pid)
				}
			}
		}
	}

	sort.Strings(candidateIDs)

	if len(candidateIDs) == 0 {
		return domain.TeamProjectionResult{
			TeamID:          teamID,
			TeamName:        teamName,
			TargetSeason:    target,
			RosterStatus:    "INSUFFICIENT",
			RosterWarnings:  []string{fmt.Sprintf("no roster candidates found for team %s in season %d", teamID, target)},
			ExcludedPlayers: excludedPlayers,
		}, fmt.Errorf("no roster candidates found for team %s in season %d", teamID, target)
	}

	if len(candidateIDs) < 5 {
		rosterStatus = "INSUFFICIENT"
		rosterWarnings = append(rosterWarnings, fmt.Sprintf("insufficient roster candidates: %d players (minimum 5 required for a team)", len(candidateIDs)))
	}

	_, _ = e.getOrCalibrate(ctx, target)

	// 2. 선수별 프로젝션 실행 (외국인/국내 구분 집계)
	var rawProjections []domain.PlayerProjectionResult
	var foreignProjections []domain.PlayerProjectionResult
	var domesticProjections []domain.PlayerProjectionResult

	for _, pid := range candidateIDs {
		c, err := e.repo.GetContext(ctx, pid, target, e.cutoff(target))
		if err != nil {
			excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
				PlayerID: pid,
				Reason:   fmt.Sprintf("GET_CONTEXT_FAILED: %v", err),
			})
			rosterWarnings = append(rosterWarnings, fmt.Sprintf("failed to get context for player %s: %v", pid, err))
			continue
		}
		c.TeamID = teamID
		pRes, err := e.project(d, pid, target, c)
		if err != nil {
			excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
				PlayerID:   pid,
				PlayerName: d.Players[pid].Name,
				Reason:     fmt.Sprintf("PROJECTION_FAILED: %v", err),
			})
			rosterWarnings = append(rosterWarnings, fmt.Sprintf("failed to project player %s: %v", pid, err))
			continue
		}
		pRes.Metadata.Limitations = append(pRes.Metadata.Limitations, "TARGET_TEAM_IS_USER_SCENARIO")
		rawProjections = append(rawProjections, pRes)

		isForeign := false
		if s, ok := d.Stats[pid][prevYear]; ok && s.PlayerKind == "1" {
			isForeign = true
		} else if c.PlayerKind == "1" {
			isForeign = true
		}
		if isForeign {
			foreignProjections = append(foreignProjections, pRes)
		} else {
			domesticProjections = append(domesticProjections, pRes)
		}
	}

	if len(rawProjections) == 0 {
		return domain.TeamProjectionResult{
			TeamID:          teamID,
			TeamName:        teamName,
			TargetSeason:    target,
			RosterStatus:    "INSUFFICIENT",
			RosterWarnings:  rosterWarnings,
			ExcludedPlayers: excludedPlayers,
		}, fmt.Errorf("failed to project any players for team %s", teamID)
	}

	// 3. 로스터 200분 정규화 균형화 (KBL 공식 외인 상한 40.0분 유연 배분)
	var roster []domain.PlayerRosterProjection
	if len(foreignProjections) > 0 {
		// KBL 규정상 로스터 등록 외국인은 최대 2명, 코트 위 동시 출전 불가(쿼터별 1명 출전 = 40.0분 상한)
		// 시즌 중 교체 등으로 3명 이상 존재 시 예상 출전시간 상위 2명만 로스터로 선별
		sort.Slice(foreignProjections, func(i, j int) bool {
			return foreignProjections[i].ProjectedMPG > foreignProjections[j].ProjectedMPG
		})
		if len(foreignProjections) > 2 {
			for _, fp := range foreignProjections[2:] {
				excludedPlayers = append(excludedPlayers, domain.RosterExclusion{
					PlayerID:   fp.PlayerID,
					PlayerName: fp.PlayerName,
					Reason:     "EXCEEDED_FOREIGN_PLAYER_ROSTER_LIMIT_2",
				})
			}
			foreignProjections = foreignProjections[:2]
		}
		// 외인 1명당 최대 36.0분이므로, 외인이 1명이면 상한은 36.0분
		maxForeignCapacity := float64(len(foreignProjections)) * 36.0
		foreignTarget := math.Min(40.0, maxForeignCapacity)

		foreignRoster := BalanceRosterMinutes(foreignProjections, foreignTarget)
		var actualForeignMin float64
		for _, fp := range foreignRoster {
			actualForeignMin += fp.NormalizedMPG
		}

		// 외인의 미사용 잔여 시간(40.0 - actualForeignMin)은 국내 선수에게 이관하여 총 200분 충족
		domesticTarget := 200.0 - actualForeignMin
		domesticRoster := BalanceRosterMinutes(domesticProjections, domesticTarget)
		roster = append(foreignRoster, domesticRoster...)
		sort.Slice(roster, func(i, j int) bool {
			return roster[i].NormalizedMPG > roster[j].NormalizedMPG
		})
	} else {
		roster = BalanceRosterMinutes(rawProjections, 200.0)
	}

	// 선수 포지션 및 구분 정보, 직전 시즌 실측 기록 주입
	for i := range roster {
		pid := roster[i].PlayerID
		c, _ := e.repo.GetContext(ctx, pid, target, e.cutoff(target))
		if s, ok := d.Stats[pid][prevYear]; ok {
			if s.PlayerKind != "" {
				roster[i].Position = s.Position
				roster[i].PlayerKind = s.PlayerKind
			}
			if s.GP > 0 {
				roster[i].ActualGP = float64(s.GP)
				roster[i].ActualMPG = div(s.Minutes, float64(s.GP))
				roster[i].ActualPPG = div(float64(s.Points), float64(s.GP))
				roster[i].ActualRPG = div(float64(s.REB), float64(s.GP))
				roster[i].ActualAPG = div(float64(s.AST), float64(s.GP))
			}
		} else if c.PlayerKind != "" {
			roster[i].Position = c.Position
			roster[i].PlayerKind = c.PlayerKind
		}
		if c.PlayerKind != "" {
			roster[i].PlayerKind = c.PlayerKind
		}
	}

	// 4. 팀 공격 지표 집계
	var teamPPG float64
	var totalMins float64
	for _, p := range roster {
		teamPPG += p.NormalizedPPG
		totalMins += p.NormalizedMPG
	}

	teamPace := e.teamPace(d, target, teamID, false)
	if teamPace <= 0 && antecedentID != teamID {
		teamPace = e.teamPace(d, target, antecedentID, false)
	}
	if teamPace <= 0 {
		teamPace = leaguePace(d, prevYear)
	}

	ortg := 100.0 * div(teamPPG, teamPace)

	// 5. 팀 수비 레이팅 (DRtg) 추정
	var histDRtg float64
	var leagueDRtg float64
	var sumLeaguePoss, sumLeagueOppPts float64

	for _, ts := range d.Teams[prevYear] {
		sumLeaguePoss += ts.Possessions
		sumLeagueOppPts += ts.OppPoints
	}
	if sumLeaguePoss > 0 && sumLeagueOppPts > 0 {
		leagueDRtg = 100.0 * (sumLeagueOppPts / sumLeaguePoss)
	} else {
		leagueDRtg = 111.8 // KBL league average ~80.1 / 71.6 * 100
	}

	if tPrev, ok := d.Teams[prevYear][antecedentID]; ok && tPrev.Possessions > 0 && tPrev.OppPoints > 0 {
		histDRtg = 100.0 * div(tPrev.OppPoints, tPrev.Possessions)
	} else {
		histDRtg = leagueDRtg
	}

	// 구단 고유 수비력 75% + 리그 평균 회귀 25% (창원 LG 등 특수 수비팀 보존)
	drtg := 0.75*histDRtg + 0.25*leagueDRtg
	oppPPG := drtg * (teamPace / 100.0)
	netRating := ortg - drtg

	// 6. 피타고리안 승수 계산
	winPct := PythagoreanWinPct(teamPPG, oppPPG)
	projWins := round1(KBLSeasonGames * winPct)
	projLosses := round1(KBLSeasonGames - projWins)

	return domain.TeamProjectionResult{
		TeamID:             teamID,
		TeamName:           teamName,
		TargetSeason:       target,
		RosterStatus:       rosterStatus,
		RosterWarnings:     rosterWarnings,
		ExcludedPlayers:    excludedPlayers,
		ProjectedPace:      round1(teamPace),
		ProjectedPPG:       round1(teamPPG),
		ProjectedOppPPG:    round1(oppPPG),
		ProjectedORtg:      round1(ortg),
		ProjectedDRtg:      round1(drtg),
		ProjectedNetRating: round2(netRating),
		PythagoreanWinPct:  round3(winPct),
		ProjectedWins:      projWins,
		ProjectedLosses:    projLosses,
		TotalRosterMinutes: round1(totalMins),
		Roster:             roster,
	}, nil
}

// ProjectStandings는 리그 10개 전 구단의 시즌 예측을 수행하고 정규시즌 순위 및 플레이오프 시드를 산출합니다.
func (e *MarcelEngine) ProjectStandings(ctx context.Context, target int) (domain.LeagueStandingsProjection, error) {
	d, err := e.repo.LoadDataset(ctx, TrainingYears(target))
	if err != nil {
		return domain.LeagueStandingsProjection{}, err
	}
	if err = validateTraining(d, target); err != nil {
		return domain.LeagueStandingsProjection{}, err
	}

	var teams []domain.TeamProjectionResult

	for _, tid := range KBLTeamIDs {
		tRes, err := e.projectTeamWithDataset(ctx, d, tid, target)
		if err != nil {
			return domain.LeagueStandingsProjection{}, fmt.Errorf("failed to project team %s: %w", tid, err)
		}
		teams = append(teams, tRes)
	}

	// 리그 제로섬 균형화 (10개 구단 총 예상 승수 = 270.0승으로 정규화)
	var sumWins float64
	for _, t := range teams {
		sumWins += t.ProjectedWins
	}
	if sumWins > 0 {
		targetLeagueWins := KBLSeasonGames * float64(len(teams)) / 2.0 // 270.0
		scale := targetLeagueWins / sumWins
		for i := range teams {
			teams[i].ProjectedWins = round1(teams[i].ProjectedWins * scale)
			teams[i].ProjectedLosses = round1(KBLSeasonGames - teams[i].ProjectedWins)
			teams[i].PythagoreanWinPct = round3(teams[i].ProjectedWins / KBLSeasonGames)
		}
	}

	// 정규시즌 예상 승수 내림차순 정렬 (동률 시 Net Rating, 그 다음 PPG)
	sort.Slice(teams, func(i, j int) bool {
		if teams[i].ProjectedWins != teams[j].ProjectedWins {
			return teams[i].ProjectedWins > teams[j].ProjectedWins
		}
		if teams[i].ProjectedNetRating != teams[j].ProjectedNetRating {
			return teams[i].ProjectedNetRating > teams[j].ProjectedNetRating
		}
		return teams[i].ProjectedPPG > teams[j].ProjectedPPG
	})

	// KBL 공식 6강 플레이오프 시드 배정
	seeds := make([]domain.PlayoffSeed, len(teams))
	for i, t := range teams {
		seedNum := i + 1
		round := "ELIMINATED"
		if seedNum <= 2 {
			round = "SEMIFINALS_BYE" // 1, 2위 4강 직행
		} else if seedNum <= 6 {
			round = "QUARTERFINALS" // 3~6위 6강 플레이오프
		}

		seeds[i] = domain.PlayoffSeed{
			Seed:     seedNum,
			TeamID:   t.TeamID,
			TeamName: t.TeamName,
			Wins:     t.ProjectedWins,
			Losses:   t.ProjectedLosses,
			Round:    round,
		}
	}

	return domain.LeagueStandingsProjection{
		TargetSeason: target,
		Teams:        teams,
		PlayoffSeeds: seeds,
	}, nil
}

func round1(v float64) float64 { return math.Round(v*10) / 10 }
func round2(v float64) float64 { return math.Round(v*100) / 100 }
func round3(v float64) float64 { return math.Round(v*1000) / 1000 }