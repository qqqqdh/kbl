package domain

import "time"

// 신뢰도 등급 상수 정의
const (
	ConfidenceGradeA = "GRADE_A" // High: 3시즌 연속 600분+, 결장률 < 15%, 이적/부상 없음
	ConfidenceGradeB = "GRADE_B" // Medium: 2시즌 400분+, 이적/감독교체/경미한 부상
	ConfidenceGradeC = "GRADE_C" // Low: 신인, 군 복무 복귀, 200분 미만 소표본, 장기 부상
)

// 상태 플래그 상수 정의
const (
	FlagRookie          = "FLAG_ROOKIE"           // 신인 선수 (과거 프로 기록 없음)
	FlagVeteran32P      = "FLAG_VETERAN_32P"      // 만 32세 이상 베테랑 (에이징 감쇠)
	FlagMilitaryReturn  = "FLAG_MILITARY_RETURN"  // 상무/군 복무 복귀자
	FlagTeamTransferred = "FLAG_TEAM_TRANSFERRED" // 최근 FA/트레이드 이적
	FlagCoachChanged    = "FLAG_COACH_CHANGED"    // 팀 감독 교체
	FlagInjuryRisk      = "FLAG_INJURY_RISK"      // 직전 시즌 장기 부상 이력
	FlagLowSample       = "FLAG_LOW_SAMPLE"       // 유효 출전시간 200분 미만 소표본
)

// IntervalRange는 하한과 상한을 가지는 신뢰 구간 모델입니다.
type IntervalRange struct {
	Lower float64 `json:"lower"`
	Upper float64 `json:"upper"`
}

// PredictionIntervals는 50%(핵심 IQR), 80% 및 90% 예측 구간 세트입니다.
type PredictionIntervals struct {
	Interval50 IntervalRange `json:"interval_50"`
	Interval80 IntervalRange `json:"interval_80"`
	Interval90 IntervalRange `json:"interval_90"`
}

// ProjectionMetadata는 예측의 신뢰도 및 모델 메타데이터입니다.
type ProjectionMetadata struct {
	ConfidenceGrade    string    `json:"confidence_grade"` // GRADE_A, GRADE_B, GRADE_C
	StatusFlags        []string  `json:"status_flags"`     // [FLAG_VETERAN_32P, FLAG_TEAM_TRANSFERRED]
	ModelVersion       string    `json:"model_version"`    // "marcel-kbl-v1.0"
	IsStale            bool      `json:"is_stale"`         // 캐시 서빙 여부
	StaleReason        string    `json:"stale_reason,omitempty"`
	GeneratedAt        time.Time `json:"generated_at"`
	TrainingWindow     []int     `json:"training_window"`
	DataAsOf           time.Time `json:"data_as_of"`
	ForecastCutoff     time.Time `json:"forecast_cutoff"`
	IntervalMethod     string    `json:"interval_method"`
	ResidualSampleSize int       `json:"residual_sample_size"`
	Limitations        []string  `json:"limitations"`
	ParamsHash         string    `json:"params_sha256"`
	ProjectedTeamPace  float64   `json:"projected_team_pace"`
}

// PlayerProjectionResult는 메인 볼륨, 서브 효율(과거 vs 예상), 예측 구간을 결합한 루트 결과물입니다.
type PlayerProjectionResult struct {
	PlayerID     string `json:"player_id"`
	PlayerName   string `json:"player_name"`
	TeamID       string `json:"team_id"`
	TargetSeason int    `json:"target_season"`
	AgeAtSeason  *int   `json:"age_at_season"`

	// 1. 4원 분해 및 출전 기회 지표 (4-Way Opportunity Decomposition)
	ProbActive       float64 `json:"prob_active"`        // P(GP > 0) 로스터 등록/실출전 확률
	ConditionalGP    float64 `json:"conditional_gp"`     // E[GP | GP > 0] 출전 시 예상 경기수
	ConditionalMPG   float64 `json:"conditional_mpg"`    // E[MPG | 출전] 경기당 평균 출전시간
	RatePerMinutePTS float64 `json:"rate_per_min_pts"`   // 분당 득점 생산력 (RatePerMin)

	// 2. 메인 볼륨 (Volume Projection)
	ProjectedGP       float64 `json:"projected_gp"`        // 예상 경기수 (= ProbActive × ConditionalGP)
	ProjectedMPG      float64 `json:"projected_mpg"`       // 예상 출전시간 (분)
	ProjectedPPG      float64 `json:"projected_ppg"`       // 예상 득점
	ProjectedRPG      float64 `json:"projected_rpg"`       // 예상 리바운드
	ProjectedAPG      float64 `json:"projected_apg"`       // 예상 어시스트
	ProjectedSPG      float64 `json:"projected_spg"`       // 예상 스틸
	ProjectedBPG      float64 `json:"projected_bpg"`       // 예상 블록
	Projected3PM      float64 `json:"projected_3pm"`       // 예상 3점 성공수
	ProjectedTotalPTS float64 `json:"projected_total_pts"` // 예상 시즌 총 득점 (= ProbActive × ConditionalGP × ConditionalMPG × RatePerMinutePTS)

	// 2. 예측 구간 (80% / 90% 하한 클램프 포함)
	PPGIntervals *PredictionIntervals `json:"ppg_intervals"`
	RPGIntervals *PredictionIntervals `json:"rpg_intervals"`
	APGIntervals *PredictionIntervals `json:"apg_intervals"`

	// 3. 서브 효율성 지표 (과거 관측치 vs 차기 시즌 예측치 분리)
	HistoricalAdvanced AdvancedStats `json:"historical_advanced"` // 최근 1~3시즌 실제 관측 효율
	ProjectedAdvanced  AdvancedStats `json:"projected_advanced"`  // 차기 시즌 예측 효율 (Marcel + 회귀)

	// 4. 모델 메타데이터 및 감사 플래그
	Metadata ProjectionMetadata `json:"metadata"`
}

// ValidationReport는 과거 시즌 백테스트 평가 리포트 모델입니다.
type ValidationReport struct {
	TestSeason     int     `json:"test_season"`
	SamplePlayers  int     `json:"sample_players"`
	PPGMAE         float64 `json:"ppg_mae"`
	PPGRMSE        float64 `json:"ppg_rmse"`
	Coverage50Pct  float64 `json:"coverage_50_pct"` // 50% 구간 적중률 (목표: 45%~55%)
	Coverage80Pct  float64 `json:"coverage_80_pct"` // 80% 구간 적중률 (목표: 76%~84%)
	Coverage90Pct  float64 `json:"coverage_90_pct"` // 90% 구간 적중률 (목표: 87%~93%)
	Baseline1MAE   float64 `json:"baseline_1_mae"`  // 3개년 단순 평균 MAE
	Baseline2MAE   float64 `json:"baseline_2_mae"`  // 직전 시즌 Carryover MAE
	Baseline3MAE   float64 `json:"baseline_3_mae"`  // Naive Marcel MAE
	ImprovementPct float64 `json:"improvement_pct"` // Baseline 대비 개선율
}

// RosterExclusion은 로스터 구성 시 제외된 선수와 사유를 기록합니다.
type RosterExclusion struct {
	PlayerID   string `json:"player_id"`
	PlayerName string `json:"player_name,omitempty"`
	Reason     string `json:"reason"`
}

// PlayerRosterProjection은 로스터 200분 균형화(Normalized)가 적용된 선수 예측치입니다.
type PlayerRosterProjection struct {
	PlayerID            string  `json:"player_id"`
	PlayerName          string  `json:"player_name"`
	Position            string  `json:"position"`
	PlayerKind          string  `json:"player_kind"`
	ProbActive          float64 `json:"prob_active"`
	ConditionalGP       float64 `json:"conditional_gp"`
	RawMPG              float64 `json:"raw_mpg"`
	NormalizedMPG       float64 `json:"normalized_mpg"`
	NormalizedPPG       float64 `json:"normalized_ppg"`
	NormalizedRPG       float64 `json:"normalized_rpg"`
	NormalizedAPG       float64 `json:"normalized_apg"`
	NormalizedSPG       float64 `json:"normalized_spg"`
	NormalizedBPG       float64 `json:"normalized_bpg"`
	Normalized3PM       float64 `json:"normalized_3pm"`
	NormalizedGameScore float64 `json:"normalized_game_score"`
	RatePerMinutePTS    float64 `json:"rate_per_min_pts"`
	ProjectedGP         float64 `json:"projected_gp"`
	ProjectedTotalPTS   float64 `json:"projected_total_pts"`
	ConfidenceGrade     string  `json:"confidence_grade"`

	// 5. 직전 시즌 실제 관측치 (예측치 vs 실제치 대조)
	ActualGP  float64 `json:"actual_gp"`
	ActualMPG float64 `json:"actual_mpg"`
	ActualPPG float64 `json:"actual_ppg"`
	ActualRPG float64 `json:"actual_rpg"`
	ActualAPG float64 `json:"actual_apg"`
}

// TeamProjectionResult는 단일 구단의 시즌 종합 예측 모델입니다.
type TeamProjectionResult struct {
	TeamID             string                   `json:"team_id"`
	TeamName           string                   `json:"team_name"`
	TargetSeason       int                      `json:"target_season"`
	RosterStatus       string                   `json:"roster_status"` // OFFICIAL_CONFIRMED, PARTIAL_INFERRED, INSUFFICIENT
	RosterWarnings     []string                 `json:"roster_warnings,omitempty"`
	ExcludedPlayers    []RosterExclusion        `json:"excluded_players,omitempty"`
	ProjectedPace      float64                  `json:"projected_pace"`
	ProjectedPPG       float64                  `json:"projected_ppg"`
	ProjectedOppPPG    float64                  `json:"projected_opp_ppg"`
	ProjectedORtg      float64                  `json:"projected_ortg"`
	ProjectedDRtg      float64                  `json:"projected_drtg"`
	ProjectedNetRating float64                  `json:"projected_net_rating"`
	PythagoreanWinPct  float64                  `json:"pythagorean_win_pct"`
	ProjectedWins      float64                  `json:"projected_wins"`
	ProjectedLosses    float64                  `json:"projected_losses"`
	TotalRosterMinutes float64                  `json:"total_roster_minutes"`
	Roster             []PlayerRosterProjection `json:"roster"`
}

// PlayoffSeed는 KBL 정규시즌 순위 및 플레이오프 시드 배정 결과입니다.
type PlayoffSeed struct {
	Seed     int     `json:"seed"`
	TeamID   string  `json:"team_id"`
	TeamName string  `json:"team_name"`
	Wins     float64 `json:"wins"`
	Losses   float64 `json:"losses"`
	Round    string  `json:"round"` // SEMIFINALS_BYE (1~2위), QUARTERFINALS (3~6위), ELIMINATED (7~10위)
}

// LeagueStandingsProjection은 리그 10개 구단 전체의 시즌 예측 순위표입니다.
type LeagueStandingsProjection struct {
	TargetSeason int                    `json:"target_season"`
	Teams        []TeamProjectionResult `json:"teams"`
	PlayoffSeeds []PlayoffSeed          `json:"playoff_seeds"`
}
