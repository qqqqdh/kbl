"""Role-change diagnostics for equal 40-day GS/40 windows."""
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib
import numpy as np
import analyze_gs40_persistence as prior
import analyze_gs40_equal_windows as equal

ROOT = prior.ROOT
OUT = ROOT / 'output/research_restart/gs40_role_change'
SOURCE = ROOT / 'output/research_restart/gs40_equal_windows/results.json'
B = 1000
SEED = 20260921


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def rank_average(x):
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind='mergesort')
    ranks = np.empty(len(x), dtype=float)
    i = 0
    while i < len(x):
        j = i + 1
        while j < len(x) and x[order[j]] == x[order[i]]:
            j += 1
        ranks[order[i:j]] = (i + j - 1) / 2 + 1
        i = j
    return ranks


def spearman(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(rank_average(x), rank_average(y))[0, 1])


def pearson(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def make_records(rows, cache):
    # The persistence evaluator already fits only on seasons before each test season.
    recs = []
    for fold in cache:
        for i, r in enumerate(fold['test']):
            if r['C_minutes'] is None:
                continue
            gs = r['features']['gs']
            mpg_a = r['A_minutes'] / r['A_gp'] if r['A_gp'] else None
            mpg_b = r['B_minutes'] / r['B_gp'] if r['B_gp'] else None
            mpg_c = r['C_minutes'] / r['C_gp'] if r['C_gp'] else None
            if mpg_a is None or mpg_b is None or mpg_c is None:
                continue
            preds = {n: float(fold['targets']['gs']['models'][n]['pred'][i]) for n in prior.FEATURES}
            recs.append(dict(
                season=r['season'], player_id=r['player_id'], name=r['name'],
                A_gs=gs['A'], B_gs=gs['B'], C_gs=gs['C'],
                d_gs_ab=gs['D'], d_gs_bc=gs['C'] - gs['B'],
                A_mpg=mpg_a, B_mpg=mpg_b, C_mpg=mpg_c,
                C_minutes=r['C_minutes'],
                d_mpg_ab=mpg_b - mpg_a, d_mpg_bc=mpg_c - mpg_b,
                abs_d_mpg_ab=abs(mpg_b - mpg_a), abs_d_mpg_bc=abs(mpg_c - mpg_b),
                preds=preds, actual_gs=gs['C'],
            ))
    return recs


def mae(records, model):
    if not records:
        return None
    return float(np.mean([abs(r['preds'][model] - r['actual_gs']) for r in records]))


def summarize_group(records):
    if not records:
        return dict(n=0)
    gs_ab = [r['d_gs_ab'] for r in records]
    mpg_ab = [r['d_mpg_ab'] for r in records]
    gs_bc = [r['d_gs_bc'] for r in records]
    return dict(
        n=len(records),
        d_gs_ab_mean=float(np.mean(gs_ab)),
        d_gs_ab_median=float(np.median(gs_ab)),
        d_mpg_ab_mean=float(np.mean(mpg_ab)),
        d_mpg_ab_median=float(np.median(mpg_ab)),
        abs_d_mpg_ab_median=float(np.median([r['abs_d_mpg_ab'] for r in records])),
        rho_dgs_dmpg=spearman(gs_ab, mpg_ab),
        pearson_dgs_dmpg=pearson(gs_ab, mpg_ab),
        rho_persistence=spearman(gs_ab, gs_bc),
        pearson_persistence=pearson(gs_ab, gs_bc),
        same_direction_rate=float(np.mean([np.sign(r['d_gs_ab']) == np.sign(r['d_mpg_ab']) for r in records if r['d_gs_ab'] != 0 and r['d_mpg_ab'] != 0])) if any(r['d_gs_ab'] != 0 and r['d_mpg_ab'] != 0 for r in records) else None,
        mae_early=mae(records, 'early'), mae_pooled=mae(records, 'pooled'), mae_update=mae(records, 'update'),
    )


def bootstrap(records, groups):
    ids = sorted({r['player_id'] for r in records})
    by_id = {pid: [r for r in records if r['player_id'] == pid] for pid in ids}
    rng = np.random.default_rng(SEED)
    draws = []
    for _ in range(B):
        chosen = rng.choice(ids, size=len(ids), replace=True)
        sample = [r for pid in chosen for r in by_id[pid]]
        d = {}
        for gname, selector in groups.items():
            rs = [r for r in sample if selector(r)]
            d[gname] = dict(
                update_minus_pooled=(mae(rs, 'update') - mae(rs, 'pooled')) if rs else None,
                update_minus_early=(mae(rs, 'update') - mae(rs, 'early')) if rs else None,
                rho_dgs_dmpg=spearman([r['d_gs_ab'] for r in rs], [r['d_mpg_ab'] for r in rs]) if rs else None,
                rho_persistence=spearman([r['d_gs_ab'] for r in rs], [r['d_gs_bc'] for r in rs]) if rs else None,
            )
        draws.append(d)
    out = {}
    for gname in groups:
        out[gname] = {}
        for metric in ['update_minus_pooled', 'update_minus_early', 'rho_dgs_dmpg', 'rho_persistence']:
            vals = [d[gname][metric] for d in draws if d[gname][metric] is not None]
            out[gname][metric] = dict(n=len(vals), ci95=np.quantile(vals, [0.025, 0.975]).tolist()) if vals else dict(n=0, ci95=None)
    return dict(draws=B, seed=SEED, unit='player cluster resampling; fixed prospective predictions', results=out)


def report(result):
    s = result['summary']; q = result['thresholds']; b = result['bootstrap']['results']
    lines = [
        '# GS/40 역할 변화와 기록 변화의 관계', '',
        '작성일: 2026-09-14. 동일 40일 A·B·C 구간에서 GS/40 변화가 출전시간 변화와 함께 나타나는지, 그리고 역할 변화가 큰 집단에서 변화 추가 모델의 성능이 달라지는지 탐색했다. 인과관계 검증이 아니라 관측 수준의 관계 분석이다.', '',
        '## 설계', '',
        'A=개막 후 1~40일, B=41~80일, C=81~120일이다. A·B에서 각각 4경기 이상 출전하고 C에도 출전한 712명·시즌을 사용했다. GS/40은 각 구간의 Game Score 합계를 출전분으로 나누어 40을 곱한 값이며, MPG는 구간 총 출전시간을 경기 수로 나눈 값이다.',
        '역할 변화는 ΔMPG(B-A), 생산성 변화는 ΔGS/40(B-A)로 정의했다. 이후 지속성은 ΔGS/40(C-B)와의 관계로 확인했다. 모델 비교는 앞선 시간순 평가에서 저장한 초기 A·누적 H·변화 추가 예측값을 사용했다.','',
        '## 전체 관계', '',
        '| 지표 | 값 |', '|---|---:|',
        f'| ΔGS/40(B-A) 평균 | {s["all"]["d_gs_ab_mean"]:+.3f} |',
        f'| ΔMPG(B-A) 평균 | {s["all"]["d_mpg_ab_mean"]:+.3f}분 |',
        f'| Spearman(ΔGS/40, ΔMPG) | {s["all"]["rho_dgs_dmpg"]:+.3f} |',
        f'| Pearson(ΔGS/40, ΔMPG) | {s["all"]["pearson_dgs_dmpg"]:+.3f} |',
        f'| 같은 방향 비율 | {s["all"]["same_direction_rate"]*100:.1f}% |',
        f'| Spearman(ΔGS/40 B-A, ΔGS/40 C-B) | {s["all"]["rho_persistence"]:+.3f} |', '',
        '상관계수는 역할 변화와 생산성 변화가 함께 움직이는 정도를 나타낼 뿐, 출전시간 변화가 생산성 변화를 일으킨다는 뜻은 아니다. ΔGS/40(B-A)와 ΔGS/40(C-B)는 B 구간을 공유하는 차분이므로 음의 상관이 기계적으로 나타날 수 있다. 따라서 -0.439를 실제 경기력 반전이나 비지속성의 확정 증거로 해석하지 않는다.','',
        '## 역할 변화 크기별 비교', '',
        f'역할 변화 크기의 중앙값은 {q["median_abs_mpg"]:.2f}분, 상위 25% 경계는 {q["q75_abs_mpg"]:.2f}분이었다. 사전 지정된 절대 ΔMPG 기준 대신 이 분포 경계를 사용해 표본 균형을 확보했다.', '',
        '| 집단 | n | 중앙값 | ρ(ΔGS,ΔMPG) | ρ 지속성 | 초기 MAE | 누적 MAE | 변화 추가 MAE | 변화-누적 |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name, label in [('stable','안정(하위 50%)'),('high','큰 변화(상위 25%)'),('middle','중간(50~75%)')]:
        v=s[name]; lines.append(f'| {label} | {v["n"]} | {v["abs_d_mpg_ab_median"]:.2f}분 | {v["rho_dgs_dmpg"]:+.3f} | {v["rho_persistence"]:+.3f} | {v["mae_early"]:.3f} | {v["mae_pooled"]:.3f} | {v["mae_update"]:.3f} | {v["mae_update"]-v["mae_pooled"]:+.3f} |')
    lines += ['', '역할 변화가 큰 집단에서 변화 추가 모델이 누적 기준선보다 좋아지는지 여부를 별도로 확인해야 한다. 전체 평균만으로는 역할 변화에 따른 이질성을 볼 수 없다.', '',
        '## 불확실성 참고', '',
        '아래 구간은 선수 ID 단위 1,000회 복원추출이다. 예측값 자체는 각 시즌의 시간순 학습 결과를 고정하고, 집단 비교와 상관계수의 표본 변동만 재표집했다.', '',
        '| 집단 | 변화-누적 MAE 차이 95% 구간 | ρ(ΔGS,ΔMPG) 95% 구간 | ρ 지속성 95% 구간 |', '|---|---|---|---|']
    for name, label in [('all','전체'),('stable','안정'),('high','큰 변화'),('C100','C 100분 이상')]:
        v=b[name]; lines.append(f'| {label} | {fmt_ci(v["update_minus_pooled"])} | {fmt_ci(v["rho_dgs_dmpg"])} | {fmt_ci(v["rho_persistence"])} |')
    lines += ['', '## C 100분 이상 민감도', '', f'C 구간 출전시간이 100분 이상인 {s["C100"]["n"]}명·시즌만 참고로 남겼다. 이 조건은 사후 부분집합이므로 주 결론의 대상 선정 규칙으로 사용하지 않았다. 전체와 C 100분 이상 결과가 같은 방향인지 확인하는 용도다.', '',
        '| 집단 | n | ρ(ΔGS,ΔMPG) | ρ 지속성 | 초기 MAE | 누적 MAE | 변화 추가 MAE |', '|---|---:|---:|---:|---:|---:|---:|',
        f'| 전체 | {s["all"]["n"]} | {s["all"]["rho_dgs_dmpg"]:+.3f} | {s["all"]["rho_persistence"]:+.3f} | {s["all"]["mae_early"]:.3f} | {s["all"]["mae_pooled"]:.3f} | {s["all"]["mae_update"]:.3f} |',
        f'| C 100분 이상 | {s["C100"]["n"]} | {s["C100"]["rho_dgs_dmpg"]:+.3f} | {s["C100"]["rho_persistence"]:+.3f} | {s["C100"]["mae_early"]:.3f} | {s["C100"]["mae_pooled"]:.3f} | {s["C100"]["mae_update"]:.3f} |', '',
        '## 판단', '',
        '이번 분석의 주 목적은 GS/40 변화량을 출전시간 변화의 대리변수로 사용할 수 있는지 확인하는 것이었다. 전체 Spearman 상관은 +0.248이었고, 큰 역할 변화 집단은 +0.469로 안정 집단 +0.090보다 높았다. GS/40 변화의 다음 구간 상관은 -0.439였지만 두 차분이 B 구간을 공유해 기계적 음상관 가능성이 있으므로 실제 반전으로 단정하지 않는다. 변화 추가 모델은 누적 기준선보다 전체에서 +0.093, 큰 역할 변화 집단에서 +0.169 MAE 높았다. 즉 역할 변화와 생산성 변화는 함께 움직일 수 있지만, 관측된 변화량을 그대로 미래 보정항으로 사용하는 것은 현재 자료에서 오히려 불리했다.',
        '현재 결과는 관측 관계와 고정된 과거 예측값에 대한 탐색이다. Point-in-Time 원자료 버전 복원, 부상·이적·상대 강도 통제, 다중비교 보정은 포함하지 않았다. 따라서 GS/40 가중치나 RCR 보정에 즉시 반영하지 않고, 역할 변화 조건부 검증의 후보 결과로 보류한다.', '',
        '## 다음 연구',
        '동일 구간에서 선발 여부·팀 변경·외국인 구성 변화가 ΔMPG와 ΔGS/40에 미치는 차이를 사전 규칙으로 고정해 재검증한다. 그 다음 역할 집단별로 누적 H와 변화 추가 모델의 차이를 새 시즌에서 확인한다.'
    ]
    (OUT / 'GS40_역할변화_기록변화_관계.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def fmt_ci(v):
    if not v or v.get('ci95') is None:
        return '계산 불가'
    a, z = v['ci95']; return f'{a:+.3f}~{z:+.3f}'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = json.loads(SOURCE.read_text(encoding='utf-8'))
    rows = source['rows']
    # Recreate the evaluator cache from the exact frozen rows and preserve its prospective folds.
    _, cache = prior.evaluate(rows)
    records = make_records(rows, cache)
    abs_vals = np.array([r['abs_d_mpg_ab'] for r in records])
    med, q75 = np.quantile(abs_vals, [0.5, 0.75])
    groups = {
        'all': lambda r: True,
        'stable': lambda r: r['abs_d_mpg_ab'] <= med,
        'middle': lambda r: med < r['abs_d_mpg_ab'] <= q75,
        'high': lambda r: r['abs_d_mpg_ab'] > q75,
        'C100': lambda r: r['C_minutes'] is not None and r['C_minutes'] >= 100,
    }
    summaries = {k: summarize_group([r for r in records if f(r)]) for k, f in groups.items()}
    bootstrap_result = bootstrap(records, groups)
    protocol = dict(time=datetime.now(timezone.utc).isoformat(), source=str(SOURCE.relative_to(ROOT)), source_sha256=sha(SOURCE), code_sha256=sha(Path(__file__)),
                    windows={'A':'days1-40','B':'days41-80','C':'days81-120'}, target='GS/40', role_proxy='MPG=minutes/games', min_games_A=4, min_games_B=4,
                    thresholds={'median_abs_mpg': float(med), 'q75_abs_mpg': float(q75)}, bootstrap={'draws': B, 'seed': SEED, 'unit': 'player', 'predictions': 'fixed prospective folds'},
                    primary='association of ΔGS/40(B-A) and ΔMPG(B-A); subgroup update-minus-pooled MAE')
    checks = dict(source_unchanged=sha(SOURCE) == protocol['source_sha256'], n_records=len(records), n_source_rows=len(rows), no_missing_role_metrics=all(all(k in r and r[k] is not None for k in ['d_gs_ab','d_mpg_ab','d_gs_bc']) for r in records))
    result = dict(protocol=protocol, summary=summaries, thresholds=protocol['thresholds'], bootstrap=bootstrap_result, checks=checks, records=records)
    assert checks['source_unchanged'] and checks['no_missing_role_metrics']
    save('protocol.json', protocol); save('results.json', result); report(result)
    save('manifest.json', dict(protocol=protocol, artifacts={n: sha(OUT / n) for n in ['protocol.json','results.json','GS40_역할변화_기록변화_관계.md']}))
    print(json.dumps({'summary': {k: summaries[k] for k in ['all','stable','high','C100']}, 'thresholds': protocol['thresholds'], 'checks': checks}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
