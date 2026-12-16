# KBL Analytics & Statistical Projection System
> **한국프로농구(KBL) 고정밀 통계 예측, 선수 프로젝션 및 몬테카를로 시뮬레이션 엔진**

[![Go Version](https://img.shields.io/badge/Go-1.25.0-00ADD8?style=flat&logo=go)](https://golang.org)
[![License](https://img.shields.io/badge/License-Proprietary-blue.svg)]()

`kbl-analytics`는 KBL 공식 경기 기록과 선수 박스스코어를 바탕으로 선수별 성적, 단일 경기 승률, 정규시즌 순위를 예측합니다. 선수별 출전 시간을 팀당 200분으로 맞추고, 기본 10,000회 시뮬레이션으로 순위별 확률을 계산합니다. 과거 시즌 백테스트는 저장된 기록으로 예측을 재현하므로 경기 후 정정된 기록이 반영될 수 있습니다.

## 공식 기록이 정정되면 어떻게 저장하나

Go 수집기는 경기 ID와 선수 ID로 기존 기록을 찾고 원본 해시를 비교합니다. 동일한 응답을 다시 수집하면 기존 버전을 유지합니다. 기록이 바뀌면 직전 버전과 원본 응답 경로를 남기고, 현재 기록과 변경 이력을 하나의 SQLite 트랜잭션으로 저장합니다. [트랜잭션 시작](https://github.com/qqqqdh/kbl/blob/7e8715dcb3a8696a476a3963ff688f3aabb94b07/internal/repository/ingest.go#L170-L180) · [해시 비교와 버전 저장](https://github.com/qqqqdh/kbl/blob/7e8715dcb3a8696a476a3963ff688f3aabb94b07/internal/repository/ingest.go#L275-L310)

- **재수집과 정정** — 10득점을 다시 수집하면 버전은 1개입니다. 공식 기록을 12득점으로 고치면 새 버전이 직전 버전을 참조합니다. 잘못된 999득점 입력을 거절한 뒤에도 현재 기록은 12점입니다. [회귀 테스트](https://github.com/qqqqdh/kbl/blob/7e8715dcb3a8696a476a3963ff688f3aabb94b07/tests/e2e_test.go#L60-L92)
- **원본 대조** — 보관한 API 응답과 선수 기록 **26,472건**을 대조한 결과, 검사한 선수 필드의 불일치는 **0건**이었습니다. 팀 통계에서 정규화 때문에 달라진 항목은 별도로 기록했습니다. [대조 결과](https://github.com/qqqqdh/kbl/blob/7e8715dcb3a8696a476a3963ff688f3aabb94b07/output/audit/raw_reconciliation.json#L1-L24)

---

## 📌 목차
1. [핵심 기능](#-핵심-기능)
2. [통계 모델링 및 수학적 기초](#-통계-모델링-및-수학적-기초)
3. [시스템 아키텍처](#-시스템-아키텍처)
4. [설치 및 빌드](#-설치-및-빌드)
5. [CLI 사용 가이드](#-cli-사용-가이드)
6. [REST API 명세](#-rest-api-명세)
7. [테스트 및 품질 보증](#-테스트-및-품질-보증)
8. [공식 발간 문서](#-공식-발간-문서)

---

## 🚀 핵심 기능

### 1. 선수 단위 다차원 프로젝션 (Marcel Projection System)
- **4원 기회 분해 (4-Way Opportunity Decomposition)**:
  $$\text{Total PTS} = P(\text{GP} > 0) \times E[\text{GP} \mid \text{GP} > 0] \times E[\text{MPG} \mid \text{GP} > 0] \times \text{RatePerMinutePTS}$$
- **KBL 특화 에이징 커브 (Aging Curve)**: 피크 에이지 28세, 만 24세 이하 성장률(+4.5%), 만 31세 이상 노화 감쇠(-5.0%/년) 적용.
- **컨포멀 예측 구간 (Conformal Prediction Intervals)**: 비모수적 잔차 백분위수 기반 80% 및 90% 신뢰 구간 제공.

### 2. 구단 로스터 200분 정규화 및 팀 프로젝션
- **개막 확정 로스터 바인딩 (`player_season_context`)**: FA 이적, 외인 교체, 군 복무 복귀 등을 반영한 1,199건의 사전 확정 로스터 연동.
- **파워 가중 스타 티어링 로테이션 (Star-Tiering Minutes Balancer)**: $Weight_i = MPG_i^{1.35}$ 멱법칙 스케일링을 통해 주전 에이스(28~33분)와 벤치 선수의 출전시간을 현실적으로 배분.
- **KBL 외국인 선수 공식 규정 엄수**: 구단당 등록 외인 최대 2명, 코트 위 동시 출전 불가 원칙에 따른 외인 합산 40.0분 상한 제약.
- **구단 고유 수비력 (Empirical DRtg)**: 실측 상대 실점(`OppPoints`) 및 공격권(`Possessions`)을 반영하여 질식 수비팀의 수비 정체성 보존.

### 3. 정규시즌 구단 순위 및 6강 플레이오프 시드 예측
- 리그 10개 전 구단 270.0승 제로섬 정규화 및 피타고리안 기대 승률 기반 정규시즌 예상 순위 산출.
- 1~2위 4강 직행(`SEMIFINALS_BYE`), 3~6위 6강 플레이오프(`QUARTERFINALS`), 7~10위 탈락(`ELIMINATED`) 공식 시드 배정.

### 4. [P5] 맞대결 경기 시뮬레이터 (Head-to-Head Matchup Simulator)
- 두 구단 간의 단일 경기 맞대결 시뮬레이션: 예상 페이스, 팀별 예상 득점, 승률(Win Probability) 산출.
- 추천 스프레드(Recommended Spread: $-\text{Margin}$), 총 득점 기준점(Over/Under Line).
- 주전 5인 포지션별(가드, 포워드, 센터) 1:1 매치업 및 우세 구단(Advantage Team) 분석.

### 5. [P5] 10,000회 몬테카를로 정규시즌 시뮬레이터 (Monte Carlo Season Simulator)
- 정규시즌 공식 270경기(구단당 54경기)를 10,000회 무작위 시뮬레이션.
- KBL 공식 타이브레이커 순차 적용: **1순위 다승 $\rightarrow$ 2순위 상대 전적(H2H) $\rightarrow$ 3순위 득실 마진(Net Rating) $\rightarrow$ 4순위 다득점**.
- 1위 우승 %, 1~2위 4강 직행 %, 1~6위 플레이오프 진출 %, 1~10위 전 순위 분포 확률 및 90% 승수 신뢰 구간([5th, 95th]) 도출.

---

## 📐 통계 모델링 및 수학적 기초

### 1. KBL 실측 시뮬레이션 파라미터 (N=1,620경기 분석)
- **홈 코트 어드밴티지 (HCA)**: **$+1.25$점** (KBL 통산 실측 홈 승률 $54.5\%$)
- **경기 득실 마진 표준편차 ($\sigma_{margin}$)**: $\sqrt{166.48} = \mathbf{12.90}$점
- **단일 경기 승률 정규분포 CDF**:
  $$Z = \frac{(\text{Expected Home Score} - \text{Expected Away Score})}{12.90}$$
  $$P(\text{Home Win}) = \Phi(Z) = \frac{1}{2}\left[1 + \text{erf}\left(\frac{Z}{\sqrt{2}}\right)\right]$$

### 2. KBL 최적화 피타고리안 기대 승률 (Pythagorean Win Expectancy)
$$W\% = \frac{\text{PPG}^{\gamma}}{\text{PPG}^{\gamma} + \text{OppPPG}^{\gamma}}, \quad \gamma = 11.30$$
- KBL 40분 경기 환경 및 페이스에 최적화된 지수 $\gamma = 11.30$을 적용하여 승수 MAE 4.77승 달성.

### 3. 수학적 불변식(Invariants) 보존
- **리그 총 승수 불변식**: $\sum_{t=1}^{10} \text{ExpectedWins}_t = 270.0$
- **확률 총합 불변식**: $\sum \text{ChampionshipProb} = 100.0\%$, $\sum \text{PlayoffProb} = 600.0\%$

---

## 🏗️ 시스템 아키텍처

```
kbl/
├── cmd/
│   ├── kbl/                # 메인 CLI 엔트리포인트 (migrate, ingest, project, simulate 등)
│   └── collect/            # KBL 공식 데이터 크롤러 수집기
├── configs/
│   └── projection_params.json # 마르셀, 에이징, 벤치마크 모델 하이퍼파라미터
├── data/
│   └── raw/                # 변경 불가능한(Immutable) 원천 응답 JSON 아카이브
├── internal/
│   ├── config/             # 파라미터 로딩 및 범위 검증
│   ├── domain/             # 도메인 모델 (선수, 구단, 시뮬레이션, 데이터셋)
│   ├── http/               # REST API HTTP 서버 및 라우팅 핸들러
│   ├── ingestion/          # KBL 공식 API 클라이언트 및 파서
│   ├── metrics/            # 2차 지수 및 박스스코어 고급 계산기
│   ├── projection/         # 마르셀 엔진, 팀 프로젝션, 몬테카를로 시뮬레이터
│   └── repository/         # SQLite 영속성 계층, 멱등 마이그레이션, 감사 로그
├── docs/reports/           # 입문 가이드, 규격서, 평가 보고서 PDF
├── scripts/pdf_tools/      # 보고서 생성 스크립트
├── migrations/             # SQLite 스키마 DDL 마이그레이션 파일 (*.sql)
├── tests/                  # 종단간(E2E) 및 회귀 검증 테스트
└── kbl_analytics.db        # SQLite 프로덕션 데이터베이스
```

---

## 💻 설치 및 빌드

### 필수 요구사항
- **Go**: 1.25.0 이상
- **SQLite**: 내장 CGO-free modernc.org/sqlite 구동 (추가 라이브러리 불필요)
- **Python**: 3.10+ (PDF 리포트 생성기 실행 시 `reportlab`, `pypdf` 필요)

### 빌드 방법
```powershell
# 의존성 모듈 다운로드
go mod download

# KBL 통합 바이너리 빌드
go build -o kbl.exe ./cmd/kbl
```

---

## 📖 CLI 사용 가이드

저장소 루트에서 실행하세요. 기본 DB는 `kbl_analytics.db`이고, 시즌은 시작 연도로 지정합니다. 예를 들어 `-season 2025`는 2025–26 시즌입니다.

### 수집한 데이터 확인

```powershell
# 현재 DB의 품질 보고서를 JSON으로 저장
.\kbl.exe quality -output output/quality.json

# 별도 DB에 보관된 원본 응답만 사용해 두 시즌을 다시 수집
.\kbl.exe ingest -db output/replay.db -seasons 2024,2025 -offline
.\kbl.exe quality -db output/replay.db
```

`-offline`은 해당 시즌의 원본 응답이 `data/raw`에 있을 때 사용합니다. 공식 기록 정정 여부를 확인하려면 온라인에서 `ingest`에 `-refresh`를 지정하세요. [CLI 구현](cmd/kbl/main.go)

### 1. 단일 경기 맞대결 시뮬레이션 (`simulate-game`)
서울 SK(55)와 부산 KCC(60)의 2025시즌 맞대결 시뮬레이션:
```powershell
.\kbl.exe simulate-game -home 55 -away 60 -season 2025
```
**출력 예시:**
```json
{
  "season": 2025,
  "home_team_name": "서울 SK 나이츠",
  "away_team_name": "부산 KCC 이지스",
  "neutral_site": false,
  "expected_pace": 72.0,
  "expected_home_score": 80.9,
  "expected_away_score": 80.3,
  "expected_margin": 0.6,
  "home_win_probability": 0.520,
  "away_win_probability": 0.480,
  "recommended_spread": -0.6,
  "over_under_line": 161.2,
  "key_matchups": [
    {
      "position": "GUARD",
      "home_player": "오재현",
      "home_proj_ppg": 9.1,
      "away_player": "허웅",
      "away_proj_ppg": 11.2,
      "advantage_team": "부산 KCC 이지스"
    },
    {
      "position": "CENTER",
      "home_player": "자밀 워니",
      "home_proj_ppg": 19.3,
      "away_player": "드완 에르난데스",
      "away_proj_ppg": 13.9,
      "advantage_team": "서울 SK 나이츠"
    }
  ]
}
```

### 2. 정규시즌 10,000회 몬테카를로 시뮬레이션 (`simulate-season`)
270경기 정규시즌을 10,000회 무작위 시뮬레이션하여 최종 우승 및 시드 확률 도출:
```powershell
.\kbl.exe simulate-season -season 2025 -sims 10000
```
**출력 예시 요약:**
```json
{
  "target_season": 2025,
  "total_simulations": 10000,
  "teams": [
    {
      "team_id": "70",
      "team_name": "안양 정관장 레드부스터스",
      "expected_wins": 33.2,
      "expected_losses": 20.8,
      "win_interval_90": [27, 39],
      "championship_prob": 40.98,
      "semifinals_bye_prob": 62.78,
      "playoff_prob": 97.30
    },
    {
      "team_id": "60",
      "team_name": "부산 KCC 이지스",
      "expected_wins": 30.5,
      "expected_losses": 23.5,
      "win_interval_90": [24, 36],
      "championship_prob": 14.77,
      "semifinals_bye_prob": 32.03,
      "playoff_prob": 88.99
    }
  ]
}
```

### 3. 리그 10개 구단 정규시즌 순위 및 플레이오프 시드 예측 (`standings`)
```powershell
# 2026-2027 차기 시즌 공식 개막 로스터 기반 순위 예측
.\kbl.exe standings -season 2026

# 2025-2026 시즌 순위 예측
.\kbl.exe standings -season 2025
```

### 4. 단일 구단 로스터 200분 프로젝션 (`project-team`)
```powershell
.\kbl.exe project-team -team 55 -season 2026
```

### 5. 단일 선수 개별 프로젝션 (`project`)
```powershell
.\kbl.exe project -player 290123 -season 2025
```

### 6. 과거 시즌 롤링 백테스트 검증 (`backtest`)
```powershell
.\kbl.exe backtest -season 2024
```

### 7. 로컬 REST API 서버 기동 (`serve`)
```powershell
.\kbl.exe serve -port 8080
```

---

## 🌐 REST API 명세

| 엔드포인트 | 메서드 | 파라미터 | 설명 |
| :--- | :---: | :--- | :--- |
| `/` | `GET` | - | **통합 웹 대시보드 UI (시뮬레이터, 순위표, 선수 검색 인터페이스)** |
| `/health` | `GET` | - | 서비스 및 DB 헬스체크 |
| `/version` | `GET` | - | 엔진 버전 정보 조회 |
| `/api/v1/teams` | `GET` | - | KBL 10개 구단 ID 및 공식 명칭 목록 |
| `/api/v1/players` | `GET` | `season`(선택, 기본: 2025) | 등록 선수 목록 및 팀 매핑 조회 |
| `/api/v1/simulate/game` | `GET` | `home`, `away`, `season`, `neutral` | 두 구단 간 단일 경기 시뮬레이션 및 승률/스프레드 |
| `/api/v1/simulate/season` | `GET` | `season`, `sims` (기본: 10000) | 정규시즌 몬테카를로 시뮬레이션 확률 분포 |
| `/api/v1/standings` | `GET` | `season`(선택, 기본: 2025) | 10개 전 구단 정규시즌 순위 및 플레이오프 시드 |
| `/api/v1/teams/{id}/projection`| `GET`| `season`(선택, 기본: 2025) | 특정 구단의 로스터 200분 배분 및 팀 예상 성적 |
| `/api/v1/players/{id}/projection`| `GET`| `season`, `target_team_id`(선택) | 특정 선수의 볼륨, 효율 및 신뢰 구간 프로젝션 |
| `/api/v1/backtest/summary` | `GET` | `season`(선택, 기본: 2024) | 시즌별 모델 백테스트 오차 지표 (MAE, RMSE 등) |
| `/api/v1/quality` | `GET` | - | 데이터 감사 및 불일치 조정 로그 |

---

## 🧪 테스트 및 품질 보증

전체 10개 내부 패키지에 걸쳐 수학적 불변식과 데이터 무결성을 검증하는 자동화 단위/E2E 테스트가 구축되어 있습니다.

```powershell
# 전체 패키지 테스트 실행
go test -count=1 ./...

# 시뮬레이터 수학적 불변식 전용 테스트
go test -v -count=1 ./internal/projection -run TestSimulate
```

**검증 완료 항목:**
- ✅ 가우스 누적분포함수 대칭성: $\Phi(x) + \Phi(-x) = 1.0$
- ✅ KBL 실측 홈 어드밴티지 수렴: $\Phi(1.25 / 12.90) \approx 0.539$
- ✅ 몬테카를로 270만 경기 리그 총 승수 보존: $\sum \text{Wins} = 270.0$
- ✅ 1위~10위 확률 분포 총합 100.0% 보존
- ✅ 동일 구단 경기 요청 시 방어적 에러 반환 검증

---

## 📑 공식 발간 문서

시스템 설계 사양 및 실측 백테스트 검증 결과는 엄격한 **2페이지 규격(Exactly 2 Pages)**의 출판용 PDF로 컴파일되어 보관됩니다.

- **[KBL_통계예측시스템_입문가이드.pdf](docs/reports/KBL_통계예측시스템_입문가이드.pdf)** ([Markdown 가이드](docs/KBL_통계예측시스템_입문가이드.md))
  - KBL 통계 예측 엔진 입문 보고서 (오차 지표 MAE/RMSE/Coverage 해석법, 세이버메트릭스 용어 및 실전 독해 매뉴얼, 2페이지)
- **[KBL_Final_System_Specification_v3_0.pdf](docs/reports/KBL_Final_System_Specification_v3_0.pdf)**
  - KBL 최종 통합 구현 규격서 (공식 아키텍처 및 API 명세, 2페이지)
- **[KBL_Statistical_Projection_System_Evaluation_Report.pdf](docs/reports/KBL_Statistical_Projection_System_Evaluation_Report.pdf)**
  - KBL 통계 예측 시스템 평가 보고서 (8개 정규시즌 2,103경기 백테스트 실측 검증 보고서, 2페이지)

PDF를 다시 만들려면 [보고서 생성기](scripts/pdf_tools/generate_all_reports.py)와 [입문 가이드 생성기](scripts/pdf_tools/build_beginners_guide_pdf.py)의 `ROOT`를 로컬 저장소 경로로 수정한 뒤 실행하세요.

```powershell
python scripts/pdf_tools/generate_all_reports.py
python scripts/pdf_tools/build_beginners_guide_pdf.py
```

---

## 📄 라이선스
본 프로젝트의 코드 및 데이터베이스 모델은 KBL 통계 분석 전용으로 보호됩니다.
