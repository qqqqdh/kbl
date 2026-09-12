# KBL 2차 지표 연구 프로토콜 v1.0

동결일: 2026-09-12

Do secondary metrics add reproducible, point-in-time information beyond simple volume and the v2 baseline?

## 연구 순서

1. Freeze v2 baseline, data provenance, cohort, targets, and losses
2. Audit Point-in-Time evidence and label retrospective analyses explicitly
3. Evaluate Game Score/40 measurement and next-season incremental information
4. Evaluate RCR as a risk-diagnostic variable against simple baselines
5. Only if incremental value is replicated, test k=0 -> common k -> partial pooling
6. Evaluate dUSG% and 40M-Load after their denominators and target outcomes are fixed

## 평가 대상과 규칙

- 1차 예측 대상: next_season_ppg, next_season_mpg
- RCR 위험 대상: large absolute next-season error, threshold fixed at top 20% within each evaluation fold
- 평가 손실: MAE 우선, RMSE와 중앙절대오차 보조
- 시간 순 롤링 평가를 사용하고 평가 시즌 정보로 파라미터를 선택하지 않는다.
- 목표 시즌 미출전 선수는 per-game 오차에 포함하지 않고 별도 보고한다.

## 현재 상태

- 현재 자료는 사후 정정 스냅샷이며 진정한 Point-in-Time 검증은 완료되지 않았다.
- 2025 시즌 결과는 RCR 설계에 이미 사용되어 독립 최종 홀드아웃으로 사용할 수 없다.
- RCR은 현재 확률이나 자동 보정 변수가 아니라 연구용 진단 변수다.

## 승격 기준

- 단일 시즌이 아닌 복수 시간 분할에서 단순 기준보다 일관된 추가 정보가 확인될 것
- 평가 시즌을 보지 않고 선택한 파라미터로 같은 평가 결과가 재현될 것
- 큰 오차 위험군의 AUROC·top-20% MAE·calibration을 함께 보고할 것
- 위 조건을 충족하기 전에는 집단별 k 보정을 운영에 넣지 않을 것
