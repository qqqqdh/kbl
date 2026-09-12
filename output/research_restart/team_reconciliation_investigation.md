# 7건 팀 합계 차이 원인 조사

원자료 team-record, player-stat 합계, 정규화 DB를 경기·팀 단위로 대조했다. 원본 응답은 변경하지 않고 파생 계산의 근거와 품질 플래그만 확인했다. 아래 표에는 감사 결과의 7개 팀 필드 차이와 별도로 확인된 선수 기록 누락 사례 1건을 함께 기록했다.

## 판정 요약

| 경기 | 팀 | 분류 | 핵심 관찰 | 조치 |
|---|---:|---|---|---|
| S47G01N101 | 35 | TEAM_SHOOTING_FIELD_ERROR | team-record FG total differs by one attempt or make; player-detail sums match normalized DB and points identity. | 선수 상세 합계를 파생 계산에 사용하고 원본·품질 플래그 유지 |
| S47G01N153 | 64 | TEAM_MINUTES_FIELD_ERROR | team-record reports 172:46, while all 12 player rows sum to 200:00; normalized DB uses the player-minute sum. | 선수 출전시간 합계 200분 사용, team-record 원본은 보존 |
| S47G01N4 | 60 | TEAM_SHOOTING_FIELD_ERROR | team-record FG total differs by one attempt or make; player-detail sums match normalized DB and points identity. | 선수 상세 합계를 파생 계산에 사용하고 원본·품질 플래그 유지 |
| S47G01N52 | 06 | MISSING_PLAYER_STAT_RECORD | team-record points 60 vs player-stat sum 45; 15 points and 24.37 player minutes are absent from the player-stat response. | 누락 선수 기록 보강 전까지 경기 품질 이슈로 격리 |
| S47G01N6 | 66 | TEAM_SHOOTING_FIELD_ERROR | team-record FG total differs by one attempt or make; player-detail sums match normalized DB and points identity. | 선수 상세 합계를 파생 계산에 사용하고 원본·품질 플래그 유지 |
| S47G01N7 | 55 | TEAM_SHOOTING_FIELD_ERROR | team-record FG total differs by one attempt or make; player-detail sums match normalized DB and points identity. | 선수 상세 합계를 파생 계산에 사용하고 원본·품질 플래그 유지 |

## 세부 근거

### S47G01N101 / 팀 35

- 선수 경기 행: 12개
- 팀 기록 점수: 84, 선수 합계: 84, 정규화 DB: 84
- 팀 기록 출전시간: 200.00분, 선수 합계: 200.00분
- 분류: TEAM_SHOOTING_FIELD_ERROR
- `fga`: team-record=60 / player-stat 합계=59 / normalized DB=59

### S47G01N153 / 팀 64

- 선수 경기 행: 12개
- 팀 기록 점수: 80, 선수 합계: 80, 정규화 DB: 80
- 팀 기록 출전시간: 172.77분, 선수 합계: 200.00분
- 분류: TEAM_MINUTES_FIELD_ERROR
- `total_minutes`: team-record=172.76666666666668 / player-stat 합계=200.0 / normalized DB=200.0

### S47G01N4 / 팀 60

- 선수 경기 행: 12개
- 팀 기록 점수: 67, 선수 합계: 67, 정규화 DB: 67
- 팀 기록 출전시간: 200.00분, 선수 합계: 200.00분
- 분류: TEAM_SHOOTING_FIELD_ERROR
- `fgm`: team-record=24 / player-stat 합계=25 / normalized DB=25
- `fga`: team-record=67 / player-stat 합계=68 / normalized DB=68

### S47G01N52 / 팀 06

- 선수 경기 행: 12개
- 팀 기록 점수: 60, 선수 합계: 45, 정규화 DB: 60
- 팀 기록 출전시간: 200.00분, 선수 합계: 175.63분
- 분류: MISSING_PLAYER_STAT_RECORD
- `points`: team-record=60 / player-stat 합계=45 / normalized DB=60
- `fgm`: team-record=21 / player-stat 합계=17 / normalized DB=21
- `fga`: team-record=67 / player-stat 합계=53 / normalized DB=67
- `fg3m`: team-record=6 / player-stat 합계=2 / normalized DB=6
- `fg3a`: team-record=26 / player-stat 합계=18 / normalized DB=26
- `ftm`: team-record=12 / player-stat 합계=9 / normalized DB=12
- `fta`: team-record=13 / player-stat 합계=10 / normalized DB=13
- `orb`: team-record=10 / player-stat 합계=9 / normalized DB=10
- `drb`: team-record=20 / player-stat 합계=17 / normalized DB=20
- `trb`: team-record=30 / player-stat 합계=26 / normalized DB=30
- `ast`: team-record=6 / player-stat 합계=5 / normalized DB=6
- `tov`: team-record=9 / player-stat 합계=8 / normalized DB=9
- `pf`: team-record=16 / player-stat 합계=12 / normalized DB=16
- `total_minutes`: team-record=200.0 / player-stat 합계=175.63333333333333 / normalized DB=200.0

### S47G01N6 / 팀 66

- 선수 경기 행: 12개
- 팀 기록 점수: 50, 선수 합계: 50, 정규화 DB: 50
- 팀 기록 출전시간: 200.00분, 선수 합계: 200.00분
- 분류: TEAM_SHOOTING_FIELD_ERROR
- `fgm`: team-record=15 / player-stat 합계=16 / normalized DB=16

### S47G01N7 / 팀 55

- 선수 경기 행: 12개
- 팀 기록 점수: 104, 선수 합계: 104, 정규화 DB: 104
- 팀 기록 출전시간: 200.00분, 선수 합계: 200.00분
- 분류: TEAM_SHOOTING_FIELD_ERROR
- `fgm`: team-record=44 / player-stat 합계=45 / normalized DB=45
- `fga`: team-record=80 / player-stat 합계=81 / normalized DB=81

## 운영 판단

감사 결과의 7개 팀 필드 차이는 team-record 응답의 1단위 슈팅 합계 오류 6건과 팀 출전시간 오류 1건으로 설명된다. 선수 상세 합계가 일치하는 경우 정규화 DB와 파생 계산은 선수 상세를 기준으로 유지하고 원본 team-record와 품질 플래그를 보존한다. S47G01N52는 player-stat 응답에서 한 선수의 기록이 누락된 별도 사례다. 이 경기의 팀 기록은 보존하되 선수 단위 Game Score와 선수·팀 균형 검증에서는 누락 기록을 보강할 때까지 격리한다.
