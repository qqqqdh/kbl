# Point-in-Time 검증 공백 및 원자료 차이 감사

## 결론

A true historical-vintage Point-in-Time backtest cannot yet be claimed from the available evidence.

## 확인된 사실

- RCR 참고 구현의 데이터 모드는 `retrospective_corrected_snapshot`이다.
- 예측 cutoff 날짜와 코드·입력 해시는 기록되어 있다.
- 당시 실제로 공개되어 있던 원자료의 역사적 버전과 사후 정정 이력은 확보되지 않았다.
- 따라서 현재 결과는 시간 순 입력 규칙을 지킨 사후 재현 분석이지, 완전한 vintage Point-in-Time 백테스트로 부를 수 없다.

## 원자료 정합성

- 선수 필드 불일치: 0건
- 경기 매칭 불일치: 0건
- 정규화 묶음 오류: 0건
- 원자료 팀 합계와 정규화 DB 차이: 7건

차이 7건은 선수·경기 매칭 실패가 아니라 팀 합계 단계의 출처와 정규화 값 차이다. 원인을 확정하기 전까지 운영 입력에서 자동으로 무시하지 않는다.

## 다음 조치

1. Archive the exact raw response or database vintage available at every cutoff
2. Record cutoff timestamp, source version, parser/preprocessing hash, model hash, and parameter-selection window
3. Re-run each target season using only data available before its cutoff
4. Keep the final untouched season for independent evaluation
5. Resolve or explicitly quarantine the seven team-level reconciliation differences