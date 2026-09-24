"""Exploratory measurement study for KBL Game Score/40.

Read-only analysis of the current six-season database. This does not tune RCR,
change production predictions, or claim prospective validation.
"""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import math
import sqlite3

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "kbl_analytics.db"
OUT = ROOT / "output" / "game_score_research" / "reliability_extended"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20260912
RANDOM_SPLITS = 250
MINUTE_THRESHOLDS = [100, 250, 500, 750]
BAD_GAME = "S47G01N52"
ANALYSIS_YEARS = list(range(2018, 2026))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rank(values):
    values = np.asarray(values, dtype=float)
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    return ((2 * ends - counts + 1) / 2)[inverse]


def pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x, y):
    return pearson(rank(x), rank(y))


def sb(r):
    return None if r is None or r <= -1 else float(2 * r / (1 + r))


def game_score(r):
    return (r["points"] + 0.4 * r["fgm"] - 0.7 * r["fga"]
            - 0.4 * (r["fta"] - r["ftm"]) + 0.7 * r["orb"]
            + 0.3 * r["drb"] + r["stl"] + 0.7 * r["ast"]
            + 0.7 * r["blk"] - 0.4 * r["pf"] - r["tov"])


def aggregate(rows):
    gp = len(rows)
    minutes = math.fsum(r["minutes_played"] for r in rows)
    pts = sum(r["points"] for r in rows)
    gs = math.fsum(game_score(r) for r in rows)
    usage_events = math.fsum(r["fga"] + 0.44 * r["fta"] + r["tov"] for r in rows)
    usage_denom = math.fsum(
        (r["team_fga"] + 0.44 * r["team_fta"] + r["team_tov"])
        * r["minutes_played"] / (r["team_minutes"] / 5)
        for r in rows
    )
    return {
        "gp": gp,
        "minutes": minutes,
        "gmsc40": 40 * gs / minutes,
        "pts40": 40 * pts / minutes,
        "ppg": pts / gp,
        "mpg": minutes / gp,
        "usg": 100 * usage_events / usage_denom if usage_denom else None,
        "starter_share": sum(r["is_starter"] for r in rows) / gp,
        "team_ids": sorted({r["team_id"] for r in rows}),
    }


def paired_records(groups, split, excluded_game=None):
    pairs = []
    for (season, player_id), raw_rows in groups.items():
        rows = [r for r in raw_rows if r["game_id"] != excluded_game]
        if len(rows) < 4:
            continue
        rows = sorted(rows, key=lambda r: (r["game_date"], r["game_id"]))
        if split == "odd_even":
            a, b = rows[::2], rows[1::2]
        elif split == "early_late":
            mid = len(rows) // 2
            a, b = rows[:mid], rows[mid:]
        else:
            raise ValueError(split)
        if len(a) < 2 or len(b) < 2:
            continue
        aa, bb, whole = aggregate(a), aggregate(b), aggregate(rows)
        pairs.append({
            "season": season,
            "player_id": player_id,
            "name": rows[-1]["player_name"],
            "whole": whole,
            "a": aa,
            "b": bb,
            "same_team_all_games": len(whole["team_ids"]) == 1,
            "mpg_change": bb["mpg"] - aa["mpg"],
            "starter_share_change": bb["starter_share"] - aa["starter_share"],
        })
    return pairs


def reliability_table(pairs):
    result = []
    for threshold in MINUTE_THRESHOLDS:
        eligible = [p for p in pairs if p["whole"]["minutes"] >= threshold]
        for metric in ["gmsc40", "pts40", "ppg", "mpg", "usg"]:
            x = [p["a"][metric] for p in eligible]
            y = [p["b"][metric] for p in eligible]
            pr, sr = pearson(x, y), spearman(x, y)
            result.append({
                "minimum_total_minutes": threshold,
                "metric": metric,
                "n_player_seasons": len(eligible),
                "pearson_r": pr,
                "spearman_rho": sr,
                "spearman_brown_from_pearson": sb(pr),
                "median_absolute_half_difference": float(np.median(np.abs(np.asarray(x) - np.asarray(y)))),
            })
    return result


def role_sensitivity(early_late, threshold=500):
    eligible = [p for p in early_late if p["whole"]["minutes"] >= threshold]
    stable = [p for p in eligible if p["same_team_all_games"]
              and abs(p["mpg_change"]) <= 3
              and abs(p["starter_share_change"]) <= 0.25]
    changed = [p for p in eligible if p not in stable]
    out = []
    for label, group in [("all", eligible), ("stable_proxy", stable), ("role_change_proxy", changed)]:
        for metric in ["gmsc40", "pts40", "ppg", "mpg", "usg"]:
            x = [p["a"][metric] for p in group]
            y = [p["b"][metric] for p in group]
            out.append({
                "group": label,
                "definition": ("same team all active games, |MPG change| <= 3, "
                               "|starter-share change| <= 0.25") if label == "stable_proxy" else None,
                "metric": metric,
                "n_player_seasons": len(group),
                "spearman_rho": spearman(x, y),
                "median_absolute_change": float(np.median(np.abs(np.asarray(y) - np.asarray(x)))) if group else None,
            })
    return out


def random_split_distribution(groups, threshold=500):
    eligible = []
    for key, rows in groups.items():
        rows = sorted(rows, key=lambda r: (r["game_date"], r["game_id"]))
        if len(rows) >= 4 and sum(r["minutes_played"] for r in rows) >= threshold:
            eligible.append((key, rows))
    rng = np.random.default_rng(SEED)
    values = {m: [] for m in ["gmsc40", "pts40", "ppg", "mpg", "usg"]}
    for _ in range(RANDOM_SPLITS):
        halves = []
        for _, rows in eligible:
            order = rng.permutation(len(rows))
            cut = len(rows) // 2
            halves.append((aggregate([rows[i] for i in order[:cut]]),
                           aggregate([rows[i] for i in order[cut:]])))
        for metric in values:
            values[metric].append(spearman([a[metric] for a, _ in halves],
                                           [b[metric] for _, b in halves]))
    return {
        metric: {
            "n_player_seasons": len(eligible),
            "splits": RANDOM_SPLITS,
            "median_spearman_rho": float(np.median(v)),
            "p05_spearman_rho": float(np.quantile(v, .05)),
            "p95_spearman_rho": float(np.quantile(v, .95)),
            "note": "Split-to-split variability, not a confidence interval.",
        } for metric, v in values.items()
    }


def fit_predict(train, test, features):
    xtr = np.asarray([[p["a"][f] for f in features] for p in train], dtype=float)
    xte = np.asarray([[p["a"][f] for f in features] for p in test], dtype=float)
    ytr = np.asarray([p["b"]["gmsc40"] for p in train])
    mu, sd = xtr.mean(axis=0), xtr.std(axis=0, ddof=1)
    sd[sd == 0] = 1
    xtr = np.column_stack([np.ones(len(xtr)), (xtr - mu) / sd])
    xte = np.column_stack([np.ones(len(xte)), (xte - mu) / sd])
    beta = np.linalg.lstsq(xtr, ytr, rcond=None)[0]
    return xte @ beta


def incremental_value(early_late, threshold=500):
    data = [p for p in early_late if p["whole"]["minutes"] >= threshold]
    seasons = sorted({p["season"] for p in data})
    models = {
        "mean_only": [],
        "simple_first_half": ["pts40", "mpg", "usg"],
        "simple_plus_gmsc40": ["pts40", "mpg", "usg", "gmsc40"],
    }
    predictions = {m: [] for m in models}
    actual = []
    identities = []
    evaluated_seasons = []
    fold_sizes = []
    for season in seasons[1:]:
        train = [p for p in data if p["season"] < season]
        test = [p for p in data if p["season"] == season]
        if not train or not test:
            continue
        evaluated_seasons.append(season)
        fold_sizes.append({"target_season": season, "training_player_seasons": len(train),
                           "test_player_seasons": len(test),
                           "training_seasons": sorted({p["season"] for p in train})})
        y = np.asarray([p["b"]["gmsc40"] for p in test])
        actual.extend(y.tolist())
        identities.extend((p["season"], p["player_id"], p["name"]) for p in test)
        predictions["mean_only"].extend([np.mean([p["b"]["gmsc40"] for p in train])] * len(test))
        for model in ["simple_first_half", "simple_plus_gmsc40"]:
            predictions[model].extend(fit_predict(train, test, models[model]).tolist())
    actual = np.asarray(actual)
    summaries = {}
    for name, pred in predictions.items():
        pred = np.asarray(pred)
        err = pred - actual
        summaries[name] = {
            "features": models[name],
            "n": len(err),
            "mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err ** 2))),
            "bias": float(np.mean(err)),
        }
    base = np.abs(np.asarray(predictions["simple_first_half"]) - actual)
    added = np.abs(np.asarray(predictions["simple_plus_gmsc40"]) - actual)
    by_player = defaultdict(list)
    for i, (_, pid, _) in enumerate(identities):
        by_player[pid].append(i)
    clusters = list(by_player.values())
    rng = np.random.default_rng(SEED + 1)
    diffs = []
    for _ in range(10000):
        sampled = rng.integers(0, len(clusters), size=len(clusters))
        idx = [i for j in sampled for i in clusters[j]]
        diffs.append(float(np.mean(added[idx] - base[idx])))
    return {
        "design": "Expanding-window OLS using only earlier seasons; target is current-season second-half GmSc/40.",
        "minimum_total_minutes": threshold,
        "available_seasons": seasons,
        "evaluated_seasons": evaluated_seasons,
        "fold_sizes": fold_sizes,
        "models": summaries,
        "added_gmsc40_minus_simple_absolute_error": {
            "mean_difference": float(np.mean(added - base)),
            "player_cluster_bootstrap_ci95": np.quantile(diffs, [.025, .975]).tolist(),
            "resamples": 10000,
            "interpretation": "Descriptive design-exposed result, not prospective validation.",
        },
    }


db_before = sha256(DB)
conn = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
query = """
SELECT b.game_id,b.season,b.game_date,b.team_id,b.player_id,b.player_name,
 b.is_starter,b.minutes_played,b.points,b.fga,b.fgm,b.fta,b.ftm,b.orb,b.drb,
 b.ast,b.stl,b.blk,b.tov,b.pf,t.fga team_fga,t.fta team_fta,t.tov team_tov,
 t.total_minutes team_minutes
FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id)
WHERE b.minutes_played>0
ORDER BY b.season,b.player_id,b.game_date,b.game_id
"""
rows = [dict(r) for r in conn.execute(query)]
season_inventory = [dict(r) for r in conn.execute(
    "SELECT season,count(*) games FROM games WHERE season BETWEEN 2018 AND 2025 GROUP BY season ORDER BY season")]
conn.close()
assert db_before == sha256(DB)
assert all(r["games"] == (213 if r["season"] == 2019 else 270) for r in season_inventory)
groups = defaultdict(list)
for row in rows:
    groups[(row["season"], row["player_id"])].append(row)

odd_even = paired_records(groups, "odd_even")
early_late = paired_records(groups, "early_late")
odd_even_without_bad = paired_records(groups, "odd_even", BAD_GAME)
result = {
    "version": "game-score-measurement-study-v0.2-extended",
    "scope": "Current 2018-2025 retrospective database; research only.",
    "source_database_sha256": db_before,
    "source_code_sha256": sha256(Path(__file__)),
    "season_inventory": season_inventory,
    "analysis_years": ANALYSIS_YEARS,
    "active_player_game_rows": len(rows),
    "player_seasons": len(groups),
    "prespecified_analysis_grid": {
        "minimum_total_minutes": MINUTE_THRESHOLDS,
        "random_balanced_splits": RANDOM_SPLITS,
        "seed": SEED,
    },
    "odd_even_by_player_appearance": reliability_table(odd_even),
    "early_late_by_player_appearance": reliability_table(early_late),
    "without_short_2019": {
        "season_inventory": [r for r in season_inventory if r["season"] != 2019],
        "early_late_by_player_appearance": reliability_table(
            [p for p in early_late if p["season"] != 2019]),
        "odd_even_by_player_appearance": reliability_table(
            [p for p in odd_even if p["season"] != 2019]),
    },
    "random_balanced_split_distribution_at_500_minutes": random_split_distribution(groups),
    "role_change_sensitivity_at_500_minutes": role_sensitivity(early_late),
    "incremental_information": incremental_value(early_late),
    "flagged_game_sensitivity": {
        "excluded_game": BAD_GAME,
        "odd_even_at_500_minutes_including": [r for r in reliability_table(odd_even)
                                               if r["minimum_total_minutes"] == 500],
        "odd_even_at_500_minutes_excluding": [r for r in reliability_table(odd_even_without_bad)
                                               if r["minimum_total_minutes"] == 500],
    },
    "limitations": [
        "Retrospective corrected snapshot, not historical point-in-time data.",
        "2019 is a shortened season with 213 recorded games; it is included in the primary analysis and removed in a sensitivity analysis.",
        "Analysis choices were made after prior inspection of the project; results are exploratory.",
        "Player-seasons repeat across years and are not independent observations.",
        "Odd/even and random halves measure repeatability; early/late also contains real role drift.",
        "The stable-role subset uses exploratory proxy thresholds, not verified transaction or injury data.",
        "Reliability does not establish construct validity, causal contribution, or next-season utility.",
        "Incremental OLS predicts same-season second-half GmSc/40, not future-season prediction error.",
    ],
}
(OUT / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

def find(table, minutes, metric):
    return next(r for r in table if r["minimum_total_minutes"] == minutes and r["metric"] == metric)

lines = [
    "# Game Score/40 측정 일관성 탐색 연구",
    "",
    "2018~2025 시즌의 사후 정정 데이터로 수행한 연구용 분석이다. Point-in-Time 검증이나 운영 도입 근거가 아니다.",
    "",
    "## 반복 측정 결과",
    "",
    "| 최소 시즌 출전시간 | 선수·시즌 | GmSc/40 홀짝 rho | PTS/40 홀짝 rho | GmSc/40 전후반 rho |",
    "|---:|---:|---:|---:|---:|",
]
for threshold in MINUTE_THRESHOLDS:
    gs_oe = find(result["odd_even_by_player_appearance"], threshold, "gmsc40")
    pt_oe = find(result["odd_even_by_player_appearance"], threshold, "pts40")
    gs_el = find(result["early_late_by_player_appearance"], threshold, "gmsc40")
    lines.append(f"| {threshold}분 | {gs_oe['n_player_seasons']} | {gs_oe['spearman_rho']:.3f} | {pt_oe['spearman_rho']:.3f} | {gs_el['spearman_rho']:.3f} |")
lines += [
    "",
    "홀짝은 선수별 출전 경기 순서를 번갈아 나눈다. 전후반은 시간순으로 양분한다. Spearman-Brown 값과 Pearson, 절대 차이는 results.json에 있다.",
    "무작위 균형 분할 250회의 5~95% 범위는 표본분할에 따른 변동 범위이며 신뢰구간이 아니다.",
    "2019년은 213경기의 단축 시즌이다. 주 분석에는 포함하되, 2019년 선수·시즌을 제거한 민감도 분석도 함께 계산했다.",
    "",
    "| 최소 시즌 출전시간 | 2019 제외 선수·시즌 | GmSc/40 홀짝 rho |",
    "|---:|---:|---:|",
]
for threshold in MINUTE_THRESHOLDS:
    gs_no = find(result["without_short_2019"]["odd_even_by_player_appearance"], threshold, "gmsc40")
    lines.append(f"| {threshold}분 | {gs_no['n_player_seasons']} | {gs_no['spearman_rho']:.3f} |")
lines += [
    "",
    "## 500분 이상 역할 변화 민감도",
    "",
    "안정 역할 대용 기준은 한 시즌 동일 팀, 전후반 MPG 차이 3분 이하, 선발 비중 차이 0.25 이하이다. 사후 탐색 기준이며 계약·부상 자료를 대신하지 않는다.",
    "",
    "| 집단 | 선수·시즌 | GmSc/40 전후반 rho | 변화 절댓값 중앙값 |",
    "|---|---:|---:|---:|",
]
for group in ["all", "stable_proxy", "role_change_proxy"]:
    row = next(r for r in result["role_change_sensitivity_at_500_minutes"] if r["group"] == group and r["metric"] == "gmsc40")
    lines.append(f"| {group} | {row['n_player_seasons']} | {row['spearman_rho']:.3f} | {row['median_absolute_change']:.3f} |")
inc = result["incremental_information"]
lines += [
    "",
    "## 단순 정보 대비 추가 정보",
    "",
    "500분 이상 선수·시즌에서 목표 시즌보다 앞선 시즌만 누적 학습하고, 현재 시즌 후반기 GmSc/40을 예측했다. 단순 모델은 전반기 PTS/40, MPG, USG를 사용하며 추가 모델은 전반기 GmSc/40을 더한다.",
    "",
    "| 모델 | MAE | RMSE |",
    "|---|---:|---:|",
]
for name, model in inc["models"].items():
    lines.append(f"| {name} | {model['mae']:.3f} | {model['rmse']:.3f} |")
d = inc["added_gmsc40_minus_simple_absolute_error"]
lines += [
    "",
    f"GmSc/40 추가 시 절대오차 차이(추가-단순)는 {d['mean_difference']:+.3f}, 선수 단위 군집 부트스트랩 95% 구간은 {d['player_cluster_bootstrap_ci95'][0]:+.3f}~{d['player_cluster_bootstrap_ci95'][1]:+.3f}이다.",
    "이 분석의 목표는 같은 시즌 후반기 생산성이다. 다음 시즌 PPG·MPG 오차 진단과는 별도 문제다.",
    "",
    "## 해석 제한",
    "",
    "- 일관성이 높아도 실제 개인 기여도를 올바르게 측정한다는 뜻은 아니다.",
    "- 전후반 차이는 측정 잡음과 실제 역할 변화를 함께 포함한다.",
    "- 과거 시점 스냅샷이 아니므로 prospective 검증으로 부르지 않는다.",
    "- 이번 결과를 보고 RCR 계수나 고위험 경계를 맞추지 않는다.",
]
(OUT / "Game_Score_측정_일관성_결과.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
(OUT / "manifest.json").write_text(json.dumps({
    "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    "artifacts": {name: sha256(OUT / name) for name in ("results.json", "Game_Score_측정_일관성_결과.md")},
    "source_database_sha256": db_before,
    "source_code_sha256": sha256(Path(__file__)),
}, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "odd_even": {t: find(result["odd_even_by_player_appearance"], t, "gmsc40") for t in MINUTE_THRESHOLDS},
    "random_500": result["random_balanced_split_distribution_at_500_minutes"]["gmsc40"],
    "role": [r for r in result["role_change_sensitivity_at_500_minutes"] if r["metric"] == "gmsc40"],
    "incremental": result["incremental_information"],
}, ensure_ascii=False, indent=2))
