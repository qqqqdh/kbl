"""Independent features, convex optimum, ridge refit, and metric verification."""
from pathlib import Path
import hashlib,json,math,sqlite3
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/opportunity_history'
FEATURES=['prior_gp_scaled','prior_mpg','gap','observed_seasons','history_mpg','foreign','asian']

def close(x,y,tol=1e-7):assert abs(x-y)<tol,(x,y)
def main():
    d=json.loads((OUT/'results.json').read_text(encoding='utf-8'))
    im=json.loads((OUT/'input_manifest.json').read_text(encoding='utf-8'))
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    assert sha(ROOT/'kbl_analytics.db')==im['original_db_sha256']
    for name,h in im['inputs'].items():assert sha(ROOT/name)==h,name
    for name,h in manifest['artifacts'].items():assert sha(OUT/name)==h,name
    c=sqlite3.connect((ROOT/'tmp/opportunity_history/snapshot.db').as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    history={}
    for g in c.execute('''SELECT b.*,i.player_kind FROM player_game_box_scores b
         LEFT JOIN player_game_info i USING(game_id,player_id) WHERE minutes_played>0 ORDER BY game_date,game_id,player_id'''):
        a=history.setdefault((g['season'],g['player_id']),dict(gp=0,minutes=0.,points=0))
        a['gp']+=1;a['minutes']+=g['minutes_played'];a['points']+=g['points'];a['last']=g['game_date'];a['kind']=g['player_kind']
    c.close()
    for r in d['rows']:
        year=r['season'];pid=r['player_id'];hist=[(y,history[y,pid]) for y in range(year-3,year) if (y,pid) in history]
        prev=history.get((year-1,pid));recent=hist[-1][1]
        assert r['gap']==year-1-hist[-1][0]
        assert r['max_input_date']==max(s['last'] for _,s in hist)<r['cutoff'][:10]
        close(r['prior_gp_scaled'],prev['gp']/54 if prev else 0)
        close(r['prior_mpg'],prev['minutes']/prev['gp'] if prev else 0)
        close(r['history_mpg'],math.fsum(s['minutes'] for _,s in hist)/sum(s['gp'] for _,s in hist))
        close(r['observed_seasons'],len(hist));assert r['kind']==recent['kind']
        expected_p=(.05 if prev else .12) if recent['kind']=='1' else (.76 if prev else .32)
        close(r['baseline']['p'],expected_p)
        actual=history.get((year,pid))
        close(r['actual']['active'],float(actual is not None));close(r['actual']['gp'],actual['gp'] if actual else 0)
        close(r['actual']['minutes'],actual['minutes'] if actual else 0);close(r['actual']['points'],actual['points'] if actual else 0)
    predictions=d['evaluation']['predictions'];refits=0;gradients=[]
    for fold in d['evaluation']['folds']:
        year=fold['year'];tr=[r for r in d['rows'] if r['season']<year];te=[r for r in d['rows'] if r['season']==year]
        assert fold['train_seasons']==sorted({r['season'] for r in tr})
        assert max(fold['train_seasons'])<year
        assert fold['train_n']==len(tr)
        saved={r['player_id']:r for r in predictions if r['season']==year}
        xx=np.array([[r[f] for f in FEATURES] for r in tr]);zz=np.array([[r[f] for f in FEATURES] for r in te])
        y=np.array([r['actual']['active'] for r in tr]);active=y>0
        for key in ['p','gp','mpg']:
            x=xx.copy();z=zz.copy()
            if key!='p':
                x=np.column_stack([x,[r['baseline'][key] for r in tr]])[active]
                z=np.column_stack([z,[r['baseline'][key] for r in te]])
            mu=x.mean(axis=0);sd=x.std(axis=0);sd=np.where(sd>1e-9,sd,1.)
            a=np.column_stack([np.ones(len(x)),(x-mu)/sd]);b=np.column_stack([np.ones(len(z)),(z-mu)/sd])
            fit=fold['fits'][key]
            assert np.max(abs(np.array(fit['mean'])-mu))<1e-8
            assert np.max(abs(np.array(fit['sd'])-sd))<1e-8
            beta=np.array(fit['beta'])
            if key=='p':
                pr=1/(1+np.exp(-(a@beta)))
                gradient=a.T@(pr-y)+np.r_[0.,10*beta[1:]]
                grad=float(max(abs(gradient)));gradients.append(grad);assert grad<1e-5
                # Convex penalized logistic: small gradient certifies numerical stationarity.
                expected=1/(1+np.exp(-(b@beta)))
            else:
                residual=np.array([r['actual'][key]-r['baseline'][key] for r in tr if r['actual']['active']])
                ridge=np.diag([0.]+[math.sqrt(10)]*(a.shape[1]-1))
                independent=np.linalg.lstsq(np.vstack([a,ridge]),np.r_[residual,np.zeros(len(ridge))],rcond=None)[0]
                expected=np.clip(np.array([r['baseline'][key] for r in te])+b@independent,0,54 if key=='gp' else 40)
            for i,r in enumerate(te):
                close(expected[i],saved[r['player_id']][key]['history']);refits+=1
                close(saved[r['player_id']]['p']['prevalence'],float(y.mean()))
    def audit_metrics(rs,s):
        active=[r for r in rs if r['actual']['active']]
        assert s['n']==len(rs) and s['active_n']==len(active)
        for model in ['baseline','prevalence','history']:
            brier=math.fsum((r['p'][model]-r['actual']['active'])**2 for r in rs)/len(rs)
            close(brier,s['p'][model]['brier'])
        for t in ['gp','mpg','ppg']:
            for model in ['baseline','history']:
                errors=[r[t][model]-r['actual'][t] for r in active]
                close(math.fsum(map(abs,errors))/len(errors),s['conditional'][t][model]['mae'])
        for stage in ['baseline','new_p','new_p_gp','full']:
            for target,actual in [('expected_gp','gp'),('minutes','minutes'),('points','points')]:
                e=[r['stages'][stage][target]-r['actual'][actual] for r in rs]
                close(math.fsum(map(abs,e))/len(e),s['stages'][stage][target]['mae'])
                close(math.sqrt(math.fsum(v*v for v in e)/len(e)),s['stages'][stage][target]['rmse'])
    audit_metrics(predictions,d['evaluation']['pooled'])
    for f in d['evaluation']['folds']:audit_metrics([r for r in predictions if r['season']==f['year']],f['metrics'])
    source={(r['season'],r['player_id']):r for r in d['rows']}
    for r in predictions:
        src=source[r['season'],r['player_id']];rate=src['baseline']['rate']
        for stage,pkey,gkey,mkey in [('baseline','baseline','baseline','baseline'),('new_p','history','baseline','baseline'),('new_p_gp','history','history','baseline'),('full','history','history','history')]:
            expected_gp=r['p'][pkey]*r['gp'][gkey];minutes=expected_gp*r['mpg'][mkey]
            close(r['stages'][stage]['expected_gp'],expected_gp)
            close(r['stages'][stage]['minutes'],minutes)
            close(r['stages'][stage]['points'],minutes*rate)
        close(r['ppg']['history'],r['mpg']['history']*rate)
    for decision in d['decision'].values():assert decision['continue_research']==all(decision['conditions'].values())
    result=dict(status='PASS',features_recomputed=len(d['rows']),prediction_checks=refits,
                max_logistic_gradient=max(gradients),original_inputs_unchanged=True,
                evaluated_player_seasons=len(predictions),conditional_evaluations=sum(r['actual']['active']>0 for r in predictions),
                scope='Independent historical features, actual outcomes, convex logistic stationarity, augmented least-squares GP/MPG refit, pooled/fold errors and stage identities; bootstrap not independently rerun; not vintage/source certification.')
    (OUT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))

if __name__=='__main__':main()
