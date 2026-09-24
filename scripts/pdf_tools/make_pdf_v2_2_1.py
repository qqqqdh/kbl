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
            self.drawString(38, 810, "KBL 선수 성적 예측 시스템 - Phase 1 MVP 최종 확정 규격서 (v2.2.1)")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 804, 557, 804)

            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(557, 24, page_text)
            self.drawString(38, 24, "CONFIDENTIAL - KBL Analytics Production Specification v2.2.1 Verified")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 34, 557, 34)

        self.restoreState()

def build_pdf_v2_2_1(filename):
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
    badge_p = Paragraph("FINAL PRODUCTION IMPLEMENTATION SPECIFICATION v2.2.1 VERIFIED", cover_badge_style)
    badge_table = Table([[badge_p]], colWidths=[360])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#1e3a8a')),
        ('PADDING', (0,0), (-1,-1), 4),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("KBL 선수 성적 예측 시스템<br/>Phase 1 MVP 최종 확정 규격서 (v2.2.1)", cover_title_style))
    story.append(Paragraph("분위수 시점 누수 방지, 감사 전용 테이블, Historical/Projected 분리 및 검증된 Go 패키지 골격", cover_sub_style))
    story.append(Spacer(1, 8))

    # v2.2.1 5대 확정 사항 요약
    final_summary = [
        [Paragraph("<b>🎯 v2.2.1 5대 최종 완결 사항 (go test ./... 통과 검증 완료)</b>", h3_style)],
        [Paragraph("1. <b>잔차 분위수 계산 시점 누수 원천 차단</b>: 검증 시즌 T의 잔차 분위수는 T-1 이전 시즌 데이터만 사용, 그룹 분류도 예측 시점의 과거/예측 MPG로만 한정", bullet_style)],
        [Paragraph("2. <b>사후 정정 감사 전용 테이블(box_score_record_versions) 분리</b>: 원본 JSON 스냅샷, 해시, supersedes_version 불변(Immutable) 보존", bullet_style)],
        [Paragraph("3. <b>완전한 컴파일 가능 Go 골격 및 단위테스트 통과</b>: domain, metrics, projection, repository 패키지 전수 컴파일 및 go test 통과", bullet_style)],
        [Paragraph("4. <b>신뢰도 등급(GRADE A/B/C) 및 상태 플래그 규칙 확정</b>: 출전시간(600분+), 결장률(15%미만), 이적/부상/신인 플래그 매트릭스 수립", bullet_style)],
        [Paragraph("5. <b>API 응답의 과거 관측 효율 vs 다음 시즌 예측 효율 분리</b>: historical_advanced vs projected_advanced 나란히 제공", bullet_style)],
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
        [Paragraph("<b>문서 상태</b>", body_style), Paragraph("<b>FINAL SIGN-OFF (구현 진행 중 및 패키지 빌드 검증 완료)</b>", body_style)],
        [Paragraph("<b>테스트 결과</b>", body_style), Paragraph("<code>PASS: TestCalculator_ZeroDivisionGuards, TestCalculator_NormalMetrics (ok)</code>", body_style)],
        [Paragraph("<b>구현 환경</b>", body_style), Paragraph("Go 1.24.1 amd64 / SQLite CGO-Free DDL / configs/projection_params.json", body_style)],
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

    # ==================== [SECTION 1: TIME LEAKAGE & RESIDUALS] ====================
    story.append(Paragraph("1. 잔차 분위수 계산 시점 및 그룹핑 누수(Data Leakage) 차단", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "검증 시즌 T의 신뢰구간 산출 시 미래 정보가 유입되는 것을 차단하기 위해 <b>계산 시점과 그룹 분류 기준을 엄격히 규정</b>합니다.", body_style
    ))

    leak_box = [
        [Paragraph("<b>잔차 분위수(Empirical Residual Quantiles) 산출 시점 및 데이터 격리 규칙</b>", h3_style)],
        [Paragraph("• <b>잔차 데이터 풀(Residual Pool)</b>: 대상 시즌 T의 잔차 분위수는 <b>반드시 T-3 ~ T-1 시즌의 Out-of-Sample 잔차(Actual - Predicted)만</b>으로 계산한다.", formula_style)],
        [Paragraph("• <b>그룹핑 누수 방지 (No Future Labeling)</b>: 주전/벤치/신인 그룹 분류 시 대상 시즌 T의 사후 실제 출전시간을 사용하는 것은 중대한 누수임. "
                   "<b>반드시 예측 시점에 이미 확정된 과거 직전 시즌(T-1) MPG 또는 1단계 예측치(Projected MPG)를 기준</b>으로 그룹을 분류한다.<br/>"
                   "- 주전 그룹: Projected MPG >= 25.0분<br/>"
                   "- 로테이션 그룹: 12.0분 <= Projected MPG < 25.0분<br/>"
                   "- 벤치/유망주: Projected MPG < 12.0분<br/>"
                   "- 외국인 선수: 외국인 전용 잔차 풀 분리", formula_style)],
    ]
    l_table = Table(leak_box, colWidths=[522])
    l_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#3b82f6')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(l_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 2: AUDIT TABLE] ====================
    story.append(Paragraph("2. 사후 정정 이력 감사 전용 테이블 (box_score_record_versions)", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "기존 메인 테이블 외에, 기록 정정 전후의 스냅샷을 영구 보존하는 <b>불변(Immutable) 감사 테이블 DDL</b>을 구축했습니다.", body_style
    ))

    audit_ddl = """CREATE TABLE IF NOT EXISTS box_score_record_versions (
    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    team_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    record_version INTEGER NOT NULL,
    source_hash TEXT NOT NULL,
    raw_payload_path TEXT NOT NULL,
    supersedes_version INTEGER,
    is_stale BOOLEAN NOT NULL DEFAULT 0,
    quality_flags TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL, -- 당시의 전체 스탯 스냅샷 JSON
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (game_id) REFERENCES games(game_id)
);
CREATE INDEX IF NOT EXISTS idx_audit_player_game ON box_score_record_versions(game_id, player_id, record_version);"""
    a_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in audit_ddl.split('\n')]
    a_table = Table(a_lines, colWidths=[522])
    a_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(a_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 3: CONFIDENCE GRADES & FLAGS] ====================
    story.append(Paragraph("3. 신뢰도 등급(Confidence Grade) 및 상태 플래그 판정 규칙", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    
    grade_data = [
        [Paragraph("등급 (Grade)", table_header_style), Paragraph("판정 조건 (매트릭스 기준)", table_header_style), Paragraph("예측 신뢰 수준 및 오차 특성", table_header_style)],
        [
            Paragraph("<b>GRADE_A<br/>(High)</b>", table_cell_bold),
            Paragraph("• 최근 3시즌 누적 출전시간 >= 1,800분 (시즌 평균 600분+)<br/>• 결장 경기율 < 15% (54경기 중 46경기 이상 출전)<br/>• 이번 시즌 FA 이적 없음, 군 복무 공백 없음", table_cell_style),
            Paragraph("<b>최고 신뢰도</b>: 잔차 분산이 매우 작고 예측 구간이 좁게 형성됨 (안정적 주전)", table_cell_style)
        ],
        [
            Paragraph("<b>GRADE_B<br/>(Medium)</b>", table_cell_bold),
            Paragraph("• 최근 2시즌 누적 출전시간 >= 800분<br/>• FA 이적/감독 교체 발생, 또는 경미한 부상 결장(15~30%)", table_cell_style),
            Paragraph("<b>보통 신뢰도</b>: 롤 변동 또는 환경 변화로 인한 중간 수준의 분산", table_cell_style)
        ],
        [
            Paragraph("<b>GRADE_C<br/>(Low)</b>", table_cell_bold),
            Paragraph("• 신인 선수(과거 데이터 부재)<br/>• 상무/군 복무 복귀자, 또는 최근 시즌 출전시간 < 200분<br/>• 직전 시즌 장기 부상(50% 이상 결장) 이력", table_cell_style),
            Paragraph("<b>높은 불확실성</b>: 사전 분포(Prior) 의존도가 높고 예측 구간이 넓게 형성됨", table_cell_style)
        ],
    ]
    g_table = Table(grade_data, colWidths=[80, 252, 190])
    g_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 3.5),
    ]))
    story.append(g_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("3.2 상태 플래그 (Status Flags) 전수 정의", h2_style))
    story.append(Paragraph(
        "• <code>FLAG_ROOKIE</code>: 프로 리그 1년 차 신인 선수 (드래프트 순위별 Prior 적용)<br/>"
        "• <code>FLAG_VETERAN_32P</code>: 개막일 기준 만 32세 이상 선수 (출전시간 및 기량 에이징 감쇠 적용)<br/>"
        "• <code>FLAG_MILITARY_RETURN</code>: 상무 군 복무 복귀 선수 (1.5년 공백 감가상각 및 MPG 15% 감축)<br/>"
        "• <code>FLAG_TEAM_TRANSFERRED</code>: FA 이적 또는 트레이드로 소속팀 변경 (팀 템포/롤 재조정)<br/>"
        "• <code>FLAG_COACH_CHANGED</code>: 팀 감독 교체 (팀 Pace 50:50 리그 평균 회귀)<br/>"
        "• <code>FLAG_INJURY_RISK</code>: 직전 시즌 장기 부상으로 25경기 미만 소화 (경기수 예측 시 내구성 페널티)<br/>"
        "• <code>FLAG_LOW_SAMPLE</code>: 과거 출전시간 200분 미만 소표본 (리그 평균 회귀율 80%+)", body_style
    ))

    story.append(PageBreak())

    # ==================== [SECTION 4: HISTORICAL VS PROJECTED API] ====================
    story.append(Paragraph("4. 과거 관측 효율 vs 차기 시즌 예측 효율 분리 API", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))
    story.append(Paragraph(
        "사용자가 선수의 <b>'과거 실측 효율'과 '다음 시즌 예측 효율'의 변화 추세를 명확히 비교</b>할 수 있도록 API 응답 스키마를 분리했습니다.", body_style
    ))

    api_v221 = """GET /api/v1/players/{id}/projection?season=2025
{
  "player_id": "290510",
  "player_name": "이정현",
  "team_id": "SONO",
  "target_season": 2025,
  "age_at_season": 26,

  // [1. 메인 볼륨 스탯 (GP / MPG / Rate 3원 분해)]
  "projected_gp": 52.0,
  "projected_mpg": 33.4,
  "projected_ppg": 17.6,
  "projected_rpg": 3.8,
  "projected_apg": 6.2,
  "projected_total_pts": 915.2,

  // [2. 예측 구간 (Q_res 기반, 하한 0 클램핑)]
  "ppg_intervals": {
    "interval_80": { "lower": 15.2, "upper": 20.1 },
    "interval_90": { "lower": 13.8, "upper": 21.6 }
  },

  // [3. 과거 관측 효율 vs 다음 시즌 예측 효율 분리!]
  "historical_advanced": {
    "ts_pct": 0.554,
    "efg_pct": 0.502,
    "usg_pct": 26.8,
    "ast_to_to": 2.15,
    "per_100_pts": 27.2
  },
  "projected_advanced": {
    "ts_pct": 0.562,    // Marcel 및 에이징 곡선 적용 후 예상치
    "efg_pct": 0.510,
    "usg_pct": 27.1,
    "ast_to_to": 2.22,
    "per_100_pts": 27.8
  },

  // [4. 신뢰도 메타데이터 & 플래그]
  "metadata": {
    "confidence_grade": "GRADE_A",
    "status_flags": [],
    "model_version": "marcel-kbl-v1.0",
    "is_stale": false,
    "generated_at": "2026-09-11T16:00:00Z"
  }
}"""
    api_lines = [[Paragraph(f"<pre>{line}</pre>", code_style)] for line in api_v221.split('\n')]
    api_table = Table(api_lines, colWidths=[522])
    api_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')),
        ('PADDING', (0,0), (-1,-1), 0.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,0), 3),
        ('BOTTOMPADDING', (0,-1), (-1,-1), 3),
    ]))
    story.append(api_table)
    story.append(Spacer(1, 6))

    # ==================== [SECTION 5: CODEBASE STATUS] ====================
    story.append(Paragraph("5. 검증된 Go 패키지 골격 및 MVP 구현 완료 현황", h1_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=5))

    status_data = [
        [Paragraph("패키지 / 파일", table_header_style), Paragraph("구현 내용 및 검증 상태", table_header_style)],
        [Paragraph("<code>go.mod</code>", table_cell_bold), Paragraph("<code>github.com/kbl-analytics/kbl</code> (Go 1.24.1 amd64 환경)", table_cell_style)],
        [Paragraph("<code>configs/projection_params.json</code>", table_cell_bold), Paragraph("가중치 5:4:3, C값, 에이징 감쇠, 상무/외인 계수 외부 설정화 완료", table_cell_style)],
        [Paragraph("<code>migrations/001_init_schema.sql</code>", table_cell_bold), Paragraph("박스스코어, <b>이력 감사(box_score_record_versions)</b>, 라인업 DDL 완비", table_cell_style)],
        [Paragraph("<code>internal/domain/</code>", table_cell_bold), Paragraph("BoxScore, TeamBox, Stint, MetricContext, Historical/Projected 분리 모델", table_cell_style)],
        [Paragraph("<code>internal/metrics/</code>", table_cell_bold), Paragraph("SafeDiv 0 나눗셈 방어, TS%, eFG%, USG%, AST/TO 계산기 및 <b>단위 테스트 통과</b>", table_cell_style)],
        [Paragraph("<code>internal/repository/</code>", table_cell_bold), Paragraph("데이터 적재 및 이력 감사 조회 인터페이스 선언 완료", table_cell_style)],
        [Paragraph("<code>internal/projection/</code>", table_cell_bold), Paragraph("프로젝터 및 누수 차단 롤링 백테스트 러너 인터페이스 선언 완료", table_cell_style)],
    ]
    st_table = Table(status_data, colWidths=[175, 347])
    st_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(st_table)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {filename}")

if __name__ == '__main__':
    output_pdf = r"c:\Users\user\Desktop\kbl\KBL_MVP_Implementation_Specification_v2_2_1.pdf"
    build_pdf_v2_2_1(output_pdf)
