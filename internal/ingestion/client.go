package ingestion

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"time"
)

const OfficialURL = "https://api.kbl.or.kr"

type Source struct {
	URL         string    `json:"url"`
	SHA256      string    `json:"sha256"`
	Path        string    `json:"path"`
	CollectedAt time.Time `json:"collected_at"`
}
type Client struct {
	BaseURL, RawDir  string
	HTTP             *http.Client
	Offline, Refresh bool
	Interval         time.Duration
	lastRequest      time.Time
}

func NewClient(raw string) *Client {
	return &Client{BaseURL: OfficialURL, RawDir: raw, HTTP: &http.Client{Timeout: 30 * time.Second}, Interval: 350 * time.Millisecond}
}

// Get archives exact response bytes by content hash and keeps a URL-to-snapshot index.
// Refresh creates a new immutable snapshot; offline mode never accesses the network.
func (c *Client) Get(ctx context.Context, path string, out any) (Source, error) {
	u := c.BaseURL + path
	key := sha256.Sum256([]byte(u))
	index := filepath.Join(c.RawDir, "requests", hex.EncodeToString(key[:])+".json")
	var source Source
	if data, err := os.ReadFile(index); err == nil && (!c.Refresh || c.Offline) {
		if err = json.Unmarshal(data, &source); err != nil {
			return source, err
		}
		b, err := os.ReadFile(source.Path)
		if err != nil {
			return source, err
		}
		h := sha256.Sum256(b)
		if hex.EncodeToString(h[:]) != source.SHA256 {
			return source, fmt.Errorf("archive hash mismatch: %s", source.Path)
		}
		return source, json.Unmarshal(b, out)
	}
	if c.Offline {
		return source, fmt.Errorf("no archived response for %s", u)
	}
	var body []byte
	for attempt := 0; attempt < 4; attempt++ {
		wait := c.Interval - time.Since(c.lastRequest)
		if wait > 0 {
			select {
			case <-ctx.Done():
				return source, ctx.Err()
			case <-time.After(wait):
			}
		}
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, u, nil)
		if err != nil {
			return source, err
		}
		req.Header.Set("Channel", "WEB")
		req.Header.Set("TeamCode", "XX")
		req.Header.Set("X-Requested-With", "XMLHttpRequest")
		req.Header.Set("Referer", "https://www.kbl.or.kr/")
		req.Header.Set("Origin", "https://www.kbl.or.kr")
		req.Header.Set("User-Agent", "Mozilla/5.0")
		c.lastRequest = time.Now()
		resp, err := c.HTTP.Do(req)
		retry := err != nil
		retryWait := time.Duration(1<<attempt) * time.Second
		if err == nil {
			body, err = io.ReadAll(io.LimitReader(resp.Body, 32<<20))
			resp.Body.Close()
			if resp.StatusCode == 200 && err == nil {
				break
			}
			retry = resp.StatusCode == 429 || resp.StatusCode >= 500
			if seconds, e := strconv.Atoi(resp.Header.Get("Retry-After")); e == nil && seconds > 0 {
				retryWait = time.Duration(seconds) * time.Second
			}
			err = fmt.Errorf("GET %s: HTTP %d", u, resp.StatusCode)
		}
		if !retry || attempt == 3 {
			return source, err
		}
		select {
		case <-ctx.Done():
			return source, ctx.Err()
		case <-time.After(retryWait):
		}
	}
	if !json.Valid(body) {
		return source, fmt.Errorf("non-JSON response: %s", u)
	}
	if err := json.Unmarshal(body, out); err != nil {
		return source, err
	}
	hash := sha256.Sum256(body)
	hashString := hex.EncodeToString(hash[:])
	dest := filepath.Join(c.RawDir, "objects", hashString+".json")
	if err := os.MkdirAll(filepath.Dir(dest), 0755); err != nil {
		return source, err
	}
	if err := os.MkdirAll(filepath.Dir(index), 0755); err != nil {
		return source, err
	}
	if err := os.WriteFile(dest, body, 0644); err != nil {
		return source, err
	}
	source = Source{URL: u, SHA256: hashString, Path: dest, CollectedAt: time.Now().UTC()}
	b, _ := json.MarshalIndent(source, "", "  ")
	if err := os.WriteFile(index+".tmp", b, 0644); err != nil {
		return source, err
	}
	return source, os.Rename(index+".tmp", index)
}

type Season struct {
	Key      string `json:"glkey"`
	Code     int    `json:"seasonCode"`
	Name     string `json:"seasonName"`
	Grade    int    `json:"seasonGrade"`
	Category string `json:"seasonCategory"`
	Start    string `json:"gamedateStart"`
	End      string `json:"gamedateEnd"`
}

func (s Season) Year() int {
	if len(s.Name) < 4 {
		return 0
	}
	n, _ := strconv.Atoi(s.Name[:4])
	return n
}

type Match struct {
	ID        string `json:"gmkey"`
	Key       string `json:"glkey"`
	Date      string `json:"gameDate"`
	Home      string `json:"tcodeH"`
	Away      string `json:"tcodeA"`
	HomeName  string `json:"tnameH"`
	AwayName  string `json:"tnameA"`
	HomeScore int    `json:"scoreH"`
	AwayScore int    `json:"scoreA"`
	Ended     int    `json:"isEnded"`
}
type Player struct {
	ID       string `json:"pcode"`
	Name     string `json:"pname"`
	Team     string `json:"tcode"`
	Position string `json:"pos"`
	Kind     string `json:"playerFlag"`
}
type Stats struct {
	AST       int `json:"ast"`
	BLK       int `json:"bs"`
	DRB       int `json:"defr"`
	ORB       int `json:"offr"`
	FG2M      int `json:"fg"`
	FG2A      int `json:"fgA"`
	FGM       int `json:"fgt"`
	FGA       int `json:"fgtA"`
	FG3M      int `json:"threep"`
	FG3A      int `json:"threepA"`
	FTM       int `json:"ft"`
	FTA       int `json:"ftA"`
	PF        int `json:"foul"`
	Min       int `json:"playMin"`
	Sec       int `json:"playSec"`
	TRB       int `json:"rb"`
	PTS       int `json:"score"`
	STL       int `json:"stl"`
	TOV       int `json:"to"`
	PlusMinus int `json:"marginCn"`
}
type PlayerRecord struct {
	Player  Player `json:"player"`
	Stats   Stats  `json:"records"`
	Starter int    `json:"startFlag"`
}
type TeamRecord struct {
	ID    string `json:"tcode"`
	Stats Stats  `json:"records"`
}

func (c *Client) Seasons(ctx context.Context) ([]Season, error) {
	var seasons []Season
	_, err := c.Get(ctx, "/season/list", &seasons)
	return seasons, err
}
func LatestCompleted(all []Season, now time.Time, count int) []Season {
	var result []Season
	for _, s := range all {
		if s.Grade == 1 && s.Category == "R" && len(s.End) == 8 && s.End < now.Format("20060102") {
			result = append(result, s)
		}
	}
	sort.Slice(result, func(i, j int) bool { return result[i].Year() > result[j].Year() })
	if len(result) > count {
		result = result[:count]
	}
	sort.Slice(result, func(i, j int) bool { return result[i].Year() < result[j].Year() })
	return result
}
func (c *Client) Matches(ctx context.Context, s Season) ([]Match, Source, error) {
	q := url.Values{"fromDate": {s.Start}, "toDate": {s.End}, "tcodeList": {"all"}, "seasonCategory": {"R"}}
	var all []Match
	source, err := c.Get(ctx, "/match/list?"+q.Encode(), &all)
	if err != nil {
		return nil, source, err
	}
	var matches []Match
	seen := map[string]bool{}
	for _, m := range all {
		if m.Key == s.Key {
			if seen[m.ID] {
				return nil, source, fmt.Errorf("duplicate match %s", m.ID)
			}
			seen[m.ID] = true
			matches = append(matches, m)
		}
	}
	return matches, source, nil
}

// Collect downloads complete source responses; re-runs resume from the archive.
func (c *Client) Collect(ctx context.Context, seasons []Season, logf func(string, ...any)) error {
	for _, s := range seasons {
		matches, _, err := c.Matches(ctx, s)
		if err != nil {
			return err
		}
		if len(matches) == 0 {
			return fmt.Errorf("no matches for %s", s.Name)
		}
		for i, m := range matches {
			if m.Ended != 1 {
				return fmt.Errorf("unfinished match %s", m.ID)
			}
			var players []PlayerRecord
			var teams []TeamRecord
			if _, err = c.Get(ctx, "/match/"+m.ID+"/player-stat", &players); err != nil {
				return err
			}
			if _, err = c.Get(ctx, "/match/"+m.ID+"/team-record", &teams); err != nil {
				return err
			}
			if len(players) == 0 || len(teams) != 2 {
				return fmt.Errorf("incomplete box score %s", m.ID)
			}
			if (i+1)%25 == 0 || i == len(matches)-1 {
				logf("%s archived %d/%d matches", s.Name, i+1, len(matches))
			}
		}
	}
	return nil
}
