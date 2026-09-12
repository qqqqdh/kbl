package config

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"time"
)

// Params는 Marcel 및 에이징, 벤치마크 파라미터를 담는 구조체입니다.
type Params struct {
	Marcel struct {
		WeightT1  float64 `json:"weight_t1"`
		WeightT2  float64 `json:"weight_t2"`
		WeightT3  float64 `json:"weight_t3"`
		CCounting float64 `json:"c_counting"`
		CRate     float64 `json:"c_rate"`
	} `json:"marcel"`
	Aging struct {
		PeakAge        int     `json:"peak_age"`
		DevRateU24     float64 `json:"dev_rate_u24"`
		DeclineRate31p float64 `json:"decline_rate_31p"`
		MPGDecline31p  float64 `json:"mpg_decline_31p"`
	} `json:"aging"`
	Adjustments struct {
		MilitaryReturnRateFactor   float64 `json:"military_return_rate_factor"`
		MilitaryReturnMPGFactor    float64 `json:"military_return_mpg_factor"`
		RookieForeignPriorDiscount float64 `json:"rookie_foreign_prior_discount"`
		CoachChangePaceReversion   float64 `json:"coach_change_pace_reversion"`
	} `json:"adjustments"`
	Benchmarks struct {
		KBLStandardPace  float64 `json:"kbl_standard_pace"`
		LeagueGPLimit    int     `json:"league_gp_limit"`
		MinSampleMinutes float64 `json:"min_sample_minutes"`
	} `json:"benchmarks"`
	Model struct {
		GPRegressionSeasons  float64 `json:"gp_regression_seasons"`
		MinGroupMinutes      float64 `json:"min_group_minutes"`
		LowSampleMinutes     float64 `json:"low_sample_minutes"`
		LowSamplePriorWeight float64 `json:"low_sample_prior_weight"`
		InjuryGPFactor       float64 `json:"injury_gp_factor"`
		TransferMPGReversion float64 `json:"transfer_mpg_reversion"`
		RookieMPGFactor      float64 `json:"rookie_mpg_factor"`
		AgeDate              string  `json:"age_date"`
	} `json:"model"`
	Opportunity struct {
		ForeignUncontractedProb float64 `json:"foreign_uncontracted_prob"`
		DomesticFAProb          float64 `json:"domestic_fa_prob"`
		InjuryDNPProb           float64 `json:"injury_dnp_prob"`
	} `json:"opportunity"`
	ColdStart struct {
		RookieLotteryMPG float64 `json:"rookie_lottery_mpg"`
		RookieRound1MPG  float64 `json:"rookie_round1_mpg"`
		RookieRound2MPG  float64 `json:"rookie_round2_mpg"`
		ForeignCenterMPG float64 `json:"foreign_center_mpg"`
		ForeignGuardMPG  float64 `json:"foreign_guard_mpg"`
	} `json:"coldstart"`
	Roles struct {
		UsageCrowdingDiscount float64 `json:"usage_crowding_discount"`
		SoloOptionBoost       float64 `json:"solo_option_boost"`
	} `json:"roles"`
	Intervals struct {
		Enabled             bool    `json:"enabled"`
		Method              string  `json:"method"`
		Alpha80             float64 `json:"alpha_80"`
		Alpha90             float64 `json:"alpha_90"`
		StarterMPGThreshold float64 `json:"starter_mpg_threshold"`
		MinTierSamples      int     `json:"min_tier_samples"`
	} `json:"intervals"`
}

// LoadParams는 JSON 파일에서 파라미터를 로드하고 유효성을 검증합니다.
func LoadParams(filepath string) (*Params, error) {
	data, err := os.ReadFile(filepath)
	if err != nil {
		return nil, fmt.Errorf("failed to read params file: %w", err)
	}

	var p Params
	if err := json.Unmarshal(data, &p); err != nil {
		return nil, fmt.Errorf("failed to parse params json: %w", err)
	}

	if err := p.Validate(); err != nil {
		return nil, err
	}

	return &p, nil
}

// Validate는 파라미터 값의 유효 범위를 검증합니다.
func (p *Params) Validate() error {
	if p.Marcel.WeightT1 <= 0 || p.Marcel.WeightT2 <= 0 || p.Marcel.WeightT3 <= 0 {
		return fmt.Errorf("marcel weights must be positive")
	}
	if p.Marcel.CCounting <= 0 || p.Marcel.CRate <= 0 {
		return fmt.Errorf("marcel C values must be positive")
	}
	if p.Aging.PeakAge < 20 || p.Aging.PeakAge > 35 {
		return fmt.Errorf("peak age must be between 20 and 35")
	}
	if p.Benchmarks.KBLStandardPace <= 0 {
		return fmt.Errorf("standard pace must be positive")
	}
	if p.Benchmarks.LeagueGPLimit <= 0 {
		return fmt.Errorf("league_gp_limit must be positive")
	}
	if p.Model.GPRegressionSeasons < 0 || p.Model.MinGroupMinutes <= 0 || p.Model.LowSampleMinutes <= 0 {
		return fmt.Errorf("invalid model sample parameters")
	}
	for _, v := range []float64{p.Model.LowSamplePriorWeight, p.Model.InjuryGPFactor, p.Model.TransferMPGReversion, p.Model.RookieMPGFactor, p.Adjustments.MilitaryReturnRateFactor, p.Adjustments.MilitaryReturnMPGFactor, p.Adjustments.RookieForeignPriorDiscount, p.Adjustments.CoachChangePaceReversion, p.Aging.DevRateU24, p.Aging.DeclineRate31p, p.Aging.MPGDecline31p} {
		if math.IsNaN(v) || math.IsInf(v, 0) || v < 0 || v > 1 {
			return fmt.Errorf("model fractions must be finite and between zero and one")
		}
	}
	if p.Opportunity.ForeignUncontractedProb <= 0 {
		p.Opportunity.ForeignUncontractedProb = 0.05
	}
	if p.Opportunity.DomesticFAProb <= 0 {
		p.Opportunity.DomesticFAProb = 0.95
	}
	if p.Opportunity.InjuryDNPProb <= 0 {
		p.Opportunity.InjuryDNPProb = 0.40
	}
	if p.ColdStart.RookieLotteryMPG <= 0 {
		p.ColdStart.RookieLotteryMPG = 18.5
	}
	if p.ColdStart.RookieRound1MPG <= 0 {
		p.ColdStart.RookieRound1MPG = 12.0
	}
	if p.ColdStart.RookieRound2MPG <= 0 {
		p.ColdStart.RookieRound2MPG = 5.0
	}
	if p.ColdStart.ForeignCenterMPG <= 0 {
		p.ColdStart.ForeignCenterMPG = 26.0
	}
	if p.ColdStart.ForeignGuardMPG <= 0 {
		p.ColdStart.ForeignGuardMPG = 24.0
	}
	if p.Roles.UsageCrowdingDiscount <= 0 {
		p.Roles.UsageCrowdingDiscount = 0.08
	}
	if p.Roles.SoloOptionBoost <= 0 {
		p.Roles.SoloOptionBoost = 0.10
	}
	if p.Intervals.Alpha80 <= 0 || p.Intervals.Alpha80 >= 1 {
		p.Intervals.Alpha80 = 0.20
	}
	if p.Intervals.Alpha90 <= 0 || p.Intervals.Alpha90 >= 1 {
		p.Intervals.Alpha90 = 0.10
	}
	if p.Intervals.StarterMPGThreshold <= 0 {
		p.Intervals.StarterMPGThreshold = 20.0
	}
	if p.Intervals.MinTierSamples <= 0 {
		p.Intervals.MinTierSamples = 30
	}
	if p.Intervals.Method == "" {
		p.Intervals.Method = "conformal_empirical_quantile"
	}
	if _, err := time.Parse("01-02", p.Model.AgeDate); err != nil {
		return fmt.Errorf("model.age_date must be MM-DD")
	}
	return nil
}
