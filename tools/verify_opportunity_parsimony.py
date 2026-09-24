"""Independent feature, logistic stationarity, cell probability and score checks."""
from pathlib import Path
from collections import defaultdict
import hashlib,json,math,sqlite3
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/opportunity_parsimony'

def close(a,b,tol=1e-9):assert abs(a-b)<tol,(a,b)
def sigmoid(x):return np.exp(-np.logaddexp(0,-x))

def main():
    frozen=json.loads((OUT/'input_manifest.json').read_text(encoding='utf-8'))
    for path,h in frozen['hashes'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h,path
    src=json.loads((ROOT/'output/research_restart/opportunity_history/results.json').read_text(encoding='utf-8'))
    rows=src['rows'];r=json.loads((OUT/'results.json').read_text(encoding='utf-8'))
    db=ROOT/'tmp/opportunity_history/snapshot.db'
    # The opportunity snapshot is a SQLite backup; verify its frozen research hash.
    previous=json.loads((ROOT/'output/research_restart/opportunity_history/input_manifest.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(db.read_bytes()).hexdigest()==previous['research_db_initial_sha256']
    c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    ss=defaultdict(lambda:dict(gp=0,minutes=0.,last='',kind=''))
    for g in c.execute('''SELECT b.season,b.player_id,b.game_date,b.minutes_played,i.player_kind
        FROM player_game_box_scores b LEFT JOIN player_game_info i USING(game_id,player_id)
        WHERE minutes_played>0 ORDER BY game_date,game_id,player_id'''):
        v=ss[g['season'],g['player_id']];v['gp']+=1;v['minutes']+=g['minutes_played'];v['last']=g['game_date'];v['kind']=g['player_kind']
    c.close()
    for row in rows:
        y=row['season'];pid=row['player_id'];hist=[(s,ss[s,pid]) for s in range(y-3,y) if (s,pid) in ss]
        p=ss.get((y-1,pid));last=hist[-1][1]
        expected=dict(prior_gp_scaled=p['gp']/54 if p else 0,prior_mpg=p['minutes']/p['gp'] if p else 0,
                      gap=y-1-hist[-1][0],observed_seasons=len(hist),
                      history_mpg=sum(z['minutes'] for _,z in hist)/sum(z['gp'] for _,z in hist),
                      foreign=float(last['kind']=='1'),asian=float(last['kind']=='2'))
        for k,v in expected.items():close(row[k],v)
        assert max(z['last'] for _,z in hist)<row['cutoff'][:10]
        actual=ss.get((y,pid));assert row['actual']['active']==float(actual is not None)
        assert row['actual']['gp']==(actual['gp'] if actual else 0)
    max_gradient=0.;nchecks=0
    for fold in r['evaluation']['folds']:
        train=[x for x in rows if x['season']<fold['year']];test=[x for x in rows if x['season']==fold['year']]
        rr=[x for x in r['evaluation']['predictions'] if x['season']==fold['year']]
        assert [x['player_id'] for x in test]==[x['player_id'] for x in rr]
        yy=np.array([x['actual']['active'] for x in train]);prev=yy.mean()
        for item,row in zip(rr,test):
            close(item['p']['baseline'],row['baseline']['p']);close(item['p']['prevalence'],prev)
            close(item['conditional_gp'],row['baseline']['gp'])
            assert item['active']==row['actual']['active'] and item['actual_gp']==row['actual']['gp']
            group=[x for x in train if (x['gap']>0,x['kind'])==(row['gap']>0,row['kind'])]
            p=(sum(x['actual']['active'] for x in group)+20*prev)/(len(group)+20)
            close(item['p']['group'],p);nchecks+=3
        for model in ['simple','full']:
            fit=fold['fits'][model];features=fit['features'];x=np.array([[v[k] for k in features] for v in train]);z=np.array([[v[k] for k in features] for v in test])
            mu=x.mean(axis=0);sd=x.std(axis=0);sd=np.where(sd>1e-9,sd,1)
            assert np.allclose(mu,fit['mean']) and np.allclose(sd,fit['sd'])
            a=np.column_stack([np.ones(len(x)),(x-mu)/sd]);b=np.column_stack([np.ones(len(z)),(z-mu)/sd]);beta=np.array(fit['beta'])
            gradient=a.T@(sigmoid(a@beta)-yy)+np.array([0]+[10]*len(features))*beta
            max_gradient=max(max_gradient,float(max(abs(gradient))));assert max(abs(gradient))<1e-5
            for item,p in zip(rr,sigmoid(b@beta)):close(item['p'][model],p);nchecks+=1
    for subset,metrics in [(r['evaluation']['predictions'],r['evaluation']['pooled'])]+[
            ([x for x in r['evaluation']['predictions'] if x['season']==f['year']],f['summary']) for f in r['evaluation']['folds']]:
        assert len(subset)==metrics['n']
        for model,s in metrics['models'].items():
            close(s['brier'],sum((x['p'][model]-x['active'])**2 for x in subset)/len(subset))
            close(s['logloss'],sum(-x['active']*math.log(max(x['p'][model],1e-12))-(1-x['active'])*math.log(max(1-x['p'][model],1e-12)) for x in subset)/len(subset))
            close(s['expected_gp_mae'],sum(abs(x['p'][model]*x['conditional_gp']-x['actual_gp']) for x in subset)/len(subset))
    old={(x['season'],x['player_id']):x for x in src['evaluation']['predictions']}
    for x in r['evaluation']['predictions']:close(x['p']['full'],old[x['season'],x['player_id']]['p']['history'])
    for model,refs in [('full',['group','simple']),('simple',['group','baseline'])]:
        expected=[]
        for ref in refs:
            s=r['evaluation']['pooled']['models'];conditions=r['decision'][model]['conditions'][ref]
            assert conditions['relative_2pct']==(s[model]['brier']<=.98*s[ref]['brier'])
            assert conditions['ci_upper_negative']==(r['bootstrap']['ci95'][model+'-'+ref][1]<0)
            assert conditions['improved_seasons']==sum(f['summary']['models'][model]['brier']<f['summary']['models'][ref]['brier'] for f in r['evaluation']['folds'])
            expected.append(conditions['relative_2pct'] and conditions['ci_upper_negative'] and conditions['improved_seasons']>=2)
        assert r['decision'][model]['continue_candidate']==all(expected)
    result=dict(status='PASS',historical_features_and_outcomes_recomputed=len(rows),probabilities_verified=nchecks,
                evaluation_n=906,max_logistic_gradient=max_gradient,snapshot_hash_verified=True,
                scope='Historical features, convex logistic stationarity, group formulas, pooled/fold metrics and decisions; bootstrap not independently rerun; no historical-vintage certification.')
    (OUT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))

if __name__=='__main__':main()
