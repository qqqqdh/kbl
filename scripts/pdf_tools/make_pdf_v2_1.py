import os
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_NAME = 'MalgunGothic'
FONT_NAME_BOLD = 'MalgunGothic-Bold'
pdfmetrics.registerFont(TTFont(FONT_NAME, 'C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont(FONT_NAME_BOLD, 'C:/Windows/Fonts/malgunbd.ttf'))

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_header_footer(num_pages)
            super().showPage()
        super().save()

    def draw_header_footer(self, page_count):
        self.saveState()
        self.setFont(FONT_NAME, 8)
        self.setFillColor(colors.HexColor('#64748b'))

        if self._pageNumber > 1:
            self.drawString(40, 808, "KBL 선수 성적 예측 시스템 - MVP 구현 청사진 & 아키텍처 규격서 (v2.1)")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(40, 802, 555, 802)

            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(555, 26, page_text)
            self.drawString(40, 26, "CONFIDENTIAL - KBL Analytics Production Specification v2.1")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(40, 36, 555, 36)

        self.restoreState()

def build_pdf_v2_1(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=38,
        rightMargin=38,
        topMargin=44,
        bottomMargin=44
    )

    cover_badge_style = ParagraphStyle(
        'CoverBadge',
        fontName=FONT_NAME_BOLD,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#ffffff')
    )

    cover_title_style = ParagraphStyle(
        'CoverTitle',
        fontName=FONT_NAME_BOLD,
        fontSize=21,
        leading=28,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=10
    )

    cover_sub_style = ParagraphStyle(
        'CoverSub',
        fontName=FONT_NAME,
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor('#475569'),
        spaceAfter=20
    )

    h1_style = ParagraphStyle(
        'Heading1_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=12,
        leading=16,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=12,
        spaceAfter=5,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'Heading2_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=10,
        leading=13,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=9,
        spaceAfter=4,
        keepWithNext=True
    )

    h3_style = ParagraphStyle(
        'Heading3_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#2563eb'),
        spaceBefore=6,
        spaceAfter=3,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body_Custom',
        fontName=FONT_NAME,
        fontSize=8,
        leading=12,
        textColor=colors.HexColor('#1e293b'),
        spaceAfter=4
    )

    bullet_style = ParagraphStyle(
        'Bullet_Custom',
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=11.5,
        textColor=colors.HexColor('#334155'),
        spaceAfter=2,
        leftIndent=8
    )

    formula_style = ParagraphStyle(
        'FormulaText',
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=11,
        textColor=colors.HexColor('#1e3a8a')
    )

    code_style = ParagraphStyle(
        'CodeStyle',
        fontName=FONT_NAME,
        fontSize=6.8,
        leading=9,
        textColor=colors.HexColor('#f8fafc')
    )

    table_header_style = ParagraphStyle(
        'TableHeader',
        fontName=FONT_NAME_BOLD,
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#0f172a'),
        alignment=1
    )

    table_cell_style = ParagraphStyle(
        'TableCell',
        fontName=FONT_NAME,
        fontSize=7.2,
        leading=10,
        textColor=colors.HexColor('#334155')
    )

    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        fontName=FONT_NAME_BOLD,
        fontSize=7.2,
        leading=10,
        textColor=colors.HexColor('#0f172a')
    )

    story = []

    # ==================== [COVER PAGE] ====================
    story.append(Spacer(1, 30))
    
    badge_p = Paragraph("MVP IMPLEMENTATION BLUEPRINT & PRODUCTION SPECIFICATION v2.1", cover_badge_style)
    badge_table = Table([[badge_p]], colWidths=[370])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 4.5),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 12))

    story.append(Paragraph("KBL 선수 성적 예측 및 분석 시스템<br/>MVP 구현 청사진 & 프로덕션 규격서", cover_title_style))
    story.append(Paragraph("파라미터 설정 분리, 경험적 잔차 분위수 예측구간, MetricContext 인터페이스 및 단계별 롤아웃", cover_sub_style))
    story.append(Spacer(1, 10))

    # v2.1 6대 핵심 보완사항 표
    review_summary = [
        [Paragraph("<b>📋 v2.1 6대 핵심 엔지니어링 보완 사항</b>", h3_style)],
        [Paragraph("1. <b>임의 보정값의 외부 설정 분리 & 백테스트 튜닝</b>: 에이징 감쇠, 상무 계수, 신인 외인 prior 등을 JSON 설정 파일로 추출하고 롤링 백테스트로 최적화", bullet_style)],
        [Paragraph("2. <b>동적 잔차 분위수(Empirical Quantiles) 구간 추정</b>: 단일 정규분포 가정 탈피, 선수 그룹별(주전/벤치/신인/외인) 실제 오차 분포 및 커버리지 검증 적용", bullet_style)],
        [Paragraph("3. <b>프로덕션 메타데이터 & Lineup 스키마 정규화</b>: 수집시각, 데이터 버전, 추정/실측 플래그, 품질 플래그, 선수 ID 배열([]string) 라인업 정규화", bullet_style)],
        [Paragraph("4. <b>MetricContext 기반 인터페이스 설계</b>: PlayerBox뿐 아니라 TeamBox, OpponentBox, OnCourtPoss를 캡슐화한 컨텍스트 주입 패턴 확립", bullet_style)],
        [Paragraph("5. <b>3원 독립 분해 모델 (GP vs MPG vs Rate)</b>: 경기수(내구성), 출전시간(역할/나이), 분당 생산력(기량)을 독립 예측하여 부상 선수 과도한 중복 감쇠 차단", bullet_style)],
        [Paragraph("6. <b>KBL 데이터 파이프라인 리스크 관리 & 현실적 MVP 범위 확정</b>: 수집 안정성/재시도 정책 수립 및 Phase 1(박스스코어+Marcel+SQLite+API) 우선 착수", bullet_style)],
    ]
    r_table = Table(review_summary, colWidths=[518])
    r_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 7),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 7),
    ]))
    story.append(r_table)
    story.append(Spacer(1, 14))

    meta_data = [
        [Paragraph("<b>문서 버전</b>", body_style), Paragraph("v2.1.0 (MVP Implementation Blueprint)", body_style)],
        [Paragraph("<b>작성 일자</b>", body_style), Paragraph("2026년 9월 11일", body_style)],
        [Paragraph("<b>1차 구현 대상</b>", body_style), Paragraph("Phase 1 MVP (Tier 1 박스스코어 ➔ Marcel ➔ SQLite ➔ REST API ➔ 백테스트)", body_style)],
        [Paragraph("<b>기술 스택</b>", body_style), Paragraph("Go (Golang) 1.22+, SQLite, Gin/Fiber or net/http, go:embed", body_style)],
    ]
    meta_table = Table(meta_data, colWidths=[100, 418])
    meta_table.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,0), 1.5, colors.HexColor('#1e3a8a')),
        ('LINEBELOW', (0,-1), (-1,-1), 1.5, colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 4.5),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f1f5f9')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4.5),
    ]))
    story.append(meta_table)

    story.append(PageBreak())

    # ==================== [SECTION 1: MVP ROADMAP] ====================
    story.append(Paragraph("1. 단계별 구현 로드맵 (Phased Implementation Roadmap)", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "본 프로젝트는 데이터 가용성과 구현 복잡도를 고려하여 <b>3단계 점진적 롤아웃 전략</b>을 수립합니다. "
        "모든 기능의 1차 착수가 아닌, <b>Phase 1 MVP를 가장 견고하게 완성한 후 상위 계층으로 확장</b>합니다.", body_style
    ))

    roadmap_data = [
        [Paragraph("단계 (Phase)", table_header_style), Paragraph("데이터 원천", table_header_style), Paragraph("구현 범위 및 기능 명세", table_header_style), Paragraph("목표 산출물 및 검증", table_header_style)],
        [
            Paragraph("<b>Phase 1<br/>(MVP 착수)</b>", table_cell_bold),
            Paragraph("Tier 1<br/>박스스코어", table_cell_style),
            Paragraph("• 경기별/선수별/팀별 박스스코어 수집 및 SQLite 적재<br/>• Marcel 기반 MPG, PPG, RPG, APG, 3PM 프로젝션<br/>• TS%, eFG%, USG%, AST/TO 계산 및 0 나눗셈 방어<br/>• 3원 분해(GP, MPG, Rate) 및 잔차 분위수 예측구간<br/>• 시즌별 롤링 백테스트 엔진 (MAE, RMSE, Coverage)", table_cell_style),
            Paragraph("<b>Go CLI + REST API</b><br/>(단일 바이너리 MVP 완성,<br/>과거 3시즌 백테스트 통과)", table_cell_style)
        ],
        [
            Paragraph("<b>Phase 2<br/>(라인업 확장)</b>", table_cell_bold),
            Paragraph("Tier 2<br/>PBP & 교체로그", table_cell_style),
            Paragraph("• 문자중계 PBP 파싱 및 5인 Lineup Stint 테이블 적재<br/>• 코트 위 실측 포제션(On-Court Possessions) 산출<br/>• 정밀 On/Off Net Rating 및 라인업 기반 DRtg 산출", table_cell_style),
            Paragraph("<b>라인업 임팩트 API</b><br/>(선수 코트 출전 마진 대시보드 연동)", table_cell_style)
        ],
        [
            Paragraph("<b>Phase 3<br/>(공간/고급 분석)</b>", table_cell_bold),
            Paragraph("Tier 3<br/>슛 2D 좌표<br/>+ 트래킹", table_cell_style),
            Paragraph("• 슛 좌표계 정규화 및 5대 Shot Zone 분류<br/>• 기대 득점(xPTS) 및 슈팅 부가가치(PAE) 산출<br/>• 웹 대시보드 코트 인터랙티브 샷 차트 시각화<br/>• <i>(트래킹 API 확보 시) 매치업 DFG% Diff 연동</i>", table_cell_style),
            Paragraph("<b>풀스펙 비주얼 대시보드</b><br/>(인터랙티브 샷 차트 및 스카우팅 리포트 완성)", table_cell_style)
        ],
    ]
    rm_table = Table(roadmap_data, colWidths=[65, 75, 255, 123])
    rm_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(rm_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 2: PARAMETER & UNCERTAINTY] ====================
    story.append(Paragraph("2. 파라미터 분리 및 정밀 예측 모델링", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("2.1 파라미터 외부 설정화 (`configs/projection_params.json`)", h2_style))
    story.append(Paragraph(
        "기존의 임의적인 하드코딩 보정값을 제거하고, <b>외부 JSON 설정 파일로 분리하여 백테스트를 통해 데이터 기반으로 튜닝</b>합니다.", body_style
    ))

    config_json_sample = """{
  "marcel": { "weight_t1": 5.0, "weight_t2": 4.0, "weight_t3": 3.0, "c_counting": 600.0, "c_rate": 1000.0 },
  "aging": { "peak_age": 28, "dev_rate_u24": 0.018, "decline_rate_31p": 0.045, "mpg_decline_31p": 0.06 },
  "adjustments": {
    "military_return_rate_factor": 0.94,
    "military_return_mpg_factor": 0.85,
    "rookie_foreign_prior_discount": 0.92,
    "coach_change_pace_reversion": 0.50
  },
  "benchmarks": { "kbl_standard_pace": 74.5, "league_gp_limit": 54 }
}"""
    cfg_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in config_json_sample.split('\n')]
    cfg_table = Table(cfg_lines, colWidths=[518])
    cfg_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(cfg_table)
    story.append(Spacer(1, 5))

    story.append(Paragraph("2.2 3원 독립 분해 모델 (GP vs MPG vs Rate - 중복 감쇠 차단)", h2_style))
    story.append(Paragraph(
        "선수의 출전시간, 부상 결장, 기량 저하를 단순 곱셈할 경우 발생하는 <b>과도한 이중 감쇠(Double-Discounting)를 방지</b>하기 위해 3개 축을 독립 예측합니다.", body_style
    ))
    
    decomp_box = [
        [Paragraph("<b>(1) 예상 경기수 (Projected GP)</b>: 선수의 내구성/건강도 예측 (과거 3년 출전율 추세 및 직전 시즌 장기 부상 여부)", bullet_style)],
        [Paragraph("<b>(2) 경기당 출전시간 (Projected MPG)</b>: 팀 내 로테이션 역할 및 순수 나이 에이징 (감독 전술 롤, 31세 이상 노화 감쇠)", bullet_style)],
        [Paragraph("<b>(3) 경기당 생산력 (Projected Rate)</b>: 포제션/분당 순수 기량 지표 (Marcel 가중평균 + 포지션별 리그 회귀)", bullet_style)],
        [Paragraph("• <b>최종 시즌 총 생산량</b> = Projected GP × Projected MPG × Projected Rate/Min (각 요소의 독립성 보장)", formula_style)],
    ]
    d_table = Table(decomp_box, colWidths=[518])
    d_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(d_table)
    story.append(Spacer(1, 5))

    story.append(Paragraph("2.3 경험적 잔차 분위수 (Empirical Residual Quantiles) 기반 구간 추정", h2_style))
    story.append(Paragraph(
        "단순 정규분포 가정(±1.28σ)을 폐기하고, 과거 백테스트 잔차(실제값 - 예측값) 데이터를 <b>선수 유형별(주전/벤치/신인/외국인)로 군집화하여 경험적 분위수(Quantiles)</b>를 직접 추출합니다.<br/>"
        "• <b>80% 구간</b>: [ 예측값 + Q_res(0.10, Group),  예측값 + Q_res(0.90, Group) ]<br/>"
        "• <b>커버리지 백테스트 검증</b>: 검증 시즌 동안 실제 스탯이 산출된 80% 구간 안에 들어온 비율이 78~82% 범위에 수렴하는지 자동 검증.", body_style
    ))

    story.append(PageBreak())

    # ==================== [SECTION 3: PRODUCTION DATA SCHEMA] ====================
    story.append(Paragraph("3. 프로덕션 데이터 스키마 및 인터페이스 설계", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("3.1 프로덕션급 도메인 엔티티 스키마 (메타데이터 및 Lineup 정규화)", h2_style))

    schema_code = """type GameBoxScore struct {
    GameID         string    `json:"game_id" db:"game_id"`                 // 예: "2024_01_001"
    Season         int       `json:"season" db:"season"`                   // 2024
    GameDate       time.Time `json:"game_date" db:"game_date"`
    TeamID         string    `json:"team_id" db:"team_id"`
    PlayerID       string    `json:"player_id" db:"player_id"`
    IsStarter      bool      `json:"is_starter" db:"is_starter"`
    MinutesPlayed  float64   `json:"minutes_played" db:"minutes_played"`   // 28.5 (분)
    Points         int       `json:"points" db:"points"`
    // 슈팅 및 박스 세부 스탯 (FGA, FGM, 3PA, 3PM, FTA, FTM, REB, AST, STL, BLK, TOV, PF)
    PlusMinus      int       `json:"plus_minus" db:"plus_minus"`
    
    // [프로덕션 메타데이터 & 데이터 품질 플래그]
    DataSource     string    `json:"data_source" db:"data_source"`         // "KBL_OFFICIAL_WEB"
    DataVersion    string    `json:"data_version" db:"data_version"`       // "v1.2"
    IsEstimated    bool      `json:"is_estimated" db:"is_estimated"`       // 추정치 여부
    IsCorrected    bool      `json:"is_corrected" db:"is_corrected"`       // KBL 사후 정정 여부
    QualityFlags   string    `json:"quality_flags" db:"quality_flags"`     // "LOW_MINUTES;OVERTIME"
    CollectedAt    time.Time `json:"collected_at" db:"collected_at"`
}

// LineupStint: PBP 파싱을 통해 정규화된 5인 라인업 출전 구간 엔티티
type LineupStint struct {
    GameID         string    `json:"game_id" db:"game_id"`
    StintID        int       `json:"stint_id" db:"stint_id"`
    Period         int       `json:"period" db:"period"`
    DurationSec    int       `json:"duration_sec" db:"duration_sec"`
    TeamALineup    []string  `json:"team_a_lineup"`                        // 정규화된 5인 선수 ID 배열
    TeamBLineup    []string  `json:"team_b_lineup"`
    TeamAPoints    int       `json:"team_a_points" db:"team_a_points"`
    TeamBPoints    int       `json:"team_b_points" db:"team_b_points"`
    TeamAPoss      float64   `json:"team_a_poss" db:"team_a_poss"`
    TeamBPoss      float64   `json:"team_b_poss" db:"team_b_poss"`
}"""
    sc_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in schema_code.split('\n')]
    sc_table = Table(sc_lines, colWidths=[518])
    sc_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(sc_table)
    story.append(Spacer(1, 5))

    story.append(Paragraph("3.2 MetricContext 기반 계산기 및 확장 저장소 인터페이스", h2_style))
    story.append(Paragraph(
        "USG%, Per 100, 수비 지표의 계산 정밀도를 보장하기 위해 <b>단순 박스스코어가 아닌 팀/상대 맥락을 담은 MetricContext 구조체</b>를 주입합니다.", body_style
    ))

    if_code = """// MetricContext: 지표 계산에 필요한 전체 경기 컨텍스트 캡슐화
type MetricContext struct {
    PlayerBox      GameBoxScore
    TeamBox        TeamBoxScore
    OpponentBox    TeamBoxScore
    OnCourtPoss    float64      // Tier 2 실측치 (부재 시 Tier 1 팀 환산 추정치)
    DataTier       int          // 1 (Boxscore), 2 (PBP), 3 (ShotCoord)
}

type MetricsCalculator interface {
    CalculatePossessions(team TeamBoxScore) float64
    CalculateAdvancedMetrics(ctx MetricContext) domain.AdvancedStats
    SafeDiv(numerator, denominator, fallback float64) float64
}

type PlayerRepository interface {
    GetPlayerHistory(ctx context.Context, playerID string, seasons []int) ([]GameBoxScore, error)
    GetTeamHistory(ctx context.Context, teamID string, season int) ([]TeamBoxScore, error)
    GetLineupStints(ctx context.Context, gameID string) ([]LineupStint, error)
    GetShotEvents(ctx context.Context, playerID string, season int) ([]ShotEvent, error)
    GetLeagueDefaults(ctx context.Context, season int) (LeagueDefaults, error)
}"""
    if_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in if_code.split('\n')]
    if_table = Table(if_lines, colWidths=[518])
    if_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(if_table)

    story.append(PageBreak())

    # ==================== [SECTION 4: DATA PIPELINE RISKS & PHASE 1 EXECUTION] ====================
    story.append(Paragraph("4. KBL 데이터 수집 리스크 관리 및 Phase 1 실행 계획", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("4.1 데이터 파이프라인 리스크 및 운영 대책", h2_style))

    risk_data = [
        [Paragraph("리스크 요인", table_header_style), Paragraph("실제 장애 상황", table_header_style), Paragraph("시스템 엔지니어링 대응책", table_header_style)],
        [
            Paragraph("<b>웹 구조 변경 및<br/>API 변경</b>", table_cell_bold),
            Paragraph("KBL 공식 홈페이지 개편 시 크롤러/파서 실패", table_cell_style),
            Paragraph("HTML 직접 파싱을 최소화하고 <b>백엔드 내부 JSON API 엔드포인트 우선 활용</b>. 파싱 실패 시 알림 로그 및 이전 버전 캐시 서빙.", table_cell_style)
        ],
        [
            Paragraph("<b>요청 제한<br/>(Rate Limiting)</b>", table_cell_bold),
            Paragraph("과도한 크롤링 요청 시 IP 차단 발생", table_cell_style),
            Paragraph("Goroutine에 <b>토큰 버킷 레이트 리미터(초당 3~5회 제한) 및 지수 백오프(Exponential Backoff)</b> 재시도 로직 내장.", table_cell_style)
        ],
        [
            Paragraph("<b>과거 시즌 결측치<br/>및 사후 정정</b>", table_cell_bold),
            Paragraph("특정 경기 스탯 누락 또는 경기 종료 후 기록 정정", table_cell_style),
            Paragraph("<b>멱등성(Idempotent) 데이터 적재 파이프라인</b> 구축. 고유 키(GameID_PlayerID) 기반 Upsert 및 정정 이력(IsCorrected) 추적.", table_cell_style)
        ],
    ]
    r_table2 = Table(risk_data, colWidths=[95, 170, 253])
    r_table2.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(r_table2)
    story.append(Spacer(1, 6))

    story.append(Paragraph("4.2 Phase 1 (MVP) 착수 세부 구현 항목", h2_style))
    story.append(Paragraph(
        "가장 안전하고 검증 가능한 시스템 구축을 위해 다음 6대 항목을 Phase 1 MVP로 우선 구현합니다.", body_style
    ))

    mvp_items = [
        [Paragraph("<b>1. Go 프로젝트 모듈 초기화 & 디렉토리 세팅</b> (cmd, domain, ingestion, repository, metrics, projection, validation)", bullet_style)],
        [Paragraph("<b>2. configs/projection_params.json 설정 체계 구축</b> (Marcel 가중치, 에이징, 리그 벤치마크 파라미터 분리)", bullet_style)],
        [Paragraph("<b>3. Tier 1 박스스코어 스키마 및 SQLite 저장소 구현</b> (안전한 트랜잭션 및 멱등 Upsert)", bullet_style)],
        [Paragraph("<b>4. SafeDiv 기반의 2차 세이버메트릭스 계산기 구현</b> (Possessions, TS%, eFG%, USG%, AST/TO)", bullet_style)],
        [Paragraph("<b>5. Marcel 프로젝션 & 3원 분해(GP, MPG, Rate) + 잔차 분위수 구간 엔진 구현</b>", bullet_style)],
        [Paragraph("<b>6. 과거 시즌 롤링 백테스트 프레임워크 구현</b> (MAE, RMSE, 80/90% 구간 커버리지율 검증 및 보고서 출력)", bullet_style)],
    ]
    m_box = Table(mvp_items, colWidths=[518])
    m_box.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#eff6ff')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#bfdbfe')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(m_box)
    story.append(Spacer(1, 6))

    story.append(Paragraph("4.3 결론: MVP 구현 준비 완료", h2_style))
    story.append(Paragraph(
        "본 v2.1 설계서는 임의적 보정값의 분리, 잔차 분위수 기반 예측 구간, MetricContext 아키텍처, KBL 파이프라인 리스크 관리 방안을 완비하였습니다. "
        "이를 바탕으로 <b>Phase 1 MVP(박스스코어 기반 Marcel 예측 + 2차 효율 지표 + 백테스트 프레임워크) 코드 구현에 즉시 착수</b>합니다.", body_style
    ))

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {filename}")

if __name__ == '__main__':
    output_pdf = r"c:\Users\user\Desktop\kbl\KBL_MVP_Implementation_Blueprint_v2_1.pdf"
    build_pdf_v2_1(output_pdf)
