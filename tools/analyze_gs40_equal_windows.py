"""Equal 40-day windows for GS/40 persistence validation."""
from pathlib import Path
from datetime import date,timedelta,datetime,timezone
from collections import defaultdict
import json,math,hashlib
import numpy as np
import analyze_gs40_persistence as prior
import analyze_gs40_components as comp

ROOT=prior.ROOT
OUT=ROOT/'output/research_restart/gs40_equal_windows'
SOURCE=comp.m.ext.DB
TARGETS=prior.TARGETS
FEATURES=prior.FEATURES
B=1000;SEED=20260920

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,x):(OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def build(games,schedule):
    by=defaultdict(list)
    for r in games:by[(r['season'],r['player_id'])].append(r)
    rows=[];flow=[]
    for season in range(2018,2026):
        start=date.fromisoformat(schedule[season]['start'])
        windows=[(start+timedelta(days=1),start+timedelta(days=40)),
                 (start+timedelta(days=41),start+timedelta(days=80)),
                 (start+timedelta(days=81),start+timedelta(days=120))]
        count=dict(season=season,A_observed=0,A_under4=0,B_under4=0,eligible=0,C_absent=0,paired=0)
        for (s,pid),rs in sorted(by.items()):
            if s!=season:continue
            win=[[g for g in rs if lo.isoformat()<=g['game_date']<=hi.isoformat()] for lo,hi in windows]
            if not win[0]:continue
            count['A_observed']+=1
            if len(win[0])<4:count['A_under4']+=1;continue
            if len(win[1])<4:count['B_under4']+=1;continue
            count['eligible']+=1
            a,b=comp.aggregate(win[0]),comp.aggregate(win[1])
            c=comp.aggregate(win[2]) if win[2] else None
            features={}
            for target in TARGETS:
                va=a['gs'] if target=='gs' else a['group_rates'][target]
                vb=b['gs'] if target=='gs' else b['group_rates'][target]
                vc=None if c is None else c['gs'] if target=='gs' else c['group_rates'][target]
                h=(va*a['minutes']+vb*b['minutes'])/(a['minutes']+b['minutes'])
                features[target]=dict(A=va,B=vb,D=vb-va,H=h,C=vc)
            if c is None:count['C_absent']+=1
            else:count['paired']+=1
            rows.append(dict(season=season,player_id=pid,name=rs[-1]['player_name'],features=features,
                A_minutes=a['minutes'],B_minutes=b['minutes'],C_minutes=None if c is None else c['minutes'],
                A_gp=a['gp'],B_gp=b['gp'],C_gp=None if c is None else c['gp'],
                A_start=windows[0][0].isoformat(),A_end=windows[0][1].isoformat(),
                B_start=windows[1][0].isoformat(),B_end=windows[1][1].isoformat(),
                C_start=windows[2][0].isoformat(),C_end=windows[2][1].isoformat()))
        assert count['A_observed']==count['A_under4']+count['B_under4']+count['eligible']
        assert count['eligible']==count['C_absent']+count['paired']
        flow.append(count)
    return rows,flow

def summary(rows):
    out={}
    for name,group in [('all',rows),('no2019',[r for r in rows if r['season']!=2019]),('C100',[r for r in rows if r['C_minutes'] is not None and r['C_minutes']>=100])]:
        ev,_=prior.evaluate(group)
        out[name]=ev
    return out

def bootstrap(rows,cache):
    ids=sorted({r['player_id'] for r in rows});index={p:i for i,p in enumerate(ids)}
    weights=np.random.default_rng(SEED).multinomial(len(ids),np.ones(len(ids))/len(ids),size=B)
    den=np.zeros(B);num={t:{n:np.zeros(B) for n in FEATURES} for t in TARGETS}
    for fold in cache:
        wt=weights[:,[index[r['player_id']] for r in fold['train']]]
        we=weights[:,[index[r['player_id']] for r in fold['test']]]
        den+=we.sum(axis=1)
        for target,values in fold['targets'].items():
            for name,model in values['models'].items():
                for b in range(B):
                    p,_=prior.models.fit(model['x'],values['y'],model['z'],wt[b])
                    num[target][name][b]+=np.sum(we[b]*abs(p-values['yt']))
    out={}
    for target in TARGETS:
        vals={name:num[target][name]/den for name in FEATURES}
        out[target]={f'{a}_minus_{b}':np.quantile(vals[a]-vals[b],[.025,.975]).tolist()
                     for a,b in [('update','early'),('update','pooled'),('recent','early')]}
    return {'draws':B,'unit':'player shared weights with refit','unique_players':len(ids),'ci95':out}

def report(r):
    p=r['primary'];g=p['all']['pooled']['gs'];ci=r['bootstrap']['all']['ci95']['gs']
    lines=['# GS/40 동일 40일 구간 지속성 검증','',
        '작성일: 2026-09-14. 첫 번째·두 번째·세 번째 구간을 모두 40일로 맞춰 GS/40 변화의 지속성을 검증했다. 연구용 시간순 사후 분석이다.','',
        '## 설계','',
        'A=개막 후 1~40일, B=41~80일, C=81~120일이다. A와 B에서 각각 4경기 이상 출전한 선수를 선정하고 C에 한 경기라도 출전한 선수·시즌을 평가했다. 각 구간의 기록은 서로 겹치지 않는다. C 미출전은 0으로 넣지 않았다.',
        '초기 모델은 A, 최근 모델은 B, 누적 모델은 A·B 출전분 가중 평균 H, 변화 추가 모델은 A와 B-A를 입력으로 C의 같은 지표를 예측한다. 학습은 평가 시즌보다 앞선 시즌만 사용했다. 구성요소 모델은 탐색 목적이다.','',
        '| 시즌 | A 기록 | A 4경기 미만 | B 4경기 미만 | 평가 대상 | C 출전 | C 미출전 |','|---|---:|---:|---:|---:|---:|---:|']
    for f in r['flow']:lines.append('| '+str(f['season'])+' | '+' | '.join(str(f[k]) for k in ['A_observed','A_under4','B_under4','eligible','paired','C_absent'])+' |')
    lines+=['','2019년은 213경기 단축 시즌이다. 시즌별 선수 반복과 일정 차이를 독립 표본으로 취급하지 않는다.','',
        '## GS/40 결과','', '| 모델 | 평가 선수·시즌 | MAE | RMSE |','|---|---:|---:|---:|']
    names={'early':'초기 A 보정','recent':'최근 B 보정','pooled':'누적 H 보정','update':'A + 변화(B-A)'}
    for n,label in names.items():lines.append(f'| {label} | {g[n]["n"]} | {g[n]["mae"]:.3f} | {g[n]["rmse"]:.3f} |')
    lines += ['',f'변화 추가 - 초기 A MAE 차이: {g["update"]["mae"]-g["early"]["mae"]:+.3f}, 선수 단위 부트스트랩 95% 구간 {ci["update_minus_early"][0]:+.3f}~{ci["update_minus_early"][1]:+.3f}.',f'변화 추가 - 누적 H MAE 차이: {g["update"]["mae"]-g["pooled"]["mae"]:+.3f}, 구간 {ci["update_minus_pooled"][0]:+.3f}~{ci["update_minus_pooled"][1]:+.3f}.',f'최근 B 단독 - 초기 A MAE 차이: {g["recent"]["mae"]-g["early"]["mae"]:+.3f}, 구간 {ci["recent_minus_early"][0]:+.3f}~{ci["recent_minus_early"][1]:+.3f}.','',
        '## 구성요소 탐색','', '| 항목 | 초기 MAE | 변화 추가 MAE | 차이 | 95% 구간 |','|---|---:|---:|---:|---|']
    for target,label in comp.LABELS.items():
        v=p['all']['pooled'][target];d=v['update']['mae']-v['early']['mae'];q=r['bootstrap']['all']['ci95'][target]['update_minus_early'];lines.append(f'| {label} | {v["early"]["mae"]:.3f} | {v["update"]["mae"]:.3f} | {d:+.3f} | {q[0]:+.3f}~{q[1]:+.3f} |')
    lines+=['','## 기간 길이 민감도','', '| 분석 | 평가 수 | 초기 MAE | 누적 MAE | 변화 추가 MAE |','|---|---:|---:|---:|---:|']
    old=json.loads((prior.OUT/'results.json').read_text(encoding='utf-8'))
    for label,v in [('동일 40일(이번)',p['all']['pooled']),('기존 60·40·40',old['primary']['pooled'])]:lines.append(f'| {label} | {v["gs"]["early"]["n"] if "early" in v["gs"] else v["gs_single"]["n"]} | {v["gs"]["early"]["mae"] if "early" in v["gs"] else v["gs_single"]["mae"]:.3f} | {v["gs"]["pooled"]["mae"] if "pooled" in v["gs"] else v["history_single"]["mae"]:.3f} | {v["gs"]["update"]["mae"] if "update" in v["gs"] else v["history_recent"]["mae"]:.3f} |')
    lines+=['','기존 설계는 A가 60일, B·C가 40일이었다. 이번 표는 기간 길이를 맞춘 비교이지만, 두 분석은 평가 표본과 학습 표본이 달라 직접 우열을 판정하지 않는다.','',
        '## 민감도와 해석','', '| 조건 | 평가 수 | 초기 MAE | 누적 MAE | 변화 추가 MAE |','|---|---:|---:|---:|---:|']
    for label,key in [('전체','all'),('2019 제외','no2019'),('C 100분 이상 참고','C100')]:
        v=p[key]['pooled']['gs'];lines.append(f'| {label} | {v["early"]["n"]} | {v["early"]["mae"]:.3f} | {v["pooled"]["mae"]:.3f} | {v["update"]["mae"]:.3f} |')
    lines+=['','변화 추가 모델은 초기 기록보다 낮은 오차를 보일 수 있으나, 이득의 구간이 0을 포함하면 지속성을 확정하지 않는다. 누적 모델보다 변화 추가 모델이 좋다는 결과도 별도로 판단한다. 구성요소 결과는 다중비교 전 탐색 신호이며 GS 가중치 조정이나 RCR 보정에 사용하지 않는다.',
        '## 검증과 제한','',
        'A·B·C 경기 목록은 날짜 구간의 경계가 겹치지 않음을 확인했다. 원자료 감사에서 확인된 균형·0분 기록을 제외해도 산출 파이프라인을 다시 실행할 수 있는지 확인했다. 1,000회 선수 단위 재표집에서 학습·평가에 같은 선수 가중치를 적용했다.',
        '결과는 현재 고정 DB를 사용한 탐색 검증이다. 당시 공개된 데이터 버전까지 복원한 Point-in-Time 백테스트가 아니다. 관측 기간 내 역할 변화·상대·부상·팀 변경을 통제하지 않았다. C의 짧은 출전량으로 인한 미래 측정 잡음도 평가 오차에 포함된다.','',
        '## 판단','',
        '같은 길이의 구간으로 맞춰도 최근 변화가 이후 구간을 안정적으로 개선한다는 증거는 확정되지 않았다. 누적 GS/40은 기준선으로 유지하고, 변화량은 설명용 정보로 보류한다. 다음 연구는 동일한 구간에서 역할·출전시간 변화와 구성요소 변화의 관계를 검토한다.']
    (OUT/'GS40_동일40일_지속성검증.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    old=json.loads((prior.OUT/'results.json').read_text(encoding='utf-8'))
    prior_measure=json.loads((comp.m.OUT/'results.json').read_text(encoding='utf-8'))
    games,audit=comp.m.ext.load_and_audit();schedule={int(k):v for k,v in prior_measure['schedule'].items()}
    digest=sha(SOURCE)
    protocol=dict(time=datetime.now(timezone.utc).isoformat(),source_snapshot_sha256=digest,code_sha256=sha(Path(__file__)),
        helper_hashes={str(Path(x).relative_to(ROOT)):sha(Path(x)) for x in [prior.__file__,comp.__file__]},
        windows={'A':'days1-40','B':'days41-80','C':'days81-120'},min_games_A=4,min_games_B=4,
        models=FEATURES,bootstrap={'draws':B,'seed':SEED,'unit':'player','refit':True},primary='update-minus-early GS/40 MAE')
    save('protocol.json',protocol)
    rows,flow=build(games,schedule);primary=summary(rows)
    # Rebuild once from the same frozen inputs to verify deterministic flow counts.
    rows_repro,flow_repro=build(games,schedule)
    cache_results={};
    # Use the prior evaluator's cache for an exact player bootstrap per group.
    _,cache=prior.evaluate(rows)
    boot={'all':bootstrap(rows,cache)}
    bad={r['game_id'] for r in audit['balance_issues']+audit['zero_time_events']}
    clean,_=build([g for g in games if g['game_id'] not in bad],schedule)
    result=dict(protocol=protocol,schedule=schedule,flow=flow,rows=rows,primary=primary,bootstrap=boot,
        sensitivity={'all':primary['all'],'no2019':primary['no2019'],'C100':primary['C100']},
        excluded_games=sorted(bad),checks={'snapshot_unchanged':sha(SOURCE)==digest,
            'flow_reproduced':flow==flow_repro and len(rows)==len(rows_repro),
            'nonoverlapping_windows':all(x['A_end'] < x['B_start'] and x['B_end'] < x['C_start'] for x in rows),
            'clean_rows_built':len(clean)>0})
    assert all(result['checks'].values());save('results.json',result);report(result)
    save('manifest.json',{'protocol':protocol,'artifacts':{n:sha(OUT/n) for n in ['protocol.json','results.json','GS40_동일40일_지속성검증.md']}})
    print(json.dumps({'gs':primary['all']['pooled']['gs'],'ci':boot['all']['ci95']['gs'],'checks':result['checks']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
