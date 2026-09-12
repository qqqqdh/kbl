"""Build a Korean reference guide for the project's secondary indicators."""
from pathlib import Path
import hashlib, json
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.pdfgen import canvas
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
PDF=OUT/'KBL_2차지표_수식과_해석_가이드.pdf'
DB=ROOT/'kbl_analytics.db'
pdfmetrics.registerFont(TTFont('KR','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KRB','C:/Windows/Fonts/malgunbd.ttf'))
pdfmetrics.registerFontFamily('KR',normal='KR',bold='KRB',italic='KR',boldItalic='KRB')
W,H=A4;CW=W-96
NAVY=colors.HexColor('#172D43');TEAL=colors.HexColor('#007F87');GRAY=colors.HexColor('#526477');LIGHT=colors.HexColor('#F0F5F8');LINE=colors.HexColor('#D7E0E8');ORANGE=colors.HexColor('#A85B25')
styles={
 'body':ParagraphStyle('body',fontName='KR',fontSize=10.2,leading=16,textColor=NAVY,wordWrap='CJK',spaceAfter=9),
 'small':ParagraphStyle('small',fontName='KR',fontSize=8.7,leading=13.2,textColor=GRAY,wordWrap='CJK',spaceAfter=6),
 'cell':ParagraphStyle('cell',fontName='KR',fontSize=9.1,leading=13.2,textColor=NAVY,wordWrap='CJK'),
 'head':ParagraphStyle('head',fontName='KRB',fontSize=9.0,leading=13.2,textColor=colors.white,wordWrap='CJK'),
 'section':ParagraphStyle('section',fontName='KRB',fontSize=21,leading=29,textColor=NAVY,spaceAfter=17,wordWrap='CJK'),
 'sub':ParagraphStyle('sub',fontName='KRB',fontSize=12,leading=18,textColor=TEAL,spaceBefore=9,spaceAfter=7,wordWrap='CJK'),
 'cover':ParagraphStyle('cover',fontName='KRB',fontSize=30,leading=42,textColor=NAVY,spaceAfter=20,wordWrap='CJK'),
 'formula':ParagraphStyle('formula',fontName='KR',fontSize=10.3,leading=18,textColor=NAVY,wordWrap='CJK'),
}
story=[];titles=[]
def para(t,kind='body'):
    story.append(Paragraph(t,styles[kind]));return story[-1]
def gap(n=6):story.append(Spacer(1,n))
def section(n,title,kicker):
    if story:story.append(PageBreak())
    titles.append(title);para(f'{n:02d}  /  {kicker}','small');para(title,'section')
def sub(t):para(t,'sub')
def rich(t):
    t=escape(t).replace('&lt;br/&gt;','<br/>')
    return t.replace('&lt;b&gt;','<b>').replace('&lt;/b&gt;','</b>')
def table(rows,widths=None):
    rows2=[[Paragraph(rich(str(v).replace('\n','<br/>')),styles['head' if i==0 else 'cell']) for v in row] for i,row in enumerate(rows)]
    t=Table(rows2,colWidths=widths or [CW/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('LINEBELOW',(0,-1),(-1,-1),.5,LINE)]));story.append(t);gap(10)
def note(t):
    t=Table([[Paragraph(rich(t),styles['small'])]],colWidths=[CW]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.5,LINE),('LEFTPADDING',(0,0),(-1,-1),11),('RIGHTPADDING',(0,0),(-1,-1),11),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),8)]));story.append(t);gap(10)
def formula(t):
    t=Table([[Paragraph(escape(t).replace('\n','<br/>'),styles['formula'])]],colWidths=[CW]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F7FAFC')),('BOX',(0,0),(-1,-1),.5,LINE),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),11),('BOTTOMPADDING',(0,0),(-1,-1),10)]));story.append(t);gap(10)

section(1,'KBL 2차 지표\n수식과 해석 가이드'.replace('\n','<br/>'),'INDICATOR REFERENCE GUIDE')
para('현재 개발에서는 운영 예측에서 분리하고,<br/>연구가 충분해진 뒤 도입 여부를 결정한다.','sub')
para('작성 기준일 2026년 9월 12일  |  연구용 정리본 v1.0','small')
para('이 문서는 KBL 프로젝트에서 연구 중인 dUSG%, 40M-Load, RCR, Game Score/40의 수학적 정의와 의미를 설명한다. 공식이 존재한다는 것, 현재 코드에 계산식이 있다는 것, 실제 경기 결과를 잘 설명한다는 것은 서로 다른 주장이다.')
table([['지표','현재 단계','한 문장 설명'],
 ['dUSG%','연구 정의','외국인 선수 공격 이벤트를 분모에서 분리해 국내 선수 간 공격권 분담을 보는 지표'],
 ['40M-Load','검증 전 가설','과거 기준보다 높은 예상 출전 시간이 효율 저하를 일으킨다는 가설을 TS% 감쇠식으로 표현'],
 ['RCR','연구용 진단','생산성·출전 시간 변동성과 예상 역할 변화의 크기를 결합한 안정성 점수'],
 ['Game Score/40','기준 생산성 후보','공개 박스스코어 가중합을 실제 출전 시간으로 정규화한 생산성 지표']], [95,105,CW-200])
note('<b>해석의 원칙</b><br/>이 문서에서 “높다”는 수학식의 방향을 뜻한다. 미래 성적 적중 확률, 부상 확률, 선수 능력 등급, 개인 승리 기여도를 의미하지 않는다.')
para('구조상 Game Score/40은 원자료를 하나의 생산성 값으로 요약하는 후보이고, RCR은 그 생산성 또는 기존 효율·출전 시간의 변동성을 평가하는 상위 진단 후보로 볼 수 있다. 이 “3차 지표” 구조는 연구 아이디어로 유지하되, Game Score 자체의 측정 타당성을 먼저 확인한다.','small')

section(2,'입력 데이터와 공통 기호','COMMON INPUTS')
para('현재 DB의 선수 경기 박스스코어와 팀 경기 박스스코어를 기준으로 한다. 원자료 키는 KBL 응답 필드, DB 필드는 정규화된 내부 필드다.')
table([['기호 / 필드','뜻','주의'],
 ['PTS / points','득점','2×2점 야투 + 3점 야투 + 자유투 성공과 일치 검사'],
 ['FGM, FGA / fgm, fga','야투 성공·시도','FGM은 2점·3점 야투 성공 합계'],
 ['FTM, FTA / ftm, fta','자유투 성공·시도','Game Score에서는 실패 자유투가 음의 항으로 들어감'],
 ['ORB, DRB / orb, drb','공격·수비 리바운드','TRB는 ORB+DRB로 검사'],
 ['AST, STL, BLK, TOV, PF','어시스트·스틸·블록·턴오버·파울','기록 누락 여부와 0의 의미를 구분'],
 ['MIN / minutes_played','실제 출전 시간','playMin + playSec/60. DNP는 경기당 비율 분모에서 제외'],
 ['TeamMin','팀 총출전 시간','연장·원자료 불일치가 있으면 200분 가정과 실제 값을 구분'],
 ['USG events','FGA + 0.44×FTA + TOV','포제션의 직접 관측이 아닌 이벤트 기반 추정량']], [125,210,CW-335])
note('현재 DB는 2020-21~2025-26의 6개 완전 시즌을 포함한다. RCR의 이전 분석은 다른 4시즌 감사 스냅샷을 사용했으므로 숫자 범위를 섞지 않는다. S47G01N52 수원 KT 팀 06의 선수 합계·팀 합계 불일치는 지표 연구에서도 표시하고 임의 보정하지 않는다.')

section(3,'dUSG%: 국내 선수 상대 점유율','dUSG% / DOMESTIC USAGE')
para('dUSG%는 외국인 쿼터 환경에서 국내 선수의 공격권을 해석하려는 지표다. 일반 USG%가 팀 전체 공격 이벤트를 분모로 삼는다면, dUSG%는 국내 선수 공격 이벤트만 분모에 남겨 국내 선수 사이의 상대적 분담을 보려는 목적이다.')
formula('dUSG% = 100 × [(FGA_i + 0.44×FTA_i + TOV_i) × (TeamMin / 5)]\n              / [Minutes_i × (DomesticFGA + 0.44×DomesticFTA + DomesticTOV)]')
table([['구성','내용'],
 ['분자','선수 i의 공격 이벤트율을 출전 시간과 팀 시간으로 보정'],
 ['분모','같은 팀 국내 선수들의 공격 이벤트 합계. 외국인 공격 이벤트는 제외'],
 ['값이 높다는 뜻','국내 선수 공격 이벤트 풀에서 해당 선수의 상대적 점유가 큼'],
 ['값이 말하지 않는 것','효율성, 수비 기여, 승리 기여도, 다음 시즌 역할 증가'],
 ['현재 한계','연장 없는 단일 경기에서 TeamMin/5가 40분으로 고정되는 항등식이 있어 시간 왜곡 보정 지표로는 해석할 수 없음']], [125,CW-125])
sub('대수적 본질과 검증 방향')
para('현재 v3 정의가 인정하듯, dUSG%의 차별점은 시간 분모의 왜곡을 제거하는 데 있지 않고 분모에서 외국인 공격 이벤트를 제외하는 데 있다. 따라서 “국내 선수 간 공격권 분담 지표”라고 부르는 편이 정확하다.')
para('검증은 USG%와의 단순 상관보다, 외국인 공격 비중이 다른 팀에서 dUSG%가 역할 정보를 추가하는지 확인하는 방향이어야 한다. 국내 선수의 실제 출전 시간·시도량·다음 경기 역할과 비교하고, 팀별 표본이 작은 경우 결과를 축소하지 않는다.')
note('dUSG%는 현재 운영 예측 코드의 확정 지표가 아니다. 팀 국내·외국인 분류, 연장 경기, 이적과 경기별 로스터를 정확히 보존해야 하며, “국내 선수의 진짜 사용률”이라는 표현은 검증 전에는 사용하지 않는다.')

section(4,'40M-Load: 한계 피로 탄력성','40M-LOAD / FATIGUE HYPOTHESIS')
para('40M-Load는 KBL의 40분 경기에서 예상 출전 시간이 과거 기준보다 늘어날 때 효율이 떨어질 수 있다는 가설을 표현한다. 이름의 40M은 경기 표준 시간이 아니라, 출전 시간 부담을 해석하는 기준을 뜻한다.')
formula('ΔMPG = max(0, MPG_projected − MPG_base)\nload = β × [max(0, ΔMPG / 10)]² × I(MPG_projected ≥ 30)\nTS%_adjusted = TS%_projected × (1 − load)')
table([['항목','의미'],
 ['ΔMPG','예상 MPG가 과거 기준 MPG보다 늘어난 순증가분. 감소분은 피로 부하로 세지 않음'],
 ['30분 조건','예상 출전 시간이 30분 이상일 때만 감쇠 항을 켬'],
 ['제곱 항','10분 단위 초과 부담이 커질수록 감쇠가 비선형적으로 증가'],
 ['β','KBL 경기 자료에서 추정해야 하는 감쇠 계수. 현재 검증된 값이 아님'],
 ['TS%_projected','감쇠 전 예상 효율. 어떤 예측값을 넣을지 별도 입력 계약 필요']], [125,CW-125])
sub('무엇을 담는가')
para('이 지표는 선수의 능력 자체보다 높은 출전 부담과 효율 저하 사이의 관계를 표현한다. 기존 기준보다 34분을 뛴다는 사실만으로 벌점을 주는 구조를 피하고, 개인의 과거 기준보다 늘어난 예상 시간에만 부하를 부여하려는 설계다.')
sub('검증해야 할 것')
para('현재 Tier 1 자료로 휴식일·연전·예상 출전량과 다음 경기 또는 후반 효율의 관계를 탐색할 수 있다. 4쿼터 TS% 하락을 직접 검증하려면 쿼터별 또는 플레이바이플레이 자료가 필요하다. β는 2025 실패 사례에 맞춰 정하지 않고, 시간 순서가 지켜진 과거 자료에서 추정한 뒤 이후 시즌에서 검증한다.')
note('40M-Load는 현재 운영 예측에 연결되어 있지 않다. β를 임의로 정해 TS%나 PPG를 낮추면 연구 지표가 아니라 검증되지 않은 수동 보정기가 된다.')

section(5,'RCR: 역할 안정성 진단','RCR / ROLE CHANGE ROBUSTNESS')
para('RCR은 과거 생산성·출전 시간의 변동성과, 사전에 만들어 둔 예상 MPG가 과거 기준 MPG에서 얼마나 달라지는지를 하나의 진단 점수로 묶는다. 점수가 높을수록 이 정의 안에서 변동성이 작다.')
formula('w_s = c_s × GP_s,  c_(T−3:T−1) = (3, 4, 5)\na_s = w_s / Σw_s\nMPG_base = Σa_s × MPG_s\nn_eff = 1 / Σa_s²,  df = n_eff − 1\nL_rate,s = log(1 + PTS_per100,s),  L_mpg,s = log(1 + MPG_s)\nv_L = Σa_s(L_s − μ_L)² / (1 − Σa_s²)')
para('개인 분산이 있는 경우 비교 가능한 선수들의 선수 내 분산을 모아 사전 분산을 만든다. 개인 분산의 자유도와 사전 자유도 4를 사용해 다음과 같이 축소한다.')
formula('α_i = df_i / (df_i + 4)\nv_shrunk,i = α_i × v_player,i + (1 − α_i) × v_pool')
formula('S_signed = log[(MPG_projected + 1) / (MPG_base + 1)]\nS = |S_signed|\nH = λ_rate√v_rate,shrunk + λ_mpg√v_mpg,shrunk + λ_shift S\nRCR = exp(−H)')
table([['구성요소','담는 내용','해석상 주의'],
 ['v_rate','100포제션당 득점의 로그 변동성','표본 시즌 수가 최대 3개라 많은 독립 관측으로 볼 수 없음'],
 ['v_mpg','경기당 출전 시간의 로그 변동성','출전량 자체의 불확실성과 역할 변화가 함께 섞일 수 있음'],
 ['S_signed','예상 역할 확대·축소 방향','절댓값 S는 방향을 버리므로 확대·축소를 같은 위험으로 처리'],
 ['H','세 불확실성 항의 가산 크기','λ=1은 검증된 최적값이 아닌 연구 기본값'],
 ['RCR','0~1 범위의 지수 변환 점수','확률, 백분위, 부상 위험률이 아님']], [110,220,CW-330])
sub('상태와 등급')
table([['상태','의미'],['INSUFFICIENT_HISTORY','사용 가능한 개인 시즌이 2개 미만. 점수 없음'],['STALE_HISTORY','직전 시즌 이력이 없음. 점수 없음'],['INSUFFICIENT_POOL','비교 풀 표본 부족. 점수 없음'],['UNCALIBRATED','연속 점수는 있으나 과거 등급 기준 분포가 없음'],['상대 등급','동일 버전의 이전 대상 시즌 2개 이상과 50행 이상 기준 분포가 있을 때만 계산']], [175,CW-175])
note('RCR은 현재 예측값을 수정하지 않는다. 낮은 RCR만으로 과대예측·과소예측 방향을 알 수 없고, 현재 분석에서는 RCR 점수와 PPG·MPG 실제 절대오차의 관계가 약했다. 자동 보정은 독립 검증 후 별도 실험으로 남긴다.')

section(6,'Game Score/40: 종합 박스스코어 생산성','GAME SCORE / PRODUCTIVITY')
para('Game Score는 박스스코어 이벤트를 공개된 고정 가중치로 합산해 한 경기의 생산성을 요약한다. 40분당 값은 실제 출전 시간을 기준으로 표준화한 비율이다. 개인의 코트 영향력 전체를 추정하는 지표는 아니다.')
formula('GmSc = PTS + 0.4×FGM − 0.7×FGA − 0.4×(FTA − FTM)\n     + 0.7×ORB + 0.3×DRB + STL + 0.7×AST + 0.7×BLK\n     − 0.4×PF − TOV\nGmSc/40 = 40 × ΣGmSc / ΣMinutes')
table([['묶음','포함 항목','무엇을 반영하는가'],
 ['득점·슈팅','PTS, FGM, FGA, FTA, FTM','득점과 슈팅 성공·실패의 박스스코어 생산성'],
 ['리바운드','ORB, DRB','공격·수비 리바운드의 가중 기여'],
 ['플레이메이킹','AST, TOV','동료 득점 연결과 공격권 상실'],
 ['수비 이벤트','STL, BLK','기록된 스틸·블록. 위치 선정·스크린 대응 등은 미포함'],
 ['비용 항목','PF','파울을 음의 기여로 처리']], [105,190,CW-295])
sub('현재 계산 기준')
para('경기별 Game Score를 시즌에 합산한 뒤 실제 출전 시간 합계로 나눈다. 경기별 분당 값의 단순 평균을 사용하지 않으므로 짧은 출전 경기의 극단치가 시즌 지수를 과도하게 흔드는 것을 줄인다. 음수 Game Score는 보존하고, 출전 시간이 0이면 40분당 값은 결측으로 둔다.')
para('현재 최신 DB에서 38,877개 선수 경기 행의 12개 입력 필드와 출전 시간을 원자료에 대조했고, 별도 SQL 계산과의 최대 차이는 1.42×10^-14였다. 이 결과는 계산 정합성을 확인한 것이지, KBL에서 Game Score가 최적의 생산성 지표라는 뜻은 아니다.')
sub('무엇을 담지 않는가')
para('동료·상대·라인업 효과가 조정된 개인 승리 기여도, 오프볼 움직임, 수비 위치, 경기 맥락, 팀 전술은 직접 담지 않는다. 같은 가중치가 KBL에서도 최적인지는 별도 연구다. 리그 평균 100으로 재표현해도 120이 평균보다 20% 잘한다는 의미가 자동으로 생기지 않는다.')
note('현재 연구 결과는 Game Score/40의 반복 일관성이 500분 이상 선수·시즌에서 홀짝 분할 rho=0.841이었고, 단순 PTS/40 rho=0.895보다 낮았다. 종합지수 자체가 더 안정적이라고 주장하지 않는다. 다만 전반기 Game Score/40을 추가한 같은 시즌 후반기 생산성 모델은 단순 득점·MPG·USG 모델보다 MAE가 낮아지는 탐색 신호를 보였다.')

section(7,'지표 간 관계와 권장 사용 구조','INTEGRATION / RECOMMENDED USE')
para('연구 아이디어는 다음처럼 계층화할 수 있다. 각 단계의 목적과 검증을 분리하면 어느 지점에서 문제가 생겼는지 추적하기 쉽다.')
table([['층위','후보','핵심 질문'],
 ['원자료','박스스코어·출전 시간·팀 맥락','입력 기록이 정확하고 시점이 보존됐는가?'],
 ['생산성 요약','Game Score/40 또는 단순 PTS/40','여러 이벤트를 합친 값이 단순 득점보다 추가 정보를 주는가?'],
 ['역할·사용 맥락','dUSG%, 40M-Load','외국인 구성·부담·효율 변화의 관계를 설명하는가?'],
 ['신뢰도 진단','RCR 또는 Game Score 변동성','다음 시즌 오차가 큰 대상을 구분하는가?'],
 ['예측 보정','공통 k, 집단별 k, 부분 풀링','진단 신호를 적용했을 때 실제 오차가 줄어드는가?']], [105,190,CW-295])
sub('현재 개발과 연구의 경계')
para('기본 시스템 v2에는 원자료 이력, 정합성 검사, 기본 예측과 기준 모델, 평가 재현성을 포함한다. 네 지표는 연구 출력과 분석 파일로 유지하고 자동 보정·예측 구간·운영 등급에는 연결하지 않는다.')
sub('연구 통과 순서')
para('Game Score 계산 정합성 → 반복 측정·출전량별 안정성 → 단순 지표 대비 추가 정보 → 시간순 다음 시즌 진단 → RCR 후보 비교 → 공통 보정 → 집단별 부분 풀링 순서로 진행한다. 2025-26 자료는 이미 설계에 사용됐으므로 새로운 RCR의 독립 최종 시험으로 재활용하지 않는다.')
note('외부 자료가 사후 정정되는 환경에서는 각 예측 시점의 원자료 버전, 파라미터, 코드, 제외 규칙을 함께 동결해야 한다. 현재 결과는 retrospective corrected snapshot 기반이며, 진짜 Point-in-Time 운영 검증은 앞으로 축적할 자료에서 수행한다.')

section(8,'검증 기준과 현재 판정','VALIDATION STATUS')
table([['지표','계산 정합성','측정·설명 검증','운영 도입'],
 ['dUSG%','공식 수식 정의는 존재','국내 선수 역할에 추가 정보가 있는지 미검증','보류'],
 ['40M-Load','가설식 정의는 존재','β·피로·후속 효율 관계 미검증','보류'],
 ['RCR','참고 구현·입력 거부 테스트 통과','현재 오차 구분 관계 약함','진단 연구로만 유지'],
 ['Game Score/40','입력 대조·시즌 집계 검산 완료','반복 일관성은 양호하나 단순 지표보다 높지 않음','기준 후보로 추가 연구']], [110,135,220,CW-465])
sub('RCR 연구의 후보 비교')
para('목표는 “복잡한 지표를 운영에 넣는 것”이 아니라 단순 기준보다 더 많은 정보를 주는지 확인하는 것이다. 최근 MPG·GP·표본 크기, 기존 RCR, Game Score 변동성 후보를 같은 시간 분리 자료에서 비교한다.')
para('주 결과는 PPG·MPG 또는 생산성 자체의 큰 오차 구분으로 사전 정의한다. 확률을 만들지 않았다면 AUROC·AUPRC보다 순위 상관, 상위 위험군 MAE, 큰 오차 집중도와 하위집단 악화를 먼저 보고한다. 확률 모델을 만든 경우에만 calibration·Brier score를 사용한다.')
sub('부분 풀링과 군집')
para('k=0, 공통 k, 집단별 k+부분 풀링 순으로 비교한다. 군집 입력은 예측 시점 이전에 알 수 있는 정보만 사용하고, 군집 수·표준화·k 선택은 학습 구간에서 결정한다. 같은 평가 결과를 보고 군집과 k를 동시에 맞추지 않는다.')

section(9,'재현 자료와 출처','PROVENANCE')
para('이 문서는 프로젝트의 현재 연구 기록을 설명하기 위한 안내서다. 수치는 가독성을 위해 반올림했고, 정밀 수치와 실행 해시는 아래 자료에서 확인한다.')
table([['자료','역할'],
 ['output/game_score_research/manifest.json','Game Score 공식 매핑, 최신 DB 해시, 38,877행 대조, 계산 검산'],
 ['output/game_score_research/reliability/results.json','6시즌 반복 측정·출전량·역할 민감도·시간순 생산성 비교'],
 ['output/rcr/rcr_diagnostics.json','302명 RCR 참고 구현 상태 분포'],
 ['output/rcr/exploratory_error_check/results.json','RCR 점수와 실제 오차의 110명 탐색 페어'],
 ['output/rcr/exploratory_error_check/robustness_results.json','큰 오차 두 명 제외·단일 제외·점수 분포 민감도'],
 ['output/audit/audit_results.json','원자료 정합성·기본 예측 재현·코호트·미해결 경기'],
 ['internal/metrics/calculator.go','현재 Go 계산기의 Game Score 공식 구현']], [280,CW-280])
sub('외부 공식·방법론')
refs=[('Game Score','https://www.basketball-reference.com/about/glossary.html'),('BPM 2.0 설계','https://www.basketball-reference.com/about/bpm2.html'),('wRC+ 개념','https://library.fangraphs.com/offense/wrc/'),('Spearman 순위상관','https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.spearmanr.html'),('데이터 누수 주의','https://scikit-learn.org/stable/common_pitfalls.html'),('계층적 부분 풀링','https://mc-stan.org/learn-stan/case-studies/pool-binary-trials.html')]
for label,url in refs:para(f'<link href="{url}" color="#007F87">{escape(label)}</link>','small')
para('<b>표현 제한</b><br/>본 가이드는 dUSG%·40M-Load·RCR·Game Score/40의 수식과 연구 상태를 정리한 것이다. 어떤 지표도 현재 운영 예측값을 자동으로 수정하지 않는다.','small')

class NumCanvas(canvas.Canvas):
    def __init__(self,*a,**kw):canvas.Canvas.__init__(self,*a,**kw);self.saved=[]
    def showPage(self):self.saved.append(dict(self.__dict__));self._startPage()
    def save(self):
        total=len(self.saved)
        for state in self.saved:
            self.__dict__.update(state);self.setFillColor(TEAL);self.rect(0,H-10,W,10,fill=1,stroke=0)
            self.setFont('KR',8);self.setFillColor(GRAY);self.drawString(48,H-31,'KBL  |  2차 지표 수식과 해석 가이드');self.drawRightString(W-48,H-31,'2026.09.12  /  RESEARCH v1.0')
            self.setStrokeColor(LINE);self.line(48,42,W-48,42);self.drawString(48,27,'수식·의미·검증 상태를 구분한 지표 안내');self.drawRightString(W-48,27,f'{self._pageNumber:02d} / {total:02d}');canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

doc=SimpleDocTemplate(str(PDF),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=57,bottomMargin=57,title='KBL 2차 지표 수식과 해석 가이드',author='Codex | 사용자 협업 연구')
doc.build(story,canvasmaker=NumCanvas)
print(PDF)
