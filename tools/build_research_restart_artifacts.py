"""Build the three priority research artifacts for the KBL secondary-metrics track.

This script freezes the current research protocol, records the Point-in-Time
evidence gap, and benchmarks the research-only RCR score against simple
sample-size/variance signals.  It does not fit production parameters or alter
the v2/v3 prediction system.
"""
from pathlib import Path
import datetime as dt
import hashlib
import json
import math
import statistics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/research_restart"
OUT.mkdir(parents=True, exist_ok=True)

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

def ranks(values):
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = (i + 1 + j) / 2.0
        for k in order[i:j]: out[k] = rank
        i = j
    return out

def pearson(x, y):
    mx, my = statistics.fmean(x), statistics.fmean(y)
    num = sum((a-mx)*(b-my) for a,b in zip(x,y))
    den = math.sqrt(sum((a-mx)**2 for a in x) * sum((b-my)**2 for b in y))
    return num / den if den else 0.0

def spearman(x, y):
    return pearson(ranks(x), ranks(y))

def auc(y, signal):
    # Rank-sum AUROC; signal is larger for predicted higher risk.
    pos = [i for i,v in enumerate(y) if v]
    neg = [i for i,v in enumerate(y) if not v]
    if not pos or not neg: return None
    r = ranks(signal)
    u = sum(r[i] for i in pos) - len(pos)*(len(pos)+1)/2
    return u / (len(pos)*len(neg))

def benchmark_metric(rows, signal_name, signal, outcome):
    y = [r[outcome] for r in rows]
    k = max(1, math.ceil(len(rows)*0.20))
    ranked = sorted(range(len(rows)), key=lambda i: (-signal[i], i))
    top = ranked[:k]
    threshold = sorted(y, reverse=True)[k-1]
    label = [v >= threshold for v in y]
    pred_top = set(top)
    positives = sum(label)
    recall = sum(label[i] for i in top) / positives if positives else None
    precision = sum(label[i] for i in top) / k
    base = statistics.fmean(y)
    top_mean = statistics.fmean(y[i] for i in top)
    return {
        "signal": signal_name,
        "outcome": outcome,
        "n": len(rows),
        "large_error_definition": "top 20% by outcome; ties at threshold included in label",
        "top_k": k,
        "spearman_rho": spearman(signal, y),
        "auroc_top20_label": auc(label, signal),
        "precision_at_top20": precision,
        "recall_at_top20": recall,
        "top20_mean_absolute_error": top_mean,
        "overall_mean_absolute_error": base,
        "top20_lift": top_mean / base if base else None,
    }

def build_protocol():
    audit_exec = ROOT / "output/audit/execution_manifest.json"
    input_manifest = ROOT / "output/audit/input_manifest.json"
    protocol = {
        "protocol_version": "kbl-secondary-metrics-research-v1.0",
        "frozen_at": "2026-09-12",
        "scope": "Research-only; no production parameter or prediction change",
        "primary_question": "Do secondary metrics add reproducible, point-in-time information beyond simple volume and the v2 baseline?",
        "evaluation_order": [
            "Freeze v2 baseline, data provenance, cohort, targets, and losses",
            "Audit Point-in-Time evidence and label retrospective analyses explicitly",
            "Evaluate Game Score/40 measurement and next-season incremental information",
            "Evaluate RCR as a risk-diagnostic variable against simple baselines",
            "Only if incremental value is replicated, test k=0 -> common k -> partial pooling",
            "Evaluate dUSG% and 40M-Load after their denominators and target outcomes are fixed",
        ],
        "targets": {
            "primary": ["next_season_ppg", "next_season_mpg"],
            "secondary": ["next_season_game_score_40", "same_season_second_half_game_score_40"],
            "rcr_risk_target": "large absolute next-season error, threshold fixed at top 20% within each evaluation fold",
        },
        "cohort_rules": [
            "Use only players with positive target-season GP for per-game error outcomes",
            "Never impute zero performance for a player absent from the target season",
            "Report scoreable-but-absent players separately",
            "Apply the same inclusion rules to every candidate model in a fold",
        ],
        "candidate_models": [
            "carryover/recent-season baseline",
            "naive Marcel baseline",
            "current Marcel v2/v3 research baseline",
            "Game Score/40 candidate",
            "current RCR research score",
            "simple sample-size and recent-variance baselines",
        ],
        "metrics": {
            "forecast_primary": ["MAE"],
            "forecast_secondary": ["RMSE", "median_absolute_error", "calibration_by_decile"],
            "rcr_diagnostic": ["Spearman rho", "AUROC", "precision@top20", "recall@top20", "top20 MAE lift"],
        },
        "split_rule": "Time-ordered rolling evaluation; hyperparameters selected only from seasons earlier than the evaluation season",
        "current_data_status": {
            "data_mode": "retrospective_corrected_snapshot",
            "true_point_in_time_verified": False,
            "design_exposed_2025": True,
            "independent_final_holdout_available": False,
        },
        "frozen_provenance": {
            "execution_manifest_sha256": sha256(audit_exec),
            "input_manifest_sha256": sha256(input_manifest),
            "execution_manifest": str(audit_exec.relative_to(ROOT)),
            "input_manifest": str(input_manifest.relative_to(ROOT)),
        },
        "decision_gates": [
            "Do not call a retrospective corrected snapshot a true Point-in-Time backtest",
            "Do not tune RCR k on the same fold used to report its benefit",
            "Do not promote a candidate on a single season or selected player cases",
            "Do not interpret a risk score as a probability without calibration",
        ],
    }
    path = OUT / "KBL_2차지표_연구_프로토콜_v1.md"
    md = ["# KBL 2차 지표 연구 프로토콜 v1.0", "", f"동결일: {protocol['frozen_at']}", "", protocol['primary_question'], "", "## 연구 순서", ""]
    md += [f"{i}. {x}" for i,x in enumerate(protocol['evaluation_order'], 1)]
    md += ["", "## 평가 대상과 규칙", "", f"- 1차 예측 대상: {', '.join(protocol['targets']['primary'])}", f"- RCR 위험 대상: {protocol['targets']['rcr_risk_target']}", "- 평가 손실: MAE 우선, RMSE와 중앙절대오차 보조", "- 시간 순 롤링 평가를 사용하고 평가 시즌 정보로 파라미터를 선택하지 않는다.", "- 목표 시즌 미출전 선수는 per-game 오차에 포함하지 않고 별도 보고한다.", "", "## 현재 상태", "", "- 현재 자료는 사후 정정 스냅샷이며 진정한 Point-in-Time 검증은 완료되지 않았다.", "- 2025 시즌 결과는 RCR 설계에 이미 사용되어 독립 최종 홀드아웃으로 사용할 수 없다.", "- RCR은 현재 확률이나 자동 보정 변수가 아니라 연구용 진단 변수다.", "", "## 승격 기준", "", "- 단일 시즌이 아닌 복수 시간 분할에서 단순 기준보다 일관된 추가 정보가 확인될 것", "- 평가 시즌을 보지 않고 선택한 파라미터로 같은 평가 결과가 재현될 것", "- 큰 오차 위험군의 AUROC·top-20% MAE·calibration을 함께 보고할 것", "- 위 조건을 충족하기 전에는 집단별 k 보정을 운영에 넣지 않을 것", ""]
    path.write_text("\n".join(md), encoding="utf-8")
    write_json(OUT / "KBL_2차지표_연구_프로토콜_v1.json", protocol)

def build_pit_audit():
    em = json.loads((ROOT / "output/audit/execution_manifest.json").read_text(encoding="utf-8"))
    im = json.loads((ROOT / "output/audit/input_manifest.json").read_text(encoding="utf-8"))
    rr = json.loads((ROOT / "output/audit/raw_reconciliation.json").read_text(encoding="utf-8"))
    discrepancies = rr["raw_team_vs_normalized_db_differences"]
    audit = {
        "audit_version": "point-in-time-gap-audit-v1",
        "audited_at": "2026-09-12",
        "conclusion": "A true historical-vintage Point-in-Time backtest cannot yet be claimed from the available evidence.",
        "evidence": {
            "rcr_data_mode": "retrospective_corrected_snapshot",
            "forecast_cutoff_in_reference": "2025-10-01",
            "source_snapshot_hash_present": "snapshot_database" in im,
            "code_and_execution_hash_present": bool(em.get("files")),
            "hyperparameter_config_hash_present": "configs/projection_params.json" in im,
            "historical_vintage_versions_available": False,
            "official_posthoc_correction_history_available": False,
            "evaluation_rules_fully_frozen_before_2025": False,
        },
        "raw_reconciliation": {
            "object_files_checked": rr["object_files_checked"],
            "player_rows_checked": rr["player_rows_checked"],
            "player_field_mismatches": len(rr["player_field_mismatches"]),
            "match_mismatches": len(rr["match_mismatches"]),
            "normalized_bundle_errors": len(rr["normalized_bundle_errors"]),
            "raw_team_vs_normalized_differences": len(discrepancies),
            "differences": discrepancies,
            "status": "player/match/invariant checks pass; seven team-level source-vs-normalized differences remain unresolved",
        },
        "required_before_pit_claim": [
            "Archive the exact raw response or database vintage available at every cutoff",
            "Record cutoff timestamp, source version, parser/preprocessing hash, model hash, and parameter-selection window",
            "Re-run each target season using only data available before its cutoff",
            "Keep the final untouched season for independent evaluation",
            "Resolve or explicitly quarantine the seven team-level reconciliation differences",
        ],
        "source_hashes": {
            "execution_manifest": sha256(ROOT / "output/audit/execution_manifest.json"),
            "input_manifest": sha256(ROOT / "output/audit/input_manifest.json"),
            "raw_reconciliation": sha256(ROOT / "output/audit/raw_reconciliation.json"),
        },
    }
    write_json(OUT / "point_in_time_gap_audit.json", audit)
    md = ["# Point-in-Time 검증 공백 및 원자료 차이 감사", "", "## 결론", "", audit["conclusion"], "", "## 확인된 사실", "", "- RCR 참고 구현의 데이터 모드는 `retrospective_corrected_snapshot`이다.", "- 예측 cutoff 날짜와 코드·입력 해시는 기록되어 있다.", "- 당시 실제로 공개되어 있던 원자료의 역사적 버전과 사후 정정 이력은 확보되지 않았다.", "- 따라서 현재 결과는 시간 순 입력 규칙을 지킨 사후 재현 분석이지, 완전한 vintage Point-in-Time 백테스트로 부를 수 없다.", "", "## 원자료 정합성", "", f"- 선수 필드 불일치: {len(rr['player_field_mismatches'])}건", f"- 경기 매칭 불일치: {len(rr['match_mismatches'])}건", f"- 정규화 묶음 오류: {len(rr['normalized_bundle_errors'])}건", f"- 원자료 팀 합계와 정규화 DB 차이: {len(discrepancies)}건", "", "차이 7건은 선수·경기 매칭 실패가 아니라 팀 합계 단계의 출처와 정규화 값 차이다. 원인을 확정하기 전까지 운영 입력에서 자동으로 무시하지 않는다.", "", "## 다음 조치", ""]
    md += [f"{i}. {x}" for i,x in enumerate(audit["required_before_pit_claim"], 1)]
    (OUT / "point_in_time_gap_audit.md").write_text("\n".join(md), encoding="utf-8")

def build_rcr_benchmark():
    pairs_path = ROOT / "output/rcr/exploratory_error_check/results.json"
    diag_path = ROOT / "output/rcr/rcr_diagnostics.json"
    pairs_doc = json.loads(pairs_path.read_text(encoding="utf-8"))
    diag_doc = json.loads(diag_path.read_text(encoding="utf-8"))
    by_id = {p["player_id"]: p for p in diag_doc["players"]}
    rows = []
    for p in pairs_doc["pairs"]:
        d = by_id[p["player_id"]]
        h = d["history"]
        c = d.get("components", {})
        rows.append({
            **p,
            "n_seasons": h.get("n_seasons"),
            "effective_seasons": h.get("effective_seasons"),
            "rate_variance": h.get("rate_variance"),
            "mpg_variance": h.get("mpg_variance"),
            "rcr_rate_sd": c.get("rate_sd_log"),
            "rcr_mpg_sd": c.get("mpg_sd_log"),
            "abs_shift": c.get("absolute_log_mpg_shift"),
        })
    # The benchmark is deliberately descriptive and uses only signals available
    # before the target appearance in the archived reference implementation.
    signals = {
        "RCR_score_risk": [-r["score"] for r in rows],
        "history_volume_risk": [1 / math.sqrt(max(r["training_gp"], 1)) for r in rows],
        "effective_seasons_risk": [1 / math.sqrt(max(r["effective_seasons"], 1e-9)) for r in rows],
        "rate_variance_risk": [math.sqrt(max(r["rate_variance"], 0)) for r in rows],
        "mpg_variance_risk": [math.sqrt(max(r["mpg_variance"], 0)) for r in rows],
    }
    outcomes = ["absolute_ppg_error", "absolute_mpg_error"]
    metrics = [benchmark_metric(rows, name, sig, out) for out in outcomes for name,sig in signals.items()]
    result = {
        "benchmark_version": "rcr-vs-simple-baselines-descriptive-v1",
        "scope": "One 2025 design-exposed season; research only; no fitting or production change",
        "n": len(rows),
        "target_season": 2025,
        "large_error_label": "top 20% within the 110 paired players, fixed for this exploratory report",
        "signals": list(signals),
        "outcomes": outcomes,
        "metrics": metrics,
        "interpretation": [
            "RCR is evaluated as a ranking signal for large absolute error, not as a probability.",
            "The top-20% label is outcome-derived for descriptive comparison and is not an independent operational threshold.",
            "No Game Score-based signal is included until a point-in-time cross-season Game Score table is joined to the same cohort.",
            "No signal is promoted or calibrated from this one season.",
        ],
        "source_hashes": {str(p.relative_to(ROOT)): sha256(p) for p in [pairs_path, diag_path]},
        "rows": rows,
    }
    write_json(OUT / "rcr_baseline_benchmark.json", result)
    md = ["# RCR 대 단순 기준선 비교: 탐색 벤치마크", "", "## 범위", "", "2025년 설계 노출 자료에서 실제 오차가 있는 110명을 대상으로 계산했다. 결과는 연구용 순위 비교이며 운영 모델이나 보정 파라미터를 변경하지 않는다.", "", "## 비교 신호", "", "- RCR 점수 위험: `-RCR` (점수가 낮을수록 위험)", "- 이력 출전량 위험: `1 / sqrt(training_gp)`", "- 유효 시즌 수 위험: `1 / sqrt(effective_seasons)`", "- 생산성 변동성 위험: `sqrt(rate_variance)`", "- 출전시간 변동성 위험: `sqrt(mpg_variance)`", "", "## 평가 방법", "", "- 큰 오차는 해당 결과의 상위 20%로 정의했다.", "- Spearman 상관, AUROC, top-20% precision/recall, top-20% MAE와 전체 MAE 대비 lift를 계산했다.", "- 동일 시즌·동일 표본의 사후 비교이므로 독립 검증이나 인과 결론으로 해석하지 않는다.", "", "## 결과", "", "| 오차 | 신호 | Spearman rho | AUROC | Precision@20 | Recall@20 | Top20 MAE | 전체 MAE | Lift |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for m in metrics:
        md.append(f"| {m['outcome']} | {m['signal']} | {m['spearman_rho']:+.3f} | {m['auroc_top20_label']:.3f} | {m['precision_at_top20']:.3f} | {m['recall_at_top20']:.3f} | {m['top20_mean_absolute_error']:.3f} | {m['overall_mean_absolute_error']:.3f} | {m['top20_lift']:.3f} |")
    md += ["", "## 판정", "", "이 결과는 RCR이 단순 표본·변동성 기준보다 추가 정보를 주는지 확인하는 다음 연구의 기준표다. 현재 결과만으로 k 최적화, 위험 경계 설정, 자동 보정을 진행하지 않는다.", "", "다음 비교에는 시간 분할별 반복 평가와 Game Score/40 신호를 추가해야 한다.", ""]
    (OUT / "rcr_baseline_benchmark.md").write_text("\n".join(md), encoding="utf-8")

if __name__ == "__main__":
    build_protocol()
    build_pit_audit()
    build_rcr_benchmark()
    print(json.dumps({"output_dir": str(OUT), "files": sorted(p.name for p in OUT.iterdir())}, ensure_ascii=False, indent=2))
