# Game Score 변동성의 RCR 후보 신호 검증

직전 시즌 경기별 Game Score/40 변동성이 다음 시즌 예측오차를 구분하는지, 기존 RCR 및 단순 기준과 같은 평가 표본에서 탐색적으로 비교했다.

## 500분 기준 누적 결과

| 오차 | 신호 | n | Spearman rho | AUROC | Top20 MAE | 전체 MAE | Lift |
|---|---|---:|---:|---:|---:|---:|---:|
| absolute_ppg_error | RCR_score_risk | 194 | -0.054 | 0.421 | 1.788 | 2.168 | 0.825 |
| absolute_ppg_error | GameScore_sd_risk | 194 | -0.037 | 0.461 | 2.079 | 2.168 | 0.959 |
| absolute_ppg_error | GameScore_MAD_risk | 194 | -0.023 | 0.481 | 2.245 | 2.168 | 1.036 |
| absolute_ppg_error | GameScore_half_change_risk | 194 | -0.036 | 0.518 | 2.021 | 2.168 | 0.932 |
| absolute_ppg_error | history_volume_risk | 194 | +0.122 | 0.593 | 2.324 | 2.168 | 1.072 |
| absolute_ppg_error | MPG_variance_risk | 194 | -0.061 | 0.499 | 1.776 | 2.168 | 0.819 |
| absolute_mpg_error | RCR_score_risk | 194 | +0.049 | 0.515 | 4.720 | 4.616 | 1.023 |
| absolute_mpg_error | GameScore_sd_risk | 194 | -0.023 | 0.441 | 4.566 | 4.616 | 0.989 |
| absolute_mpg_error | GameScore_MAD_risk | 194 | +0.001 | 0.460 | 5.063 | 4.616 | 1.097 |
| absolute_mpg_error | GameScore_half_change_risk | 194 | +0.070 | 0.537 | 5.026 | 4.616 | 1.089 |
| absolute_mpg_error | history_volume_risk | 194 | +0.102 | 0.574 | 4.605 | 4.616 | 0.998 |
| absolute_mpg_error | MPG_variance_risk | 194 | +0.102 | 0.582 | 5.135 | 4.616 | 1.112 |
| absolute_gmsc40_change | RCR_score_risk | 194 | -0.025 | 0.478 | 2.175 | 2.366 | 0.920 |
| absolute_gmsc40_change | GameScore_sd_risk | 194 | +0.140 | 0.557 | 3.059 | 2.366 | 1.293 |
| absolute_gmsc40_change | GameScore_MAD_risk | 194 | +0.150 | 0.559 | 3.097 | 2.366 | 1.309 |
| absolute_gmsc40_change | GameScore_half_change_risk | 194 | +0.099 | 0.551 | 3.066 | 2.366 | 1.296 |
| absolute_gmsc40_change | history_volume_risk | 194 | +0.177 | 0.615 | 2.887 | 2.366 | 1.220 |
| absolute_gmsc40_change | MPG_variance_risk | 194 | -0.063 | 0.468 | 2.037 | 2.366 | 0.861 |

## 500분 기준 시즌별 Game Score/40 SD 결과

| 목표 시즌 | n | PPG AUROC | MPG AUROC | GmSc/40 변화 AUROC |
|---:|---:|---:|---:|---:|
| 2023 | 61 | 0.583 | 0.623 | 0.559 |
| 2024 | 68 | 0.352 | 0.279 | 0.594 |
| 2025 | 65 | 0.457 | 0.386 | 0.615 |

## 해석

Game Score/40 변동성을 RCR에 추가할 때는 변동성이 다음 시즌 오차의 위험 신호인지와 기존 RCR·출전량 기준보다 추가 정보를 주는지를 분리해서 봐야 한다. AUROC가 0.5 부근이고 top-20% lift가 1에 가까우면 위험 구분력이 약하다는 뜻이다. 특정 시즌 하나에서만 높은 값이 나오면 보정 파라미터를 정당화하지 않는다.

## 판정과 다음 단계

현재 결과는 Game Score 변동성을 RCR 보정 변수로 승격시키지 않는다. 새 시즌 반복, 선수 단위 bootstrap, 시즌별 방향 일관성, PTS/40·MPG·기존 RCR과의 중복 정보를 먼저 확인해야 한다. 2025는 설계 노출 폴드이며 자료는 역사적 Point-in-Time vintage가 아닌 사후 정정 스냅샷이다. k·위험 경계·자동 보정 로직은 변경하지 않았다.

산출 데이터: `gamescore_rcr_signal_validation.json` (Game Score 입력 SHA-256: `14dbc6d7fa713ed01549180a5a38b9b9fcbdf3fcf2697205751a2cc5ccfddff9`).
