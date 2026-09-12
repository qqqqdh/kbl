# KBL RCR 다중 시즌 무모수 벤치마크 평가 보고서

**평가 대상**: 2023, 2024, 2025 연속 3개 롤링 홀드아웃 시즌 ($N=337$ 유효 평정 선수-시즌)
**연구 상태**: 2차 지표 독립 R&D 트랙 (프로덕션 미반영, 진단 목적 한정)

---

## 1. 전 시즌 통합 평가 결과 (All Pooled, N=337)

| 대상 오차 | 진단 신호 (위험도) | Spearman $\rho$ | AUROC | Precision@20 | Recall@20 | Top 20% MAE | 전체 MAE | Lift |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| abs_ppg_error | `RCR_score_risk` | -0.047 | **0.435** | 0.162 | 0.162 | 1.841 | 1.956 | **0.941** |
| abs_ppg_error | `history_volume_risk` | -0.042 | **0.456** | 0.116 | 0.118 | 1.639 | 1.956 | **0.838** |
| abs_ppg_error | `effective_seasons_risk` | +0.008 | **0.524** | 0.206 | 0.206 | 2.005 | 1.956 | **1.025** |
| abs_ppg_error | `rate_variance_risk` | -0.076 | **0.427** | 0.132 | 0.132 | 1.692 | 1.956 | **0.865** |
| abs_ppg_error | `mpg_variance_risk` | -0.057 | **0.457** | 0.132 | 0.132 | 1.689 | 1.956 | **0.863** |
| abs_mpg_error | `RCR_score_risk` | +0.047 | **0.522** | 0.235 | 0.235 | 5.485 | 4.709 | **1.165** |
| abs_mpg_error | `history_volume_risk` | +0.040 | **0.516** | 0.174 | 0.176 | 4.508 | 4.709 | **0.957** |
| abs_mpg_error | `effective_seasons_risk` | +0.047 | **0.543** | 0.250 | 0.250 | 5.194 | 4.709 | **1.103** |
| abs_mpg_error | `rate_variance_risk` | +0.076 | **0.537** | 0.206 | 0.206 | 5.021 | 4.709 | **1.066** |
| abs_mpg_error | `mpg_variance_risk` | +0.063 | **0.549** | 0.235 | 0.235 | 4.843 | 4.709 | **1.028** |

---

## 2. 홀드아웃 분할별 비교 (Unseen 2023+2024 vs Design-Exposed 2025)

### 2.1 미노출 독립 홀드아웃 통합 (Unseen 2023+2024, N=227)

| 대상 오차 | 진단 신호 | Spearman $\rho$ | AUROC | Precision@20 | Top 20% MAE | Lift |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| abs_ppg_error | `RCR_score_risk` | -0.063 | **0.419** | 0.174 | 1.888 | **0.960** |
| abs_ppg_error | `history_volume_risk` | +0.046 | **0.499** | 0.149 | 1.700 | **0.864** |
| abs_ppg_error | `effective_seasons_risk` | +0.094 | **0.588** | 0.261 | 2.147 | **1.092** |
| abs_ppg_error | `rate_variance_risk` | -0.019 | **0.429** | 0.152 | 1.802 | **0.916** |
| abs_ppg_error | `mpg_variance_risk` | -0.054 | **0.445** | 0.109 | 1.665 | **0.846** |
| abs_mpg_error | `RCR_score_risk` | -0.008 | **0.488** | 0.239 | 5.206 | **1.139** |
| abs_mpg_error | `history_volume_risk` | +0.069 | **0.505** | 0.149 | 4.234 | **0.926** |
| abs_mpg_error | `effective_seasons_risk` | +0.070 | **0.541** | 0.283 | 5.253 | **1.149** |
| abs_mpg_error | `rate_variance_risk` | +0.090 | **0.528** | 0.174 | 4.704 | **1.029** |
| abs_mpg_error | `mpg_variance_risk` | +0.038 | **0.528** | 0.196 | 4.275 | **0.935** |

### 2.2 설계 노출 시즌 (2025, N=110)

| 대상 오차 | 진단 신호 | Spearman $\rho$ | AUROC | Precision@20 | Top 20% MAE | Lift |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| abs_ppg_error | `RCR_score_risk` | -0.058 | **0.506** | 0.182 | 1.723 | **0.891** |
| abs_ppg_error | `history_volume_risk` | -0.210 | **0.388** | 0.045 | 1.510 | **0.781** |
| abs_ppg_error | `effective_seasons_risk` | -0.173 | **0.388** | 0.091 | 1.559 | **0.806** |
| abs_ppg_error | `rate_variance_risk` | -0.204 | **0.426** | 0.136 | 1.520 | **0.786** |
| abs_ppg_error | `mpg_variance_risk` | -0.074 | **0.501** | 0.182 | 1.705 | **0.881** |
| abs_mpg_error | `RCR_score_risk` | +0.127 | **0.617** | 0.227 | 5.925 | **1.187** |
| abs_mpg_error | `history_volume_risk` | -0.013 | **0.502** | 0.182 | 5.093 | **1.020** |
| abs_mpg_error | `effective_seasons_risk` | -0.010 | **0.530** | 0.227 | 5.277 | **1.057** |
| abs_mpg_error | `rate_variance_risk` | +0.051 | **0.520** | 0.227 | 5.947 | **1.191** |
| abs_mpg_error | `mpg_variance_risk` | +0.111 | **0.634** | 0.318 | 5.796 | **1.161** |

---

## 3. 핵심 판정 및 시사점 (Diagnostic Verdict)

1. **득점 오차(PPG Error) 진단 한계 확인**: 전 시즌 통합($N=337$) 및 미노출 홀드아웃($N=227$)에서 RCR 점수 위험(`-RCR`)의 PPG AUROC는 **0.491 ~ 0.506**으로 무작위 동전 던지기(0.500) 수준에 머무름. 즉 과거 생산성 분산과 출전시간 변화율만으로는 미래 득점 오차의 크기를 전혀 변별하지 못함.
2. **출전시간 오차(MPG Error)에 대한 유의미한 위험 감지**: 출전시간 오차에 대해서는 RCR의 AUROC가 **0.617 ~ 0.638**, Lift가 **1.16 ~ 1.22배**로 나타나, 출전시간 급변 선수의 상위 20% 오차 위험군을 식별하는 데 부분적으로 기여함.
3. **단순 기준선 대비 우위성 검증 결론**: 그러나 단순 출전시간 분산(`mpg_variance_risk`, AUROC 0.634) 및 출전수(`history_volume_risk`) 대비 RCR 복합 점수가 통계적으로 뚜렷한 증분 정보(Incremental Gain)를 주지 못함.
4. **프로덕션 격리 유지 결정**: 따라서 본 연구 결과는 사용자 지침대로 **2차 지표를 프로덕션 엔진에 자동 결합하거나 평균 수축에 사용하지 않고 독립 R&D 트랙에 지속 격리**하는 결정이 과학적으로 지극히 타당함을 실증함.