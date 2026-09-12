package http

import (
	"context"
	_ "embed"
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"

	"github.com/kbl-analytics/kbl/internal/domain"
	"github.com/kbl-analytics/kbl/internal/projection"
	"github.com/kbl-analytics/kbl/internal/repository"
)

//go:embed dashboard.html
var dashboardHTML []byte

type Server struct {
	repo      *repository.SQLiteRepository
	projector projection.Projector
	mux       *http.ServeMux
}

func NewServer(repo *repository.SQLiteRepository, p projection.Projector) *Server {
	s := &Server{repo: repo, projector: p, mux: http.NewServeMux()}
	s.mux.HandleFunc("GET /", s.dashboard)
	s.mux.HandleFunc("GET /health", s.health)
	s.mux.HandleFunc("GET /version", func(w http.ResponseWriter, r *http.Request) {
		write(w, 200, map[string]string{"version": projection.ModelVersion})
	})
	s.mux.HandleFunc("GET /api/v1/teams", s.listTeams)
	s.mux.HandleFunc("GET /api/v1/players", s.listPlayers)
	s.mux.HandleFunc("GET /api/v1/players/{id}/projection", s.project)
	s.mux.HandleFunc("GET /api/v1/teams/{id}/projection", s.projectTeam)
	s.mux.HandleFunc("GET /api/v1/standings", s.standings)
	s.mux.HandleFunc("GET /api/v1/simulate/game", s.simulateGame)
	s.mux.HandleFunc("GET /api/v1/simulate/season", s.simulateSeason)
	s.mux.HandleFunc("GET /api/v1/backtest", s.backtest)
	s.mux.HandleFunc("GET /api/v1/backtest/summary", s.backtest)
	s.mux.HandleFunc("GET /api/v1/quality", func(w http.ResponseWriter, r *http.Request) {
		q, err := s.repo.Quality(r.Context())
		if err != nil {
			write(w, 500, map[string]string{"error": err.Error()})
			return
		}
		write(w, 200, q)
	})
	return s
}

func (s *Server) Handler() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Content-Type, Authorization")
		if r.Method == "OPTIONS" {
			w.WriteHeader(http.StatusOK)
			return
		}
		s.mux.ServeHTTP(w, r)
	})
}
func write(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}
func (s *Server) health(w http.ResponseWriter, r *http.Request) {
	if err := s.repo.Ping(r.Context()); err != nil {
		write(w, 503, map[string]any{"status": "DOWN", "db_connected": false})
		return
	}
	write(w, 200, map[string]any{"status": "UP", "db_connected": true, "version": projection.ModelVersion})
}
func season(r *http.Request) (int, error) {
	s := r.URL.Query().Get("season")
	if s == "" {
		return 2025, nil
	}
	v, err := strconv.Atoi(s)
	if err != nil || v < 1997 || v > 2100 {
		return 0, errors.New("season must be a starting year, e.g. 2025")
	}
	return v, nil
}
func (s *Server) project(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	var out domain.PlayerProjectionResult
	team := r.URL.Query().Get("target_team_id")
	if team != "" {
		p, ok := s.projector.(interface {
			ProjectPlayerForTeam(context.Context, string, int, string) (domain.PlayerProjectionResult, error)
		})
		if !ok {
			write(w, 400, map[string]string{"error": "team scenario unsupported"})
			return
		}
		out, err = p.ProjectPlayerForTeam(r.Context(), r.PathValue("id"), y, team)
	} else {
		out, err = s.projector.ProjectPlayer(r.Context(), r.PathValue("id"), y)
	}
	if err != nil {
		status := 422
		if errors.Is(err, projection.ErrNoHistory) {
			status = 404
		}
		write(w, status, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, out)
}
func (s *Server) backtest(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	v, err := s.projector.BacktestSeason(r.Context(), y)
	if err != nil {
		write(w, 422, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, v)
}

func (s *Server) projectTeam(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	out, err := s.projector.ProjectTeam(r.Context(), r.PathValue("id"), y)
	if err != nil {
		write(w, 422, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, out)
}

func (s *Server) standings(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	out, err := s.projector.ProjectStandings(r.Context(), y)
	if err != nil {
		write(w, 422, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, out)
}

func (s *Server) simulateGame(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	home := r.URL.Query().Get("home")
	away := r.URL.Query().Get("away")
	if home == "" || away == "" {
		write(w, 400, map[string]string{"error": "home and away team IDs are required"})
		return
	}
	neutral := r.URL.Query().Get("neutral") == "true" || r.URL.Query().Get("neutral") == "1"
	out, err := s.projector.SimulateGame(r.Context(), home, away, y, neutral)
	if err != nil {
		write(w, 422, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, out)
}

func (s *Server) simulateSeason(w http.ResponseWriter, r *http.Request) {
	y, err := season(r)
	if err != nil {
		write(w, 400, map[string]string{"error": err.Error()})
		return
	}
	sims := 10000
	if sStr := r.URL.Query().Get("sims"); sStr != "" {
		if val, err := strconv.Atoi(sStr); err == nil && val > 0 {
			sims = val
		}
	}
	out, err := s.projector.SimulateSeasonMonteCarlo(r.Context(), y, sims)
	if err != nil {
		write(w, 422, map[string]string{"error": err.Error()})
		return
	}
	write(w, 200, out)
}

func (s *Server) dashboard(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" {
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	w.Write(dashboardHTML)
}

func (s *Server) listTeams(w http.ResponseWriter, r *http.Request) {
	type teamItem struct {
		ID   string `json:"id"`
		Name string `json:"name"`
	}
	list := make([]teamItem, 0, len(projection.KBLTeamIDs))
	for _, id := range projection.KBLTeamIDs {
		list = append(list, teamItem{ID: id, Name: projection.KBLTeamNames[id]})
	}
	write(w, 200, list)
}

func (s *Server) listPlayers(w http.ResponseWriter, r *http.Request) {
	y, _ := season(r)
	players, err := s.repo.ListActivePlayers(r.Context(), y)
	if err != nil {
		write(w, 500, map[string]string{"error": err.Error()})
		return
	}

	team := r.URL.Query().Get("team")
	pos := strings.ToUpper(strings.TrimSpace(r.URL.Query().Get("position")))
	kind := strings.TrimSpace(r.URL.Query().Get("kind"))
	search := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("search")))

	if team != "" || pos != "" || kind != "" || search != "" {
		filtered := make([]repository.PlayerListItem, 0, len(players))
		for _, p := range players {
			if team != "" && p.TeamID != team {
				continue
			}
			if pos != "" {
				pPos := strings.ToUpper(p.Position)
				pName := p.PositionName
				if pPos != pos && !strings.Contains(pName, pos) {
					// Handle G/F/C aliases
					if pos == "G" && !strings.Contains(pPos, "G") && !strings.Contains(pName, "가드") {
						continue
					} else if pos == "F" && !strings.Contains(pPos, "F") && !strings.Contains(pName, "포워드") {
						continue
					} else if pos == "C" && !strings.Contains(pPos, "C") && !strings.Contains(pName, "센터") {
						continue
					} else if pos != "G" && pos != "F" && pos != "C" && pPos != pos {
						continue
					}
				}
			}
			if kind != "" && p.PlayerKind != kind {
				continue
			}
			if search != "" {
				pNameLower := strings.ToLower(p.Name)
				if !strings.Contains(pNameLower, search) && !strings.Contains(p.ID, search) {
					continue
				}
			}
			filtered = append(filtered, p)
		}
		players = filtered
	}

	write(w, 200, players)
}


