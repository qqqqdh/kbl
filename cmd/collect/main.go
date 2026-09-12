// collect is a dependency-light downloader for immutable official KBL response archives.
package main

import (
	"context"
	"flag"
	"github.com/kbl-analytics/kbl/internal/ingestion"
	"log"
	"time"
)

func main() {
	raw := flag.String("raw", "data/raw", "archive directory")
	count := flag.Int("count", 4, "completed regular seasons")
	refresh := flag.Bool("refresh", false, "refetch instead of using archived responses")
	flag.Parse()
	c := ingestion.NewClient(*raw)
	c.Refresh = *refresh
	all, err := c.Seasons(context.Background())
	if err != nil {
		log.Fatal(err)
	}
	s := ingestion.LatestCompleted(all, time.Now(), *count)
	log.Printf("selected seasons: %+v", s)
	if err = c.Collect(context.Background(), s, log.Printf); err != nil {
		log.Fatal(err)
	}
}
