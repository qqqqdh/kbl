"""Independent OOF refit via augmented least squares and artifact checks."""
from pathlib import Path
import hashlib
import json
import math
import sqlite3
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/marcel_gs_incremental'


def close(a,b,tol=1e-8):
    assert abs(a-b)<tol,(a,b)


def main():
    d=json.loads((OUT/'results.json').read_text(encoding='utf-8'))
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    for name,h in manifest['artifacts'].items():assert sha(OUT/name)==h,name
    inp=json.loads((OUT/'input_manifest.json').read_text(encoding='utf-8'))
    assert sha(ROOT/'kbl_analytics.db')==inp['live_db_sha256']
    for name,h in inp['inputs'].items():assert sha(ROOT/name)==h,name
    con=sqlite3.connect((ROOT/'tmp/marcel_gs_incremental/snapshot.db').as_uri()+'?mode=ro',uri=True)
    con.row_factory=sqlite3.Row
    seasons={}
    for g in con.execute('SELECT * FROM player_game_box_scores WHERE minutes_played>0 ORDER BY game_date'):
        s=seasons.setdefault((g['season'],g['player_id']),dict(gp=0,minutes=0.,pts=0,gs10=0,last=''))
        s['gp']+=1;s['minutes']+=g['minutes_played'];s['pts']+=g['points'];s['last']=g['game_date']
        s['gs10']+=10*g['points']+4*g['fgm']-7*g['fga']-4*(g['fta']-g['ftm'])+7*g['orb']+3*g['drb']+10*g['stl']+7*g['ast']+7*g['blk']-4*g['pf']-10*g['tov']
    con.close()
    for r in d['rows']:
        y=r['season'];pid=r['player_id'];hs=[(z,seasons[z,pid]) for z in range(y-3,y) if (z,pid) in seasons]
        denominator=math.fsum((z-y+6)*s['minutes'] for z,s in hs)
        close(r['history_gs'],4*math.fsum((z-y+6)*s['gs10'] for z,s in hs)/denominator)
        close(r['history_pts40'],40*math.fsum((z-y+6)*s['pts'] for z,s in hs)/denominator)
        assert r['max_feature_date']==max(s['last'] for _,s in hs)<r['cutoff']
        prior=seasons[y-1,pid]
        close(r['prior_ppg'],prior['pts']/prior['gp']);close(r['prior_mpg'],prior['minutes']/prior['gp'])
        close(r['log_gp'],math.log1p(prior['gp']));close(r['prior_minutes'],prior['minutes'])
    count=0;max_diff=0.
    for fold in d['evaluation']['folds']:
        y=fold['year'];train=[r for r in d['rows'] if r['season']<y and r['actual'] is not None]
        test=[r for r in d['rows'] if r['season']==y]
        assert fold['train_n']==len(train)
        assert max(fold['train_seasons'])<y
        for t in ['ppg','mpg']:
            observed={r['player_id']:r for r in d['evaluation']['predictions'] if r['season']==y and r['target']==t}
            for model in ['basic_correction','plus_gs']:
                def xrow(r):
                    return [r['forecast'][t],r['prior_'+t],r['log_gp'],r['history_pts40']]+([r['history_gs']] if model=='plus_gs' else [])
                x=np.array([xrow(r) for r in train]);z=np.array([xrow(r) for r in test])
                mu=x.mean(axis=0);sd=x.std(axis=0);sd=np.where(sd>1e-9,sd,1.)
                a=np.column_stack([np.ones(len(x)),(x-mu)/sd]);b=np.column_stack([np.ones(len(z)),(z-mu)/sd])
                ridge=np.diag([0.]+[math.sqrt(10)]*x.shape[1])
                residual=np.array([r['actual'][t]-r['forecast'][t] for r in train])
                beta=np.linalg.lstsq(np.vstack([a,ridge]),np.r_[residual,np.zeros(len(ridge))],rcond=None)[0]
                prediction=np.maximum(0,np.array([r['forecast'][t] for r in test])+b@beta)
                for i,r in enumerate(test):
                    stored=observed[r['player_id']]['predictions'][model]
                    delta=abs(prediction[i]-stored);max_diff=max(max_diff,float(delta))
                    close(prediction[i],stored);count+=1
    for t,models in d['evaluation']['pooled'].items():
        rs=[r for r in d['evaluation']['predictions'] if r['target']==t and r['actual'] is not None]
        for model,m in models.items():
            errors=[r['predictions'][model]-r['actual'] for r in rs]
            assert m['n']==len(errors)
            close(m['mae'],math.fsum(map(abs,errors))/len(errors))
            close(m['rmse'],math.sqrt(math.fsum(e*e for e in errors)/len(errors)))
            close(m['bias'],math.fsum(errors)/len(errors))
    assert d['decision']['continue_research']==all(d['decision']['conditions'].values())
    source={(r['season'],r['player_id']):r for r in d['rows']}
    for r in d['opportunity_diagnostic']['rows']:
        s=source[r['season'],r['player_id']]
        close(r['oracle_minutes'],s['actual']['mpg']*s['forecast']['ppg']/s['forecast']['mpg'])
        close(r['oracle_rate'],s['forecast']['mpg']*s['actual']['ppg']/s['actual']['mpg'])
        close(r['symmetric_minute_error']+r['symmetric_rate_error'],r['raw']-r['actual'])
    for key,value in d['opportunity_diagnostic']['pooled'].items():
        rs=d['opportunity_diagnostic']['rows']
        close(value['mae'],math.fsum(abs(r[key]-r['actual']) for r in rs)/len(rs))
    result=dict(status='PASS',features_recomputed=len(d['rows']),independently_refitted_predictions=count,
                maximum_prediction_difference=max_diff,hashes_unchanged=True,
                oracle_diagnostic_arithmetic_verified=True,
                scope='Independent GS feature arithmetic, chronological correction refit and pooled errors; no independent bootstrap rerun or historical-vintage certification.')
    (OUT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
