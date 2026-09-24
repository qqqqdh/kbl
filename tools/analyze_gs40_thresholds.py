"""GS/40 minimum-exposure threshold sensitivity study.

Uses the frozen, audited GS/40 input snapshot and keeps the prior model
specification fixed while changing only the prior-season minutes threshold.
"""
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
import hashlib, json, math
import numpy as np

import analyze_gs40_extended as ext
import analyze_gs40_model_comparison as prev

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "research_restart" / "gs40_thresholds"
OUT.mkdir(parents=True, exist_ok=True)
THRESHOLDS = [100, 250, 500, 750]
B = 1000
SEED = 20260917
MODELS = prev.GS_MODELS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_pairs(ss, threshold):
    rows = []
    cohorts = []
    for target in range(2019, 2026):
        candidates = [(pid, v) for (season, pid), v in ss.items()
                      if season == target - 1 and v["minutes"] >= threshold]
        paired = 0
        for pid, prior in candidates:
            actual = ss.get((target, pid))
            if actual is None:
                continue
            hist = [(season, ss[(season, pid)]) for season in range(max(2018, target - 3), target)
                    if (season, pid) in ss]
            denom = sum((season - target + 6) * h["minutes"] for season, h in hist)
            history_gs = 40 * sum((season - target + 6) * h["gs_total"] for season, h in hist) / denom
            rows.append({
                "player_id": pid, "target_season": target,
                "prior_minutes": prior["minutes"], "prior_gs": prior["gs"],
                "history_gs": history_gs, "prior_pts40": prior["pts40"],
                "prior_mpg": prior["mpg"], "prior_usg": prior["usg"],
                "gs": actual["gs"], "history_n": len(hist),
            })
            paired += 1
        cohorts.append({"target_season": target, "eligible_prior_players": len(candidates),
                        "paired": paired, "absent": len(candidates) - paired})
    return rows, cohorts


def evaluate(rows):
    folds = []
    predictions = []
    cache = []
    for year in range(2020, 2026):
        train = [r for r in rows if r["target_season"] < year]
        test = [r for r in rows if r["target_season"] == year]
        if len(train) < 20 or not test:
            continue
        y = np.array([r["gs"] for r in train])
        yt = np.array([r["gs"] for r in test])
        metrics = {}
        model_cache = {}
        preds = {}
        fits = {}
        for name, features in MODELS.items():
            if features is None:
                p = np.array([r["prior_gs"] for r in test])
                info = None
                arrays = None
            else:
                x = np.array([[r[f] for f in features] for r in train])
                z = np.array([[r[f] for f in features] for r in test])
                p, info = prev.fit(x, y, z)
                arrays = (x, z)
            preds[name] = p
            metrics[name] = prev.metrics(yt, p)
            fits[name] = info
            model_cache[name] = {"arrays": arrays, "pred": p}
        for i, row in enumerate(test):
            predictions.append(dict(row, predictions={m: float(p[i]) for m, p in preds.items()}))
        folds.append({"target_season": year, "train_n": len(train), "test_n": len(test),
                      "train_seasons": sorted({r["target_season"] for r in train}),
                      "metrics": metrics, "fits": fits})
        cache.append({"train": train, "test": test, "y": y, "yt": yt, "models": model_cache})
    pooled = {}
    for name in MODELS:
        pooled[name] = prev.metrics(
            np.array([r["gs"] for r in predictions]),
            np.array([r["predictions"][name] for r in predictions]))
    return {"folds": folds, "predictions": predictions, "pooled": pooled}, cache


def bootstrap(rows, cache, seed):
    ids = sorted({r["player_id"] for r in rows})
    index = {pid: i for i, pid in enumerate(ids)}
    rng = np.random.default_rng(seed)
    multiplicity = rng.multinomial(len(ids), np.ones(len(ids)) / len(ids), size=B)
    numer = {m: np.zeros(B) for m in MODELS}
    denom = np.zeros(B)
    for fold in cache:
        wt = multiplicity[:, [index[r["player_id"]] for r in fold["train"]]]
        we = multiplicity[:, [index[r["player_id"]] for r in fold["test"]]]
        denom += we.sum(axis=1)
        for b in range(B):
            for name, model in fold["models"].items():
                if model["arrays"] is None:
                    pred = model["pred"]
                else:
                    x, z = model["arrays"]
                    pred, _ = prev.fit(x, fold["y"], z, wt[b])
                numer[name][b] += np.sum(we[b] * np.abs(pred - fold["yt"]))
    values = {m: numer[m] / denom for m in MODELS}
    return {"draws": B, "unique_players": len(ids),
            "model_ci95": {m: np.quantile(v, [.025, .975]).tolist() for m, v in values.items()},
            "history_minus_single_ci95": np.quantile(
                values["history_single"] - values["gs_single"], [.025, .975]).tolist()}


def report(result):
    lines = [
        "# GS/40M 최소 출전시간 기준 민감도 연구", "",
        "2026-09-14 해석 정정. 2018~2025 사후 정정 데이터에서 GS/40M 모델 구조와 설정을 유지하고, 직전 시즌 최소 출전시간을 100·250·500·750분으로 바꾼 시간순 비교다. 회귀계수와 표준화는 기준 및 평가 연도마다 과거 자료로 다시 학습했다.",
        "2019년은 213경기의 단축 시즌이며 주 분석에 포함했다. 이 결과는 운영 경계 확정이나 Point-in-Time 검증이 아니다.", "",
        "## 표본과 예측 오차", "",
        "| 기준 | 페어 | 단독 GS MAE | 다년 GS MAE | 차이(다년-단독) | 95% 구간 |", "|---:|---:|---:|---:|---:|---|",
    ]
    for threshold in THRESHOLDS:
        r = result[str(threshold)]
        ci = r["bootstrap"]["history_minus_single_ci95"]
        lines.append(f"| {threshold}분 | {r['primary']['pooled']['gs_single']['n']} | {r['primary']['pooled']['gs_single']['mae']:.3f} | {r['primary']['pooled']['history_single']['mae']:.3f} | {r['primary']['pooled']['history_single']['mae']-r['primary']['pooled']['gs_single']['mae']:+.3f} | {ci[0]:+.3f}~{ci[1]:+.3f} |")
    lines += ["", "750분 기준 평가 페어 316개만 남긴 공통 테스트 집합에서도 비교했다.", "", "| 기준 | 공통집합 단독 GS MAE | 공통집합 다년 GS MAE | 차이 |", "|---:|---:|---:|---:|"]
    for threshold in THRESHOLDS:
        m = result["common_750_test_subset"]["metrics"][str(threshold)]
        lines.append(f"| {threshold}분 | {m['gs_single']['mae']:.3f} | {m['history_single']['mae']:.3f} | {m['history_single']['mae']-m['gs_single']['mae']:+.3f} |")
    lines += ["", "## 연도별 다년 GS 효과", "", "| 기준 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |", "|---:|---:|---:|---:|---:|---:|---:|"]
    for threshold in THRESHOLDS:
        vals = {f["target_season"]: f["metrics"]["history_single"]["mae"] - f["metrics"]["gs_single"]["mae"] for f in result[str(threshold)]["primary"]["folds"]}
        lines.append("| " + str(threshold) + "분 | " + " | ".join(f"{vals.get(y, float('nan')):+.3f}" if y in vals else "-" for y in range(2020, 2026)) + " |")
    lines += ["", "음수는 다년 GS가 직전 GS보다 낮은 절대오차를 뜻한다.", "", "## 해석", "", "기준별 주 표본에서 MAE는 기준이 높아질수록 실제로 낮아졌다. 그러나 학습·평가 선수 집합이 함께 바뀌므로 출전량 증가의 효과나 최적 기준을 입증하지 않는다. 100분 기준의 다년-단독 차이 구간은 -0.224~-0.042로 0을 포함하지 않으며, 나머지 세 기준은 0을 포함한다. 모든 기준이 0을 포함한다는 이전 문장을 정정한다. 이 구간은 기준별 두 모델의 차이이며 출전시간 기준끼리의 차이에 대한 검정이 아니다.", "", "공통 테스트 집합에서는 평가 대상을 맞췄지만 학습 대상은 기준에 따라 달라진다. 해당 표는 학습 표본 선택의 영향도 포함하며 기준 간 짝지은 신뢰구간은 계산하지 않았다. 500분을 검증된 절충점이나 최소 신뢰 기준으로 채택하지 않는다. 관측 날짜·누적량·측정 불확실성을 함께 살펴보는 연구로 전환한다.", "", "## 제한", "", "- 같은 선수의 여러 시즌이 반복되며 완전히 독립적인 표본이 아니다.", "- 회귀 구조·GS 가중치·설정은 유지했지만 계수는 재학습했다. 후보 기준을 살핀 탐색 분석으로, 여러 비교 중 유리한 결과만으로 기준을 선정하지 않는다.", "- 2019년 단축 시즌과 원자료의 합계 불일치 가능성은 별도 데이터 감사 보고서에 기록되어 있다.", "- GS/40M의 측정 안정성은 인과적 선수 기여도나 팀 승리 기여도를 보장하지 않는다."]
    (OUT / "GS40M_최소출전시간_기준민감도.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    games, audit = ext.load_and_audit()
    ss = prev.seasons(games)
    result = {"protocol": {"created_at": datetime.now(timezone.utc).isoformat(), "thresholds": THRESHOLDS, "bootstrap_draws": B, "bootstrap_seed": SEED, "source_snapshot_sha256": sha(ext.DB), "source_code_sha256": sha(Path(__file__)), "prior_model_code_sha256": sha(Path(prev.__file__)), "raw_audit_zero_time_events": len(audit["zero_time_events"])}, "audit_summary": {"new_season_counts": audit["new_season_counts"], "balance_issues": audit["balance_issues"]}}
    for threshold in THRESHOLDS:
        rows, cohorts = make_pairs(ss, threshold)
        primary, cache = evaluate(rows)
        result[str(threshold)] = {"cohorts": cohorts, "primary": primary, "bootstrap": bootstrap(rows, cache, SEED + threshold), "n_unique_players": len({r["player_id"] for r in rows})}
    common_keys = {(r["player_id"], r["target_season"]) for r in result["750"]["primary"]["predictions"]}
    result["common_750_test_subset"] = {"n": len(common_keys), "metrics": {}}
    for threshold in THRESHOLDS:
        subset = [r for r in result[str(threshold)]["primary"]["predictions"] if (r["player_id"], r["target_season"]) in common_keys]
        result["common_750_test_subset"]["metrics"][str(threshold)] = {
            name: prev.metrics(np.array([r["gs"] for r in subset]), np.array([r["predictions"][name] for r in subset]))
            for name in ("gs_single", "history_single")
        }
    (OUT / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    report(result)
    (OUT / "manifest.json").write_text(json.dumps({"created_at": datetime.now(timezone.utc).isoformat(), "artifacts": {name: sha(OUT / name) for name in ("results.json", "GS40M_최소출전시간_기준민감도.md")}, "protocol": result["protocol"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({t: {"n": result[str(t)]["primary"]["pooled"]["gs_single"]["n"], "single": result[str(t)]["primary"]["pooled"]["gs_single"]["mae"], "history": result[str(t)]["primary"]["pooled"]["history_single"]["mae"], "ci": result[str(t)]["bootstrap"]["history_minus_single_ci95"]} for t in THRESHOLDS}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
