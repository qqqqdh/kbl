"""Independent standard-library checks of context artifacts and stored model fits."""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import math
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/research_restart/gs40_context'


def close(a, b, tol=1e-8):
    assert abs(a-b) < tol, (a,b)


def main():
    data=json.loads((OUT/'results.json').read_text(encoding='utf-8'))
    protocol=json.loads((OUT/'protocol.json').read_text(encoding='utf-8'))
    for name,expected in protocol['input_hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
    connection=sqlite3.connect((ROOT/'tmp/gs40_extended_snapshot.db').as_uri()+'?mode=ro',uri=True)
    connection.row_factory=sqlite3.Row
    source=defaultdict(list)
    for r in connection.execute('''SELECT b.*,i.player_kind,i.position FROM player_game_box_scores b
        LEFT JOIN player_game_info i USING(game_id,player_id) WHERE minutes_played>0'''):
        source[r['season'],r['player_id']].append(dict(r))
    team=defaultdict(list)
    for r in connection.execute('SELECT * FROM team_game_box_scores'):
        team[r['game_id']].append(40*.96*(r['fga']+.44*r['fta']-r['orb']+r['tov'])/(r['total_minutes']/5))
    connection.close()
    old=json.loads((ROOT/'output/research_restart/gs40_equal_windows/results.json').read_text(encoding='utf-8'))
    oldrows={(r['season'],r['player_id']):r for r in old['rows']}
    assert len(oldrows)==len(data['rows'])
    for row in data['rows']:
        oldrow=oldrows[row['season'],row['player_id']]
        past=[g for g in source[row['season'],row['player_id']]
              if oldrow['A_start']<=g['game_date']<=row['cutoff']]
        assert set(row['past_game_ids'])=={g['game_id'] for g in past}
        assert not set(row['past_game_ids']) & set(row['future_game_ids'])
        mins=math.fsum(g['minutes_played'] for g in past)
        # Compute numerator directly without using any research helper functions.
        total=math.fsum(g['points']+.4*g['fgm']-.7*g['fga']-.4*(g['fta']-g['ftm'])+
                        .7*g['orb']+.3*g['drb']+g['stl']+.7*g['ast']+.7*g['blk']-
                        .4*g['pf']-g['tov'] for g in past)
        expected=dict(H=40*total/mins,mpg=mins/len(past),log_gp=math.log1p(len(past)),
                      pace=math.fsum(g['minutes_played']*sum(team[g['game_id']])/2 for g in past)/mins)
        for name,value in expected.items():close(row['features'][name],value)
        close(sum(row['components'].values()),row['features']['H'])
        kinds={g['player_kind'] for g in past}
        expected_kind=next(iter(kinds)) if len(kinds)==1 and next(iter(kinds)) in ('0','1','2') else 'unknown'
        assert row['kind']==expected_kind
        for key,value in [('foreign','1'),('asian','2'),('kind_unknown','unknown')]:
            close(row['features'][key],float(expected_kind==value))
        assert (row['actual'] is None)==(oldrow['C_minutes'] is None)
    verified=0
    for section in [data['primary'],*data['sensitivity'].values()]:
        for fold in section['folds']:
            assert max(fold['train_seasons']) < fold['season']
            records=[r for r in section['predictions'] if r['season']==fold['season']]
            assert len(records)==fold['test_n']
            for model,fit in fold['fits'].items():
                names=protocol['models'][model]
                errors=[]
                for row in records:
                    pred=fit['beta'][0]+math.fsum(fit['beta'][j+1]*(row['features'][name]-fit['mean'][j])/fit['sd'][j]
                                                for j,name in enumerate(names))
                    close(pred,row['predictions'][model])
                    verified+=1
                    if row['actual'] is not None:errors.append(pred-row['actual'])
                m=fold['metrics'][model]
                assert len(errors)==m['n']==fold['paired']
                close(math.fsum(abs(e) for e in errors)/len(errors),m['mae'])
                close(math.sqrt(math.fsum(e*e for e in errors)/len(errors)),m['rmse'])
                close(math.fsum(errors)/len(errors),m['bias'])
        for model,m in section['pooled'].items():
            errors=[r['predictions'][model]-r['actual'] for r in section['predictions'] if r['actual'] is not None]
            assert len(errors)==m['n']
            close(math.fsum(abs(e) for e in errors)/len(errors),m['mae'])
    p=data['primary']['pooled'];d=data['decision']
    close(d['delta_mae'],p['context']['mae']-p['exposure']['mae'])
    close(d['relative_improvement'],-d['delta_mae']/p['exposure']['mae'])
    assert d['continue_context_model']==(d['relative_improvement']>=.02 and d['ci95'][1]<0 and d['improved_seasons']>=5)
    assert data['groups']['all']['paired']==712
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    for name,expected in manifest['artifacts'].items():
        assert hashlib.sha256((OUT/name).read_bytes()).hexdigest()==expected,name
    result=dict(status='PASS',features_recomputed_without_future=len(data['rows']),
                predictions_recomputed_from_coefficients=verified,primary_evaluated=712,
                all_reported_MAE_RMSE_bias_verified=True,input_and_artifact_hashes_verified=True,
                scope='Does not independently rerun bootstrap or certify historical vintage/source truth.')
    (OUT/'independent_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':
    main()
