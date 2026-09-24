package domain

import "time"

// Season is keyed by its starting year: 2025 means the 2025-2026 regular season.
type Season struct {
	Year          int       `json:"year"`
	Name          string    `json:"name"`
	SourceCode    int       `json:"source_code"`
	Start         time.Time `json:"start"`
	End           time.Time `json:"end"`
	ExpectedGames int       `json:"expected_games"`
	Complete      bool      `json:"complete"`
}
type PlayerInfo struct {
	ID          string `json:"player_id"`
	Name        string `json:"name"`
	BirthDate   string `json:"birth_date,omitempty"`
	BirthSource string `json:"birth_source,omitempty"`
}

// Context is optional, dated pre-season evidence. Unknown injury/military/coach status
// is not inferred from missed games. A later record cannot enter an earlier forecast.
type SeasonContext struct {
	PlayerID       string    `json:"player_id"`
	TargetSeason   int       `json:"target_season"`
	KnownAt        time.Time `json:"known_at"`
	Source         string    `json:"source"`
	TeamID         string    `json:"team_id,omitempty"`
	Position       string    `json:"position,omitempty"`
	PlayerKind     string    `json:"player_kind,omitempty"`
	Rookie         bool      `json:"rookie"`
	MilitaryReturn bool      `json:"military_return"`
	CoachChanged   bool      `json:"coach_changed"`
	InjuryRisk     bool      `json:"injury_risk"`
	DraftPick      int       `json:"draft_pick,omitempty"`
}
type SeasonStats struct {
	PlayerID                        string  `json:"player_id"`
	Name                            string  `json:"name"`
	Season                          int     `json:"season"`
	TeamID                          string  `json:"team_id"`
	Position                        string  `json:"position"`
	PlayerKind                      string  `json:"player_kind"`
	GP                              int     `json:"gp"`
	TeamGames                       int     `json:"team_games"`
	Minutes                         float64 `json:"minutes"`
	Points, REB, AST, STL, BLK, TOV int
	FGA, FGM, FG3A, FG3M, FTA, FTM  int
	ORB, DRB, PF                    int
	// Possessions and usage denominators use game-specific team context, including OT.
	Possessions      float64   `json:"possessions"`
	UsageDenominator float64   `json:"usage_denominator"`
	LastGame         time.Time `json:"last_game"`
	CollectedAt      time.Time `json:"collected_at"`
}

func (s SeasonStats) MPG() float64 {
	if s.GP == 0 {
		return 0
	}
	return s.Minutes / float64(s.GP)
}

type TeamSeason struct {
	TeamID               string
	Season, Games        int
	Possessions, Minutes float64
	Points, OppPoints    float64
}

func (t TeamSeason) Pace() float64 {
	if t.Minutes == 0 {
		return 0
	}
	return t.Possessions / (t.Minutes / 5) * 40
}

type Dataset struct {
	Seasons map[int]Season
	Players map[string]PlayerInfo
	Stats   map[string]map[int]SeasonStats
	Teams   map[int]map[string]TeamSeason
}
type ErrorMetrics struct {
	N       int     `json:"n"`
	MAE     float64 `json:"mae"`
	RMSE    float64 `json:"rmse"`
	Bias    float64 `json:"bias"`
	Within1 float64 `json:"within_1_pct"`
	Within2 float64 `json:"within_2_pct"`
}
type ModelEvaluation struct {
	Metrics           map[string]ErrorMetrics `json:"metrics"`
	PPGImprovementPct *float64                `json:"ppg_improvement_vs_carryover_pct"`
}
type PredictionValues struct {
	GP       float64 `json:"gp"`
	MPG      float64 `json:"mpg"`
	PPG      float64 `json:"ppg"`
	RPG      float64 `json:"rpg"`
	APG      float64 `json:"apg"`
	SPG      float64 `json:"spg"`
	BPG      float64 `json:"bpg"`
	FG3M     float64 `json:"3pm"`
	TotalPTS float64 `json:"total_pts"`
}
type PlayerEvaluation struct {
	PlayerID        string                      `json:"player_id"`
	Name            string                      `json:"name"`
	TrainingSeasons int                         `json:"training_seasons"`
	TrainingMinutes float64                     `json:"training_minutes"`
	Actual          PredictionValues            `json:"actual"`
	Predictions     map[string]PredictionValues `json:"predictions"`
	Flags           []string                    `json:"flags"`
}
type BacktestReport struct {
	TargetSeason     int                                   `json:"target_season"`
	TrainingSeasons  []int                                 `json:"training_seasons"`
	Cutoff           time.Time                             `json:"forecast_cutoff"`
	GeneratedAt      time.Time                             `json:"generated_at"`
	ModelVersion     string                                `json:"model_version"`
	ParamsHash       string                                `json:"params_sha256"`
	TrainingDataHash string                                `json:"training_data_sha256"`
	SamplePlayers    int                                   `json:"sample_players"`
	ActivePlayers    int                                   `json:"active_players"`
	ReturningPlayers int                                   `json:"returning_players"`
	UnseenPlayers    int                                   `json:"unseen_players_excluded"`
	NoTargetGames    int                                   `json:"training_players_without_target_appearances"`
	Models           map[string]ModelEvaluation            `json:"models"`
	Cohorts          map[string]map[string]ModelEvaluation `json:"cohorts"`
	Coverage50Pct    float64                               `json:"coverage_50_pct,omitempty"`
	Coverage80Pct    float64                               `json:"coverage_80_pct,omitempty"`
	Coverage90Pct    float64                               `json:"coverage_90_pct,omitempty"`
	Players          []PlayerEvaluation                    `json:"players"`
	Notes            []string                              `json:"notes"`
}
