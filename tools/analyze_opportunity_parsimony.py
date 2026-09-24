"""Frozen simple-baseline comparison for history-only appearance probabilities."""
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib, math
import numpy as np
import analyze_opportunity_history as prior

ROOT=prior.ROOT
OUT=ROOT/'output/research_restart/opportunity_parsimony'
SOURCE=prior.OUT/'results.json'
SIMPLE=['prior_gp_scaled','gap','foreign','asian']
MODELS=['baseline','prevalence','group','simple','full']
PAIRS=[('full','group'),('full','simple'),('simple','group'),('simple','baseline'),('group','baseline'),('full','baseline')]
B=1000;SEED=20260918;STRENGTH=20

def save(n,x):(OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cell(r):return str(int(r['gap']>0))+':'+r['kind']

def predict(train,test,w=None):
    if w is None:w=np.ones(len(train))
    y=np.array([r['actual']['active'] for r in train]);prev=float(np.average(y,weights=w))
    cells={}
    for k in sorted({cell(r) for r in train+test}):
        ix=np.array([cell(r)==k for r in train]);n=float(w[ix].sum());s=float((w[ix]*y[ix]).sum())
        cells[k]=dict(n=n,active=s,p=(s+STRENGTH*prev)/(n+STRENGTH))
    predictions={'baseline':np.array([r['baseline']['p'] for r in test]),
                 'prevalence':np.repeat(prev,len(test)), 'group':np.array([cells[cell(r)]['p'] for r in test])}
    fits={'group':dict(prevalence=prev,strength=STRENGTH,cells=cells)}
    for name,features in [('simple',SIMPLE),('full',prior.FEATURES)]:
        x=np.array([[r[f] for f in features] for r in train]);z=np.array([[r[f] for f in features] for r in test])
        predictions[name],fits[name]=prior.logistic(x,y,z,w)
        fits[name]['features']=features
    return predictions,fits

def summarize(records,w=None):
    if not records:return None
    if w is None:w=np.ones(len(records))
    if w.sum()==0:return None
    y=np.array([r['active'] for r in records]);gp=np.array([r['actual_gp'] for r in records]);g=np.array([r['conditional_gp'] for r in records]);out={}
    for m in MODELS:
        p=np.array([r['p'][m] for r in records]);cl=np.clip(p,1e-12,1-1e-12)
        out[m]=dict(brier=float(np.average((p-y)**2,weights=w)),logloss=float(np.average(-y*np.log(cl)-(1-y)*np.log1p(-cl),weights=w)),
                    mean_p=float(np.average(p,weights=w)),observed=float(np.average(y,weights=w)),
                    expected_gp_mae=float(np.average(abs(p*g-gp),weights=w)),expected_gp_rmse=float(np.sqrt(np.average((p*g-gp)**2,weights=w))))
    return dict(n=len(records),players=len({r['player_id'] for r in records}),models=out)

def records(test,p,train):
    seen={r['player_id'] for r in train}
    return [dict(player_id=r['player_id'],season=r['season'],gap=r['gap'],kind=r['kind'],seen=r['player_id'] in seen,
                 active=r['actual']['active'],actual_gp=r['actual']['gp'],conditional_gp=r['baseline']['gp'],
                 p={m:float(p[m][i]) for m in MODELS}) for i,r in enumerate(test)]

def evaluate(rows):
    allrows=[];folds=[];cache=[]
    for year in [2023,2024,2025]:
        train=[r for r in rows if r['season']<year];test=[r for r in rows if r['season']==year]
        assert len({r['season'] for r in train})>=2
        p,fit=predict(train,test);rr=records(test,p,train);allrows+=rr
        folds.append(dict(year=year,train_seasons=sorted({r['season'] for r in train}),train_n=len(train),fits=fit,summary=summarize(rr)))
        cache.append((train,test))
    return dict(folds=folds,predictions=allrows,pooled=summarize(allrows)),cache

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});index={p:i for i,p in enumerate(ids)}
    draws=np.random.default_rng(SEED).multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    vals={a+'-'+b:[] for a,b in PAIRS}
    for j in range(B):
        rr=[];ww=[]
        for train,test in cache:
            w=draws[j,[index[r['player_id']] for r in train]]
            p,_=predict(train,test,w);rr+=records(test,p,train);ww.extend(draws[j,[index[r['player_id']] for r in test]])
        s=summarize(rr,np.array(ww))['models']
        for a,b in PAIRS:vals[a+'-'+b].append(s[a]['brier']-s[b]['brier'])
        if (j+1)%250==0:print('Bootstrap',j+1,'/',B,flush=True)
    return dict(draws=B,seed=SEED,ci95={k:np.quantile(v,[.025,.975]).tolist() for k,v in vals.items()})

def decisions(e,boot):
    s=e['pooled']['models'];out={}
    for model,refs in [('full',['group','simple']),('simple',['group','baseline'])]:
        conditions={}
        for ref in refs:
            conditions[ref]=dict(relative_2pct=s[model]['brier']<=.98*s[ref]['brier'],
                                 ci_upper_negative=boot['ci95'][model+'-'+ref][1]<0,
                                 improved_seasons=sum(f['summary']['models'][model]['brier']<f['summary']['models'][ref]['brier'] for f in e['folds']))
        out[model]=dict(continue_candidate=all(c['relative_2pct'] and c['ci_upper_negative'] and c['improved_seasons']>=2 for c in conditions.values()),conditions=conditions)
    return out

def report(d):
    e=d['evaluation'];s=e['pooled']['models'];names={'baseline':'기존 빈 맥락 Go','prevalence':'과거 전체 출전율','group':'공백×선수구분 집단율','simple':'간단한 4변수','full':'기존 7변수'}
    lines=['# 출전확률: 더 단순한 기준선과 비교한 추가 가치','',
           '2026-09-18. 기존 결과에 노출된 탐색 연구. 로스터 제외, 과거 3년 이력 보유 후보, 신인 제외. 주 질문은 기존 7변수 확률 모형의 추가 복잡성이 필요한가다.','',
           f"7변수의 추가 복잡성 지지 조건: {'충족' if d['decision']['full']['continue_candidate'] else '미충족'}. 간단한 모형의 별도 추적 조건: {'충족' if d['decision']['simple']['continue_candidate'] else '미충족'}.",
           '통과 여부는 독립 시점 검증 후보의 판단이며 운영 승격·동등성·비열등성을 입증하지 않는다.','',
           '## 설계','',
           '2021~2022 목표 시즌을 학습해 2023을 예측하고, 이전 목표 시즌을 누적해 2024·2025를 평가했다. 주 평가 906개 선수·시즌(465 출전, 441 미출전). 집단율은 직전 공백 유무×과거 선수 구분의 출전율을 전체 출전율로 20명 강도만큼 수축한다. 처음 보는 집단은 과거 전체 출전율을 쓴다.',
           '4변수는 직전 GP/54·공백 시즌수·외국인/아시아쿼터 더미. 7변수는 여기에 직전 MPG·관측 시즌수·다년 MPG를 추가한다. 두 로지스틱 모두 학습자료만 표준화하고 ridge 10을 고정했다. 신규 정보·벌점 탐색은 하지 않았다.','',
           '## 같은 표본 결과','', '| 모델 | Brier | Log loss | 평균 확률 | 기대 GP MAE |','|---|---:|---:|---:|---:|']
    for m in MODELS:
        z=s[m];lines.append(f"| {names[m]} | {z['brier']:.5f} | {z['logloss']:.5f} | {z['mean_p']:.3f} | {z['expected_gp_mae']:.3f} |")
    lines+=['','Brier·log loss는 낮을수록 좋다. 기대 GP는 각 확률×동일한 기존 조건부 GP이며, GP 자체는 재학습하지 않았다. 기대 GP 결과는 보조 기술치로 차이 구간을 산출하지 않았다. Brier는 보정과 구분력을 함께 반영하므로 감소를 순수 확률 보정 향상이라고 부르지 않는다.','',
            '| 비교(앞−뒤) | Brier 차이 | 상대 개선 % | 재학습 95% 구간 |','|---|---:|---:|---|']
    for a,b in PAIRS:
        delta=s[a]['brier']-s[b]['brier'];ci=d['bootstrap']['ci95'][a+'-'+b]
        lines.append(f'| {names[a]} − {names[b]} | {delta:+.5f} | {-100*delta/s[b]["brier"]:.2f} | {ci[0]:+.5f}~{ci[1]:+.5f} |')
    lines+=['','구간은 선수 ID를 1,000회 재표집하고 집단율과 표준화·계수를 매번 재추정한 결과다. 팀·시즌 공통 충격·원자료 버전·기존 Go 모형 재학습은 포함하지 않는다. 다중비교 미보정이며 0 포함을 동등성으로 해석하지 않는다.','',
            '## 시즌별 Brier','', '| 시즌 | 학습 수 | 평가 수 | Go | 집단율 | 4변수 | 7변수 |','|---|---:|---:|---:|---:|---:|---:|']
    for f in e['folds']:
        z=f['summary']['models'];lines.append(f"| {f['year']} | {f['train_n']} | {f['summary']['n']} | {z['baseline']['brier']:.5f} | {z['group']['brier']:.5f} | {z['simple']['brier']:.5f} | {z['full']['brier']:.5f} |")
    lines+=['','시즌 동일 가중 Brier 차이: '+', '.join(f"{a}−{b}={np.mean([f['summary']['models'][a]['brier']-f['summary']['models'][b]['brier'] for f in e['folds']]):+.5f}" for a,b in PAIRS[:2])+'.','',
            '## 부분집합 진단','', '| 집단 | 행/고유 선수 | Go | 집단율 | 4변수 | 7변수 |','|---|---:|---:|---:|---:|---:|']
    for key,g in d['subgroups'].items():
        if g:
            z=g['models'];lines.append(f"| {key} | {g['n']}/{g['players']} | {z['baseline']['brier']:.5f} | {z['group']['brier']:.5f} | {z['simple']['brier']:.5f} | {z['full']['brier']:.5f} |")
    lines+=['','저장된 같은 예측을 나눈 기술 통계다. 재학습하거나 유리한 집단만 선택하지 않았다. 같은 선수의 과거 행을 학습에 쓰는 것과 신규 선수 일반화는 다르다. 이력 없는 신인은 이 표의 학습 미등장 선수와도 다르다.','',
            '## 검증과 결정','',
            f"앞선 7변수의 906개 확률 재현 최대 차이: {d['checks']['max_reproduction_error']:.3g}. 원본 입력 해시 불변을 확인했다. 집단별 표본·확률, 로지스틱 계수·표준화, 전체 예측, 5구간 보정표, 판정 항목은 results.json에 저장했다.",
            '추가 복잡성 조건은 두 단순 기준 각각에 대해 Brier 2% 개선·차이 구간 상한<0·2/3시즌 개선이다. 4변수 추적 조건도 집단율/기존 Go 두 기준에 같은 규칙을 적용했다. 2%는 탐색 연구의 실무 경계다.',
            '모형 선택에 사용할 독립 시즌이 남아 있지 않다. 이번 결과로 선수 유형별 가중치나 GP/MPG 보정을 추가하지 않는다. 새 시즌에는 당시 실제 공개된 로스터·계약·복귀 자료의 출처, 수집시각, 예측 cutoff와 후보 집합을 보존해야 한다. 과거 known_at 문자열은 그 증거를 대체하지 않는다.','',
            '## 방법론 참고','',
            '- [확률 보정과 Brier의 해석 — scikit-learn](https://scikit-learn.org/1.8/modules/calibration.html)',
            '- [시간순 교차검증 — scikit-learn](https://github.com/scikit-learn/scikit-learn/blob/main/doc/modules/cross_validation.rst)',
            '위 문헌은 평가 방법의 참고이며 본 KBL 모형의 성능 근거는 로컬 실험이다.']
    (OUT/'출전확률_단순기준선_검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    paths=[SOURCE,OUT/'protocol.md',Path(__file__),Path(prior.__file__),prior.OUT/'input_manifest.json']
    hashes={str(p.relative_to(ROOT)):sha(p) for p in paths}
    freeze=OUT/'input_manifest.json'
    if freeze.exists():assert json.loads(freeze.read_text(encoding='utf-8'))['hashes']==hashes
    else:save('input_manifest.json',dict(created_at=datetime.now(timezone.utc).isoformat(),hashes=hashes))
    src=json.loads(SOURCE.read_text(encoding='utf-8'));rows=src['rows']
    assert len(rows)==1504 and all(r['max_input_date']<r['cutoff'][:10] for r in rows)
    e,cache=evaluate(rows);old={(r['season'],r['player_id']):r for r in src['evaluation']['predictions']}
    delta=max(abs(r['p']['full']-old[r['season'],r['player_id']]['p']['history']) for r in e['predictions'])
    assert len(e['predictions'])==906 and delta<1e-10
    print('Existing predictions reproduced; bootstrap starting',flush=True)
    boot=bootstrap(rows,cache);rr=e['predictions']
    selectors={'직전 출전':lambda r:r['gap']==0,'직전 공백':lambda r:r['gap']>0,
               '국내':lambda r:r['kind']=='0','외국인':lambda r:r['kind']=='1','아시아쿼터':lambda r:r['kind']=='2',
               '학습 등장 선수':lambda r:r['seen'],'학습 미등장 선수':lambda r:not r['seen'],
               '2025 제외':lambda r:r['season']<2025}
    cal={}
    for m in MODELS:
        cal[m]=[]
        for i in range(5):
            group=[r for r in rr if min(int(r['p'][m]*5),4)==i]
            cal[m].append(dict(lower=i/5,upper=(i+1)/5,n=len(group),mean_p=float(np.mean([r['p'][m] for r in group])) if group else None,
                               observed=float(np.mean([r['active'] for r in group])) if group else None))
    assert all(sha(p)==hashes[str(p.relative_to(ROOT))] for p in paths)
    d=dict(evaluation=e,bootstrap=boot,subgroups={k:summarize([r for r in rr if sel(r)]) for k,sel in selectors.items()},calibration=cal,
           decision=decisions(e,boot),checks=dict(max_reproduction_error=delta,inputs_unchanged=True))
    save('results.json',d);report(d)
    save('manifest.json',dict(artifacts={p.name:sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='manifest.json'}))
    print(json.dumps(dict(pooled=e['pooled'],decision=d['decision'],ci95=boot['ci95']),ensure_ascii=True))

if __name__=='__main__':main()
