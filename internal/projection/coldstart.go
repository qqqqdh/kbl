package projection

import (
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
)

// ColdStartProfile provides the initial baseline minutes, games, and rate scaling for an unseen player.
type ColdStartProfile struct {
	GP          float64
	MPG         float64
	RateScale   float64
	Flags       []string
	Limitations []string
}

// ComputeColdStart determines appropriate prior benchmarks for players without historical KBL box scores.
func ComputeColdStart(
	kind string,
	pos string,
	c domain.SeasonContext,
	p *config.Params,
) ColdStartProfile {
	prof := ColdStartProfile{
		GP:          25.0,
		MPG:         10.0,
		RateScale:   1.0,
		Flags:       []string{domain.FlagRookie},
		Limitations: []string{"COLD_START_HIERARCHICAL_PRIOR"},
	}

	if kind == "1" {
		// New Foreign Import
		prof.Flags = append(prof.Flags, "FLAG_NEW_FOREIGN_IMPORT")
		prof.GP = 46.0
		if position(pos) == "C" || position(pos) == "F" {
			prof.MPG = p.ColdStart.ForeignCenterMPG
		} else {
			prof.MPG = p.ColdStart.ForeignGuardMPG
		}
		prof.RateScale = p.Adjustments.RookieForeignPriorDiscount
		prof.Limitations = append(prof.Limitations, "COLD_START_FOREIGN_BENCHMARK")
		return prof
	}

	if kind == "2" {
		// Asia Quota Player
		prof.Flags = append(prof.Flags, "FLAG_NEW_ASIA_QUOTA")
		prof.GP = 44.0
		prof.MPG = 22.0
		prof.RateScale = 0.95
		prof.Limitations = append(prof.Limitations, "COLD_START_ASIA_QUOTA_BENCHMARK")
		return prof
	}

	// Domestic Rookie
	pick := c.DraftPick
	if pick > 0 && pick <= 4 {
		// Lottery Pick (Tier 1)
		prof.Flags = append(prof.Flags, "FLAG_ROOKIE_LOTTERY_TIER1")
		prof.GP = 44.0
		prof.MPG = p.ColdStart.RookieLotteryMPG
		prof.RateScale = 1.05
	} else if pick > 4 && pick <= 10 {
		// Round 1 Mid/Late (Tier 2)
		prof.Flags = append(prof.Flags, "FLAG_ROOKIE_ROUND1_TIER2")
		prof.GP = 34.0
		prof.MPG = p.ColdStart.RookieRound1MPG
		prof.RateScale = 0.95
	} else {
		// Round 2+ or Undrafted (Tier 3)
		prof.Flags = append(prof.Flags, "FLAG_ROOKIE_LATE_TIER3")
		prof.GP = 18.0
		prof.MPG = p.ColdStart.RookieRound2MPG
		prof.RateScale = 0.85
	}
	prof.Limitations = append(prof.Limitations, "COLD_START_DRAFT_TIER_PRIOR")
	return prof
}
