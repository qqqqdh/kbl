package domain

// GameSimulationResult는 두 구단 간의 단일 경기 시뮬레이션 결과입니다.
type GameSimulationResult struct {
	Season             int           `json:"season"`
	HomeTeamID         string        `json:"home_team_id"`
	HomeTeamName       string        `json:"home_team_name"`
	AwayTeamID         string        `json:"away_team_id"`
	AwayTeamName       string        `json:"away_team_name"`
	NeutralSite        bool          `json:"neutral_site"`
	ExpectedPace       float64       `json:"expected_pace"`
	ExpectedHomeScore  float64       `json:"expected_home_score"`
	ExpectedAwayScore  float64       `json:"expected_away_score"`
	ExpectedTotalScore float64       `json:"expected_total_score"`
	ExpectedMargin     float64       `json:"expected_margin"` // Home - Away
	HomeWinProbability float64       `json:"home_win_probability"`
	AwayWinProbability float64       `json:"away_win_probability"`
	RecommendedSpread  float64       `json:"recommended_spread"` // Home spread (e.g. -3.5)
	OverUnderLine      float64       `json:"over_under_line"`
	KeyMatchups        []MatchupPair `json:"key_matchups,omitempty"`
}

// MatchupPair는 주요 포지션별 맞대결 선수 요약입니다.
type MatchupPair struct {
	Position      string  `json:"position"`
	HomePlayer    string  `json:"home_player"`
	HomeProjPPG   float64 `json:"home_proj_ppg"`
	AwayPlayer    string  `json:"away_player"`
	AwayProjPPG   float64 `json:"away_proj_ppg"`
	AdvantageTeam string  `json:"advantage_team"`
}

// TeamSimSummary는 몬테카를로 N회 시뮬레이션 결과 구단별 종합 통계입니다.
type TeamSimSummary struct {
	TeamID                  string     `json:"team_id"`
	TeamName                string     `json:"team_name"`
	ExpectedWins            float64    `json:"expected_wins"`
	ExpectedLosses          float64    `json:"expected_losses"`
	WinInterval90           [2]float64 `json:"win_interval_90"`             // 5th, 95th percentile
	ChampionshipProb        float64    `json:"championship_prob"`           // 정규시즌 1위(우승) 확률 (%) - 하위 호환
	RegularSeasonWinnerProb float64    `json:"regular_season_winner_prob"` // 정규시즌 1위(우승) 확률 (%)
	SemifinalsByeProb       float64    `json:"semifinals_bye_prob"`         // 1~2위 4강 직행 확률 (%)
	PlayoffProb             float64    `json:"playoff_prob"`                // 1~6위 플레이오프 진출 확률 (%)
	RankDistribution        []float64  `json:"rank_distribution"`           // 1위~10위 각각의 확률 (%) (10 elements)
}

// SeasonSimulationResult는 정규시즌 몬테카를로 시뮬레이션 최종 집계입니다.
type SeasonSimulationResult struct {
	TargetSeason     int              `json:"target_season"`
	TotalSimulations int              `json:"total_simulations"`
	Seed             int64            `json:"seed,omitempty"`
	Teams            []TeamSimSummary `json:"teams"`
}
