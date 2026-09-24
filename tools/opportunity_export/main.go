// Research-only export; production code and source database are not modified.
package main

import (
 "context"
 "encoding/json"
 "flag"
 "fmt"
 "os"
 "path/filepath"
 "time"
 "github.com/kbl-analytics/kbl/internal/config"
 "github.com/kbl-analytics/kbl/internal/domain"
 "github.com/kbl-analytics/kbl/internal/projection"
 "github.com/kbl-analytics/kbl/internal/repository"
)

type historyOnly struct{ repo *repository.SQLiteRepository }
func (h historyOnly) LoadDataset(c context.Context, years []int) (domain.Dataset,error) { return h.repo.LoadDataset(c,years) }
func (h historyOnly) GetContext(c context.Context,id string,year int,cutoff time.Time) (domain.SeasonContext,error) { return domain.SeasonContext{},nil }
func check(e error) { if e!=nil { panic(e) } }
func main() {
 db:=flag.String("db","tmp/opportunity_history/snapshot.db","research database copy")
 out:=flag.String("out","output/research_restart/opportunity_history","research output")
 flag.Parse()
 repo,err:=repository.NewSQLiteRepository(*db);check(err);defer repo.Close()
 p,err:=config.LoadParams("configs/projection_params.json");check(err)
 h:=historyOnly{repo};ctx:=context.Background()
 for year:=2021;year<=2025;year++ {
   engine:=projection.NewMarcelEngine(h,p)
   report,err:=engine.BacktestSeason(ctx,year);check(err)
   train,err:=h.LoadDataset(ctx,projection.TrainingYears(year));check(err)
   probabilities:=map[string]projection.OpportunityAssessment{}
   for _,row:=range report.Players {
     history:=train.Stats[row.PlayerID];var recent domain.SeasonStats
     for _,y:=range projection.TrainingYears(year) { if history[y].GP>0 { recent=history[y] } }
     pred:=row.Predictions["marcel"]
     rate:=0.;if pred.MPG>0 { rate=pred.PPG/pred.MPG }
     probabilities[row.PlayerID]=projection.EstimateOpportunity(history,year,recent.PlayerKind,domain.SeasonContext{},pred.GP,pred.MPG,rate,p)
   }
   value:=struct {Report domain.BacktestReport `json:"report"`; Opportunity map[string]projection.OpportunityAssessment `json:"opportunity"`}{report,probabilities}
   content,err:=json.MarshalIndent(value,"","  ");check(err)
   path:=filepath.Join(*out,fmt.Sprintf("history_only_%d.json",year))
   check(os.WriteFile(path,append(content,'\n'),0644));fmt.Println(path)
 }
}
