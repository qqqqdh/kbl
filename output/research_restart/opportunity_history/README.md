# 출전 기회 연구 실행 안내

주 문서: [출전기회 분해연구 결과](출전기회_분해연구_결과.md)

- [protocol.md](protocol.md): 계산 전 고정한 특징·모델·평가·판정 기준
- [results.json](results.json): 입력 1,504개 선수·시즌, 전 평가 예측, 학습 계수, 표본 흐름, 부트스트랩 구간, 보정표, 하위집단
- [input_manifest.json](input_manifest.json): 원본·입력·코드·프로토콜 해시
- [manifest.json](manifest.json): 산출물 해시
- [verification.json](verification.json): 독립 계산 검증
- history_only_2021.json ~ history_only_2025.json: 로스터 맥락을 쓰지 않은 동일 Go 엔진의 백테스트와 출전 기회 분해

## 재현

프로젝트 루트에서 아래 순서로 실행한다. Python에는 NumPy가 필요하다. 실행 환경은 Codex 기본 Python의 NumPy 2.3.5였다.

1. `go build -buildvcs=false -o tmp/opportunity_export.exe ./tools/opportunity_export`
2. `tmp/opportunity_export.exe`
3. `python tools/analyze_opportunity_history.py`
4. `python tools/verify_opportunity_history.py`

이 환경에서는 GOCACHE를 프로젝트의 tmp/go-build로 지정했다. DB는 tmp/opportunity_history/snapshot.db다. 직전 연구의 tmp/marcel_gs_incremental/snapshot.db를 읽기 전용으로 열어 SQLite backup으로 만든 사본이며, 원본 DB를 수정하지 않았다. 기존 로스터 포함 참고 비교는 직전 연구의 고정 backtest_2021~2025.json을 사용한다.

연구용 Go 래퍼의 GetContext는 빈 SeasonContext를 반환한다. 운영 GetContext와 모델 함수는 변경하지 않았다. 출전확률은 운영 EstimateOpportunity 함수를 직접 호출해 추출하고 p×GP×MPG×분당득점이 저장된 총득점 예측과 일치하는지 확인한다.

실행 전에 입력 해시를 검증한다. 데이터나 소스가 변하면 기존 manifest를 덮어써 통과시키지 말고 새 연구 버전에서 시작한다. 분석은 결과 파일을 재생성하므로 재실행 후 검증 파일과 manifest를 일치시켜 보관해야 한다.

## 검증 범위

과거 경기별 기록에서 입력과 실제값을 독립 재집계했다. 출전확률은 볼록 목적함수의 기울기를 확인하고, GP·MPG 보정은 다른 수치해법인 확장 최소제곱으로 다시 계산했다. 전 후보 단계의 곱과 pooled/시즌별 MAE를 대조했다. 선수 bootstrap 전체를 별도 구현으로 다시 돌리거나 당시 원자료를 복원한 검증은 아니다.

`go test -buildvcs=false ./tools/opportunity_export ./internal/projection ./internal/metrics` 통과. 연구 exporter는 빌드 확인이며 독립 테스트 케이스는 없고, 기존 projection·metrics 테스트가 통과했다.

## 해석상 중요한 경계

출전확률 Brier 개선은 **로스터를 제외한 동일 조건**에서 확인됐다. 로스터를 사용하는 현재 모델 전체보다 성능이 높다는 결론이 아니다. 과거 roster payload의 source·known_at 값과 역사적 원문 증거를 구분한다. 현재는 사후 스냅샷 연구이고 2025도 독립 홀드아웃이 아니다.

주 평가 후보는 906개 선수·시즌이며 실제 출전 465개와 미출전 441개를 모두 포함한다. 앞선 GS 연구의 410개 출전자 표본과 직접 성능 개선율을 계산할 수 없다.
