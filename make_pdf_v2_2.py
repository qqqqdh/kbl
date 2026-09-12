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
            self.drawString(38, 810, "KBL 선수 성적 예측 시스템 - Phase 1 MVP 구현 확정 규격서 (v2.2 Final)")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 804, 557, 804)

            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(557, 24, page_text)
            self.drawString(38, 24, "CONFIDENTIAL - KBL Analytics Production Specification v2.2 Final")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 34, 557, 34)

        self.restoreState()

def build_pdf_v2_2(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=42,
        bottomMargin=42
    )

    cover_badge_style = ParagraphStyle('CoverBadge', fontName=FONT_NAME_BOLD, fontSize=8, leading=10, textColor=colors.HexColor('#ffffff'))
    cover_title_style = ParagraphStyle('CoverTitle', fontName=FONT_NAME_BOLD, fontSize=20, leading=26, textColor=colors.HexColor('#0f172a'), spaceAfter=8)
    cover_sub_style = ParagraphStyle('CoverSub', fontName=FONT_NAME, fontSize=10, leading=14, textColor=colors.HexColor('#475569'), spaceAfter=16)

    h1_style = ParagraphStyle('H1', fontName=FONT_NAME_BOLD, fontSize=11.5, leading=15, textColor=colors.HexColor('#1e3a8a'), spaceBefore=10, spaceAfter=4, keepWithNext=True)
    h2_style = ParagraphStyle('H2', fontName=FONT_NAME_BOLD, fontSize=9.5, leading=13, textColor=colors.HexColor('#0f172a'), spaceBefore=8, spaceAfter=3, keepWithNext=True)
    h3_style = ParagraphStyle('H3', fontName=FONT_NAME_BOLD, fontSize=8.5, leading=11, textColor=colors.HexColor('#2563eb'), spaceBefore=5, spaceAfter=2, keepWithNext=True)

    body_style = ParagraphStyle('Body', fontName=FONT_NAME, fontSize=7.5, leading=11, textColor=colors.HexColor('#1e293b'), spaceAfter=3)
    bullet_style = ParagraphStyle('Bullet', fontName=FONT_NAME, fontSize=7.2, leading=10.5, textColor=colors.HexColor('#334155'), spaceAfter=2, leftIndent=8)
    formula_style = ParagraphStyle('Formula', fontName=FONT_NAME, fontSize=7.2, leading=10.5, textColor=colors.HexColor('#1e3a8a'))
    code_style = ParagraphStyle('Code', fontName=FONT_NAME, fontSize=6.5, leading=8.5, textColor=colors.HexColor('#f8fafc'))

    table_header_style = ParagraphStyle('TH', fontName=FONT_NAME_BOLD, fontSize=7.2, leading=9, textColor=colors.HexColor('#0f172a'), alignment=1)
    table_cell_style = ParagraphStyle('TC', fontName=FONT_NAME, fontSize=7, leading=9.5, textColor=colors.HexColor('#334155'))
    table_cell_bold = ParagraphStyle('TCB', fontName=FONT_NAME_BOLD, fontSize=7, leading=9.5, textColor=colors.HexColor('#0f172a'))

    story = []

    # ==================== [COVER PAGE] ====================
    story.append(Spacer(1, 20))
    badge_p = Paragraph("FINAL PRODUCTION-READY MVP SPECIFICATION v2.2", cover_badge_style)
    badge_table = Table([[badge_p]], colWidths=[310])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 4),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("KBL 선수 성적 예측 시스템<br/>Phase 1 MVP 구현 확정 규격서 (v2.2)", cover_title_style))
    story.append(Paragraph("단위 정의, 데이터 누수 방지 백테스트, 정규화 DB, 정정 감사 이력 및 완전한 Go 인터페이스", cover_sub_style))
    story.append(Spacer(1, 8))

    # 7대 핵심 확정 사항 요약
    final_summary = [
        [Paragraph("<b>🎯 v2.2 개발 착수 전 7대 핵심 확정 사항</b>", h3_style)],
        [Paragraph("1. <b>3원 분해 단위 확정</b>: RatePerMin (분당 생산력) vs RatePer100 (100포제션당) vs 경기당(Per-Game) vs 시즌 총량(Total)", bullet_style)],
        [Paragraph("2. <b>엄격한 백테스트 누수(Leakage) 차단 & 3대 벤치마크</b>: Time-Travel Walk-Forward 검증, 단순 평균/직전시즌/기본Marcel 대비 개선율 입증", bullet_style)],
        [Paragraph("3. <b>80%/90% 잔차 분위수 구간 & 음수 하한 가드 (Clamp 0)</b>: 80%(Q10~Q90), 90%(Q5~Q95), 음수 스탯 발생 원천 차단(max(0, x))", bullet_style)],
        [Paragraph("4. <b>SQLite 라인업 릴레이션 테이블 정규화</b>: lineup_stints + lineup_stint_players 1:N 분리 및 선수별 인덱스 최적화", bullet_style)],
        [Paragraph("5. <b>정정 이력 추적 및 아카이브 감사(Audit)</b>: record_version, source_hash, raw_payload_path, supersedes_version, is_stale 플래그", bullet_style)],
        [Paragraph("6. <b>완전한 컴파일 가능 Go 도메인 엔티티</b>: FGA/M, 3PA/M, FTA/M, REB, AST, STL, BLK, TOV 등 전수 필드 선언", bullet_style)],
        [Paragraph("7. <b>운영 CLI / Health API / DDL 마이그레이션</b>: ingest, migrate, backtest, serve 명령어 및 /health, /version 엔드포인트 완비", bullet_style)],
    ]
    f_table = Table(final_summary, colWidths=[522])
    f_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(f_table)
    story.append(Spacer(1, 12))

    meta_data = [
        [Paragraph("<b>문서 상태</b>", body_style), Paragraph("<b>APPROVED FOR IMPLEMENTATION</b> (개발 착수 확정본)", body_style)],
        [Paragraph("<b>1차 구현 타깃</b>", body_style), Paragraph("Phase 1 MVP (Tier 1 박스스코어 ➔ SQLite ➔ Marcel ➔ 롤링 백테스트 ➔ REST API)", body_style)],
        [Paragraph("<b>컴파일 환경</b>", body_style), Paragraph("Go 1.24.1 amd64 / SQLite (modernc.org/sqlite - CGO Free)", body_style)],
    ]
    meta_table = Table(meta_data, colWidths=[100, 422])
    meta_table.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,0), 1.5, colors.HexColor('#1e3a8a')),
        ('LINEBELOW', (0,-1), (-1,-1), 1.5, colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 4),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f1f5f9')),
    ]))
    story.append(meta_table)

    story.append(PageBreak())

    # ==================== [SECTION 1: UNITS & CONVERSION] ====================
    story.append(Paragraph("1. 생산성 단위(Units) 및 볼륨 변환 공식 체계", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "스탯 산출 시 <b>Rate 지표와 경기당 스탯, 시즌 총량 간의 단위를 엄밀히 분리</b>하여 계산 혼선을 방지합니다.", body_style
    ))

    units_data = [
        [Paragraph("스탯 단위", table_header_style), Paragraph("표기 및 심볼", table_header_style), Paragraph("산출 공식 및 변환 관계", table_header_style), Paragraph("활용 목적", table_header_style)],
        [
            Paragraph("<b>100 포제션당<br/>생산력</b>", table_cell_bold),
            Paragraph("<code>RatePer100</code><br/>(PTS₁₀₀, REB₁₀₀ 등)", table_cell_style),
            Paragraph("$$Rate_{100} = \\frac{\\text{PlayerStat}}{\\text{Minutes}} \\times \\frac{40}{\\text{TeamPoss}} \\times 100$$", formula_style),
            Paragraph("팀 템포와 무관한 <b>순수 선수 기량 Marcel 예측 대상</b>", table_cell_style)
        ],
        [
            Paragraph("<b>분당 생산력</b>", table_cell_bold),
            Paragraph("<code>RatePerMin</code><br/>(PTS/Min 등)", table_cell_style),
            Paragraph("$$Rate_{Min} = \\frac{Rate_{100} \\times \\text{ProjectedTeamPace}}{100 \\times 40.0}$$", formula_style),
            Paragraph("팀 전술 템포가 반영된 분당 생산 효율", table_cell_style)
        ],
        [
            Paragraph("<b>경기당 예상<br/>(Per Game)</b>", table_cell_bold),
            Paragraph("<code>ProjectedPPG</code><br/>(RPG, APG 등)", table_cell_style),
            Paragraph("$$\\text{Projected PPG} = \\text{Projected MPG} \\times Rate_{Min}$$", formula_style),
            Paragraph("<b>팬/현장 메인 지표</b><br/>(경기당 체감 볼륨)", table_cell_style)
        ],
        [
            Paragraph("<b>시즌 총량<br/>(Season Total)</b>", table_cell_bold),
            Paragraph("<code>ProjectedTotalPTS</code>", table_cell_style),
            Paragraph("$$\\text{Total} = \\text{Projected GP} \\times \\text{Projected PPG}$$", formula_style),
            Paragraph("시즌 누적 기여도 및 Win Shares 산출", table_cell_style)
        ],
    ]
    u_table = Table(units_data, colWidths=[75, 80, 220, 147])
    u_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(u_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 2: BACKTEST & NO LEAKAGE] ====================
    story.append(Paragraph("2. 백테스트 데이터 누수(Data Leakage) 차단 & 3대 벤치마크 검증", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("2.1 엄격한 시간축 격리 (Walk-Forward Validation)", h2_style))
    story.append(Paragraph(
        "미래 데이터가 파라미터 튜닝이나 사전 확률(Prior)에 유입되는 것을 원천 차단하기 위해 <b>엄격한 롤링 타임트래블(Walk-Forward) 규칙</b>을 적용합니다.<br/>"
        "• <b>Train / Tuning 세트</b>: 검증 대상 시즌 직전까지의 데이터만 사용 (예: $T-3, T-2, T-1$ 시즌)<br/>"
        "• <b>Test (Out-of-Sample) 세트</b>: 대상 $T$ 시즌 데이터는 파라미터 최적화에 절대 접근 불가하며, 오직 최종 오차 평가에만 사용.", body_style
    ))

    story.append(Paragraph("2.2 3대 베이스라인 모델 대비 개선율 검증", h2_style))
    bench_data = [
        [Paragraph("벤치마크 모델", table_header_style), Paragraph("예측 로직 및 특성", table_header_style), Paragraph("검증 목표", table_header_style)],
        [Paragraph("<b>Baseline 1: 3개년 단순 평균</b>", table_cell_bold), Paragraph("선수의 과거 3시즌 단순 평균치를 그대로 예측치로 산출", table_cell_style), Paragraph("가중치 및 에이징 모델의 기본 가치 증명", table_cell_style)],
        [Paragraph("<b>Baseline 2: 직전 시즌 Carryover</b>", table_cell_bold), Paragraph("직전 시즌(T-1) 성적을 변동 없이 다음 시즌 성적으로 예측", table_cell_style), Paragraph("최근 추세 반영의 과적합 방지 효과 검증", table_cell_style)],
        [Paragraph("<b>Baseline 3: Naive Marcel</b>", table_cell_bold), Paragraph("회귀/에이징/포제션 보정 없는 5:4:3 단순 가중평균", table_cell_style), Paragraph("<b>제안 모델의 MAE/RMSE 최소 8~12% 개선 입증</b>", table_cell_style)],
    ]
    b_table = Table(bench_data, colWidths=[130, 242, 150])
    b_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(b_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 3: INTERVALS & LOWER BOUNDS] ====================
    story.append(Paragraph("3. 80%/90% 예측 구간 정의 및 음수 하한 가드레일 (Clamp 0)", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "과거 백테스트의 선수 군집(주전, 벤치, 신인, 외국인)별 경험적 잔차 분위수($Q_{res}$)를 적용하고, <b>음수 스탯 발생을 원천 차단하는 하한값 0 클램핑</b>을 규정합니다.", body_style
    ))

    interval_box = [
        [Paragraph("<b>80% 및 90% 경험적 예측 구간 산출 공식</b>", h3_style)],
        [Paragraph("• <b>80% 예측 구간</b>: [ max(0.0,  Y_pred + Q_res(0.10, Group)),   Y_pred + Q_res(0.90, Group) ]", formula_style)],
        [Paragraph("• <b>90% 예측 구간</b>: [ max(0.0,  Y_pred + Q_res(0.05, Group)),   Y_pred + Q_res(0.95, Group) ]", formula_style)],
        [Paragraph("• <b>음수 하한 클램핑</b>: 득점(PPG), 리바운드, 어시스트, 슈팅 성공수 등 모든 계수형 스탯은 절대 0 미만으로 내려가지 않음.", formula_style)],
        [Paragraph("• <b>커버리지 판정 기준</b>: 과거 3개 검증 시즌에 대해 80% 구간은 76~84%, 90% 구간은 87~93% 적중 시 통과.", formula_style)],
    ]
    i_table = Table(interval_box, colWidths=[522])
    i_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(i_table)

    story.append(PageBreak())

    # ==================== [SECTION 4: NORMALIZED SCHEMA & AUDIT] ====================
    story.append(Paragraph("4. 정규화 SQLite 스키마 및 정정 감사(Audit) 구조", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("4.1 라인업 정규화 릴레이션 테이블 (1:N 분리)", h2_style))
    story.append(Paragraph(
        "라인업 선수 검색 및 무결성 검증을 위해 JSON 배열 대신 <b>정규화된 관계형 테이블</b>로 구축합니다.", body_style
    ))

    sql_ddl = """-- Lineup Stint Master Table
CREATE TABLE lineup_stints (
    stint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    period INTEGER NOT NULL,
    duration_sec INTEGER NOT NULL,
    team_a_points INTEGER NOT NULL,
    team_b_points INTEGER NOT NULL,
    team_a_poss REAL NOT NULL,
    team_b_poss REAL NOT NULL,
    FOREIGN KEY(game_id) REFERENCES games(game_id)
);

-- Lineup Stint Players Relation Table (1:N 정규화)
CREATE TABLE lineup_stint_players (
    stint_id INTEGER NOT NULL,
    team_side TEXT NOT NULL CHECK(team_side IN ('A', 'B')),
    player_id TEXT NOT NULL,
    PRIMARY KEY(stint_id, player_id),
    FOREIGN KEY(stint_id) REFERENCES lineup_stints(stint_id)
);
CREATE INDEX idx_stint_player ON lineup_stint_players(player_id);"""
    sql_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in sql_ddl.split('\n')]
    sql_table = Table(sql_lines, colWidths=[522])
    sql_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(sql_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("4.2 데이터 사후 정정 이력 및 감사(Audit) 스키마", h2_style))
    story.append(Paragraph(
        "KBL 기록 정정 발생 시 원본을 보존하고 재현성을 확보하기 위한 감사 메타데이터입니다.<br/>"
        "• <b>`record_version` (INT)</b>: 정정 시마다 1씩 증가 (기본값 1)<br/>"
        "• <b>`source_hash` (TEXT)</b>: 수집 원본 HTML/JSON의 SHA-256 해시값<br/>"
        "• <b>`raw_payload_path` (TEXT)</b>: 원본 응답 파일의 로컬 아카이브 경로 (예: `data/raw/2024/game_101.json`)<br/>"
        "• <b>`supersedes_version` (INT)</b>: 이전 레코드 버전 번호 포인터<br/>"
        "• <b>`is_stale` (BOOLEAN)</b>: 네트워크 장애로 캐시 응답 서빙 시 true 반환 및 stale 사유 포함.", body_style
    ))
    story.append(Spacer(1, 6))

    # ==================== [SECTION 5: COMPLETE GO ENTITY & INTERFACES] ====================
    story.append(Paragraph("5. 완전한 컴파일 가능 Go 도메인 엔티티 & 인터페이스", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))

    go_full_code = """package domain

import (
    "context"
    "time"
)

// GameBoxScore: 전체 박스스코어 필드를 온전히 갖춘 프로덕션 엔티티
type GameBoxScore struct {
    GameID        string    `json:"game_id" db:"game_id"`
    Season        int       `json:"season" db:"season"`
    GameDate      time.Time `json:"game_date" db:"game_date"`
    TeamID        string    `json:"team_id" db:"team_id"`
    PlayerID      string    `json:"player_id" db:"player_id"`
    IsStarter     bool      `json:"is_starter" db:"is_starter"`
    MinutesPlayed float64   `json:"minutes_played" db:"minutes_played"`

    // 슈팅 세부 지표
    Points int `json:"points" db:"points"`
    FGA    int `json:"fga" db:"fga"`
    FGM    int `json:"fgm" db:"fgm"`
    FG3A   int `json:"fg3a" db:"fg3a"`
    FG3M   int `json:"fg3m" db:"fg3m"`
    FTA    int `json:"fta" db:"fta"`
    FTM    int `json:"ftm" db:"ftm"`

    // 리바운드 및 플레이메이킹
    ORB int `json:"orb" db:"orb"`
    DRB int `json:"drb" db:"drb"`
    TRB int `json:"trb" db:"trb"`
    AST int `json:"ast" db:"ast"`
    STL int `json:"stl" db:"stl"`
    BLK int `json:"blk" db:"blk"`
    TOV int `json:"tov" db:"tov"`
    PF  int `json:"pf" db:"pf"`
    PlusMinus int `json:"plus_minus" db:"plus_minus"`

    // 메타데이터 & 감사 추적
    RecordVersion int       `json:"record_version" db:"record_version"`
    SourceHash    string    `json:"source_hash" db:"source_hash"`
    RawPayload    string    `json:"raw_payload_path" db:"raw_payload_path"`
    IsEstimated   bool      `json:"is_estimated" db:"is_estimated"`
    IsCorrected   bool      `json:"is_corrected" db:"is_corrected"`
    QualityFlags  string    `json:"quality_flags" db:"quality_flags"`
    CollectedAt   time.Time `json:"collected_at" db:"collected_at"`
}

type MetricsCalculator interface {
    CalculatePossessions(team TeamBoxScore) float64
    CalculateAdvancedMetrics(ctx MetricContext) AdvancedStats
    SafeDiv(numerator, denominator, fallback float64) float64
}

type Projector interface {
    ProjectPlayer(ctx context.Context, playerID string, targetSeason int) (PlayerProjectionResult, error)
    BacktestSeason(ctx context.Context, testSeason int) (ValidationReport, error)
}"""
    go_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in go_full_code.split('\n')]
    go_table = Table(go_lines, colWidths=[522])
    go_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(go_table)

    story.append(PageBreak())

    # ==================== [SECTION 6: OPERATIONAL CLI & API] ====================
    story.append(Paragraph("6. 운영 CLI, REST API 명세 및 DDL 마이그레이션", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    story.append(Paragraph("6.1 운영 CLI 커맨드라인 인터페이스 (`cmd/kbl`)", h2_style))
    cli_commands = [
        [Paragraph("명령어", table_header_style), Paragraph("설명 및 파라미터 옵션", table_header_style)],
        [Paragraph("<code>kbl migrate --up</code>", table_cell_bold), Paragraph("SQLite 데이터베이스 스키마 및 인덱스 자동 마이그레이션 실행", table_cell_style)],
        [Paragraph("<code>kbl ingest --season=2024</code>", table_cell_bold), Paragraph("KBL 기록실로부터 특정 시즌 박스스코어 멱등 수집 및 원본 아카이브 적재", table_cell_style)],
        [Paragraph("<code>kbl backtest --season=2024</code>", table_cell_bold), Paragraph("누수 차단 롤링 백테스트 실행 및 3대 벤치마크 대비 MAE/RMSE/적중률 리포트 출력", table_cell_style)],
        [Paragraph("<code>kbl serve --port=8080</code>", table_cell_bold), Paragraph("REST API 및 임베디드 웹 대시보드 서버 기동", table_cell_style)],
    ]
    cli_table = Table(cli_commands, colWidths=[160, 362])
    cli_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(cli_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("6.2 운영 헬스체크 및 프로젝션 REST API 명세", h2_style))
    api_sample = """GET /health -> {"status": "UP", "db_connected": true, "version": "v1.0.0"}
GET /version -> {"version": "v1.0.0", "git_commit": "a1b2c3d", "build_date": "2026-09-11"}

GET /api/v1/players/{id}/projection?season=2025
{
  "player_id": "290510",
  "name": "이정현",
  "target_season": 2025,
  "projected_gp": 51.4,
  "projected_mpg": 31.8,
  "projected_ppg": 16.8,
  "intervals": {
    "80_pct": { "lower": 14.5, "upper": 19.2 },
    "90_pct": { "lower": 13.1, "upper": 20.8 }
  },
  "sub_advanced": { "ts_pct": 0.568, "efg_pct": 0.512, "usg_pct": 24.5, "ast_to_to": 2.21 },
  "metadata": {
    "confidence_grade": "GRADE_A",
    "status_flags": ["VETERAN"],
    "model_version": "marcel-kbl-v1.0",
    "is_stale": false,
    "generated_at": "2026-09-11T15:50:00Z"
  }
}"""
    api_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in api_sample.split('\n')]
    api_table = Table(api_lines, colWidths=[522])
    api_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(api_table)
    story.append(Spacer(1, 8))

    # 마무리 착수 선언 박스
    ready_box = [
        [Paragraph("<b>🚀 Phase 1 MVP 구현 착수 승인</b>", h3_style)],
        [Paragraph("모든 단위 정의, 데이터 누수 차단, 80/90% 구간 하한 클램핑, 정규화 라인업 스키마, 감사 메타데이터, 완전한 Go 엔티티가 확정되었습니다. 즉시 `go mod init` 및 핵심 패키지 개발에 착수합니다.", body_style)],
    ]
    rd_table = Table(ready_box, colWidths=[522])
    rd_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#eff6ff')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#bfdbfe')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(rd_table)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {filename}")

if __name__ == '__main__':
    output_pdf = r"c:\Users\user\Desktop\kbl\KBL_MVP_Implementation_Specification_v2_2.pdf"
    build_pdf_v2_2(output_pdf)
