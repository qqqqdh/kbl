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

# 1. 폰트 등록 (맑은 고딕)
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

        # 표지(1페이지)는 헤더/푸터 생략
        if self._pageNumber > 1:
            # Header
            self.drawString(42, 805, "KBL 선수 차기 시즌 성적 예측 및 세부 지표 분석 시스템 설계서")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(42, 800, 553, 800)

            # Footer
            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(553, 30, page_text)
            self.drawString(42, 30, "CONFIDENTIAL - KBL Analytics System Architecture")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(42, 40, 553, 40)

        self.restoreState()

def build_pdf(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=42,
        rightMargin=42,
        topMargin=50,
        bottomMargin=50
    )

    styles = getSampleStyleSheet()

    # 커스텀 스타일 정의
    cover_badge_style = ParagraphStyle(
        'CoverBadge',
        fontName=FONT_NAME_BOLD,
        fontSize=10,
        leading=12,
        textColor=colors.HexColor('#ffffff')
    )

    cover_title_style = ParagraphStyle(
        'CoverTitle',
        fontName=FONT_NAME_BOLD,
        fontSize=24,
        leading=32,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=15
    )

    cover_sub_style = ParagraphStyle(
        'CoverSub',
        fontName=FONT_NAME,
        fontSize=12,
        leading=18,
        textColor=colors.HexColor('#475569'),
        spaceAfter=30
    )

    h1_style = ParagraphStyle(
        'Heading1_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=14,
        leading=18,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=16,
        spaceAfter=8,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'Heading2_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=12,
        spaceAfter=6,
        keepWithNext=True
    )

    h3_style = ParagraphStyle(
        'Heading3_Custom',
        fontName=FONT_NAME_BOLD,
        fontSize=10,
        leading=13,
        textColor=colors.HexColor('#2563eb'),
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body_Custom',
        fontName=FONT_NAME,
        fontSize=9,
        leading=14,
        textColor=colors.HexColor('#1e293b'),
        spaceAfter=6
    )

    bullet_style = ParagraphStyle(
        'Bullet_Custom',
        fontName=FONT_NAME,
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#334155'),
        spaceAfter=3,
        leftIndent=12
    )

    box_text_style = ParagraphStyle(
        'BoxText',
        fontName=FONT_NAME,
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#1e3a8a')
    )

    formula_style = ParagraphStyle(
        'FormulaText',
        fontName=FONT_NAME,
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#1e293b')
    )

    code_style = ParagraphStyle(
        'CodeStyle',
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=10.5,
        textColor=colors.HexColor('#f8fafc')
    )

    table_header_style = ParagraphStyle(
        'TableHeader',
        fontName=FONT_NAME_BOLD,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#0f172a'),
        alignment=1 # Center
    )

    table_cell_style = ParagraphStyle(
        'TableCell',
        fontName=FONT_NAME,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#334155')
    )

    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        fontName=FONT_NAME_BOLD,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#0f172a')
    )

    story = []

    # ==================== [COVER PAGE] ====================
    story.append(Spacer(1, 100))
    
    # 뱃지 테이블
    badge_p = Paragraph("KBL ANALYTICS ARCHITECTURE SPECIFICATION", cover_badge_style)
    badge_table = Table([[badge_p]], colWidths=[310])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#2563eb')),
        ('PADDING', (0,0), (-1,-1), 6),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 20))

    story.append(Paragraph("KBL 선수 차기 시즌 성적 예측 및<br/>세부 지표 분석 시스템 설계서", cover_title_style))
    story.append(Paragraph("Go 언어 기반의 통계적 프로젝션 파이프라인과 다각도 세이버메트릭스 대시보드 구축", cover_sub_style))
    story.append(Spacer(1, 40))

    # 표지 메타정보 박스
    meta_data = [
        [Paragraph("<b>프로젝트 명칭</b>", body_style), Paragraph("KBL Next-Season Projection & Analytics Platform", body_style)],
        [Paragraph("<b>구현 언어</b>", body_style), Paragraph("Go (Golang) - 단일 바이너리 올인원 배포", body_style)],
        [Paragraph("<b>예측 방법론</b>", body_style), Paragraph("방식 A (Marcel 가중평균/에이징) + 방식 C (포제션/효율성) 하이브리드", body_style)],
        [Paragraph("<b>세부 분석 항목</b>", body_style), Paragraph("샷 존별 성공률, 기대 득점(xPTS), On/Off 마진, 종합 수비 지표", body_style)],
        [Paragraph("<b>문서 버전 / 일자</b>", body_style), Paragraph("v1.0.0 / 2026년 9월 11일", body_style)],
    ]
    meta_table = Table(meta_data, colWidths=[120, 390])
    meta_table.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,0), 1.5, colors.HexColor('#3b82f6')),
        ('LINEBELOW', (0,-1), (-1,-1), 1.5, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 8),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f8fafc')),
        ('BACKGROUND', (1,0), (1,-1), colors.HexColor('#ffffff')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 7),
    ]))
    story.append(meta_table)

    story.append(PageBreak())

    # ==================== [SECTION 1] ====================
    story.append(Paragraph("1. 시스템 개요 및 목적", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=8))
    story.append(Paragraph(
        "본 시스템은 대한민국 프로농구(KBL) 리그의 역사적 데이터를 기반으로 <b>차기 시즌 선수의 성적을 과학적으로 예측(Projection)</b>하고, "
        "단순 박스스코어를 넘어 <b>선수의 코트 위 실제 가치와 플레이스타일을 다각도로 분석</b>하는 고성능 통계 분석 프로그램입니다.", body_style
    ))

    # 핵심 목표 박스
    goals_content = [
        [Paragraph("<b>💡 4대 핵심 개발 목표</b>", h3_style)],
        [Paragraph("• <b>소표본 안정성 확보</b>: 54경기 체제의 KBL 데이터 특성에 맞춰 통계적 과적합(Overfitting)을 원천 차단하는 회귀 모델 구축", bullet_style)],
        [Paragraph("• <b>볼륨과 효율성의 완벽한 결합</b>: 직관적인 경기당 스탯(Volume)과 순수 기량을 입증하는 2차 세이버메트릭스(Efficiency) 동시 제공", bullet_style)],
        [Paragraph("• <b>선수 가치 다각도 분석</b>: 위치별 샷 차트, 기대 득점(xPTS), 온/오프 득점 마진, 매치업 억제율 등 고급 지표 통합", bullet_style)],
        [Paragraph("• <b>Go 단일 바이너리 올인원 배포</b>: Node.js나 외부 DB 설치 없이 Go 실행 파일 하나로 브라우저 인터랙티브 대시보드 제공", bullet_style)],
    ]
    goals_table = Table(goals_content, colWidths=[510])
    goals_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#eff6ff')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#bfdbfe')),
        ('PADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 8),
    ]))
    story.append(goals_table)
    story.append(Spacer(1, 10))

    # ==================== [SECTION 2] ====================
    story.append(Paragraph("2. 예측 모델링 방법론 (A + C 하이브리드 파이프라인)", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=8))
    story.append(Paragraph(
        "단순 경기당 스탯(Volume)만 예측하면 팀 전술 변화나 출전시간 변동을 놓치기 쉽고, 포제션 기반 2차 스탯만 보면 실제 현장 체감이 어렵습니다. "
        "따라서 <b>방식 A(Marcel 프로젝션)의 안정적인 추세 예측력</b>과 <b>방식 C(포제션/효율성)의 전술 중립적 순수 기량 검증력</b>을 결합한 하이브리드 파이프라인을 구축합니다.", body_style
    ))

    # 3단계 흐름 요약 박스
    flow_data = [
        [
            Paragraph("<b>Step 1. 포제션 정규화 (방식 C)</b><br/>3시즌 박스스코어를 100포제션당 스탯 및 TS%, USG%로 변환", bullet_style),
            Paragraph("<b>➔</b>", h2_style),
            Paragraph("<b>Step 2. Marcel 코어 예측 (방식 A)</b><br/>가중치 5:4:3 + 에이징 커브 + 리그 평균 회귀 적용", bullet_style),
            Paragraph("<b>➔</b>", h2_style),
            Paragraph("<b>Step 3. 최종 스케일링 결합</b><br/>예상 출전시간(MPG)과 팀 Pace를 곱해 최종 메인/서브 산출", bullet_style)
        ]
    ]
    flow_table = Table(flow_data, colWidths=[155, 20, 155, 20, 160])
    flow_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('ALIGN', (1,0), (1,0), 'CENTER'),
        ('ALIGN', (3,0), (3,0), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(flow_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("2.1 파이프라인 단계별 계산 공식", h2_style))
    
    formula_data = [
        [Paragraph("<b>[Step 1] 팀 포제션 및 효율성 지표 변환 공식 (KBL 40분 기준)</b>", h3_style)],
        [Paragraph("• <b>팀 포제션 추정 (Poss)</b> ≈ 0.96 × (FGA + 0.44 × FTA - ORB + TOV)", formula_style)],
        [Paragraph("• <b>100 포제션당 스탯 (Stat₁₀₀)</b> = (선수 스탯 / 선수 출전시간) × (40분 / 팀 Poss) × 100", formula_style)],
        [Paragraph("• <b>트루 슈팅 성공률 (TS%)</b> = 총 득점 / [2 × (FGA + 0.44 × FTA)]", formula_style)],
        [Paragraph("• <b>유효 야투 성공률 (eFG%)</b> = (FGM + 0.5 × 3PM) / FGA", formula_style)],
        [Paragraph("• <b>공격 점유율 (USG%)</b> = 100 × [(FGA + 0.44 × FTA + TOV) × (팀 총 출전시간 / 5)] / [선수 출전시간 × (팀 FGA + 0.44 × 팀 FTA + 팀 TOV)]", formula_style)],
        [Paragraph("<b>[Step 2] Marcel 프로젝션 & 에이징 커브</b>", h3_style)],
        [Paragraph("• <b>3개년 가중 평균</b>: (최근 시즌 × 5 + 2년 전 × 4 + 3년 전 × 3) / 12", formula_style)],
        [Paragraph("• <b>리그 평균 회귀</b>: W_regress = C / (C + 선수 통산 출전분) (표본이 적을수록 리그 평균으로 수렴)", formula_style)],
        [Paragraph("• <b>에이징 팩터</b>: 만 28세 정점 기준, 24세 이하는 연 +1~2% 발전, 30세 이상은 연 -2~4% 감소", formula_style)],
        [Paragraph("<b>[Step 3] 최종 경기당 볼륨 산출</b>", h3_style)],
        [Paragraph("• <b>예상 PPG</b> = (예상 PTS₁₀₀ × 팀 예상 Pace / 100) × (예상 MPG / 40분)  <i>(RPG, APG 등 동일 원리 적용)</i>", formula_style)],
    ]
    formula_table = Table(formula_data, colWidths=[510])
    formula_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f1f5f9')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 6),
    ]))
    story.append(formula_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("2.2 메인 지표(Volume)와 서브 지표(Efficiency) 비교", h2_style))
    metric_table_data = [
        [Paragraph("구분", table_header_style), Paragraph("산출 항목", table_header_style), Paragraph("분석 목적 및 기대 효과", table_header_style)],
        [
            Paragraph("<b>메인 지표<br/>(Volume)</b>", table_cell_bold),
            Paragraph("예상 경기수(GP), 출전시간(MPG), 득점(PPG), 리바운드(RPG), 어시스트(APG), 스틸, 블록, 3점 성공수", table_cell_style),
            Paragraph("팬, 현장 코칭스태프, 판타지 농구에서 직관적으로 선수의 다음 시즌 실제 생산 볼륨을 파악", table_cell_style)
        ],
        [
            Paragraph("<b>서브 지표<br/>(Efficiency)</b>", table_cell_bold),
            Paragraph("TS%, eFG%, USG%(공격점유율), AST/TO 비율, Per 100 포제션 지표, ORtg / DRtg", table_cell_style),
            Paragraph("단순히 출전시간만 늘어나서 스탯이 올라간 '볼륨 착시'를 걸러내고, 선수의 순수 효율 검증", table_cell_style)
        ]
    ]
    m_table = Table(metric_table_data, colWidths=[90, 210, 210])
    m_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(m_table)

    story.append(PageBreak())

    # ==================== [SECTION 3] ====================
    story.append(Paragraph("3. 심층 세부 지표 분석 기능", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=8))
    story.append(Paragraph(
        "선수의 슛 성향, 공격 결정력, 코트 영향력, 수비력을 입체적으로 분석하기 위해 4대 세부 모듈을 제공합니다.", body_style
    ))

    story.append(Paragraph("3.1 코트 위치별 슈팅 성공률 (Shot Zone Breakdown)", h2_style))
    story.append(Paragraph("코트를 5대 핵심 구역으로 나누어 선수의 슈팅 성향과 리그 평균 대비 득점 효율을 비교 분석합니다.", body_style))

    zone_table_data = [
        [Paragraph("구역 (Zone)", table_header_style), Paragraph("거리 및 슈팅 유형", table_header_style), Paragraph("핵심 지표 및 의미", table_header_style)],
        [Paragraph("골밑 (Rim / RA)", table_cell_bold), Paragraph("골밑 1.25m 이내, 레이업 및 덩크", table_cell_style), Paragraph("골밑 마무리 능력, 컨택 후 득점 성공률", table_cell_style)],
        [Paragraph("페인트존 (In the Paint)", table_cell_bold), Paragraph("골밑 외 페인트존, 플로터, 숏미드", table_cell_style), Paragraph("가드/포워드의 플로터 및 쇼트 점퍼 정확도", table_cell_style)],
        [Paragraph("미드레인지 (Mid-Range)", table_cell_bold), Paragraph("엘보우, 자유투 라인 풀업 점퍼", table_cell_style), Paragraph("클러치 상황에서의 자가 발전(Self-Creation) 능력", table_cell_style)],
        [Paragraph("코너 3점 (Corner 3)", table_cell_bold), Paragraph("거리 6.6m, 코너 좌/우 오픈 찬스", table_cell_style), Paragraph("스페이싱 롤플레이어 및 캐치앤슛 효율", table_cell_style)],
        [Paragraph("탑/윙 3점 (Above the Break)", table_cell_bold), Paragraph("거리 6.75m, 정면 및 45도 3점", table_cell_style), Paragraph("메인 볼핸들러의 풀업 3점 및 외곽 폭발력", table_cell_style)],
    ]
    z_table = Table(zone_table_data, colWidths=[120, 180, 210])
    z_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(z_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("3.2 기대 득점값 (Expected Points, xPTS) & 슈팅 부가가치 (PAE)", h2_style))
    story.append(Paragraph(
        "축구의 xG 개념을 농구에 적용하여 <b>'선수가 잡았던 찬스의 질'</b>과 <b>'선수의 순수 마무리 결정력'</b>을 분리 평가합니다.", body_style
    ))
    
    xpts_box_data = [
        [Paragraph("<b>기대 득점 (xPTS) 및 PAE 산출 공식</b>", h3_style)],
        [Paragraph("• <b>기대 득점 (xPTS)</b> = ∑ [해당 구역 FGA × 해당 구역 리그 평균 FG% × 슛 가치(2 or 3)] + (FTA × 리그 평균 FT%)", formula_style)],
        [Paragraph("• <b>슈팅 부가가치 (PAE, Points Above Expected)</b> = 실제 득점 - xPTS", formula_style)],
        [Paragraph("• <b>PAE > 0 (플러스)</b>: 수비 컨테스트나 터프샷 상황에서도 득점을 만들어내는 <b>탁월한 결정력의 해결사</b>", bullet_style)],
        [Paragraph("• <b>PAE < 0 (마이너스)</b>: 전술적으로 양질의 오픈 찬스를 공급받았으나 마무리가 불안정했던 선수", bullet_style)],
    ]
    xpts_box = Table(xpts_box_data, colWidths=[510])
    xpts_box.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(xpts_box)
    story.append(Spacer(1, 8))

    story.append(Paragraph("3.3 득점 마진 (On/Off Net Rating)", h2_style))
    story.append(Paragraph(
        "선수의 출전 여부가 팀 득실 마진에 미치는 실질적인 영향력을 측정합니다.<br/>"
        "• <b>On-Court Net Rating</b>: 선수가 코트에 있을 때 100 포제션당 팀 득실 마진 (ORtg - DRtg)<br/>"
        "• <b>On/Off Net Differential</b> = (코트 위 팀 Net Rating) - (벤치에 있을 때 팀 Net Rating)<br/>"
        "  ➔ 선수가 코트에 들어갔을 때 팀 경기력이 실제로 얼마나 상승하는지를 증명하는 핵심 승리 기여 지표.", body_style
    ))
    story.append(Spacer(1, 4))

    story.append(Paragraph("3.4 수비 종합 지표 (Defensive Impact)", h2_style))
    story.append(Paragraph(
        "박스스코어에 잘 드러나지 않는 수비 공헌도를 다각도로 측정합니다.<br/>"
        "• <b>DRtg (수비 레이팅)</b>: 코트 위 100 포제션당 실점 억제력<br/>"
        "• <b>D-Reb% (수비 리바운드 점유율)</b>: 상대 공격 실패 시 수비 리바운드를 확보하여 상대 공격을 종료시키는 능력<br/>"
        "• <b>STOCKS Rate (스탁스 비율)</b>: STL% + BLK% (적극적인 볼 차단 및 림 프로텍션 기여도)<br/>"
        "• <b>DFG% Diff (매치업 억제율)</b>: 상대 선수의 평소 야투율 대비 해당 선수가 수비했을 때 깎아낸 성공률 편차", body_style
    ))

    story.append(PageBreak())

    # ==================== [SECTION 4] ====================
    story.append(Paragraph("4. KBL 리그 특화 보정 요소", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=8))
    story.append(Paragraph(
        "NBA 기반 모델을 KBL에 단순 대입하면 심각한 오차가 발생합니다. 본 시스템은 다음 4대 KBL 특수 요소를 보정합니다.", body_style
    ))

    kbl_factors = [
        [Paragraph("특수 요소", table_header_style), Paragraph("KBL 리그 환경", table_header_style), Paragraph("시스템 보정 로직", table_header_style)],
        [
            Paragraph("<b>40분 경기 체제</b>", table_cell_bold),
            Paragraph("NBA(48분)와 달리 쿼터당 10분, 총 40분 경기", table_cell_style),
            Paragraph("모든 포제션 계산 및 Per-Minute 스케일링을 40분 표준으로 일괄 정규화", table_cell_style)
        ],
        [
            Paragraph("<b>외국인 선수 및<br/>아시아 쿼터</b>", table_cell_bold),
            Paragraph("외국인 선수의 볼 점유율 및 공격 옵션 비중이 리그 전체 판도를 지배", table_cell_style),
            Paragraph("외국인 선수 유형에 따라 국내 선수의 예상 USG% 및 공격 롤 변동 가중치 부여", table_cell_style)
        ],
        [
            Paragraph("<b>상무 (군 복무)<br/>공백 및 복귀</b>", table_cell_bold),
            Paragraph("1.5년의 군 복무 전후로 선수의 출전 기회 및 역할 변화 발생", table_cell_style),
            Paragraph("복귀 시즌 선수의 기량 감가상각 및 폼 회복 곡선을 별도 파라미터로 처리", table_cell_style)
        ],
        [
            Paragraph("<b>54경기 소표본<br/>안정화</b>", table_cell_bold),
            Paragraph("표본 수가 적어 단일 시즌 이상치(Fluke)에 의한 왜곡 위험 높음", table_cell_style),
            Paragraph("과적합이 심한 딥러닝 대신 안정적인 Marcel 리그 평균 회귀 및 베이지안 수렴 적용", table_cell_style)
        ]
    ]
    k_table = Table(kbl_factors, colWidths=[100, 190, 220])
    k_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(k_table)
    story.append(Spacer(1, 14))

    # ==================== [SECTION 5] ====================
    story.append(Paragraph("5. Go 언어 기반 시스템 아키텍처 및 구현 설계", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=8))
    
    story.append(Paragraph("5.1 Go 단일 바이너리 올인원 대시보드 (`go:embed` 활용)", h2_style))
    story.append(Paragraph(
        "Go 표준 라이브러리의 <code>go:embed</code> 기능을 통해 HTML/CSS/Chart.js 템플릿을 실행 파일 안에 단일 바이너리로 패키징합니다. "
        "사용자는 별도의 복잡한 웹 서버나 DB 구축 없이 <b>단일 바이너리 실행 즉시 로컬 브라우저(http://localhost:8080)에서 대시보드</b>를 사용할 수 있습니다.", body_style
    ))

    # 대시보드 UI 레이아웃 안내
    dash_layout = [
        [Paragraph("<b>[대시보드 원페이지 UI 레이아웃 구성]</b>", h3_style)],
        [Paragraph("• <b>[상단 요약 카드]</b> 차기 시즌 예측 스탯 요약 (메인 볼륨 MPG, PPG, RPG, APG + 서브 효율 TS%, USG%, AST/TO)", bullet_style)],
        [Paragraph("• <b>[중앙 좌측 샷 차트]</b> 농구 코트 그래픽 위 5대 구역별 빈도 및 성공률 히트맵 + 기대 득점(xPTS) / 슈팅 부가가치(PAE) 카드", bullet_style)],
        [Paragraph("• <b>[중앙 우측 온/오프 마진]</b> 코트 위 팀 득실 마진 vs 벤치 팀 득실 마진 비교 인터랙티브 바 차트", bullet_style)],
        [Paragraph("• <b>[하단 종합 레이더 차트]</b> 5대 플레이스타일 축 (득점력, 외곽슛, 플레이메이킹, 리바운드, 수비력) 시각화", bullet_style)],
    ]
    dash_box = Table(dash_layout, colWidths=[510])
    dash_box.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#eff6ff')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#bfdbfe')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(dash_box)
    story.append(Spacer(1, 10))

    story.append(Paragraph("5.2 Go 도메인 핵심 데이터 모델 (Struct)", h2_style))
    
    code_text = """package domain

// PlayerDetailedProfile: 선수 종합 분석 및 프로젝션 루트 구조체
type PlayerDetailedProfile struct {
    PlayerID   string               `json:"player_id"`
    Name       string               `json:"name"`
    Team       string               `json:"team"`
    Age        int                  `json:"age"`
    Position   string               `json:"position"`

    Shooting   ShootingProfile      `json:"shooting"`   // 샷 존 및 xPTS
    Margin     ImpactMargin         `json:"margin"`     // On/Off 득점 마진
    Defense    DefensiveMetrics     `json:"defense"`    // 종합 수비 지표
    Projection ProjectedStatsOutput `json:"projection"` // 메인(A) + 서브(C) 예측치
}

// ProjectedStatsOutput: 메인 볼륨과 서브 효율 결합 모델
type ProjectedStatsOutput struct {
    // [메인 지표] 경기당 전통 볼륨 (Marcel + Scale)
    ProjectedGames   int     `json:"projected_games"`
    ProjectedMPG     float64 `json:"projected_mpg"`
    ProjectedPPG     float64 `json:"projected_ppg"`
    ProjectedRPG     float64 `json:"projected_rpg"`
    ProjectedAPG     float64 `json:"projected_apg"`
    Projected3PM     float64 `json:"projected_3pm"`

    // [서브 지표] 포제션 기반 효율성 및 2차 지표
    TSPercentage     float64 `json:"ts_pct"`      // True Shooting %
    EFGPercentage    float64 `json:"efg_pct"`     // Effective FG %
    USGPercentage    float64 `json:"usg_pct"`     // Usage Rate %
    ASTtoTORatio     float64 `json:"ast_to_to"`   // 어시스트/턴오버 비율
    Per100PTS        float64 `json:"per_100_pts"` // 100포제션당 득점
}"""

    code_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in code_text.split('\n')]
    code_table = Table(code_lines, colWidths=[510])
    code_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 1),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,0), 6),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 6),
    ]))
    story.append(code_table)

    # Build Document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {filename}")

if __name__ == '__main__':
    output_pdf = r"c:\Users\user\Desktop\kbl\KBL_Player_Projection_System_Design.pdf"
    build_pdf(output_pdf)
