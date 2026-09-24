"""Prospective-order, retrospective validation of component updates."""
from pathlib import Path
from datetime import datetime,timezone
import json,copy
import numpy as np
import analyze_gs40_components as components
import analyze_gs40_model_comparison as models

ROOT=components.ROOT
OUT=ROOT/'output/research_restart/gs40_persistence'
SOURCE=components.OUT/'results.json'
TARGETS={'gs':'GS/40',**components.LABELS}
FEATURES={'early':['A'],'recent':['B'],'pooled':['H'],'update':['A','D']}
NBOOT=1000;SEED=20260919
def sha(p):return components.m.sha(p)
def save(name,x):(OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def make_rows(source):
    bykey={(r['season'],r['player_id'],r['day']):r for r in source['rows']}
    rows=[];flow=[]
    for season in range(2018,2026):
        ss=[r for r in source['rows'] if r['season']==season and r['day']==60]
        count=dict(season=season,A_eligible=len(ss),B_under4=0,eligible_day100=0,C_absent=0,paired=0)
        for r in ss:
            a=r['observed'];b=r['future']
            if b is None or b['gp']<4:count['B_under4']+=1;continue
            count['eligible_day100']+=1
            later=bykey[(season,r['player_id'],100)]
            c=later['future']
            x={}
            for target in TARGETS:
                va=a['gs'] if target=='gs' else a['group_rates'][target]
                vb=b['gs'] if target=='gs' else b['group_rates'][target]
                vc=None if c is None else c['gs'] if target=='gs' else c['group_rates'][target]
                h=(va*a['minutes']+vb*b['minutes'])/(a['minutes']+b['minutes'])
                check=later['observed']['gs'] if target=='gs' else later['observed']['group_rates'][target]
                assert abs(h-check)<1e-10
                x[target]=dict(A=va,B=vb,D=vb-va,H=h,C=vc)
            if c is None:count['C_absent']+=1
            else:count['paired']+=1
            rows.append(dict(season=season,player_id=r['player_id'],name=later['name'],features=x,
                A_minutes=a['minutes'],B_minutes=b['minutes'],C_minutes=None if c is None else c['minutes'],
                A_gp=a['gp'],B_gp=b['gp'],C_gp=None if c is None else c['gp'],
                A_end=r['cutoff'],B_end=r['future_end'],C_end=later['future_end']))
        assert count['A_eligible']==count['B_under4']+count['eligible_day100']
        assert count['eligible_day100']==count['paired']+count['C_absent']
        flow.append(count)
    return rows,flow

def evaluate(rows):
    available=[r for r in rows if r['C_minutes'] is not None]
    cache=[];forecasts=[];folds=[]
    for year in range(2019,2026):
        train=[r for r in available if r['season']<year]
        test=[r for r in available if r['season']==year]
        if not test or len(train)<20:continue
        fold=dict(season=year,train_n=len(train),test_n=len(test),train_seasons=sorted({r['season'] for r in train}),metrics={},fits={})
        cached=dict(train=train,test=test,targets={})
        saved=[dict(season=r['season'],player_id=r['player_id'],C_minutes=r['C_minutes'],targets={}) for r in test]
        for target in TARGETS:
            y=np.array([r['features'][target]['C'] for r in train]);yt=np.array([r['features'][target]['C'] for r in test])
            modelcache={};fold['metrics'][target]={};fold['fits'][target]={}
            for name,features in FEATURES.items():
                x=np.array([[r['features'][target][f] for f in features] for r in train])
                z=np.array([[r['features'][target][f] for f in features] for r in test])
                pred,fit=models.fit(x,y,z)
                modelcache[name]=dict(x=x,z=z,pred=pred)
                fold['metrics'][target][name]=models.metrics(yt,pred);fold['fits'][target][name]=fit
                for i,r in enumerate(saved):
                    if target not in r['targets']:r['targets'][target]=dict(actual=float(yt[i]),predictions={})
                    r['targets'][target]['predictions'][name]=float(pred[i])
            cached['targets'][target]=dict(y=y,yt=yt,models=modelcache)
        cache.append(cached);folds.append(fold);forecasts+=saved
    return dict(folds=folds,predictions=forecasts,pooled=summarize(forecasts)),cache

def summarize(forecasts):
    return {t:{n:models.metrics(np.array([r['targets'][t]['actual'] for r in forecasts]),
        np.array([r['targets'][t]['predictions'][n] for r in forecasts])) for n in FEATURES} for t in TARGETS}

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});lookup={p:i for i,p in enumerate(ids)}
    weights=np.random.default_rng(SEED).multinomial(len(ids),np.ones(len(ids))/len(ids),size=NBOOT)
    den=np.zeros(NBOOT);num={t:{n:np.zeros(NBOOT) for n in FEATURES} for t in TARGETS}
    for fold in cache:
        wt=weights[:,[lookup[r['player_id']] for r in fold['train']]]
        we=weights[:,[lookup[r['player_id']] for r in fold['test']]]
        den+=we.sum(axis=1)
        for t,values in fold['targets'].items():
            for n,arrays in values['models'].items():
                for b in range(NBOOT):
                    p,_=models.fit(arrays['x'],values['y'],arrays['z'],wt[b])
                    num[t][n][b]+=np.sum(we[b]*abs(p-values['yt']))
        print(f'bootstrap season {fold["test"][0]["season"]} complete',flush=True)
    out={}
    for t in TARGETS:
        mae={n:v/den for n,v in num[t].items()}
        out[t]={f'{a}_minus_{b}':np.quantile(mae[a]-mae[b],[.025,.975]).tolist()
                for a,b in [('update','early'),('update','pooled'),('recent','early')]}
    return dict(draws=NBOOT,unit='player shared weights across training/evaluation seasons; refit normalization and regression',
        unique_players=len(ids),ci95=out)

def report(r):
    p=r['primary']['pooled'];ci=r['bootstrap']['ci95'];g=p['gs']
    lines=['# GS/40 기록별 변화의 지속성 검증','',
        '작성일: 2026-09-14. 기록별 변화가 다음 겹치지 않는 구간의 관측치를 예측하는 데 추가 정보를 주는지 평가했다. 연구용 사후 시간순 검증이다.','',
        '## 질문과 설계','',
        'A는 개막~60일, B는 61~100일, C는 101~140일의 GS/40 및 기존 7개 구성요소다. 각 지표는 구간별 기록 합계/구간별 출전분에 40을 곱해 계산했다. 평가 시점은 100일이다. A와 B에서 각각 4경기 이상 출전한 선수를 그때 선정하고, C에서 한 경기라도 출전하면 결과를 평가했다. C 미출전은 0으로 넣지 않았다.',
        'A·B·C의 기록은 겹치지 않는다. 그러나 B-A와 C-B를 단순 상관분석하면 공유된 B의 잡음이 반대 부호로 들어간다. C-A와 B-A는 공유된 A 때문에 반대로 상관이 생길 수 있다. 따라서 변화량끼리의 상관을 지속성의 주 증거로 삼지 않고 C 수준을 예측했다. 구간이 겹치지 않는다고 관측이 통계적으로 독립이라는 뜻도 아니다.',
        '비교 모델: 초기 모델 C = a+bA, 최근 모델 C = a+bB, 누적 모델 C = a+bH, 변화 추가 모델 C = a+bA+c(B-A). H는 A·B를 출전분으로 가중 평균한 누적 지수다. 변화 추가 모델은 A·B를 입력하는 회귀와 같은 구조다.',
        '2018년 자료로 학습한 2019년 평가부터 2025년까지 이전 시즌만 누적 학습했다. 표준화와 회귀계수는 과거 학습 자료에서만 계산했다. 기존 작은 회귀 벌점 0.000001을 유지했고 새 파라미터 탐색이나 결과 클리핑은 하지 않았다. 각 구성요소 회귀는 별도로 학습해 GS 총점 회귀와 일치하도록 제약하지 않았다.','',
        '| 시즌 | A 대상 | B 4경기 미만 | 100일 대상 | C 출전 | C 미출전 |','|---|---:|---:|---:|---:|---:|']
    for f in r['flow']:lines.append(f'| {f["season"]} | '+ ' | '.join(str(f[k]) for k in ['A_eligible','B_under4','eligible_day100','paired','C_absent'])+' |')
    lines+=['','2018년은 초기 학습에만 사용했다. 표의 전체 대상 수와 아래 평가 표본 수는 다르다. C 출전 선수에 조건부인 결과이며, 선수별 여러 시즌은 독립 표본으로 간주하지 않는다.','',
        '## GS/40 주 결과','',
        '| 모델 | 평가 선수-시즌 | MAE | RMSE |','|---|---:|---:|---:|']
    names={'early':'초기 A 보정','recent':'최근 B 보정','pooled':'누적 H 보정','update':'A + 변화(B-A)'}
    for n,label in names.items():lines.append(f'| {label} | {g[n]["n"]} | {g[n]["mae"]:.3f} | {g[n]["rmse"]:.3f} |')
    for base,label in [('early','초기 A'),('pooled','누적 H')]:
        d=g['update']['mae']-g[base]['mae'];bounds=ci['gs'][f'update_minus_{base}']
        lines+=['',f'변화 추가 - {label} MAE 차이: {d:+.3f}, 선수 단위 부트스트랩 95% 구간 {bounds[0]:+.3f}~{bounds[1]:+.3f}. 음수이면 변화 추가 모델의 오차가 작다.']
    recent_ci=ci['gs']['recent_minus_early']
    lines+=['',f'최근 B만 사용한 모델 - 초기 A 모델의 MAE 차이는 {g["recent"]["mae"]-g["early"]["mae"]:+.3f}, 구간 {recent_ci[0]:+.3f}~{recent_ci[1]:+.3f}다. 최근 구간 단독 모델의 성능이 더 나쁜 방향이다. 이는 이번 모델·표본에 대한 비교이며 최근 정보가 전혀 없다는 뜻은 아니다.']
    lines+=['','## 구성요소별 탐색 결과','',
        '각 행은 해당 GS 기여 항목의 다음 구간 값을 예측한 것이다. 가중치와 스케일이 달라 항목 간 MAE 크기로 지속성을 순위 매기지 않는다. 아래 구간은 항목별 95% 구간이며 다중비교 보정은 하지 않았다.','',
        '| 항목 | 초기 MAE | 변화 추가 MAE | 차이 | 차이 95% 구간 |','|---|---:|---:|---:|---|']
    for t,label in components.LABELS.items():
        v=p[t];b=ci[t]['update_minus_early'];d=v['update']['mae']-v['early']['mae']
        lines.append(f'| {label} | {v["early"]["mae"]:.3f} | {v["update"]["mae"]:.3f} | {d:+.3f} | {b[0]:+.3f}~{b[1]:+.3f} |')
    exploratory=[label for t,label in components.LABELS.items() if ci[t]['update_minus_early'][1]<0]
    lines+=['','항목별 구간이 전부 개선 방향인 항목: '+(', '.join(exploratory) if exploratory else '없음')+'. 다중비교 보정 전의 탐색 신호이므로 확정적인 지속성이나 자동 가중치 변경의 근거로 사용하지 않는다.']
    lines+=['','## 연도별 확인','',
        '| 평가 시즌 | 학습 | 평가 | 초기 MAE | 누적 MAE | 변화 추가 MAE |','|---|---:|---:|---:|---:|---:|']
    for f in r['primary']['folds']:
        v=f['metrics']['gs'];lines.append(f'| {f["season"]} | {f["train_n"]} | {f["test_n"]} | {v["early"]["mae"]:.3f} | {v["pooled"]["mae"]:.3f} | {v["update"]["mae"]:.3f} |')
    lines+=['','## 민감도와 검증','',
        '| 조건 | 평가 수 | 초기 MAE | 누적 MAE | 변화 추가 MAE |','|---|---:|---:|---:|---:|']
    for label,key in [('전체','main'),('2019 학습·평가 제외','no2019'),('C 100분 이상 참고','C100')]:
        v=r['sensitivity'][key]['gs'];lines.append(f'| {label} | {v["early"]["n"]} | {v["early"]["mae"]:.3f} | {v["pooled"]["mae"]:.3f} | {v["update"]["mae"]:.3f} |')
    lines+=['',
        '2019 제외는 해당 시즌을 학습·평가에서 제거해 회귀를 재학습했다. C 100분 이상은 주 예측값을 사후 부분집합에서 다시 집계한 참고치이며, 실제 선정 규칙으로 채택하지 않았다. 짧은 C 구간의 기록 잡음도 주 오차에 포함된다. 원자료에 표시된 경기 불일치와 당시 공개 버전 미확보는 이전 감사와 동일한 한계다.',
        'A는 개막부터 60일까지, B는 그 다음 40일이므로 관측 기간과 경기 수가 다를 수 있다. B 단독 모델의 열세에는 표본량 차이도 포함되며 최신 정보 자체가 불리하다는 증거로 읽지 않는다.',
        '선수 ID 단위 1,000회 복원추출에서 학습·평가에 같은 선수 가중치를 적용하고 매번 표준화·회귀를 다시 학습했다. 이 구간은 원자료 버전·경기 내 잡음·독립적인 새 시즌 충격을 모두 포함하는 보장은 아니다. 7개 구성요소 분석은 탐색적이며 그중 유리한 구간만으로 가중치를 선택하지 않는다.','',
        '## 판단','']
    b=ci['gs']['update_minus_early'];h=ci['gs']['update_minus_pooled']
    lines.append('변화 추가 모델은 초기 기록만 사용한 모델보다 오차가 낮고 차이 구간도 개선 방향이다. 최근 기록에 이후 관측치를 설명하는 정보가 있다는 근거다.' if b[1]<0 else '초기 기록 대비 변화 추가 모델의 확정적인 개선 근거는 부족하다. 최근 변화가 무조건 지속된다고 판단할 수 없다.')
    lines.append('누적 지수를 보정한 단순 모델보다도 개선 방향의 구간이 나타났다. 별도의 미래 검증에서 재현할 필요가 있다.' if h[1]<0 else '누적 지수를 보정한 단순 모델보다 더 복잡한 변화 추가 모델이 낫다는 근거는 확정되지 않았다. 최근 정보의 유용성과 별도 변화 모델의 필요성은 구분해야 한다.')
    lines+=['',
        '지속성이 확인되더라도 선수의 잠재 실력 변화나 인과적 역할 변화가 증명되는 것은 아니다. 관측 수준의 추가 예측정보를 검사한 결과다. 총점 변화의 산술적 분해와 미래 관측치 예측을 구분하며 GS 가중치·RCR 자동 보정에는 이번 결과를 적용하지 않았다.']
    (OUT/'GS40_기록별변화_지속성검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    sourcehash=sha(SOURCE)
    assert sha(components.m.ext.DB)==source['protocol']['source_sha256']
    protocol=dict(time=datetime.now(timezone.utc).isoformat(),source=str(SOURCE.relative_to(ROOT)),source_sha256=sourcehash,
        code_sha256=sha(Path(__file__)),model_helper_sha256=sha(Path(models.__file__)),features=FEATURES,
        windows=dict(A='start through day60',B='day61 through day100',C='day101 through day140'),
        min_gp_A=4,min_gp_B=4,no_future_minutes_filter=True,primary_contrast='GS update minus early MAE',
        secondary='update minus pooled MAE; seven component targets exploratory',bootstrap=dict(draws=NBOOT,seed=SEED,refit=True))
    save('protocol.json',protocol)
    rows,flow=make_rows(source)
    primary,cache=evaluate(rows)
    boot=bootstrap(rows,cache)
    no2019,_=evaluate([r for r in rows if r['season']!=2019])
    result=dict(protocol=protocol,rows=rows,flow=flow,primary=primary,bootstrap=boot,
        sensitivity=dict(main=primary['pooled'],no2019=no2019['pooled'],C100=summarize([r for r in primary['predictions'] if r['C_minutes']>=100])),
        checks=dict(source_unchanged=sha(SOURCE)==sourcehash,cumulative_input_reproduced=True))
    assert result['checks']['source_unchanged']
    save('results.json',result);report(result)
    save('manifest.json',dict(protocol=protocol,artifacts={n:sha(OUT/n) for n in ['protocol.json','results.json','GS40_기록별변화_지속성검증.md']}))
    print(json.dumps(dict(gs=primary['pooled']['gs'],ci=boot['ci95']['gs']),indent=2))

if __name__=='__main__':main()
