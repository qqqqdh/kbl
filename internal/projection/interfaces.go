package projection

import (
	"context"

	"github.com/kbl-analytics/kbl/internal/domain"
)

// Projector는 선수 프로젝션 산출 및 백테스팅을 담당하는 인터페이스입니다.
type Projector interface {
	// ProjectPlayer는 특정 선수의 차기 시즌 성적을 예측합니다.
	ProjectPlayer(ctx context.Context, playerID string, targetSeason int) (domain.PlayerProjectionResult, error)

	// BacktestSeason은 특정 시즌에 대해 시간축 누수 없는 롤링 백테스트를 수행합니다.
	BacktestSeason(ctx context.Context, testSeason int) (domain.BacktestReport, error)

	// ProjectTeam은 특정 구단의 로스터 200분 균형화 및 시즌 종합 성적을 예측합니다.
	ProjectTeam(ctx context.Context, teamID string, targetSeason int) (domain.TeamProjectionResult, error)

	// ProjectStandings는 리그 10개 전 구단의 정규시즌 예상 순위 및 플레이오프 시드를 산출합니다.
	ProjectStandings(ctx context.Context, targetSeason int) (domain.LeagueStandingsProjection, error)

	// SimulateGame은 두 구단 간의 단일 경기 맞대결 시뮬레이션 및 승률·스프레드를 산출합니다.
	SimulateGame(ctx context.Context, homeID, awayID string, targetSeason int, neutralSite bool) (domain.GameSimulationResult, error)

	// SimulateSeasonMonteCarlo는 정규시즌 270경기를 N회(기본 10,000회) 무작위 시뮬레이션하여 우승 및 시드 확률 분포를 도출합니다.
	SimulateSeasonMonteCarlo(ctx context.Context, targetSeason int, nSims int) (domain.SeasonSimulationResult, error)
}
