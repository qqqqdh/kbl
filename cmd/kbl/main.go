package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"github.com/kbl-analytics/kbl/internal/config"
	"github.com/kbl-analytics/kbl/internal/domain"
	api "github.com/kbl-analytics/kbl/internal/http"
	"github.com/kbl-analytics/kbl/internal/ingestion"
	"github.com/kbl-analytics/kbl/internal/projection"
	"github.com/kbl-analytics/kbl/internal/repository"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

func fatal(err error) {
	if err != nil {
		log.Fatal(err)
	}
}
func main() {
	if len(os.Args) < 2 {
		usage()
		return
	}
	command := os.Args[1]
	fs := flag.NewFlagSet(command, flag.ExitOnError)
	db := fs.String("db", "kbl_analytics.db", "SQLite database")
	paramsPath := fs.String("params", "configs/projection_params.json", "model parameters")
	raw := fs.String("raw", "data/raw", "immutable response archive")
	season := fs.Int("season", 2025, "starting year, e.g. 2025 means 2025-2026")
	seasonsArg := fs.String("seasons", "", "comma-separated starting years; ingest defaults to latest 4 complete seasons")
	count := fs.Int("count", 4, "latest completed seasons")
	offline := fs.Bool("offline", false, "use archived responses only")
	refresh := fs.Bool("refresh", false, "refetch responses and retain corrections")
	player := fs.String("player", "", "official player ID")
	team := fs.String("team", "", "optional hypothetical target team")
	home := fs.String("home", "", "home team ID for matchup simulation")
	away := fs.String("away", "", "away team ID for matchup simulation")
	neutral := fs.Bool("neutral", false, "neutral site game for matchup simulation")
	sims := fs.Int("sims", 10000, "number of Monte Carlo simulation iterations")
	port := fs.Int("port", 8080, "local API port")
	output := fs.String("output", "", "JSON output file")
	input := fs.String("input", "", "dated season context JSON file")
	_ = fs.Bool("up", true, "apply migrations")
	fatal(fs.Parse(os.Args[2:]))
	repo, err := repository.NewSQLiteRepository(*db)
	fatal(err)
	defer repo.Close()
	// Every command uses the same idempotent migration chain.
	files, err := filepath.Glob("migrations/*.sql")
	fatal(err)
	sort.Strings(files)
	if len(files) == 0 {
		fatal(fmt.Errorf("no migration files"))
	}
	for _, f := range files {
		b, err := os.ReadFile(f)
		fatal(err)
		fatal(repo.Migrate(string(b)))
	}
	ctx := context.Background()
	p, err := config.LoadParams(*paramsPath)
	fatal(err)
	engine := projection.NewMarcelEngine(repo, p)
	c := ingestion.NewClient(*raw)
	c.Offline = *offline
	c.Refresh = *refresh
	emit := func(v any) {
		b, err := json.MarshalIndent(v, "", "  ")
		fatal(err)
		if *output != "" {
			fatal(os.MkdirAll(filepath.Dir(*output), 0755))
			fatal(os.WriteFile(*output, append(b, '\n'), 0644))
			fmt.Println(*output)
		} else {
			fmt.Println(string(b))
		}
	}
	switch command {
	case "migrate":
		fmt.Println("Migrations applied")
	case "ingest":
		all, err := c.Seasons(ctx)
		fatal(err)
		selected := ingestion.LatestCompleted(all, time.Now(), *count)
		if *seasonsArg != "" {
			selected = nil
			for _, part := range strings.Split(*seasonsArg, ",") {
				year, err := strconv.Atoi(strings.TrimSpace(part))
				fatal(err)
				found := false
				for _, s := range all {
					if s.Year() == year && s.Grade == 1 && s.Category == "R" {
						selected = append(selected, s)
						found = true
						break
					}
				}
				if !found {
					fatal(fmt.Errorf("season not found: %d", year))
				}
			}
		}
		fatal(c.Ingest(ctx, repo, selected, log.Printf))
		q, err := repo.Quality(ctx)
		fatal(err)
		emit(q)
	case "profiles":
		years := projection.TrainingYears(*season)
		if *seasonsArg != "" {
			years = nil
			for _, part := range strings.Split(*seasonsArg, ",") {
				y, err := strconv.Atoi(strings.TrimSpace(part))
				fatal(err)
				years = append(years, y)
			}
		}
		d, err := repo.LoadDataset(ctx, years)
		fatal(err)
		ids := repository.SortedPlayerIDs(d)
		if len(ids) == 0 {
			fatal(fmt.Errorf("no players; ingest first"))
		}
		sourceCode := d.Seasons[years[len(years)-1]].SourceCode
		fatal(c.Profiles(ctx, repo, ids, sourceCode, log.Printf))
	case "context-import":
		b, err := os.ReadFile(*input)
		fatal(err)
		var contexts []domain.SeasonContext
		fatal(json.Unmarshal(b, &contexts))
		for _, v := range contexts {
			fatal(repo.SaveContext(ctx, v))
		}
		fmt.Printf("Imported %d dated contexts\n", len(contexts))
	case "quality":
		q, err := repo.Quality(ctx)
		fatal(err)
		emit(q)
	case "project":
		if *player == "" {
			fatal(fmt.Errorf("-player is required"))
		}
		v, err := engine.ProjectPlayerForTeam(ctx, *player, *season, *team)
		fatal(err)
		emit(v)
	case "project-team":
		if *team == "" {
			fatal(fmt.Errorf("-team is required (e.g. -team 06)"))
		}
		v, err := engine.ProjectTeam(ctx, *team, *season)
		fatal(err)
		emit(v)
	case "standings":
		v, err := engine.ProjectStandings(ctx, *season)
		fatal(err)
		emit(v)
	case "backtest":
		v, err := engine.BacktestSeason(ctx, *season)
		fatal(err)
		emit(v)
	case "simulate-game":
		if *home == "" || *away == "" {
			fatal(fmt.Errorf("-home and -away are required (e.g. -home 55 -away 60)"))
		}
		v, err := engine.SimulateGame(ctx, *home, *away, *season, *neutral)
		fatal(err)
		emit(v)
	case "simulate-season":
		v, err := engine.SimulateSeasonMonteCarlo(ctx, *season, *sims)
		fatal(err)
		emit(v)
	case "serve":
		srv := &http.Server{Addr: fmt.Sprintf("127.0.0.1:%d", *port), Handler: api.NewServer(repo, engine).Handler(), ReadHeaderTimeout: 5 * time.Second}
		log.Printf("API at http://%s", srv.Addr)
		fatal(srv.ListenAndServe())
	default:
		usage()
	}
}
func usage() {
	fmt.Println("KBL Analytics: migrate | ingest | profiles | context-import | quality | project | project-team | standings | backtest | simulate-game | simulate-season | serve\nUse kbl <command> -h. Seasons use starting year: -season=2025 means 2025-2026.")
}
