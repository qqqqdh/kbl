package ingestion

import (
	"context"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/domain"
	"time"
)

type ProfileStore interface {
	SavePlayerInfo(context.Context, domain.PlayerInfo) error
}

// The API returns CURRENT profile team/position even for a past season request.
// Only birth date (time-invariant) is imported. Historical team/kind/position come
// exclusively from historical game records, never this profile response.
func (c *Client) Profiles(ctx context.Context, store ProfileStore, ids []string, sourceSeason int, logf func(string, ...any)) error {
	pc := *c
	pc.BaseURL = "https://kbl-api.sports2i.com/api/v1"
	for i, id := range ids {
		var data struct {
			Players []struct {
				ID       string `json:"playerNo"`
				Name     string `json:"kName"`
				Birthday string `json:"birthday"`
			} `json:"playerInfo"`
		}
		source, err := pc.Get(ctx, fmt.Sprintf("/players/profile/%d/%s", sourceSeason, id), &data)
		if err != nil {
			return err
		}
		for _, p := range data.Players {
			if p.ID != id {
				continue
			}
			birth, err := time.Parse("20060102", p.Birthday)
			if err != nil {
				logf("birth date unavailable: %s", id)
				continue
			}
			if err = store.SavePlayerInfo(ctx, domain.PlayerInfo{ID: id, Name: p.Name, BirthDate: birth.Format("2006-01-02"), BirthSource: source.URL}); err != nil {
				return err
			}
		}
		if (i+1)%50 == 0 || i == len(ids)-1 {
			logf("birth dates imported %d/%d", i+1, len(ids))
		}
	}
	return nil
}
