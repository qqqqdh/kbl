"""Post-hoc sensitivity checks of the frozen exploratory RCR pairs; no fitting."""
from pathlib import Path
import hashlib
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/rcr/exploratory_error_check'
SOURCE = OUT / 'results.json'
DIAGNOSTICS = ROOT / 'output/rcr/rcr_diagnostics.json'
raw = json.loads(SOURCE.read_text(encoding='utf-8'))
diag = json.loads(DIAGNOSTICS.read_text(encoding='utf-8'))
rows = raw['pairs']
assert len(rows) == 110 and len({r['player_id'] for r in rows}) == 110

def rank(x):
    values, inverse, counts = np.unique(x, return_inverse=True, return_counts=True)
    end = np.cumsum(counts)
    return ((2*end-counts+1)/2)[inverse]

def rho(x, y):
    return float(np.corrcoef(rank(x), rank(y))[0, 1])

def distribution(x):
    x = np.asarray(x, dtype=float)
    qs = np.quantile(x, [0,.05,.25,.5,.75,.95,1])
    return dict(n=len(x), unique_values=len(np.unique(x)),
        quantiles=dict(zip(['min','p05','p25','p50','p75','p95','max'],map(float,qs))),
        mean=float(x.mean()), sample_sd=float(x.std(ddof=1)), iqr=float(qs[4]-qs[2]),
        count_035_to_050=int(((x>=.35)&(x<=.5)).sum()))

x = np.array([r['score'] for r in rows])
h = np.array([r['H'] for r in rows])
assert np.allclose(x, np.exp(-h), rtol=1e-12, atol=1e-12)
assert np.array_equal(rank(x), rank((x-x.min())/(x.max()-x.min())))
top2 = sorted(range(len(rows)), key=lambda i: (-rows[i]['absolute_mpg_error'],rows[i]['player_id']))[:2]
keep2 = np.array([i for i in range(len(rows)) if i not in top2])
correlations = {}
loo_rows = []
for key in ['absolute_ppg_error','absolute_mpg_error']:
    y = np.array([r[key] for r in rows])
    baseline = rho(x,y)
    assert abs(baseline-raw['spearman'][key]['score']) < 1e-12
    one = []
    for i,r in enumerate(rows):
        keep = np.arange(len(rows)) != i
        value = rho(x[keep],y[keep]); one.append(value)
        loo_rows.append(dict(outcome=key, excluded_player_id=r['player_id'],
            excluded_name=r['name'], rho=value, change_from_full=value-baseline))
    worst = int(np.argmax(np.abs(np.array(one)-baseline)))
    correlations[key] = dict(full_n=len(rows),full_rho=baseline,
        without_two_largest_mpg_errors_n=len(keep2),
        without_two_largest_mpg_errors_rho=rho(x[keep2],y[keep2]),
        leave_one_out_rho_min=min(one),leave_one_out_rho_max=max(one),
        largest_single_deletion_change=dict(player_id=rows[worst]['player_id'],
            name=rows[worst]['name'],rho=one[worst],change=one[worst]-baseline),
        transformations=dict(minmax_to_0_1=rho((x-x.min())/(x.max()-x.min()),y),
            z_score=rho((x-x.mean())/x.std(ddof=1),y),
            H=rho(h,y),negative_H=rho(-h,y)))
    assert abs(correlations[key]['transformations']['negative_H']-baseline) < 1e-12

active_ids={r['player_id'] for r in rows}
all_scores=[r['score'] for r in diag['players'] if r['score'] is not None]
absent_scores=[r['score'] for r in diag['players'] if r['score'] is not None and r['player_id'] not in active_ids]
result = dict(scope=raw['scope'],analysis_type='Post-hoc descriptive sensitivity; not independent validation',
    exclusion_rule='Remove exactly the two largest actual absolute MPG errors among the 110 paired players; selected after seeing the chart. Not a data-cleaning rule.',
    excluded_two=[rows[i] for i in top2],correlations=correlations,
    score_distributions=dict(paired_110=distribution(x),all_scoreable_156=distribution(all_scores),
        no_target_appearance_46=distribution(absent_scores)),
    limitations=raw['limitations']+[
        'Neither single nor two-case deletion establishes population validity.',
        'A narrow numeric scale is distinct from population range restriction or measurement error.',
        'No corrections for range restriction applied; outcomes unavailable for absent players.',
        'Design-exposed results remain exploratory; lack of correlation is not proof of no utility.'],
    source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [SOURCE,DIAGNOSTICS]},
    leave_one_out_details=loo_rows)
(OUT/'robustness_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

lines=['# RCR 탐색 결과의 민감도 확인','',
    '대상: 기존 연구용 참고 구현의 2025 시즌 점수와 실제 오차가 모두 있는 110명. 운영 모델이나 보정 파라미터는 변경하지 않았다.',
    '이 시즌은 설계에 이미 사용됐다. 아래 결과는 사후 탐색이며 독립 검증 또는 무효성의 증명이 아니다.','',
    '## 큰 MPG 오차 두 명 제외','',
    '산점도를 본 뒤 정한 민감도 분석이다. 오류 자료로 판정하거나 주 분석에서 영구 제외하는 작업이 아니다.','',
    '| 선수 | ID | RCR | MPG 절대오차 |','|---|---|---:|---:|']
for i in top2:
    r=rows[i];lines.append(f"| {r['name']} | {r['player_id']} | {r['score']:.6f} | {r['absolute_mpg_error']:.6f} |")
lines+=['','| 오차 | 전체 110명 rho | 동일 두 명 제외 108명 rho | 한 명씩 제외한 rho 범위 |','|---|---:|---:|---:|']
for key,c in correlations.items():
    lines.append(f"| {key} | {c['full_rho']:+.6f} | {c['without_two_largest_mpg_errors_rho']:+.6f} | {c['leave_one_out_rho_min']:+.6f} ~ {c['leave_one_out_rho_max']:+.6f} |")
lines+=['','## 점수 분포','', '| 집단 | N | 최솟값 | 25% | 중앙값 | 75% | 최댓값 | 표준편차 |','|---|---:|---:|---:|---:|---:|---:|---:|']
for label,s in result['score_distributions'].items():
    q=s['quantiles'];lines.append(f"| {label} | {s['n']} | {q['min']:.6f} | {q['p25']:.6f} | {q['p50']:.6f} | {q['p75']:.6f} | {q['max']:.6f} | {s['sample_sd']:.6f} |")
lines+=['','110명의 점수는 모두 서로 다르다. 0~1 재척도화, 표준점수화, -H 변환 후 스피어만 상관은 동일했다. H 자체와의 상관은 부호만 반대다.',
    '숫자 범위를 늘리는 것만으로 순위 진단력은 좋아지지 않는다. 실제 선수군 선택이나 측정오차로 인한 신호 제한 가능성은 별도 연구가 필요하다.',
    '미출전 선수 46명은 경기당 실적을 0으로 대입하지 않았다. 이들의 점수 분포만 비교했으며 오차 상관은 계산하지 않았다.','',
    '세부 수치, 입력 파일 해시, 110회 단일 제외 결과는 robustness_results.json에 있다.']
(OUT/'RCR_민감도_확인.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ['leave_one_out_details','limitations','source_sha256']},ensure_ascii=False,indent=2))
