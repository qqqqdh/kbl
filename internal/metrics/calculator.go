package metrics

import (
	"github.com/kbl-analytics/kbl/internal/domain"
)

// Calculator는 KBL 규정(40분) 및 세이버메트릭스 공식을 계산하는 서비스입니다.
type Calculator struct {
	StandardMinutes float64 // KBL 경기시간 (기본 40.0분)
}

// NewCalculator는 새로운 세이버메트릭스 계산기를 생성합니다.
func NewCalculator() *Calculator {
	return &Calculator{
		StandardMinutes: 40.0,
	}
}

// CalculatePossessions는 팀 박스스코어로부터 팀 포제션(Possessions) 추정치를 계산합니다.
// Poss ≈ 0.96 * (FGA + 0.44 * FTA - ORB + TOV)
func (c *Calculator) CalculatePossessions(team domain.TeamBoxScore) float64 {
	poss := 0.96 * (float64(team.FGA) + 0.44*float64(team.FTA) - float64(team.ORB) + float64(team.TOV))
	return ClampMin(poss, 1.0)
}

// CalculateAdvancedMetrics는 MetricContext를 기반으로 2차 세이버메트릭스 지표를 산출합니다.
func (c *Calculator) CalculateAdvancedMetrics(ctx domain.MetricContext) domain.AdvancedStats {
	p := ctx.PlayerBox
	t := ctx.TeamBox

	// 1. 슈팅 효율성
	// TS% = Points / [2 * (FGA + 0.44 * FTA)]
	tsDenominator := 2.0 * (float64(p.FGA) + 0.44*float64(p.FTA))
	tsPct := SafeDiv(float64(p.Points), tsDenominator, 0.0)

	// eFG% = (FGM + 0.5 * 3PM) / FGA
	efgNumerator := float64(p.FGM) + 0.5*float64(p.FG3M)
	efgPct := SafeDiv(efgNumerator, float64(p.FGA), 0.0)

	// AST/TO Ratio (TOV == 0일 때 max(TOV, 1.0) 클램프)
	tovClamped := ClampMin(float64(p.TOV), 1.0)
	astToTo := SafeDiv(float64(p.AST), tovClamped, float64(p.AST))

	// 2. 공격 점유율 (USG%)
	// USG% = 100 * [(FGA + 0.44*FTA + TOV) * (TeamMin / 5)] / [PlayerMin * (TeamFGA + 0.44*TeamFTA + TeamTOV)]
	playerPossEvents := float64(p.FGA) + 0.44*float64(p.FTA) + float64(p.TOV)
	teamPossEvents := float64(t.FGA) + 0.44*float64(t.FTA) + float64(t.TOV)
	teamTotalMinutes := t.TotalMinutes
	if teamTotalMinutes == 0.0 {
		teamTotalMinutes = 200.0 // 40분 * 5인
	}

	usgNumerator := playerPossEvents * (teamTotalMinutes / 5.0)
	usgDenominator := p.MinutesPlayed * teamPossEvents
	usgPct := SafeDiv(usgNumerator, usgDenominator, 0.0) * 100.0

	// 3. 포제션 및 분당 스탯 변환
	// 코트 위 실측 포제션이 있으면 우선 적용, 없으면 팀 포제션 스케일링
	var effectivePoss float64
	if ctx.OnCourtPoss > 0.0 {
		effectivePoss = ctx.OnCourtPoss
	} else {
		teamPoss := c.CalculatePossessions(t)
		// 선수 출전시간 비율에 따른 추정
		effectivePoss = teamPoss * SafeDiv(p.MinutesPlayed, c.StandardMinutes, 0.0)
	}

	// Per 100 Possessions (Stat / EffectivePoss * 100)
	per100PTS := SafeDiv(float64(p.Points), effectivePoss, 0.0) * 100.0
	per100REB := SafeDiv(float64(p.TRB), effectivePoss, 0.0) * 100.0
	per100AST := SafeDiv(float64(p.AST), effectivePoss, 0.0) * 100.0
	per100STL := SafeDiv(float64(p.STL), effectivePoss, 0.0) * 100.0
	per100BLK := SafeDiv(float64(p.BLK), effectivePoss, 0.0) * 100.0
	per100TOV := SafeDiv(float64(p.TOV), effectivePoss, 0.0) * 100.0

	// 분당 득점 효율 (PTS / Minutes)
	ratePerMinPTS := SafeDiv(float64(p.Points), p.MinutesPlayed, 0.0)

	// 4. John Hollinger Game Score
	// GameScore = PTS + 0.4*FGM - 0.7*FGA - 0.4*(FTA - FTM) + 0.7*ORB + 0.3*DRB + STL + 0.7*AST + 0.7*BLK - 0.4*PF - TOV
	gameScore := float64(p.Points) +
		0.4*float64(p.FGM) -
		0.7*float64(p.FGA) -
		0.4*float64(p.FTA-p.FTM) +
		0.7*float64(p.ORB) +
		0.3*float64(p.DRB) +
		float64(p.STL) +
		0.7*float64(p.AST) +
		0.7*float64(p.BLK) -
		0.4*float64(p.PF) -
		float64(p.TOV)

	return domain.AdvancedStats{
		TSPercentage:  tsPct,
		EFGPercentage: efgPct,
		USGPercentage: usgPct,
		ASTtoTORatio:  astToTo,
		Per100PTS:     per100PTS,
		Per100REB:     per100REB,
		Per100AST:     per100AST,
		Per100STL:     per100STL,
		Per100BLK:     per100BLK,
		Per100TOV:     per100TOV,
		RatePerMinPTS:  ratePerMinPTS,
		GameScore:      gameScore,
		GameScorePer40: SafeDiv(40.0*gameScore, p.MinutesPlayed, 0.0),
	}
}
