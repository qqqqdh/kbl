"""Read-only Game Score field audit and season aggregation, research only."""
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import sqlite3

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/game_score_research'; OUT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'kbl_analytics.db'
MAP=[('PTS','points','score',10),('FG','fgm','fgt',4),('FGA','fga','fgtA',-7),
     ('FTA','fta','ftA',-4),('FT','ftm','ft',4),('ORB','orb','offr',7),
     ('DRB','drb','defr',3),('STL','stl','stl',10),('AST','ast','ast',7),
     ('BLK','blk','bs',7),('PF','pf','foul',-4),('TOV','tov','to',-10)]
FORMULA='PTS + 0.4*FG - 0.7*FGA - 0.4*(FTA-FT) + 0.7*ORB + 0.3*DRB + STL + 0.7*AST + 0.7*BLK - 0.4*PF - TOV'
SQL_SCORE='points + 0.4*fgm - 0.7*fga - 0.4*(fta-ftm) + 0.7*orb + 0.3*drb + stl + 0.7*ast + 0.7*blk - 0.4*pf - tov'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda name,obj:(OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
before=sha(DB)
c=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True); c.row_factory=sqlite3.Row
c.execute('BEGIN')
seasons=[dict(r) for r in c.execute('SELECT s.*,count(g.game_id) available_games FROM seasons s LEFT JOIN games g USING(season) GROUP BY s.season ORDER BY s.season')]
issues=[dict(r) for r in c.execute('SELECT * FROM quality_issues ORDER BY season,game_id,code')]
rows=[dict(r) for r in c.execute(f'SELECT *,({SQL_SCORE}) sql_score FROM player_game_box_scores ORDER BY season,game_date,game_id,player_id')]
team_mismatches=[dict(r) for r in c.execute('''SELECT b.game_id,b.team_id,sum(b.points) player_points,t.points team_points,
 sum(b.minutes_played) player_minutes,t.total_minutes team_minutes FROM player_game_box_scores b
 JOIN team_game_box_scores t USING(game_id,team_id) GROUP BY b.game_id,b.team_id
 HAVING sum(b.points)!=t.points OR abs(sum(b.minutes_played)-t.total_minutes)>.1''')]
c.rollback();c.close()
assert before==sha(DB),'Database changed during run; rerun against a stable source.'
assert all(s['complete']==1 and s['available_games']==s['expected_games'] for s in seasons)
assert len({(r['game_id'],r['player_id']) for r in rows})==len(rows)
bad_games={r['game_id'] for r in team_mismatches}
cache={}; raw_manifest={}; games=[]; groups=defaultdict(list); errors=[]
max_sql_diff=0.;missing_pm_active=0
for r in rows:
    path=ROOT/r['raw_payload_path']
    if str(path) not in cache:
        data=path.read_bytes();digest=hashlib.sha256(data).hexdigest()
        assert digest==path.stem, f'Raw object hash mismatch: {path}'
        records=json.loads(data); by_id={str(p['player']['pcode']):p for p in records}
        assert len(by_id)==len(records),f'Duplicate raw player: {path}'
        cache[str(path)]=by_id;raw_manifest[str(path.relative_to(ROOT))]=digest
    p=cache[str(path)][r['player_id']]; rr=p['records']
    assert str(p['player']['tcode'])==r['team_id']
    for _,field,rawfield,_ in MAP:
        assert field in r and r[field] is not None and rawfield in rr
        assert r[field]==rr[rawfield],f'Raw mismatch {r["game_id"]} {r["player_id"]} {field}'
        assert isinstance(r[field],int) and r[field]>=0
    assert abs(r['minutes_played']-(rr['playMin']+rr['playSec']/60))<1e-9
    assert r['points']==2*r['fgm']+r['fg3m']+r['ftm']
    assert r['fgm']<=r['fga'] and r['ftm']<=r['fta'] and r['trb']==r['orb']+r['drb']
    units=sum(weight*r[field] for _,field,_,weight in MAP)
    score=units/10;max_sql_diff=max(max_sql_diff,abs(score-r['sql_score']))
    assert abs(score-r['sql_score'])<1e-9
    minutes=r['minutes_played']
    if minutes==0 and any(r[field] for _,field,_,_ in MAP):
        errors.append({'game_id':r['game_id'],'player_id':r['player_id'],'code':'ZERO_MINUTES_WITH_EVENTS'})
    if minutes>0 and 'PLUS_MINUS_MISSING' in r['quality_flags']:missing_pm_active+=1
    item=dict(game_id=r['game_id'],season=r['season'],game_date=r['game_date'],team_id=r['team_id'],
        player_id=r['player_id'],name=r['player_name'],minutes=minutes,
        game_score=score,game_score_tenths=units,
        game_score_per40=40*score/minutes if minutes>0 else None,
        source_fields={field:r[field] for _,field,_,_ in MAP},source_hash=r['source_hash'],
        raw_payload_path=r['raw_payload_path'],quality_flags=r['quality_flags'],
        team_reconciliation_issue=r['game_id'] in bad_games)
    games.append(item);groups[(r['season'],r['player_id'])].append(item)
assert not errors,errors[:10]

def aggregate(items):
    active=[r for r in items if r['minutes']>0]
    minutes=math.fsum(r['minutes'] for r in active)
    units=sum(r['game_score_tenths'] for r in active)
    totals={field:sum(r['source_fields'][field] for r in active) for _,field,_,_ in MAP}
    assert sum(weight*totals[field] for _,field,_,weight in MAP)==units
    score=units/10
    return dict(gp=len(active),minutes=minutes,game_score_total=score,
        game_score_per_game=score/len(active) if active else None,
        game_score_per40=40*score/minutes if minutes>0 else None,source_totals=totals)

season_rows=[]
for (season,pid),items in sorted(groups.items()):
    row=dict(season=season,player_id=pid,name=items[-1]['name'],
        team_ids=sorted({r['team_id'] for r in items}),**aggregate(items))
    row['status']='OBSERVED_UNVALIDATED' if row['gp']>0 else 'NO_APPEARANCES'
    row['team_reconciliation_issue_games']=sorted({r['game_id'] for r in items if r['team_reconciliation_issue']})
    if row['team_reconciliation_issue_games']:
        row['sensitivity_excluding_entire_flagged_games']=aggregate([r for r in items if not r['team_reconciliation_issue']])
    season_rows.append(row)
summary=[]
for s in seasons:
    gr=[r for r in games if r['season']==s['season']];sr=[r for r in season_rows if r['season']==s['season']]
    summary.append(dict(season=s['season'],season_name=s['name'],games=s['available_games'],
        player_game_rows=len(gr),active_player_game_rows=sum(r['minutes']>0 for r in gr),
        active_players=sum(r['gp']>0 for r in sr),dnp_only_players=sum(r['gp']==0 for r in sr),
        negative_game_scores=sum(r['minutes']>0 and r['game_score']<0 for r in gr),
        league_exposure_weighted_gmsc40=40*sum(r['game_score_total'] for r in sr)/sum(r['minutes'] for r in sr)))
manifest=dict(version='game-score-research-v0.1',generated_at=datetime.now(timezone.utc).isoformat(),
    purpose='Descriptive production baseline only; no RCR tuning, prediction or validation claim.',
    source_database=str(DB),source_database_sha256=before,source_code_sha256=sha(Path(__file__)),
    formula_source='https://www.basketball-reference.com/about/glossary.html',formula=FORMULA,
    existing_implementation='internal/metrics/calculator.go:80',
    field_mapping=[dict(symbol=s,database=f,raw_key=rf,coefficient=w/10) for s,f,rf,w in MAP],
    checks=dict(raw_player_rows_reconciled=len(rows),raw_objects_hash_verified=len(cache),
        independent_sql_max_abs_difference=max_sql_diff,season_total_identity_passed=len(season_rows),
        null_per40_for_zero_minutes=True,negative_scores_preserved=True),
    seasons=summary,unresolved_team_reconciliation=team_mismatches,quality_issues=issues,
    plus_minus_note=dict(active_rows_missing_plus_minus=missing_pm_active,
        meaning='A plus_minus field exists; PLUS_MINUS_MISSING flags distinguish missing values stored as zero. Not used in Game Score.'),
    limitations=['Latest database has six seasons; prior RCR analyses used a different four-complete-season snapshot.',
        'Field/raw reconciliation is scoped to Game Score inputs and minutes; not a full re-audit of all datasets.',
        'No position adjustment, learned coefficients, 100-based normalization, minimum-minute eligibility or RCR integration.',
        'No causal impact claim; unrecorded defense and off-ball play are not captured.',
        'Team mismatch games retained and flagged; full-game-exclusion aggregates are provided as sensitivity only.',
        'Data are retrospectively collected, not verified as-of historical prediction cutoffs.'],
    raw_objects=raw_manifest)
dump('game_scores.json',games);dump('season_scores.json',season_rows);dump('manifest.json',manifest)
lines=['# Game Score 기반 KBL 생산성 연구 — 1단계','',
    '원 공식의 필드 매핑, 원자료 대조, 경기별 계산, 시즌 합산을 완료했다. 지표의 안정성·예측력 검증과 RCR 연결은 아직 수행하지 않았다.','',
    '## 계산과 필드 매핑','',f'공식 출처: [Basketball-Reference]({manifest["formula_source"]})','',f'`{FORMULA}`','',
    '`시즌 40분당 생산성 = 40 × 시즌 Game Score 합계 / 시즌 실제 출전 시간 합계`','',
    '| 공식 기호 | DB 필드 | 원자료 키 | 가중치 |','|---|---|---|---:|']
for s,f,rf,w in MAP:lines.append(f'| {s} | {f} | {rf} | {w/10:+g} |')
lines+=['','FG는 2점슛만이 아니라 2·3점슛을 합친 야투 성공이다. 원자료 fgt/fgtA를 사용하며 fg/fgA는 사용하지 않는다. FT는 자유투 성공이다. 3점슛과 총 리바운드를 따로 더하지 않는다.',
    '분은 playMin + playSec/60으로 대조했다. 연장전도 실제 출전 시간을 분모에 포함한다. 40분 환산은 경기당 예측이 아니다.',
    '경기별 분당 값의 단순 평균은 사용하지 않았다. 음수는 유지하고, 출전 시간이 0이면 비율은 null이다. 이적 선수는 선수 ID와 시즌으로 통합했다.','',
    '## 데이터 범위와 검산','',
    f'최신 DB: {len(seasons)}개 시즌, {sum(s["games"] for s in summary):,}경기, {len(rows):,}개 선수 경기 행. 기존 RCR 결과에 사용한 과거 스냅샷과 다르다.',
    f'Game Score 입력 12개 필드와 출전 시간을 모든 {len(rows):,}행에서 원자료와 대조했고 일치했다. 원자료 객체 {len(cache):,}개의 파일 해시를 확인했다.',
    f'정수 0.1점 단위 계산과 별도 SQL 계산의 최대 차이는 {max_sql_diff:.3g}. 선수 시즌 {len(season_rows):,}건에서 경기 합계와 시즌 합계에 공식을 적용한 결과가 일치했다.','',
    '| 시즌 | 경기 | 출전 선수 경기 행 | 출전 선수 수 | 리그 합계 기준 40분당 생산성 |','|---|---:|---:|---:|---:|']
for s in summary:lines.append(f'| {s["season_name"]} | {s["games"]} | {s["active_player_game_rows"]} | {s["active_players"]} | {s["league_exposure_weighted_gmsc40"]:.3f} |')
lines+=['','S47G01N52의 수원 KT 선수/팀 합계 불일치는 아직 존재한다. 기본 결과에 해당 경기를 유지하고 양 팀 관련 선수에게 표시했으며, 해당 경기 전체를 제외한 시즌 합계도 별도로 저장했다.',
    '현재 데이터에는 plus_minus 필드도 있다. 결측을 0으로 저장한 행은 PLUS_MINUS_MISSING으로 표시된다. Game Score에는 이 필드를 사용하지 않았다.','',
    '## 다음 단계의 연구 기준','',
    '1. 재현성 검산과 지표 타당성은 별개다. 경기 간 변동이 작다는 이유만으로 좋은 지표라고 판단하지 않는다.',
    '2. 반복 경기 묶음의 생산성 추정이 얼마나 일관적인지, 출전량에 따라 불확실성이 어떻게 달라지는지 확인한다. 팀·역할 변화와 단순 경기 잡음은 구분해야 한다.',
    '3. 주 평가 대상은 실험 전에 고정한다. PPG 예측오차와 생산성 자체 예측오차는 다른 목표다. 현재 결과에는 어느 목표에 대한 성능 주장도 없다.',
    '4. 목표 시즌 T의 입력 변화량은 T-2에서 T-1까지의 변화만 사용한다. T-1에서 T로의 실제 변화는 미래 정보다. 변화량 하나를 곧바로 RCR이라고 부르지 않는다.',
    '5. 기존 단순 정보, 기존 RCR, 생산성 기반 후보를 같은 대상에서 비교하며 각 후보의 계산 가능 인원도 함께 보고한다. 2025 시즌은 이미 설계에 사용됐다.',
    '6. 2020~2025로 3시즌 학습창의 2023·2024·2025 과거 평가를 구성할 수 있지만, 파라미터 선택용 내부 구간과 독립 평가에 충분한지는 별도로 검토한다.','',
    '산출물: game_scores.json(경기 단위), season_scores.json(시즌 단위), manifest.json(검산·출처·입력 해시).']
(OUT/'Game_Score_필드매핑_및_산출결과.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in manifest.items() if k not in ['raw_objects','field_mapping','quality_issues','limitations']},ensure_ascii=False,indent=2))
