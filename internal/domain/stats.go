package domain

// MetricContext는 2차 세이버메트릭스 지표 산출에 필요한 다각도 경기 맥락 객체입니다.
type MetricContext struct {
	PlayerBox   GameBoxScore
	TeamBox     TeamBoxScore
	OpponentBox TeamBoxScore
	OnCourtPoss float64 // Tier 2 실측치 (부재 시 0)
	DataTier    int     // 1 (Boxscore), 2 (PBP), 3 (ShotCoord)
}

// AdvancedStats는 효율성 및 포제션 기반 2차 세이버메트릭스 결과물입니다.
type AdvancedStats struct {
	TSPercentage  float64 `json:"ts_pct"`           // True Shooting %
	EFGPercentage float64 `json:"efg_pct"`          // Effective FG %
	USGPercentage float64 `json:"usg_pct"`          // Usage Rate %
	ASTtoTORatio  float64 `json:"ast_to_to"`        // Assist to Turnover Ratio
	Per100PTS     float64 `json:"per_100_pts"`      // 100 포제션당 득점
	Per100REB     float64 `json:"per_100_reb"`      // 100 포제션당 리바운드
	Per100AST     float64 `json:"per_100_ast"`      // 100 포제션당 어시스트
	Per100STL     float64 `json:"per_100_stl"`      // 100 포제션당 스틸
	Per100BLK     float64 `json:"per_100_blk"`      // 100 포제션당 블록
	Per100TOV     float64 `json:"per_100_tov"`      // 100 포제션당 턴오버
	RatePerMinPTS float64 `json:"rate_per_min_pts"` // 팀 페이스가 반영된 분당 득점 효율
	GameScore      float64 `json:"game_score"`        // John Hollinger Game Score
	GameScorePer40 float64 `json:"game_score_per_40"` // KBL 40분 환산 Game Score 생산력
}
