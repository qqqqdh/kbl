"""Ensure future response cannot influence selection or same-fold forecasts."""
from pathlib import Path
from datetime import datetime,timezone
import copy,json
import analyze_gs40_persistence as p

def main():
    source=json.loads(p.SOURCE.read_text(encoding='utf-8'))
    result=json.loads((p.OUT/'results.json').read_text(encoding='utf-8'))
    before,flow=p.make_rows(source)
    keys={(r['season'],r['player_id'],r['day']):r for r in source['rows']}
    for r in source['rows']:
        if r['day']==60 and r['future']:
            later=keys[(r['season'],r['player_id'],100)]
            if later['future']:
                assert set(r['future_game_ids']).isdisjoint(later['future_game_ids'])
    for r in source['rows']:
        if r['day']==100:r['future']=None
    after,newflow=p.make_rows(source)
    assert len(before)==len(after)
    for a,b in zip(before,after):
        assert a['player_id']==b['player_id'] and a['season']==b['season']
        assert a['A_end']<a['B_end']<a['C_end']
        for t in p.TARGETS:
            assert all(a['features'][t][k]==b['features'][t][k] for k in ('A','B','D','H'))
            assert b['features'][t]['C'] is None
    # Perturb only the first evaluation season's response. Its own fitted
    # predictions must not change; later folds can learn those altered values.
    changed=copy.deepcopy(before)
    for r in changed:
        if r['season']==2019 and r['C_minutes'] is not None:
            for t in p.TARGETS:r['features'][t]['C']+=100
    evaluated,_=p.evaluate(changed)
    original=[r for r in result['primary']['predictions'] if r['season']==2019]
    alternate=[r for r in evaluated['predictions'] if r['season']==2019]
    for a,b in zip(original,alternate):
        assert a['player_id']==b['player_id']
        for t in p.TARGETS:assert a['targets'][t]['predictions']==b['targets'][t]['predictions']
    result['checks'].update(nonoverlapping_future_windows=True,future_deletion_feature_invariance=True,
                            test_response_perturbation_prediction_invariance=True)
    p.save('results.json',result);p.report(result)
    manifest=json.loads((p.OUT/'manifest.json').read_text(encoding='utf-8'))
    manifest.update(verified_at=datetime.now(timezone.utc).isoformat(),validation_sha256=p.sha(Path(__file__)),
        report_generator_sha256=p.sha(Path(p.__file__)),
        artifacts={n:p.sha(p.OUT/n) for n in ['protocol.json','results.json','GS40_기록별변화_지속성검증.md']})
    p.save('manifest.json',manifest)
    print(json.dumps(result['checks']))

if __name__=='__main__':main()
