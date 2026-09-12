"""Subgroup test of Game Score/40 incremental information."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, math, sqlite3, statistics

ROOT=Path(__file__).resolve().parents[1]; DB=ROOT/'kbl_analytics.db'; OUT=ROOT/'output/research_restart'; OUT.mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def mean(x):
    x=list(x)
    return sum(x)/len(x) if x else None
def mae(rows): return mean(abs(r['pred']-r['target']) for r in rows)
def solve(A,b):
    n=len(b); M=[list(map(float,A[i]))+[float(b[i])] for i in range(n)]
    for c in range(n):
        p=max(range(c,n),key=lambda i:abs(M[i][c])); M[c],M[p]=M[p],M[c]; q=M[c][c]
        if abs(q)<1e-12: M[c][c]+=1e-8; q=M[c][c]
        for j in range(c,n+1): M[c][j]/=q
        for i in range(n):
            if i==c: continue
            q=M[i][c]
            for j in range(c,n+1): M[i][j]-=q*M[c][j]
    return [M[i][n] for i in range(n)]
def fit(train,features):
    stats=[]
    for f in features:
        v=[r[f] for r in train]; m=mean(v); s=math.sqrt(mean((x-m)**2 for x in v)); stats.append((m,s if s>1e-9 else 1.0))
    X=[[1.0]+[(r[f]-m)/s for f,(m,s) in zip(features,stats)] for r in train]; y=[r['target'] for r in train]; k=len(features)+1
    A=[[sum(z[i]*z[j] for z in X) for j in range(k)] for i in range(k)]; b=[sum(z[i]*yy for z,yy in zip(X,y)) for i in range(k)]
    for i in range(1,k): A[i][i]+=1e-6
    beta=solve(A,b)
    return lambda r: beta[0]+sum(beta[i+1]*(r[f]-stats[i][0])/stats[i][1] for i,f in enumerate(features))
def agg(rows):
    gp=len(rows); minutes=sum(r['minutes_played'] for r in rows); pts=sum(r['points'] for r in rows); gs=sum(r['gmsc'] for r in rows)
    un=sum(r['fga']+.44*r['fta']+r['tov'] for r in rows); ud=sum((r['team_fga']+.44*r['team_fta']+r['team_tov'])*r['minutes_played']/(r['team_minutes']/5) for r in rows if r['team_minutes']>0)
    return {'gp':gp,'minutes':minutes,'pts40':40*pts/minutes,'ppg':pts/gp,'mpg':minutes/gp,'usg':100*un/ud if ud else None,'gmsc40':40*gs/minutes,'starter_share':sum(r['is_starter'] for r in rows)/gp,'team_ids':sorted({r['team_id'] for r in rows})}
conn=sqlite3.connect(DB); conn.row_factory=sqlite3.Row
q="SELECT b.*,t.fga team_fga,t.fta team_fta,t.tov team_tov,t.total_minutes team_minutes FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id) WHERE b.minutes_played>0 ORDER BY b.season,b.game_date,b.game_id,b.player_id"
groups={}
for r in conn.execute(q):
    d=dict(r); d['gmsc']=d['points']+.4*d['fgm']-.7*d['fga']-.4*(d['fta']-d['ftm'])+.7*d['orb']+.3*d['drb']+d['stl']+.7*d['ast']+.7*d['blk']-.4*d['pf']-d['tov']; groups.setdefault((int(d['season']),str(d['player_id'])),[]).append(d)
conn.close(); season={k:agg(v) for k,v in groups.items()}; pair=[]
for (s,pid),prior in season.items():
    target=season.get((s+1,pid))
    if not target or prior['minutes']<250 or prior['usg'] is None: continue
    rows=groups[(s,pid)]; cut=max(1,len(rows)//2); a,b=agg(rows[:cut]),agg(rows[cut:]); stable=len(prior['team_ids'])==1 and abs(b['mpg']-a['mpg'])<=3 and abs(b['starter_share']-a['starter_share'])<=.25
    pair.append({'player_id':pid,'prior_season':s,'target_season':s+1,'target':target['gmsc40'],'prior_minutes':prior['minutes'],'prior_pts40':prior['pts40'],'prior_mpg':prior['mpg'],'prior_usg':prior['usg'],'prior_gmsc40':prior['gmsc40'],'subgroup_minutes':('250-500' if prior['minutes']<500 else '500-750' if prior['minutes']<750 else '750+'),'subgroup_role':('stable_proxy' if stable else 'role_change_proxy')})
def evaluate(data):
    seasons=sorted({r['target_season'] for r in data}); models={'simple_pts40_mpg_usg':['prior_pts40','prior_mpg','prior_usg'],'plus_gmsc40':['prior_pts40','prior_mpg','prior_usg','prior_gmsc40']}; allpred={m:[] for m in models}; folds=[]
    for s in seasons:
        train=[r for r in data if r['target_season']<s]; test=[r for r in data if r['target_season']==s]
        if len(train)<20 or not test: continue
        fns={m:fit(train,fs) for m,fs in models.items()}; rows={m:[] for m in models}
        for r in test:
            for m,fn in fns.items(): rows[m].append({**r,'pred':fn(r)})
        for m in models: allpred[m].extend(rows[m])
        folds.append({'target_season':s,'training_pairs':len(train),'test_pairs':len(test),'models':{m:{'n':len(rows[m]),'mae':mae(rows[m])} for m in models}})
    subgroups={'all':lambda r:True,'minutes_250_500':lambda r:r['subgroup_minutes']=='250-500','minutes_500_750':lambda r:r['subgroup_minutes']=='500-750','minutes_750_plus':lambda r:r['subgroup_minutes']=='750+','stable_proxy':lambda r:r['subgroup_role']=='stable_proxy','role_change_proxy':lambda r:r['subgroup_role']=='role_change_proxy'}; sub=[]
    for name,fn in subgroups.items():
        a=[r for r in allpred['simple_pts40_mpg_usg'] if fn(r)]; b=[r for r in allpred['plus_gmsc40'] if fn(r)]; sub.append({'subgroup':name,'n':len(a),'simple_mae':mae(a) if a else None,'plus_mae':mae(b) if b else None,'mae_difference_plus_minus_simple':mae(b)-mae(a) if a else None})
    return {'pair_count':len(data),'evaluated_pair_count':len(allpred['plus_gmsc40']),'folds':folds,'pooled_models':{m:{'n':len(v),'mae':mae(v),'rmse':math.sqrt(mean((r['pred']-r['target'])**2 for r in v))} for m,v in allpred.items()},'subgroups':sub}
results={'version':'gamescore-subgroup-incremental-v0.1','generated_at':datetime.now(timezone.utc).isoformat(),'database':str(DB),'database_sha256':sha(DB),'scope':'Expanding-window next-season Game Score/40 prediction; research only; no production changes.','design':{'base_features':['prior PTS/40','prior MPG','prior USG'],'added_feature':'prior Game Score/40','subgroups':['prior minutes bands','stable/role-change proxy from prior-season halves'],'target':'next-season Game Score/40','time_order':'train only on earlier target seasons','retrospective_caveat':'Corrected snapshot, not historical-vintage PIT; 2025 is design-exposed.'},'minimum_thresholds':{'250':evaluate([r for r in pair if r['prior_minutes']>=250]),'500':evaluate([r for r in pair if r['prior_minutes']>=500])},'limitations':['USG is event-based, not a causal possession measure.','Role subgroup is an exploratory prior-season stability proxy.','Subgroup results are descriptive and not multiplicity-adjusted.']}
(OUT/'gamescore_incremental_subgroups.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
e=results['minimum_thresholds']['500']; fmt=lambda x: 'n/a' if x is None else f'{x:.3f}'; lines=['# Game Score/40 하위집단 추가정보 검증','','Game Score/40이 직전 시즌 PTS/40·MPG·USG를 넘어 다음 시즌 Game Score/40 예측에 추가 정보를 주는지 하위집단별로 검증했다.','','## 500분 이상 기준','','| 하위집단 | n | 기본 모델 MAE | + Game Score/40 MAE | 차이 |','|---|---:|---:|---:|---:|']
for r in e['subgroups']: lines.append(f"| {r['subgroup']} | {r['n']} | {fmt(r['simple_mae'])} | {fmt(r['plus_mae'])} | {fmt(r['mae_difference_plus_minus_simple'])} |")
lines += ['','## 누적 전체 결과','','| 직전 최소 분 | 평가 페어 | 기본 모델 MAE | + Game Score/40 MAE | 개선 폭 |','|---:|---:|---:|---:|---:|']
for k,v in results['minimum_thresholds'].items(): lines.append(f"| {k} | {v['evaluated_pair_count']} | {v['pooled_models']['simple_pts40_mpg_usg']['mae']:.3f} | {v['pooled_models']['plus_gmsc40']['mae']:.3f} | {v['pooled_models']['plus_gmsc40']['mae']-v['pooled_models']['simple_pts40_mpg_usg']['mae']:+.3f} |")
lines += ['','## 판정','','Game Score/40 추가 모델의 MAE가 기본 모델보다 낮은 하위집단과 높은 하위집단을 함께 봐야 한다. 전체 개선이 특정 하위집단 하나에만 의존하거나 시즌별 방향이 뒤집히면 운영 승격 근거가 약해진다. 이번 결과는 탐색적이며, 새 시즌과 독립된 Point-in-Time 자료에서 반복 검증하기 전에는 RCR 보정 변수로 사용하지 않는다.','','다음 단계는 하위집단 기준 동결, 새 시즌 반복 검증, 선수 단위 bootstrap, USG 원자료 정합성 검사다.']
(OUT/'gamescore_incremental_subgroups.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'500':e},ensure_ascii=False,indent=2))
