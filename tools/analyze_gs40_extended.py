"""Frozen GS/40 model extension to 2018-2025 with scoped raw audit."""
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
import sqlite3,json,math,hashlib
import numpy as np
import analyze_gs40_model_comparison as prev
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/gs40_extended'
DB=ROOT/'tmp/gs40_extended_snapshot.db'
OLD=ROOT/'output/research_restart/gs40_model_comparison/results.json'
MAP=[('points','score',10),('fgm','fgt',4),('fga','fgtA',-7),('fta','ftA',-4),('ftm','ft',4),('orb','offr',7),('drb','defr',3),('stl','stl',10),('ast','ast',7),('blk','bs',7),('pf','foul',-4),('tov','to',-10)]
MODELS=prev.GS_MODELS;B=2000
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(name,x):(OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def load_and_audit():
    c=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    inventory=[dict(r) for r in c.execute('select s.season,s.complete,s.expected_games,count(g.game_id) games from seasons s left join games g using(season) group by s.season')]
    for year in range(2018,2026):assert any(r['season']==year and r['complete']==1 and r['games']==r['expected_games'] for r in inventory)
    new=[dict(r) for r in c.execute('select * from player_game_box_scores where season in (2018,2019)')]
    raw={};hashes={};errors=[];zero_time_events=[]
    for r in new:
        p=ROOT/r['raw_payload_path']
        if p not in raw:
            content=p.read_bytes();digest=hashlib.sha256(content).hexdigest()
            assert digest==p.stem
            data=json.loads(content);raw[p]={str(a['player']['pcode']):a for a in data};assert len(raw[p])==len(data)
            hashes[str(p.relative_to(ROOT))]=digest
        a=raw[p][r['player_id']];assert str(a['player']['tcode'])==r['team_id']
        for field,key,_ in MAP:
            assert r[field]==a['records'][key],(r['game_id'],r['player_id'],field)
            assert isinstance(r[field],int) and r[field]>=0
        assert abs(r['minutes_played']-a['records']['playMin']-a['records']['playSec']/60)<1e-9
        assert r['points']==2*r['fgm']+r['fg3m']+r['ftm']
        assert r['fgm']<=r['fga'] and r['ftm']<=r['fta'] and r['trb']==r['orb']+r['drb']
        # A zero-minute row can be a legitimate technical/free-throw event.
        # It is retained in the raw reconciliation but excluded from active
        # GS/40 exposure aggregates by the existing minutes_played>0 rule.
        if r['minutes_played']==0 and any(r[f] for f,_,_ in MAP):
            zero_time_events.append({k:r[k] for k in ('season','game_id','game_date','player_id','team_id','minutes_played','points','fta','ftm','pf','tov')})
    assert len({(r['game_id'],r['player_id']) for r in new})==len(new)
    games=[dict(r) for r in c.execute('SELECT b.*,t.fga team_fga,t.fta team_fta,t.tov team_tov,t.total_minutes team_minutes FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id) WHERE b.season BETWEEN 2018 AND 2025 AND b.minutes_played>0 ORDER BY b.season,b.game_date,b.game_id,b.player_id')]
    active_count=c.execute('select count(*) from player_game_box_scores where season between 2018 and 2025 and minutes_played>0').fetchone()[0]
    assert len(games)==active_count
    for r in games:r['gs_tenths']=sum(w*r[f] for f,_,w in MAP)
    balances=[dict(r) for r in c.execute('SELECT b.season,b.game_id,b.team_id,sum(b.points) player_points,t.points team_points,sum(b.minutes_played) player_minutes,t.total_minutes team_minutes FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id) WHERE b.season BETWEEN 2018 AND 2025 GROUP BY b.game_id,b.team_id HAVING sum(b.points)!=t.points OR abs(sum(b.minutes_played)-t.total_minutes)>.1')]
    scoreboard=[dict(r) for r in c.execute('SELECT g.game_id,t.team_id FROM games g JOIN team_game_box_scores t USING(game_id) WHERE g.season BETWEEN 2018 AND 2025 AND ((t.team_id=g.home_team_id AND t.points!=g.home_score) OR (t.team_id=g.away_team_id AND t.points!=g.away_score))')]
    assert not scoreboard
    counts={}
    for year in [2018,2019]:
        rs=[r for r in new if r['season']==year];gg={r['game_id'] for r in rs}
        expected=next(x['expected_games'] for x in inventory if x['season']==year)
        assert len(gg)==expected
        sides=c.execute('select game_id,count(*) n from team_game_box_scores where season=? group by game_id having count(*)!=2',(year,)).fetchall();assert not sides
        counts[year]=dict(games=len(gg),player_rows=len(rs),active_rows=sum(r['minutes_played']>0 for r in rs))
    c.close()
    return games,dict(inventory=inventory,new_season_counts=counts,raw_rows_checked=len(new),raw_objects=len(raw),raw_hashes=hashes,field_mismatches=0,scoreboard_mismatches=0,balance_issues=balances,zero_time_events=zero_time_events,
        scope='GS inputs/minutes raw reconciliation and arithmetic; no full independent team-stat or historical-vintage verification')

def make_pairs(ss,exclude2019=False):
    rows=[];cohorts=[]
    for t in range(2019,2026):
        if exclude2019 and t in (2019,2020):continue
        candidates=[(p,v) for (s,p),v in ss.items() if s==t-1 and v['minutes']>=500]
        n=0
        for pid,p in candidates:
            q=ss.get((t,pid))
            if q is None:continue
            hist=[(s,ss[(s,pid)]) for s in range(max(2018,t-3),t) if (s,pid) in ss and not(exclude2019 and s==2019)]
            hg=40*sum((s-t+6)*v['gs_total'] for s,v in hist)/sum((s-t+6)*v['minutes'] for s,v in hist)
            assert all(v['last_date']<f'{t}-10-01' for s,v in hist)
            rows.append(dict(player_id=pid,target_season=t,prior_minutes=p['minutes'],prior_gs=p['gs'],history_gs=hg,
                prior_pts40=p['pts40'],prior_mpg=p['mpg'],prior_usg=p['usg'],gs=q['gs'],history_n=len(hist)))
            n+=1
        cohorts.append(dict(target_season=t,candidates=len(candidates),paired=n,absent=len(candidates)-n))
    return rows,cohorts

def evaluate(rows):
    folds=[];cache=[];predictions=[]
    for year in sorted({r['target_season'] for r in rows}):
        tr=[r for r in rows if r['target_season']<year];te=[r for r in rows if r['target_season']==year]
        if len(tr)<20:continue
        y=np.array([r['gs'] for r in tr]);yt=np.array([r['gs'] for r in te])
        cc=dict(tr=tr,te=te,y=y,yt=yt,models={});metrics={};fits={};preds={}
        for m,features in MODELS.items():
            arrays=None;info=None
            if features is None:p=np.array([r['prior_gs'] for r in te])
            else:
                x=np.array([[r[f] for f in features] for r in tr]);z=np.array([[r[f] for f in features] for r in te])
                p,info=prev.fit(x,y,z);arrays=(x,z)
            cc['models'][m]=dict(arrays=arrays,pred=p);metrics[m]=prev.metrics(yt,p);fits[m]=info;preds[m]=p
        for i,r in enumerate(te):predictions.append(dict(**r,predictions={m:float(p[i]) for m,p in preds.items()}))
        folds.append(dict(year=year,train_n=len(tr),test_n=len(te),train_years=sorted({r['target_season'] for r in tr}),metrics=metrics,fits=fits))
        cache.append(cc)
    def summarize(rr):
        return {m:prev.metrics(np.array([r['gs'] for r in rr]),np.array([r['predictions'][m] for r in rr])) for m in MODELS} if rr else None
    return dict(folds=folds,predictions=predictions,pooled=summarize(predictions),
        new_folds=summarize([r for r in predictions if r['target_season']<2022]),
        overlapping_folds=summarize([r for r in predictions if r['target_season']>=2022])),cache

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});idx={p:i for i,p in enumerate(ids)}
    counts=np.random.default_rng(20260916).multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    numer={m:np.zeros((B,len(cache))) for m in MODELS};den=np.zeros((B,len(cache)))
    for fi,c in enumerate(cache):
        tr=counts[:,[idx[r['player_id']] for r in c['tr']]];te=counts[:,[idx[r['player_id']] for r in c['te']]]
        den[:,fi]=te.sum(axis=1)
        for b in range(B):
            for m,v in c['models'].items():
                if v['arrays'] is None:p=v['pred']
                else:
                    x,z=v['arrays'];p,_=prev.fit(x,c['y'],z,tr[b])
                numer[m][b,fi]=sum(te[b]*abs(p-c['yt']))
        print(f'bootstrap {fi+1}/{len(cache)}',flush=True)
    results={}
    for group,cols in [('all',list(range(len(cache)))),('new',[i for i,c in enumerate(cache) if c['te'][0]['target_season']<2022]),('overlap',[i for i,c in enumerate(cache) if c['te'][0]['target_season']>=2022])]:
        values={m:arr[:,cols].sum(axis=1)/den[:,cols].sum(axis=1) for m,arr in numer.items()}
        results[group]=dict(model_ci95={m:np.quantile(v,[.025,.975]).tolist() for m,v in values.items()},
            contrasts=[dict(a=a,b=b,ci95=np.quantile(values[a]-values[b],[.025,.975]).tolist()) for a,b in [('history_single','gs_single'),('simple_plus','gs_single')]])
    return dict(draws=B,unique_players=len(ids),groups=results)

def report(r):
    names={'carry':'직전 값 유지','gs_single':'직전 GS 보정','history_single':'다년 GS 보정','history_recent':'다년+직전 GS','simple':'기본 스탯','simple_plus':'기본 스탯+GS'}
    p=r['primary'];a=r['audit']
    lines=['# GS/40M 추가 과거 시즌 확장 검증','',
        '작성일: 2026-09-13. 기존 계수 학습 방식·모델 입력·출전량 기준을 유지한 사후 확장 검증.','',
        '## 데이터 수용과 정합성','',
        '2018 시즌 270경기, 2019 시즌 213경기를 새로 포함했다. 경기 수는 DB의 시즌별 expected_games와 실제 경기 목록 및 양 팀 기록 수를 대조했다. expected_games의 일치만으로 독립적인 완전성을 입증한 것은 아니다.',
        '2019~20시즌은 조기 종료됐다. [당시 시즌 종료 보도](https://www.yna.co.kr/view/AKR20200324081151007). 이번 213경기 수는 로컬 DB 집계다. 짧은 시즌의 미실시 경기를 보간하지 않았다.',
        f'새 자료의 선수 경기 {a["raw_rows_checked"]:,}행에서 GS 입력 12개 필드와 출전시간을 원자료와 대조했다. 원자료 객체 {a["raw_objects"]:,}개의 파일 해시를 검증했고 필드 불일치는 0건이다. 경기 점수와 팀 점수도 일치했다.',
        f'출전시간 0분인데 자유투 시도 1개가 있는 원자료 행은 {len(a["zero_time_events"])}건이었다. 이는 경기 중 선수 출전으로 누적되는 GS/40 분모에 포함하지 않고, 원자료 예외로 기록했다. 해당 행은 점수·필드 대조에서 제외하지 않았다.',
        '다만 원자료끼리의 일관성이 모든 기록의 정확성을 보장하지는 않는다. 선수·팀 합계 불일치를 아래에 보존하고 해당 경기 전체 제외 분석을 병행했다. 기존 기록은 수정하지 않았다.','',
        '| 연도 | 경기 | 선수 기록 행 | 출전 행 |','|---|---:|---:|---:|']
    for year,c in a['new_season_counts'].items():lines.append(f'| {year} | {c["games"]} | {c["player_rows"]} | {c["active_rows"]} |')
    lines+=['','| 연도 | 경기 | 팀 | 선수 분 합계 | 팀 분 | 선수 득점 | 팀 득점 |','|---|---|---|---:|---:|---:|---:|']
    for b in a['balance_issues']:lines.append(f'| {b["season"]} | {b["game_id"]} | {b["team_id"]} | {b["player_minutes"]:.3f} | {b["team_minutes"]:.3f} | {b["player_points"]} | {b["team_points"]} |')
    lines+=['','## 고정 모델과 평가 설계','',
        '직전 시즌 500분 이상이며 다음 시즌 실제 출전한 선수를 같은 표본으로 비교한다. GS는 시즌 합계/출전분의 40분 환산이며 음수를 유지한다. GS 단독 보정과 최근 최대 3년의 3·4·5 가중 합계/분 비율을 보정하는 모델을 주 비교로 고정했다.',
        '회귀 학습·표준화는 평가 연도보다 앞선 목표 시즌의 자료만 사용한다. 벌점 0.000001 등 기존 설정도 유지했다. 과거 시즌을 추가하면서 학습된 회귀계수는 새 과거 자료로 다시 추정되므로 이전 예측값 자체를 고정한 검증은 아니다.',
        '2019 목표 시즌 페어로 학습한 2020 평가부터 시작한다. 초기 다년 이력은 1~2개 시즌만 가능하다. 이번 연구는 시간순 구조를 지켰지만 이미 설계가 선택된 뒤 과거 자료를 추가한 것이며 독립적인 미래 검증은 아니다.','',
        '| 평가 | 학습 페어 | 평가 페어 | 단독 MAE | 다년 MAE |','|---|---:|---:|---:|---:|']
    for f in p['folds']:lines.append(f'| {f["year"]} | {f["train_n"]} | {f["test_n"]} | {f["metrics"]["gs_single"]["mae"]:.3f} | {f["metrics"]["history_single"]["mae"]:.3f} |')
    lines+=['','## 전체 결과','','| 후보 | MAE | RMSE | MAE 95% 구간 |','|---|---:|---:|---|']
    for m,v in p['pooled'].items():
        ci=r['bootstrap']['groups']['all']['model_ci95'][m];lines.append(f'| {names[m]} | {v["mae"]:.3f} | {v["rmse"]:.3f} | {ci[0]:.3f}~{ci[1]:.3f} |')
    lines+=['','## 새 평가 연도와 기존 평가 연도 구분','','앞 후보 MAE - 단독 GS MAE. 음수이면 개선이다.','',
        '| 범위 | 페어 | 단독 MAE | 다년 MAE | 차이 | 차이 95% 구간 |','|---|---:|---:|---:|---:|---|']
    for name,key,group in [('전체','pooled','all'),('새 2020~2021','new_folds','new'),('겹치는 2022~2025','overlapping_folds','overlap')]:
        v=p[key];ci=r['bootstrap']['groups'][group]['contrasts'][0]['ci95']
        lines.append(f'| {name} | {v["gs_single"]["n"]} | {v["gs_single"]["mae"]:.3f} | {v["history_single"]["mae"]:.3f} | {v["history_single"]["mae"]-v["gs_single"]["mae"]:+.3f} | {ci[0]:+.3f}~{ci[1]:+.3f} |')
    lines+=['','## 민감도와 이전 분석 재현','','| 조건 | 페어 | 단독 MAE | 다년 MAE | 차이 |','|---|---:|---:|---:|---:|']
    for name,v in [('합계 불일치 경기 제외',r['exclude_flagged']['pooled']),('2019 관측 완전 제외',r['exclude2019']['pooled'])]:
        lines.append(f'| {name} | {v["gs_single"]["n"]} | {v["gs_single"]["mae"]:.3f} | {v["history_single"]["mae"]:.3f} | {v["history_single"]["mae"]-v["gs_single"]["mae"]:+.3f} |')
    lines+=['',
        '2019 제외는 목표 2019와 직전 시즌 2019를 사용하는 목표 2020을 제외하고, 나머지 과거 이력에서도 2019 관측을 제거한 뒤 회귀를 다시 학습했다. 이 감도는 짧은 시즌의 영향을 살펴보는 것이며 서로 다른 표본의 MAE 크기를 직접 비교하지 않는다.',
        '동일한 현재 사본을 2020~2025로 제한하면 이전 주 분석의 단독·다년·복합 모델 MAE를 모두 재현했다. 확장 표본의 MAE를 이전 표본 MAE와 직접 비교해 개선율을 주장하지 않는다.',
        '선수 ID 단위로 2,000회 재표집하고 학습/평가에서 해당 선수의 모든 시즌에 같은 추출 횟수를 적용했다. 매번 회귀·표준화를 재학습했다. 원자료와 GS 가중치·과거 비율은 고정돼 있으며 새 시즌 충격·수집 버전 불확실성을 포괄하지 않는다.','',
        '## 연구 판단','']
    v=p['pooled'];ci=r['bootstrap']['groups']['all']['contrasts'][0]['ci95']
    lines.append(f'다년 GS - 단독 GS의 MAE 차이는 {v["history_single"]["mae"]-v["gs_single"]["mae"]:+.3f}, 구간은 {ci[0]:+.3f}~{ci[1]:+.3f}다. '+('전체 구간에서 개선 방향이지만 새 평가 연도만의 결과와 민감도를 함께 봐야 한다.' if ci[1]<0 else '확정적 개선을 주장할 근거는 부족하다.'))
    lines+=['',
        '과거 데이터 확장은 독립적인 미래 홀드아웃을 대신하지 않는다. 특히 2019 관측은 짧은 시즌이며, 2020 초반 평가에서는 선수 구성·표본 선택이 다른 영향을 줄 수 있다. 500분 경계가 시즌 길이에 따라 다른 비중을 의미한다는 제약도 있다.',
        '다년 GS는 생산성 예측 후보로 유지하되 독립 시즌에서 비교하고, 이후 저출전 선수의 측정 불확실성을 연구한다. GS를 전체 수비·오프볼·팀 승리 기여도를 모두 포괄한 지표로 해석하지 않는다. RCR 보정 연구를 재개하는 근거로 사용하지 않는다.']
    (OUT/'GS40M_과거시즌_확장검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    live=sqlite3.connect((ROOT/'kbl_analytics.db').as_uri()+'?mode=ro',uri=True);f=sqlite3.connect(DB);live.backup(f);f.close();live.close()
    protocol=dict(time=datetime.now(timezone.utc).isoformat(),years=list(range(2018,2026)),min_prior_minutes=500,
        models=MODELS,primary='history_single minus gs_single pooled MAE',new_test_years=[2020,2021],
        existing_test_years=[2022,2023,2024,2025],bootstrap=dict(draws=B,seed=20260916,refit=True,unit='player'),
        quality_rule='Exact GS raw-field checks required; team balance anomalies retained/flagged, all flagged games excluded in sensitivity. 2019 shorter season allowed only with expected actual schedule count; exclusion sensitivity mandatory.',
        no_new_parameter_tuning=True,hashes={str(p.relative_to(ROOT)):sha(p) for p in [DB,OLD,Path(__file__),Path(prev.__file__)]})
    dump('protocol.json',protocol)
    games,audit=load_and_audit();dump('data_audit.json',audit)
    ss=prev.seasons(games);rows,cohorts=make_pairs(ss);primary,cache=evaluate(rows)
    oldss={k:v for k,v in ss.items() if k[0]>=2020};oldrows,_=prev.pairs(oldss,500);repro,_=prev.evaluate(oldrows,targets=('gs',))
    expected=json.loads(OLD.read_text(encoding='utf-8'))['primary']['pooled']['gs']
    for name,v in expected.items():assert abs(repro['pooled']['gs'][name]['mae']-v['mae'])<1e-8
    print('Raw audit and prior six-model reproduction passed',flush=True)
    boot=bootstrap(rows,cache)
    bad={r['game_id'] for r in audit['balance_issues']}
    cleanrows,_=make_pairs(prev.seasons([r for r in games if r['game_id'] not in bad]));clean,_=evaluate(cleanrows)
    shortrows,_=make_pairs(ss,True);short,_=evaluate(shortrows)
    result=dict(protocol=protocol,audit=audit,cohorts=cohorts,rows=rows,primary=primary,bootstrap=boot,
        exclude_flagged=clean,exclude2019=short,checks=dict(old_results_reproduced=True,raw_audit_passed=True,
        snapshot_unchanged=sha(DB)==protocol['hashes'][str(DB.relative_to(ROOT))]))
    assert result['checks']['snapshot_unchanged']
    dump('results.json',result);report(result)
    dump('manifest.json',dict(created_at=datetime.now(timezone.utc).isoformat(),artifacts={
        name:sha(OUT/name) for name in ('protocol.json','data_audit.json','results.json','GS40M_과거시즌_확장검증.md')
    },source_hashes=protocol['hashes']))
    print(json.dumps(dict(pooled=primary['pooled'],bootstrap=boot),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
