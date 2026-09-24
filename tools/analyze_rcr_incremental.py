"""Chronological RCR incremental diagnostics with paired player bootstrap.
The upstream Marcel forecasts and RCR feature construction are frozen.
Only the error-diagnostic regression is refitted in bootstrap samples.
"""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import json, math, sqlite3, hashlib
import numpy as np
from analyze_rcr_ablation import weighted_auc_batch
import rcr_reference as ref
from validate_rcr_multiseason import build_history

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/rcr_incremental'
LIVE_DB=ROOT/'kbl_analytics.db'
DB=ROOT/'tmp/rcr_incremental_snapshot.db'
SOURCE=ROOT/'output/research_restart/rcr_ablation/results.json'
BASE=['prior_mpg','log_prior_gp','raw_mpg_sd','predicted_mpg','effective_seasons']
MODELS={'baseline':BASE,'plus_H':BASE+['H'],'plus_components':BASE+['rate_sd','mpg_sd','shift_abs']}
TARGETS=['MPG','PPG']
B=2000
SEED=20260914
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def fit_predict(x,y,z,w=None,alpha=1.0):
    if w is None: w=np.ones(len(y))
    mass=w.sum()
    if mass<=0: raise ValueError('empty training sample')
    mu=np.sum(x*w[:,None],axis=0)/mass
    sd=np.sqrt(np.sum((x-mu)**2*w[:,None],axis=0)/mass)
    sd=np.where(sd>1e-10,sd,1.)
    a=np.column_stack([np.ones(len(x)),(x-mu)/sd])
    b=np.column_stack([np.ones(len(z)),(z-mu)/sd])
    penalty=np.eye(a.shape[1])*alpha;penalty[0,0]=0.
    coef=np.linalg.solve(a.T@(a*w[:,None])+penalty,a.T@(y*w))
    raw=b@coef
    return np.maximum(0,raw),dict(intercept=float(coef[0]),standardized_coefficients=coef[1:].tolist(),
        training_mean=mu.tolist(),training_sd=sd.tolist(),negative_predictions_clipped=int((raw<0).sum()))

def auc(score,labels,w=None):
    if w is None:w=np.ones(len(score))
    return float(weighted_auc_batch(score,labels,np.asarray(w)[None,:])[0])

def summarize(y,pred,labels,weights=None):
    if weights is None:weights=np.ones(len(y))
    return dict(auc=auc(pred,labels,weights),risk_mae=float(np.average(abs(pred-y),weights=weights)),
        risk_rmse=float(np.sqrt(np.average((pred-y)**2,weights=weights))),
        risk_bias=float(np.average(pred-y,weights=weights)))

def top_group(y,p):
    k=math.ceil(.2*len(y))
    threshold=np.sort(p)[-k]
    hi=p>threshold;eq=p==threshold
    # Fractional membership gives an order-invariant mean for a boundary tie.
    weights=hi.astype(float)+eq*((k-hi.sum())/eq.sum())
    mae=float(np.sum(weights*y)/k)
    return dict(k=k,threshold=float(threshold),boundary_ties=int(eq.sum()),mean_actual_error=mae,
        overall_actual_error=float(y.mean()),lift=mae/float(y.mean()))

def assemble():
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    con=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
    season_end={r[0]:r[1] for r in con.execute('select season,max(game_date) from games group by season')}
    prior={(r['season'],r['player_id']):dict(r) for r in con.execute('SELECT season,player_id,count(*) gp,sum(minutes_played)/count(*) mpg FROM player_game_box_scores WHERE minutes_played>0 GROUP BY season,player_id')}
    # Reconcile relevant content instead of requiring the whole database hash
    # to match: unrelated seasons may have been added since the last study.
    for year in [2023,2024,2025]:
        histories=[ref.History(**h) for h in build_history(con,list(range(year-3,year))).values()]
        path=ROOT/'tmp/multiseason_rcr'/('backtest_2025_current.json' if year==2025 else f'backtest_{year}.json')
        forecasts={p['player_id']:p for p in json.loads(path.read_text(encoding='utf-8'))['players']}
        actual={r['player_id']:dict(r) for r in con.execute('SELECT player_id,count(*) gp,sum(minutes_played)/count(*) mpg,1.0*sum(points)/count(*) ppg FROM player_game_box_scores WHERE season=? AND minutes_played>0 GROUP BY player_id',(year,))}
        for r in source['rows']:
            if r['target_season']!=year:continue
            p=forecasts[r['player_id']]
            forecast=ref.Forecast(r['player_id'],year,f'{year}-10-01',r['predicted_mpg'],year-1,'marcel-kbl-v2.0-holdout',ref.parameters_hash(ref.Params()),tuple(range(year-3,year)))
            a=ref.assess(histories,forecast)
            for key in ['rate_sd_log','mpg_sd_log','absolute_log_mpg_shift']:
                assert abs(a['components'][key]-r['components'][key])<1e-12,'RCR feature changed'
            for key in ['effective_seasons','mpg_variance']:
                assert abs(a['history'][key]-r[key])<1e-12
            assert abs(a['score']-r['score'])<1e-12
            for key in ['ppg','mpg']:
                assert abs(actual[r['player_id']][key]-p['actual'][key])<1e-8
                assert abs(abs(actual[r['player_id']][key]-p['predictions']['marcel'][key])-r['absolute_'+key+'_error'])<1e-8
        print(f'Reconciled frozen {year} features and actual errors',flush=True)
    con.close()
    rows=[]
    for original in source['rows']:
        r=dict(original);t=r['target_season'];past=prior[(t-1,r['player_id'])]
        assert season_end[t-1]<f'{t}-10-01'
        r.update(prior_mpg=past['mpg'],prior_gp=past['gp'],log_prior_gp=math.log1p(past['gp']),
            raw_mpg_sd=math.sqrt(r['mpg_variance']),rate_sd=r['components']['rate_sd_log'],
            mpg_sd=r['components']['mpg_sd_log'],shift_abs=r['components']['absolute_log_mpg_shift'])
        assert abs(r['H']-r['rate_sd']-r['mpg_sd']-r['shift_abs'])<1e-12
        assert all(math.isfinite(r[f]) for f in MODELS['plus_components']+['H'])
        rows.append(r)
    assert len(rows)==337 and len({(r['target_season'],r['player_id']) for r in rows})==337
    return rows,season_end

def evaluate(rows,alpha=1.):
    folds=[]; predictions=[]; cache=[]
    for year in [2024,2025]:
        train=[r for r in rows if r['target_season']<year]
        test=[r for r in rows if r['target_season']==year]
        assert max(r['target_season'] for r in train)<year
        matrices={m:(np.array([[r[f] for f in features] for r in train]),
                    np.array([[r[f] for f in features] for r in test])) for m,features in MODELS.items()}
        fold=dict(year=year,train_seasons=sorted({r['target_season'] for r in train}),
            train_n=len(train),test_n=len(test),targets={})
        cc=dict(train=train,test=test,matrices=matrices,targets={})
        for target in TARGETS:
            key='absolute_'+target.lower()+'_error'
            y=np.array([r[key] for r in train]);yt=np.array([r[key] for r in test])
            cutoff=float(np.sort(yt)[-math.ceil(.2*len(yt))]);label=yt>=cutoff
            models={}; saved={}
            for name,(x,z) in matrices.items():
                p,fit=fit_predict(x,y,z,alpha=alpha)
                metrics=summarize(yt,p,label);metrics['top20']=top_group(yt,p)
                models[name]=dict(**metrics,fit=fit);saved[name]=p
            fold['targets'][target]=dict(error_threshold=cutoff,label_positive_n=int(label.sum()),models=models)
            cc['targets'][target]=dict(y=y,yt=yt,label=label)
            for i,r in enumerate(test):
                predictions.append(dict(player_id=r['player_id'],target_season=year,target=target,
                    actual_absolute_error=float(yt[i]),large_error=bool(label[i]),
                    predictions={m:float(p[i]) for m,p in saved.items()}))
        folds.append(fold);cache.append(cc)
    summary={}
    for target in TARGETS:
        summary[target]={}
        for model in MODELS:
            f=[z['targets'][target]['models'][model] for z in folds]
            summary[target][model]={key:float(np.mean([a[key] for a in f])) for key in ['auc','risk_mae','risk_rmse','risk_bias']}
    return dict(folds=folds,macro=summary,predictions=predictions),cache

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});lookup={p:i for i,p in enumerate(ids)}
    rng=np.random.default_rng(SEED)
    counts=rng.multinomial(len(ids),np.full(len(ids),1/len(ids)),size=B)
    samples=np.full((B,len(cache),len(TARGETS),len(MODELS),2),np.nan)
    for fi,c in enumerate(cache):
        train_indices=[lookup[r['player_id']] for r in c['train']]
        test_indices=[lookup[r['player_id']] for r in c['test']]
        for b in range(B):
            wt=counts[b,train_indices].astype(float);wv=counts[b,test_indices].astype(float)
            if wt.sum()==0 or wv.sum()==0:continue
            for ti,target in enumerate(TARGETS):
                t=c['targets'][target]
                if wv[t['label']].sum()==0 or wv[~t['label']].sum()==0:continue
                for mi,(name,(x,z)) in enumerate(c['matrices'].items()):
                    p,_=fit_predict(x,t['y'],z,wt)
                    samples[b,fi,ti,mi]=[auc(p,t['label'],wv),np.average(abs(p-t['yt']),weights=wv)]
            if b%500==0:print(f'bootstrap fold {fi+1}: {b}/{B}',flush=True)
    valid=np.isfinite(samples).all(axis=(1,2,3,4));samples=samples[valid]
    macro=samples.mean(axis=1);comparisons={}
    for ti,target in enumerate(TARGETS):
        comparisons[target]={}
        for mi,name in enumerate(MODELS):
            item=dict(auc_ci95=np.quantile(macro[:,ti,mi,0],[.025,.975]).tolist(),
                risk_mae_ci95=np.quantile(macro[:,ti,mi,1],[.025,.975]).tolist())
            if mi:
                diff=macro[:,ti,mi]-macro[:,ti,0]
                item.update(delta_auc_ci95=np.quantile(diff[:,0],[.025,.975]).tolist(),
                    delta_risk_mae_ci95=np.quantile(diff[:,1],[.025,.975]).tolist(),
                    fold_delta_auc_ci95=[np.quantile(samples[:,fi,ti,mi,0]-samples[:,fi,ti,0,0],[.025,.975]).tolist() for fi in range(len(cache))])
            comparisons[target][name]=item
    return dict(resamples=B,valid=int(valid.sum()),unique_resampled_players=len(ids),comparisons=comparisons)

def checks(cache):
    c=cache[0];x,z=c['matrices']['baseline'];y=c['targets']['MPG']['y']
    p,_=fit_predict(x,y,z)
    # Invariance to physical unit changes; train-only standardization.
    p2,_=fit_predict(x*7+11,y,z*7+11)
    assert np.allclose(p,p2,atol=1e-8)
    # Frequency weights must equal explicit duplication of training rows.
    w=np.arange(len(y))%3;idx=np.repeat(np.arange(len(y)),w)
    p3,_=fit_predict(x,y,z,w);p4,_=fit_predict(x[idx],y[idx],z)
    assert np.allclose(p3,p4,atol=1e-8)
    # Computing a forecast does not depend on other evaluation players.
    p5,_=fit_predict(x,y,z[:1])
    assert np.allclose(p[:1],p5,atol=1e-8)
    return dict(unit_invariance=True,bootstrap_weight_duplication=True,no_test_population_scaling=True)

def report(r):
    p=r['primary'];boot=r['bootstrap']['comparisons'];names={'baseline':'단순 기준','plus_H':'기준 + H','plus_components':'기준 + R/M/S'}
    lines=['# RCR 시간순 증분 검증과 연구 중단 판단','',
        '작성일: 2026-09-13. 주 평가 MPG 오차 진단, 보조 평가 PPG 오차 진단.','',
        '## 핵심 결과','']
    for t in TARGETS:
        b=p['macro'][t]['baseline'];a=p['macro'][t]['plus_components'];ci=boot[t]['plus_components']['delta_auc_ci95']
        lines.append(f'{t}: 단순 기준 AUROC {b["auc"]:.3f}, R/M/S 추가 {a["auc"]:.3f}. 차이 {a["auc"]-b["auc"]:+.3f}, 재학습 bootstrap 95% 구간 [{ci[0]:+.3f}, {ci[1]:+.3f}].')
    lines+=['',f'연구 결정: **{r["decision"]["label"]}**','',
        '## 무엇을 예측했는가','',
        '기존 Marcel의 실제 절대 예측오차 크기를 별도 회귀모델로 예측했다. 위험 점수가 클수록 큰 오차가 예상된다는 뜻이다. 이 모델은 선수의 MPG를 수정하지 않으며, 확률이나 예측구간도 출력하지 않는다.',
        '단순 기준 입력은 직전 시즌 MPG, log(1+직전 출전 경기 수), 원래 MPG 로그 SD, 기존 예측 MPG, 유효 시즌수다. H 추가 후보와 수축 생산성 SD(R)·수축 MPG SD(M)·예상 역할 변화 크기(S)를 따로 추가한 후보를 비교했다. 후자가 주 후보다.',
        '각 목표마다 절대오차를 선형 ridge 회귀로 학습했다. 학습 구간만으로 표준화하며 절편은 벌점에서 제외하고 음수 오차 예측은 0으로 제한했다. 주 벌점은 1로 고정했다. 계수는 양·음 모두 허용한다. 따라서 학습된 진단기이며 기존 RCR 공식을 수정한 것은 아니다.','',
        '## 시간 분리와 표본','',
        '2023 오차로 학습해 2024를 평가하고, 2023~2024 오차로 학습해 2025를 평가했다. 모델 선택을 위한 무작위 시즌 혼합은 하지 않았다. 이미 조사한 사후 정정 자료이므로 새로운 독립 홀드아웃은 아니다. 2025는 설계 노출 시즌이다.',
        f'전체 구성 자료는 337개 선수-시즌이다. 평가 대상은 224개 선수-시즌, 고유 선수 {len(set(z["player_id"] for z in p["predictions"]))}명이다. 337건 전체를 이번 평가 표본이라고 표현하지 않는다.',
        '직전 시즌 종료가 예측 기준일보다 앞서는지 검사했다. 원자료의 역사적 버전 문제는 해결되지 않았다. 이전 점수 산출이 가능한 선수 중 실제 출전한 집합에 한정되며 신인·미출전 선수까지 일반화할 수 없다.','',
        '| 평가 시즌 | 오차 학습 시즌 | 학습 표본 | 평가 표본 |','|---|---|---:|---:|']
    for f in p['folds']:lines.append(f'| {f["year"]} | {f["train_seasons"]} | {f["train_n"]} | {f["test_n"]} |')
    lines+=['','## 평가 기준','',
        '큰 오차 라벨은 각 평가 시즌의 실제 절대오차 상위 20%이며 동점은 모두 포함한다. 이 사후 라벨은 점수 평가에만 사용한다. 학습모델은 평가 시즌 라벨과 실제 오차를 보지 않는다.',
        '주 수치는 시즌별 AUROC의 동일 가중 평균이다. 보조 지표의 “오차크기 예측 MAE”는 실제 절대오차와 진단기의 예상 오차 사이 차이다. 원래 Marcel의 MPG/PPG 성능이 개선됐다는 의미가 아니다.',
        '위험 상위 20%의 실제 오차 평균과 전체 오차 대비 배수도 저장했다. 위험 경계에서 점수가 동점이면 포함 가중치를 균등 분할했다.','']
    for t in TARGETS:
        lines += [f'## {t} 결과','','| 후보 | 2024 AUROC | 2025 AUROC | 평균 AUROC | 오차크기 예측 MAE |','|---|---:|---:|---:|---:|']
        for name in MODELS:
            ff=[f['targets'][t]['models'][name] for f in p['folds']];m=p['macro'][t][name]
            lines.append(f'| {names[name]} | {ff[0]["auc"]:.3f} | {ff[1]["auc"]:.3f} | {m["auc"]:.3f} | {m["risk_mae"]:.3f} |')
        lines+=['','| 추가 후보 | AUROC 차이 | 95% 구간 | 오차크기 MAE 차이 | 95% 구간 |','|---|---:|---|---:|---|']
        for name in ['plus_H','plus_components']:
            m=p['macro'][t][name];b=p['macro'][t]['baseline'];c=boot[t][name]
            lines.append(f'| {names[name]} | {m["auc"]-b["auc"]:+.3f} | {c["delta_auc_ci95"][0]:+.3f}~{c["delta_auc_ci95"][1]:+.3f} | {m["risk_mae"]-b["risk_mae"]:+.3f} | {c["delta_risk_mae_ci95"][0]:+.3f}~{c["delta_risk_mae_ci95"][1]:+.3f} |')
    lines+=['','## 재표집과 민감도','',
        f'선수 ID를 {B:,}회 복원 추출했다. 같은 선수의 학습·평가 시즌 행에 동일한 추출 횟수를 적용하고 매번 진단 회귀의 표준화와 계수를 다시 학습했다. 유효 반복은 {r["bootstrap"]["valid"]:,}회다.',
        '기존 Marcel 예측과 RCR 특징·집단 사전분산은 고정했다. 구간은 진단기 재학습 불확실성을 포함하지만 원래 모델 재학습·공유 사전분산·새로운 시즌 충격의 불확실성을 모두 포함하는 것은 아니다. 시즌이 두 개뿐이라 시즌 단위 bootstrap으로 일반화 보장을 주장하지 않는다.',
        '2025 제외 민감도는 2024 결과 하나뿐이다. 벌점 10으로 반복한 결과도 보조 분석으로 저장했으며, 좋은 벌점을 사후 선택하지 않았다.',
        f'벌점 10에서 MPG AUROC 차이(R/M/S 추가 - 기준)는 {r["alpha10_sensitivity"]["macro"]["MPG"]["plus_components"]["auc"]-r["alpha10_sensitivity"]["macro"]["MPG"]["baseline"]["auc"]:+.3f}다.','',
        '## 종료 기준과 결정','',
        '계산 전에 MPG R/M/S 후보의 기준선 대비 평균 AUROC 개선 0.02 이상, 두 시즌 모두 양의 개선, 개선 구간 하한 0 초과, 각 시즌 오차크기 예측 MAE의 상대 악화 5% 이내를 다음 연구 계속 조건으로 고정했다. 0.02와 5%는 이번 연구를 위한 실무 기준이며 학문적으로 보편적인 경계가 아니다.',
        '조건별 결과: '+ ' / '.join(label+(': 충족' if r['decision']['gates'][key] else ': 미충족') for key,label in [('delta_at_least_002','평균 AUROC +0.02'),('improved_both_folds','두 시즌 개선'),('ci_lower_positive','개선 구간 하한 > 0'),('no_fold_risk_mae_worsening_over_5pct','시즌별 MAE 악화 5% 이내')]),
        r['decision']['explanation'],
        '추가 후보 중 우연히 좋아 보이는 값을 새 RCR로 선택하지 않는다. 이번 결과는 RCR의 영구적인 무가치나 모든 다른 진단모델의 실패를 입증하지 않는다.','',
        '## 이후 연구의 중심','',
        'Game Score/40 생산성 연구로 중심을 옮긴다. 다음 시즌 자신의 지수를 예측하는 결과를 선수의 종합 기여도와 혼동하지 않고, Game Score/40 단독 보정 기준과 다년 생산성 기준을 먼저 비교한다. 기존 PPG/MPG 예측에도 추가 정보가 있는지 별도 목표로 검증하고, 새 시즌용 입력·예측 버전을 보존한다.',
        '새로운 역할 정보(이적·부상·감독 교체 등)의 예측 시점 자료나 독립 시즌이 확보되면 위험 진단 연구를 재개할 수 있다.']
    (OUT/'RCR_시간순_증분검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    # SQLite backup provides a consistent snapshot even if other research adds
    # records concurrently. The live database is opened read-only.
    live=sqlite3.connect(LIVE_DB.as_uri()+'?mode=ro',uri=True)
    frozen=sqlite3.connect(DB)
    live.backup(frozen);frozen.close();live.close()
    before=sha(DB)
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),primary_target='MPG absolute Marcel error',
        primary_candidate='plus_components',models=MODELS,training_target='untransformed absolute forecast error',
        fitting='train-only standardized ridge, alpha=1 sum-squared-error penalty; intercept unpenalized; negative predictions clipped to zero',
        folds=[dict(train=[2023],test=2024),dict(train=[2023,2024],test=2025)],
        practical_gates=dict(delta_macro_auc_at_least=.02,delta_auc_each_fold_positive=True,
            delta_auc_bootstrap_ci_lower_positive=True,max_fold_relative_risk_mae_worsening=.05),
        no_tuning=True,sensitivity='alpha=10 fixed, 2024 alone; never choose best after results',
        bootstrap=dict(draws=B,seed=SEED,unit='player, shared multiplicity across train/test',refit='diagnostic regression and standardization only'),
        preexisting_exposure='Previous aggregate results inspected; this is a frozen exploratory protocol, not an independent preregistered confirmation.',
        input_hashes={str(p.relative_to(ROOT)):sha(p) for p in [DB,SOURCE,Path(__file__),ROOT/'tools/analyze_rcr_ablation.py',ROOT/'tools/rcr_reference.py',ROOT/'tools/validate_rcr_multiseason.py']},
        snapshot_method='SQLite read-only live connection backup; relevant RCR components and actual errors reconciled for all 337 rows')
    for year in [2023,2024,2025]:
        path=ROOT/'tmp/multiseason_rcr'/('backtest_2025_current.json' if year==2025 else f'backtest_{year}.json')
        protocol['input_hashes'][str(path.relative_to(ROOT))]=sha(path)
    dump(OUT/'protocol.json',protocol)
    rows,season_end=assemble()
    primary,cache=evaluate(rows)
    check=checks(cache)
    boot=bootstrap(rows,cache)
    sensitivity,_=evaluate(rows,alpha=10.)
    b=primary['macro']['MPG']['baseline'];c=primary['macro']['MPG']['plus_components']
    gates=dict(delta_at_least_002=c['auc']-b['auc']>=.02,
        improved_both_folds=all(f['targets']['MPG']['models']['plus_components']['auc']>f['targets']['MPG']['models']['baseline']['auc'] for f in primary['folds']),
        ci_lower_positive=boot['comparisons']['MPG']['plus_components']['delta_auc_ci95'][0]>0,
        no_fold_risk_mae_worsening_over_5pct=all(f['targets']['MPG']['models']['plus_components']['risk_mae']<=1.05*f['targets']['MPG']['models']['baseline']['risk_mae'] for f in primary['folds']))
    passed=all(gates.values())
    decision=dict(gates=gates,passed=passed,label='추가 독립 검증으로 진행' if passed else '현재 RCR 설계의 보정 연구 보류',
        explanation='조건 충족은 연구 계속 근거이며 운영 승격은 아니다.' if passed else '정한 조건을 충족하지 못했다. 현재 자료에서 가중치·k·군집을 더 조정하는 연구를 보류하고 생산성 지수의 유용성 검증에 집중한다.')
    assert before==sha(DB)
    result=dict(protocol=protocol,source_rows=rows,season_end=season_end,primary=primary,bootstrap=boot,
        alpha10_sensitivity=sensitivity,checks=dict(**check,db_unchanged=True,feature_rows=len(rows),
            rcr_components_and_actual_errors_reconciled=True,prior_season_ends_before_cutoff=True),
        decision=decision)
    dump(OUT/'results.json',result);report(result)
    print(json.dumps(dict(macro=primary['macro'],bootstrap=boot,decision=decision),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
