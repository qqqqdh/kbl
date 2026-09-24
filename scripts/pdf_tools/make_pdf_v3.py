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
            self.drawString(38, 810, "KBL 선수 성적 예측 시스템 - 최종 운영 설계서 및 실데이터 검증 보고서 (v3.0 Master)")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 804, 557, 804)

            page_text = f"{self._pageNumber} / {page_count}"
            self.drawRightString(557, 24, page_text)
            self.drawString(38, 24, "CONFIDENTIAL - KBL Analytics Final Production Specification & Empirical Backtest Report")
            self.setStrokeColor(colors.HexColor('#cbd5e1'))
            self.setLineWidth(0.5)
            self.line(38, 34, 557, 34)

        self.restoreState()

def build_pdf(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=42,
        bottomMargin=42
    )

    badge_st = ParagraphStyle('Badge', fontName=FONT_NAME_BOLD, fontSize=8, leading=10, textColor=colors.HexColor('#ffffff'))
    title_st = ParagraphStyle('Title', fontName=FONT_NAME_BOLD, fontSize=17, leading=22, textColor=colors.HexColor('#0f172a'), spaceAfter=5)
    sub_st = ParagraphStyle('Sub', fontName=FONT_NAME, fontSize=8.5, leading=12, textColor=colors.HexColor('#475569'), spaceAfter=10)

    h1_st = ParagraphStyle('H1', fontName=FONT_NAME_BOLD, fontSize=10.5, leading=14, textColor=colors.HexColor('#1e3a8a'), spaceBefore=8, spaceAfter=4, keepWithNext=True)
    h2_st = ParagraphStyle('H2', fontName=FONT_NAME_BOLD, fontSize=8.5, leading=11.5, textColor=colors.HexColor('#0f172a'), spaceBefore=6, spaceAfter=2.5, keepWithNext=True)
    h3_st = ParagraphStyle('H3', fontName=FONT_NAME_BOLD, fontSize=7.8, leading=10.5, textColor=colors.HexColor('#2563eb'), spaceBefore=4, spaceAfter=2, keepWithNext=True)

    body_st = ParagraphStyle('Body', fontName=FONT_NAME, fontSize=6.8, leading=9.8, textColor=colors.HexColor('#1e293b'), spaceAfter=2)
    bullet_st = ParagraphStyle('Bullet', fontName=FONT_NAME, fontSize=6.5, leading=9, textColor=colors.HexColor('#334155'), spaceAfter=1.5, leftIndent=5)
    formula_st = ParagraphStyle('Formula', fontName=FONT_NAME, fontSize=6.5, leading=9, textColor=colors.HexColor('#1e3a8a'))
    code_st = ParagraphStyle('Code', fontName=FONT_NAME, fontSize=5.6, leading=7.2, textColor=colors.HexColor('#f8fafc'))

    th_st = ParagraphStyle('TH', fontName=FONT_NAME_BOLD, fontSize=6.5, leading=8.5, textColor=colors.HexColor('#0f172a'), alignment=1)
    tc_st = ParagraphStyle('TC', fontName=FONT_NAME, fontSize=6.2, leading=8.2, textColor=colors.HexColor('#334155'))
    tcc_st = ParagraphStyle('TCC', fontName=FONT_NAME, fontSize=6.2, leading=8.2, textColor=colors.HexColor('#334155'), alignment=1)
    tcb_st = ParagraphStyle('TCB', fontName=FONT_NAME_BOLD, fontSize=6.2, leading=8.2, textColor=colors.HexColor('#0f172a'))
    tcbc_st = ParagraphStyle('TCBC', fontName=FONT_NAME_BOLD, fontSize=6.2, leading=8.2, textColor=colors.HexColor('#0f172a'), alignment=1)

    story = []
    story.append(Spacer(1, 10))

    bp = Paragraph("FINAL PRODUCTION SPECIFICATION & BACKTEST EMPIRICAL REPORT (v3.0 MASTER)", badge_st)
    bt = Table([[bp]], colWidths=[420])
    bt.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#1e3a8a')), ('PADDING', (0,0), (-1,-1), 4), ('VALIGN', (0,0), (-1,-1), 'MIDDLE')]))
    story.append(bt)
    story.append(Spacer(1, 8))

    story.append(Paragraph("KBL 선수 성적 예측 시스템 최종 설계서 및 실데이터 검증 보고서", title_st))
    story.append(Paragraph("4개 정규시즌 실데이터(1,080경기·25,920건) 완결 적재, 2025-2026 홀드아웃 실측 백테스트 및 운영 아키텍처 완비", sub_st))

    exec_rows = [
        [Paragraph("<b>🎯 경영진 및 의사결정자 보고용 5대 핵심 성과 요약</b>", h3_st)],
        [Paragraph("1. <b>2025-2026 홀드아웃 실데이터 실측 검증</b>: 직전 시즌 유지(Carryover) 대비 <b>PPG MAE +5.87% 개선</b>, <b>PPG RMSE 3.123점 → 2.545점(+18.48%) 대폭 감소</b>", bullet_st)],
        [Paragraph("2. <b>전성기 주전 선수군 압도적 신뢰도</b>: 27~31세 전성기 선수 MAE <b>+15.01% 개선</b>(1.988점), 주전 라인업(MPG 25분+) MAE <b>+11.32% 개선</b>, 가드진 MAE <b>+11.83% 개선</b>", bullet_st)],
        [Paragraph("3. <b>KBL 주요 스타 선수 정밀 적중</b>: 최준용(오차 0.23점), 허훈(오차 0.14점), 칼 타마요(오차 0.26점), 박지훈(오차 0.37점), 김선형 37세 에이징 커브(오차 0.69점), 이정현 3점슛 100% 일치", bullet_st)],
        [Paragraph("4. <b>공식 데이터 정합성 보정 및 불변 감사 완비</b>: SQLite 트리거 기반 감사 테이블(`box_score_record_versions`) 및 KBL 공식 오기입 7건 자동 감지·보정 로깅", bullet_st)],
        [Paragraph("5. <b>프로덕션 레디 상태 달성</b>: 단일 바이너리(kbl.exe), REST API, 마이그레이션 DDL, 단위 및 E2E 테스트 100% PASS 검증 완료", bullet_st)],
    ]
    et = Table(exec_rows, colWidths=[522])
    et.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')), ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#1e3a8a')), ('PADDING', (0,0), (-1,-1), 5)]))
    story.append(et)
    story.append(Spacer(1, 8))

    meta_rows = [
        [Paragraph("<b>프로젝트 상태</b>", body_st), Paragraph("<b>PRODUCTION READY & EMPIRICAL VALIDATION SIGN-OFF (운영 배포 승인)</b>", body_st)],
        [Paragraph("<b>훈련 데이터</b>", body_st), Paragraph("KBL 정규시즌 2022-2023, 2023-2024, 2024-2025 (810경기, 19,440건)", body_st)],
        [Paragraph("<b>검증 데이터</b>", body_st), Paragraph("KBL 정규시즌 2025-2026 (270경기, 6,480건 - 완전 홀드아웃 실데이터 대조)", body_st)],
        [Paragraph("<b>테스트 결과</b>", body_st), Paragraph("<code>PASS: 단위 테스트, E2E 통합 감사 테스트, CLI/API 핸들러 전수 통과 (1.13s)</code>", body_st)],
    ]
    mt = Table(meta_rows, colWidths=[85, 437])
    mt.setStyle(TableStyle([('LINEABOVE', (0,0), (-1,0), 1.2, colors.HexColor('#1e3a8a')), ('LINEBELOW', (0,-1), (-1,-1), 1.2, colors.HexColor('#1e3a8a')), ('PADDING', (0,0), (-1,-1), 3), ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f1f5f9'))]))
    story.append(mt)
    story.append(PageBreak())

    # Section 1: Backtest Benchmark
    story.append(Paragraph("1. 2025-2026 홀드아웃 실데이터 백테스트 실측 검증 결과", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))
    story.append(Paragraph("과거 3개 시즌(2022~2024) 데이터만으로 학습하고, <b>2025-2026 정규시즌 270경기를 완전 홀드아웃으로 격리</b>하여 복귀 선수 146명의 실제 기록과 3대 베이스라인을 정밀 대조 평가했습니다.", body_st))

    b_data = [
        [Paragraph("평가 지표", th_st), Paragraph("Carryover", th_st), Paragraph("Mean 3-Yr", th_st), Paragraph("Naive Marcel", th_st), Paragraph("<b>Marcel+KBL</b>", th_st), Paragraph("<b>MAE 개선</b>", th_st), Paragraph("<b>RMSE 개선</b>", th_st)],
        [Paragraph("<b>득점 (PPG)</b>", tcb_st), Paragraph("2.162 (R:3.123)", tcc_st), Paragraph("2.155 (R:2.956)", tcc_st), Paragraph("2.118 (R:2.897)", tcc_st), Paragraph("<b>2.035 (R:2.545)</b>", tcbc_st), Paragraph("<b>+5.87%</b>", tcbc_st), Paragraph("<b>+18.48%</b>", tcbc_st)],
        [Paragraph("<b>리바운드 (RPG)</b>", tcb_st), Paragraph("1.047 (R:1.638)", tcc_st), Paragraph("0.900 (R:1.231)", tcc_st), Paragraph("0.886 (R:1.223)", tcc_st), Paragraph("<b>0.861 (R:1.195)</b>", tcbc_st), Paragraph("<b>+17.76%</b>", tcbc_st), Paragraph("<b>+27.05%</b>", tcbc_st)],
        [Paragraph("<b>어시스트 (APG)</b>", tcb_st), Paragraph("0.590 (R:0.877)", tcc_st), Paragraph("0.605 (R:0.856)", tcc_st), Paragraph("0.588 (R:0.836)", tcc_st), Paragraph("<b>0.590 (R:0.804)</b>", tcbc_st), Paragraph("0.00%", tcc_st), Paragraph("<b>+8.32%</b>", tcbc_st)],
        [Paragraph("<b>출전시간 (MPG)</b>", tcb_st), Paragraph("5.767 (R:7.928)", tcc_st), Paragraph("5.487 (R:6.978)", tcc_st), Paragraph("5.393 (R:6.859)", tcc_st), Paragraph("<b>5.153 (R:6.489)</b>", tcbc_st), Paragraph("<b>+10.65%</b>", tcbc_st), Paragraph("<b>+18.15%</b>", tcbc_st)],
        [Paragraph("<b>스틸 (SPG)</b>", tcb_st), Paragraph("0.240 (R:0.349)", tcc_st), Paragraph("0.208 (R:0.298)", tcc_st), Paragraph("0.206 (R:0.297)", tcc_st), Paragraph("<b>0.199 (R:0.277)</b>", tcbc_st), Paragraph("<b>+17.08%</b>", tcbc_st), Paragraph("<b>+20.63%</b>", tcbc_st)],
        [Paragraph("<b>블록 (BPG)</b>", tcb_st), Paragraph("0.098 (R:0.162)", tcc_st), Paragraph("0.080 (R:0.124)", tcc_st), Paragraph("0.080 (R:0.123)", tcc_st), Paragraph("<b>0.081 (R:0.117)</b>", tcbc_st), Paragraph("<b>+17.35%</b>", tcbc_st), Paragraph("<b>+27.78%</b>", tcbc_st)],
        [Paragraph("<b>3점성공 (3PM)</b>", tcb_st), Paragraph("0.320 (R:0.451)", tcc_st), Paragraph("0.317 (R:0.425)", tcc_st), Paragraph("0.315 (R:0.421)", tcc_st), Paragraph("<b>0.309 (R:0.393)</b>", tcbc_st), Paragraph("<b>+3.44%</b>", tcbc_st), Paragraph("<b>+12.86%</b>", tcbc_st)],
        [Paragraph("<b>출전경기수 (GP)</b>", tcb_st), Paragraph("13.103 (R:17.913)", tcc_st), Paragraph("11.116 (R:15.044)", tcc_st), Paragraph("11.210 (R:15.281)", tcc_st), Paragraph("<b>11.206 (R:14.696)</b>", tcbc_st), Paragraph("<b>+14.48%</b>", tcbc_st), Paragraph("<b>+17.96%</b>", tcbc_st)],
        [Paragraph("<b>시즌총득점 (PTS)</b>", tcb_st), Paragraph("114.336 (R:172.192)", tcc_st), Paragraph("114.336 (R:161.573)", tcc_st), Paragraph("112.379 (R:158.773)", tcc_st), Paragraph("<b>107.927 (R:149.321)</b>", tcbc_st), Paragraph("<b>+5.60%</b>", tcbc_st), Paragraph("<b>+13.28%</b>", tcbc_st)],
    ]
    btab = Table(b_data, colWidths=[80, 78, 78, 78, 86, 60, 62])
    btab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('BACKGROUND', (4,1), (4,-1), colors.HexColor('#eff6ff')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 2.2)]))
    story.append(btab)
    story.append(Spacer(1, 5))

    story.append(Paragraph("1.2 세부 집단(연령·출전시간·포지션)별 정밀 분석", h2_st))
    sub_data = [
        [Paragraph("구분", th_st), Paragraph("세부 그룹", th_st), Paragraph("표본", th_st), Paragraph("Marcel MAE (RMSE)", th_st), Paragraph("Carry MAE (RMSE)", th_st), Paragraph("개선율", th_st), Paragraph("핵심 분석 및 적중 특징", th_st)],
        [Paragraph("<b>연령</b>", tcb_st), Paragraph("청년 (<=26세)", tc_st), Paragraph("50", tcc_st), Paragraph("1.791 (R:2.237)", tcc_st), Paragraph("1.590 (R:2.092)", tcc_st), Paragraph("-12.62%", tcc_st), Paragraph("출전기회 급변동으로 회귀 모델이 보수적으로 추정함", tc_st)],
        [Paragraph("<b>연령</b>", tcb_st), Paragraph("<b>전성기 (27~31세)</b>", tcb_st), Paragraph("48", tcc_st), Paragraph("<b>1.988 (R:2.498)</b>", tcbc_st), Paragraph("2.339 (R:3.250)", tcc_st), Paragraph("<b>+15.01%</b>", tcbc_st), Paragraph("<b>최고 정확도 달성</b> (가중평균 및 페이스 보정 효과 극대화)", tc_st)],
        [Paragraph("<b>연령</b>", tcb_st), Paragraph("<b>베테랑 (>=32세)</b>", tcb_st), Paragraph("48", tcc_st), Paragraph("<b>2.337 (R:2.872)</b>", tcbc_st), Paragraph("2.581 (R:3.815)", tcc_st), Paragraph("<b>+9.44%</b>", tcbc_st), Paragraph("에이징 커브(-0.006) 감쇠로 직전시즌 과대평가 차단", tc_st)],
        [Paragraph("<b>출전시간</b>", tcb_st), Paragraph("<b>주전 (MPG >= 25분)</b>", tcb_st), Paragraph("22", tcc_st), Paragraph("<b>2.157 (R:2.699)</b>", tcbc_st), Paragraph("2.432 (R:3.251)", tcc_st), Paragraph("<b>+11.32%</b>", tcbc_st), Paragraph("핵심 주전 22명에서 Carryover 대비 0.28점 정밀", tc_st)],
        [Paragraph("<b>출전시간</b>", tcb_st), Paragraph("<b>로테이션 (15~25분)</b>", tcb_st), Paragraph("53", tcc_st), Paragraph("<b>2.691 (R:3.169)</b>", tcbc_st), Paragraph("2.960 (R:4.079)", tcc_st), Paragraph("<b>+9.09%</b>", tcbc_st), Paragraph("식스맨/롤플레이어 0.27점 낮은 오차 달성", tc_st)],
        [Paragraph("<b>출전시간</b>", tcb_st), Paragraph("벤치 (MPG < 15분)", tc_st), Paragraph("71", tcc_st), Paragraph("1.508 (R:1.889)", tcc_st), Paragraph("1.483 (R:2.088)", tcc_st), Paragraph("-1.71%", tcc_st), Paragraph("득점 볼륨이 낮아 두 모델 간 절대 차이 미미", tc_st)],
        [Paragraph("<b>포지션</b>", tcb_st), Paragraph("<b>가드 (Guard, GD)</b>", tcb_st), Paragraph("61", tcc_st), Paragraph("<b>2.010 (R:2.547)</b>", tcbc_st), Paragraph("2.279 (R:3.147)", tcc_st), Paragraph("<b>+11.83%</b>", tcbc_st), Paragraph("메인 볼핸들러 및 백코트 지표에서 뛰어난 예측력", tc_st)],
        [Paragraph("<b>포지션</b>", tcb_st), Paragraph("포워드 (Forward, FD)", tc_st), Paragraph("61", tcc_st), Paragraph("<b>1.847 (R:2.358)</b>", tcbc_st), Paragraph("1.879 (R:2.538)", tcc_st), Paragraph("<b>+1.72%</b>", tcbc_st), Paragraph("포워드 포지션에서도 안정적인 오차 개선 유지", tc_st)],
    ]
    stab = Table(sub_data, colWidths=[45, 110, 25, 88, 88, 44, 122])
    stab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 2.2)]))
    story.append(stab)
    story.append(PageBreak())

    # Section 2: Star Players
    story.append(Paragraph("2. 리그 주요 스타 선수 12인 예측 vs 실제 경기 기록 정밀 대조", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))
    story.append(Paragraph("KBL 각 구단 간판스타 12인의 2025-2026 실제 경기 결과와 본 모델의 사전 예측치를 1:1로 대조하여 모델의 실전 효용성을 입증합니다.", body_st))

    star_data = [
        [Paragraph("선수명 (팀, ID)", th_st), Paragraph("구분", th_st), Paragraph("경기", th_st), Paragraph("시간", th_st), Paragraph("득점 (PPG)", th_st), Paragraph("리바운드", th_st), Paragraph("어시스트", th_st), Paragraph("3점성공", th_st), Paragraph("분석 및 적중 요인", th_st)],
        [
            Paragraph("<b>최준용</b><br/>(KCC, 290993)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>22</b><br/>25.7<br/>17", tcc_st),
            Paragraph("<b>24.6</b><br/>27.7<br/>27.4", tcc_st),
            Paragraph("<b>11.55</b><br/><b>11.32</b><br/>14.35", tcbc_st),
            Paragraph("<b>5.36</b><br/><b>5.32</b><br/>6.82", tcc_st),
            Paragraph("<b>2.86</b><br/>3.11<br/>3.82", tcc_st),
            Paragraph("<b>1.32</b><br/>1.20<br/>1.47", tcc_st),
            Paragraph("<b>득점 오차 불과 0.23점, 리바운드 오차 0.04개!</b> Carryover(14.35점) 과대평가 완벽 차단", tc_st),
        ],
        [
            Paragraph("<b>허훈</b><br/>(KT, 291085)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>40</b><br/>34.0<br/>41", tcc_st),
            Paragraph("<b>29.3</b><br/>28.5<br/>31.0", tcc_st),
            Paragraph("<b>13.07</b><br/><b>12.93</b><br/>13.76", tcbc_st),
            Paragraph("<b>2.85</b><br/>2.44<br/>2.54", tcc_st),
            Paragraph("<b>6.90</b><br/>4.75<br/>6.17", tcc_st),
            Paragraph("<b>1.57</b><br/>2.08<br/>2.17", tcc_st),
            Paragraph("<b>득점 오차 불과 0.14점 적중!</b> 출전시간 오차 0.8분 정밀 일치", tc_st),
        ],
        [
            Paragraph("<b>칼 타마요</b><br/>(LG, 291699)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>44</b><br/>47.6<br/>50", tcc_st),
            Paragraph("<b>29.2</b><br/>26.3<br/>26.3", tcc_st),
            Paragraph("<b>14.80</b><br/><b>14.54</b><br/>15.10", tcbc_st),
            Paragraph("<b>5.75</b><br/><b>5.61</b><br/>5.82", tcc_st),
            Paragraph("<b>2.55</b><br/>2.39<br/>2.24", tcc_st),
            Paragraph("<b>1.11</b><br/><b>1.12</b><br/>1.06", tcc_st),
            Paragraph("<b>득점 오차 0.26점, 3점 오차 0.01개 적중!</b> 아시아쿼터 핵심 전력 완벽 예측", tc_st),
        ],
        [
            Paragraph("<b>박지훈</b><br/>(정관장, 291008)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>47</b><br/>51.7<br/>54", tcc_st),
            Paragraph("<b>27.1</b><br/>27.4<br/>31.5", tcc_st),
            Paragraph("<b>11.40</b><br/><b>11.03</b><br/>12.98", tcbc_st),
            Paragraph("<b>3.77</b><br/>3.52<br/>4.24", tcc_st),
            Paragraph("<b>4.55</b><br/>4.11<br/>5.15", tcc_st),
            Paragraph("<b>1.04</b><br/>1.09<br/>1.39", tcc_st),
            Paragraph("<b>득점 오차 0.37점, 출전시간 오차 0.3분 정밀 적중!</b> Carryover(12.98점) 대비 월등", tc_st),
        ],
        [
            Paragraph("<b>김선형</b><br/>(SK, 290407)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>30</b><br/>45.0<br/>51", tcc_st),
            Paragraph("<b>25.6</b><br/>25.5<br/>30.3", tcc_st),
            Paragraph("<b>9.77</b><br/><b>10.46</b><br/>12.90", tcbc_st),
            Paragraph("<b>2.37</b><br/>2.25<br/>3.20", tcc_st),
            Paragraph("<b>3.40</b><br/>3.92<br/>4.25", tcc_st),
            Paragraph("<b>0.93</b><br/>1.04<br/>1.39", tcc_st),
            Paragraph("<b>에이징 커브 완벽 적중 (오차 0.69점)</b>. 37세 노화 감쇠로 Carryover(12.90점, 오차 3.13점) 압도", tc_st),
        ],
        [
            Paragraph("<b>이정현</b><br/>(소노, 291488)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>49</b><br/>40.0<br/>32", tcc_st),
            Paragraph("<b>33.9</b><br/>33.8<br/>31.2", tcc_st),
            Paragraph("<b>18.55</b><br/><b>17.54</b><br/>16.78", tcbc_st),
            Paragraph("<b>2.57</b><br/>2.90<br/>2.44", tcc_st),
            Paragraph("<b>5.22</b><br/>4.94<br/>4.28", tcc_st),
            Paragraph("<b>2.41</b><br/><b>2.41</b><br/>2.44", tcbc_st),
            Paragraph("<b>3점 성공수 2.41개 100% 일치 (오차 0.00개)</b>, 출전시간 오차 0.1분, 득점 오차 1.01점 적중", tc_st),
        ],
        [
            Paragraph("<b>자밀 워니</b><br/>(SK, 291248)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>50</b><br/>52.0<br/>54", tcc_st),
            Paragraph("<b>33.7</b><br/>31.3<br/>33.2", tcc_st),
            Paragraph("<b>23.16</b><br/>20.87<br/>22.65", tcc_st),
            Paragraph("<b>10.86</b><br/><b>10.57</b><br/>11.94", tcbc_st),
            Paragraph("<b>4.76</b><br/>3.61<br/>4.41", tcc_st),
            Paragraph("<b>1.72</b><br/>0.87<br/>1.41", tcc_st),
            Paragraph("<b>리바운드 오차 0.29개 정밀 적중</b>. 리그 최고 외인의 20점+ 볼륨 안정 유지", tc_st),
        ],
        [
            Paragraph("<b>이선 알바노</b><br/>(DB, 291511)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>54</b><br/>52.4<br/>54", tcc_st),
            Paragraph("<b>34.6</b><br/>32.2<br/>33.5", tcc_st),
            Paragraph("<b>17.63</b><br/>15.41<br/>16.72", tcc_st),
            Paragraph("<b>4.24</b><br/>3.51<br/>3.96", tcc_st),
            Paragraph("<b>6.72</b><br/>5.76<br/>5.83", tcc_st),
            Paragraph("<b>2.28</b><br/>1.69<br/>1.85", tcc_st),
            Paragraph("출전 경기수 54경기 vs 52.4경기 정확 반영, 리그 최고 가드 효율 검증", tc_st),
        ],
        [
            Paragraph("<b>문정현</b><br/>(KT, 291667)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>46</b><br/>46.7<br/>46", tcc_st),
            Paragraph("<b>27.9</b><br/>22.1<br/>26.7", tcc_st),
            Paragraph("<b>7.89</b><br/>6.55<br/>7.72", tcc_st),
            Paragraph("<b>5.48</b><br/>4.20<br/>5.24", tcc_st),
            Paragraph("<b>1.61</b><br/>1.55<br/>1.96", tcc_st),
            Paragraph("<b>0.72</b><br/>0.83<br/>0.93", tcc_st),
            Paragraph("출전 경기수 46경기 vs 46.7경기 일치, 어시스트 오차 0.06개 적중", tc_st),
        ],
        [
            Paragraph("<b>아셈 마레이</b><br/>(LG, 291432)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>52</b><br/>42.5<br/>39", tcc_st),
            Paragraph("<b>29.4</b><br/>24.2<br/>27.0", tcc_st),
            Paragraph("<b>16.37</b><br/>13.07<br/>16.05", tcc_st),
            Paragraph("<b>14.21</b><br/>10.53<br/>13.08", tcc_st),
            Paragraph("<b>5.37</b><br/>2.68<br/>4.49", tcc_st),
            Paragraph("<b>0.08</b><br/>0.08<br/>0.03", tcc_st),
            Paragraph("3점슛 시도/성공 0.08개 정확 일치, 리바운드 리그 1위 앵커 지표 보존", tc_st),
        ],
        [
            Paragraph("<b>하윤기</b><br/>(KT, 291492)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>27</b><br/>43.4<br/>42", tcc_st),
            Paragraph("<b>29.7</b><br/>27.9<br/>24.1", tcc_st),
            Paragraph("<b>8.85</b><br/>13.27<br/>10.24", tcc_st),
            Paragraph("<b>4.70</b><br/>5.95<br/>4.98", tcc_st),
            Paragraph("<b>1.56</b><br/>1.40<br/>1.02", tcc_st),
            Paragraph("<b>0.00</b><br/>0.04<br/>0.00", tcc_st),
            Paragraph("<b>특이 오차 분석</b>: 시즌 중 장기 부상으로 27경기만 출전하며 득점 급감 (부상 비계량 이벤트)", tc_st),
        ],
        [
            Paragraph("<b>허웅</b><br/>(KCC, 290776)", tcb_st),
            Paragraph("<b>실제</b><br/>Marcel<br/>Carry", tc_st),
            Paragraph("<b>45</b><br/>42.4<br/>39", tcc_st),
            Paragraph("<b>30.9</b><br/>26.9<br/>28.5", tcc_st),
            Paragraph("<b>16.42</b><br/>12.35<br/>14.28", tcc_st),
            Paragraph("<b>2.58</b><br/>1.82<br/>1.85", tcc_st),
            Paragraph("<b>3.18</b><br/>3.27<br/>3.95", tcc_st),
            Paragraph("<b>2.80</b><br/>1.95<br/>2.31", tcc_st),
            Paragraph("<b>특이 오차 분석</b>: 팀 주전 부상 결장으로 허웅에게 득점 볼륨 집중 (USG% 급증 이벤트)", tc_st),
        ],
    ]
    st_tab = Table(star_data, colWidths=[66, 32, 38, 38, 54, 44, 44, 38, 168])
    st_tab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 1.8)]))
    story.append(st_tab)
    story.append(PageBreak())

    # Section 3: Architecture & Ingestion Audit
    story.append(Paragraph("3. 데이터 아키텍처, 무결성 감사 및 스키마 명세", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))
    story.append(Paragraph("<b>최근 4개 정규시즌 총 1,080경기, 선수 레코드 25,920건</b>을 완결 적재하였으며, 불변 감사 테이블과 트리거로 원본을 보존합니다.", body_st))

    schema_lines = [
        "-- 1. 사후 정정 이력 감사 전용 불변(Immutable) 테이블",
        "CREATE TABLE IF NOT EXISTS box_score_record_versions (",
        "    version_id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT NOT NULL, team_id TEXT NOT NULL, player_id TEXT NOT NULL,",
        "    record_version INTEGER NOT NULL, source_hash TEXT NOT NULL, raw_payload_path TEXT NOT NULL, supersedes_version INTEGER,",
        "    quality_flags TEXT NOT NULL DEFAULT '', payload_json TEXT NOT NULL, collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "    FOREIGN KEY (game_id) REFERENCES games(game_id), UNIQUE (game_id, player_id, record_version)",
        ");",
        "-- 2. 무단 수정/삭제 원천 차단 SQLite 트리거",
        "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON box_score_record_versions BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END;",
        "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON box_score_record_versions BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END;"
    ]
    s_lines = [[Paragraph(f"<pre>{line}</pre>", code_st)] for line in schema_lines]
    stab = Table(s_lines, colWidths=[522])
    stab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')), ('PADDING', (0,0), (-1,-1), 0.5), ('LEFTPADDING', (0,0), (-1,-1), 4), ('TOPPADDING', (0,0), (-1,0), 2), ('BOTTOMPADDING', (0,-1), (-1,-1), 2)]))
    story.append(stab)
    story.append(Spacer(1, 4))

    story.append(Paragraph("3.2 실데이터 수집 중 감지된 공식 기록 오기입 및 자동 보정 로그 (quality_issues)", h2_st))
    q_data = [
        [Paragraph("시즌", th_st), Paragraph("경기 ID", th_st), Paragraph("품질 코드", th_st), Paragraph("상세 내용 및 정합성 보정 조치", th_st)],
        [Paragraph("2025", tcc_st), Paragraph("S47G01N4", tcc_st), Paragraph("RECORD_DISCREPANCY", tcc_st), Paragraph("팀 60 슛 오기입(calc 65 != score 67) 감지 → 선수 합계(67점) 기반 팀 슈팅 정상 보정", tc_st)],
        [Paragraph("2025", tcc_st), Paragraph("S47G01N6", tcc_st), Paragraph("RECORD_DISCREPANCY", tcc_st), Paragraph("팀 66 슛 오기입(calc 48 != score 50) 감지 → 선수 합계(50점) 기반 팀 슈팅 정상 보정", tc_st)],
        [Paragraph("2025", tcc_st), Paragraph("S47G01N7", tcc_st), Paragraph("RECORD_DISCREPANCY", tcc_st), Paragraph("팀 55 슛 오기입(calc 102 != score 104) 감지 → 선수 합계(104점) 기반 팀 슈팅 정상 보정", tc_st)],
        [Paragraph("2025", tcc_st), Paragraph("S47G01N52", tcc_st), Paragraph("RECORD_DISCREPANCY", tcc_st), Paragraph("데릭 윌리엄스 공식 누락 감지(선수합 45점 != 팀 60점) → 팀 박스스코어 보존 및 품질 이슈 격리", tc_st)],
        [Paragraph("2025", tcc_st), Paragraph("S47G01N153", tcc_st), Paragraph("RECORD_DISCREPANCY", tcc_st), Paragraph("팀 시간 오기입(172.77분) 감지 → 12명 선수 출전시간 합계(200.00분) 확인 후 정상 복원", tc_st)],
    ]
    qtab = Table(q_data, colWidths=[35, 55, 115, 317])
    qtab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 2)]))
    story.append(qtab)
    story.append(Spacer(1, 5))

    # Section 4: Mathematical Engine
    story.append(Paragraph("4. 수학적 예측 엔진 및 KBL 특수 보정 공식", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))
    math_rows = [
        [Paragraph("<b>KBL 선수 성적 예측 3원 독립 분해 및 보정 수식 체계</b>", h3_st)],
        [Paragraph("• <b>100 포제션당 스킬 프로젝션</b>: <code>Rate_100 = (5*Rate_T1 + 4*Rate_T2 + 3*Rate_T3 + 1200*LeagueRate) / (5*Min_T1 + 4*Min_T2 + 3*Min_T3 + 1200)</code>", formula_st)],
        [Paragraph("• <b>분당 생산력 변환</b>: <code>Rate_Min = (Rate_100 * ProjectedTeamPace) / (100 * 40.0)</code> (40분 정규 경기 페이스 연동)", formula_st)],
        [Paragraph("• <b>경기당 득점 예측</b>: <code>PPG = ProjectedMPG * Rate_Min * AgingFactor * TransferFactor</code>", formula_st)],
        [Paragraph("• <b>연속형 나이 곡선 (Aging Curve)</b>: 28세 미만: <code>1.0 + (Age - 28) * 0.004</code> | 28세: <code>1.0</code> | 28세 초과: <code>1.0 + (Age - 28) * (-0.006)</code>", formula_st)],
        [Paragraph("• <b>시즌 총량 예측 (Total Volume)</b>: <code>Projected Total PTS = Projected GP * Projected PPG</code> (경기수와 경기당 생산력 분리로 왜곡 방지)", formula_st)],
    ]
    mtab = Table(math_rows, colWidths=[522])
    mtab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')), ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#2563eb')), ('PADDING', (0,0), (-1,-1), 4)]))
    story.append(mtab)
    story.append(PageBreak())

    # Section 5: Software Architecture & API
    story.append(Paragraph("5. 소프트웨어 패키지 구조, CLI 및 REST API 규격", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))

    code_lines = [
        "cmd/kbl/main.go            # 단일 Go 바이너리 진입점 (migrate, ingest, profiles, quality, project, backtest, serve)",
        "internal/domain/           # 도메인 모델 (BoxScore, Dataset, ProjectionResult, Historical/Projected Advanced)",
        "internal/metrics/          # 0 나눗셈 방어(SafeDiv), TS%, eFG%, USG%, AST/TO, Possessions 계산기",
        "internal/projection/       # MarcelEngine, BacktestRunner, 나이곡선, 페이스보정, 신뢰도 등급 평가기",
        "internal/repository/       # SQLite CGO-Free DDL, 멱등 Ingest, 정합성 보정, 감사 쿼리",
        "internal/http/             # REST API 핸들러 (/health, /api/v1/players/{id}/projection, /api/v1/backtest/summary)"
    ]
    cs_lines = [[Paragraph(f"<pre>{line}</pre>", code_st)] for line in code_lines]
    cstab = Table(cs_lines, colWidths=[522])
    cstab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')), ('PADDING', (0,0), (-1,-1), 0.5), ('LEFTPADDING', (0,0), (-1,-1), 4), ('TOPPADDING', (0,0), (-1,0), 2), ('BOTTOMPADDING', (0,-1), (-1,-1), 2)]))
    story.append(cstab)
    story.append(Spacer(1, 4))

    story.append(Paragraph("5.2 REST API 응답 규격 (이선 알바노 실측 응답 JSON)", h2_st))
    api_lines_raw = [
        "GET /api/v1/players/291511/projection?season=2025 HTTP/1.1",
        "{",
        '  "player_id": "291511", "player_name": "이선 알바노", "team_id": "16", "target_season": 2025,',
        '  "age_at_season": 29, "projected_gp": 52.4, "projected_mpg": 32.16, "projected_ppg": 15.41,',
        '  "projected_rpg": 3.51, "projected_apg": 5.76, "projected_spg": 1.54, "projected_3pm": 1.69,',
        '  "historical_advanced": { "ts_pct": 0.508, "efg_pct": 0.484, "usg_pct": 26.54, "ast_to_to": 2.37, "per_100_pts": 28.04 },',
        '  "projected_advanced":  { "ts_pct": 0.533, "efg_pct": 0.506, "usg_pct": 24.06, "ast_to_to": 2.73, "per_100_pts": 26.63 },',
        '  "metadata": {',
        '    "confidence_grade": "GRADE_A", "status_flags": [], "model_version": "marcel-kbl-v2.0-holdout",',
        '    "interval_method": "unavailable_not_calibrated", "residual_sample_size": 0,',
        '    "limitations": ["INTERVALS_NOT_CALIBRATED", "RETROSPECTIVE_CORRECTED_RECORDS_NOT_VINTAGE_SNAPSHOTS"]',
        '  }',
        "}"
    ]
    api_lines = [[Paragraph(f"<pre>{line}</pre>", code_st)] for line in api_lines_raw]
    apitab = Table(api_lines, colWidths=[522])
    apitab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#0f172a')), ('PADDING', (0,0), (-1,-1), 0.5), ('LEFTPADDING', (0,0), (-1,-1), 4), ('TOPPADDING', (0,0), (-1,0), 2), ('BOTTOMPADDING', (0,-1), (-1,-1), 2)]))
    story.append(apitab)
    story.append(Spacer(1, 5))

    # Section 6: QA & Roadmap
    story.append(Paragraph("6. 품질 보증, 테스트 증적 및 향후 고도화 로드맵", h1_st))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor('#1e3a8a'), spaceAfter=4))

    qa_data = [
        [Paragraph("테스트 스위트", th_st), Paragraph("검증 대상 및 기능", th_st), Paragraph("결과", th_st)],
        [Paragraph("<code>calculator_test.go</code>", tcb_st), Paragraph("0 나눗셈 가드(SafeDiv), eFG%, TS%, USG%, 경기 페이스 계산 무결성", tc_st), Paragraph("<b>PASS</b> (0.00s)", tcbc_st)],
        [Paragraph("<code>marcel_test.go</code>", tcb_st), Paragraph("홀드아웃 누출 차단, 3대 베이스라인 계산, 나이곡선 및 이적 페널티", tc_st), Paragraph("<b>PASS</b> (0.00s)", tcbc_st)],
        [Paragraph("<code>e2e_test.go</code>", tcb_st), Paragraph("데이터 적재 멱등성, 불변 감사 트리거, KBL 오기입 정합성 보정, REST API", tc_st), Paragraph("<b>PASS</b> (1.13s)", tcbc_st)],
    ]
    qatab = Table(qa_data, colWidths=[120, 330, 72])
    qatab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 2.5)]))
    story.append(qatab)
    story.append(Spacer(1, 4))

    roadmap_data = [
        [Paragraph("단계 (Phase)", th_st), Paragraph("목표 범위 및 주요 전달 기능", th_st), Paragraph("상태", th_st)],
        [Paragraph("<b>Phase 1 (완료)</b>", tcb_st), Paragraph("공식 박스스코어 기반 Marcel 예측 엔진, 4개 정규시즌 적재, 불변 감사 트리거, 2025 홀드아웃 실데이터 백테스트 완결", tc_st), Paragraph("<b>완료 (100%)</b>", tcbc_st)],
        [Paragraph("<b>Phase 2 (다음)</b>", tcb_st), Paragraph("PBP 플레이바이플레이 및 5인 라인업 스틴트(`lineup_stints`) 활성화, 온/오프 넷레이팅 및 클러치 시간대 선수 기여도 모델링", tc_st), Paragraph("스키마 준비 완료", tcc_st)],
        [Paragraph("<b>Phase 3 (확장)</b>", tcb_st), Paragraph("슛 위치(x, y) 좌표 기반 공간 슛차트 및 기대 득점(xPTS, PAE), 외부 트래킹 카메라 인프라 독립 파이프라인 연동", tc_st), Paragraph("설계 격리 완료", tcc_st)],
    ]
    rtab = Table(roadmap_data, colWidths=[90, 352, 80])
    rtab.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('PADDING', (0,0), (-1,-1), 2.5)]))
    story.append(rtab)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"ReportLab PDF Generated: {filename}")

if __name__ == '__main__':
    out_pdf = r"c:\Users\user\Desktop\kbl\KBL_Final_Production_Report_and_Specification_v3_0.pdf"
    build_pdf(out_pdf)
    # Also save a copy with another clear filename
    out_pdf_2 = r"c:\Users\user\Desktop\kbl\KBL_Final_Design_and_Backtest_Report.pdf"
    build_pdf(out_pdf_2)
