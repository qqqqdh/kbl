# RCR 대 단순 기준선 비교: 탐색 벤치마크

## 범위

2025년 설계 노출 자료에서 실제 오차가 있는 110명을 대상으로 계산했다. 결과는 연구용 순위 비교이며 운영 모델이나 보정 파라미터를 변경하지 않는다.

## 비교 신호

- RCR 점수 위험: `-RCR` (점수가 낮을수록 위험)
- 이력 출전량 위험: `1 / sqrt(training_gp)`
- 유효 시즌 수 위험: `1 / sqrt(effective_seasons)`
- 생산성 변동성 위험: `sqrt(rate_variance)`
- 출전시간 변동성 위험: `sqrt(mpg_variance)`

## 평가 방법

- 큰 오차는 해당 결과의 상위 20%로 정의했다.
- Spearman 상관, AUROC, top-20% precision/recall, top-20% MAE와 전체 MAE 대비 lift를 계산했다.
- 동일 시즌·동일 표본의 사후 비교이므로 독립 검증이나 인과 결론으로 해석하지 않는다.

## 결과

| 오차 | 신호 | Spearman rho | AUROC | Precision@20 | Recall@20 | Top20 MAE | 전체 MAE | Lift |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| absolute_ppg_error | RCR_score_risk | -0.058 | 0.506 | 0.182 | 0.182 | 1.723 | 1.935 | 0.891 |
| absolute_ppg_error | history_volume_risk | -0.210 | 0.388 | 0.045 | 0.045 | 1.510 | 1.935 | 0.781 |
| absolute_ppg_error | effective_seasons_risk | -0.173 | 0.388 | 0.091 | 0.091 | 1.559 | 1.935 | 0.806 |
| absolute_ppg_error | rate_variance_risk | -0.204 | 0.426 | 0.136 | 0.136 | 1.520 | 1.935 | 0.786 |
| absolute_ppg_error | mpg_variance_risk | -0.074 | 0.501 | 0.182 | 0.182 | 1.705 | 1.935 | 0.881 |
| absolute_mpg_error | RCR_score_risk | +0.127 | 0.617 | 0.227 | 0.227 | 5.925 | 4.992 | 1.187 |
| absolute_mpg_error | history_volume_risk | -0.013 | 0.502 | 0.182 | 0.182 | 5.093 | 4.992 | 1.020 |
| absolute_mpg_error | effective_seasons_risk | -0.010 | 0.530 | 0.227 | 0.227 | 5.277 | 4.992 | 1.057 |
| absolute_mpg_error | rate_variance_risk | +0.051 | 0.520 | 0.227 | 0.227 | 5.947 | 4.992 | 1.191 |
| absolute_mpg_error | mpg_variance_risk | +0.111 | 0.634 | 0.318 | 0.318 | 5.796 | 4.992 | 1.161 |

## 판정

이 결과는 RCR이 단순 표본·변동성 기준보다 추가 정보를 주는지 확인하는 다음 연구의 기준표다. 현재 결과만으로 k 최적화, 위험 경계 설정, 자동 보정을 진행하지 않는다.

다음 비교에는 시간 분할별 반복 평가와 Game Score/40 신호를 추가해야 한다.
