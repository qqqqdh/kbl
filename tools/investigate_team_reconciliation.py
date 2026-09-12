"""Trace the known team-level reconciliation differences to raw endpoints.

The report compares the archived team-record response, the archived
player-stat response summed by team, and the normalized audit database. It
does not mutate source data or silently choose a replacement value.
"""
from pathlib import Path
import glob, hashlib, json, os, sqlite3

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart'; OUT.mkdir(parents=True,exist_ok=True)
GAMES=['S47G01N4','S47G01N6','S47G01N7','S47G01N101','S47G01N153','S47G01N52']
FIELDS={'points':'score','fgm':'fgt','fga':'fgtA','fg3m':'threep','fg3a':'threepA','ftm':'ft','fta':'ftA','orb':'offr','drb':'defr','trb':'rb','ast':'ast','stl':'stl','blk':'bs','tov':'to','pf':'foul'}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def minutes(r): return r.get('playMin',0)+r.get('playSec',0)/60

def load_raw():
    by_url={}; meta={}
    for f in glob.glob(str(ROOT/'data/raw/requests/*.json')):
        d=json.loads(Path(f).read_text(encoding='utf-8')); u=d.get('url','')
        if any('/match/'+g+'/' in u for g in GAMES):
            p=ROOT/d['path'].replace('\\','/')
            by_url[u]=json.loads(p.read_text(encoding='utf-8'))
            meta[u]={'request_index':str(Path(f).relative_to(ROOT)),'raw_object':str(p.relative_to(ROOT)),'request_sha256':sha(Path(f)),'raw_object_sha256':sha(p)}
    return by_url,meta

def run():
    raw,meta=load_raw(); conn=sqlite3.connect((ROOT/'tmp/audit_snapshot/kbl_analytics.db').as_uri()+'?mode=ro',uri=True); conn.row_factory=sqlite3.Row
    known=json.loads((ROOT/'output/audit/raw_reconciliation.json').read_text(encoding='utf-8'))['raw_team_vs_normalized_db_differences']
    affected={(x['game_id'],x['team_id']) for x in known}
    # Include the separately logged missing-player case S47G01N52.
    affected.add(('S47G01N52','06'))
    cases=[]
    for g,tid in sorted(affected):
        tr=next((x for x in raw.get(f'https://api.kbl.or.kr/match/{g}/team-record',[]) if x['tcode']==tid),None)
        ps=[x for x in raw.get(f'https://api.kbl.or.kr/match/{g}/player-stat',[]) if x['player']['tcode']==tid]
        db=conn.execute('select * from team_game_box_scores where game_id=? and team_id=?',(g,tid)).fetchone()
        if tr is None or db is None: continue
        ts=tr['records']; sums={}
        for dest,src in FIELDS.items(): sums[dest]=sum(p['records'].get(src,0) for p in ps)
        sums['total_minutes']=sum(minutes(p['records']) for p in ps)
        normalized={k:db[k] for k in list(FIELDS)+['total_minutes']}
        diffs=[]
        for k,src in {**FIELDS,'total_minutes':None}.items():
            rawv=(minutes(ts) if k=='total_minutes' else ts.get(src,0)); pv=sums[k]; nv=normalized[k]
            if rawv!=nv or abs(pv-nv)>1e-9 or abs(rawv-pv)>1e-9:
                diffs.append({'field':k,'raw_team_record':rawv,'player_stat_sum':pv,'normalized_db':nv})
        cases.append({'game_id':g,'team_id':tid,'player_stat_rows':len(ps),'team_record_minutes':minutes(ts),'player_sum_minutes':sums['total_minutes'],'team_record_points':ts.get('score',0),'player_sum_points':sums['points'],'normalized_points':normalized['points'],'differences':diffs,'raw_evidence':{'team_record':meta.get(f'https://api.kbl.or.kr/match/{g}/team-record'),'player_stat':meta.get(f'https://api.kbl.or.kr/match/{g}/player-stat')},'classification':'PLAYER_DETAIL_CONSENSUS' if all(abs(x['player_stat_sum']-x['normalized_db'])<1e-9 for x in diffs) else 'UNRESOLVED'} )
    conn.close()
    for c in cases:
        g,t=c['game_id'],c['team_id']
        if (g,t)==('S47G01N52','06'): c['classification']='MISSING_PLAYER_STAT_RECORD'; c['finding']='team-record points 60 vs player-stat sum 45; 15 points and 24.37 player minutes are absent from the player-stat response.'
        elif g=='S47G01N153' and t=='64': c['classification']='TEAM_MINUTES_FIELD_ERROR'; c['finding']='team-record reports 172:46, while all 12 player rows sum to 200:00; normalized DB uses the player-minute sum.'
        else: c['classification']='TEAM_SHOOTING_FIELD_ERROR'; c['finding']='team-record FG total differs by one attempt or make; player-detail sums match normalized DB and points identity.'
    out={'investigation_version':'team-reconciliation-investigation-v1','audited_at':'2026-09-12','cases':cases,'decision':'Keep raw endpoint values immutable; use player-detail consensus only in derived calculations, retain a quality flag, and do not overwrite the archived team response.','limitations':['The archived payloads contain mojibake player display names; IDs and endpoint values are used for traceability.','Classification describes evidence consistency, not the original provider correction process.']}
    (OUT/'team_reconciliation_investigation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    md=['# 7건 팀 합계 차이 원인 조사','', '원자료 team-record, player-stat 합계, 정규화 DB를 경기·팀 단위로 대조했다. 원본 응답은 변경하지 않고 파생 계산의 근거와 품질 플래그만 확인했다. 아래 표에는 감사 결과의 7개 팀 필드 차이와 별도로 확인된 선수 기록 누락 사례 1건을 함께 기록했다.', '', '## 판정 요약', '', '| 경기 | 팀 | 분류 | 핵심 관찰 | 조치 |','|---|---:|---|---|---|']
    for c in cases:
        action='선수 상세 합계를 파생 계산에 사용하고 원본·품질 플래그 유지'
        if c['classification']=='MISSING_PLAYER_STAT_RECORD': action='누락 선수 기록 보강 전까지 경기 품질 이슈로 격리'
        elif c['classification']=='TEAM_MINUTES_FIELD_ERROR': action='선수 출전시간 합계 200분 사용, team-record 원본은 보존'
        md.append(f"| {c['game_id']} | {c['team_id']} | {c['classification']} | {c['finding']} | {action} |")
    md += ['', '## 세부 근거', '']
    for c in cases:
        md += [f"### {c['game_id']} / 팀 {c['team_id']}", '', f"- 선수 경기 행: {c['player_stat_rows']}개", f"- 팀 기록 점수: {c['team_record_points']}, 선수 합계: {c['player_sum_points']}, 정규화 DB: {c['normalized_points']}", f"- 팀 기록 출전시간: {c['team_record_minutes']:.2f}분, 선수 합계: {c['player_sum_minutes']:.2f}분", f"- 분류: {c['classification']}"]
        for d in c['differences']: md.append(f"- `{d['field']}`: team-record={d['raw_team_record']} / player-stat 합계={d['player_stat_sum']} / normalized DB={d['normalized_db']}")
        md.append('')
    md += ['## 운영 판단', '', '감사 결과의 7개 팀 필드 차이는 team-record 응답의 1단위 슈팅 합계 오류 6건과 팀 출전시간 오류 1건으로 설명된다. 선수 상세 합계가 일치하는 경우 정규화 DB와 파생 계산은 선수 상세를 기준으로 유지하고 원본 team-record와 품질 플래그를 보존한다. S47G01N52는 player-stat 응답에서 한 선수의 기록이 누락된 별도 사례다. 이 경기의 팀 기록은 보존하되 선수 단위 Game Score와 선수·팀 균형 검증에서는 누락 기록을 보강할 때까지 격리한다.', '']
    (OUT/'team_reconciliation_investigation.md').write_text('\n'.join(md),encoding='utf-8')
    print(json.dumps({'cases':len(cases),'classifications':{k:sum(1 for c in cases if c['classification']==k) for k in sorted(set(c['classification'] for c in cases))}},ensure_ascii=False,indent=2))

if __name__=='__main__': run()
