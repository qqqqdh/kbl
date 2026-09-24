package projection

import (
	"context"
	"fmt"
	"math"
	"sort"

	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
)

// ResidualTier는 특정 선수 집합의 경험적 잔차 분위수를 저장합니다.
type ResidualTier struct {
	N   int     `json:"n"`
	Q05 float64 `json:"q05"`
	Q10 float64 `json:"q10"`
	Q25 float64 `json:"q25"`
	Q75 float64 `json:"q75"`
	Q90 float64 `json:"q90"`
	Q95 float64 `json:"q95"`
}

// PlayerResidual는 과거 홀드아웃 시즌의 실측치와 모델 예측치 오차를 기록합니다.
type PlayerResidual struct {
	PlayerID     string
	Season       int
	ProjectedMPG float64
	ActualPPG    float64
	PredictedPPG float64
	ActualRPG    float64
	PredictedRPG float64
	ActualAPG    float64
	PredictedAPG float64
}

// ConformalCalibrator는 무모수 경험적 잔차 분위수를 바탕으로 80%/90% 예측 구간을 산출합니다.
type ConformalCalibrator struct {
	totalSamples int
	tiers        map[string]map[string]ResidualTier // tier -> stat -> ResidualTier
	params       *config.Params
}

// quantile computes the p-th empirical quantile with linear interpolation from sorted values.
func quantile(sorted []float64, p float64) float64 {
	n := len(sorted)
	if n == 0 {
		return 0
	}
	if n == 1 {
		return sorted[0]
	}
	idx := p * float64(n-1)
	lo := int(math.Floor(idx))
	hi := int(math.Ceil(idx))
	if lo == hi {
		return sorted[lo]
	}
	fraction := idx - float64(lo)
	return sorted[lo] + fraction*(sorted[hi]-sorted[lo])
}

// NewConformalCalibratorFromResiduals는 사전에 수집된 잔차 목록으로부터 캘리브레이터를 초기화합니다.
func NewConformalCalibratorFromResiduals(params *config.Params, residuals []PlayerResidual) *ConformalCalibrator {
	if params == nil {
		params = &config.Params{}
	}
	threshold := params.Intervals.StarterMPGThreshold
	if threshold <= 0 {
		threshold = 20.0
	}

	// Tiers: STARTER, BENCH, ALL
	tierPools := map[string]map[string][]float64{
		"STARTER": {"ppg": {}, "rpg": {}, "apg": {}},
		"BENCH":   {"ppg": {}, "rpg": {}, "apg": {}},
		"ALL":     {"ppg": {}, "rpg": {}, "apg": {}},
	}

	for _, r := range residuals {
		ppgErr := r.ActualPPG - r.PredictedPPG
		rpgErr := r.ActualRPG - r.PredictedRPG
		apgErr := r.ActualAPG - r.PredictedAPG

		tierPools["ALL"]["ppg"] = append(tierPools["ALL"]["ppg"], ppgErr)
		tierPools["ALL"]["rpg"] = append(tierPools["ALL"]["rpg"], rpgErr)
		tierPools["ALL"]["apg"] = append(tierPools["ALL"]["apg"], apgErr)

		targetTier := "BENCH"
		if r.ProjectedMPG >= threshold {
			targetTier = "STARTER"
		}
		tierPools[targetTier]["ppg"] = append(tierPools[targetTier]["ppg"], ppgErr)
		tierPools[targetTier]["rpg"] = append(tierPools[targetTier]["rpg"], rpgErr)
		tierPools[targetTier]["apg"] = append(tierPools[targetTier]["apg"], apgErr)
	}

	tiers := make(map[string]map[string]ResidualTier)
	for tierName, stats := range tierPools {
		tiers[tierName] = make(map[string]ResidualTier)
		for statName, values := range stats {
			if len(values) == 0 {
				continue
			}
			sort.Float64s(values)
			tiers[tierName][statName] = ResidualTier{
				N:   len(values),
				Q05: quantile(values, 0.05),
				Q10: quantile(values, 0.10),
				Q25: quantile(values, 0.25),
				Q75: quantile(values, 0.75),
				Q90: quantile(values, 0.90),
				Q95: quantile(values, 0.95),
			}
		}
	}

	return &ConformalCalibrator{
		totalSamples: len(residuals),
		tiers:        tiers,
		params:       params,
	}
}

// CalibrateHoldouts는 대상 시즌 T 이전(Strictly < T)의 홀드아웃 시즌 잔차만을 수집하여 캘리브레이터를 생성합니다.
// 미래 정보 누수를 원천 차단하기 위해 T 이상의 시즌은 포함하지 않습니다.
func CalibrateHoldouts(ctx context.Context, repo DataRepository, params *config.Params, targetSeason int) (*ConformalCalibrator, error) {
	var residuals []PlayerResidual

	// 2018년부터 데이터가 존재하므로, 3년 학습이 가능한 2021년 이후의 과거 시즌들을 검증 표본으로 사용
	for pastSeason := 2021; pastSeason < targetSeason; pastSeason++ {
		trainYears := TrainingYears(pastSeason)
		train, err := repo.LoadDataset(ctx, trainYears)
		if err != nil {
			continue
		}
		actual, err := repo.LoadDataset(ctx, []int{pastSeason})
		if err != nil {
			continue
		}

		engine := NewMarcelEngine(repo, params)
		cutoff := engine.cutoff(pastSeason)

		for id, sMap := range actual.Stats {
			a := sMap[pastSeason]
			if a.GP == 0 {
				continue
			}

			hasHist := false
			for _, y := range trainYears {
				if train.Stats[id][y].GP > 0 {
					hasHist = true
					break
				}
			}
			if !hasHist {
				continue
			}

			c, _ := repo.GetContext(ctx, id, pastSeason, cutoff)
			pred, err := engine.project(train, id, pastSeason, c)
			if err != nil {
				continue
			}

			actGP := float64(a.GP)
			residuals = append(residuals, PlayerResidual{
				PlayerID:     id,
				Season:       pastSeason,
				ProjectedMPG: pred.ProjectedMPG,
				ActualPPG:    float64(a.Points) / actGP,
				PredictedPPG: pred.ProjectedPPG,
				ActualRPG:    float64(a.REB) / actGP,
				PredictedRPG: pred.ProjectedRPG,
				ActualAPG:    float64(a.AST) / actGP,
				PredictedAPG: pred.ProjectedAPG,
			})
		}
	}

	if len(residuals) == 0 {
		return nil, fmt.Errorf("no pre-target historical residuals available for calibration")
	}

	return NewConformalCalibratorFromResiduals(params, residuals), nil
}

// SampleSize는 캘리브레이션에 사용된 총 과거 잔차 표본 수를 반환합니다.
func (c *ConformalCalibrator) SampleSize() int {
	if c == nil {
		return 0
	}
	return c.totalSamples
}

// Intervals는 주어진 지표와 예측값, 예상 출전시간을 바탕으로 80% 및 90% 예측 구간을 산출합니다.
// 음수 스탯 발생을 방지하기 위해 하한값은 0으로 클램핑됩니다.
func (c *ConformalCalibrator) Intervals(stat string, predVal float64, predMPG float64) *domain.PredictionIntervals {
	if c == nil || c.totalSamples == 0 {
		return nil
	}

	threshold := c.params.Intervals.StarterMPGThreshold
	if threshold <= 0 {
		threshold = 20.0
	}
	minSamples := c.params.Intervals.MinTierSamples
	if minSamples <= 0 {
		minSamples = 30
	}

	targetTier := "BENCH"
	if predMPG >= threshold {
		targetTier = "STARTER"
	}

	tier, ok := c.tiers[targetTier][stat]
	if !ok || tier.N < minSamples {
		tier, ok = c.tiers["ALL"][stat]
		if !ok || tier.N == 0 {
			return nil
		}
	}

	return &domain.PredictionIntervals{
		Interval50: domain.IntervalRange{
			Lower: math.Max(0, predVal+tier.Q25),
			Upper: math.Max(0, predVal+tier.Q75),
		},
		Interval80: domain.IntervalRange{
			Lower: math.Max(0, predVal+tier.Q10),
			Upper: math.Max(0, predVal+tier.Q90),
		},
		Interval90: domain.IntervalRange{
			Lower: math.Max(0, predVal+tier.Q05),
			Upper: math.Max(0, predVal+tier.Q95),
		},
	}
}
