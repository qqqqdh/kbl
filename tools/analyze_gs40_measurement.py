"""Fixed-calendar GS/40 measurement stability; research only."""
from pathlib import Path
from collections import defaultdict
from datetime import date, timedelta, datetime, timezone
import json, hashlib, sqlite3, math
import numpy as np
import analyze_gs40_extended as ext

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/gs40_measurement'
B=1000
SEED=20260918
CUTS=(60,100)
HORIZON=40

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,obj): (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def med(v): return float(np.median(v)) if len(v) else None
def bucket(m): return '<100' if m<100 else '100-249' if m<250 else '250-499' if m<500 else '500+'

def aggregate(rs):
    m=math.fsum(r['minutes_played'] for r in rs)
    g=math.fsum(r['gs_tenths']/10 for r in rs)
    p=sum(r['points'] for r in rs)
    return dict(gp=len(rs),minutes=m,gs=40*g/m,pts40=40*p/m,mpg=m/len(rs))

def bands(rs,seed):
    """Circular appearance-block percentile bands, not calibrated future CIs."""
    n=len(rs);values=np.array([[r['gs_tenths']/10,r['points'],r['minutes_played']] for r in rs])
    result={}
    for block in (1,2,3):
        rng=np.random.default_rng(seed+block)
        starts=rng.integers(0,n,size=(B,math.ceil(n/block)))
        idx=((starts[:,:,None]+np.arange(block))%n).reshape(B,-1)[:,:n]
        sums=values[idx].sum(axis=1)
        result[str(block)]={}
        for col,key in [(0,'gs'),(1,'pts40')]:
            q=np.quantile(40*sums[:,col]/sums[:,2],[.025,.975])
            result[str(block)][key]=dict(low=float(q[0]),high=float(q[1]),width=float(q[1]-q[0]))
    return result

def build(games,schedule,compute_bands=True):
    grouped=defaultdict(list)
    for r in games:grouped[(r['season'],r['player_id'])].append(r)
    rows=[];flow=[]
    for year in range(2018,2026):
        start=date.fromisoformat(schedule[year]['start'])
        for day in CUTS:
            cutoff=(start+timedelta(days=day)).isoformat()
            end=(start+timedelta(days=day+HORIZON)).isoformat()
            assert end<=schedule[year]['end'],(year,end)
            count=dict(season=year,day=day,cutoff=cutoff,future_end=end,observed=0,under4=0,eligible=0,paired=0,no_future=0)
            for (s,pid),rs in sorted(grouped.items()):
                if s!=year:continue
                past=[r for r in rs if r['game_date']<=cutoff]
                if not past:continue
                count['observed']+=1
                if len(past)<4:count['under4']+=1;continue
                count['eligible']+=1
                future=[r for r in rs if cutoff<r['game_date']<=end]
                a=aggregate(past);f=aggregate(future) if future else None
                row=dict(season=year,player_id=pid,name=past[-1]['player_name'],day=day,cutoff=cutoff,
                    future_end=end,observed=a,future=f,minute_bin=bucket(a['minutes']),past_game_ids=[r['game_id'] for r in past])
                if compute_bands:
                    seed=SEED+int(hashlib.sha256(f'{year}/{pid}/{day}'.encode()).hexdigest()[:8],16)
                    row['bands']=bands(past,seed)
                if f:count['paired']+=1
                else:count['no_future']+=1
                rows.append(row)
            assert count['observed']==count['eligible']+count['under4']
            assert count['eligible']==count['paired']+count['no_future']
            flow.append(count)
    return rows,flow

def summaries(rows):
    out=[]
    for day in CUTS:
        for bin_ in ['<100','100-249','250-499','500+']:
            rr=[r for r in rows if r['day']==day and r['minute_bin']==bin_]
            paired=[r for r in rr if r['future']]
            item=dict(day=day,bin=bin_,n=len(rr),paired=len(paired),no_future=len(rr)-len(paired),
                median_gp=med([r['observed']['gp'] for r in rr]),median_future_minutes=med([r['future']['minutes'] for r in paired]))
            for key in ('gs','pts40'):
                errors=[abs(r['future'][key]-r['observed'][key]) for r in paired]
                item[key]=dict(median_abs_future_difference=med(errors),mae=float(np.mean(errors)) if errors else None,
                    widths={str(b):med([r['bands'][str(b)][key]['width'] for r in rr]) for b in (1,2,3)})
            out.append(item)
    return out

def longitudinal(rows):
    groups=defaultdict(dict)
    for r in rows:groups[(r['season'],r['player_id'])][r['day']]=r
    pairs=[(v[60],v[100]) for v in groups.values() if 60 in v and 100 in v]
    changed=[(a,b) for a,b in pairs if b['observed']['gp']>a['observed']['gp']]
    result=dict(n_pairs=len(pairs),new_games=len(changed),unchanged_games=len(pairs)-len(changed))
    for key in ('gs','pts40'):
        ratios=[b['bands']['2'][key]['width']/a['bands']['2'][key]['width'] for a,b in changed if a['bands']['2'][key]['width']>0]
        result[key]=dict(nonzero_width_pairs=len(ratios),median_width_ratio=med(ratios),
            fraction_narrower=float(np.mean(np.array(ratios)<1)),
            median_abs_score_change=med([abs(b['observed'][key]-a['observed'][key]) for a,b in changed]))
    result['median_added_minutes']=med([b['observed']['minutes']-a['observed']['minutes'] for a,b in changed])
    return result

def sensitivity(rows):
    return {str(day):dict(n=sum(r['day']==day for r in rows),paired=sum(r['day']==day and r['future'] is not None for r in rows),
        gs_mae=float(np.mean([abs(r['future']['gs']-r['observed']['gs']) for r in rows if r['day']==day and r['future']]))) for day in CUTS}

def report(result):
    l=result['longitudinal']; rows=result['summary']
    lines=['# GS/40 관측 시점 고정 측정 연구','',
        '작성일: 2026-09-14. 최소 출전시간을 최적화하는 대신, 관측량이 늘 때 같은 선수의 수치와 추정 범위가 어떻게 바뀌는지 확인했다. 연구용 탐색 분석이다.','',
        '## 관측 시점과 대상','',
        '2018~2025 각 시즌의 실제 개막일에 60일·100일을 더한 날짜를 관측 시점으로 고정했다. 해당 날짜를 포함한 누적 기록만 입력에 사용했다. 이후 40일은 현재 시점 다음 날부터 끝 날짜까지이며 선수별 마지막 출전일이나 시즌 종료 후 경기 수로 분할하지 않았다.',
        '관측일까지 실제 출전 4경기 이상인 모든 선수를 포함했다. 4경기는 계산 가능성에 관한 연구용 조건이며 신뢰도 보장 기준이 아니다. 미출전·0분 행은 GS/40 집계에 포함하지 않는다. 향후 미출전자를 0점으로 넣지 않고 추적 불가로 집계했다. 향후 출전시간에 따른 제외는 없으므로 짧은 미래 기록 자체의 잡음도 결과에 포함된다.',
        '원자료는 이미 감사한 고정 사본이다. 당시 공개된 버전까지 복원한 Point-in-Time 자료는 아니다. 부상·이적·대표팀·시즌별 일정 변화도 통제하지 않았다.','',
        '| 관측 시점 | 관측 선수 기록 | 4경기 미만 | 분석 대상 | 이후 출전 | 이후 미출전 |','|---|---:|---:|---:|---:|---:|']
    for d in CUTS:
        ff=[f for f in result['flow'] if f['day']==d]
        lines.append(f'| 개막+{d}일 | '+ ' | '.join(str(sum(f[k] for f in ff)) for k in ['observed','under4','eligible','paired','no_future'])+' |')
    lines+=['','## 계산식과 추정 범위','',
        'GS/40 = 40 × 출전한 경기들의 Game Score 합계 / 같은 경기들의 출전시간 합계. 경기별 GS/40을 단순 평균하지 않았다. PTS/40도 동일한 방식으로 득점 합계에서 산출했다.',
        '관측 경기 순서를 유지한 2경기 원형 블록을 복원추출해 원래 경기 수만큼 구성하고, 비율을 1,000회 다시 계산했다. 하위 2.5%~상위 97.5%를 탐색적 재표집 범위로 기록한다. 마지막과 첫 경기를 연결하는 가정, 일정한 역할·분포 가정, 적은 표본에 대한 한계가 있다. 1경기·3경기 블록도 함께 계산했다.',
        '이 범위는 반복 표집에 따른 민감도를 나타내며 보장된 95% 신뢰구간, 선수의 진짜 실력 구간, 미래 성적의 예측구간으로 사용하지 않는다. 이후 40일 수치와의 차이는 관측 잡음·미래 잡음·실제 변화가 합쳐진 값이다. 그 차이를 순수 측정오차라고 부르지 않는다.',
        '방법 참고: [Axel Gandy, Bootstrap 강의의 종속 자료·블록 재표집](https://www.ma.ic.ac.uk/~agandy/teaching/ltcc/lecture4_201415.pdf). 일반 방법 참고이며 이번 KBL 구간의 보장 근거는 아니다.','',
        '## 현재 출전량별 결과','',
        '너비는 상한-하한의 중앙값이다. 미래 차이는 이후 출전한 선수만의 절대 차이 중앙값이다. 구간별 선수 구성이 달라 분 증가의 인과효과로 해석하지 않는다.','',
        '| 시점 | 현재 분 | 대상/추적 | GS 너비 | PTS 너비 | GS 미래 차이 |','|---|---|---:|---:|---:|---:|']
    for r in rows:
        def fmt(v):return '-' if v is None else f'{v:.2f}'
        lines.append(f'| {r["day"]}일 | {r["bin"]} | {r["n"]}/{r["paired"]} | {fmt(r["gs"]["widths"]["2"])} | {fmt(r["pts40"]["widths"]["2"])} | {fmt(r["gs"]["median_abs_future_difference"])} |')
    lines+=['','## 같은 선수의 누적 관측 비교','',
        f'두 시점에 모두 포함된 선수-시즌은 {l["n_pairs"]}개이며, 새 경기가 추가된 {l["new_games"]}개를 비교했다. 출전시간 증가 중앙값은 {l["median_added_minutes"]:.1f}분이다. 두 시점에 계속 관측 가능한 선수에 조건부인 비교이며 탈락 선수를 대표하지 않는다.',
        f'GS 재표집 범위의 100일/60일 너비 비율 중앙값은 {l["gs"]["median_width_ratio"]:.3f}, 범위가 좁아진 비율은 {100*l["gs"]["fraction_narrower"]:.1f}%다. 누적 GS/40 자체의 절대 변화 중앙값은 {l["gs"]["median_abs_score_change"]:.2f}다.',
        f'PTS/40 너비 비율 중앙값은 {l["pts40"]["median_width_ratio"]:.3f}다. 단순 득점 지표와 비교한 안정성만으로 어느 지표가 선수 가치를 더 잘 측정한다고 판단할 수 없다.','',
        '## 민감도와 재현성','',
        '| 조건 | 60일 GS 차이 MAE | 100일 GS 차이 MAE |','|---|---:|---:|']
    for label,key in [('전체','main'),('2019 제외','no2019'),('표시된 3경기 제외','clean')]:
        v=result['sensitivity'][key];lines.append(f'| {label} | {v["60"]["gs_mae"]:.3f} | {v["100"]["gs_mae"]:.3f} |')
    lines+=['',
        '표시된 3경기는 팀 합계 불일치 2경기와 0분·자유투 시도 기록 1경기다. 원자료의 이벤트를 수정하지 않고 경기 전체를 제외한 뒤 누적량·대상 선정을 재계산했다. 블록 길이별 전체 표, 선수별 결과, 정확한 날짜와 제외 흐름은 results.json에 보존했다. 새 시즌이 아닌 고정된 과거 8시즌에 대한 탐색 결과다.','',
        '## 이전 보고서 정정과 다음 판단','',
        '최소 출전시간 보고서의 100분 기준 차이 구간은 -0.224~-0.042로 0을 포함하지 않는다. 네 기준이 모두 0을 포함한다는 문장을 정정했다. 회귀계수는 고정하지 않았고 구조·설정만 유지한 채 기준과 연도마다 재학습했다. 표본별 MAE는 기준이 높아질수록 실제로 낮아졌지만, 서로 다른 선수 집합이므로 최적 출전시간을 입증하지 않는다.',
        '500분을 검증된 최소 신뢰 기준으로 채택하지 않는다. 앞으로 GS/40에는 관측 날짜·출전 경기 수·누적 분·탐색적 범위를 함께 기록하고, 관측량만으로 설명되지 않는 역할 변화와 득점 외 구성요소의 의미를 연구한다. 이번 분석에서 새로운 회귀 보정이나 지표 가중치를 학습하지 않았다.',
        '이후 연구는 먼저 동일 관측 시점에서 역할 변화 및 구성요소별 변화가 미래 차이를 어떻게 설명하는지 확인하고, 예측구간을 만들 경우 별도의 시간순 보정·검증 절차로 넘어간다.']
    (OUT/'GS40_관측시점고정_측정연구.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    digest=sha(ext.DB)
    protocol=dict(time=datetime.now(timezone.utc).isoformat(),cuts=CUTS,horizon_days=HORIZON,min_observed_games=4,
        source_snapshot=str(ext.DB.relative_to(ROOT)),snapshot_sha256=digest,code_sha256=sha(Path(__file__)),
        helpers={str(p.relative_to(ROOT)):sha(p) for p in [Path(ext.__file__),ROOT/'tools/analyze_gs40_model_comparison.py']},
        bootstrap=dict(draws=B,seed=SEED,block_sizes=[1,2,3],primary_block=2),
        limitations='Exploratory fixed-calendar retrospective analysis; no historical data vintage, no calibrated confidence guarantee.')
    save('protocol.json',protocol)
    games,audit=ext.load_and_audit()
    with sqlite3.connect(ext.DB.as_uri()+'?mode=ro',uri=True) as c:
        schedule={s:dict(start=a,end=b) for s,a,b in c.execute('select season,min(game_date),max(game_date) from games where season between 2018 and 2025 group by season')}
    rows,flow=build(games,schedule)
    bad={r['game_id'] for r in audit['balance_issues']+audit['zero_time_events']}
    clean,cleanflow=build([r for r in games if r['game_id'] not in bad],schedule,False)
    result=dict(protocol=protocol,schedule=schedule,flow=flow,summary=summaries(rows),longitudinal=longitudinal(rows),
        rows=rows,sensitivity=dict(main=sensitivity(rows),no2019=sensitivity([r for r in rows if r['season']!=2019]),clean=sensitivity(clean)),
        clean_flow=cleanflow,excluded_games=sorted(bad),unique_players=len({r['player_id'] for r in rows}),
        checks=dict(snapshot_unchanged=sha(ext.DB)==digest,raw_fields_match=audit['field_mismatches']==0))
    assert all(result['checks'].values())
    save('results.json',result);report(result)
    save('manifest.json',dict(protocol=protocol,artifacts={p.name:sha(p) for p in OUT.iterdir() if p.suffix in ('.json','.md') and p.name!='manifest.json'}))
    print(json.dumps({k:result[k] for k in ['summary','longitudinal','sensitivity','unique_players','checks']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
