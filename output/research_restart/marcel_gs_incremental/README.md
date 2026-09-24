# 2026-09-17 연구 실행 안내

- 먼저 읽을 문서: [Marcel GS 증분연구 결과](Marcel_GS_증분연구_결과.md)
- 결과 계산 전 고정한 설계: [protocol.md](protocol.md)
- 전 선수 입력·시간순 예측·계수·2,000회 재학습 구간: [results.json](results.json)
- 코드·매개변수·원본 DB의 최초 해시: [input_manifest.json](input_manifest.json)
- 실행 산출물 해시: [manifest.json](manifest.json)
- 별도 계산법으로 특징·회귀 예측·MAE를 검증한 결과: [verification.json](verification.json)
- 운영 백테스트 원본 출력: backtest_2021.json ~ backtest_2025.json

이번 연구는 운영 코드를 수정하지 않는다. 과거 40M-Load 파일은 업데이트 이전의 연구 이력으로 남기며, 파일의 병존을 현재 정의의 충돌로 취급하지 않는다. 이번 연구에서 40M-Load의 최신 정의를 새로 확정하지 않았다.

## 재현

프로젝트 루트에서 NumPy가 설치된 Python으로 `tools/analyze_marcel_gs_incremental.py`를 실행한다. 분석은 보존된 `tmp/marcel_gs_incremental/snapshot.db`와 현재 소스로 빌드한 `tmp/marcel_gs_research.exe`를 사용한다. 실행 전에 입력 해시가 동결값과 같은지 검사한다. 이 DB 사본은 SQLite backup으로 읽기 전용 원본에서 생성했으며 Go CLI의 자동 마이그레이션은 사본에만 적용했다.

바이너리 재빌드 명령은 `go build -buildvcs=false -o tmp/marcel_gs_research.exe ./cmd/kbl`이다. 이 환경에서는 GOCACHE를 프로젝트의 tmp/go-build로 지정했다. 실행한 Python은 Codex 기본 런타임의 NumPy 2.3.5 환경이다.

분석 후 `tools/verify_marcel_gs_incremental.py`를 실행한다. 검증은 분석 함수들을 가져오지 않고 DB의 개별 기록을 합산하고, 확장 최소제곱으로 회귀를 다시 계산한다. 부트스트랩 전체를 독립 재실행하지는 않는다.

동결 입력이 달라지면 기존 manifest를 덮어써 통과시키지 말고 새 버전의 연구 디렉터리에서 시작한다. 데이터·모델 버전이 달라진 결과는 이번 결과와 같은 실험으로 취급하지 않는다.

## 검증 기록

`go test -buildvcs=false ./internal/projection ./internal/metrics` 통과. GS 입력 980개 선수·시즌과 보정 예측 2,380개를 별도 계산법으로 확인했다. 미래 미출전 선수의 저장 예측도 이 검증 수에 포함되며, 주 성능 평가 수는 410개 선수·시즌이다.

보고서의 출전시간/분당 득점 대입 진단은 주 실험 결과를 확인한 뒤 추가한 사후 설명이다. 주 비교의 모델·예측·평가 표본·부트스트랩·판정 기준을 변경하지 않았다. 미래 정답을 사용하는 만큼 실제 운영 성능으로 인용하면 안 된다.
