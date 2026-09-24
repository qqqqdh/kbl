"""GS/40M single, historical and combined forecasts on frozen common cohorts."""
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import sqlite3,json,hashlib,math
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/gs40_model_comparison'
LIVE=ROOT/'kbl_analytics.db'
DB=ROOT/'tmp/gs40_comparison_snapshot.db'
OLD=ROOT/'output/research_restart/gamescore_incremental_subgroups.json'
TOTALS=ROOT/'output/game_score_research/season_scores.json'
B=2000;SEED=20260915;YEARS=list(range(2020,2026))
GS_MODELS={'carry':None,'gs_single':['prior_gs'],'history_single':['history_gs'],
'history_recent':['history_gs','prior_gs'],'simple':['prior_pts40','prior_mpg','prior_usg'],
'simple_plus':['prior_pts40','prior_mpg','prior_usg','prior_gs']}
SIDE_MODELS={'carry':None,'simple':['prior_ppg','prior_pts40','prior_mpg','prior_usg','log_prior_gp'],
'simple_plus':['prior_ppg','prior_pts40','prior_mpg','prior_usg','log_prior_gp','prior_gs']}
MODELS={'gs':GS_MODELS,'ppg':SIDE_MODELS,'mpg':SIDE_MODELS}
CONTRASTS={'gs':[('simple_plus','simple'),('simple_plus','gs_single'),('history_single','gs_single'),('history_recent','gs_single')],
'ppg':[('simple_plus','simple')],'mpg':[('simple_plus','simple')]}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(name,obj): (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def fit(x,y,z,w=None):
    if w is None:w=np.ones(len(y))
    mu=np.average(x,axis=0,weights=w);sd=np.sqrt(np.average((x-mu)**2,axis=0,weights=w));sd=np.where(sd>1e-9,sd,1)
    a=np.column_stack([np.ones(len(x)),(x-mu)/sd]);b=np.column_stack([np.ones(len(z)),(z-mu)/sd])
    penalty=np.eye(a.shape[1])*1e-6;penalty[0,0]=0
    beta=np.linalg.solve(a.T@(a*w[:,None])+penalty,a.T@(y*w))
    return b@beta,dict(beta=beta.tolist(),mean=mu.tolist(),sd=sd.tolist())

def read_games():
    con=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
    inv=[dict(r) for r in con.execute('SELECT s.season,s.complete,s.expected_games,count(g.game_id) games FROM seasons s LEFT JOIN games g USING(season) GROUP BY s.season')]
    for year in YEARS:assert any(r['season']==year and r['complete'] and r['games']==r['expected_games']==270 for r in inv)
    games=[dict(r) for r in con.execute('SELECT b.*,t.fga team_fga,t.fta team_fta,t.tov team_tov,t.total_minutes team_minutes FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id) WHERE b.season BETWEEN 2020 AND 2025 AND b.minutes_played>0 ORDER BY b.season,b.game_date,b.game_id,b.player_id')]
    con.close()
    assert len({(r['game_id'],r['player_id']) for r in games})==len(games)
    for r in games:
        assert r['minutes_played']>0 and r['team_minutes']>0
        r['gs_tenths']=10*r['points']+4*r['fgm']-7*r['fga']-4*(r['fta']-r['ftm'])+7*r['orb']+3*r['drb']+10*r['stl']+7*r['ast']+7*r['blk']-4*r['pf']-10*r['tov']
    return games,inv
def seasons(games,exclude_bad=False):
    groups=defaultdict(list)
    for r in games:
        if exclude_bad and r['game_id']=='S47G01N52':continue
        groups[(r['season'],r['player_id'])].append(r)
    out={}
    for key,rs in groups.items():
        n=len(rs);mins=math.fsum(r['minutes_played'] for r in rs);pts=sum(r['points'] for r in rs);total=sum(r['gs_tenths'] for r in rs)/10
        num=math.fsum(r['fga']+.44*r['fta']+r['tov'] for r in rs)
        den=math.fsum((r['team_fga']+.44*r['team_fta']+r['team_tov'])*r['minutes_played']/(r['team_minutes']/5) for r in rs)
        assert den>0
        out[key]=dict(gp=n,minutes=mins,gs_total=total,gs=40*total/mins,ppg=pts/n,pts40=40*pts/mins,mpg=mins/n,usg=100*num/den,last_date=max(r['game_date'] for r in rs))
    return out
def pairs(ss,threshold):
    out=[];counts=[]
    for target in range(2021,2026):
        eligible=[(pid,p) for (s,pid),p in ss.items() if s==target-1 and p['minutes']>=threshold]
        present=0
        for pid,p in eligible:
            t=ss.get((target,pid))
            if t is None:continue
            hist=[(year,ss[(year,pid)]) for year in range(max(2020,target-3),target) if (year,pid) in ss]
            # Fixed recency weights 3,4,5 times minutes, ratios of totals.
            hm=sum((year-target+6)*h['minutes'] for year,h in hist)
            hg=40*sum((year-target+6)*h['gs_total'] for year,h in hist)/hm
            assert p['last_date']<f'{target}-10-01'
            out.append(dict(player_id=pid,target_season=target,prior_minutes=p['minutes'],prior_gp=p['gp'],
                prior_gs=p['gs'],prior_ppg=p['ppg'],prior_pts40=p['pts40'],prior_mpg=p['mpg'],prior_usg=p['usg'],
                log_prior_gp=math.log1p(p['gp']),history_gs=hg,history_n=len(hist),
                gs=t['gs'],ppg=t['ppg'],mpg=t['mpg'],target_minutes=t['minutes'],target_gp=t['gp']))
            present+=1
        counts.append(dict(target_season=target,eligible_prior_players=len(eligible),observed_pairs=present,absent=len(eligible)-present))
    return out,counts

def metrics(y,p):
    return dict(n=len(y),mae=float(np.mean(abs(y-p))),rmse=float(np.sqrt(np.mean((y-p)**2))),bias=float(np.mean(p-y)))

def evaluate(rows,targets=('gs','ppg','mpg')):
    cache=[];saved=[];folds=[]
    for year in [2022,2023,2024,2025]:
        tr=[r for r in rows if r['target_season']<year];te=[r for r in rows if r['target_season']==year]
        assert max(r['target_season'] for r in tr)<year
        cc=dict(train=tr,test=te,targets={})
        f=dict(year=year,train_seasons=sorted({r['target_season'] for r in tr}),train_n=len(tr),test_n=len(te),metrics={},fits={})
        for target in targets:
            y=np.array([r[target] for r in tr]);yt=np.array([r[target] for r in te])
            model_cache={};f['metrics'][target]={};f['fits'][target]={};preds={}
            for name,features in MODELS[target].items():
                if features is None:
                    p=np.array([r['prior_'+target] for r in te]);info=None;arrays=None
                else:
                    x=np.array([[r[k] for k in features] for r in tr]);z=np.array([[r[k] for k in features] for r in te])
                    p,info=fit(x,y,z);arrays=(x,z)
                    if target!='gs':p=np.maximum(0,p)
                preds[name]=p;f['metrics'][target][name]=metrics(yt,p);f['fits'][target][name]=info
                model_cache[name]=dict(arrays=arrays,pred=p)
            for i,r in enumerate(te):
                saved.append(dict(player_id=r['player_id'],target_season=year,target=target,actual=float(yt[i]),history_n=r['history_n'],
                    prior_minutes=r['prior_minutes'],target_minutes=r['target_minutes'],predictions={name:float(p[i]) for name,p in preds.items()}))
            cc['targets'][target]=dict(y=y,yt=yt,models=model_cache)
        cache.append(cc);folds.append(f)
    pooled={}
    for target in targets:
        rr=[r for r in saved if r['target']==target];pooled[target]={}
        for name in MODELS[target]:
            pooled[target][name]=metrics(np.array([r['actual'] for r in rr]),np.array([r['predictions'][name] for r in rr]))
    return dict(folds=folds,pooled=pooled,predictions=saved),cache

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});index={p:i for i,p in enumerate(ids)}
    rng=np.random.default_rng(SEED);multiplicities=rng.multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    numer={t:{m:np.zeros(B) for m in MODELS[t]} for t in MODELS};den=np.zeros(B)
    for fi,c in enumerate(cache):
        wt=multiplicities[:,[index[r['player_id']] for r in c['train']]]
        we=multiplicities[:,[index[r['player_id']] for r in c['test']]]
        den+=we.sum(axis=1)
        for b in range(B):
            for target,t in c['targets'].items():
                for name,m in t['models'].items():
                    if m['arrays'] is None:p=m['pred']
                    else:
                        x,z=m['arrays'];p,_=fit(x,t['y'],z,wt[b])
                        if target!='gs':p=np.maximum(0,p)
                    numer[target][name][b]+=np.sum(we[b]*abs(p-t['yt']))
        print(f'bootstrap fold {fi+1}/4 complete',flush=True)
    summary={}
    for target in MODELS:
        values={m:v/den for m,v in numer[target].items()}
        summary[target]=dict(model_ci95={m:np.quantile(v,[.025,.975]).tolist() for m,v in values.items()},
            contrasts=[dict(a=a,b=b,delta_mae_ci95=np.quantile(values[a]-values[b],[.025,.975]).tolist()) for a,b in CONTRASTS[target]])
    return dict(draws=B,unique_players=len(ids),refit='diagnostic/production regression and training scaling, fixed game records and historical aggregation',results=summary)

def sliced_metrics(predictions,group):
    out={}
    for target in MODELS:
        rr=[r for r in predictions if r['target']==target and group(r)]
        out[target]={m:metrics(np.array([r['actual'] for r in rr]),np.array([r['predictions'][m] for r in rr])) for m in MODELS[target]}
    return out

def report(r):
    names={'carry':'직전 값 그대로','gs_single':'GS 단독 보정','history_single':'다년 GS 보정','history_recent':'다년 GS + 직전 GS','simple':'기본 스탯','simple_plus':'기본 스탯 + GS'}
    p=r['primary']
    lines=['# GS/40M의 단독·다년·복합 예측 비교','',
        '작성일: 2026-09-13. GS/40M은 앞선 문서의 Game Score/40과 동일한 지표다. 연구용 사후 검증이다.','',
        '## 핵심 발견','',
        'GS를 기본 스탯에 추가하면 다음 시즌 GS 예측이 개선된다는 이전 결과를 재현했다. 그러나 GS 하나를 보정한 모델과 비교하면 복합 모델의 우월성은 확인되지 않았다. 기존 개선 결과만으로 복합 모델을 채택할 이유는 부족하다.',
        '다년 GS 보정은 네 시즌 모두 GS 단독 보정보다 MAE가 낮았다. 개선 폭의 bootstrap 구간은 0을 포함하므로 확정적 개선이라고 부르지 않는다. 이 단순 후보를 우선 추적할 가치가 있다.',
        'PPG·MPG 예측에 GS를 추가한 이득은 작고 구간도 0을 포함했다. GS 자체의 생산성 설명과 일반 성적 예측의 추가 가치는 별개다.','',
        '## 질문과 범위','',
        '주 질문은 복합 지표가 단순 GS/40M 보정보다 다음 시즌 GS/40M을 더 잘 예측하는가다. 보조 질문은 GS/40M이 PPG·MPG 예측에도 정보를 더하는가다. 점수 자체를 잘 예측한다고 선수의 전체 기여도를 타당하게 측정한 것은 아니다.',
        'Game Score 원 가중치를 유지하고 시즌 GS 합계를 시즌 실제 출전시간 합계로 나눈 뒤 40을 곱했다. 경기별 분당 값의 단순 평균을 사용하지 않았으며 GS의 음수는 유지했다.',
        '추가 수집 중인 과거 시즌은 섞지 않고, 앞선 연구와 같은 2020~2025 정규시즌 자료를 고정된 DB 사본에서 읽었다. 직전 시즌 500분 이상 및 다음 시즌 실제 출전 선수가 주 표본이다. 다음 시즌 출전량을 자격 경계로 쓰지 않았다.',
        f'주 평가 표본은 {p["pooled"]["gs"]["gs_single"]["n"]}개 선수-시즌, 고유 선수 {len({x["player_id"] for x in p["predictions"]})}명이다. 미출전 선수의 per-game 성적을 0으로 넣지 않았다. 신인·이탈 선수로 일반화할 수 없다.','',
        '## 모델과 시간 분리','',
        'GS 단독 보정은 직전 GS/40M 하나로 다음 GS/40M을 선형 예측한다. 다년 GS는 최근 최대 3년의 GS 합계와 분을 3·4·5 가중치로 합한 비율이다. 이 값만 보정하거나 직전 GS와 함께 사용했다. 이 가중치는 실험 전에 고정했고 최적값이라는 주장은 하지 않는다.',
        'GS 기본 스탯 모델은 직전 PTS/40·MPG·USG이며 추가 모델은 GS를 더한다. PPG·MPG용 기본 모델에는 직전 PPG와 log(1+GP)도 포함한다. PPG·MPG는 별도 회귀의 비교이며 현재 운영 Marcel 자체를 수정·개선한 결과는 아니다.',
        '표준화는 학습 표본만 사용하고 기존 결과와 재현성을 맞추기 위해 회귀의 작은 수치 안정화 벌점 0.000001을 고정했다. GS 예측은 음수를 허용하고 PPG·MPG의 음수 예측만 0으로 제한했다.',
        '2021 목표 시즌 페어로 2022를 예측하고 이후 과거 목표 시즌을 누적한다. 첫 평가인 2022는 2020·2021의 최대 2년 이력만 가능하다. 같은 표본에 모든 후보를 적용하며 선수별 과거 관측 시즌수도 저장했다.','',
        '| 평가 연도 | 학습 목표 연도 | 학습 페어 | 평가 페어 |','|---|---|---:|---:|']
    for f in p['folds']:lines.append(f'| {f["year"]} | {f["train_seasons"]} | {f["train_n"]} | {f["test_n"]} |')
    lines+=['','## GS/40M 예측 결과','','MAE가 낮을수록 좋다. 시즌 전체 예측을 합친 선수-시즌 동일 가중 평균이다.','',
        '| 후보 | MAE | RMSE | MAE 95% 구간 |','|---|---:|---:|---|']
    for m,v in p['pooled']['gs'].items():
        ci=r['bootstrap']['results']['gs']['model_ci95'][m]
        lines.append(f'| {names[m]} | {v["mae"]:.3f} | {v["rmse"]:.3f} | {ci[0]:.3f}~{ci[1]:.3f} |')
    lines+=['','## 같은 선수 재표집에서 계산한 차이','','앞 후보 MAE - 뒤 후보 MAE. 음수이면 앞 후보가 개선된다.','',
        '| 비교 | MAE 차이 | 95% 구간 |','|---|---:|---|']
    for c in r['bootstrap']['results']['gs']['contrasts']:
        a,b=c['a'],c['b'];ci=c['delta_mae_ci95'];d=p['pooled']['gs'][a]['mae']-p['pooled']['gs'][b]['mae']
        lines.append(f'| {names[a]} - {names[b]} | {d:+.3f} | {ci[0]:+.3f}~{ci[1]:+.3f} |')
    lines+=['','## 시즌별 GS/40M MAE','','| 연도 | GS 단독 | 다년 GS | 다년+직전 | 기본+GS |','|---|---:|---:|---:|---:|']
    for f in p['folds']:
        m=f['metrics']['gs'];lines.append(f'| {f["year"]} | {m["gs_single"]["mae"]:.3f} | {m["history_single"]["mae"]:.3f} | {m["history_recent"]["mae"]:.3f} | {m["simple_plus"]["mae"]:.3f} |')
    lines+=['','## PPG·MPG로의 추가 정보','','| 예측 대상 | 기본 MAE | +GS MAE | 차이 | 차이의 95% 구간 |','|---|---:|---:|---:|---|']
    for t in ['ppg','mpg']:
        b=p['pooled'][t]['simple']['mae'];a=p['pooled'][t]['simple_plus']['mae'];ci=r['bootstrap']['results'][t]['contrasts'][0]['delta_mae_ci95']
        lines.append(f'| {t.upper()} | {b:.3f} | {a:.3f} | {a-b:+.3f} | {ci[0]:+.3f}~{ci[1]:+.3f} |')
    lines+=['','## 감도와 재현성','',
        '직전 시즌 250분 이상으로 완화한 비교, S47G01N52 경기 전체 제외, 2025 평가 제외, 관측 이력 2시즌 이상인 표본을 별도로 확인했다. 2025 제외도 이미 열람한 자료이므로 완전히 독립적인 최종 검증이라고 부르지 않는다.',
        '| 분석 | 평가 페어 | GS 단독 MAE | 다년 GS MAE | 기본+GS MAE |','|---|---:|---:|---:|---:|']
    sens={'주 분석':p['pooled'],'250분 기준':r['threshold250']['pooled'],'문제 경기 제외':r['exclude_bad_game']['pooled'],'2025 제외':r['without2025'],'2시즌 이상 이력':r['history2plus']}
    for name,v in sens.items():lines.append(f'| {name} | {v["gs"]["gs_single"]["n"]} | {v["gs"]["gs_single"]["mae"]:.3f} | {v["gs"]["history_single"]["mae"]:.3f} | {v["gs"]["simple_plus"]["mae"]:.3f} |')
    lines+=['',
        '2025 제외·2시즌 이상 이력 표는 주 분석의 고정 예측에서 해당 평가 행을 선택한 결과다. 250분 기준·문제 경기 제외는 그 조건으로 모델을 다시 학습했다. 서로 다른 표본의 MAE를 직접 우열 비교하지 않는다.',
        f'기존 500분 기준 기본/추가 모델 MAE를 각각 {r["checks"]["reproduced_simple_mae"]:.6f} / {r["checks"]["reproduced_plus_mae"]:.6f}로 재현했다. 시즌 GS·출전시간·경기 수를 앞선 산출물과 대조했다.',
        '선수 ID를 2,000회 복원 추출하고 같은 선수의 학습·평가 모든 시즌을 함께 유지했다. 매번 회귀와 표준화를 다시 계산했다. GS 공식·원자료·역사적 집계는 고정돼 있으며 새 시즌 공통 충격과 원자료 버전의 불확실성을 포괄하지 않는다.',
        '확인적 연구가 아닌 기존 결과에 노출된 탐색 비교다. 2025는 설계 노출 시즌이며 다중 비교 구간은 보정하지 않았다. 구간에 0이 들어가면 차이가 확인되지 않은 것이지 동등성의 증명이 아니다.','',
        '## 판정','']
    gs=p['pooled']['gs'];ci=next(c['delta_mae_ci95'] for c in r['bootstrap']['results']['gs']['contrasts'] if c['a']=='simple_plus' and c['b']=='gs_single')
    lines.append(f'복합 모델의 GS 단독 대비 MAE 차이는 {gs["simple_plus"]["mae"]-gs["gs_single"]["mae"]:+.3f}, 구간은 {ci[0]:+.3f}~{ci[1]:+.3f}다. 단순 스탯에 GS를 추가했을 때의 개선과 GS 단독 대비 복합 모델의 필요성을 구분해야 한다.')
    for t in ['ppg','mpg']:
        ci=r['bootstrap']['results'][t]['contrasts'][0]['delta_mae_ci95']
        lines.append(f'{t.upper()}에 GS를 추가한 효과는 '+('개선 구간이 0 아래에 있다. 다만 다른 시즌에서의 독립 재현이 필요하다.' if ci[1]<0 else '이번 구간에서 확정적인 개선을 확인하지 못했다.'))
    lines+=['',
        '다음 단계는 선수의 현재 생산성을 설명하는 GS/40M 표시와 미래 생산성 예측을 구분하고, 단순 기준을 유지한 채 독립 시즌을 축적하는 것이다. 득점에 잡히지 않는 수비·오프볼 활동·동료 및 상대 효과를 포괄한 종합 기여도라고 이름 붙이지 않는다.',
        '이번 결과로 RCR의 k 보정 연구를 다시 시작할 근거는 생기지 않는다. 모든 선수·시즌 예측과 학습 계수, 입력 해시, 제외 인원은 JSON에 저장했다.']
    (OUT/'GS40M_단독_다년_복합모델_검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    live=sqlite3.connect(LIVE.as_uri()+'?mode=ro',uri=True);frozen=sqlite3.connect(DB);live.backup(frozen);frozen.close();live.close()
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),season_range=YEARS,
        min_prior_minutes_primary=500,min_prior_minutes_sensitivity=250,target_minutes_selection='none except active appearance',
        models=MODELS,primary_contrast='GS simple_plus minus gs_single MAE',contrasts=CONTRASTS,
        history='Up to 3 available prior seasons, recency factors 3/4/5 multiplied by minute exposure; no target info',
        fitting='train-only standardization, fixed alpha=1e-6 numerical stabilization; unbounded GS, nonnegative PPG/MPG predictions',
        bootstrap=dict(draws=B,seed=SEED,unit='player shared across all train/test seasons',refit=True),
        exploratory=True,design_exposed_2025=True,scope='research-only; no changes to production or RCR',
        hashes={str(p.relative_to(ROOT)):sha(p) for p in [DB,OLD,TOTALS,Path(__file__)]})
    dump('protocol.json',protocol)
    games,inventory=read_games();ss=seasons(games);old_totals=json.loads(TOTALS.read_text(encoding='utf-8'))
    n=0
    for r in old_totals:
        if not r['gp']:continue
        v=ss[(r['season'],r['player_id'])]
        assert v['gp']==r['gp'] and abs(v['minutes']-r['minutes'])<1e-8 and abs(v['gs_total']-r['game_score_total'])<1e-8
        n+=1
    rows,cohorts=pairs(ss,500);primary,cache=evaluate(rows)
    old=json.loads(OLD.read_text(encoding='utf-8'))['minimum_thresholds']['500']['pooled_models']
    for m,om in [('simple','simple_pts40_mpg_usg'),('simple_plus','plus_gmsc40')]:
        assert abs(primary['pooled']['gs'][m]['mae']-old[om]['mae'])<1e-8,'Prior result failed reproduction'
    # Frequency-weight refit agrees with literal replicated data.
    cc=cache[0]['targets']['gs'];x,z=cc['models']['simple_plus']['arrays'];w=np.arange(len(x))%3;idx=np.repeat(np.arange(len(x)),w)
    a,_=fit(x,cc['y'],z,w);b,_=fit(x[idx],cc['y'][idx],z);assert np.allclose(a,b,atol=1e-8)
    a,_=fit(x,cc['y'],z);b,_=fit(x,cc['y'],z[:1]);assert np.allclose(a[:1],b)
    print('Previous totals and MAEs reproduced; common cohort',len(rows),flush=True)
    boot=bootstrap(rows,cache)
    row250,c250=pairs(ss,250);eval250,_=evaluate(row250)
    badrows,badcounts=pairs(seasons(games,True),500);bad,_=evaluate(badrows)
    result=dict(protocol=protocol,inventory=inventory,cohorts=cohorts,rows=rows,primary=primary,bootstrap=boot,
        threshold250=eval250,cohorts250=c250,exclude_bad_game=bad,exclude_bad_cohorts=badcounts,
        without2025=sliced_metrics(primary['predictions'],lambda r:r['target_season']<2025),
        history2plus=sliced_metrics(primary['predictions'],lambda r:r['history_n']>=2),
        checks=dict(reconciled_seasons=n,reproduced_simple_mae=primary['pooled']['gs']['simple']['mae'],
            reproduced_plus_mae=primary['pooled']['gs']['simple_plus']['mae'],weighted_refit_identity=True,
            no_test_scaling=True,snapshot_unchanged=sha(DB)==protocol['hashes'][str(DB.relative_to(ROOT))]))
    assert result['checks']['snapshot_unchanged']
    dump('results.json',result);report(result)
    print(json.dumps(dict(pooled=primary['pooled'],bootstrap=boot),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
