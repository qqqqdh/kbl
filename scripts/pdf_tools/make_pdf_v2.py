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

# 1. 폰트 등록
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
            # Header
            self.drawString(42, 808, "KBL 선수 성적 예측 및 세부 지표 분석 시스템 - 제품·구현 상세 설계서 (v2.0)")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(42, 802, 553, 802)

            # Footer
            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(553, 28, page_text)
            self.drawString(42, 28, "CONFIDENTIAL - KBL Analytics Production Specification")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(42, 38, 553, 38)

        self.restoreState()

def build_pdf_v2(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=46,
        bottomMargin=46
    )

    # 커스텀 스타일 정의
    cover_badge_style = ParagraphStyle(
        'CoverBadge',
        fontName=FONT_NAME_BOLD,
        fontSize=9,
        leading=11,
        textColor=colors.HexColor('#ffffff')
    )

    cover_title_style = ParagraphStyle(
        'CoverTitle',
        fontName=FONT_NAME_BOLD,
        fontSize=22,
        leading=29,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=12
    )

    cover_sub_style = ParagraphStyle(
        'CoverSub',
        fontName=FONT_NAME,
        fontSize=11,
        leading=16,
        textColor=colors.HexColor('#475569'),
        spaceAfter=24
    )

    h1_style = ParagraphStyle(
        'Heading1_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=13,
        leading=17,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=14,
        spaceAfter=6,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'Heading2_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=10,
        spaceAfter=5,
        keepWithNext=True
    )

    h3_style = ParagraphStyle(
        'Heading3_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor('#2563eb'),
        spaceBefore=7,
        spaceAfter=3,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body_Custom',
        fontName=FONT_NAME,
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#1e293b'),
        spaceAfter=5
    )

    bullet_style = ParagraphStyle(
        'Bullet_Custom',
        fontName=FONT_NAME,
        fontSize=8,
        leading=12,
        textColor=colors.HexColor('#334155'),
        spaceAfter=2.5,
        leftIndent=10
    )

    formula_style = ParagraphStyle(
        'FormulaText',
        fontName=FONT_NAME,
        fontSize=8,
        leading=12,
        textColor=colors.HexColor('#1e3a8a')
    )

    code_style = ParagraphStyle(
        'CodeStyle',
        fontName=FONT_NAME,
        fontSize=7,
        leading=9.5,
        textColor=colors.HexColor('#f8fafc')
    )

    table_header_style = ParagraphStyle(
        'TableHeader',
        fontName=FONT_NAME_BOLD,
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#0f172a'),
        alignment=1
    )

    table_cell_style = ParagraphStyle(
        'TableCell',
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=10.5,
        textColor=colors.HexColor('#334155')
    )

    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        fontName=FONT_NAME_BOLD,
        fontSize=7.5,
        leading=10.5,
        textColor=colors.HexColor('#0f172a')
    )

    story = []

    # ==================== [COVER PAGE] ====================
    story.append(Spacer(1, 40))
    
    badge_p = Paragraph("PRODUCTION & IMPLEMENTATION ARCHITECTURE SPECIFICATION v2.0", cover_badge_style)
    badge_table = Table([[badge_p]], colWidths=[360])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 5),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 16))

    story.append(Paragraph("KBL 선수 성적 예측 및 다각도 분석 시스템<br/>제품·구현 상세 설계서", cover_title_style))
    story.append(Paragraph("데이터 계층화, 불확실성 예측 구간, 엄밀한 Marcel 운영 공식 및 Go 프로덕션 아키텍처", cover_sub_style))
    story.append(Spacer(1, 15))

    # 개선 배경 요약 박스
    review_summary = [
        [Paragraph("<b>📋 v2.0 개정 핵심 내용 (피드백 6대 항목 전면 반영)</b>", h3_style)],
        [Paragraph("1. <b>데이터 요구사항 및 출처 정의</b>: KBL 데이터 현실에 맞춘 3단계 계층화 (박스스코어 ➔ PBP/Stint ➔ 슛 위치)", bullet_style)],
        [Paragraph("2. <b>지표 과약속 해소 & 단계별 롤아웃</b>: DFG% Diff 실현 가능성 검토 및 Oliver식 DRtg 근사치 ➔ 라인업 DRtg 단계화", bullet_style)],
        [Paragraph("3. <b>예측 불확실성 모델링</b>: 단일 점 추정 탈피, 80%/90% 예측 구간, 신뢰도 등급(High/Med/Low), 상태 플래그 도입", bullet_style)],
        [Paragraph("4. <b>Marcel 모델 세부 정의</b>: 예상 MPG 및 팀 Pace 자체 예측 모델, C값 산정, 나이 기준일, 상무/외인/신인 처리", bullet_style)],
        [Paragraph("5. <b>포제션 공식 & 예외 방어 로직</b>: 코트 위 포제션 분해, 분모 0 나눗셈 방지(SafeDiv), 소표본 가드레일", bullet_style)],
        [Paragraph("6. <b>Go 프로덕션 아키텍처 구체화</b>: 4개 계층(데이터-계산-예측-제품), 패키지 구조, 인터페이스, REST API, 백테스팅", bullet_style)],
    ]
    r_table = Table(review_summary, colWidths=[515])
    r_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 8),
    ]))
    story.append(r_table)
    story.append(Spacer(1, 20))

    meta_data = [
        [Paragraph("<b>문서 버전</b>", body_style), Paragraph("v2.0.0 (Production Implementation Specification)", body_style)],
        [Paragraph("<b>작성 일자</b>", body_style), Paragraph("2026년 9월 11일", body_style)],
        [Paragraph("<b>설계 구조</b>", body_style), Paragraph("4계층 아키텍처 (1.데이터 계층 ➔ 2.계산 계층 ➔ 3.예측 계층 ➔ 4.제품 계층)", body_style)],
        [Paragraph("<b>타깃 플랫폼</b>", body_style), Paragraph("Go (Golang) 1.22+, SQLite / In-Memory, Embedded Dashboard", body_style)],
    ]
    meta_table = Table(meta_data, colWidths=[110, 405])
    meta_table.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,0), 1.5, colors.HexColor('#1e3a8a')),
        ('LINEBELOW', (0,-1), (-1,-1), 1.5, colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 5),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f1f5f9')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(meta_table)

    story.append(PageBreak())

    # ==================== [LAYER 1: DATA LAYER] ====================
    story.append(Paragraph("1. 데이터 계층 (Data Layer): 데이터 출처 및 단계별 스키마", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=6))
    story.append(Paragraph(
        "KBL은 NBA와 달리 경기장 내 광학 플레이어 트래킹(Second Spectrum 등) 데이터가 일반에 공개되지 않습니다. "
        "따라서 <b>실제 수집 가능한 데이터와 분석 지표를 3단계(Tier)로 명확히 계층화</b>하여 현실성 있는 데이터 파이프라인을 구축합니다.", body_style
    ))

    data_tier_table = [
        [Paragraph("계층 (Tier)", table_header_style), Paragraph("데이터 원천 및 세부 항목", table_header_style), Paragraph("산출 가능 지표", table_header_style), Paragraph("구현 타당성", table_header_style)],
        [
            Paragraph("<b>Tier 1<br/>박스스코어</b>", table_cell_bold),
            Paragraph("• 경기별/선수별 기본 박스스코어 (PTS, FGA/M, 3PA/M, FTA/M, REB, AST, STL, BLK, TO, PF, MIN)<br/>• 경기별 팀 박스스코어 (팀 FGA, FTA, ORB, DRB, TO)", table_cell_style),
            Paragraph("• Per 100 Possessions (팀 근사)<br/>• TS%, eFG%, USG%<br/>• AST/TO 비율<br/>• Dean Oliver식 개인 DRtg 근사치<br/>• 기본 Marcel 프로젝션", table_cell_style),
            Paragraph("<b>100% 즉시 가능</b><br/>(KBL 공식 기록실 웹 크롤링/JSON API)", table_cell_style)
        ],
        [
            Paragraph("<b>Tier 2<br/>PBP & 라인업</b>", table_cell_bold),
            Paragraph("• 문자중계 Play-by-Play (PBP) 이벤트 로그<br/>• 선수 교체(Sub In/Out) 타임스탬프<br/>• 라인업 출전 구간(Stint)별 득실점 및 포제션", table_cell_style),
            Paragraph("• On-Court 실제 포제션 분해<br/>• <b>정밀 On/Off Net Rating</b><br/>• 온/오프 득실 마진 편차(NetDiff)<br/>• <b>라인업 기반 실측 DRtg</b>", table_cell_style),
            Paragraph("<b>높음</b><br/>(KBL PBP 로그 파싱 알고리즘 구현)", table_cell_style)
        ],
        [
            Paragraph("<b>Tier 3<br/>슛 좌표 & 트래킹</b>", table_cell_bold),
            Paragraph("• KBL 슛 차트 2D 좌표 (X, Y, 구역코드)<br/>• 슛 성공/실패 여부, 슛 유형<br/><i>(※ 매치업 트래킹 데이터: 상용 API 연동 시)</i>", table_cell_style),
            Paragraph("• 5대 <b>Shot Zone</b> 성공률 및 빈도<br/>• <b>xPTS (기대 득점)</b><br/>• <b>PAE (슈팅 부가가치)</b><br/>• <i>DFG% Diff (파트너십 시)</i>", table_cell_style),
            Paragraph("<b>슛 차트는 가용</b><br/>(매치업 수비 트래킹은 외부 연동 전 격리)", table_cell_style)
        ],
    ]
    dt_table = Table(data_tier_table, colWidths=[70, 165, 175, 105])
    dt_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(dt_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("1.2 최소 필수 데이터 스키마 (JSON/CSV)", h2_style))
    story.append(Paragraph(
        "<b>(1) GameBoxScoreSchema</b>: <code>game_id, date, season, team_id, player_id, is_starter, minutes, pts, fg2a, fg2m, fg3a, fg3m, fta, ftm, orb, drb, ast, stl, blk, tov, pf, plus_minus</code><br/>"
        "<b>(2) ShotEventSchema</b>: <code>game_id, event_id, period, time_remaining, shooter_id, team_id, shot_x, shot_y, shot_zone, shot_val, is_made</code><br/>"
        "<b>(3) StintLineupSchema</b>: <code>game_id, stint_id, period, start_time, end_time, duration_sec, lineup_team_a, lineup_team_b, pts_a, pts_b, poss_a, poss_b</code>", body_style
    ))

    story.append(Spacer(1, 6))

    # ==================== [LAYER 2: COMPUTATION LAYER] ====================
    story.append(Paragraph("2. 계산 계층 (Computation Layer): 정밀 공식 및 예외 방어 로직", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=6))
    
    story.append(Paragraph("2.1 포제션 정규화의 이원화 (근사치 vs 실측치)", h2_style))
    story.append(Paragraph(
        "• <b>Tier 1 (팀 포제션 대입 근사치)</b>: 선수 출전시간 비율에 따라 팀 포제션을 단순 스케일링.<br/>"
        "  $$Poss_{est} = 0.96 \\times (FGA_{team} + 0.44 \\times FTA_{team} - ORB_{team} + TOV_{team}) \\times (MP_{player} / 40.0)$$<br/>"
        "• <b>Tier 2 (코트 위 실제 포제션 On-Court Possessions)</b>: 선수가 코트에 투입된 Stint들의 실제 포제션 총합.<br/>"
        "  $$Poss_{on\\_court} = \\sum_{s \\in Stints(player)} Poss(s)$$ (정밀 On/Off 및 Per 100 계산에 필수 활용)", body_style
    ))

    story.append(Paragraph("2.2 결측값, 0 나눗셈(Zero-Division) 및 소표본 가드레일", h2_style))
    story.append(Paragraph(
        "프로덕션 시스템에서 시스템 크래시 및 통계적 왜곡을 방지하기 위한 안전 규칙을 규정합니다.", body_style
    ))

    zero_rules = [
        [Paragraph("항목", table_header_style), Paragraph("위험 조건 (Edge Case)", table_header_style), Paragraph("방어 로직 및 가드레일 (Fallback Rule)", table_header_style)],
        [
            Paragraph("<b>TS% / eFG%</b>", table_cell_bold),
            Paragraph("FGA == 0 및 FTA == 0<br/>(슛 시도가 전무한 벤치 선수)", table_cell_style),
            Paragraph("분모가 0일 경우 NaN이 아닌 <b>0.0 또는 nil 반환</b>. 최소 10회 이상 야투 시도 시에만 순위 집계 포함.", table_cell_style)
        ],
        [
            Paragraph("<b>AST/TO</b>", table_cell_bold),
            Paragraph("TOV == 0<br/>(턴오버가 0인 경우)", table_cell_style),
            Paragraph("분모 0 방지를 위해 <b>TOV_clamp = max(TOV, 1.0)</b> 적용 또는 어시스트 수치 그대로 표기.", table_cell_style)
        ],
        [
            Paragraph("<b>소표본 왜곡</b>", table_cell_bold),
            Paragraph("시즌 출전 시간 100분 미만<br/>(가비지 타임 출전 선수)", table_cell_style),
            Paragraph("• <code>LowSampleFlag = true</code> 부여<br/>• Per 100 및 비율 지표에 최대 상한선(Clipping) 적용<br/>• Marcel 프로젝션 시 리그 평균 가중치를 80% 이상으로 강제 수렴", table_cell_style)
        ],
    ]
    z_table = Table(zero_rules, colWidths=[90, 160, 265])
    z_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(z_table)

    story.append(PageBreak())

    # ==================== [LAYER 3: PROJECTION LAYER] ====================
    story.append(Paragraph("3. 예측 계층 (Projection Layer): Marcel 엄밀 정의 및 불확실성 모델", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=6))
    
    story.append(Paragraph("3.1 입력 파라미터(예상 MPG 및 팀 Pace) 자체 예측 모델", h2_style))
    story.append(Paragraph(
        "최종 볼륨 스탯(PPG, RPG 등)의 필수 입력값인 <b>선수 예상 출전시간(MPG)과 팀 예상 Pace를 사전에 예측하는 전용 서브 모델</b>을 명시합니다.", body_style
    ))
    
    mpg_box = [
        [Paragraph("<b>선수 예상 출전시간 (Projected MPG) 산출 모델</b>", h3_style)],
        [Paragraph("1. <b>최근 3개년 추세 가중치</b>: MPG_trend = (5 × MPG_{t-1} + 4 × MPG_{t-2} + 3 × MPG_{t-3}) / 12", formula_style)],
        [Paragraph("2. <b>나이별 출전시간 감쇠</b>: 31세 이상 선수는 매년 -5% ~ -8% 출전시간 강제 감쇠 (베테랑 체력 안배)", formula_style)],
        [Paragraph("3. <b>건강도 / 결장 경기율 보정</b>: 최근 3시즌 평균 소화 경기수 비율(GP / 54)을 반영해 최종 예상 경기수 산출", formula_style)],
        [Paragraph("<b>팀 예상 페이스 (Projected Team Pace) 산출 모델</b>", h3_style)],
        [Paragraph("• 감독 유지 시: 최근 2시즌 팀 Pace 가중평균 (7 : 3 가중치 반영)", formula_style)],
        [Paragraph("• 감독 교체 시: 이전 팀 Pace 50% + KBL 리그 평균 Pace(74.5) 50%로 회귀", formula_style)],
    ]
    mpg_table = Table(mpg_box, colWidths=[515])
    mpg_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(mpg_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("3.2 Marcel 프로젝션 운영 세부 파라미터 규정", h2_style))
    marcel_params = [
        [Paragraph("항목", table_header_style), Paragraph("운영 규정 및 세부 산출 방식", table_header_style)],
        [Paragraph("<b>나이 기준일</b>", table_cell_bold), Paragraph("해당 시즌 <b>공식 개막일(매년 10월 1일) 기준 만 나이</b>로 고정. 시즌 중 생일 도래로 인한 왜곡 차단.", table_cell_style)],
        [Paragraph("<b>C값 (회귀 상수)</b>", table_cell_bold), Paragraph("• 일반 스탯(PTS, REB, AST): <b>C = 600분</b> (최근 3년 누적 600분 출전 시 선수 50%, 리그평균 50%)<br/>• 변동성 큰 슈팅(3P%, FT%): <b>C = 1,000분</b> (더 강하게 리그 평균으로 회귀하여 슛 기복 보정)", table_cell_style)],
        [Paragraph("<b>국내 vs 외국인 분리</b>", table_cell_bold), Paragraph("• 국내 선수: 포지션별(가드/포워드/센터) 국내 선수 평균으로 회귀.<br/>• 외국인 선수: 외국인 선수 전용 풀 평균으로 별도 회귀 (국내 선수와의 큰 볼륨 격차 보존).<br/>• KBL 1년차 신규 외국인: 리그 외국인 평균의 90%를 보수적 사전 분포(Prior)로 설정.", table_cell_style)],
        [Paragraph("<b>신인 (Rookie) 처리</b>", table_cell_bold), Paragraph("과거 데이터 없음 ➔ <b>드래프트 1라운드 순위별(1~3순위, 4~10순위, 2라운드 이하) KBL 역사적 1년 차 평균 스탯을 Prior로 주입</b>.", table_cell_style)],
        [Paragraph("<b>상무 (군 복무) 복귀자</b>", table_cell_bold), Paragraph("1.5년 공백 발생 ➔ 입대 직전 시즌 기록에 <b>기량 감가 계수(0.92) 및 복귀 첫 시즌 MPG 15% 감축 적용</b>.", table_cell_style)],
        [Paragraph("<b>결장/부상 경기 처리</b>", table_cell_bold), Paragraph("시즌 총합 누적치가 아닌 <b>'분당/포제션당 생산력(Rate Stats)'을 가중 평균</b>하여 결장으로 인한 기량 저평가 방지.", table_cell_style)],
    ]
    mp_table = Table(marcel_params, colWidths=[115, 400])
    mp_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(mp_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("3.3 예측 불확실성 모델링 (Uncertainty & Prediction Intervals)", h2_style))
    story.append(Paragraph(
        "단일 숫자(예: 18.4 PPG)만을 반환하는 비현실적 예측을 지양하고, <b>예측 구간, 신뢰도 등급, 상태 플래그</b>를 함께 산출합니다.", body_style
    ))

    uncertainty_box = [
        [Paragraph("<b>1. 예측 구간 (Prediction Intervals)</b>: 과거 KBL 유사 나이/출전시간 표본의 잔차 표준편차(σ_res)를 추정", bullet_style)],
        [Paragraph("   • <b>80% 구간</b>: [ 예측값 - 1.28 × σ,  예측값 + 1.28 × σ ]  <i>(예: 18.4점 [15.9 ~ 20.8])</i>", formula_style)],
        [Paragraph("   • <b>90% 구간</b>: [ 예측값 - 1.645 × σ,  예측값 + 1.645 × σ ]", formula_style)],
        [Paragraph("<b>2. 신뢰도 등급 (Confidence Grade)</b>", bullet_style)],
        [Paragraph("   • <b>GRADE_A (High)</b>: 최근 3시즌 연속 800분 이상 출전, 팀 이적 없음, 부상 결장 5경기 이하", formula_style)],
        [Paragraph("   • <b>GRADE_B (Medium)</b>: 최근 2시즌 400분 이상 출전, 또는 이번 시즌 FA 이적/감독 교체 발생", formula_style)],
        [Paragraph("   • <b>GRADE_C (Low)</b>: 신인 선수, 상무 복귀자, 또는 최근 시즌 출전시간 200분 미만 유망주", formula_style)],
        [Paragraph("<b>3. 상태 플래그 (Status Flags)</b>: <code>[ROOKIE]</code>, <code>[MILITARY_RETURN]</code>, <code>[TEAM_TRANSFERRED]</code>, <code>[INJURY_PRONE]</code>", bullet_style)],
    ]
    u_table = Table(uncertainty_box, colWidths=[515])
    u_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#eff6ff')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#bfdbfe')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(u_table)

    story.append(PageBreak())

    # ==================== [LAYER 4: PRODUCT LAYER] ====================
    story.append(Paragraph("4. 제품 및 Go 아키텍처 계층 (Product & Go Architecture)", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=6))
    
    story.append(Paragraph("4.1 프로덕션급 Go 패키지 디렉토리 구조", h2_style))
    
    pkg_structure = """kbl/
├── cmd/
│   └── kbl/main.go               # 바이너리 엔트리포인트 (CLI 플래그 및 웹서버 구동)
├── internal/
│   ├── domain/                   # 선수, 팀, 박스스코어, 프로젝션 도메인 모델 & 값 객체
│   │   ├── player.go
│   │   ├── stats.go
│   │   └── projection.go
│   ├── ingestion/                # 데이터 수집기 (KBL 웹 크롤러, CSV/JSON 파서, PBP 파서)
│   ├── repository/               # 저장소 인터페이스 및 구현 (SQLite, Memory Cache)
│   ├── metrics/                  # 세이버메트릭스 계산기 (Per-100, TS%, Shot Zone, On/Off, DRtg)
│   │   ├── possession.go
│   │   ├── shooting.go
│   │   ├── defense.go
│   │   └── guards.go             # 0 나눗셈 방지 및 소표본 가드레일
│   ├── projection/               # 예측 코어 (Marcel 가중치, 에이징, 불확실성/구간 추정)
│   │   ├── marcel.go
│   │   ├── aging.go
│   │   └── uncertainty.go
│   ├── validation/               # 백테스팅 프레임워크 (시즌별 MAE, RMSE, 구간 적중률 검증)
│   └── http/                     # REST API 핸들러, 미들웨어, 라우터
├── configs/                      # marcel_params.json, league_defaults.json
├── web/                          # go:embed 내장 정적 웹 리소스 (HTML5, Tailwind, Chart.js)
│   ├── embed.go
│   └── static/
└── tests/                        # 단위 테스트, 벤치마크, 재현 가능한 픽스처 데이터"""

    pkg_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in pkg_structure.split('\n')]
    pkg_table = Table(pkg_lines, colWidths=[515])
    pkg_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,0), 4),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 4),
    ]))
    story.append(pkg_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("4.2 핵심 엔진 인터페이스 설계", h2_style))
    interface_code = """// Core Engine Interfaces
type MetricsCalculator interface {
    CalculatePossessions(teamBox TeamBoxScore) float64
    CalculateAdvancedStats(box PlayerBoxScore, teamPoss float64) AdvancedStats
    CalculateShotZoneProfile(shots []ShotEvent) ShootingProfile
    CalculateOnOffMargin(playerID string, stints []Stint) ImpactMargin
}

type Projector interface {
    ProjectPlayer(ctx context.Context, playerID string, targetSeason int) (PlayerProjectionResult, error)
    Backtest(ctx context.Context, testSeason int) (ValidationSummary, error)
}

type PlayerRepository interface {
    GetPlayerHistory(ctx context.Context, playerID string, lastNSeasons int) ([]SeasonStats, error)
    GetLeagueAverages(ctx context.Context, season int) (LeagueAverages, error)
}"""
    if_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in interface_code.split('\n')]
    if_table = Table(if_lines, colWidths=[515])
    if_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,0), 4),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 4),
    ]))
    story.append(if_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("4.3 REST API 명세 및 백테스팅(Backtesting) 검증 체계", h2_style))
    story.append(Paragraph(
        "• <b>GET /api/v1/players/{id}/projection</b>: 특정 선수의 다음 시즌 메인 볼륨, 서브 효율, 예측 구간, 신뢰도 등급 반환<br/>"
        "• <b>GET /api/v1/players/{id}/shot-zones</b>: 5대 슛 존별 성공률, 빈도, xPTS, PAE 상세 데이터 반환<br/>"
        "• <b>GET /api/v1/players/{id}/impact</b>: On/Off Net Rating 및 라인업 기반 수비 레이팅 반환<br/>"
        "• <b>GET /api/v1/backtest/summary?season=2024</b>: 과거 시즌 대상 MAE, RMSE, 예측 구간 커버리지율(Coverage %) 검증 리포트 반환", body_style
    ))

    story.append(Spacer(1, 4))
    
    # 마무리 결론 박스
    conclusion = [
        [Paragraph("<b>🚀 결론: 프로덕션 구현 준비 완료</b>", h3_style)],
        [Paragraph("본 설계서 v2.0은 데이터 가용성에 입각한 단계적 접근(Tier 1~3), 엄밀한 Marcel 운영 공식, 불확실성 예측 구간, 견고한 Go 패키지 아키텍처를 완벽히 정립하였습니다. 이를 바탕으로 즉각적인 프로덕션 코드 구현에 착수할 수 있습니다.", body_style)],
    ]
    c_table = Table(conclusion, colWidths=[515])
    c_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f1f5f9')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(c_table)

    # Build Document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {filename}")

if __name__ == '__main__':
    output_pdf = r"c:\Users\user\Desktop\kbl\KBL_Player_Projection_System_Design_v2.pdf"
    build_pdf_v2(output_pdf)
