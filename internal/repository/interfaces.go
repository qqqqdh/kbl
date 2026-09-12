package repository

import (
	"context"

	"github.com/kbl-analytics/kbl/internal/domain"
)

// Repository는 KBL 데이터의 적재 및 조회를 담당하는 최상위 인터페이스입니다.
type Repository interface {
	// Game & BoxScore
	SaveGame(ctx context.Context, game domain.GameBoxScore) error
	SavePlayerBoxScore(ctx context.Context, box domain.GameBoxScore) error
	SaveTeamBoxScore(ctx context.Context, box domain.TeamBoxScore) error
	GetPlayerHistory(ctx context.Context, playerID string, seasons []int) ([]domain.GameBoxScore, error)
	GetTeamHistory(ctx context.Context, teamID string, season int) ([]domain.TeamBoxScore, error)

	// Audit & Versioning
	SaveRecordVersion(ctx context.Context, ver domain.BoxScoreRecordVersion) error
	GetRecordVersions(ctx context.Context, gameID, playerID string) ([]domain.BoxScoreRecordVersion, error)

	// Lineup Stints (Tier 2)
	SaveLineupStint(ctx context.Context, stint domain.LineupStint, playerIDsA, playerIDsB []string) error
	GetPlayerStints(ctx context.Context, playerID string, season int) ([]domain.LineupStint, error)
}
