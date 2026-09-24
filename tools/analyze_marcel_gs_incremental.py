"""Frozen chronological incremental GS experiment on current Go Marcel forecasts.

Run after rebuilding tmp/marcel_gs_research.exe and freezing input_manifest.
Production DB is read only; Go CLI migrations run on a dedicated copy.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import sqlite3
import subprocess
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/research_restart/marcel_gs_incremental'
TMP = ROOT / 'tmp/marcel_gs_incremental'
DB = TMP / 'snapshot.db'
MODELS = ['marcel', 'basic_correction', 'plus_gs']
TARGETS = ['ppg', 'mpg']
BASE = ['forecast', 'prior_target', 'log_gp', 'history_pts40']
B = 2000
SEED = 20260917


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2,
                                      allow_nan=False), encoding='utf-8')


def verify_inputs():
    manifest = json.loads((OUT / 'input_manifest.json').read_text(encoding='utf-8'))
    assert sha(ROOT / 'kbl_analytics.db') == manifest['live_db_sha256']
    for name, digest in manifest['inputs'].items():
        assert sha(ROOT / name) == digest, name
    return manifest


def forecasts():
    reports = {}
    for year in range(2021, 2026):
        path = OUT / f'backtest_{year}.json'
        subprocess.run([str(ROOT / 'tmp/marcel_gs_research.exe'), 'backtest',
                        '-db', str(DB), '-season', str(year), '-offline',
                        '-output', str(path)], cwd=ROOT, check=True)
        reports[year] = json.loads(path.read_text(encoding='utf-8'))
    assert len({r['params_sha256'] for r in reports.values()}) == 1
    return reports


def assemble(reports):
    con = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    sql = '''SELECT season,player_id,count(*) gp,sum(minutes_played) minutes,
      sum(points) points,max(game_date) last_date,
      sum(points+.4*fgm-.7*fga-.4*(fta-ftm)+.7*orb+.3*drb+stl+.7*ast+.7*blk-.4*pf-tov) gs
      FROM player_game_box_scores WHERE minutes_played>0 GROUP BY season,player_id'''
    seasons = {(r['season'], r['player_id']): dict(r) for r in con.execute(sql)}
    inventory = [dict(r) for r in con.execute('SELECT * FROM seasons ORDER BY season')]
    con.close()
    rows, cohorts = [], []
    for year, report in reports.items():
        assert report['training_seasons'] == list(range(year-3, year))
        cohort = dict(year=year, all_history_candidates=len(report['players']),
                      prior_gap=0, eligible=0, observed=0, absent=0,
                      unseen_active=report['unseen_players_excluded'])
        cutoff = report['forecast_cutoff'][:10]
        for p in report['players']:
            pid = p['player_id']
            prev = seasons.get((year-1, pid))
            if prev is None:
                cohort['prior_gap'] += 1
                continue
            history = [(y, seasons[y, pid]) for y in range(year-3, year) if (y, pid) in seasons]
            assert all(h['last_date'] < cutoff for _, h in history)
            wm = math.fsum((y-year+6)*h['minutes'] for y, h in history)
            gs = 40*math.fsum((y-year+6)*h['gs'] for y, h in history)/wm
            pts = 40*math.fsum((y-year+6)*h['points'] for y, h in history)/wm
            actual = seasons.get((year, pid))
            assert (actual is None) == (p['actual']['gp'] == 0)
            if actual:
                assert actual['gp'] == p['actual']['gp']
                for target, num in [('ppg','points'),('mpg','minutes')]:
                    assert abs(actual[num]/actual['gp']-p['actual'][target]) < 1e-8
            cohort['eligible'] += 1
            cohort['observed' if actual else 'absent'] += 1
            rows.append(dict(player_id=pid, name=p['name'], season=year, cutoff=cutoff,
                             max_feature_date=max(h['last_date'] for _,h in history),
                             prior_minutes=prev['minutes'], prior_gp=prev['gp'],
                             log_gp=math.log1p(prev['gp']),
                             prior_ppg=prev['points']/prev['gp'],
                             prior_mpg=prev['minutes']/prev['gp'],
                             history_gs=gs, history_pts40=pts,
                             forecast={t:p['predictions']['marcel'][t] for t in TARGETS},
                             actual={t:p['actual'][t] for t in TARGETS} if actual else None))
        assert cohort['eligible'] == cohort['observed']+cohort['absent']
        cohorts.append(cohort)
    assert len({(r['season'],r['player_id']) for r in rows}) == len(rows)
    return rows, cohorts, inventory


def matrix(rows, target, gs):
    return np.array([[r['forecast'][target], r['prior_'+target], r['log_gp'],
                      r['history_pts40']] + ([r['history_gs']] if gs else []) for r in rows])


def fit(x, residual, z, weights=None):
    w = np.ones(len(x)) if weights is None else weights
    assert w.sum()>0
    mu = np.average(x, axis=0, weights=w)
    sd = np.sqrt(np.average((x-mu)**2, axis=0, weights=w))
    sd = np.where(sd>1e-9, sd, 1.)
    a = np.column_stack([np.ones(len(x)), (x-mu)/sd])
    b = np.column_stack([np.ones(len(z)), (z-mu)/sd])
    penalty = np.eye(a.shape[1])*10.; penalty[0,0]=0.
    beta = np.linalg.solve(a.T@(a*w[:,None])+penalty, a.T@(residual*w))
    return b@beta, dict(mean=mu.tolist(), sd=sd.tolist(), beta=beta.tolist())


def metrics(actual, prediction, weights=None):
    e=np.asarray(prediction)-actual
    return dict(n=len(e),mae=float(np.average(abs(e),weights=weights)),
                rmse=float(np.sqrt(np.average(e*e,weights=weights))),
                bias=float(np.average(e,weights=weights)))


def summarize(records):
    out={}
    for t in TARGETS:
        rs=[r for r in records if r['target']==t and r['actual'] is not None]
        out[t]={m:metrics(np.array([r['actual'] for r in rs]),
                          [r['predictions'][m] for r in rs]) for m in MODELS} if rs else {}
    return out


def evaluate(rows):
    records,folds,cache=[],[],[]
    for year in [2023,2024,2025]:
        train=[r for r in rows if r['season']<year and r['actual'] is not None]
        test=[r for r in rows if r['season']==year]
        assert len({r['season'] for r in train})>=2
        seen={r['player_id'] for r in train}
        fold=dict(year=year,train_seasons=sorted({r['season'] for r in train}),
                  train_n=len(train),test_n=len(test),fits={})
        cc=dict(train=train,test=test,targets={})
        for t in TARGETS:
            residual=np.array([r['actual'][t]-r['forecast'][t] for r in train])
            raw=np.array([r['forecast'][t] for r in test])
            predictions={'marcel':raw}; fits={}; arrays={}
            for m in MODELS[1:]:
                x=matrix(train,t,m=='plus_gs');z=matrix(test,t,m=='plus_gs')
                correction,info=fit(x,residual,z)
                predictions[m]=np.maximum(0,raw+correction)
                fits[m]=dict(features=BASE+(['history_gs'] if m=='plus_gs' else []),**info)
                arrays[m]=(x,z)
            fold['fits'][t]=fits
            cc['targets'][t]=dict(residual=residual,raw=raw,arrays=arrays)
            for i,r in enumerate(test):
                records.append(dict(player_id=r['player_id'],name=r['name'],season=year,target=t,
                                    prior_minutes=r['prior_minutes'],seen_in_correction_training=r['player_id'] in seen,
                                    actual=r['actual'][t] if r['actual'] else None,
                                    predictions={m:float(p[i]) for m,p in predictions.items()}))
        fold['metrics']=summarize([r for r in records if r['season']==year])
        folds.append(fold);cache.append(cc)
    return dict(predictions=records,folds=folds,pooled=summarize(records)),cache


def bootstrap(rows, cache):
    ids=sorted({r['player_id'] for r in rows});lookup={v:i for i,v in enumerate(ids)}
    rng=np.random.default_rng(SEED)
    counts=rng.multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    sums=np.zeros((B,2,3));mass=np.zeros(B)
    for cc in cache:
        tr=cc['train'];te=cc['test']
        wt=counts[:,[lookup[r['player_id']] for r in tr]]
        mask=np.array([r['actual'] is not None for r in te])
        we=counts[:,[lookup[r['player_id']] for r in te]][:,mask]
        mass+=we.sum(axis=1)
        for ti,t in enumerate(TARGETS):
            a=cc['targets'][t];actual=np.array([r['actual'][t] for r in te if r['actual']])
            sums[:,ti,0]+=(we*abs(a['raw'][mask]-actual)).sum(axis=1)
            for mi,m in enumerate(MODELS[1:],1):
                x,z=a['arrays'][m]
                for b in range(B):
                    correction,_=fit(x,a['residual'],z,wt[b])
                    p=np.maximum(0,a['raw']+correction)[mask]
                    sums[b,ti,mi]+=np.sum(we[b]*abs(p-actual))
        print('Bootstrap fold',te[0]['season'],flush=True)
    assert np.all(mass>0)
    maes=sums/mass[:,None,None]
    contrasts={}
    for ti,t in enumerate(TARGETS):
        contrasts[t]={}
        for a,b in [('plus_gs','basic_correction'),('plus_gs','marcel'),('basic_correction','marcel')]:
            delta=maes[:,ti,MODELS.index(a)]-maes[:,ti,MODELS.index(b)]
            contrasts[t][a+' minus '+b]=dict(ci95=np.quantile(delta,[.025,.975]).tolist())
    return dict(draws=B,seed=SEED,unit='player with correction refit; upstream Marcel fixed',contrasts=contrasts)


def opportunity_diagnostic(rows):
    """Post-result descriptive oracle decomposition; never a forecast candidate."""
    selected=[r for r in rows if r['season']>=2023 and r['actual'] is not None]
    eligible=[r for r in selected if r['forecast']['mpg']>0 and r['actual']['mpg']>0]
    out=[]
    for r in eligible:
        ph=r['forecast']['ppg'];mh=r['forecast']['mpg']
        p=r['actual']['ppg'];m=r['actual']['mpg']
        rh=ph/mh;rate=p/m
        minute_error=(mh-m)*(rh+rate)/2
        rate_error=(rh-rate)*(mh+m)/2
        assert abs(minute_error+rate_error-(ph-p))<1e-8
        out.append(dict(player_id=r['player_id'],season=r['season'],actual=p,
                        raw=ph,oracle_minutes=m*rh,oracle_rate=mh*rate,
                        symmetric_minute_error=minute_error,symmetric_rate_error=rate_error))
    def summary(rs):
        return {key:metrics(np.array([r['actual'] for r in rs]),[r[key] for r in rs])
                for key in ['raw','oracle_minutes','oracle_rate']}
    return dict(status='post-hoc descriptive diagnostic designed after primary results',
                evaluated=len(out),undefined_rate_excluded=len(selected)-len(out),
                implied_rate='rounded Marcel PPG / rounded Marcel MPG, not an independently saved rate',
                pooled=summary(out),by_season={str(y):summary([r for r in out if r['season']==y]) for y in [2023,2024,2025]},
                rows=out,limitation='Uses actual future minutes/rate. Not achievable forecast accuracy, causal attribution or additive MAE shares.')


def report(result):
    p=result['evaluation']['pooled'];folds=result['evaluation']['folds'];boot=result['bootstrap']['contrasts']
    labels={'marcel':'운영 Marcel','basic_correction':'기본 정보 보정','plus_gs':'기본 보정 + 다년 GS'}
    lines=['# 다년 GS/40은 운영 Marcel의 다음 시즌 예측을 개선하는가?','',
           '2026-09-17. 현재 소스에서 새로 생성한 운영 Marcel 예측을 기준으로 한 탐색적 사후 연구. 시즌 표기는 시작 연도다.','',
           '## 핵심 판단','',
           'PPG 연구 계속 조건: **'+('충족 — 독립 검증 후보로 유지' if result['decision']['continue_research'] else '미충족 — 자동 보정 채택 보류')+'**. 운영 예측은 변경하지 않았다.','',
           '모델을 다시 보정하는 효과와 GS의 추가 효과를 구분했다. 기본 보정은 Marcel 예측·직전 성적·직전 출전 경기 수·다년 득점/40으로 실제−예측 잔차를 학습한다. 추가 모델은 다년 GS/40 하나만 더한다. 미래 GS를 예측하거나 사용하는 모델이 아니다.','',
           '## 동일 표본 성능','',
           '| 목표 | 모델 | 선수·시즌 | MAE | RMSE | 편향(예측−실제) |','|---|---|---:|---:|---:|---:|']
    for t in TARGETS:
        for m in MODELS:
            a=p[t][m];lines.append(f"| {t.upper()} | {labels[m]} | {a['n']} | {a['mae']:.4f} | {a['rmse']:.4f} | {a['bias']:+.4f} |")
    lines+=['','MAE·RMSE는 낮을수록 좋다. PPG는 점, MPG는 분 단위다.','',
            '| 목표 | 비교 | MAE 차이 | 선수 재학습 95% 구간 |','|---|---|---:|---|']
    for t in TARGETS:
        for a,b in [('plus_gs','basic_correction'),('plus_gs','marcel'),('basic_correction','marcel')]:
            ci=boot[t][a+' minus '+b]['ci95'];delta=p[t][a]['mae']-p[t][b]['mae']
            lines.append(f"| {t.upper()} | {labels[a]} − {labels[b]} | {delta:+.4f} | {ci[0]:+.4f} ~ {ci[1]:+.4f} |")
    lines+=['','음수이면 앞 모델 개선이다. 구간에 0이 포함되면 개선을 확정하지 않으며 동등성의 증거도 아니다.','',
            '## 시즌별 평가','', '| 시즌 | 학습 목표 시즌 | 학습 수 | PPG 원본/기본/+GS MAE | MPG 원본/기본/+GS MAE |','|---|---|---:|---|---|']
    for f in folds:
        cells=[' / '.join(f"{f['metrics'][t][m]['mae']:.3f}" for m in MODELS) for t in TARGETS]
        lines.append(f"| {f['year']} | {f['train_seasons']} | {f['train_n']} | {cells[0]} | {cells[1]} |")
    lines+=['','## 선정과 제외','', '| 시즌 | 과거 후보 | 직전 공백 제외 | 직전 출전 대상 | 다음 시즌 출전 | 미출전 | 신규 출전(별도) |','|---|---:|---:|---:|---:|---:|---:|']
    for c in result['cohorts']:
        lines.append('| '+' | '.join(str(c[k]) for k in ['year','all_history_candidates','prior_gap','eligible','observed','absent','unseen_active'])+' |')
    lines+=['','미출전 선수도 예측을 저장했지만 PPG·MPG 오차에는 포함하지 않았다. 신인·이탈·직전 공백 복귀의 예측력은 검증하지 않았다.','',
            '## 고정 예측의 부분집합 진단','', '| 집단 | 평가 수 | PPG 원본/기본/+GS | MPG 원본/기본/+GS |','|---|---:|---|---|']
    for name,s in result['subsets'].items():
        if not s['ppg']:continue
        cells=[' / '.join(f"{s[t][m]['mae']:.3f}" for m in MODELS) for t in TARGETS]
        lines.append(f"| {name} | {s['ppg']['marcel']['n']} | {cells[0]} | {cells[1]} |")
    lines+=['','이는 동일 예측을 나눈 기술 통계다. 집단별 재학습·모델 선택·독립 유의성 검정을 하지 않았다.','',
            '## 사전에 고정한 계속 조건','']
    for k,v in result['decision']['conditions'].items():lines.append(f'- {k}: {v}')
    lines+=['','2%·5%는 이번 연구의 실무 경계다. 조건 충족도 운영 승격이나 미래 성능 보장은 아니다.','',
            '## 검증 범위와 한계','',
            '- 2021~2025 운영 백테스트는 같은 소스·파라미터·DB 사본에서 새로 실행했다. 선수 실제값은 DB 집계와 대조했다.',
            '- 2023~2025 평가에서 보정 학습·표준화는 이전 목표 시즌만 사용한다. 2,000회 선수 단위 재표집에서 보정 회귀를 재학습했다.',
            '- 원본 DB·운영 소스·매개변수의 해시를 전후 비교했다. 결과에는 입력 특징, 전체 예측, 계수와 표준화 값, 표본 흐름을 저장했다.',
            '- 자료는 사후 정정 스냅샷이다. 현재 운영 모델 설정도 이전 성능 연구에 노출됐을 수 있다. 2025는 신규 홀드아웃이 아니다.',
            '- 구간은 운영 Marcel 자체 재학습·팀 및 시즌 공통 충격·원자료 버전 불확실성을 포함하지 않는다. 평가 시즌은 세 개뿐이다.',
            '- 2019 단축 시즌과 기존 원자료 품질 이슈를 포함한 현재 스냅샷의 결과다. 이번에 전체 원자료를 재감사하거나 문제 경기를 제거해 운영 모델 전체를 다시 비교하지 않았다.',
            '- 40M-Load 과거 문서는 개정 이력으로 보존한다. 이번 연구는 그 정의를 바꾸지 않는다.','',
            '## 결과 확인 후 추가한 출전량·생산성 진단','',
            '아래는 주 결과를 확인한 뒤 설계한 사후 진단이며 사전 계획된 후보 비교에 포함하지 않는다. 예측 PPG÷예측 MPG를 내재 분당 득점으로 두고, 출전시간 또는 분당 득점 중 하나만 실제 미래값으로 바꾸었다. 실제 미래값을 사용하므로 달성 가능한 예측 성능·인과효과·검증된 새 모델을 뜻하지 않는다.','',
            '| 사후 대입 조건 | PPG MAE |','|---|---:|']
    diag=result['opportunity_diagnostic']
    for key,label in [('raw','Marcel 원본'),('oracle_minutes','실제 MPG 대입 + 기존 내재 분당 득점'),('oracle_rate','기존 예측 MPG + 실제 분당 득점')]:
        lines.append(f"| {label} | {diag['pooled'][key]['mae']:.4f} |")
    lines += ['',f"대상 {diag['evaluated']}개 선수·시즌, 분당 값 정의 불가 제외 {diag['undefined_rate_excluded']}개. 반올림된 운영 출력에서 내재 분당 득점을 계산했다. 출전량과 생산성 오차는 서로 상쇄될 수 있어 MAE 차이를 기여율로 더하거나 인과적 비중으로 해석하지 않는다.",'',
              '## 연구 결정과 다음 우선순위','',
              '현재 조건에서는 다년 GS를 운영 PPG/MPG 자동 보정에 추가하지 않는다. 기본 재보정 자체의 차이 구간도 0을 포함하므로 기본 보정 모델도 운영에 반영하지 않는다. GS는 생산성 설명용으로 유지한다. 다른 GS 설계의 영구적 무가치를 입증한 결과는 아니다.','',
              '다음 후보는 예측 시점의 역할·로스터·출전 가용성 정보다. 먼저 출전 여부와 GP, 출전 시 MPG를 분리해 평가하고, 팀 전체 출전시간 제약 및 이탈 선수의 대체 출전시간을 반영하는 연구를 설계한다. 현재 자료에서 미출전자가 빠진 PPG 성능만으로 전체 선수나 팀 성능을 주장하지 않는다. 팀 승수 개선은 별도의 팀 기준선 비교가 필요하다.','',
              '기존 보고서의 2025 복귀 출전 146명과 이번 131명은 직전 시즌 출전 조건이 달라 직접 MAE 개선율을 계산할 수 없다. 이번 세 후보는 모두 같은 표본에서 비교했다.','',
              '검증 도구는 원자료에서 GS 특징을 다시 합산하고, 정규방정식과 다른 방식인 확장 최소제곱으로 보정 회귀를 재계산한다. 결과는 verification.json에 저장한다.','',
              '재현: tools/analyze_marcel_gs_incremental.py. 계획: protocol.md. 결과: results.json. 입력 동결: input_manifest.json.']
    (OUT/'Marcel_GS_증분연구_결과.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    verify_inputs()
    reports=forecasts();rows,cohorts,inventory=assemble(reports)
    evaluation,cache=evaluate(rows)
    print('Chronological evaluation complete; bootstrapping',flush=True)
    boot=bootstrap(rows,cache)
    rec=evaluation['predictions']
    subsets={name:summarize([r for r in rec if fn(r)]) for name,fn in {
        '2025 제외':lambda r:r['season']!=2025,
        '직전 100분 미만':lambda r:r['prior_minutes']<100,
        '직전 100분 이상':lambda r:r['prior_minutes']>=100,
        '보정 학습에 등장한 선수':lambda r:r['seen_in_correction_training'],
        '보정 학습에 없던 선수':lambda r:not r['seen_in_correction_training']}.items()}
    p=evaluation['pooled']['ppg'];conditions={}
    for m in MODELS[:2]:
        conditions[m+' 대비 MAE 2% 개선']=p['plus_gs']['mae']<=.98*p[m]['mae']
        conditions[m+' 대비 차이 구간 상한 <0']=boot['contrasts']['ppg']['plus_gs minus '+m]['ci95'][1]<0
        conditions[m+' 대비 2/3시즌 개선']=sum(f['metrics']['ppg']['plus_gs']['mae']<f['metrics']['ppg'][m]['mae'] for f in evaluation['folds'])>=2
        conditions[m+' 대비 RMSE 악화 5% 이내']=p['plus_gs']['rmse']<=1.05*p[m]['rmse']
    result=dict(created_at=datetime.now(timezone.utc).isoformat(),rows=rows,cohorts=cohorts,inventory=inventory,
                evaluation=evaluation,bootstrap=boot,subsets=subsets,
                decision=dict(continue_research=all(conditions.values()),conditions=conditions),
                opportunity_diagnostic=opportunity_diagnostic(rows),
                macro_mae={t:{m:float(np.mean([f['metrics'][t][m]['mae'] for f in evaluation['folds']])) for m in MODELS} for t in TARGETS})
    verify_inputs();save('results.json',result);report(result)
    save('manifest.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),
                             original_inputs_unchanged=True,snapshot_after_cli_sha256=sha(DB),
                             executable_sha256=sha(ROOT/'tmp/marcel_gs_research.exe'),
                             script_sha256=sha(Path(__file__)),
                             artifacts={p.name:sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='manifest.json'}))
    print(json.dumps(dict(pooled=evaluation['pooled'],decision=result['decision']),ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
