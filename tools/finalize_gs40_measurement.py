"""Refresh research prose from saved results; verify temporal invariants."""
from pathlib import Path
from datetime import datetime,timezone
import json,copy
import analyze_gs40_measurement as m
import analyze_gs40_thresholds as t

def main():
    root=m.ROOT
    r=json.loads((m.OUT/'results.json').read_text(encoding='utf-8'))
    # Independent hand-check: total GS=3 over 30 min gives GS/40=4.
    toy=[dict(minutes_played=10,gs_tenths=10,points=2),dict(minutes_played=20,gs_tenths=20,points=3)]
    assert m.aggregate(toy)['gs']==4
    assert m.aggregate(toy)['pts40']==40*5/30
    # Future changes cannot alter eligibility or observed totals.
    games,_=m.ext.load_and_audit()
    baseline,_=m.build(games,{int(k):v for k,v in r['schedule'].items()},False)
    lookup={(x['season'],x['player_id'],x['day']):x for x in baseline}
    for day in m.CUTS:
        altered=[]
        cutoff_by_season={f['season']:f['cutoff'] for f in r['flow'] if f['day']==day}
        # Delete every future game; retain the schedule metadata.
        for g in games:
            if g['game_date']<=cutoff_by_season[g['season']]:altered.append(g)
        after,_=m.build(altered,{int(k):v for k,v in r['schedule'].items()},False)
        relevant=[x for x in after if x['day']==day]
        assert len(relevant)==sum(x['day']==day for x in baseline)
        for x in relevant:
            original=lookup[(x['season'],x['player_id'],day)]
            assert x['observed']==original['observed'] and x['past_game_ids']==original['past_game_ids']
            assert x['future'] is None
    m.report(r)
    r['checks'].update(aggregate_hand_check=True,future_deletion_invariance=True)
    m.save('results.json',r)
    m.save('manifest.json',dict(updated_at=datetime.now(timezone.utc).isoformat(),analysis_protocol=r['protocol'],
        report_generator_sha256=m.sha(Path(m.__file__)),validation_script_sha256=m.sha(Path(__file__)),
        artifacts={name:m.sha(m.OUT/name) for name in ['protocol.json','results.json','GS40_관측시점고정_측정연구.md']}))
    old=json.loads((t.OUT/'results.json').read_text(encoding='utf-8'))
    assert old['100']['bootstrap']['history_minus_single_ci95'][1]<0
    t.report(old)
    manifest=json.loads((t.OUT/'manifest.json').read_text(encoding='utf-8'))
    manifest['artifacts']['GS40M_최소출전시간_기준민감도.md']=m.sha(t.OUT/'GS40M_최소출전시간_기준민감도.md')
    manifest['report_correction']=dict(date='2026-09-14',numerical_results_unchanged=True,
        corrected=['100-minute CI excludes zero','coefficients refitted','cohort MAE decreases but different populations'],
        corrected_generator_sha256=m.sha(Path(t.__file__)))
    (t.OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(r['checks']))

if __name__=='__main__':main()
