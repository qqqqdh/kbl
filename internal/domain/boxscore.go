package domain

import "time"

// GameBoxScore는 경기별 선수 박스스코어의 전체 필드를 정의하는 프로덕션 엔티티입니다.
type GameBoxScore struct {
	GameID        string    `json:"game_id" db:"game_id"`
	Season        int       `json:"season" db:"season"`
	GameDate      time.Time `json:"game_date" db:"game_date"`
	TeamID        string    `json:"team_id" db:"team_id"`
	PlayerID      string    `json:"player_id" db:"player_id"`
	PlayerName    string    `json:"player_name" db:"player_name"`
	IsStarter     bool      `json:"is_starter" db:"is_starter"`
	MinutesPlayed float64   `json:"minutes_played" db:"minutes_played"`

	// 슈팅 스탯
	Points int `json:"points" db:"points"`
	FGA    int `json:"fga" db:"fga"`
	FGM    int `json:"fgm" db:"fgm"`
	FG3A   int `json:"fg3a" db:"fg3a"`
	FG3M   int `json:"fg3m" db:"fg3m"`
	FTA    int `json:"fta" db:"fta"`
	FTM    int `json:"ftm" db:"ftm"`

	// 리바운드, 플레이메이킹, 수비
	ORB       int `json:"orb" db:"orb"`
	DRB       int `json:"drb" db:"drb"`
	TRB       int `json:"trb" db:"trb"`
	AST       int `json:"ast" db:"ast"`
	STL       int `json:"stl" db:"stl"`
	BLK       int `json:"blk" db:"blk"`
	TOV       int `json:"tov" db:"tov"`
	PF        int `json:"pf" db:"pf"`
	PlusMinus int `json:"plus_minus" db:"plus_minus"`

	// 메타데이터 및 정정 감사 추적
	RecordVersion     int       `json:"record_version" db:"record_version"`
	SourceHash        string    `json:"source_hash" db:"source_hash"`
	RawPayloadPath    string    `json:"raw_payload_path" db:"raw_payload_path"`
	SupersedesVersion *int      `json:"supersedes_version,omitempty" db:"supersedes_version"`
	IsEstimated       bool      `json:"is_estimated" db:"is_estimated"`
	IsCorrected       bool      `json:"is_corrected" db:"is_corrected"`
	QualityFlags      string    `json:"quality_flags" db:"quality_flags"`
	CollectedAt       time.Time `json:"collected_at" db:"collected_at"`
}

// BoxScoreRecordVersion은 사후 정정 이력을 보존하는 불변(Immutable) 감사 엔티티입니다.
type BoxScoreRecordVersion struct {
	VersionID         int64     `json:"version_id" db:"version_id"`
	GameID            string    `json:"game_id" db:"game_id"`
	TeamID            string    `json:"team_id" db:"team_id"`
	PlayerID          string    `json:"player_id" db:"player_id"`
	RecordVersion     int       `json:"record_version" db:"record_version"`
	SourceHash        string    `json:"source_hash" db:"source_hash"`
	RawPayloadPath    string    `json:"raw_payload_path" db:"raw_payload_path"`
	SupersedesVersion *int      `json:"supersedes_version,omitempty" db:"supersedes_version"`
	IsStale           bool      `json:"is_stale" db:"is_stale"`
	QualityFlags      string    `json:"quality_flags" db:"quality_flags"`
	PayloadJSON       string    `json:"payload_json" db:"payload_json"`
	CollectedAt       time.Time `json:"collected_at" db:"collected_at"`
}

// TeamBoxScore는 경기별 팀 박스스코어 엔티티입니다.
type TeamBoxScore struct {
	GameID        string  `json:"game_id" db:"game_id"`
	Season        int     `json:"season" db:"season"`
	TeamID        string  `json:"team_id" db:"team_id"`
	IsHome        bool    `json:"is_home" db:"is_home"`
	TotalMinutes  float64 `json:"total_minutes" db:"total_minutes"`
	Points        int     `json:"points" db:"points"`
	FGA           int     `json:"fga" db:"fga"`
	FGM           int     `json:"fgm" db:"fgm"`
	FG3A          int     `json:"fg3a" db:"fg3a"`
	FG3M          int     `json:"fg3m" db:"fg3m"`
	FTA           int     `json:"fta" db:"fta"`
	FTM           int     `json:"ftm" db:"ftm"`
	ORB           int     `json:"orb" db:"orb"`
	DRB           int     `json:"drb" db:"drb"`
	TRB           int     `json:"trb" db:"trb"`
	AST           int     `json:"ast" db:"ast"`
	STL           int     `json:"stl" db:"stl"`
	BLK           int     `json:"blk" db:"blk"`
	TOV           int     `json:"tov" db:"tov"`
	PF            int     `json:"pf" db:"pf"`
	EstimatedPoss float64 `json:"estimated_poss" db:"estimated_poss"`
}

// LineupStint는 5인 출전 구간 마스터 엔티티입니다.
type LineupStint struct {
	StintID     int64   `json:"stint_id" db:"stint_id"`
	GameID      string  `json:"game_id" db:"game_id"`
	Period      int     `json:"period" db:"period"`
	DurationSec int     `json:"duration_sec" db:"duration_sec"`
	TeamAID     string  `json:"team_a_id" db:"team_a_id"`
	TeamBID     string  `json:"team_b_id" db:"team_b_id"`
	TeamAPoints int     `json:"team_a_points" db:"team_a_points"`
	TeamBPoints int     `json:"team_b_points" db:"team_b_points"`
	TeamAPoss   float64 `json:"team_a_poss" db:"team_a_poss"`
	TeamBPoss   float64 `json:"team_b_poss" db:"team_b_poss"`
}

// LineupStintPlayer는 라인업과 선수의 1:N 관계 엔티티입니다.
type LineupStintPlayer struct {
	StintID  int64  `json:"stint_id" db:"stint_id"`
	TeamSide string `json:"team_side" db:"team_side"` // "A" or "B"
	PlayerID string `json:"player_id" db:"player_id"`
}
