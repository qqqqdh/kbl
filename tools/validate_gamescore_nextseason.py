"""Next-season Game Score/40 validation against simple carry-forward baselines.

Research-only analysis. Uses the current retrospective season_scores snapshot and
strictly time-ordered expanding-window OLS for the model comparison.
"""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, math, random

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / "output/game_score_research/season_scores.json"
OUT = ROOT / "output/research_restart"
OUT.mkdir(parents=True, exist_ok=True)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def mae(y, p):
    return mean([abs(a - b) for a, b in zip(y, p)])


def rmse(y, p):
    return math.sqrt(mean([(a - b) ** 2 for a, b in zip(y, p)]))


def med_abs(y, p):
    vals = sorted(abs(a - b) for a, b in zip(y, p))
    if not vals:
        return None
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2


def spearman(a, b):
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
                j += 1
            v = (i + j + 2) / 2
            for k in range(i, j + 1):
                r[order[k]] = v
            i = j + 1
        return r
    if len(a) < 2:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = mean(ra), mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra))
    db = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return num / (da * db) if da and db else None


def solve(A, b):
    """Gaussian elimination with partial pivoting for the tiny OLS systems."""
    n = len(b)
    M = [list(map(float, A[i])) + [float(b[i])] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda i: abs(M[i][col]))
        if abs(M[piv][col]) < 1e-12:
            M[col][col] += 1e-8
            piv = col
        M[col], M[piv] = M[piv], M[col]
        q = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= q
        for i in range(n):
            if i == col:
                continue
            q = M[i][col]
            if q:
                for j in range(col, n + 1):
                    M[i][j] -= q * M[col][j]
    return [M[i][n] for i in range(n)]


def fit_ols(train, features, target):
    # Standardize predictors using training only; the intercept remains in target units.
    cols = []
    for f in features:
        vals = [r[f] for r in train]
        m = mean(vals)
        s = math.sqrt(mean([(v - m) ** 2 for v in vals]))
        cols.append((m, s if s > 1e-9 else 1.0))
    X = []
    y = []
    for r in train:
        X.append([1.0] + [(r[f] - ms[0]) / ms[1] for f, ms in zip(features, cols)])
        y.append(r[target])
    k = len(features) + 1
    A = [[sum(row[i] * row[j] for row in X) for j in range(k)] for i in range(k)]
    bb = [sum(row[i] * yy for row, yy in zip(X, y)) for i in range(k)]
    # Tiny ridge on slopes only, to keep early folds numerically stable.
    for i in range(1, k):
        A[i][i] += 1e-6
    beta = solve(A, bb)
    return lambda r: beta[0] + sum(beta[i + 1] * ((r[f] - cols[i][0]) / cols[i][1]) for i, f in enumerate(features))


def summarize(rows, pred_key="pred"):
    y = [r["target"] for r in rows]
    p = [r[pred_key] for r in rows]
    return {"n": len(rows), "mae": mae(y, p), "rmse": rmse(y, p),
            "median_absolute_error": med_abs(y, p), "bias_prediction_minus_actual": mean([x - y0 for x, y0 in zip(p, y)]),
            "spearman_prediction_actual": spearman(p, y)}


def bootstrap_diff(rows_a, rows_b, reps=2000, seed=20260912):
    # Paired bootstrap over player-season pairs; reports the MAE difference B-A.
    rng = random.Random(seed)
    diffs = []
    n = len(rows_a)
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        aa = mean(abs(rows_a[i]["pred"] - rows_a[i]["target"]) for i in idx)
        bb = mean(abs(rows_b[i]["pred"] - rows_b[i]["target"]) for i in idx)
        diffs.append(bb - aa)
    diffs.sort()
    return {"mean_difference_B_minus_A": mean([abs(r["pred"] - r["target"]) for r in rows_b]) - mean([abs(r["pred"] - r["target"]) for r in rows_a]),
            "bootstrap_ci95_B_minus_A": [diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1]], "resamples": reps}


season_rows = json.loads(IN.read_text(encoding="utf-8"))
by = {(int(r["season"]), str(r["player_id"])): r for r in season_rows if r.get("gp", 0) > 0}
seasons = sorted({int(r["season"]) for r in season_rows})

def build_pairs(min_prior_minutes):
    out = []
    for target_season in seasons:
        prior_season = target_season - 1
        for (s, pid), prior in by.items():
            if s != prior_season or prior["minutes"] < min_prior_minutes:
                continue
            target = by.get((target_season, pid))
            if not target or target["gp"] <= 0 or target["minutes"] <= 0:
                continue
            pts40 = 40 * prior["source_totals"]["points"] / prior["minutes"]
            ppg = prior["source_totals"]["points"] / prior["gp"]
            mpg = prior["minutes"] / prior["gp"]
            out.append({"player_id": pid, "name": target["name"], "prior_season": prior_season,
                        "target_season": target_season, "prior_minutes": prior["minutes"], "target_minutes": target["minutes"],
                        "prior_ppg": ppg, "prior_pts40": pts40, "prior_mpg": mpg,
                        "prior_gmsc40": prior["game_score_per40"], "target_gmsc40": target["game_score_per40"],
                        "target_ppg": target["source_totals"]["points"] / target["gp"],
                        "target_mpg": target["minutes"] / target["gp"]})
    return out


def run_threshold(min_prior_minutes):
    pairs = build_pairs(min_prior_minutes)
    direct = {}
    for target in ["target_gmsc40", "target_ppg", "target_mpg"]:
        rows = []
        for r in pairs:
            rr = dict(r, target=r[target], pred=r[{"target_gmsc40": "prior_gmsc40", "target_ppg": "prior_ppg", "target_mpg": "prior_mpg"}[target]])
            rows.append(rr)
        direct[target] = summarize(rows)
    # Primary endpoint: next-season GmSc/40, evaluated by target season in expanding folds.
    fold_rows = []
    folds = []
    for target_season in seasons:
        test = [r for r in pairs if r["target_season"] == target_season]
        train = [r for r in pairs if r["target_season"] < target_season]
        if len(train) < 20 or not test:
            continue
        model_defs = {
            "mean_only": [],
            "carry_forward_gmsc40": None,
            "prior_gmsc40_ols": ["prior_gmsc40"],
            "simple_pts40_mpg": ["prior_pts40", "prior_mpg"],
            "simple_plus_gmsc40": ["prior_pts40", "prior_mpg", "prior_gmsc40"],
        }
        target = "target_gmsc40"
        preds = {}
        for name, feats in model_defs.items():
            if name == "mean_only":
                fn = lambda r, m=mean([x[target] for x in train]): m
            elif name == "carry_forward_gmsc40":
                fn = lambda r: r["prior_gmsc40"]
            else:
                fn = fit_ols(train, feats, target)
            preds[name] = [{**r, "target": r[target], "pred": fn(r)} for r in test]
            fold_rows.extend([{**x, "model": name} for x in preds[name]])
        folds.append({"target_season": target_season, "training_pairs": len(train), "test_pairs": len(test),
                      "models": {name: summarize(rows) for name, rows in preds.items()}})
    pooled = {}
    for name in ["mean_only", "carry_forward_gmsc40", "prior_gmsc40_ols", "simple_pts40_mpg", "simple_plus_gmsc40"]:
        rows = [r for r in fold_rows if r["model"] == name]
        pooled[name] = summarize(rows)
    by_model = {name: [r for r in fold_rows if r["model"] == name] for name in pooled}
    incremental = bootstrap_diff(by_model["simple_pts40_mpg"], by_model["simple_plus_gmsc40"])
    return {"min_prior_minutes": min_prior_minutes, "pair_count": len(pairs), "direct_carry_forward": direct,
            "expanding_window_primary": {"target": "next-season Game Score/40", "folds": folds, "pooled": pooled,
                                          "gmsc40_added_to_pts40_mpg": incremental}}


results = {"version": "gamescore-nextseason-v0.1", "generated_at": datetime.now(timezone.utc).isoformat(),
           "source": str(IN), "source_sha256": sha(IN), "purpose": "Research-only next-season validation of Game Score/40 incremental information.",
           "thresholds": [run_threshold(x) for x in [250, 500]],
           "design": {"time_order": "For target season T, train only on pairs whose target season is earlier than T.",
                      "primary_target": "target-season Game Score/40", "secondary_targets": ["target-season PPG", "target-season MPG"],
                      "models": {"mean_only": "expanding training mean", "prior_gmsc40": "prior-season Game Score/40", "simple_pts40_mpg": "prior PTS/40 + prior MPG", "simple_plus_gmsc40": "prior PTS/40 + prior MPG + prior Game Score/40"},
                      "exclusion": "No target-season appearances are imputed; players absent from target season are excluded from per-game metrics.",
                      "retrospective_caveat": "The source is a corrected retrospective snapshot, not historical-vintage data. Evaluation choices were made after prior inspection; results are exploratory."},
           "limitations": ["Player-season pairs can repeat the same player across years.", "Player identity, roster context and injuries are not modeled.", "No claim of prospective or causal validity.", "The 2025 target fold is design-exposed because 2025 cases informed earlier project decisions."]}
(OUT / "gamescore_nextseason_validation.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

lines = ["# Game Score/40 다음 시즌 검증", "", "Game Score/40이 단순한 득점·출전시간 정보에 추가적인 다음 시즌 생산성 정보를 주는지, 현재 6시즌 사후 정정 스냅샷에서 탐색적으로 검증했다.", "", "## 결론", ""]
for th in results["thresholds"]:
    p = th["expanding_window_primary"]["pooled"]
    inc = th["expanding_window_primary"]["gmsc40_added_to_pts40_mpg"]
    lines += [f"- 직전 시즌 {th['min_prior_minutes']}분 이상 기준의 연속 시즌 페어는 {th['pair_count']}건이다.",
              f"- 시간순 확장 검증에서 PTS/40+MPG 모델의 GmSc/40 MAE는 {p['simple_pts40_mpg']['mae']:.3f}, Game Score/40을 추가한 모델은 {p['simple_plus_gmsc40']['mae']:.3f}이다. 직전 시즌 GmSc/40을 그대로 이월한 기준선은 {p['carry_forward_gmsc40']['mae']:.3f}이다.",
              f"- 추가 Game Score/40의 MAE 차이(추가 모델−기본 모델)는 {inc['mean_difference_B_minus_A']:.3f}, 쌍 bootstrap 95% 구간은 [{inc['bootstrap_ci95_B_minus_A'][0]:.3f}, {inc['bootstrap_ci95_B_minus_A'][1]:.3f}]이다.", ""]
lines += ["## 500분 기준 폴드별 결과", "", "| 목표 시즌 | 학습 페어 | 평가 페어 | 직전 GmSc/40 이월 | PTS/40+MPG | + Game Score/40 |", "|---:|---:|---:|---:|---:|---:|"]
th = next(x for x in results["thresholds"] if x["min_prior_minutes"] == 500)
for f in th["expanding_window_primary"]["folds"]:
    lines.append(f"| {f['target_season']} | {f['training_pairs']} | {f['test_pairs']} | {f['models']['carry_forward_gmsc40']['mae']:.3f} | {f['models']['simple_pts40_mpg']['mae']:.3f} | {f['models']['simple_plus_gmsc40']['mae']:.3f} |")
lines += ["", "## 기준선 비교", "", "| 직전 시즌 최소 분 | 페어 | 직전 GmSc/40 직접 이월 MAE | 직전 PPG 이월 MAE | 직전 MPG 이월 MAE |", "|---:|---:|---:|---:|---:|"]
for th in results["thresholds"]:
    d = th["direct_carry_forward"]
    lines.append(f"| {th['min_prior_minutes']} | {th['pair_count']} | {d['target_gmsc40']['mae']:.3f} | {d['target_ppg']['mae']:.3f} | {d['target_mpg']['mae']:.3f} |")
lines += ["", "## 해석", "", "이 결과는 Game Score/40을 운영 지표로 승격했다는 뜻이 아니다. 추가 변수가 같은 시즌 후반 예측에서 유용했던 이전 연구와 달리, 여기서는 다음 시즌으로 넘어가는 시간 분할을 적용했다. 따라서 다음 시즌 성능이 기준선보다 일관되게 개선되고, 새 시즌에서도 재현되는지를 확인해야 한다.", "", "Game Score/40의 역할은 두 단계로 나눠야 한다. 첫째는 출전량이 다른 선수의 종합 박스스코어 생산성을 일관되게 측정하는지다. 둘째는 PTS/40·MPG 같은 단순 정보가 이미 설명한 뒤에도 다음 시즌 생산성 예측에 남는 정보가 있는지다. 두 번째 조건이 충족되지 않으면 RCR의 입력으로 추가하는 근거가 약하다.", "", "## 제한과 다음 단계", "", "- 자료는 사후 정정 스냅샷이며, 역사적 cutoff 시점의 원자료 vintage를 확보한 Point-in-Time 검증은 아니다.", "- 2025 평가 폴드는 기존 설계 의사결정에 2025 사례가 사용된 설계 노출 폴드다.", "- 결측 시즌 미출전을 per-game 실적 0으로 넣지 않았다. 미출전 이탈은 별도 생존·출전확률 문제다.", "- 다음 단계는 (1) 새 시즌을 추가한 동일 프로토콜 반복, (2) 선수 단위 bootstrap과 계절별 방향 일관성 확인, (3) Game Score/40이 PTS/40·MPG보다 개선한 하위집단의 사전 정의 검증, (4) 그 뒤에야 RCR 후보로 연결하는 것이다.", "", f"산출 데이터: `gamescore_nextseason_validation.json` (입력 SHA-256: `{results['source_sha256']}`)."]
(OUT / "gamescore_nextseason_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(json.dumps({"thresholds": [{"min_prior_minutes": x["min_prior_minutes"], "pair_count": x["pair_count"], "pooled": x["expanding_window_primary"]["pooled"], "incremental": x["expanding_window_primary"]["gmsc40_added_to_pts40_mpg"]} for x in results["thresholds"]]}, ensure_ascii=False, indent=2))
