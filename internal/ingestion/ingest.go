package ingestion

import (
	"context"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/domain"
	"time"
)

type Store interface {
	SaveSeason(context.Context, domain.Season) error
	SaveOfficialGame(context.Context, Season, Match, []PlayerRecord, []TeamRecord, []Source) error
}

func (c *Client) Ingest(ctx context.Context, store Store, seasons []Season, logf func(string, ...any)) error {
	for _, s := range seasons {
		matches, source, err := c.Matches(ctx, s)
		if err != nil {
			return err
		}
		if len(matches) == 0 {
			return fmt.Errorf("no games for %s", s.Name)
		}
		start, err := time.Parse("20060102", s.Start)
		if err != nil {
			return err
		}
		end, err := time.Parse("20060102", s.End)
		if err != nil {
			return err
		}
		season := domain.Season{Year: s.Year(), Name: s.Name, SourceCode: s.Code, Start: start, End: end, ExpectedGames: len(matches)}
		if err = store.SaveSeason(ctx, season); err != nil {
			return err
		}
		for i, m := range matches {
			var players []PlayerRecord
			var teams []TeamRecord
			ps, err := c.Get(ctx, "/match/"+m.ID+"/player-stat", &players)
			if err != nil {
				return err
			}
			ts, err := c.Get(ctx, "/match/"+m.ID+"/team-record", &teams)
			if err != nil {
				return err
			}
			if err = store.SaveOfficialGame(ctx, s, m, players, teams, []Source{source, ps, ts}); err != nil {
				return err
			}
			if (i+1)%50 == 0 || i == len(matches)-1 {
				logf("%s imported %d/%d matches", s.Name, i+1, len(matches))
			}
		}
		season.Complete = true
		if err = store.SaveSeason(ctx, season); err != nil {
			return err
		}
	}
	return nil
}
