"""Compile the verified KBL research record into a Korean PDF report."""
from pathlib import Path
import json, hashlib, math
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Flowable
from reportlab.lib.pagesizes import A4

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
TMP=ROOT/'tmp/pdfs/research_progress';TMP.mkdir(parents=True,exist_ok=True)
PDF=OUT/'KBL_2차지표_연구_경과_및_실행계획_2026-09-12.pdf'
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
audit=load('output/audit/audit_results.json')
metrics=load('output/audit/recomputed_metrics.json')['main']
tests=load('output/audit/statistical_tests.json')
rc=load('output/rcr/exploratory_error_check/results.json')
rob=load('output/rcr/exploratory_error_check/robustness_results.json')
gs=load('output/game_score_research/manifest.json')
seasons=load('output/game_score_research/season_scores.json')
cases=load('output/audit/corrected_player_cases.json')
pdfmetrics.registerFont(TTFont('KR','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KRB','C:/Windows/Fonts/malgunbd.ttf'))
pdfmetrics.registerFontFamily('KR',normal='KR',bold='KRB',italic='KR',boldItalic='KRB')
NAVY=colors.HexColor('#172D43');TEAL=colors.HexColor('#007F87');GRAY=colors.HexColor('#526477')
LIGHT=colors.HexColor('#F0F5F8');LINE=colors.HexColor('#D7E0E8');ORANGE=colors.HexColor('#A85B25')
W,H=A4;CW=W-96
styles={
 'body':ParagraphStyle('body',fontName='KR',fontSize=10.3,leading=16.1,textColor=NAVY,wordWrap='CJK',spaceAfter=9),
 'small':ParagraphStyle('small',fontName='KR',fontSize=8.7,leading=13.2,textColor=GRAY,wordWrap='CJK',spaceAfter=6),
 'cell':ParagraphStyle('cell',fontName='KR',fontSize=9.1,leading=13.4,textColor=NAVY,wordWrap='CJK'),
 'headcell':ParagraphStyle('headcell',fontName='KRB',fontSize=9,leading=13.3,textColor=colors.white,wordWrap='CJK'),
 'section':ParagraphStyle('section',fontName='KRB',fontSize=21,leading=29,textColor=NAVY,wordWrap='CJK',spaceAfter=17),
 'sub':ParagraphStyle('sub',fontName='KRB',fontSize=12,leading=18,textColor=TEAL,spaceBefore=9,spaceAfter=7,wordWrap='CJK'),
 'cover':ParagraphStyle('cover',fontName='KRB',fontSize=30,leading=42,textColor=NAVY,spaceAfter=20,wordWrap='CJK'),
}
story=[];section_titles=[]
def para(t,kind='body'):
    p=Paragraph(t,styles[kind]);story.append(p);return p
def gap(h=5):story.append(Spacer(1,h))
def section(n,title,kicker):
    if story:story.append(PageBreak())
    section_titles.append(title)
    para(f'{n:02d}  /  {kicker}','small');para(title,'section')
def sub(t):para(t,'sub')
def table(rows,widths=None):
    cells=[[Paragraph(str(v).replace('\n','<br/>'),styles['headcell' if i==0 else 'cell']) for v in row] for i,row in enumerate(rows)]
    t=Table(cells,colWidths=widths or [CW/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),
      ('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
      ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
      ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),
      ('LINEBELOW',(0,-1),(-1,-1),.6,LINE)]))
    story.append(t);gap(10)
def note(t):
    p=Paragraph(t,styles['small']);t=Table([[p]],colWidths=[CW]);t.setStyle(TableStyle([
      ('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.5,LINE),
      ('LEFTPADDING',(0,0),(-1,-1),11),('RIGHTPADDING',(0,0),(-1,-1),11),
      ('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),8)]));story.append(t);gap(10)

class Scatter(Flowable):
    def __init__(self):Flowable.__init__(self);self.width=CW;self.height=225
    def draw(self):
        c=self.canv
        for j,(key,label,ym) in enumerate([('absolute_ppg_error','PPG 절대오차',8),('absolute_mpg_error','MPG 절대오차',20)]):
            x0=32+j*252;y0=34;pw=207;ph=145
            c.setFont('KRB',9.1);c.setFillColor(NAVY)
            c.drawString(x0,205,label+f"  |  rho={rc['spearman'][key]['score']:+.3f}")
            for k in range(5):
                yy=y0+k*ph/4;c.setStrokeColor(LINE);c.setLineWidth(.4);c.line(x0,yy,x0+pw,yy)
                c.setFillColor(GRAY);c.setFont('KR',8);c.drawRightString(x0-6,yy-2,f'{ym*k/4:g}')
            c.setStrokeColor(GRAY);c.line(x0,y0,x0,y0+ph);c.line(x0,y0,x0+pw,y0)
            for k in range(6):
                v=.1+k*.1;xx=x0+(v-.1)/.5*pw;c.setFillColor(GRAY);c.drawCentredString(xx,y0-14,f'{v:.1f}')
            for r in rc['pairs']:
                xx=x0+(r['score']-.1)/.5*pw;yy=y0+r[key]/ym*ph
                c.setFillColor(TEAL);c.circle(xx,yy,2.1,stroke=0,fill=1)
            c.setFont('KR',8);c.setFillColor(GRAY);c.drawCentredString(x0+pw/2,5,'RCR 점수: 높을수록 안전하다는 설계')

section(1,'KBL 2차 지표 연구\n경과 및 실행 계획'.replace('\n','<br/>'),'RESEARCH PROGRESS REPORT')
para('기본 시스템 개발과 연구를 분리하고,<br/>검증된 사실에서 다음 실험으로 연결한다.','sub')
para('작성 기준일 2026년 9월 12일  |  연구 정리본 v1.0','small')
gap(10)
para('이 보고서는 기존 세 보고서의 검토, 원자료 감사, RCR 참고 구현과 실증 분석, 군집별 보정 논의, Game Score 기반 생산성 연구의 착수 결과를 통합한다. 대화 중 제안과 정정 사항을 반영했으며, 새 실험을 수행한 것처럼 서술하지 않는다.')
table([['영역','현재 판단','다음 행동'],
 ['기본 예측 시스템','v2 범위의 개발을 우선한다. 성능 우월성은 확정되지 않았다.','수집·정합성·재현성과 운영을 완성'],
 ['기존 RCR','오차 위험과의 단조 관계가 약하다. 자동 보정 근거가 부족하다.','구성요소와 단순 기준을 비교'],
 ['Game Score 생산성','필드 매핑·원자료 대조·시즌 집계 완료. 타당성은 미검증이다.','출전량별 측정 일관성 검토'],
 ['dUSG / 40M-Load','독립 연구 후보로 유지한다.','각 지표의 목적에 맞는 실험 설계']], [100,235,CW-335])
note('<b>핵심 결론</b><br/>생산성은 “얼마나 성과를 냈는가”, RCR은 “그 예측을 얼마나 믿을 수 있는가”를 다룬다. 두 축을 구분하고, 진단력이 확인된 뒤 예측 보정 여부를 검토한다.')
para('문서 상태 표기: <b>확인</b>은 보관된 실행 결과·데이터 대조 사실, <b>탐색</b>은 설계에 사용한 자료에서의 분석, <b>제안</b>은 아직 실행하지 않은 연구 계획이다.','small')
para('구성: 데이터·기본 모델(2-3쪽), RCR 설계·검증(4-7쪽), 종합 생산성(8-9쪽), 기타 지표·실행 계획(10-12쪽), 출처(13쪽).','small')

section(2,'두 데이터 범위를 분리한다','DATA & RECONCILIATION')
para('기존 RCR 검증은 과거 감사 스냅샷을 사용했다. Game Score 연구는 이후 확장된 최신 DB를 사용했다. 서로 다른 범위의 숫자를 하나의 실행 결과로 섞지 않는다. [L1, L2, L5]')
table([['구분','기존 감사·RCR 자료','Game Score 최신 자료'],
 ['완전 시즌','2022-23 ~ 2025-26, 4시즌','2020-21 ~ 2025-26, 6시즌'],
 ['경기 수','1,103경기: 완전 시즌 1,080 + 2021-22 일부 23','1,620경기: 시즌당 270'],
 ['선수 경기 행','26,472행, DNP 포함','38,877행, DNP 포함'],
 ['확인 범위','원자료 대조·DB 검사·기본 예측 재현','Game Score 12개 입력 필드·출전 시간 대조'],
 ['RCR 평가','2022~2024 학습, 2025 목표 시즌','새 범위로 RCR 전체 재평가 미실행']], [95,202,CW-297])
sub('기존 감사에서 확인한 내용')
para('보관 원자료 2,561개 객체와 요청 인덱스의 해시, DB raw_sources 2,211행의 해시를 확인했다. 선수 경기 26,472행을 원자료와 대조했고, 저장된 예측은 Go 재실행 결과와 생성 시각을 제외하고 일치했다. 이는 로컬 자료의 재현성 확인이며 공식 서버의 실시간 진위 확인은 아니다. [L1]')
sub('해결되지 않은 원자료 1경기')
para('S47G01N52의 수원 KT(팀 06)는 선수 득점 합계 45점과 팀 60점, 선수 출전 시간 합계 175.633분과 팀 200분이 불일치한다. 최신 Game Score 자료에서도 확인됐다. 누락 기록을 추정해 메우지 않았다.')
para('기존 감사에서 해당 경기 양 팀 기록을 제외하고 예측을 고정했을 때 PPG MAE는 2.0353에서 2.0378, MPG MAE는 5.1533에서 5.1488로 변했다. 전체 평균 변화가 작다는 결과이며, 개별 선수 지표의 정확성까지 보장하지 않는다.')
note('자료는 사후 수집·정정된 과거 스냅샷이다. 목표 시즌 통계를 입력에서 제외한 사실과, 당시 데이터·파라미터가 실제로 동결돼 있었다는 사실은 다르다. “미래 정보 누수 원천 차단”이나 “전향적 예측 검증 완료”로 표현하지 않는다.')

section(3,'기본 모델의 성능과 검증 한계','BASE MODEL / EXISTING AUDIT')
para('목표 시즌 2025-26에 출전한 기존 선수 146명을 경기당 지표 평가에 사용했다. 학습 후보 302명 중 미출전 156명은 경기당 평가에서 제외했고, 목표 시즌 신규 선수 47명도 기존 선수 비교에 포함하지 않았다. [L1]')
rows=[['지표','Naive Marcel','현재 모델','개선율']]
for key,loss,label in [('ppg','mae','PPG MAE'),('ppg','rmse','PPG RMSE'),('mpg','mae','MPG MAE'),('rpg','mae','RPG MAE'),('apg','mae','APG MAE'),('3pm','mae','3PM MAE')]:
    a=metrics['naive_marcel']['metrics'][key][loss];b=metrics['marcel']['metrics'][key][loss]
    rows.append([label,f'{a:.4f}',f'{b:.4f}',f'{100*(a-b)/a:+.2f}%'])
table(rows,[125,125,125,CW-375])
para('개선율은 반올림 전 값으로 계산했다. PPG MAE의 정확한 개선율 표시는 3.91%이며, 요약에 남았던 3.92%는 수정 대상이다. MAE는 평균 절대오차, RMSE는 큰 오차에 더 민감한 지표다.','small')
rows=[['주 비교: Naive 대비','양측 p값','Holm 보정 p값']]
for r in tests:
    if r['comparator']=='naive_marcel':rows.append([r['metric'].upper()+' '+r['loss'].upper(),f"{r['sign_flip_two_sided_p']:.4f}",f"{r['holm_p_within_six_tests']:.4f}"])
table(rows,[245,120,CW-365])
para('신뢰구간은 paired bootstrap 50,000회, p값은 별도의 sign-flip 50,000회로 계산했다. 6개 주 비교는 모두 Holm 보정 후 0.05 기준을 충족하지 않았다. 0.0083은 Holm의 첫 단계 기준이며 모든 검정에 공통인 단일 임계값이 아니다. [L1, E5]','small')
para('추가 팀 코드 집단 민감도 분석에서는 Naive 대비 PPG RMSE의 보정 p값이 0.0176이었다. 다만 마지막 학습 시즌의 팀 코드 11집단이며, 구단 계보가 통합되지 않은 1인 집단도 있다. 보조 신호로 기록하고 주 결론을 대체하지 않는다.','small')

section(4,'RCR 참고 설계: 계산과 해석','RCR / RESEARCH REFERENCE')
para('RCR은 확률이나 검증된 실패 탐지기가 아니다. 현재 참고 구현은 과거 세 완전 시즌의 기록과 별도로 고정된 예상 MPG를 입력받고, 점수·상태만 산출한다. 예측값과 예측 구간은 바꾸지 않는다. [L2]')
sub('계산 구조')
note('시즌 가중치 a_s: 시간 가중치 3·4·5에 시즌 출전 경기 수를 곱해 정규화<br/>n_eff = 1 / sum(a_s²), df = n_eff - 1, n_eff는 최대 3<br/>v_rate: log(1 + 100포제션당 득점)의 시즌 간 가중 분산<br/>v_mpg: log(1 + MPG)의 시즌 간 가중 분산<br/>축소 비중 w = df / (df + 4)<br/>축소 분산 = w × 개인 분산 + (1-w) × 집단 사전 분산<br/>S = log[(예상 MPG + 1) / (과거 가중 MPG + 1)]<br/>H = sqrt(축소 v_rate) + sqrt(축소 v_mpg) + |S|<br/>RCR = exp(-H)')
para('분산은 1-sum(a_s²)로 나눈 가중 표본분산이다. 사전 분산은 본인을 제외한 선수들의 개인 내 분산을 df로 가중한다. 포지션·선수 구분 집단부터 시작해 선수 구분, 리그 순으로 넓히며 최소 20명 조건을 둔다. df 상수 4와 세 항목의 가중치 1은 검증된 최적값이 아닌 연구 기본값이다.','small')
table([['상태','의미','점수'],
 ['INSUFFICIENT_HISTORY','자신의 사용 가능한 시즌이 2개 미만','없음'],
 ['STALE_HISTORY','직전 시즌 이력이 없음','없음'],
 ['INSUFFICIENT_POOL','분산 축소용 집단 표본이 부족함','없음'],
 ['UNCALIBRATED','연속 점수는 있으나 과거 등급 기준이 없음','있음']], [155,285,CW-440])
para('과거 목표 시즌이 2개 이상이고 기준 점수가 50행 이상인 동일 파라미터 자료가 있어야 상대 등급을 계산하도록 설계했다. 이 조건을 충족해도 상대 등급이 미래 오차를 잘 구분한다는 뜻은 아니다. 점수에는 백분율·신뢰확률 해석을 붙이지 않는다.','small')

section(5,'RCR은 현재 오차를 얼마나 구분하는가','RCR / EXPLORATORY RESULT')
table([['상태','전체 후보 302명','실제 출전 기존 선수 146명'],
 ['UNCALIBRATED','156','110'],['INSUFFICIENT_HISTORY','110','27'],['STALE_HISTORY','36','9']], [220,120,CW-340])
para('점수가 있는 156명 중 46명은 대상 시즌 미출전이다. 이들의 경기당 실적을 0으로 넣지 않았다. 따라서 점수와 실제 경기당 오차를 연결한 표본은 <b>110명</b>이다. “미출전 후보 156명”과 “점수 보유자 156명”은 숫자만 같고 서로 다른 집합이다. [L2, L3]')
story.append(Scatter());gap(6)
para('그림 1. 2025-26 시즌의 RCR과 실제 절대오차. 개별 점은 선수이며, 원래 연속 점수를 사용했다. PPG는 경기당 득점, MPG는 경기당 출전 시간이다.','small')
table([['관계','스피어만 rho','해석'],
 ['RCR vs PPG 절대오차',f"{rc['spearman']['absolute_ppg_error']['score']:+.3f}",'기대한 음의 단조 관계가 거의 없음'],
 ['RCR vs MPG 절대오차',f"{rc['spearman']['absolute_mpg_error']['score']:+.3f}",'기대 방향이지만 관계가 약함']], [205,90,CW-295])
note('이는 설계에 이미 사용한 한 시즌의 탐색 분석이다. 독립 검증·인과 검증·유의성 검정을 수행한 결과가 아니다. 약한 단조 관계가 비선형 효과나 모든 하위 집단의 효용 부재를 증명하지는 않는다. 자동 보정으로 넘어갈 근거는 현재 부족하다.')

section(6,'큰 오차와 점수 분포의 민감도','RCR / ROBUSTNESS')
para('산점도를 본 뒤 MPG 절대오차가 가장 큰 두 선수를 제외하는 사후 민감도 분석과, 전체 110명을 한 명씩 제외하는 검사를 수행했다. 자료 오류를 확인한 것이 아니므로 원래 주 표본에서 영구 제외하지 않는다. [L4]')
table([['선수','RCR','MPG 절대오차','실제 GP'],
 *[[r['name'],f"{r['score']:.4f}",f"{r['absolute_mpg_error']:.2f}분",str(r['actual_gp'])] for r in rob['excluded_two']]], [150,95,150,CW-395])
rows=[['오차','전체 110명','두 명 제외 108명','한 명씩 제외한 범위']]
for k,label in [('absolute_ppg_error','PPG'),('absolute_mpg_error','MPG')]:
    v=rob['correlations'][k];rows.append([label,f"{v['full_rho']:+.3f}",f"{v['without_two_largest_mpg_errors_rho']:+.3f}",f"{v['leave_one_out_rho_min']:+.3f} ~ {v['leave_one_out_rho_max']:+.3f}"])
table(rows,[65,110,135,CW-310])
para('두 선수가 MPG의 음의 상관에 일부 기여했지만, 관계 전체를 만든 것은 아니다. 박찬호의 실제 평균은 단 한 경기에서 나온 값이다. 이후에는 실제 관측 경기 수에 따른 불확실성도 따로 검토해야 한다.')
sub('점수 집중과 순위 진단력은 다른 문제')
q=rob['score_distributions']['paired_110']['quantiles']
table([['최솟값','25% 경계','중앙값','75% 경계','최댓값'],[f'{q[k]:.3f}' for k in ['min','p25','p50','p75','max']]])
para('110명 중 93명(84.5%)이 0.35~0.50에 집중하지만 원래 점수는 모두 다르다. 0~1 재척도화와 표준점수화 후에도 스피어만 상관은 같았고, H=-log(RCR)를 쓰면 부호만 반대였다. 숫자 범위를 넓혀도 순위는 개선되지 않는다. [E4]')
para('표본 선택의 영향은 별개다. 전체 점수 보유자 156명의 표준편차는 0.076, 출전 110명은 0.065였다. 미출전 46명의 중앙값은 0.400, 출전자는 0.442였다. 출전 여부 연구의 단서일 수 있지만, 경기당 오차와 같은 목표로 취급할 수 없다.','small')
note('개발에 사용한 자료에서도 관계가 약하다는 사실은 재검토의 이유다. 그러나 그 자료가 독립 검증 자료가 되거나, 지표 무효성의 증거가 자동으로 강해지는 것은 아니다.')

section(7,'연구 논의에서 정리된 판단','DESIGN DECISIONS')
table([['논의된 접근','최종 판단'],
 ['UNCALIBRATED일 때 강하게 보정','채택하지 않음. 등급 기준 부재는 고위험 판정이 아니다.'],
 ['C × (1 + k/RCR)','초기 기본식으로 고정하지 않음. 0 근처에서 급증하고, 평균 쪽 보정의 방향이 맞는지 미검증이다.'],
 ['RCR 입력으로 군집화하면 순환 논리','입력 재사용 자체는 순환 논리가 아니다. 예측 이후 정보와 평가 자료로 군집을 학습하는 것이 문제다.'],
 ['선수군마다 다른 k','검증 후보. 우선 k=0, 공통 k, 집단별 k+부분 풀링 순서로 비교한다.'],
 ['표본 수 가중평균으로 최적 k 결정','설명용 근사 아이디어다. 집단 내·집단 간 불확실성을 반영한 최적 추정이 자동으로 되지는 않는다.'],
 ['실패 사례 5명의 개선으로 검증','사후 선택 사례다. 전체 대상·사전 정의 집단의 결과와 함께 보조 분석으로만 사용한다.']], [180,CW-180])
sub('위험의 크기와 수정 방향을 구분한다')
para('예측이 불안정하다는 정보는 오차가 위로 날지 아래로 날지 알려주지 않는다. 생산성이 평균 이상이라는 부호도 다음 시즌 역할 증가를 뜻하지 않는다. 출전 시간, 단위 기회당 생산성, 출전 여부를 각각 검토해야 한다.')
sub('군집과 부분 풀링의 검증 조건')
para('표준화·결측 처리·군집 수·군집 중심·보정 강도는 학습 구간 안에서 결정한다. 이적·계약·부상 정보는 예측 시점에 알려졌다는 시점 근거가 있어야 한다. 집단 수는 적게 시작하고, 공통 보정 대비 추가 이득이 없으면 복잡도를 늘리지 않는다. [E6, E7]')
para('노이즈가 있는 입력으로 군집화했다고 평가가 자동으로 낙관적이 되는 것은 아니다. 극단적인 집단의 자연스러운 평균 회귀를 보정 효과로 오인하지 않도록, 같은 평가 선수에서 보정 없음과 적용 결과를 비교한다.','small')

section(8,'Game Score 생산성의 정의와 매핑','PRODUCTIVITY / IMPLEMENTATION')
para('현재 단계의 측정 대상은 박스스코어에 기록된 생산성이다. 실제 개인 승리 기여도나 수비·오프볼 움직임 전체를 측정한다고 주장하지 않는다. 원 공식은 기존 코드에도 있으며, 새 계수를 학습하지 않고 기준 지표로 사용했다. [L5, E1]')
note('Game Score = PTS + 0.4×FG - 0.7×FGA - 0.4×(FTA-FT)<br/>+ 0.7×ORB + 0.3×DRB + STL + 0.7×AST + 0.7×BLK - 0.4×PF - TOV<br/><br/>시즌 40분당 생산성 = 40 × 시즌 Game Score 합계 / 시즌 실제 출전 시간 합계')
table([['기호','DB 필드','원자료 키','계수'],
 *[[r['symbol'],r['database'],r['raw_key'],f"{r['coefficient']:+g}"] for r in gs['field_mapping']]], [72,147,170,CW-389])
para('FG는 2점과 3점을 합친 야투 성공이다. fgt/fgtA를 사용하고 2점슛만의 fg/fgA는 사용하지 않는다. 3점슛 성공과 총 리바운드를 별도로 더하지 않는다. 출전 시간은 playMin + playSec/60으로 대조했다.','small')
para('경기별 분당 값의 단순 평균 대신 합계의 비율을 쓴다. 연장전도 실제 출전 시간을 포함한다. 음수는 유지하고 분모가 0이면 비율은 결측이다. 음수가 가능한 지표에는 로그비를 그대로 적용하지 않는다.','small')

section(9,'Game Score 계산에서 확인한 결과','PRODUCTIVITY / VERIFIED OUTPUT')
table([['검사','결과'],
 ['입력값·출전 시간 원자료 대조',f"{gs['checks']['raw_player_rows_reconciled']:,}개 선수 경기 행 일치"],
 ['원자료 파일 해시',f"{gs['checks']['raw_objects_hash_verified']:,}개 확인"],
 ['별도 SQL 계산과 비교','최대 차이 1.42 × 10^-14: 부동소수점 오차 수준'],
 ['시즌 합계 검산',f"{gs['checks']['season_total_identity_passed']:,}개 선수·시즌 조합 일치"],
 ['예측력·RCR 효과 검증','아직 수행하지 않음']], [235,CW-235])
rows=[['시즌','경기','출전 선수','리그 합계 기준 40분당 생산성']]
for r in gs['seasons']:rows.append([r['season_name'],r['games'],r['active_players'],f"{r['league_exposure_weighted_gmsc40']:.3f}"])
table(rows,[120,65,95,CW-280])
para('리그 값은 모든 선수의 Game Score 합계를 출전 시간 합계로 나눈 노출량 가중 값이다. 선수 지수의 단순 평균, 리그 평균 100 지수, 또는 선수의 예측값이 아니다. 이적 선수는 선수 ID와 시즌으로 통합했다. [L5]','small')
sub('생산성과 신뢰도를 함께 보여주는 구조')
para('종합 생산성 지수와 그 안정성을 평가하는 RCR을 두 축으로 두는 아이디어는 유지한다. 다만 종합지수로 압축하면 서로 다른 기록의 변화가 상쇄될 수 있고, 분당 생산성만으로 출전량 변화는 알 수 없다. 생산성·출전량 정보를 함께 보존한다.')
para('리그 평균 100으로 바꾸는 것은 표현 방식이다. 표준점수로 만든 120은 “평균보다 20% 더 잘함”을 뜻하지 않는다. wRC+는 타격 생산성의 맥락 보정 지표이며, 농구의 모든 가치를 자동으로 대신하는 비유는 아니다. [E3]')
note('현재 DB에는 선수별 plus_minus도 있다. 출전 행 중 1,846행은 PLUS_MINUS_MISSING 표시가 있으므로 저장된 0을 실제 ±0으로 해석하면 안 된다. Game Score 계산에는 ±를 사용하지 않았다. 원시 ±와 동료·상대를 조정한 개인 영향력은 구분한다.')

section(10,'다른 2차 지표와 대안의 위치','RESEARCH PORTFOLIO')
table([['후보','확인하려는 가치','현재 연구 방향'],
 ['dUSG%','외국인 선수 사용 비중을 고려했을 때 국내 선수 역할을 더 잘 설명하는가?','USG%와의 순위 차이뿐 아니라 기존 지표·팀 맥락 대비 추가 정보를 평가'],
 ['40M-Load','출전 부담과 이후 성과 사이에 유용한 관계가 있는가?','경기 단위로 휴식일·연전·출전량을 탐색. 4쿼터 효율 가설은 쿼터 자료 확보 후 검증'],
 ['Game Score 기반 RCR','득점만의 변동성보다 종합 생산성 변동성이 위험을 더 잘 구분하는가?','원 지수의 측정 일관성부터 검토하고 기존 RCR과 비교'],
 ['KBL 맞춤 가중치 지수','공개 공식보다 KBL에서 더 유용한가?','기준 지표 검증 후 별도 연구. 같은 경기 마진 회귀를 곧바로 개인 가치로 해석하지 않음']], [105,195,CW-300])
sub('순위 차이가 새 지표의 가치 자체는 아니다')
para('dUSG%와 USG%의 상관이 낮아도 잡음이나 분모 재조정 때문일 수 있고, 높아도 특정 용도에서 의미가 있을 수 있다. 임의로 상관 0.95를 합격·폐기 경계로 정하지 않는다. 포지션 조정은 초기 계수에 넣지 않되, 역할별 해석 차이를 추후 점검한다.')
sub('팀 마진 회귀에는 개인 기여도 식별 문제가 있다')
para('같은 팀 결과를 모든 선수의 정답으로 복제하면 동료·상대 영향이 개인에게 배분될 수 있다. 팀 수준 학습 계수를 개인에게 적용하는 것도 타당성 검증이 필요하다. 같은 경기의 득점 차이를 설명변수로 넣으면 목표와 동일한 정보가 된다. BPM도 박스스코어 외에 역할·포지션·팀 조정을 포함한다. [E2]')
sub('경기 간 변동이 작다고 좋은 지표는 아니다')
para('상수에 가까운 지표는 안정적이어도 유용하지 않을 수 있다. 반복 경기 묶음에서의 일관성, 출전량별 추정 오차, 다른 시즌에서의 예측·설명 가치를 함께 본다. 피로·부상·이적 같은 원인은 시점 근거와 적절한 설계 없이 확정하지 않는다.')

section(11,'다음 연구의 실행 순서와 통과 기준','EXPERIMENT PLAN / PROPOSED')
para('아래는 제안된 다음 작업이며 아직 실행된 결과가 아니다. 기존 2025 시즌 상관을 최대화하는 방식으로 계수·군집·제외 기준을 고르지 않는다.')
table([['단계','작업','다음 단계로 넘어갈 근거'],
 ['1. 산출 기반\n완료','Game Score 매핑, 원자료 대조, 경기·시즌 집계','현재 입력 범위에서 계산·집계 일치 확인'],
 ['2. 측정 연구','경기 묶음 반복 추정, 출전량별 불확실성, 역할 변화 점검','단순 상수·출전량과 구별되는 측정 정보'],
 ['3. 목표 고정','PPG 오차 또는 생산성 예측오차 중 주 목표 선정','대상·손실함수·기간·제외 규칙을 실행 전 문서화'],
 ['4. 후보 비교','단순 정보 / 기존 RCR / 생산성 기반 후보','같은 대상에서의 추가 가치와 계산 가능 범위'],
 ['5. 보정 실험','k=0 / 공통 k / 집단별 k+부분 풀링','독립 평가에서 실용적으로 의미 있는 이득'],
 ['6. 도입 검토','참고 표시 후 자동 보정 여부를 별도로 판단','재현성·성능·하위집단 영향·운영 기준 충족']], [85,207,CW-292])
sub('시간 순서와 평가 대상')
para('최신 6시즌으로 2020~2022→2023, 2021~2023→2024, 2022~2024→2025의 3시즌 학습창을 만들 수 있다. 그러나 창이 존재한다는 것만으로 튜닝과 독립 평가에 충분한 것은 아니다. 2025는 이미 설계에 쓰였고, 검증용 내부 구간 확보도 별도 설계해야 한다.')
para('목표 T를 예측할 때 생산성 변화 입력은 T-2→T-1까지 사용한다. T-1→T의 실제 변화는 결과 정보다. 지표 정규화, 군집 학습, 사전 분포와 등급 기준도 해당 시점 이전 자료로 제한한다. [E6]')
sub('성능 비교의 최소 보고 항목')
para('전체 후보 수, 출전 여부, 계산 가능 수와 공통 평가 표본을 각각 공개한다. 순위상관은 초기 진단으로 두고, 사전에 정한 큰 오차 구분과 단순 정보 대비 추가 가치를 평가한다. 보정은 평균 오차뿐 아니라 큰 오차·방향별 편향·선수군별 악화도 보고한다. 동일 선수·팀 의존성과 다중 비교를 고려한다.')

section(12,'개발 분리와 연구 인수인계','SCOPE & HANDOFF')
para('사용자의 결정은 기본 예측 시스템을 v2 범위로 진행하고, 2차 지표는 완성도가 높아진 뒤 도입하는 것이다. 연구 코드는 출력과 실험을 분리해 유지하며, 본 보고서는 지표를 운영 예측에 연결했다는 의미가 아니다.')
table([['기본 개발에서 유지','별도 연구로 유지'],
 ['수집·원자료 이력·정합성 확인','RCR·dUSG·40M-Load의 타당성'],
 ['기본 예측·기준 모델·평가 재현','종합 생산성의 신뢰도와 KBL 적합성'],
 ['이력 부족·직전 시즌 부재·자료 불일치 안내','위험 등급·동적 보정·예측 구간'],
 ['실행 안정성과 명확한 데이터 범위','군집·부분 풀링·새 가중치 학습']], [CW/2,CW/2])
sub('기존 문서에서 정리해야 할 표현')
para('숀 롱의 한 시즌 학습 이력은 2024-25이며 2022-23이 아니다. peak_age=28은 검토한 코드에서 설정 검증에만 쓰였고 능력 보정은 24~30세 유지 구간이었다. 수정 전 구현을 설명할 때 “28세 정점”으로 단정하지 않는다. [L6]')
para('UNCALIBRATED를 위험 경고로 쓰거나, RCR 보정 미적용 때문에 큰 오차가 발생했다고 서술하지 않는다. “원자료 영향 극소 입증”은 경기 제외 민감도 분석의 범위로 한정한다. Pilot 상태와 통계적 우월성 미확정을 유지한다.')
sub('다음 담당자가 바로 사용할 자료')
para('<b>RCR:</b> 점수·상태, 110명 페어, 전체 단일 제외 결과가 저장돼 있다.<br/><b>Game Score:</b> 38,877행 경기 결과, 1,199건 시즌 결과, 원자료 매핑·해시·검산 기록이 저장돼 있다.<br/><b>미완료:</b> 생산성의 측정 일관성, 목표별 위험 구분, 시간 분리 비교, 보정 실험, 독립 검증.')
note('우선 작업은 Game Score를 또 다른 복잡한 점수로 확장하는 것이 아니라, 반복 관측에서 무엇을 안정적으로 측정하며 단순 정보보다 무엇을 더 알려주는지 확인하는 것이다. 이 결과가 있어야 RCR과 보정 연구의 다음 결정을 내릴 수 있다.')

section(13,'출처와 재현 자료','REFERENCES & PROVENANCE')
para('로컬 경로는 C:/Users/user/Desktop/kbl 기준이다. 이 문서는 보관된 결과를 통합한 보고서이며, 모든 과거 실험을 이번 PDF 작성 시점에 다시 실행한 것은 아니다. 아래 JSON은 전체 정밀 수치와 상세 제한을 담고 있다.','small')
local=[
 ('L1','기존 감사·기본 모델 재현','output/audit/audit_results.json; recomputed_metrics.json; statistical_tests.json; team_cluster_sensitivity.json; execution_manifest.json'),
 ('L2','RCR 연구용 참고 구현','tools/rcr_reference.py; output/rcr/rcr_diagnostics.json'),
 ('L3','RCR 110명 페어·상관','output/rcr/exploratory_error_check/results.json'),
 ('L4','RCR 민감도 분석','output/rcr/exploratory_error_check/robustness_results.json'),
 ('L5','Game Score 산출과 검산','output/game_score_research/manifest.json; game_scores.json; season_scores.json'),
 ('L6','구현·사례 검토','internal/metrics/calculator.go; internal/projection/marcel.go; internal/config/config.go; output/audit/corrected_player_cases.json')]
for code,label,path in local:para(f'<b>[{code}] {label}</b><br/>{escape(path)}','small')
sub('외부 방법론·공식 자료')
refs=[('E1','Basketball-Reference: Game Score 공식','https://www.basketball-reference.com/about/glossary.html'),
 ('E2','Daniel Myers: Box Plus/Minus 2.0 설계','https://www.basketball-reference.com/about/bpm2.html'),
 ('E3','FanGraphs: wRC와 wRC+','https://library.fangraphs.com/offense/wrc/'),
 ('E4','SciPy: Spearman 순위상관','https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.spearmanr.html'),
 ('E5','R: 다중검정 p값 보정','https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html'),
 ('E6','scikit-learn: 데이터 누수와 전처리','https://scikit-learn.org/stable/common_pitfalls.html'),
 ('E7','Stan: 계층적 부분 풀링','https://mc-stan.org/learn-stan/case-studies/pool-binary-trials.html')]
for code,label,url in refs:para(f'<b>[{code}]</b> <link href="{url}" color="#007F87">{label}</link>','small')
gap(5)
para('<b>입력 DB SHA-256</b><br/>기존 감사 스냅샷: 38ee28622cc0a729c82483cc0b1c5e185ce9a417017fdefaf6ebb82b7e1c0821<br/>Game Score 최신 산출: '+gs['source_database_sha256'],'small')
para('보고서에 표시된 값은 가독성을 위해 반올림했다. 비율·검정·상관의 기준은 각 실행 결과 파일의 반올림 전 수치다. 모든 탐색 결과는 독립된 새 시즌 검증과 구분한다.','small')
para('<b>앞선 문서 검토 범위</b><br/>KBL_Final_System_Specification_v3_0.pdf<br/>KBL_Statistical_Projection_System_Evaluation_Report.pdf<br/>KBL_Secondary_Metrics_Technical_Report.pdf 및 앞선 한국어 2차 지표 보고서 개정 논의. 본문에 인용한 검토 사항은 해당 대화 시점의 버전을 기준으로 한다.','small')

class NumberedCanvas(canvas.Canvas):
    def __init__(self,*args,**kwargs):canvas.Canvas.__init__(self,*args,**kwargs);self.saved=[]
    def showPage(self):self.saved.append(dict(self.__dict__));self._startPage()
    def save(self):
        total=len(self.saved)
        for state in self.saved:
            self.__dict__.update(state)
            self.setFillColor(TEAL);self.rect(0,H-10,W,10,fill=1,stroke=0)
            self.setFont('KR',8);self.setFillColor(GRAY)
            self.drawString(48,H-31,'KBL  |  2차 지표 연구 경과 및 실행 계획')
            self.drawRightString(W-48,H-31,'2026.09.12  /  RESEARCH v1.0')
            self.setStrokeColor(LINE);self.line(48,42,W-48,42)
            self.drawString(48,27,'탐색 결과와 검증 사실을 구분한 연구 기록')
            self.drawRightString(W-48,27,f'{self._pageNumber:02d} / {total:02d}')
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

doc=SimpleDocTemplate(str(PDF),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=57,bottomMargin=57,
    title='KBL 2차 지표 연구 경과 및 실행 계획',author='Codex | 사용자 협업 연구',subject='RCR 검증과 Game Score 기반 생산성 연구')
doc.build(story,canvasmaker=NumberedCanvas)
source_paths=['output/audit/audit_results.json','output/audit/recomputed_metrics.json','output/audit/statistical_tests.json',
 'output/rcr/exploratory_error_check/results.json','output/rcr/exploratory_error_check/robustness_results.json','output/game_score_research/manifest.json']
meta={'pdf':str(PDF),'expected_pages':13,'section_titles':section_titles,'source_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in source_paths}}
(TMP/'build_manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
print(str(PDF))
