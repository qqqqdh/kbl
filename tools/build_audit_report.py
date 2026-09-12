"""Render audit Markdown from computed JSON, with explicitly transcribed PDF claims."""
from pathlib import Path
import json
from datetime import datetime, timezone
import hashlib
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_kbl import holm

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/audit'
def load(name):return json.loads((OUT/name).read_text(encoding='utf-8'))
def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+
                     ['| '+' | '.join(map(str,r))+' |' for r in rows])+'\n'

def main():
    a=load('audit_results.json');raw=load('raw_reconciliation.json');stats=load('statistical_tests.json');clusters=load('team_cluster_sensitivity.json')
    rcr=json.loads((ROOT/'output/rcr/rcr_diagnostics.json').read_text(encoding='utf-8'))
    names={'ppg':'득점 PPG','rpg':'리바운드 RPG','apg':'어시스트 APG','spg':'스틸 SPG','bpg':'블록 BPG','3pm':'3점 성공','mpg':'출전시간 MPG','gp':'출전 경기수 GP','total_pts':'시즌 총득점'}
    metrics=a['recomputed_models']; models=['carryover','mean_3yr','naive_marcel','marcel']
    # PDF values manually transcribed from complete inspected pages, not empirical inputs.
    primary_claims=[('ppg','mae',[2.162,2.155,2.118,2.035]),('ppg','rmse',[3.123,2.956,2.897,2.545]),
        ('mpg','mae',[5.767,5.487,5.393,5.153]),('rpg','mae',[1.047,.900,.886,.861]),
        ('apg','mae',[.590,.605,.588,.590]),('3pm','mae',[.320,.317,.315,.309]),
        ('spg','mae',[.240,.208,.206,.199]),('bpg','mae',[.098,.080,.080,.081]),
        ('gp','mae',[13.103,11.116,11.210,11.206]),('total_pts','mae',[114.336,114.336,112.379,107.927])]
    secondary_claims={'ppg':(2.118,2.035),'rpg':(1.042,1.002),'apg':(.698,.668),'spg':(.298,.282),'mpg':(5.682,5.394)}
    claims=[]
    for key,loss,vals in primary_claims:
        for model,value in zip(models,vals):
            expected=metrics[model]['metrics'][key][loss]
            claims.append({'source':'evaluation_pdf_page1_table2','metric':key,'loss':loss,'model':model,'printed':value,'recomputed':expected,'matches_3_decimal_rounding':abs(value-expected)<.000500001})
    for key,vals in secondary_claims.items():
        for model,value in zip(['naive_marcel','marcel'],vals):
            expected=metrics[model]['metrics'][key]['mae']
            claims.append({'source':'secondary_v2.1_pdf_page3_table5','metric':key,'loss':'mae','model':model,'printed':value,'recomputed':expected,'matches_3_decimal_rounding':abs(value-expected)<.000500001})
    (OUT/'pdf_numeric_claim_checks.json').write_text(json.dumps(claims,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# KBL 원자료 정합성 검사 결과','',
        '검사일: 2026-09-11. 검사 대상: 작업 폴더의 보관 응답, DB 스냅샷, 기존 백테스트 JSON, 현재 Go 코드, 평가보고서 및 2차 지표 v2.1 보고서.',
        '', '**판정: 보관 원자료 → DB 선수 기록 → 기존 백테스트 계산은 재현됨. PDF 일부 수치와 구현 주장에는 불일치가 있으며, 원자료에도 미해결 경기 기록 1건이 남아 있음.**',
        '', '## 1. 검사 범위와 재현 방법', '',
        '원본 DB는 읽기 전용으로 열고 SQLite backup으로 별도 스냅샷을 만들었다. 현재 Go 소스를 다시 빌드해 스냅샷 DB에서 오프라인 백테스트를 실행했다. 기존 예측·지표·통합 테스트가 통과했다. 원본 PDF·DB·기존 예측 파일은 수정하지 않았다.',
        '', '모델 버전은 `marcel-kbl-v2.0-holdout`, 학습 시즌은 2022·2023·2024, 평가 시즌은 2025-2026이다. 비교 허용오차는 1e-9다. 재실행 시각만 달라지고 예측·실제값·집계·학습 데이터 해시·매개변수 해시는 모두 일치했다.',
        '', '공식 서버를 새로 조회한 검사가 아니라, 로컬에 보관된 API 응답과 산출물의 정합성 검사다. 해시 일치는 보관 이후 파일의 내용 일치를 의미하며 공식 경기 기록 자체의 사실성을 독립적으로 보증하지 않는다.',
        '', table(['검사','대상 수','불일치/오류'],[
            ['보관 응답 파일 SHA-256',raw['object_files_checked'],len(raw['object_hash_errors'])],
            ['요청 인덱스 URL·해시·경로',raw['request_indices_checked'],len(raw['request_index_errors'])],
            ['DB가 참조한 응답 파일',raw['database_raw_sources_checked'],len(raw['database_source_hash_errors'])],
            ['원본 선수 응답 ↔ DB 선수 행',raw['player_rows_checked'],len(raw['player_field_mismatches'])],
            ['경기 메타데이터 ↔ 보관 경기 목록',1103,len(raw['match_mismatches'])],
            ['정규화 경기 번들 해시·팀 기록',1103,len(raw['normalized_bundle_errors'])],
            ['DB ↔ 백테스트 실제값',302,len(a['actual_vs_db_errors'])],
            ['DB에서 독립 재계산한 3개 기준선',302,len(a['baselines_vs_db_errors'])],
            ['기존 JSON ↔ 새 Go 실행',302,len(a['rerun_differences_excluding_timestamp'])],
            ['개별 예측 ↔ 집계 성능표·추가 코호트','전 항목',len(a['aggregate_metric_errors'])+len(a['cohort_metric_errors'])]
        ]),
        'SQLite integrity_check=ok, 외래키 위반 0건. 득점 산식·성공/시도 범위·리바운드 합계·음수·0분 출전의 비정상 기록·팀 연결·시즌/날짜 일치에 대한 독립 검사도 오류 0건이었다. 팀-선수 합계는 별도이며 아래 미해결 1경기가 있다.',
        '', '## 2. 시즌과 표본을 분리해야 하는 이유','',
        table(['시즌','수집 경기','기대 경기','수집 완료'],[[s['name'],s['ingested_games'],s['expected_games'],'예' if s['complete'] else '아니오'] for s in a['season_inventory']]),
        '전체 검사 1,103경기·26,472행에는 미완료 2021-2022 시즌 23경기가 포함된다. 본 백테스트는 완전한 2022~2025의 1,080경기만 대상으로 한다.',
        '',table(['집단','선수 수','의미'],[
            ['과거 이력 보유 후보',302,'학습 시즌에 1회 이상 출전'],['주 성능표',146,'과거 이력과 평가 시즌 출전이 모두 있음'],
            ['과거 이력은 있으나 평가 시즌 미출전',156,'경기당 지표에서는 제외; GP·시즌 총득점에는 포함 가능'],
            ['평가 시즌 전체 출전 선수',193,'실제 출전 선수 집합'],['학습 이력이 없는 평가 시즌 출전 선수',47,'주 성능표에서 제외된 콜드스타트 집단']]),
        '47명은 모두 드래프트 신인이라고 단정할 수 없다. 학습 3시즌에 기록이 없는 신규·복귀 선수 등이 포함될 수 있다. 미출전 선수의 PPG는 정의되지 않으므로 실제 PPG=0인 관측처럼 오차에 섞으면 안 된다. JSON에는 0으로 직렬화되어 있지만 평가 코드가 이를 제외한다.',
        '',table(['모델의 평가 지표','복귀 출전 146명','전체 과거 후보 302명'],[
            [names[k],f"{metrics['marcel']['metrics'][k]['mae']:.6f}",f"{a['all_training_models']['marcel']['metrics'][k]['mae']:.6f}"] for k in ['gp','total_pts']]),
        '배스·로슨·코번의 미출전 사례는 주 PPG RMSE 2.545 계산에 들어가지 않는다. 따라서 앞서 문서만 보았을 때 제기된 RMSE 모순 가능성은 원자료의 코호트 정의로 해소된다. 보고서에는 이를 명시해야 한다.',
        '', '## 3. 정확한 성능표와 PDF의 수치 충돌','',
        table(['지표','Carryover','3년 평균','Naive Marcel','본 모델'],[
            [names[key]+' '+loss.upper()]+[f"{metrics[m]['metrics'][key][loss]:.6f}" for m in models] for key,loss,_ in primary_claims]),
        '기존 평가보고서 1쪽 주요 표의 40개 MAE/RMSE 숫자는 모두 소수 셋째 자리 반올림 범위에서 일치한다. 이 표의 정확성은 확인됐지만 모델의 예측 우월성이 입증된 것은 아니다.',
        '',table(['2차 지표 v2.1의 지표','기재 Naive → 실제','기재 본 모델 → 실제'],[
            [names[k],f"{v[0]:.3f} → {metrics['naive_marcel']['metrics'][k]['mae']:.6f}",f"{v[1]:.3f} → {metrics['marcel']['metrics'][k]['mae']:.6f}"] for k,v in secondary_claims.items()]),
        '2차 지표 v2.1 표의 MAE 10개 중 8개가 해당 백테스트와 다르다. PPG 두 숫자만 일치한다. 본 보고서의 정정 수치는 원자료에서 생성했다. PDF 생성 스크립트에는 수치가 문자열로 직접 기재돼 있어 실행 결과를 자동으로 반영하지 않는다.',
        '', '## 4. 선수별 정정표','',
        table(['선수 / ID','실제 GP','실제 MPG','예측 MPG','실제 PPG','예측 PPG','절대 오차'],[
            [p['name']+' / '+p['player_id'],int(p['actual']['gp']),f"{p['actual']['mpg']:.6f}",f"{p['prediction']['mpg']:.6f}",
             f"{p['actual']['ppg']:.6f}",f"{p['prediction']['ppg']:.6f}",f"{abs(p['signed_ppg_error']):.6f}"] for p in a['case_players']]),
        'v2.1에서 에르난데스 예측 MPG 22.4는 실제 백테스트의 20.613793과 다르다. 전성현의 실제 MPG 6.1·예측 MPG 16.5·실제 PPG 2.16도 각각 7.717222·22.874320·2.733333과 다르다. 베테랑 이정현의 예측 MPG 21.7도 24.629584와 다르다.',
        '', '베테랑 이정현의 정확한 PPG 오차는 8.933217534... - 2.777777778... = 6.155439756...이므로 6.16으로 반올림하는 것이 맞다. 앞선 PDF 검토에서 표시된 숫자만 빼서 제기한 6.15 문제는 원자료의 반올림 순서로 해소된다. 다만 v2.1의 예측값 8.92는 원자료와 다르다.',
        '', '## 5. p값·신뢰구간 재계산','',
        '각 선수의 두 모델 예측을 쌍으로 유지해 50,000회 재표집했다. 오차 차이는 본 모델 - 비교 모델로 정의해 음수가 개선이다. 95% 구간은 쌍체 부트스트랩 percentile 구간이다. p값은 모델별 손실을 쌍 내에서 교환하는 sign-flip 검정으로 재계산했다. RMSE 검정은 제곱오차 교환 시 RMSE 차이와 단조 대응하는 평균 제곱오차 차이를 이용했다.',
        '', '주 표는 양측 p값과 비교 모델별 6개 검정의 Holm 보정을 표시한다. 원자료 JSON에는 단측 p값과 12개 전체 검정의 보정값도 저장했다. 기존 PDF에 원래 난수 시드·정확한 검정 구현이 없어 p값을 마지막 자리까지 동일하게 복원했다는 뜻은 아니다. 검정은 선수 간 독립/교환가능성 등 가정에 의존하는 탐색적 분석이다.',
        '',table(['비교 모델','지표','오차 차이','95% CI','양측 p','Holm p (6개)'],[
            [s['comparator'],s['metric'].upper()+' '+s['loss'].upper(),f"{s['difference_model_minus_baseline']:.6f}",
             '['+', '.join(f'{v:.6f}' for v in s['paired_bootstrap_percentile_ci95'])+']',f"{s['sign_flip_two_sided_p']:.5f}",f"{s['holm_p_within_six_tests']:.5f}"] for s in stats]),
        '기존 평가보고서의 PPG p=0.225는 이번 단측 p≈0.221에 가깝고, 양측 p≈0.441과는 다르다. MPG p=0.048 역시 단측 p≈0.049에 가깝다. 따라서 기존 p값을 즉시 허위라고 단정할 근거는 없지만, 단측/양측 표시 누락은 수정해야 한다. 양측 95% CI가 0을 포함하면서 단측 p<0.05인 것은 그 자체로 산술 모순이 아니다.',
        '', '**선수 단위 양측 검정에서는 두 비교 모델 각각의 6개 지표 모두 Holm 보정 후 미통과다. 주평가지표 PPG MAE의 우월성은 확인되지 않았다.**',
        '', '### 팀 공통 충격에 대한 추가 민감도 검사',
        '', '마지막 학습 시즌의 소속 팀 코드를 묶어 50,000회 그룹 부트스트랩과 그룹별 exact sign-flip을 추가했다. 원자료 코드 기준 11개 그룹이며, 고양 캐롯 73 코드의 과거 이력 선수 1명이 별도 그룹으로 남아 있다. 구단 승계 코드 통합과 실제 팀 의존성을 완전히 해결한 검정은 아니므로 보조 민감도 결과다.',
        '',table(['비교 모델','지표','그룹 양측 p','Holm p (6개)'],[
            [s['comparator'],s['metric'].upper()+' '+s['loss'].upper(),f"{s['exact_group_sign_flip_two_sided_p']:.5f}",f"{s['holm_p_within_six_tests']:.5f}"]
            for s in clusters if s['metric']=='ppg']),
        '이 보조 검사에서는 Naive Marcel 대비 PPG RMSE가 Holm 기준을 통과하는 신호가 있다. 이를 숨기거나 모든 검정이 비유의하다고 일반화하면 안 된다. 그러나 주평가지표 PPG MAE는 여전히 미통과하며, 한 시즌의 보조 검정으로 RCR의 성능이나 정식 배포를 승인할 수 없다.',
        '', '## 6. 원자료에 남은 기록 문제','',
        table(['경기','팀','선수 득점 합','팀 득점','선수 시간 합','팀 시간'],[
            [r['game_id'],r['team_id'],r['player_pts'],r['team_pts'],f"{r['player_minutes']:.6f}",f"{r['team_minutes']:.6f}"] for r in a['unresolved_team_player_balance']]),
        'S47G01N52의 팀 06(보관 경기 메타데이터의 수원 KT)은 선수 득점 합계가 45점, 팀 기록은 60점이다. 선수 시간 합도 175.633333분으로 팀 200분보다 작다. 선수 행은 보관 원본 응답과 일치하므로 단순 DB 적재 오류로 보이지 않는다. 누락·오기입의 정확한 원인은 공식 기록 추가 대조가 필요하다. 임의로 선수에게 15점을 배분하거나 시간을 보충하지 않았다.',
        '', '이 경기를 양 팀 모두 평가 집계에서 제외하고 예측값을 고정한 민감도 검사는 다음과 같다. 공식 정정 결과가 아니며 제외 정책에 따라 값이 달라질 수 있다.',
        '',table(['본 모델 지표','전체 경기','해당 경기 제외'],[
            [k.upper()+' '+loss.upper(),f"{metrics['marcel']['metrics'][k][loss]:.6f}",f"{a['anomalous_game_exclusion_sensitivity']['models']['marcel']['metrics'][k][loss]:.6f}"]
            for k,loss in [('ppg','mae'),('ppg','rmse'),('mpg','mae')]]),
        '해당 제외 시 PPG MAE는 약 0.0025점 변한다. 이 특정 제외 방식에서 주 성능 수치의 변화는 작지만, 이것이 미해결 원자료를 정확하다고 인증하는 근거는 아니다.',
        '', '원본 팀 응답과 DB는 5경기의 7개 필드에서 차이가 난다. 수집 코드가 선수 합계로 팀 야투 기록·시간을 정규화한 결과이며, 정규화 후 저장 번들과 DB는 일치한다.',
        '',table(['경기','팀','필드','보관 원본','정규화 DB'],[[r['game_id'],r['team_id'],r['path'].lstrip('/'),r['left'],r['right']] for r in raw['raw_team_vs_normalized_db_differences']]),
        'quality_issues의 7행은 6경기에 걸친 문제 로그다. ‘공식 기록 7건 모두 정정 완료’와 같은 의미가 아니다. 원본 보존, 시스템 내부 정규화, 공식 기관 정정, 미해결 문제를 분리해야 한다.',
        '', '## 7. 문서와 실제 구현의 범위 차이','',
        '- 실제 `player_season_context`는 0행이다. 현재 백테스트에 시점이 기록된 부상·이적·상무 복귀 정보가 들어갔다는 설명은 근거가 없다.',
        '- 기존 Go 엔진에는 보고서의 RCR 계산·1.5배 예측구간 확대가 연결돼 있지 않다. 예측구간은 null이고 메타데이터도 미보정이라고 표시한다.',
        '- 실제 기준선 모델의 회귀 상수는 counting 600, rate 1000이다. 규격서에 적힌 지표별 300/450/500과 다르다. 연령 곡선도 규격서의 구간별 수식과 다른 구현이다.',
        '- 엔진의 포제션 계산에는 0.96 계수가 있고, 외국인 28분 고정 상한은 없다. 규격서의 기술과 해당 백테스트를 생성한 구현을 같은 버전으로 인증하면 안 된다.',
        '- 현재 총득점은 projected_gp × projected_ppg다. 별도 출전 확률 P(GP>0)의 추정과 조건부 GP 분해가 완성됐다는 근거는 없다.',
        '- 학습 데이터가 과거 시즌으로 제한된 것은 코드·검사로 확인되지만, 매개변수가 실제 과거 시점에 확정됐다는 기록은 없다. 기존 JSON의 사전 고정 주장까지 입증한 것은 아니다.',
        '', '## 8. RCR 보완 결과와 다음 판단','',
        '새 설계는 사전 예상 MPG와 과거 기준 MPG만 비교하고, 실제 MPG와 예측 MPG의 차이를 위험 특징으로 넣지 않는다. 분산 0에서 역할 변화가 사라지는 곱셈식 대신 생산성·시간 변동성과 역할 변화 크기의 가산식을 사용한다. 분산 수축의 정보량은 총 분 수가 아니라 유효 관측 시즌 수로 제한한다.',
        '',table(['상태','후보 수'],[[k,v] for k,v in rcr['grade_counts'].items()]),
        '302명 전체 후보 중 156명은 연구용 진단 점수를 계산했으나 등급은 UNCALIBRATED다. 110명은 개인 이력 부족, 36명은 최근 시즌 이력 부재다. 이 156명은 앞의 ‘평가 시즌 미출전 156명’과 별개의 집단이며 숫자가 우연히 같다. 에르난데스는 1개 시즌 이력만 있어 점수를 만들지 않았다.',
        '', 'RCR 설계 기본값은 이번 오류 사례에 맞춰 튜닝하지 않았다. 기존 예측 PPG와 예측구간은 변경하지 않았고, RCR이 예측 오차를 줄였다는 주장을 하지 않는다. 미래 입력·잘못된 분위수·소표본·0분모 등에 대한 참조 구현 테스트가 통과했다.',
        '', '수정 우선순위는 ① 문서 표를 JSON에서 생성 ② 미해결 경기 공식 기록 대조 ③ MPG/등록 확률 입력 개선 ④ 이전 시즌 데이터 확충 및 새 RCR의 독립 검증이다. 현재 2025는 이미 결과를 보고 설계를 수정한 자료이므로 새 RCR의 미사용 최종 시험으로 재활용하지 않는다.',
        '', '## 9. 산출물과 재실행','',
        '- `audit_results.json`: 검사 요약, 정확한 성능표, 선수별 결과, 이상 경기 제외 민감도.',
        '- `raw_reconciliation.json`: 모든 응답 해시 및 선수·팀 기록 대조.',
        '- `backtest_reproduced.json`: 현재 Go 코드로 다시 실행한 백테스트.',
        '- `statistical_tests.json`: 12개 검정의 단측/양측 p, 95% CI, Holm 보정, 난수 시드.',
        '- `team_cluster_sensitivity.json`: 과거 팀 코드 단위 보조 검정.',
        '- `pdf_numeric_claim_checks.json`: 두 PDF 성능표 50개 숫자의 대조.',
        '- `corrected_player_cases.json`: 선수별 정정 수치.',
        '- `input_manifest.json`: 검사 대상 PDF·기존 실행 결과·설정 등의 해시.',
        '- `../rcr/RCR_설계_보완안_v3.md`: 새 입력 계약·수식·검증 절차.',
        '', '작업 폴더에서 `tools/audit_kbl.py`, `tools/rcr_reference.py`, `tools/build_audit_report.py` 순서로 재실행한다. Python과 NumPy가 필요하고, audit_snapshot과 재빌드 백테스트가 먼저 준비되어 있어야 한다. RCR 테스트는 `python -m unittest discover -s tools -p test_rcr_reference.py -v`로 실행한다.',
        '', '## 10. 통계 방법 참고','',
        '[R 공식 Holm 보정 설명](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html). 해당 문서는 다중검정 방법의 근거이며 KBL 모델의 성능을 보증하지 않는다. 예측구간 관련 참고 문헌은 RCR 설계 보완안에 별도로 기재했다.']
    (OUT/'원자료_정합성_검사_결과.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    overview=['# KBL 검사 결과 및 RCR 보완','',
        '[원자료 정합성 검사 결과](audit/원자료_정합성_검사_결과.md)','',
        '[RCR 설계 보완안 v3](rcr/RCR_설계_보완안_v3.md)','',
        '기존 백테스트 수치는 재현됐습니다. 2차 지표 v2.1 보고서의 수치 불일치와 원자료의 미해결 경기 1건은 별도 표시했습니다. RCR은 연구용 진단 구현이며 미래 성능이나 예측구간의 검증 완료를 의미하지 않습니다.']
    (ROOT/'output/검토_결과_안내.md').write_text('\n'.join(overview)+'\n',encoding='utf-8')
    print('Created audit report; PDF numeric mismatches:',sum(not x['matches_3_decimal_rounding'] for x in claims))

if __name__=='__main__':main()
