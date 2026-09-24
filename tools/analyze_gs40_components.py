"""Exact additive attribution of fixed-calendar GS/40 changes (not causal)."""
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
import json,math
import numpy as np
import analyze_gs40_measurement as m

ROOT=m.ROOT
OUT=ROOT/'output/research_restart/gs40_components'
PREVIOUS=m.OUT/'results.json'
LABELS={'shooting':'득점·슈팅','reb':'리바운드','ast':'어시스트','stl':'스틸','blk':'블록','pf':'파울','tov':'턴오버'}
ATOMS={'points':'득점','made_adjustment':'야투 성공 조정','fg_miss':'야투 실패','ft_miss':'자유투 실패',
       'orb':'공격 리바운드','drb':'수비 리바운드','ast':'어시스트','stl':'스틸','blk':'블록','pf':'파울','tov':'턴오버'}
MEMBERS={'shooting':['points','made_adjustment','fg_miss','ft_miss'],'reb':['orb','drb'],
         **{k:[k] for k in ('ast','stl','blk','pf','tov')}}

def save(name,x):(OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def atomic(r):
    return dict(points=10*r['points'],made_adjustment=-3*r['fgm'],fg_miss=-7*(r['fga']-r['fgm']),
        ft_miss=-4*(r['fta']-r['ftm']),orb=7*r['orb'],drb=3*r['drb'],ast=7*r['ast'],
        stl=10*r['stl'],blk=7*r['blk'],pf=-4*r['pf'],tov=-10*r['tov'])

def aggregate(rs):
    mins=math.fsum(r['minutes_played'] for r in rs)
    totals={k:sum(atomic(r)[k] for r in rs)/10 for k in ATOMS}
    rates={k:40*v/mins for k,v in totals.items()}
    groups={k:sum(rates[a] for a in aa) for k,aa in MEMBERS.items()}
    actual=m.aggregate(rs)
    assert abs(sum(rates.values())-actual['gs'])<1e-10
    return dict(**actual,atomic_totals=totals,atomic_rates=rates,group_rates=groups)

def build(games,schedule):
    eligible,flow=m.build(games,schedule,False)
    byplayer=defaultdict(list)
    for g in games:byplayer[(g['season'],g['player_id'])].append(g)
    rows=[];max_error=0
    for e in eligible:
        rs=byplayer[(e['season'],e['player_id'])]
        past=[g for g in rs if g['game_date']<=e['cutoff']]
        future=[g for g in rs if e['cutoff']<g['game_date']<=e['future_end']]
        a=aggregate(past)
        row=dict(season=e['season'],player_id=e['player_id'],name=e['name'],day=e['day'],
            cutoff=e['cutoff'],future_end=e['future_end'],minute_bin=e['minute_bin'],observed=a,future=None)
        if future:
            b=aggregate(future)
            dg={k:b['group_rates'][k]-a['group_rates'][k] for k in LABELS}
            da={k:b['atomic_rates'][k]-a['atomic_rates'][k] for k in ATOMS}
            delta=b['gs']-a['gs'];size=sum(abs(v) for v in dg.values())
            error=abs(sum(dg.values())-delta);max_error=max(max_error,error)
            assert error<1e-10 and abs(sum(da.values())-delta)<1e-10
            cum=aggregate(past+future);weight=b['minutes']/(a['minutes']+b['minutes'])
            cumulative_delta=cum['gs']-a['gs']
            assert abs(cumulative_delta-weight*delta)<1e-10
            leaders=[k for k,v in dg.items() if abs(abs(v)-max(abs(x) for x in dg.values()))<1e-10]
            row.update(future=b,delta=delta,group_delta=dg,atomic_delta=da,gross_change=size,
                offset_fraction=1-abs(delta)/size if size>1e-10 else None,largest_groups=leaders,
                cumulative=cum,cumulative_delta=cumulative_delta,new_minutes_weight=weight,
                cumulative_group_delta={k:weight*v for k,v in dg.items()},future_game_ids=[g['game_id'] for g in future])
        rows.append(row)
    return rows,flow,max_error

def summary(rows,day):
    observed=[r for r in rows if r['day']==day]
    rr=[r for r in observed if r['future']]
    total=sum(r['gross_change'] for r in rr)
    groups={}
    for k in LABELS:
        v=[r['group_delta'][k] for r in rr]
        groups[k]=dict(mean_signed=float(np.mean(v)),mean_absolute=float(np.mean(np.abs(v))),
            absolute_movement_share=sum(abs(x) for x in v)/total,
            largest_fraction=sum((1/len(r['largest_groups'])) if k in r['largest_groups'] else 0 for r in rr)/len(rr))
    return dict(eligible=len(observed),paired=len(rr),no_future=len(observed)-len(rr),
        unique_players=len({r['player_id'] for r in rr}),groups=groups,
        atomic={k:dict(mean_signed=float(np.mean([r['atomic_delta'][k] for r in rr])),
            mean_absolute=float(np.mean([abs(r['atomic_delta'][k]) for r in rr]))) for k in ATOMS},
        aggregate_offset_fraction=1-sum(abs(r['delta']) for r in rr)/total,
        median_offset_fraction=m.med([r['offset_fraction'] for r in rr if r['offset_fraction'] is not None]),
        median_abs_delta=m.med([abs(r['delta']) for r in rr]),
        median_abs_cumulative_delta=m.med([abs(r['cumulative_delta']) for r in rr]),
        median_new_minutes_weight=m.med([r['new_minutes_weight'] for r in rr]))

def choose_examples(rows):
    pool=[r for r in rows if r['season']==2025 and r['day']==60 and r['future']
          and r['observed']['minutes']>=250 and r['future']['minutes']>=100]
    choices=[('상승 사례',max(pool,key=lambda r:r['delta'])),('하락 사례',min(pool,key=lambda r:r['delta']))]
    offset=[r for r in pool if abs(r['delta'])<=1]
    if offset:choices.append(('상쇄 사례',max(offset,key=lambda r:r['gross_change'])))
    return [dict(selection=label,**r) for label,r in choices]

def report(r):
    p=r['summary'];c=p['60']
    lines=['# GS/40 변화의 기록별 기여 분해','',
        '작성일: 2026-09-14. 총점 변화가 어느 박스스코어 항목에서 발생했는지 기존 수식으로 정확히 분해했다. 미래 예측이나 인과적 설명에 대한 검증은 아니다.','',
        '## 핵심 발견','',
        f'득점·슈팅은 7개 항목 묶음 중 절대 변화 총량의 {100*p["60"]["groups"]["shooting"]["absolute_movement_share"]:.1f}%~{100*p["100"]["groups"]["shooting"]["absolute_movement_share"]:.1f}%를 차지했다. 전체 항목의 상승·하락은 약 {100*c["aggregate_offset_fraction"]:.0f}% 상쇄됐다. 총점이 비슷해도 기록 구성은 달라질 수 있다.',
        '누적 GS/40 변화가 작은 데에는 과거와 새 기록을 출전시간 비율로 평균내는 효과도 있다. 기록별 분해와 새 구간의 변화를 함께 보아야 한다.','',
        '## 대상과 비교 구간','',
        '2018~2025의 기존 고정 사본과 같은 관측 시점을 사용했다. 개막+60일·100일까지 4경기 이상 출전한 선수를 선정하고, 각 관측일 다음 날부터 40일간의 기록과 비교했다. 이후 미출전자는 0점으로 넣지 않았다. 미래 출전시간에 따른 주 분석 제외는 없다.',
        '60일의 이후 구간은 61~100일, 100일의 이후 구간은 101~140일이다. 두 관측 시점의 결과는 같은 선수가 반복되므로 합쳐 독립 표본 수처럼 세지 않는다. 관측 시점은 고정했지만 원자료의 당시 공개 버전을 복원한 Point-in-Time 자료는 아니다.','',
        '| 시점 | 대상 선수-시즌 | 이후 출전 | 이후 미출전 |','|---|---:|---:|---:|']
    for day,v in p.items():lines.append(f'| {day}일 | {v["eligible"]} | {v["paired"]} | {v["no_future"]} |')
    lines+=['','## 분해 수식과 의미','',
        'GS = PTS + 0.4×FGM - 0.7×FGA - 0.4×(FTA-FTM) + 0.7×ORB + 0.3×DRB + 0.7×AST + STL + 0.7×BLK - 0.4×PF - TOV.',
        '야투 부분은 0.4×FGM - 0.7×FGA = -0.3×FGM - 0.7×(FGA-FGM)으로 다시 쓸 수 있다. 따라서 슈팅 항목을 득점, 야투 성공 조정, 야투 실패, 자유투 실패로 분해했다. 이는 가중치 변경이 아니다. 야투 성공 조정 -0.3을 성공의 전체 효과로 읽으면 안 된다. 성공 시 득점도 함께 변하기 때문이다.',
        '각 항목 C의 기여분은 40×[이후 구간 C 합계/이후 출전분 - 관측 구간 C 합계/관측 출전분]이다. 모든 항목의 기여분을 더하면 이후 GS/40 - 관측 GS/40과 정확히 같다. 이벤트 총횟수의 변화가 아니라 출전분당 빈도 변화에 가중치를 적용한 값이다.','',
        '| 묶음 | Game Score에 포함되는 항 |','|---|---|',
        '| 득점·슈팅 | PTS - 0.3×FGM - 0.7×야투 실패 - 0.4×자유투 실패 |',
        '| 리바운드 | 0.7×ORB + 0.3×DRB |',
        '| 어시스트 / 스틸 / 블록 | 0.7×AST / STL / 0.7×BLK |',
        '| 파울 / 턴오버 | -0.4×PF / -TOV |',
        '', '파울·턴오버·실패가 출전분당 줄어들면 해당 기여분은 양수다. 경기 맥락·상대·동료·전술이 반영된 기록 변화이며 기술 향상이나 승리 기여의 원인으로 해석하지 않는다.','',
        '## 리그 전체에서 많이 움직인 항목','',
        '아래 크기는 각 선수의 항목별 변화 절댓값을 평균한 값이다. 비중은 해당 항목의 절대 변화 합계 / 모든 7개 묶음의 절대 변화 합계다. 순변화 대비 기여율, 설명분산, 인과적 중요도가 아니며 묶는 방식과 기존 GS 가중치에 의존한다.',
        '', '| 항목 | 60일 평균 크기 | 60일 비중 | 100일 평균 크기 | 100일 비중 |','|---|---:|---:|---:|---:|']
    for k,label in LABELS.items():
        a=p['60']['groups'][k];b=p['100']['groups'][k]
        lines.append(f'| {label} | {a["mean_absolute"]:.3f} | {100*a["absolute_movement_share"]:.1f}% | {b["mean_absolute"]:.3f} | {100*b["absolute_movement_share"]:.1f}% |')
    lines+=['',f'전체 상쇄 비율(1 - 순변화 절댓값 합계 / 항목별 절대 변화 합계)은 60일 {100*p["60"]["aggregate_offset_fraction"]:.1f}%, 100일 {100*p["100"]["aggregate_offset_fraction"]:.1f}%다. 서로 다른 항목의 상승·하락이 상당 부분 상쇄된다.','',
        '## 슈팅 안쪽의 세부 변화','',
        '| 세부 항목 | 60일 평균 절대 변화 | 100일 평균 절대 변화 |','|---|---:|---:|']
    for k in MEMBERS['shooting']:
        lines.append(f'| {ATOMS[k]} | {p["60"]["atomic"][k]["mean_absolute"]:.3f} | {p["100"]["atomic"][k]["mean_absolute"]:.3f} |')
    lines+=['','이 표의 절댓값을 더하면 슈팅 묶음의 평균 절대 변화와 같지 않을 수 있다. 슈팅 내부에서도 득점·성공·실패 항목이 상쇄되기 때문이다.','',
        '## 누적 지수의 변화가 작아지는 이유','',
        '새 기록을 기존 기록에 합친 누적 GS/40의 변화 = [새 구간 출전분 / 전체 누적 출전분] × [새 구간 GS/40 - 기존 GS/40]. 이는 선형 비율의 정확한 항등식이며 모든 관측에서 확인했다.',
        f'개막+60일 대상 중 이후 출전한 {c["paired"]}개 선수-시즌에서 새 구간의 분 가중치 중앙값은 {c["median_new_minutes_weight"]:.3f}다. 새 구간과 이전 구간의 절대 차이 중앙값은 {c["median_abs_delta"]:.3f}, 누적치의 절대 변화 중앙값은 {c["median_abs_cumulative_delta"]:.3f}다. 중앙값끼리 곱한 값은 일반적으로 일치하지 않는다.',
        '앞선 연구의 누적 GS/40 변화가 작다는 결과에는 이렇게 과거 기록과 평균내는 구조적 완화가 포함된다. 그것만으로 새로운 구간의 경기력이 안정적이라고 판단할 수 없다.','',
        '## 선수별 예시','',
        '2025 시즌 60일 관측, 관측 250분 이상·이후 100분 이상인 선수 중 상승 최대·하락 최대를 선택했다. 상쇄 사례는 순변화 절댓값 1 이하 중 항목 변화 총량이 가장 큰 사례다. 가독성을 위한 사후 사례 선택이며 분석 근거 표본을 대체하지 않는다.','']
    for e in r['examples']:
        lines+=[f'### {e["selection"]}: {e["name"]} (ID {e["player_id"]})','',
            f'관측 마감 {e["cutoff"]}, 이후 구간 종료 {e["future_end"]}. 관측 {e["observed"]["gp"]}경기/{e["observed"]["minutes"]:.1f}분 → 이후 {e["future"]["gp"]}경기/{e["future"]["minutes"]:.1f}분. GS/40 {e["observed"]["gs"]:.3f} → {e["future"]["gs"]:.3f}, 차이 {e["delta"]:+.3f}.',
            '', '| 항목 | 기여분 |','|---|---:|']
        for k,label in LABELS.items():lines.append(f'| {label} | {e["group_delta"][k]:+.3f} |')
        lines+=['','반올림 전 기여분 합계가 전체 차이와 일치한다.','']
    lines+=['## 민감도와 검증','',
        '| 조건 | 60일 페어 | 슈팅 비중 | 100일 페어 | 슈팅 비중 |','|---|---:|---:|---:|---:|']
    for label,key in [('전체','main'),('2019 제외','no2019'),('표시된 3경기 제외','clean'),('이후 100분 이상 참고','future100')]:
        v=r['sensitivity'][key]
        lines.append(f'| {label} | {v["60"]["paired"]} | {100*v["60"]["groups"]["shooting"]["absolute_movement_share"]:.1f}% | {v["100"]["paired"]} | {100*v["100"]["groups"]["shooting"]["absolute_movement_share"]:.1f}% |')
    lines+=['',
        '이후 100분 조건은 짧은 미래 기록에 대한 민감도 확인만을 위한 사후 부분집합이며 실제 시점의 대상 선정 규칙이 아니다. 관측 분 구간별·시즌별 결과와 모든 선수의 세부 기여분은 results.json에 저장했다. 선수 반복을 무시한 유의성 검정은 수행하지 않았다.',
        f'검증: 원 수식과 재구성 수식의 경기 단위 일치, 기여분 합과 전체 차이 일치(최대 잔차 {r["checks"]["max_identity_error"]:.2e}), 누적 혼합 항등식, 기존 관측 시점 보고서의 표본·GS 재현, 고정 원자료 해시 불변을 확인했다.',
        '', '## 연구 판단','',
        '이번 산출물은 GS/40의 움직임을 기록별로 설명하는 근거다. 기존 지표보다 선수 가치를 더 잘 측정하거나 미래를 더 잘 예측한다는 증명은 아니다. 총점과 함께 슈팅·리바운드·창출·실책 등 세부 기여분을 보여주면 상승·하락 및 상쇄 양상을 구분할 수 있다.',
        '다음 단계는 동일한 분해를 유지한 채 어떤 변화가 다음 독립 구간에도 이어지는지, 어떤 변화가 출전 역할·상대·소표본과 함께 움직이는지를 확인하는 것이다. 이번 결과로 GS 가중치를 바꾸거나 RCR 자동 보정을 적용하지 않는다.']
    (OUT/'GS40_변화_기록별_기여분해.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    previous=json.loads(PREVIOUS.read_text(encoding='utf-8'))
    digest=m.sha(m.ext.DB)
    assert digest==previous['protocol']['snapshot_sha256']
    protocol=dict(time=datetime.now(timezone.utc).isoformat(),source_sha256=digest,previous_sha256=m.sha(PREVIOUS),
        script_sha256=m.sha(Path(__file__)),helpers={Path(f).name:m.sha(Path(f)) for f in [m.__file__,m.ext.__file__]},
        cuts=m.CUTS,horizon=m.HORIZON,min_past_games=4,grouping=MEMBERS,
        examples='2025 day60, past>=250min future>=100min; max rise, max fall, max gross change among abs net<=1',
        interpretation='Exact descriptive arithmetic; no causal or forecasting validation; no weight tuning.')
    save('protocol.json',protocol)
    games,audit=m.ext.load_and_audit()
    assert all(sum(atomic(g).values())==g['gs_tenths'] for g in games)
    schedule={int(k):v for k,v in previous['schedule'].items()}
    rows,flow,error=build(games,schedule)
    assert flow==previous['flow']
    old={(r['season'],r['player_id'],r['day']):r for r in previous['rows']}
    for r in rows:
        p=old[(r['season'],r['player_id'],r['day'])]
        assert abs(r['observed']['gs']-p['observed']['gs'])<1e-10
        if r['future']:assert abs(r['future']['gs']-p['future']['gs'])<1e-10
    bad={r['game_id'] for r in audit['balance_issues']+audit['zero_time_events']}
    clean,_,_=build([g for g in games if g['game_id'] not in bad],schedule)
    summarize=lambda rr:{str(d):summary(rr,d) for d in m.CUTS}
    primary=summarize(rows)
    result=dict(protocol=protocol,summary=primary,flow=flow,rows=rows,examples=choose_examples(rows),
        sensitivity=dict(main=primary,no2019=summarize([r for r in rows if r['season']!=2019]),
            clean=summarize(clean),future100=summarize([r for r in rows if r['future'] and r['future']['minutes']>=100])),
        by_minute_bin={b:summarize([r for r in rows if r['minute_bin']==b]) for b in ('<100','100-249','250-499','500+')},
        by_season={str(s):summarize([r for r in rows if r['season']==s]) for s in range(2018,2026)},
        checks=dict(max_identity_error=error,previous_reproduced=True,game_formula_identity=True,
            cumulative_mixture_identity=True,snapshot_unchanged=m.sha(m.ext.DB)==digest),excluded_games=sorted(bad))
    assert result['checks']['snapshot_unchanged']
    save('results.json',result);report(result)
    save('manifest.json',dict(protocol=protocol,artifacts={name:m.sha(OUT/name) for name in ['protocol.json','results.json','GS40_변화_기록별_기여분해.md']}))
    print(json.dumps(dict(summary=primary,examples=[dict(name=e['name'],delta=e['delta'],groups=e['group_delta']) for e in result['examples']],checks=result['checks']),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
