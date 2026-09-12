package projection

import (
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
)

// OpportunityAssessment holds the 4-way decomposition components.
type OpportunityAssessment struct {
	ProbActive       float64
	ConditionalGP    float64
	ConditionalMPG   float64
	RatePerMinutePTS float64
	StatusReason     string
}

// EstimateOpportunity calculates empirical P(GP > 0), E[GP | GP > 0], and 4-way decomposition.
func EstimateOpportunity(
	history map[int]domain.SeasonStats,
	target int,
	kind string,
	c domain.SeasonContext,
	conditionalGP float64,
	conditionalMPG float64,
	ratePerMinPTS float64,
	p *config.Params,
) OpportunityAssessment {
	prevSeason := history[target-1]
	hasPrevSeason := prevSeason.GP > 0
	hasConfirmedTeam := c.TeamID != ""

	prob := 0.76
	reason := "DOMESTIC_RETURNING_PRIOR"

	if kind == "1" {
		// Foreign players
		if hasConfirmedTeam {
			prob = 0.96
			reason = "FOREIGN_CONFIRMED_CONTRACT"
		} else if hasPrevSeason {
			// Played in T-1, unconfirmed contract for T
			prob = p.Opportunity.ForeignUncontractedProb
			if prob <= 0 {
				prob = 0.30
			}
			reason = "FOREIGN_UNCONFIRMED_RETENTION"
		} else {
			// Missed T-1
			prob = 0.12
			reason = "FOREIGN_ABSENT_PREV_SEASON"
		}
	} else {
		// Domestic players
		if hasConfirmedTeam {
			prob = p.Opportunity.DomesticFAProb
			if prob <= 0 {
				prob = 0.95
			}
			reason = "DOMESTIC_CONFIRMED_ROSTER"
		} else if hasPrevSeason {
			prob = 0.76
			reason = "DOMESTIC_RETURNING_PRIOR"
		} else {
			if c.MilitaryReturn {
				prob = 0.90
				reason = "DOMESTIC_MILITARY_RETURN"
			} else {
				prob = 0.32
				reason = "DOMESTIC_ABSENT_PREV_SEASON"
			}
		}
	}

	if c.InjuryRisk {
		prob *= (1.0 - p.Opportunity.InjuryDNPProb)
		reason += "_INJURY_RISK"
	}

	if prob > 1.0 {
		prob = 1.0
	} else if prob < 0.01 {
		prob = 0.01
	}

	return OpportunityAssessment{
		ProbActive:       prob,
		ConditionalGP:    conditionalGP,
		ConditionalMPG:   conditionalMPG,
		RatePerMinutePTS: ratePerMinPTS,
		StatusReason:     reason,
	}
}
