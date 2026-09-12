package projection

import (
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	"math"
	"testing"
)

func testParams() *config.Params {
	p := &config.Params{}
	p.Opportunity.ForeignUncontractedProb = 0.05
	p.Opportunity.DomesticFAProb = 0.95
	p.Opportunity.InjuryDNPProb = 0.40
	p.ColdStart.RookieLotteryMPG = 18.5
	p.ColdStart.RookieRound1MPG = 12.0
	p.ColdStart.RookieRound2MPG = 5.0
	p.ColdStart.ForeignCenterMPG = 26.0
	p.ColdStart.ForeignGuardMPG = 24.0
	p.Roles.UsageCrowdingDiscount = 0.08
	p.Roles.SoloOptionBoost = 0.10
	p.Adjustments.RookieForeignPriorDiscount = 0.92
	return p
}

func TestOpportunityModel_Decomposition(t *testing.T) {
	p := testParams()

	// 1. Uncontracted Foreign Player (e.g., Paris Bass scenario)
	hist := map[int]domain.SeasonStats{
		2024: {GP: 54, Points: 1300, Minutes: 1600},
	}
	oppUncontracted := EstimateOpportunity(hist, 2025, "1", domain.SeasonContext{}, 52.0, 30.0, 0.65, p)
	if oppUncontracted.ProbActive != 0.05 {
		t.Fatalf("expected 0.05 for uncontracted foreign, got %f", oppUncontracted.ProbActive)
	}
	totalPts := oppUncontracted.ProbActive * oppUncontracted.ConditionalGP * oppUncontracted.ConditionalMPG * oppUncontracted.RatePerMinutePTS
	if totalPts > 100.0 {
		t.Fatalf("uncontracted foreign total pts should be heavily discounted, got %f", totalPts)
	}

	// 2. Confirmed Foreign Contract
	oppConfirmed := EstimateOpportunity(hist, 2025, "1", domain.SeasonContext{TeamID: "A"}, 52.0, 30.0, 0.65, p)
	if oppConfirmed.ProbActive != 0.96 {
		t.Fatalf("expected 0.96 for confirmed foreign contract, got %f", oppConfirmed.ProbActive)
	}

	// 3. Domestic Returning Player
	domHist := map[int]domain.SeasonStats{
		2024: {GP: 50, Points: 600, Minutes: 1400},
	}
	oppDom := EstimateOpportunity(domHist, 2025, "0", domain.SeasonContext{TeamID: "A"}, 50.0, 28.0, 0.40, p)
	if oppDom.ProbActive != 0.95 {
		t.Fatalf("expected 0.95 for domestic player with team, got %f", oppDom.ProbActive)
	}

	// 4. Domestic Player with Injury Risk
	oppInjury := EstimateOpportunity(domHist, 2025, "0", domain.SeasonContext{TeamID: "A", InjuryRisk: true}, 50.0, 28.0, 0.40, p)
	expectedProb := 0.95 * (1.0 - 0.40)
	if math.Abs(oppInjury.ProbActive-expectedProb) > 1e-6 {
		t.Fatalf("expected %f for injured domestic player, got %f", expectedProb, oppInjury.ProbActive)
	}
}

func TestColdStart_HierarchicalPriors(t *testing.T) {
	p := testParams()

	// 1. Lottery Rookie (Pick 1)
	lottery := ComputeColdStart("0", "GD", domain.SeasonContext{DraftPick: 1}, p)
	if lottery.MPG != 18.5 || lottery.GP != 44.0 {
		t.Fatalf("wrong lottery coldstart: %+v", lottery)
	}

	// 2. Round 1 Mid/Late Rookie (Pick 7)
	round1 := ComputeColdStart("0", "FD", domain.SeasonContext{DraftPick: 7}, p)
	if round1.MPG != 12.0 || round1.GP != 34.0 {
		t.Fatalf("wrong round1 coldstart: %+v", round1)
	}

	// 3. Round 2 Rookie (Pick 15)
	round2 := ComputeColdStart("0", "C", domain.SeasonContext{DraftPick: 15}, p)
	if round2.MPG != 5.0 || round2.GP != 18.0 {
		t.Fatalf("wrong round2 coldstart: %+v", round2)
	}

	// 4. New Foreign Import (Center)
	foreignC := ComputeColdStart("1", "C", domain.SeasonContext{}, p)
	if foreignC.MPG != 26.0 || foreignC.RateScale != 0.92 {
		t.Fatalf("wrong foreign center coldstart: %+v", foreignC)
	}

	// 5. New Asia Quota
	asia := ComputeColdStart("2", "GD", domain.SeasonContext{}, p)
	if asia.MPG != 22.0 || asia.GP != 44.0 {
		t.Fatalf("wrong asia quota coldstart: %+v", asia)
	}
}
