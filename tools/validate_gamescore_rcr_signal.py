"""Research-only comparison of prior-season Game Score volatility with RCR."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, math, statistics

ROOT = Path(__file__).resolve().parents[1]
GS = ROOT / 'output/game_score_research/game_scores.json'
SEASON = ROOT / 'output/game_score_research/season_scores.json'
RCR = ROOT / 'output/research_restart/rcr_multiseason_validation.json'
OUT = ROOT / 'output/research_restart'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def ranks(v):
    order=sorted(range(len(v)), key=lambda i:(v[i],i)); out=[0.0]*len(v); i=0
    while i<len(order):
        j=i+1
        while j<len(order) and v[order[j]]==v[order[i]]: j+=1
        r=(i+1+j)/2.0
        for k in order[i:j]: out[k]=r
        i=j
    return out

def pearson(x,y):
    mx,my=statistics.fmean(x),statistics.fmean(y)
    den=math.sqrt(sum((a-mx)**2 for a in x)*sum((b-my)**2 for b in y))
    return sum((a-mx)*(b-my) for a,b in zip(x,y))/den if den else 0.0

def auc(labels, signal):
    pos=[i for i,z in enumerate(labels) if z]; neg=[i for i,z in enumerate(labels) if not z]
    if not pos or not neg: return None
    rr=ranks(signal); u=sum(rr[i] for i in pos)-len(pos)*(len(pos)+1)/2
    return u/(len(pos)*len(neg))

def metric(rows, signal_name, fn, outcome):
    y=[r[outcome] for r in rows]; s=[fn(r) for r in rows]; k=max(1,math.ceil(len(rows)*.2))
    threshold=sorted(y,reverse=True)[k-1]; labels=[z>=threshold for z in y]
    order=sorted(range(len(rows)),key=lambda i:(-s[i],i)); top=order[:k]
    top_pos=sum(labels[i] for i in top); base=statistics.fmean(y); top_mean=statistics.fmean(y[i] for i in top)
    return {'signal':signal_name,'outcome':outcome,'n':len(rows),'top_k':k,'spearman_rho':pearson(ranks(s),ranks(y)),
            'auroc_top20_label':auc(labels,s),'precision_at_top20':top_pos/k,'recall_at_top20':top_pos/sum(labels),
            'top20_mean_absolute_error':top_mean,'overall_mean_absolute_error':base,'top20_lift':top_mean/base if base else None}

def volatility(xs):
    if len(xs)<2: return {'sd':None,'mad':None,'half_change':None}
    m=statistics.fmean(xs); sd=math.sqrt(sum((x-m)**2 for x in xs)/(len(xs)-1)); mad=statistics.fmean(abs(x-m) for x in xs)
    cut=max(1,len(xs)//2); return {'sd':sd,'mad':mad,'half_change':abs(statistics.fmean(xs[cut:])-statistics.fmean(xs[:cut]))}

gs_rows=json.loads(GS.read_text(encoding='utf-8')); season_rows=json.loads(SEASON.read_text(encoding='utf-8')); rcr=json.loads(RCR.read_text(encoding='utf-8'))
game_values={}
for r in gs_rows:
    if r['minutes']>0 and r['game_score_per40'] is not None:
        game_values.setdefault((int(r['season']),str(r['player_id'])),[]).append((r['game_date'],r['game_score_per40']))
season_map={(int(r['season']),str(r['player_id'])):r for r in season_rows if r.get('gp',0)>0}

def build(min_minutes):
    out=[]
    for base in rcr['rows']:
        target=int(base['target_season']); pid=str(base['player_id']); prior=season_map.get((target-1,pid)); target_row=season_map.get((target,pid)); games=game_values.get((target-1,pid),[])
        if not prior or prior['minutes']<min_minutes or not target_row or len(games)<5: continue
        xs=[x[1] for x in sorted(games)]; v=volatility(xs)
        out.append({**base,'prior_gmsc40':prior['game_score_per40'],'target_gmsc40':target_row['game_score_per40'],
                    'absolute_gmsc40_change':abs(target_row['game_score_per40']-prior['game_score_per40']),
                    'prior_gmsc40_sd':v['sd'],'prior_gmsc40_mad':v['mad'],'prior_gmsc40_half_change':v['half_change'],
                    'prior_active_games':len(xs),'prior_minutes':prior['minutes']})
    return out

signals={'RCR_score_risk':lambda r:-r['score'],'GameScore_sd_risk':lambda r:r['prior_gmsc40_sd'],
         'GameScore_MAD_risk':lambda r:r['prior_gmsc40_mad'],'GameScore_half_change_risk':lambda r:r['prior_gmsc40_half_change'],
         'history_volume_risk':lambda r:1/math.sqrt(max(r['training_gp'],1)),'MPG_variance_risk':lambda r:math.sqrt(max(r['mpg_variance'],0))}
outcomes=['absolute_ppg_error','absolute_mpg_error','absolute_gmsc40_change']

def run_threshold(t):
    rows=build(t); pooled=[metric(rows,n,f,o) for o in outcomes for n,f in signals.items()]; folds=[]
    for season in [2023,2024,2025]:
        fr=[r for r in rows if r['target_season']==season]
        folds.append({'target_season':season,'n':len(fr),'metrics':[metric(fr,n,f,o) for o in outcomes for n,f in signals.items()]})
    return {'min_prior_minutes':t,'n':len(rows),'pooled_metrics':pooled,'folds':folds,'rows':rows}

results={'version':'gamescore-rcr-signal-v0.1','generated_at':datetime.now(timezone.utc).isoformat(),
         'sources':{'games':str(GS),'games_sha256':sha(GS),'season_scores':str(SEASON),'season_scores_sha256':sha(SEASON),'rcr_benchmark':str(RCR),'rcr_benchmark_sha256':sha(RCR)},
         'scope':'Prior-season Game Score volatility as a diagnostic signal for next-season errors; retrospective research only.',
         'thresholds':[run_threshold(250),run_threshold(500)],
         'design':{'signals':list(signals),'outcomes':outcomes,'large_error_label':'top 20% within each pooled or fold sample','no_parameter_fitting':True,
                   'caveat':'Corrected retrospective snapshot; 2025 is design-exposed and not an independent final holdout.'},
         'limitations':['Game Score volatility is a box-score signal, not causal impact.','The existing RCR rows use a three-season history; this is an aligned comparison, not a refit.','Low-minute and missing prior seasons are excluded by threshold.']}
(OUT/'gamescore_rcr_signal_validation.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

lines=['# Game Score 변동성의 RCR 후보 신호 검증','','직전 시즌 경기별 Game Score/40 변동성이 다음 시즌 예측오차를 구분하는지, 기존 RCR 및 단순 기준과 같은 평가 표본에서 탐색적으로 비교했다.','','## 500분 기준 누적 결과','','| 오차 | 신호 | n | Spearman rho | AUROC | Top20 MAE | 전체 MAE | Lift |','|---|---|---:|---:|---:|---:|---:|---:|']
th=next(x for x in results['thresholds'] if x['min_prior_minutes']==500)
for m in th['pooled_metrics']: lines.append(f"| {m['outcome']} | {m['signal']} | {m['n']} | {m['spearman_rho']:+.3f} | {m['auroc_top20_label']:.3f} | {m['top20_mean_absolute_error']:.3f} | {m['overall_mean_absolute_error']:.3f} | {m['top20_lift']:.3f} |")
lines += ['','## 500분 기준 시즌별 Game Score/40 SD 결과','','| 목표 시즌 | n | PPG AUROC | MPG AUROC | GmSc/40 변화 AUROC |','|---:|---:|---:|---:|---:|']
for f in th['folds']:
    get={(m['outcome'],m['signal']):m for m in f['metrics']}
    lines.append(f"| {f['target_season']} | {f['n']} | {get['absolute_ppg_error','GameScore_sd_risk']['auroc_top20_label']:.3f} | {get['absolute_mpg_error','GameScore_sd_risk']['auroc_top20_label']:.3f} | {get['absolute_gmsc40_change','GameScore_sd_risk']['auroc_top20_label']:.3f} |")
lines += ['','## 해석','','Game Score/40 변동성을 RCR에 추가할 때는 변동성이 다음 시즌 오차의 위험 신호인지와 기존 RCR·출전량 기준보다 추가 정보를 주는지를 분리해서 봐야 한다. AUROC가 0.5 부근이고 top-20% lift가 1에 가까우면 위험 구분력이 약하다는 뜻이다. 특정 시즌 하나에서만 높은 값이 나오면 보정 파라미터를 정당화하지 않는다.','','## 판정과 다음 단계','','현재 결과는 Game Score 변동성을 RCR 보정 변수로 승격시키지 않는다. 새 시즌 반복, 선수 단위 bootstrap, 시즌별 방향 일관성, PTS/40·MPG·기존 RCR과의 중복 정보를 먼저 확인해야 한다. 2025는 설계 노출 폴드이며 자료는 역사적 Point-in-Time vintage가 아닌 사후 정정 스냅샷이다. k·위험 경계·자동 보정 로직은 변경하지 않았다.','',f"산출 데이터: `gamescore_rcr_signal_validation.json` (Game Score 입력 SHA-256: `{results['sources']['games_sha256']}`)."]
(OUT/'gamescore_rcr_signal_validation.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'thresholds':[{'min_prior_minutes':x['min_prior_minutes'],'n':x['n'],'metrics':x['pooled_metrics'][:6]} for x in results['thresholds']]},ensure_ascii=False,indent=2))
