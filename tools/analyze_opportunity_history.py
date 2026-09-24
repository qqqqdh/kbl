"""Chronological appearance/GP/MPG research; no operational changes."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,math,sqlite3
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/opportunity_history'
DB=ROOT/'tmp/opportunity_history/snapshot.db'
FEATURES=['prior_gp_scaled','prior_mpg','gap','observed_seasons','history_mpg','foreign','asian']
STAGES=['baseline','new_p','new_p_gp','full']
B=2000
SEED=20260918

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,d): (OUT/name).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def check_inputs():
    d=json.loads((OUT/'input_manifest.json').read_text(encoding='utf-8'))
    assert sha(ROOT/'kbl_analytics.db')==d['original_db_sha256']
    for p,h in d['inputs'].items():assert sha(ROOT/p)==h,p

def assemble():
    c=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    seasons={}
    for g in c.execute('''SELECT b.*,i.player_kind FROM player_game_box_scores b
        LEFT JOIN player_game_info i USING(game_id,player_id) WHERE minutes_played>0 ORDER BY game_date,game_id,player_id'''):
        s=seasons.setdefault((g['season'],g['player_id']),dict(gp=0,minutes=0.,points=0,last='',kind=''))
        s['gp']+=1;s['minutes']+=g['minutes_played'];s['points']+=g['points'];s['last']=g['game_date'];s['kind']=g['player_kind']
    ctx=[dict(r) for r in c.execute('SELECT * FROM player_season_context')];c.close()
    rows=[];cohorts=[];context_audit=[]
    for year in range(2021,2026):
        report=json.loads((OUT/f'history_only_{year}.json').read_text(encoding='utf-8'))
        old=json.loads((ROOT/f'output/research_restart/marcel_gs_incremental/backtest_{year}.json').read_text(encoding='utf-8'))
        oldplayers={r['player_id']:r for r in old['players']}
        assert set(oldplayers)=={r['player_id'] for r in report['report']['players']}
        cutoff=report['report']['forecast_cutoff']
        contexts={}
        for entry in sorted(ctx,key=lambda x:x['known_at']):
            if entry['target_season']==year and entry['known_at']<cutoff:
                contexts[entry['player_id']]=json.loads(entry['payload_json'])
        co=dict(year=year,candidates=0,active=0,inactive=0,prior_gap=0,new_active=report['report']['unseen_players_excluded'])
        used=[]
        for p in report['report']['players']:
            pid=p['player_id'];hist=[(y,seasons[y,pid]) for y in range(year-3,year) if (y,pid) in seasons]
            assert hist and max(s['last'] for _,s in hist)<cutoff[:10]
            prev=seasons.get((year-1,pid));recent=hist[-1][1]
            hgp=sum(s['gp'] for _,s in hist);hm=sum(s['minutes'] for _,s in hist)
            actual=p['actual'];op=report['opportunity'][pid];base=p['predictions']['marcel']
            prob=op['ProbActive'];gp=base['gp'];mpg=base['mpg'];rate=op['RatePerMinutePTS']
            assert abs(prob*gp*mpg*rate-base['total_pts'])<1e-7
            assert abs(gp-op['ConditionalGP'])<1e-10
            if actual['gp']>0:
                s=seasons[year,pid]
                assert s['gp']==actual['gp']
                assert abs(s['points']/s['gp']-actual['ppg'])<1e-8
                assert abs(s['minutes']/s['gp']-actual['mpg'])<1e-8
            else:assert (year,pid) not in seasons
            r=dict(player_id=pid,name=p['name'],season=year,cutoff=cutoff,
                   max_input_date=max(s['last'] for _,s in hist),
                   prior_gp_scaled=(prev['gp']/54 if prev else 0.),prior_mpg=(prev['minutes']/prev['gp'] if prev else 0.),
                   gap=year-1-hist[-1][0],observed_seasons=len(hist),history_mpg=hm/hgp,
                   foreign=float(recent['kind']=='1'),asian=float(recent['kind']=='2'),kind=recent['kind'],
                   baseline=dict(p=prob,gp=gp,mpg=mpg,rate=rate,reason=op['StatusReason']),
                   actual=dict(active=float(actual['gp']>0),gp=actual['gp'],mpg=actual['mpg'] if actual['gp']>0 else None,
                               ppg=actual['ppg'] if actual['gp']>0 else None,minutes=actual['gp']*actual['mpg'],points=actual['total_pts']),
                   roster_reference=oldplayers[pid]['predictions']['marcel'])
            rows.append(r);used.append(pid);co['candidates']+=1
            co['active' if actual['gp']>0 else 'inactive']+=1;co['prior_gap']+=int(prev is None)
        cohorts.append(co)
        usedctx=[contexts[pid] for pid in used if pid in contexts]
        context_audit.append(dict(year=year,dated_context_rows=len(contexts),history_candidates_with_context=len(usedctx),
                                 known_at_values=sorted({v['known_at'] for v in usedctx}),sources=sorted({v['source'] for v in usedctx}),
                                 linked_original_notice_in_payload=sum(any(k in v for k in ['url','source_url','raw_payload_path']) for v in usedctx)))
    return rows,cohorts,context_audit

def design(x,z,w):
    mu=np.average(x,axis=0,weights=w);sd=np.sqrt(np.average((x-mu)**2,axis=0,weights=w));sd=np.where(sd>1e-9,sd,1.)
    return np.column_stack([np.ones(len(x)),(x-mu)/sd]),np.column_stack([np.ones(len(z)),(z-mu)/sd]),mu,sd
def sigmoid(x):return np.exp(-np.logaddexp(0,-x))
def linear(x,y,z,w):
    a,b,mu,sd=design(x,z,w);pen=np.diag([0.]+[10.]*x.shape[1])
    beta=np.linalg.solve(a.T@(a*w[:,None])+pen,a.T@(w*y))
    return b@beta,dict(mean=mu.tolist(),sd=sd.tolist(),beta=beta.tolist())
def logistic(x,y,z,w):
    a,b,mu,sd=design(x,z,w);pen=np.diag([0.]+[10.]*x.shape[1]);beta=np.zeros(a.shape[1])
    prevalence=np.clip(np.average(y,weights=w),1e-8,1-1e-8);beta[0]=math.log(prevalence/(1-prevalence))
    def objective(v):
        eta=a@v
        return np.sum(w*(np.logaddexp(0,eta)-y*eta))+.5*v@pen@v
    converged=False
    for iteration in range(80):
        p=sigmoid(a@beta);gradient=a.T@(w*(p-y))+pen@beta
        if np.max(abs(gradient))<1e-7:converged=True;break
        h=a.T@(a*(w*p*(1-p))[:,None])+pen
        step=np.linalg.solve(h,gradient);scale=1.;old=objective(beta)
        while scale>1e-8 and objective(beta-scale*step)>old+1e-10:scale*=.5
        beta-=scale*step
    if not converged:
        assert np.max(abs(a.T@(w*(sigmoid(a@beta)-y))+pen@beta))<1e-5,'logistic failed to converge'
    return sigmoid(b@beta),dict(mean=mu.tolist(),sd=sd.tolist(),beta=beta.tolist(),iterations=iteration+1)

def fold_predict(train,test,weights=None):
    w=np.ones(len(train)) if weights is None else weights
    x=np.array([[r[f] for f in FEATURES] for r in train]);z=np.array([[r[f] for f in FEATURES] for r in test])
    active=np.array([r['actual']['active'] for r in train]);mask=active>0
    prob,pfit=logistic(x,active,z,w)
    pred=dict(p=prob,prevalence=np.repeat(np.average(active,weights=w),len(test)))
    fits={'p':pfit}
    for key,limit in [('gp',54),('mpg',40)]:
        base=np.array([r['baseline'][key] for r in train]);testbase=np.array([r['baseline'][key] for r in test])
        xx=np.column_stack([x,base]);zz=np.column_stack([z,testbase])
        residual=np.array([r['actual'][key]-r['baseline'][key] for r in train if r['actual']['active']])
        correction,info=linear(xx[mask],residual,zz,w[mask])
        pred[key]=np.clip(testbase+correction,0,limit);fits[key]=info
    return pred,fits

def records_for(test,pred):
    records=[]
    for i,r in enumerate(test):
        b=r['baseline'];p=pred['p'][i];g=pred['gp'][i];m=pred['mpg'][i];rate=b['rate']
        combos=[(b['p'],b['gp'],b['mpg']),(p,b['gp'],b['mpg']),(p,g,b['mpg']),(p,g,m)]
        stages={s:dict(expected_gp=float(pp*gg),minutes=float(pp*gg*mm),points=float(pp*gg*mm*rate)) for s,(pp,gg,mm) in zip(STAGES,combos)}
        records.append(dict(player_id=r['player_id'],season=r['season'],gap=r['gap'],kind=r['kind'],actual=r['actual'],
                            p=dict(baseline=b['p'],prevalence=float(pred['prevalence'][i]),history=float(p)),
                            gp=dict(baseline=b['gp'],history=float(g)),mpg=dict(baseline=b['mpg'],history=float(m)),
                            ppg=dict(baseline=b['mpg']*rate,history=float(m*rate)),stages=stages,
                            roster_reference=r['roster_reference']))
    return records

def errors(y,p,w):
    e=p-y
    return dict(mae=float(np.average(abs(e),weights=w)),rmse=float(np.sqrt(np.average(e*e,weights=w))),bias=float(np.average(e,weights=w)))
def summary(records,weights=None):
    if not records:return {}
    w=np.ones(len(records)) if weights is None else weights
    mask=np.array([r['actual']['active']>0 for r in records]);y=np.array([r['actual']['active'] for r in records]);out={'n':len(records),'active_n':int(mask.sum()),'p':{},'conditional':{},'stages':{}}
    for m in ['baseline','prevalence','history']:
        p=np.array([r['p'][m] for r in records]);pc=np.clip(p,1e-12,1-1e-12)
        out['p'][m]=dict(brier=float(np.average((p-y)**2,weights=w)),logloss=float(np.average(-y*np.log(pc)-(1-y)*np.log1p(-pc),weights=w)),mean_probability=float(np.average(p,weights=w)),actual_rate=float(np.average(y,weights=w)))
    for t in ['gp','mpg','ppg']:
        out['conditional'][t]={}
        for m in ['baseline','history']:
            if w[mask].sum()>0:
                actual=np.array([r['actual'][t] for r in records if r['actual']['active']])
                pred=np.array([r[t][m] for r in records])[mask]
                out['conditional'][t][m]=errors(actual,pred,w[mask])
    for s in STAGES:
        out['stages'][s]={}
        for t,actualkey in [('expected_gp','gp'),('minutes','minutes'),('points','points')]:
            out['stages'][s][t]=errors(np.array([r['actual'][actualkey] for r in records]),np.array([r['stages'][s][t] for r in records]),w)
    out['published_gp_all']=errors(np.array([r['actual']['gp'] for r in records]),np.array([r['gp']['baseline'] for r in records]),w)
    out['roster_reference']={}
    for t,ak,pk,conditional in [('gp_all','gp','gp',False),('points_all','points','total_pts',False),('mpg_active','mpg','mpg',True),('ppg_active','ppg','ppg',True)]:
        use=mask if conditional else np.ones(len(records),dtype=bool)
        if w[use].sum()>0:
            yy=np.array([r['actual'][ak] for i,r in enumerate(records) if use[i]])
            pp=np.array([r['roster_reference'][pk] for i,r in enumerate(records) if use[i]])
            out['roster_reference'][t]=errors(yy,pp,w[use])
    return out

def contrast(s):
    d={f'brier_history_minus_{m}':s['p']['history']['brier']-s['p'][m]['brier'] for m in ['baseline','prevalence']}
    for t in ['gp','mpg','ppg']:
        d[t+'_mae_history_minus_baseline']=s['conditional'][t]['history']['mae']-s['conditional'][t]['baseline']['mae']
    for t in ['expected_gp','minutes','points']:
        for stage in STAGES[1:]:d[f'{t}_mae_{stage}_minus_baseline']=s['stages'][stage][t]['mae']-s['stages']['baseline'][t]['mae']
    return d

def evaluate(rows):
    folds=[];records=[];cache=[]
    for y in [2023,2024,2025]:
        train=[r for r in rows if r['season']<y];test=[r for r in rows if r['season']==y]
        assert len({r['season'] for r in train})>=2
        pred,fits=fold_predict(train,test);rr=records_for(test,pred);records+=rr
        folds.append(dict(year=y,train_seasons=sorted({r['season'] for r in train}),train_n=len(train),fits=fits,metrics=summary(rr)))
        cache.append((train,test))
    return dict(folds=folds,predictions=records,pooled=summary(records)),cache

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});lookup={pid:i for i,pid in enumerate(ids)}
    rng=np.random.default_rng(SEED);counts=rng.multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    samples={};iterations=[]
    for b in range(B):
        records=[];weights=[]
        for train,test in cache:
            wt=counts[b,[lookup[r['player_id']] for r in train]];we=counts[b,[lookup[r['player_id']] for r in test]]
            pred,fits=fold_predict(train,test,wt);records+=records_for(test,pred);weights.extend(we)
            iterations.append(fits['p']['iterations'])
        for key,value in contrast(summary(records,np.array(weights))).items():samples.setdefault(key,[]).append(value)
        if (b+1)%250==0:print('Bootstrap',b+1,'/',B,flush=True)
    return dict(draws=B,seed=SEED,max_logistic_iterations=max(iterations),ci95={k:np.quantile(v,[.025,.975]).tolist() for k,v in samples.items()})

def calibration(records):
    out={}
    for m in ['baseline','prevalence','history']:
        bins=[]
        for i in range(5):
            rr=[r for r in records if min(int(r['p'][m]*5),4)==i]
            bins.append(dict(lower=i/5,upper=(i+1)/5,n=len(rr),mean_probability=float(np.mean([r['p'][m] for r in rr])) if rr else None,observed_rate=float(np.mean([r['actual']['active'] for r in rr])) if rr else None))
        out[m]=bins
    return out

def decisions(evaluation,boot):
    s=evaluation['pooled'];folds=evaluation['folds'];a={};m={}
    for model in ['baseline','prevalence']:
        a[model+'_relative_2pct']=s['p']['history']['brier']<=.98*s['p'][model]['brier']
        a[model+'_ci_upper_negative']=boot['ci95']['brier_history_minus_'+model][1]<0
        a[model+'_two_seasons']=sum(f['metrics']['p']['history']['brier']<f['metrics']['p'][model]['brier'] for f in folds)>=2
    m['relative_2pct']=s['conditional']['mpg']['history']['mae']<=.98*s['conditional']['mpg']['baseline']['mae']
    m['ci_upper_negative']=boot['ci95']['mpg_mae_history_minus_baseline'][1]<0
    m['two_seasons']=sum(f['metrics']['conditional']['mpg']['history']['mae']<f['metrics']['conditional']['mpg']['baseline']['mae'] for f in folds)>=2
    m['ppg_degradation_within_2pct']=s['conditional']['ppg']['history']['mae']<=1.02*s['conditional']['ppg']['baseline']['mae']
    return dict(appearance=dict(continue_research=all(a.values()),conditions=a),mpg=dict(continue_research=all(m.values()),conditions=m))

def report(d):
    s=d['evaluation']['pooled'];ci=d['bootstrap']['ci95'];labels={'baseline':'기존 빈 맥락 Marcel','prevalence':'과거 전체 출전율','history':'과거 특징 학습'}
    lines=['# 출전 기회 예측: 출전 여부·경기 수·출전시간의 시간순 검증','',
           '2026-09-17. 과거 3년 이력 보유 후보 전체를 대상으로 한 탐색적 사후 연구. 시즌은 시작 연도로 표시한다.','',
           f"주 평가 {s['n']}개 선수·시즌 중 실제 출전 {s['active_n']}개, 미출전 {s['n']-s['active_n']}개다. 직전 공백 선수를 포함하며 신인은 제외한다.",'',
           '## 주 판단','',
           '- 출전확률 연구 계속 조건: '+('충족' if d['decision']['appearance']['continue_research'] else '미충족'),
           '- MPG 보정 연구 계속 조건: '+('충족' if d['decision']['mpg']['continue_research'] else '미충족'),
           '- 운영 모델 변경 없음. 위 조건은 독립 미래 검증 후보 판단이며 실제 서비스 승격 기준이 아니다.',
           '- 주 비교는 로스터를 제외한 동일 조건이다. 로스터가 있는 현재 운영 모델 전체보다 우월하다는 결론이 아니다.','',
           '## 출전 여부','', '| 모델 | Brier | Log loss | 평균 출전확률 | 실제 출전율 |','|---|---:|---:|---:|---:|']
    for model,m in s['p'].items():lines.append(f"| {labels[model]} | {m['brier']:.4f} | {m['logloss']:.4f} | {m['mean_probability']:.3f} | {m['actual_rate']:.3f} |")
    lines+=['','Brier는 출전 여부(0/1)와 예측확률의 제곱오차 평균으로 낮을수록 좋다.','',
            '학습 출전확률의 보정표(고정 5구간):','',
            '| 예측확률 구간 | 수 | 평균 예측확률 | 실제 출전율 |','|---|---:|---:|---:|']
    for row in d['calibration']['history']:
        a=f"{row['mean_probability']:.3f}" if row['n'] else '—'
        b=f"{row['observed_rate']:.3f}" if row['n'] else '—'
        lines.append(f"| {row['lower']:.1f}~{row['upper']:.1f} | {row['n']} | {a} | {b} |")
    lines+=['','보정표는 시간순 평가 예측을 합친 기술 통계로, 이 표를 사용해 다시 확률을 보정하지 않았다.','',
            '## 실제 출전자에 조건부인 예측','', '| 목표 | 기존 MAE | 학습 MAE | 차이 | 차이 95% 구간 |','|---|---:|---:|---:|---|']
    for t in ['gp','mpg','ppg']:
        a=s['conditional'][t]['baseline']['mae'];b=s['conditional'][t]['history']['mae'];c=ci[t+'_mae_history_minus_baseline']
        lines.append(f"| {t.upper()} | {a:.4f} | {b:.4f} | {b-a:+.4f} | {c[0]:+.4f} ~ {c[1]:+.4f} |")
    lines+=['','PPG는 예측 MPG만 바꾸고 기존 분당 득점을 유지했다. 실제 미래 MPG를 대입한 결과가 아니다.','',
            '## 미출전 포함 결합 예측','', '| 단계 | 기대 GP MAE | 시즌 출전분 MAE | 출전분 RMSE | 시즌 총득점 MAE |','|---|---:|---:|---:|---:|']
    stage_names={'baseline':'기존 p·g·m','new_p':'p만 학습','new_p_gp':'p·g 학습','full':'p·g·m 학습'}
    for k,m in s['stages'].items():lines.append(f"| {stage_names[k]} | {m['expected_gp']['mae']:.3f} | {m['minutes']['mae']:.3f} | {m['minutes']['rmse']:.3f} | {m['points']['mae']:.3f} |")
    lines+=['','p는 출전확률, g는 출전 시 GP, m은 출전 시 MPG다. 조건부 평균 곱은 공분산을 생략한 근사다. 가장 좋은 단계만 골라 주 연구 성공으로 바꾸지 않는다.','',
            '## 차이의 불확실성','', '| 비교 | 차이 | 선수 재학습 95% 구간 |','|---|---:|---|']
    for key,value in contrast(s).items():
        c=ci[key];lines.append(f'| {key} | {value:+.5f} | {c[0]:+.5f} ~ {c[1]:+.5f} |')
    lines+=['','음수는 학습 후보의 오차가 작다는 뜻이다. 0 포함은 개선 불확실을 뜻하며 동등성의 증거가 아니다.','',
            '## 시즌별 주 결과','', '| 시즌 | 학습 목표 시즌 | 출전확률 Brier 기존/과거율/학습 | MPG MAE 기존/학습 |','|---|---|---|---|']
    for f in d['evaluation']['folds']:
        z=f['metrics'];p=' / '.join(f"{z['p'][m]['brier']:.4f}" for m in ['baseline','prevalence','history']);v=' / '.join(f"{z['conditional']['mpg'][m]['mae']:.3f}" for m in ['baseline','history'])
        lines.append(f"| {f['year']} | {f['train_seasons']} | {p} | {v} |")
    lines+=['','## 표본','', '| 시즌 | 과거 이력 후보 | 출전 | 미출전 | 직전 공백 | 이력 없는 신규 출전 |','|---|---:|---:|---:|---:|---:|']
    for c in d['cohorts']:lines.append('| '+' | '.join(str(c[k]) for k in ['year','candidates','active','inactive','prior_gap','new_active'])+' |')
    lines+=['','## 과거 로스터 자료의 한계','',
            '과거 context payload는 source=OFFICIAL_PRESEASON_ROSTER와 known_at 날짜를 저장하지만, 이번 검사에서는 연결된 원 공지 URL/응답 경로를 확인하지 못했다. 날짜 문자열만으로 실제 그 시점에 알려졌던 로스터임을 보증할 수 없다. 조작 또는 미래 누수가 입증됐다는 뜻도 아니다. 주 실험은 연구용 GetContext 래퍼에서 빈 맥락을 반환한다. 과거 경기의 선수 구분과 현재 생년월일은 유지했으므로 완전한 역사적 버전 복원은 아니다.','',
            '| 시즌 | 날짜 조건 충족 맥락 | 후보 중 맥락 보유 | payload 내 원문 링크/경로 |','|---|---:|---:|---:|']
    for c in d['context_audit']:lines.append(f"| {c['year']} | {c['dated_context_rows']} | {c['history_candidates_with_context']} | {c['linked_original_notice_in_payload']} |")
    lines+=['','기존 로스터 포함 모델 참고 MAE(주 비교가 아님):','']
    for k,m in s['roster_reference'].items():lines.append(f"- {k}: {m['mae']:.4f}")
    lines+=['','## GP 출력 의미','',
            f"현재 Go ProjectedGP는 주석의 p×g와 달리 g를 반환한다. 미출전 포함 해당 출력 GP MAE는 {s['published_gp_all']['mae']:.3f}, 같은 모델의 p×g MAE는 {s['stages']['baseline']['expected_gp']['mae']:.3f}다. 이를 같은 예측량으로 혼용하지 않았다. 운영 필드는 이번에 변경하지 않았다.",'',
            '## 집단별 진단','', '| 집단 | 전체/출전 | Brier 기존/학습 | 기대 GP MAE 기존/전체학습 | 출전분 MAE 기존/전체학습 |','|---|---:|---|---|---|']
    for name,z in d['subgroups'].items():
        if not z:continue
        lines.append(f"| {name} | {z['n']}/{z['active_n']} | {z['p']['baseline']['brier']:.3f}/{z['p']['history']['brier']:.3f} | {z['stages']['baseline']['expected_gp']['mae']:.2f}/{z['stages']['full']['expected_gp']['mae']:.2f} | {z['stages']['baseline']['minutes']['mae']:.1f}/{z['stages']['full']['minutes']['mae']:.1f} |")
    lines+=['','하위집단은 기술 통계이며 별도 최적화·유의성 주장에 사용하지 않는다. 실제 출전 여부 집단은 사후 결과로서 예측 입력이 아니다.','',
            '## 이번 연구의 의미와 후속 우선순위','',
            '사전에 정한 출전확률 조건은 충족했다. 과거 출전량·공백·선수 구분을 이용한 확률 모형을 독립 시점 검증 후보로 유지한다. 조건부 GP 보정은 주 손실 MAE가 악화했고, MPG 보정은 평균 개선이 있어도 차이 구간에 0이 들어가므로 함께 도입할 근거는 부족하다.','',
            '확률만 학습한 단계의 기대 GP 오차 감소 구간은 0을 포함하지 않았지만, 시즌 출전분·총득점 개선 구간은 0을 포함한다. 따라서 출전확률과 기대 GP에서 얻은 근거를 득점 또는 팀 승수 개선으로 확대하지 않는다. 실제 미출전자 집단에서는 전체 결합 모델의 과대예측이 커지는 등 손실의 상충도 있다.','',
            '다음 검증은 이 확률 모형을 결과에 맞춰 재조정하는 대신, 실제 예측 시점의 확정 로스터·계약·복귀 정보와 출처를 보존하고 그 정보의 추가 가치를 평가하는 것이다. 미래 시즌의 후보 집합은 결과를 보기 전에 확정하고, 신인·신규 외국인은 별도 집합으로 포함해야 한다. 현재 전체 리그·팀 로스터를 완성한 모델은 아니다.','',
            '## 계속 조건 상세','',
            '출전확률은 두 기준 각각 Brier 2% 이상 개선·차이 구간 상한 <0·2/3시즌 개선을 요구했다. MPG는 MAE 2% 이상 개선·차이 구간 상한 <0·2/3시즌 개선·PPG 악화 2% 이내를 요구했다. 조건별 참/거짓은 results.json의 decision에 저장했다.','',
            '## 검증과 제한','',
            '- 입력·프로토콜·원본 DB 해시를 보존하고, 별도 DB 사본에서 연구용 Go 엔진을 실행했다. 운영 파라미터·코드 수정 없음.',
            '- 2,000회 선수 ID 재표집에서 로지스틱·GP·MPG 회귀를 다시 학습했다. 같은 선수의 모든 학습·평가 시즌에 같은 추출 가중치를 부여했다.',
            '- 현재 데이터는 사후 스냅샷이며 현재 모델 설정도 과거 결과에 노출되어 있다. 새 독립 홀드아웃이나 실제 당시 원자료 검증이 아니다.',
            '- 3개 평가 시즌, 고정 운영 모델, 팀·시즌 공통 충격 미반영, 다중비교 미보정의 탐색 연구다.',
            '- 출전 시간 합을 팀 200분에 맞추는 팀 모형은 이번에 학습하지 않았다. 확인 가능한 목표 로스터와 신인·교체 선수 자료 없이 팀 승수 개선을 주장하지 않는다.',
            '- 결과와 계속 조건을 본 뒤 특징·벌점을 바꾸지 않는다. 통과한 후보도 신규 시즌 원자료·예측 시점·모델·예측값을 고정해 검증해야 한다.','',
            '실행 코드: tools/analyze_opportunity_history.py / tools/opportunity_export/main.go. 입력, 전 예측·계수·보정표는 results.json 및 manifest에 보존한다.']
    (OUT/'출전기회_분해연구_결과.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    check_inputs();rows,cohorts,ctx=assemble();evaluation,cache=evaluate(rows)
    print('Chronological evaluation complete; bootstrap starting',flush=True)
    boot=bootstrap(rows,cache);rec=evaluation['predictions']
    sub={name:summary([r for r in rec if fn(r)]) for name,fn in {
        '직전 출전':lambda r:r['gap']==0,'직전 공백':lambda r:r['gap']>0,
        '과거 국내':lambda r:r['kind']=='0','과거 외국인':lambda r:r['kind']=='1','과거 아시아쿼터':lambda r:r['kind']=='2',
        '실제 출전':lambda r:r['actual']['active']>0,'실제 미출전':lambda r:r['actual']['active']==0}.items()}
    d=dict(created_at=datetime.now(timezone.utc).isoformat(),rows=rows,cohorts=cohorts,context_audit=ctx,
           evaluation=evaluation,bootstrap=boot,calibration=calibration(rec),subgroups=sub,decision=decisions(evaluation,boot))
    check_inputs();save('results.json',d);report(d)
    save('manifest.json',dict(created_at=datetime.now(timezone.utc).isoformat(),inputs_unchanged=True,
                             script_sha256=sha(Path(__file__)),executable_sha256=sha(ROOT/'tmp/opportunity_export.exe'),
                             artifacts={p.name:sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='manifest.json'}))
    print(json.dumps(dict(decision=d['decision'],pooled=evaluation['pooled'])),flush=True)

if __name__=='__main__':main()
