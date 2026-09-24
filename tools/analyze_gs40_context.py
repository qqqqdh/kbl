"""Frozen exploratory GS/40 context comparison. All database access is read-only."""
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import sqlite3
import numpy as np
import analyze_gs40_model_comparison as regression
import analyze_gs40_components as components

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/research_restart/gs40_context'
DB = ROOT / 'tmp/gs40_extended_snapshot.db'
SOURCE = ROOT / 'output/research_restart/gs40_equal_windows/results.json'
AUDIT = ROOT / 'output/research_restart/gs40_extended/results.json'
MODELS = {'gs': ['H'], 'exposure': ['H', 'mpg', 'log_gp'],
          'context': ['H', 'mpg', 'log_gp', 'foreign', 'asian', 'kind_unknown',
                      'pos_f', 'pos_c', 'pos_unknown', 'pace']}
CONTRASTS = [('context', 'exposure'), ('exposure', 'gs'), ('context', 'gs')]
B = 1000
SEED = 20260915


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2,
                                     allow_nan=False), encoding='utf-8')


def position(value):
    return {'GD': 'G', 'G': 'G', 'FD': 'F', 'F': 'F', 'CT': 'C', 'C': 'C'}.get(value, 'unknown')


def read_rows(source):
    c = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    games = [dict(r) for r in c.execute('''SELECT b.*, i.position, i.player_kind
        FROM player_game_box_scores b LEFT JOIN player_game_info i USING(game_id,player_id)
        WHERE b.season BETWEEN 2018 AND 2025 AND b.minutes_played>0
        ORDER BY b.season,b.game_date,b.game_id,b.player_id''')]
    team_games = [dict(r) for r in c.execute('SELECT * FROM team_game_box_scores WHERE season BETWEEN 2018 AND 2025')]
    c.close()
    sides = defaultdict(list)
    for r in team_games:
        assert r['total_minutes'] > 0
        poss = .96 * (r['fga'] + .44 * r['fta'] - r['orb'] + r['tov'])
        assert poss > 0
        sides[r['game_id']].append(40 * poss / (r['total_minutes'] / 5))
    assert all(len(v) == 2 for v in sides.values())
    pace = {k: sum(v)/2 for k, v in sides.items()}
    by = defaultdict(list)
    for r in games:
        r['gs_tenths'] = (10*r['points'] + 4*r['fgm'] - 7*r['fga'] - 4*(r['fta']-r['ftm'])
                          + 7*r['orb'] + 3*r['drb'] + 10*r['stl'] + 7*r['ast']
                          + 7*r['blk'] - 4*r['pf'] - 10*r['tov'])
        by[r['season'], r['player_id']].append(r)
    prior_audit = json.loads(AUDIT.read_text(encoding='utf-8'))['audit']
    flagged = {r['game_id'] for r in prior_audit['balance_issues'] + prior_audit['zero_time_events']}
    raw_cache, raw_hashes = {}, {}
    result, field_counts, max_error = [], Counter(), 0.0
    for old in source['rows']:
        games_i = by[old['season'], old['player_id']]
        windows = [[g for g in games_i if old[w+'_start'] <= g['game_date'] <= old[w+'_end']]
                   for w in ('A', 'B', 'C')]
        past = windows[0] + windows[1]
        assert len(windows[0]) >= 4 and len(windows[1]) >= 4
        assert max(r['game_date'] for r in past) <= old['B_end'] < old['C_start']
        assert not ({g['game_id'] for g in past} & {g['game_id'] for g in windows[2]})
        a = components.aggregate(past)
        future = components.aggregate(windows[2]) if windows[2] else None
        max_error = max(max_error, abs(a['gs'] - old['features']['gs']['H']))
        assert abs(a['gs'] - old['features']['gs']['H']) < 1e-10
        assert (future is None) == (old['C_minutes'] is None)
        if future:
            assert abs(future['gs'] - old['features']['gs']['C']) < 1e-10
        for g in past:
            p = ROOT / g['raw_payload_path']
            if p not in raw_cache:
                digest = sha(p)
                assert digest == p.stem
                raw_hashes[str(p.relative_to(ROOT))] = digest
                entries = json.loads(p.read_text(encoding='utf-8'))
                raw_cache[p] = {str(v['player']['pcode']): v['player'] for v in entries}
                assert len(raw_cache[p]) == len(entries)
            raw = raw_cache[p][g['player_id']]
            assert raw.get('playerFlag') == g['player_kind']
            assert raw.get('pos') == g['position']
            field_counts[g['player_kind']] += 1
        kinds = {g['player_kind'] for g in past}
        kind = next(iter(kinds)) if len(kinds) == 1 and next(iter(kinds)) in ('0', '1', '2') else 'unknown'
        pw = defaultdict(float)
        for g in past:
            pw[position(g['position'])] += g['minutes_played']
        ordered = sorted(pw, key=lambda k: (-pw[k], k))
        pos = ordered[0] if len(ordered) == 1 or pw[ordered[0]] > pw[ordered[1]] + 1e-10 else 'unknown'
        # Any missing position remains explicit; do not infer it from future profiles.
        if 'unknown' in pw:
            pos = 'unknown'
        features = dict(H=a['gs'], mpg=a['mpg'], log_gp=math.log1p(a['gp']),
                        foreign=float(kind == '1'), asian=float(kind == '2'), kind_unknown=float(kind == 'unknown'),
                        pos_f=float(pos == 'F'), pos_c=float(pos == 'C'), pos_unknown=float(pos == 'unknown'),
                        pace=math.fsum(pace[g['game_id']]*g['minutes_played'] for g in past)/a['minutes'])
        assert all(math.isfinite(v) for v in features.values())
        row = dict(season=old['season'], player_id=old['player_id'], cutoff=old['B_end'],
                   future_end=old['C_end'], kind=kind, position=pos,
                   role='<15' if a['mpg'] < 15 else '15-25' if a['mpg'] < 25 else '25+',
                   gs_band='<5' if a['gs'] < 5 else '5-10' if a['gs'] < 10 else '10-15' if a['gs'] < 15 else '15-20' if a['gs'] < 20 else '20+',
                   features=features, components=a['group_rates'], observed_minutes=a['minutes'],
                   observed_gp=a['gp'], actual=None if future is None else future['gs'],
                   future_minutes=None if future is None else future['minutes'],
                   team_ids=sorted({g['team_id'] for g in past}),
                   past_game_ids=[g['game_id'] for g in past],
                   future_game_ids=[g['game_id'] for g in windows[2]],
                   flagged_contact=any(g['game_id'] in flagged for win in windows for g in win))
        result.append(row)
    assert len({(r['season'], r['player_id']) for r in result}) == len(result)
    return result, dict(raw_metadata_rows=sum(field_counts.values()), kind_row_counts=dict(field_counts),
                        raw_metadata_objects=len(raw_hashes), raw_metadata_hashes=raw_hashes,
                        metadata_mismatches=0, flagged_games=sorted(flagged), max_GS_reproduction_error=max_error,
                        unknown_kind_rows=sum(r['kind']=='unknown' for r in result),
                        unknown_position_rows=sum(r['position']=='unknown' for r in result),
                        multiple_team_rows=sum(len(r['team_ids'])>1 for r in result))


def metrics(records):
    known = [r for r in records if r['actual'] is not None]
    if not known:
        return None
    return {m: regression.metrics(np.array([r['actual'] for r in known]),
                                  np.array([r['predictions'][m] for r in known])) for m in MODELS}


def evaluate(rows):
    folds, records, cache = [], [], []
    for season in range(2019, 2026):
        train = [r for r in rows if r['season'] < season and r['actual'] is not None]
        test = [r for r in rows if r['season'] == season]
        if len(train) < 20 or not test:
            continue
        assert max(r['season'] for r in train) < season
        y = np.array([r['actual'] for r in train])
        predictions, fits, arrays = {}, {}, {}
        for model, names in MODELS.items():
            x = np.array([[r['features'][k] for k in names] for r in train])
            z = np.array([[r['features'][k] for k in names] for r in test])
            predictions[model], fits[model] = regression.fit(x, y, z)
            arrays[model] = (x, z)
        rec = [dict(**r, predictions={m: float(predictions[m][i]) for m in MODELS}) for i, r in enumerate(test)]
        records.extend(rec)
        folds.append(dict(season=season, train_seasons=sorted({r['season'] for r in train}),
                          train_n=len(train), test_n=len(test), paired=sum(r['actual'] is not None for r in test),
                          metrics=metrics(rec), fits=fits))
        cache.append(dict(train=train, test=test, y=y, arrays=arrays))
    return dict(folds=folds, predictions=records, pooled=metrics(records)), cache


def group_keys(row):
    return ['all', 'kind:'+row['kind'], 'role:'+row['role'], 'position:'+row['position']]


def summarize(records):
    grouped = defaultdict(list)
    for r in records:
        for key in group_keys(r):
            grouped[key].append(r)
    output = {}
    for key, rr in grouped.items():
        known = [r for r in rr if r['actual'] is not None]
        output[key] = dict(eligible=len(rr), paired=len(known), absent=len(rr)-len(known),
                           unique_players=len({r['player_id'] for r in rr}),
                           evaluated_unique_players=len({r['player_id'] for r in known}),
                           small_sample=len(known)<20 or len({r['player_id'] for r in known})<10,
                           mean_H=float(np.mean([r['features']['H'] for r in rr])),
                           mean_pace=float(np.mean([r['features']['pace'] for r in rr])),
                           components={k:float(np.mean([r['components'][k] for r in rr])) for k in components.LABELS},
                           metrics=metrics(rr))
    return output


def bootstrap(rows, cache):
    ids = sorted({r['player_id'] for r in rows})
    index = {p:i for i,p in enumerate(ids)}
    counts = np.random.default_rng(SEED).multinomial(len(ids), np.ones(len(ids))/len(ids), size=B)
    keys = sorted({k for fold in cache for r in fold['test'] for k in group_keys(r)})
    sums = {k:{m:np.zeros(B) for m in MODELS} for k in keys}
    den = {k:np.zeros(B) for k in keys}
    for fold in cache:
        wt = counts[:,[index[r['player_id']] for r in fold['train']]]
        we = counts[:,[index[r['player_id']] for r in fold['test']]]
        known = np.array([r['actual'] is not None for r in fold['test']])
        actual = np.array([r['actual'] if r['actual'] is not None else 0 for r in fold['test']])
        masks = {k:known & np.array([k in group_keys(r) for r in fold['test']]) for k in keys}
        for k, mask in masks.items():
            den[k] += we[:,mask].sum(axis=1)
        for b in range(B):
            assert wt[b].sum() > 0
            for model, (x,z) in fold['arrays'].items():
                pred,_ = regression.fit(x, fold['y'], z, wt[b])
                err = we[b]*abs(pred-actual)
                for k, mask in masks.items():
                    sums[k][model][b] += err[mask].sum()
        print('bootstrap season',fold['test'][0]['season'],'complete',flush=True)
    output = {}
    for key in keys:
        valid = den[key] > 0
        output[key] = {}
        for a,b in CONTRASTS:
            v = (sums[key][a][valid]-sums[key][b][valid])/den[key][valid]
            output[key][a+'_minus_'+b] = dict(valid_draws=len(v), ci95=np.quantile(v,[.025,.975]).tolist() if len(v) else None)
    return dict(draws=B, seed=SEED, unit='player shared across all train/test seasons with regression refit', groups=output)


def matched_bands(records):
    out = []
    for band in ['<5','5-10','10-15','15-20','20+']:
        for kind in ['0','1','2','unknown']:
            rr = [r for r in records if r['gs_band']==band and r['kind']==kind]
            if not rr:
                continue
            out.append(dict(band=band, kind=kind, n=len(rr), unique_players=len({r['player_id'] for r in rr}),
                            small_sample=len(rr)<20 or len({r['player_id'] for r in rr})<10,
                            mean_H=float(np.mean([r['features']['H'] for r in rr])),
                            components={k:float(np.mean([r['components'][k] for r in rr])) for k in components.LABELS}))
    return out


def report(result):
    p=result['primary']; stats=p['pooled']; boot=result['bootstrap']['groups']['all']; decision=result['decision']
    label={'gs':'누적 GS','exposure':'GS+출전량','context':'GS+출전량+맥락'}
    kindnames={'0':'국내','1':'외국인','2':'아시아쿼터','unknown':'미확정'}
    lines=['# GS/40 선수 구분·역할·경기 환경 연구','',
           '작성일: 2026-09-15. 이전 결과에 노출된 탐색적 사후 연구. 당시 공개 자료 버전을 복원한 검증은 아니다.','',
           '## 핵심 결과','',
           f"주 비교의 MAE 차이(맥락 추가−출전량 기준)는 {decision['delta_mae']:+.3f}, 상대 개선은 {100*decision['relative_improvement']:.2f}%다. 선수 재표집 95% 구간은 {decision['ci95'][0]:+.3f}~{decision['ci95'][1]:+.3f}다.",
           f"시즌별 개선은 {decision['improved_seasons']}/{len(p['folds'])}개다. 계산 전에 정한 다음 연구 계속 조건은 {'충족' if decision['continue_context_model'] else '미충족'}이다.",
           '조건 충족 여부와 관계없이 지표 가중치·운영 예측·RCR은 변경하지 않았다. 이 결과는 박스스코어 생산성 예측에 관한 것으로 종합 선수 가치나 맥락의 인과효과를 입증하지 않는다.','',
           '## 설계와 분모','',
           'A=개막+1~40일, B=+41~80일, C=+81~120일. 기존 비교를 맞추기 위해 개막일 자체는 제외했다. A·B 각각 4경기 이상 출전한 선수를 B 종료에 선정했다. C 출전 여부·분은 선정 및 특징에 사용하지 않았다. C 미출전자는 예측만 저장하고 GS 오차에서 제외했다.',
           '누적 GS는 A·B 합계/출전분×40. 출전량은 같은 구간 MPG 및 log(1+GP). 맥락은 경기 원자료 선수 구분, 출전분 가중 최빈 포지션, 선수 출전분으로 가중한 경기 페이스 추정치다. 구분이나 포지션 결측은 현재 프로필로 채우지 않았다.',
           '페이스는 양 팀 0.96×(FGA+0.44×FTA−ORB+TOV)를 팀 경기시간으로 40분 환산한 평균이다. 실제 온코트 공격권이 아니며 0.96·0.44가 KBL 최적 계수라는 주장은 하지 않는다. 팀 환경·동료·상대 조정 전체를 완료한 지표가 아니다.',
           '2018부터 과거 시즌만으로 학습해 2019~2025를 순서대로 평가했다. 모든 후보는 같은 선수·시즌, 학습자료만으로 표준화, 벌점 1e-6 선형회귀를 사용한다. 계수는 매번 재학습하며 특징·가중치 탐색은 하지 않았다.','',
           '| 평가 시즌 | 학습 수 | 선정 수 | C 출전 | C 미출전 |','|---|---:|---:|---:|---:|']
    for f in p['folds']:
        lines.append(f"| {f['season']} | {f['train_n']} | {f['test_n']} | {f['paired']} | {f['test_n']-f['paired']} |")
    lines+=['','## 예측 성능','', '| 모델 | 평가 수 | MAE | RMSE | 편향 |','|---|---:|---:|---:|---:|']
    for m,s in stats.items():
        lines.append(f"| {label[m]} | {s['n']} | {s['mae']:.3f} | {s['rmse']:.3f} | {s['bias']:+.3f} |")
    lines+=['','편향은 예측−실제이며 양수는 과대예측이다. 주 집계는 선수·시즌 동일 가중 평균이다.','',
            '| 비교 | MAE 차이 | 95% 구간 |','|---|---:|---|']
    for a,b in CONTRASTS:
        ci=boot[a+'_minus_'+b]['ci95'];d=stats[a]['mae']-stats[b]['mae']
        lines.append(f'| {label[a]} − {label[b]} | {d:+.3f} | {ci[0]:+.3f}~{ci[1]:+.3f} |')
    lines+=['','| 시즌 | 누적 GS | 출전량 추가 | 맥락 추가 | 맥락−출전량 |','|---|---:|---:|---:|---:|']
    for f in p['folds']:
        s=f['metrics'];lines.append(f"| {f['season']} | {s['gs']['mae']:.3f} | {s['exposure']['mae']:.3f} | {s['context']['mae']:.3f} | {s['context']['mae']-s['exposure']['mae']:+.3f} |")
    lines += ['',f"시즌 동일 가중 MAE 차이는 {decision['equal_season_delta']:+.3f}다.",'',
              '## 집단별 진단','', '| 집단 | 선정/평가 | 평가 고유 선수 | C 미출전 % | 출전량 MAE | 맥락 MAE | 기준 편향 | 주의 |','|---|---:|---:|---:|---:|---:|---:|---|']
    for key,g in result['groups'].items():
        if key=='all' or g['metrics'] is None:continue
        name=key.replace('kind:0','국내').replace('kind:1','외국인').replace('kind:2','아시아쿼터').replace('role:','MPG ').replace('position:','포지션 ')
        s=g['metrics'];lines.append(f"| {name} | {g['eligible']}/{g['paired']} | {g['evaluated_unique_players']} | {100*g['absent']/g['eligible']:.1f} | {s['exposure']['mae']:.3f} | {s['context']['mae']:.3f} | {s['exposure']['bias']:+.3f} | {'소표본' if g['small_sample'] else ''} |")
    lines+=['','집단은 관측 시점까지의 정보로 고정했다. 미래 미출전율은 설명용 사후 결과다. 집단마다 선수 구성·GS 수준·미래 출전량이 다르므로 원시 MAE나 편향 차이를 같은 실력의 효과로 해석하지 않는다. 그룹별 재학습 부트스트랩 구간은 results.json에 저장했고 다중비교를 보정하지 않았다.','',
            '## 비슷한 GS 구간에서 기록 구성','',
            '아래는 평가 연도에 선정한 모든 선수(미래 미출전 포함)의 A·B 기록이다. GS 구간을 맞춘 기술 통계이며 정확한 매칭이 아니다. 각 셀 안에서도 평균 GS가 다르다. 20행 미만 또는 고유 선수 10명 미만은 소표본이다. 음수 항목을 포함하므로 기여도를 백분율로 바꾸지 않았다.','',
            '| GS 구간 | 선수 구분 | 행/고유 선수 | 평균 GS | 슈팅 | 리바운드 | AST | STL | BLK | PF | TOV | 주의 |','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
    for r in result['composition_bands']:
        vals=' | '.join(f'{r["components"][k]:.2f}' for k in components.LABELS)
        lines.append(f"| {r['band']} | {kindnames[r['kind']]} | {r['n']}/{r['unique_players']} | {r['mean_H']:.2f} | {vals} | {'소표본' if r['small_sample'] else ''} |")
    lines+=['','## 민감도와 검증','', '| 조건 | 평가 수 | 출전량 MAE | 맥락 MAE | 차이 |','|---|---:|---:|---:|---:|']
    for name,sens in [('주 분석',p),('2019 학습·평가 제외',result['sensitivity']['no2019']),('표시 경기 접촉 선수·시즌 제외',result['sensitivity']['no_flagged_contact'])]:
        s=sens['pooled'];lines.append(f"| {name} | {s['gs']['n']} | {s['exposure']['mae']:.3f} | {s['context']['mae']:.3f} | {s['context']['mae']-s['exposure']['mae']:+.3f} |")
    a=result['audit']
    lines+=['','민감도마다 회귀를 다시 학습했다. 표시 경기 접촉 제외는 A·B·C 중 어느 구간이든 해당 경기에 출전한 선수·시즌 전체를 제외한다. C 접촉은 미래 정보이므로 운영 선정 조건이 아니며, 두 민감도의 구간은 다시 산출하지 않았다.',
            f"A·B의 경기 메타데이터 {a['raw_metadata_rows']:,}행, 원자료 객체 {a['raw_metadata_objects']:,}개를 해시·선수 구분·포지션과 대조했고 불일치는 0건이다. 이는 전체 경기 스탯 재감사가 아니다. 구분 미확정 {a['unknown_kind_rows']}행, 포지션 미확정 {a['unknown_position_rows']}행, 복수 팀 {a['multiple_team_rows']}행이다.",
            '누적 GS와 C 실제 GS를 기존 결과와 대조하고, 동일 712개 평가 예측의 누적 모델 값·MAE를 재현했다. 원자료/기존 결과는 읽기 전용으로 사용하고 해시가 변하지 않았음을 확인했다.',
            '선수 ID 1,000회 복원추출에서 같은 선수의 학습·평가 모든 시즌에 같은 가중치를 적용해 표준화·회귀를 재학습했다. 재학습과 선수 반복은 반영하지만 팀·시즌 공통 충격, 역사적 자료 수정 및 경기별 측정 잡음을 모두 포괄하는 구간은 아니다.','',
            '## 결정과 다음 단계','',
            f"실무 계속 조건: 상대 개선 2% 이상={decision['relative_improvement']>=.02}, 차이 구간 상한 <0={decision['ci95'][1]<0}, 5시즌 이상 개선={decision['improved_seasons']>=5}.",
            'GS 총점과 기록 구성·관측량·선수 구분을 함께 표시하는 설명 도구를 유지한다. 이번 한 번의 분석에서 유리한 하위집단만 골라 별도 계수나 RCR 보정을 만들지 않는다. 새 시즌의 원자료 버전·예측 cutoff·모델·예측값을 실제 시점에 보존해 독립 평가를 준비한다.',
            '신인·미출전 선수의 출전확률, 팀 승리 기여도, 수비/오프볼 가치, 같은 잠재 실력의 효과는 이번 연구에서 검증하지 않았다. 포지션·선수 구분 효과와 페이스 효과를 분리한 모델 선택도 수행하지 않았으므로 한 변수의 효과로 귀속하지 않는다.','',
            '파일: protocol.md / protocol.json(계산 전 계획), results.json(전 예측·계수·재표집·감사), manifest.json(해시), tools/analyze_gs40_context.py(재실행 코드).']
    (OUT/'GS40_선수구분_역할_경기환경_연구.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    tracked=[DB,SOURCE,AUDIT,OUT/'protocol.md',Path(__file__),Path(regression.__file__),Path(components.__file__)]
    hashes={str(p.relative_to(ROOT)):sha(p) for p in tracked}
    protocol=dict(created_at=datetime.now(timezone.utc).isoformat(),input_hashes=hashes,models=MODELS,
                  primary='context_minus_exposure MAE',bootstrap_draws=B,seed=SEED,
                  status='exploratory plan frozen before this analysis; prior outcomes already known')
    path=OUT/'protocol.json'
    if path.exists():
        existing=json.loads(path.read_text(encoding='utf-8'))
        assert existing['input_hashes']==hashes,'Frozen inputs/code changed; create a new version.'
        protocol=existing
    else:save('protocol.json',protocol)
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    rows,audit=read_rows(source)
    primary,cache=evaluate(rows)
    # Reproduce the old common baseline, not just its rounded report number.
    original={(r['season'],r['player_id']):r for r in source['primary']['all']['predictions']}
    delta=[]
    for r in primary['predictions']:
        if r['actual'] is None:continue
        old=original[r['season'],r['player_id']]['targets']['gs']
        delta.append(abs(r['predictions']['gs']-old['predictions']['pooled']))
        assert abs(r['actual']-old['actual'])<1e-10
    assert len(delta)==len(original)==712
    assert max(delta)<1e-9
    assert abs(primary['pooled']['gs']['mae']-source['primary']['all']['pooled']['gs']['pooled']['mae'])<1e-10
    # Predicting other test rows cannot alter a player's prediction/scaling.
    f=cache[0];x,z=f['arrays']['context'];a,_=regression.fit(x,f['y'],z);b,_=regression.fit(x,f['y'],z[:1])
    assert np.allclose(a[:1],b)
    w=np.arange(len(f['y']))%3;idx=np.repeat(np.arange(len(w)),w)
    a,_=regression.fit(x,f['y'],z,w);b,_=regression.fit(x[idx],f['y'][idx],z)
    assert np.allclose(a,b,atol=1e-8)
    boot=bootstrap(rows,cache)
    sensitivity={}
    for name,rr in [('no2019',[r for r in rows if r['season']!=2019]),
                    ('no_flagged_contact',[r for r in rows if not r['flagged_contact']])]:
        sensitivity[name],_=evaluate(rr)
    s=primary['pooled'];d=s['context']['mae']-s['exposure']['mae'];ci=boot['groups']['all']['context_minus_exposure']['ci95']
    fd=[f['metrics']['context']['mae']-f['metrics']['exposure']['mae'] for f in primary['folds']]
    decision=dict(delta_mae=d,relative_improvement=-d/s['exposure']['mae'],ci95=ci,
                  improved_seasons=sum(v<0 for v in fd),equal_season_delta=float(np.mean(fd)),
                  continue_context_model=bool(-d/s['exposure']['mae']>=.02 and ci[1]<0 and sum(v<0 for v in fd)>=5))
    assert all(sha(p)==hashes[str(p.relative_to(ROOT))] for p in tracked)
    result=dict(protocol=protocol,audit=audit,rows=rows,primary=primary,bootstrap=boot,
                groups=summarize(primary['predictions']),composition_bands=matched_bands(primary['predictions']),
                sensitivity=sensitivity,decision=decision,
                checks=dict(baseline_prediction_max_error=max(delta),baseline_n=len(delta),
                            input_hashes_unchanged=True,metadata_raw_match=True,
                            future_features_excluded=True,weighted_fit_replication=True,test_batch_invariance=True))
    save('results.json',result)
    report(result)
    save('manifest.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),
                             artifacts={p.name:sha(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='manifest.json'},
                             checks=result['checks']))
    print(json.dumps(dict(pooled=s,decision=decision,groups=result['groups']),ensure_ascii=True,indent=2))


if __name__=='__main__':
    main()
