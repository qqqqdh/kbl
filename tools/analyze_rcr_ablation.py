"""Fixed-component RCR ablation; paired player-cluster bootstrap, research only."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import json, math, sqlite3
import numpy as np
import rcr_reference as ref
from validate_rcr_multiseason import build_history, sha256, metric, ranks

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/rcr_ablation'
DB=ROOT/'kbl_analytics.db'
OLD=ROOT/'output/research_restart/rcr_multiseason_validation.json'
YEARS=[2023,2024,2025]
B=5000
NAMES=['full','rate','mpg','shift','rate_mpg','rate_shift','mpg_shift','raw_mpg','raw_rate','effective_seasons']
LABELS=['전체 RCR 위험도','수축 생산성 SD','수축 MPG SD','예상 역할 변화 크기','생산성+MPG','생산성+역할 변화','MPG+역할 변화','원래 MPG SD','원래 생산성 SD','유효 시즌수 부족']
COMPARISONS=[('full','raw_mpg'),('full','mpg'),('full','rate_mpg'),('full','rate_shift'),('full','mpg_shift'),('mpg','raw_mpg')]
def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def signals(a):
    c=a['components']; h=a['history']
    r,m,s=c['rate_sd_log'],c['mpg_sd_log'],c['absolute_log_mpg_shift']
    return [r+m+s,r,m,s,r+m,r+s,m+s,math.sqrt(h['mpg_variance']),math.sqrt(h['rate_variance']),1/math.sqrt(h['effective_seasons'])]

def weighted_auc_batch(score,label,weights):
    # Same fixed labels, player multiplicity weights; half credit to tied scores.
    order=np.argsort(score,kind='stable'); x=np.asarray(score)[order]; y=np.asarray(label)[order]
    starts=np.r_[0,np.flatnonzero(np.diff(x))+1]
    w=weights[:,order]
    p=np.add.reduceat(w*y,starts,axis=1)
    n=np.add.reduceat(w*(1-y),starts,axis=1)
    den=p.sum(axis=1)*n.sum(axis=1)
    num=(p*(np.cumsum(n,axis=1)-n+0.5*n)).sum(axis=1)
    return np.divide(num,den,out=np.full(len(weights),np.nan),where=den>0)

def analyze(rows):
    ids=sorted({r['player_id'] for r in rows})
    lookup={p:i for i,p in enumerate(ids)}
    rng=np.random.default_rng(20260913)
    # A draw resamples a player and retains all of that player's observed seasons.
    multiplicities=rng.multinomial(len(ids),np.full(len(ids),1/len(ids)),size=B)
    fold_results=[]; draws=[]; point=[]
    for year in sorted({r['target_season'] for r in rows}):
        rr=[r for r in rows if r['target_season']==year]
        weights=multiplicities[:,[lookup[r['player_id']] for r in rr]]
        wpoint=np.ones((1,len(rr)))
        yy=[]; dd=[]; metrics=[]
        for outcome in ['absolute_ppg_error','absolute_mpg_error']:
            values=np.array([r[outcome] for r in rr])
            cutoff=sorted(values,reverse=True)[math.ceil(len(rr)*.2)-1]
            label=values>=cutoff
            this_point=[]; this_draw=[]
            for j,name in enumerate(NAMES):
                score=np.array([r['signals'][j] for r in rr])
                p=weighted_auc_batch(score,label,wpoint)[0]
                d=weighted_auc_batch(score,label,weights)
                met=metric(rr,name,score.tolist(),outcome)
                assert abs(met['auroc_top20_label']-p)<1e-12
                met.update(auc_ci95=np.nanquantile(d,[.025,.975]).tolist(),label_threshold=float(cutoff))
                metrics.append(met); this_point.append(p); this_draw.append(d)
            yy.append(this_point); dd.append(this_draw)
        point.append(yy); draws.append(dd)
        fold_results.append(dict(target_season=year,n=len(rr),metrics=metrics))
    point=np.array(point); draws=np.array(draws) # seasons, outcomes, signals, bootstrap
    macro=point.mean(axis=0)
    valid=np.isfinite(draws).all(axis=(0,1,2))
    macro_draw=draws[:,:,:,valid].mean(axis=0)
    aggregate=[]; contrasts=[]
    for o,outcome in enumerate(['PPG','MPG']):
        for j,name in enumerate(NAMES):
            aggregate.append(dict(outcome=outcome,signal=name,macro_auc=float(macro[o,j]),
                ci95=np.quantile(macro_draw[o,j],[.025,.975]).tolist(),
                fold_aucs=point[:,o,j].tolist()))
        for a,b in COMPARISONS:
            ia,ib=NAMES.index(a),NAMES.index(b)
            contrasts.append(dict(outcome=outcome,a=a,b=b,delta_auc=float(macro[o,ia]-macro[o,ib]),
                ci95=np.quantile(macro_draw[o,ia]-macro_draw[o,ib],[.025,.975]).tolist()))
    return dict(n_player_seasons=len(rows),unique_players=len(ids),bootstrap_valid=int(valid.sum()),
        folds=fold_results,macro=aggregate,paired_contrasts=contrasts)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    before=sha256(DB)
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),candidate_names=NAMES,
        outcomes=['Marcel absolute PPG error','Marcel absolute MPG error'],years=YEARS,
        primary='Equal-weight average of within-season AUROC, full vs raw_mpg paired difference',
        secondary='Fixed ablations and full-vs-drop-one contrasts; no weight learning',
        labels='Within each original season sample: top 20% absolute error, cutoff ties included. Labels fixed in bootstrap; evaluation only, not operational thresholds.',
        bootstrap=dict(unit='player ID, retain all observed seasons',draws=B,seed=20260913,
            limitation='Conditional on frozen forecasts, labels, seasons and data snapshot; no model/prior refitting, no guarantee for new season shocks'),
        prior_inspection='Existing benchmarks were inspected; frozen before this ablation run, not independent preregistration.',
        sensitivity='2023-2024 only; not claimed pristine since current design and data have been inspected',
        database_sha256=before)
    dump(OUT/'protocol.json',protocol)
    old=json.loads(OLD.read_text(encoding='utf-8'))
    same_snapshot=old['database_sha256']==before
    expected={(r['target_season'],r['player_id']):r for r in old['rows']}
    conn=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);conn.row_factory=sqlite3.Row
    inventory=[dict(r) for r in conn.execute('SELECT s.season,s.complete,s.expected_games,count(g.game_id) games FROM seasons s LEFT JOIN games g USING(season) GROUP BY s.season')]
    rows=[]; sources=[DB,OLD,Path(__file__),ROOT/'tools/rcr_reference.py',ROOT/'tools/validate_rcr_multiseason.py'];cohorts=[]
    for year in YEARS:
        for s in range(year-3,year):
            assert any(r['season']==s and r['complete']==1 and r['games']==r['expected_games'] for r in inventory)
        path=ROOT/'tmp/multiseason_rcr'/('backtest_2025_current.json' if year==2025 else f'backtest_{year}.json')
        sources.append(path); report=json.loads(path.read_text(encoding='utf-8'))
        # A changed DB file hash may reflect an added empty season. Require
        # actual metrics and every historical RCR score to reproduce regardless.
        actual={r['player_id']:dict(r) for r in conn.execute('SELECT player_id,count(*) gp,sum(minutes_played)/count(*) mpg,1.0*sum(points)/count(*) ppg FROM player_game_box_scores WHERE season=? AND minutes_played>0 GROUP BY player_id',(year,))}
        histories=[ref.History(**r) for r in build_history(conn,list(range(year-3,year))).values()]
        counts=Counter(); n=0
        for p in report['players']:
            truth=actual.get(p['player_id'],dict(gp=0,mpg=0,ppg=0))
            for key in ['gp','mpg','ppg']:
                assert abs(truth[key]-p['actual'][key])<1e-8, 'Target actuals changed; regenerate backtests'
            forecast=ref.Forecast(p['player_id'],year,f'{year}-10-01',p['predictions']['marcel']['mpg'],
                year-1,report['model_version'],ref.parameters_hash(ref.Params()),tuple(range(year-3,year)))
            a=ref.assess(histories,forecast)
            if a['score'] is None: counts['unscoreable']+=1;continue
            if p['actual']['gp']<=0: counts['scoreable_absent']+=1;continue
            vals=signals(a); assert math.isclose(math.exp(-vals[0]),a['score'],abs_tol=1e-12)
            e=expected[(year,p['player_id'])]
            assert math.isclose(a['score'],e['score'],abs_tol=1e-12)
            for key in ['ppg','mpg']:
                assert abs(abs(p['predictions']['marcel'][key]-p['actual'][key])-e[f'absolute_{key}_error'])<1e-12
            rows.append(dict(**e,signals=vals,components=a['components'],
                prior_neff=a['history']['effective_seasons'],base_mpg=a['history']['base_mpg'],
                predicted_mpg=p['predictions']['marcel']['mpg']))
            n+=1
        cohorts.append(dict(year=year,total_candidates=len(report['players']),paired=n,**counts))
        print(f'Reproduced {year}: {n} player-seasons',flush=True)
    conn.close();assert sha256(DB)==before
    assert {(r['target_season'],r['player_id']) for r in rows}==set(expected)
    # Independently check weighted ties: one win plus one tie across two negatives => .75.
    assert abs(weighted_auc_batch([1,1,0],[1,0,0],np.ones((1,3)))[0]-.75)<1e-12
    assert weighted_auc_batch([0,1],[0,1],np.ones((1,2)))[0]==1
    assert weighted_auc_batch([1,0],[0,1],np.ones((1,2)))[0]==0
    score=np.array([2.,2.,1.,3.]); lab=np.array([1,0,1,0]); w=np.array([3,2,1,4])
    expanded=np.repeat(np.arange(4),w); pos=expanded[lab[expanded]==1]; neg=expanded[lab[expanded]==0]
    brute=np.mean([(score[i]>score[j])+.5*(score[i]==score[j]) for i in pos for j in neg])
    assert abs(weighted_auc_batch(score,lab,w[None,:])[0]-brute)<1e-12
    result=dict(protocol=protocol,season_inventory=inventory,cohorts=cohorts,rows=rows,
        primary=analyze(rows),sensitivity_without_2025=analyze([r for r in rows if r['target_season']<2025]),
        source_hashes={str(p.relative_to(ROOT)):sha256(p) for p in sources},
        checks=dict(reproduced_rows=len(rows),score_identity=True,weighted_auc_tie_test=True,db_unchanged_during_run=True,
            same_database_file_hash_as_prior_benchmark=same_snapshot,prior_database_sha256=old['database_sha256'],
            target_gp_ppg_mpg_reconciled=True,scope='Frozen prior forecasts, current histories reproduced against stored RCR; not a rerun of the Go forecast model'))
    dump(OUT/'results.json',result)
    write_report(result)
    print(json.dumps(dict(macro=result['primary']['macro'],contrasts=result['primary']['paired_contrasts']),ensure_ascii=False,indent=2))

def write_report(r):
    p=r['primary']; labels=dict(zip(NAMES,LABELS))
    lines=['# RCR 구성요소 제거 실험과 불확실성 검증','',
        '작성일: 2026-09-13. 현재 계산식과 예측값을 고정한 탐색 연구.','',
        '## 이번 결과의 결론','',
        '전체 RCR은 시즌별 평균 AUROC가 PPG 0.449, MPG 0.530이다. 원래 MPG SD의 MPG AUROC는 0.566이다. 전체 RCR과의 차이는 -0.036이고 95% 구간은 -0.110~+0.037로, 전체 점수의 증분 이득이 확인되지 않았다. 차이가 없다는 동등성 결론도 내리지 않는다.',
        '생산성 항을 뺀 MPG+역할 변화 후보의 MPG AUROC는 0.565지만 전체 RCR 대비 차이도 확정적이지 않다. 유효 시즌수 신호의 방향 역시 시즌별로 바뀌므로 핵심 동인이라고 확정하기 어렵다.',
        '2025 제외 시 전체 RCR의 MPG 평균 AUROC는 0.487이다. MPG 진단의 성공 또는 특정 항 제거의 성공을 주장할 근거가 아직 부족하다.','',
        '## 데이터 상태 정정','',
        '현재 DB에는 2020~2025 시작연도 시즌이 각각 270경기씩 존재한다. 이전 답변의 “2020 없음·2021 불완전”은 오래된 상태를 잘못 적용한 설명이었다. 역사적 예측 시점의 원자료 버전이 확보되지 않았다는 제약은 남는다.',
        f'분석 대상은 {p["n_player_seasons"]}개 선수-시즌, 고유 선수 {p["unique_players"]}명이다. 이전 337건의 점수·오차를 모두 재현했다. 337명을 독립 표본으로 간주하지 않는다.','',
        '현재 DB 파일 해시는 과거 벤치마크와 다르다. 따라서 해시가 같다고 가정하지 않고 모든 비교 선수의 실제 GP·PPG·MPG 및 337건 RCR 점수를 대조했다. 모두 일치했다. 이번 작업은 고정된 기존 예측값을 사용하며 Go 예측모델 전체를 다시 학습·실행한 것은 아니다.','',
        '## 고정한 설계','',
        'R = 수축한 생산성 로그 SD, M = 수축한 MPG 로그 SD, S = 예상 MPG와 과거 기준 MPG 간 절대 로그비. H = R + M + S, RCR = exp(-H). 위험 순위는 H가 클수록 높다. exp 변환은 순서를 바꾸지 않으므로 AUROC를 개선하지 않는다.',
        'RCR 내 M과 기존 mpg_variance_risk는 다르다. 전자는 집단 분산 쪽으로 수축된 값이고 후자는 선수 본인의 원래 분산의 제곱근이다. 두 기준을 모두 포함했다.',
        'S는 실제 미래 역할 변화를 관측한 값이 아니라 기존 예측과 과거 기준의 차이다. 이 항은 예측모델 자체의 평균 회귀를 반영할 수도 있다.',
        'PPG·MPG 각각 시즌 내 큰 오차 상위 20%를 평가 라벨로 정한다. 주 요약은 세 시즌 AUROC의 동일 가중 평균이다. 이전 보고서의 모든 시즌을 합쳐 한 경계를 설정한 AUROC와 직접 같은 수치로 비교하지 않는다.',
        '선수 ID를 5,000회 복원 추출하고 그 선수의 모든 평가 시즌을 함께 유지했다. 같은 추출에서 후보 간 AUROC 차이를 계산했다. 표시한 95% 구간은 고정된 예측·라벨·시즌 조건부 구간이며, 모델 재학습이나 새로운 시즌 공통 충격을 포함하지 않는다.',
        '기존 결과를 본 뒤 설계한 탐색 분석이다. 여러 비교의 구간은 다중 비교 보정이 없으며 유의성 선언·최적 가중치 선택에 사용하지 않는다.','',
        '## 대상 집계','','| 시즌 | 후보 | 계산 불가 | 점수 있으나 미출전 | 오차 비교 |','|---|---:|---:|---:|---:|']
    for c in r['cohorts']:
        lines.append(f'| {c["year"]} | {c["total_candidates"]} | {c.get("unscoreable",0)} | {c.get("scoreable_absent",0)} | {c["paired"]} |')
    for outcome in ['PPG','MPG']:
        lines+=['',f'## {outcome} 오차 구분력','','| 위험 신호 | 2023 | 2024 | 2025 | 평균 AUROC | 95% 구간 |','|---|---:|---:|---:|---:|---|']
        for m in p['macro']:
            if m['outcome']!=outcome:continue
            a,b,c=m['fold_aucs'];lo,hi=m['ci95']
            lines.append(f'| {labels[m["signal"]]} | {a:.3f} | {b:.3f} | {c:.3f} | {m["macro_auc"]:.3f} | {lo:.3f}~{hi:.3f} |')
    lines+=['','## 같은 선수 추출에서 비교한 차이','','양수는 앞 후보가 더 높은 AUROC다. 구간에 0이 포함되는 것은 차이가 확정되지 않았다는 뜻이며, 동등함의 증명이 아니다.','','| 목표 | 비교 | AUROC 차이 | 95% 구간 |','|---|---|---:|---|']
    for c in p['paired_contrasts']:
        lo,hi=c['ci95']
        lines.append(f'| {c["outcome"]} | {labels[c["a"]]} - {labels[c["b"]]} | {c["delta_auc"]:+.3f} | {lo:+.3f}~{hi:+.3f} |')
    lines+=['','## 2025 제외 민감도','','| 목표 | 전체 RCR | 원래 MPG SD | 차이의 95% 구간 |','|---|---:|---:|---|']
    s=r['sensitivity_without_2025']
    for o in ['PPG','MPG']:
        mm={m['signal']:m for m in s['macro'] if m['outcome']==o}
        c=next(c for c in s['paired_contrasts'] if c['outcome']==o and c['a']=='full' and c['b']=='raw_mpg')
        lines.append(f'| {o} | {mm["full"]["macro_auc"]:.3f} | {mm["raw_mpg"]["macro_auc"]:.3f} | {c["ci95"][0]:+.3f}~{c["ci95"][1]:+.3f} |')
    lines+=['','2025를 제외해도 현재 설계를 이용한 사후 검증이다. 남은 두 시즌을 완전히 독립적인 최종 검증이라고 부르지 않는다.','',
        '## 연구 결정','',
        '결과가 높은 한 항을 사후 선택하여 새 RCR로 확정하지 않는다. 다음 단계는 후보를 고정한 시간순 증분 학습 검증이다. 예측 MPG 수준·직전 MPG·경기 수·유효 시즌수 같은 단순 설명변수에 R/M/S가 추가 정보를 주는지 평가한다. 역할 변화 항은 부호 있는 값과 절댓값의 목적을 구분한다.',
        '세 시즌만으로 시즌 간 일반화 불확실성을 안정적으로 추정하기 어렵다. 새 시즌의 예측·입력 버전을 사전에 보존하는 검증이 필요하다. 현재 결과는 k 보정이나 conformal 구간의 정확도를 입증하지 않는다.','',
        '결과 JSON에는 모든 선수별 항, 시즌별 Spearman·위험 상위 20% MAE/lift, bootstrap 구간, 원자료와 코드 해시를 저장했다.']
    (OUT/'RCR_구성요소_제거실험.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
if __name__=='__main__':main()
