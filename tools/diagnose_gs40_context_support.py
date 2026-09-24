"""Post-result diagnostics only: no refit, parameter selection, or revised primary result."""
from pathlib import Path
import json
import hashlib
import math
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/gs40_context'


def diagnose(rows, section):
    out=[]
    for f in section['folds']:
        train=[r for r in rows if r['season']<f['season'] and r['actual'] is not None]
        test=[r for r in section['predictions'] if r['season']==f['season']]
        lo=min(r['features']['pace'] for r in train)
        hi=max(r['features']['pace'] for r in train)
        outside=sum(not lo<=r['features']['pace']<=hi for r in test)
        mu=mean(r['features']['pace'] for r in train)
        sd=math.sqrt(mean((r['features']['pace']-mu)**2 for r in train))
        tm=mean(r['features']['pace'] for r in test)
        out.append(dict(season=f['season'],train_seasons=f['train_seasons'],train_n=len(train),
                        test_n=len(test),train_pace_min=lo,train_pace_max=hi,train_pace_mean=mu,
                        train_pace_sd=sd,test_pace_mean=tm,mean_shift_in_train_sd=(tm-mu)/sd,
                        pace_outside_training_range=outside,
                        unseen_kinds=sorted({r['kind'] for r in test}-{r['kind'] for r in train}),
                        delta_mae=f['metrics']['context']['mae']-f['metrics']['exposure']['mae']))
    return out


def main():
    path=OUT/'results.json';result=json.loads(path.read_text(encoding='utf-8'))
    d=dict(status='post-result exploratory diagnostic; frozen primary result unchanged',
           source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
           primary=diagnose(result['rows'],result['primary']),
           no2019=diagnose([r for r in result['rows'] if r['season']!=2019],result['sensitivity']['no2019']))
    (OUT/'support_diagnostic.json').write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')
    lines=['# 사후 진단: 학습 범위와 초기 평가 불안정성','',
           '주 결과를 확인한 뒤 실시한 원인 탐색이다. 모델·계수·대상·주 결론을 변경하지 않았으며 사전 계획된 추가 검정으로 취급하지 않는다.','',
           '## 학습 범위 밖 페이스','',
           '| 평가 | 학습 시즌 수 | 학습 수 | 관측 수 | 학습 페이스 범위 | 평가 평균 | 범위 밖 | 맥락−출전량 MAE |','|---|---:|---:|---:|---|---:|---:|---:|']
    for f in d['primary']:
        lines.append(f"| {f['season']} | {len(f['train_seasons'])} | {f['train_n']} | {f['test_n']} | {f['train_pace_min']:.2f}~{f['train_pace_max']:.2f} | {f['test_pace_mean']:.2f} | {f['pace_outside_training_range']} | {f['delta_mae']:+.3f} |")
    f=d['primary'][0];s=d['no2019'][0]
    lines+=['',
            f"첫 평가 2019는 2018의 {f['train_n']}개 선수·시즌만으로 학습했다. {f['test_n']}개 선정 관측 중 {f['pace_outside_training_range']}개({100*f['pace_outside_training_range']/f['test_n']:.1f}%)가 학습 페이스 최소·최대 범위 밖이다. 학습 평균은 {f['train_pace_mean']:.2f}, 평가 평균은 {f['test_pace_mean']:.2f}로 평균 이동이 학습 표준편차의 {f['mean_shift_in_train_sd']:.2f}배다.",
            '학습에서 확인한 선형 관계를 관측 범위 밖으로 적용한 결과라는 점에서 불안정성의 가능한 원인이다. 이 진단만으로 페이스가 성능 악화를 일으켰다고 입증되지는 않는다. 포지션 효과와 선수 구성, 계수 추정 오차도 섞여 있다.',
            f"미리 정한 2019 학습·평가 제외 민감도에서도 첫 평가가 {s['season']}로 이동하면서 MAE 차이 {s['delta_mae']:+.3f}의 악화가 나타났다. 단축 시즌 한 개만 제거하면 문제가 해결된다는 증거는 아니다.",'',
            '## 처음 등장하는 선수 구분','']
    unseen=[f for f in d['primary'] if f['unseen_kinds']]
    for f in unseen:
        lines.append(f"- {f['season']} 평가의 신규 선수 구분: {', '.join(f['unseen_kinds'])}. 구분 2는 아시아쿼터다. 그전 학습에 이 범주가 없으면 해당 더미의 계수는 0으로 남으며 별도 효과를 학습한 예측이 아니다.")
    lines+=['','## 연구 판단','',
            '주 분석의 추가 가치 조건은 충족하지 못했다. 동시에 7개 시즌 중 5개에서는 개선됐으므로 모든 시즌·모든 맥락 모형이 무가치하다고 결론 내리지 않는다. 현재 자료로 경계·변수를 계속 바꾸어 좋은 결과를 선택하지 않는다.',
            '향후 별도 연구를 설계한다면 최소 학습 시즌과 학습 범위 밖 입력의 처리 규칙을 결과 확인 전에 정하고, 시즌 평균과 팀 간 차이를 구분해야 한다. 새로운 선수 구분에 대한 추정 불가 상태도 출력해야 한다. 이번 결과에서 발견한 2019를 단순히 평가에서 제거해 승격하지 않는다.',
            '이 분석은 관측 페이스의 단순 최소·최대 및 평균 이동 진단이다. 인과효과·변수별 기여 검정이나 독립 홀드아웃 평가가 아니다.']
    (OUT/'GS40_맥락연구_학습범위_사후진단.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(d))


if __name__=='__main__':
    main()
