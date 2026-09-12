"""Read-only reconciliation of frozen KBL inputs. Run from repository root.

Produces JSON and Markdown; never updates the source database or source reports.
Statistical tests are new reproducible exploratory analyses, not a reconstruction
of an undocumented random seed or a claim of prospectively validated performance.
"""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import math
import sqlite3
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / 'tmp/audit_snapshot'
OUT = ROOT / 'output/audit'
METRICS = ['ppg', 'rpg', 'apg', 'spg', 'bpg', '3pm', 'mpg', 'gp', 'total_pts']
MODELS = ['carryover', 'mean_3yr', 'naive_marcel', 'marcel']
RAW_FIELDS = {'points':'score','fga':'fgtA','fgm':'fgt','fg3a':'threepA','fg3m':'threep',
              'fta':'ftA','ftm':'ft','orb':'offr','drb':'defr','trb':'rb','ast':'ast',
              'stl':'stl','blk':'bs','tov':'to','pf':'foul'}

def dump(name, value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def connect():
    c=sqlite3.connect((SNAP/'kbl_analytics.db').as_uri()+'?mode=ro',uri=True)
    c.row_factory=sqlite3.Row
    return c

def compare(a,b,path='',tol=1e-9):
    if isinstance(a,dict) and isinstance(b,dict):
        out=[]
        for k in sorted(set(a)|set(b)):
            if k not in a or k not in b: out.append({'path':path+'/'+k,'left':a.get(k),'right':b.get(k)})
            else: out+=compare(a[k],b[k],path+'/'+k,tol)
        return out
    if isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b): return [{'path':path,'left_length':len(a),'right_length':len(b)}]
        return [d for i,(x,y) in enumerate(zip(a,b)) for d in compare(x,y,path+'/'+str(i),tol)]
    equal=math.isclose(a,b,rel_tol=tol,abs_tol=tol) if isinstance(a,(float,int)) and isinstance(b,(float,int)) else a==b
    return [] if equal else [{'path':path,'left':a,'right':b}]

def aggregate(c, excluded_game=None):
    hist={}
    query='SELECT * FROM player_game_box_scores WHERE minutes_played>0 ORDER BY game_date,game_id,player_id'
    for row in c.execute(query):
        r=dict(row)
        if r['game_id']==excluded_game: continue
        key=(r['player_id'],r['season'])
        if key not in hist: hist[key]={'gp':0,'minutes':0.0,**{k:0 for k in RAW_FIELDS},'team_id':r['team_id']}
        h=hist[key];h['gp']+=1;h['minutes']+=r['minutes_played'];h['team_id']=r['team_id']
        for k in RAW_FIELDS: h[k]+=r[k]
    return hist

def values(h):
    n=h.get('gp',0)
    return {'gp':n,'mpg':h.get('minutes',0)/n if n else 0,'total_pts':h.get('points',0),
            **{key:h.get(col,0)/n if n else 0 for key,col in
               [('ppg','points'),('rpg','trb'),('apg','ast'),('spg','stl'),('bpg','blk'),('3pm','fg3m')]}}

def baseline(hist,pid,target):
    years=list(range(target-3,target)); active=[y for y in years if (pid,y) in hist]
    first=min(active)
    mean={}; naive={}
    for key in METRICS:
        mean[key]=sum(values(hist[pid,y])[key] for y in active)/len(active)
        naive[key]=sum((y-target+6)*values(hist[pid,y])[key] for y in active)/sum(y-target+6 for y in active)
    mean['gp']=sum(hist.get((pid,y),{}).get('gp',0) for y in range(first,target))/(target-first)
    naive['gp']=sum((y-target+6)*hist.get((pid,y),{}).get('gp',0) for y in range(first,target))/sum(y-target+6 for y in range(first,target))
    for p in [mean,naive]: p['total_pts']=p['gp']*p['ppg']
    return {'carryover':values(hist.get((pid,target-1),{})), 'mean_3yr':mean,'naive_marcel':naive}

def errors(rows,model,key,actual_override=None):
    result=[]
    for r in rows:
        a=r['actual'] if actual_override is None else actual_override.get(r['player_id'],values({}))
        if a['gp']==0 and key not in ['gp','total_pts']: continue
        result.append(r['predictions'][model][key]-a[key])
    return np.array(result,dtype=float)

def metric_table(rows,actual_override=None):
    result={}
    for model in MODELS:
        result[model]={'metrics':{}}
        for key in METRICS:
            e=errors(rows,model,key,actual_override)
            result[model]['metrics'][key]={'n':len(e),'mae':float(np.abs(e).mean()),'rmse':float(np.sqrt(np.mean(e*e))),
                'bias':float(e.mean()),'within_1_pct':float(np.mean(np.abs(e)<=1)*100),'within_2_pct':float(np.mean(np.abs(e)<=2)*100)}
    base=result['carryover']['metrics']['ppg']['mae']
    for model in MODELS: result[model]['ppg_improvement_vs_carryover_pct']=100*(base-result[model]['metrics']['ppg']['mae'])/base
    return result

def holm(p):
    order=np.argsort(p,kind='stable'); adjusted=[0.0]*len(p); running=0.0
    for rank,i in enumerate(order):
        running=max(running,(len(p)-rank)*p[i]);adjusted[int(i)]=min(1.0,running)
    return adjusted

def statistical_tests(rows):
    result=[]
    tests=[('ppg','mae'),('ppg','rmse'),('mpg','mae'),('rpg','mae'),('apg','mae'),('3pm','mae')]
    for j,base in enumerate(['carryover','naive_marcel']):
        family=[]
        for i,(key,loss) in enumerate(tests):
            a=errors(rows,'marcel',key);b=errors(rows,base,key)
            x=np.abs(a) if loss=='mae' else a*a; y=np.abs(b) if loss=='mae' else b*b
            d=x-y;n=len(d);B=50000;seed=20260911+100*j+i;rng=np.random.default_rng(seed)
            delta=float(d.mean()) if loss=='mae' else float(np.sqrt(x.mean())-np.sqrt(y.mean()))
            boots=[];signed=[]
            for _ in range(B//1000):
                idx=rng.integers(0,n,size=(1000,n))
                vals=d[idx].mean(axis=1) if loss=='mae' else np.sqrt(x[idx].mean(axis=1))-np.sqrt(y[idx].mean(axis=1))
                boots.extend(vals)
                signs=2*rng.integers(0,2,size=(1000,n))-1
                signed.extend((signs*d).mean(axis=1))
            boots=np.asarray(boots);signed=np.asarray(signed)
            p2=float((np.sum(np.abs(signed)>=abs(d.mean())-1e-14)+1)/(B+1))
            p1=float((np.sum(signed<=d.mean()+1e-14)+1)/(B+1))
            entry={'comparator':base,'metric':key,'loss':loss,'n':n,'seed':seed,'resamples':B,
                'difference_model_minus_baseline':delta,'paired_bootstrap_percentile_ci95':np.quantile(boots,[.025,.975]).tolist(),
                'sign_flip_two_sided_p':p2,'sign_flip_one_sided_improvement_p':p1,
                'bootstrap_nonnegative_fraction_not_null_p':float(np.mean(boots>=0))}
            family.append(entry)
        for entry,p in zip(family,holm([e['sign_flip_two_sided_p'] for e in family])): entry['holm_p_within_six_tests']=p
        result+=family
    for entry,p in zip(result,holm([e['sign_flip_two_sided_p'] for e in result])): entry['holm_p_across_twelve_tests']=p
    return result

def team_cluster_sensitivity(rows,hist):
    # Whole historical-team groups are resampled/swapped; a single season and
    # roughly ten groups remain insufficient evidence about multi-season drift.
    labels=[]
    for r in rows:
        ys=[y for y in [2022,2023,2024] if (r['player_id'],y) in hist]
        labels.append(hist[r['player_id'],max(ys)]['team_id'])
    groups=sorted(set(labels));indices=[np.where(np.array(labels)==g)[0] for g in groups]
    sizes=np.array([len(i) for i in indices]);G=len(groups);result=[]
    signs=np.array([[1 if (v>>j)&1 else -1 for j in range(G)] for v in range(2**G)])
    for j,base in enumerate(['carryover','naive_marcel']):
        family=[]
        for i,(key,loss) in enumerate([('ppg','mae'),('ppg','rmse'),('mpg','mae'),('rpg','mae'),('apg','mae'),('3pm','mae')]):
            a=errors(rows,'marcel',key);b=errors(rows,base,key)
            x=np.abs(a) if loss=='mae' else a*a;y=np.abs(b) if loss=='mae' else b*b
            sx=np.array([x[idx].sum() for idx in indices]);sy=np.array([y[idx].sum() for idx in indices]);sd=sx-sy
            perm=signs@sd/len(rows);observed=(x-y).mean()
            seed=20261111+100*j+i;rng=np.random.default_rng(seed);idx=rng.integers(0,G,size=(50000,G));den=sizes[idx].sum(axis=1)
            xx=sx[idx].sum(axis=1)/den;yy=sy[idx].sum(axis=1)/den
            boot=xx-yy if loss=='mae' else np.sqrt(xx)-np.sqrt(yy)
            family.append({'comparator':base,'metric':key,'loss':loss,'groups':G,'group_sizes':dict(zip(groups,sizes.tolist())),
                'group_definition':'last observed training-season team; sensitivity, not proof of independent teams',
                'seed':seed,'resamples':50000,'ci95':np.quantile(boot,[.025,.975]).tolist(),
                'exact_group_sign_flip_two_sided_p':float(np.mean(np.abs(perm)>=abs(observed)-1e-14))})
        for entry,p in zip(family,holm([e['exact_group_sign_flip_two_sided_p'] for e in family])):entry['holm_p_within_six_tests']=p
        result+=family
    return result

def invariant_checks(c):
    queries={
        'player_shooting_identity':'select count(*) from player_game_box_scores where points != 2*fgm+fg3m+ftm',
        'player_made_attempt_bounds':'select count(*) from player_game_box_scores where fgm>fga or fg3m>fg3a or ftm>fta or fg3a>fga or fg3m>fgm',
        'player_rebound_identity':'select count(*) from player_game_box_scores where trb!=orb+drb',
        'player_zero_minutes_nonzero_volume':'select count(*) from player_game_box_scores where minutes_played=0 and (points+fga+fta+ast+trb+tov)>0',
        'player_negative_box':'select count(*) from player_game_box_scores where min(minutes_played,points,fga,fgm,fg3a,fg3m,fta,ftm,orb,drb,trb,ast,stl,blk,tov,pf)<0',
        'missing_team_context':'select count(*) from player_game_box_scores b left join team_game_box_scores t using(game_id,team_id) where t.game_id is null',
        'date_or_season_inconsistent':'select count(*) from player_game_box_scores b join games g using(game_id) where b.game_date!=g.game_date or b.season!=g.season',
        'nonfinal_games':"select count(*) from games where status!='FINAL'",
        'nonpositive_team_possessions':'select count(*) from team_game_box_scores where estimated_poss<=0 or total_minutes<=0'}
    return {k:c.execute(q).fetchone()[0] for k,q in queries.items()}

def audit_raw(c):
    object_errors=[];index_errors=[];source_errors=[];raw={};objects=list((ROOT/'data/raw/objects').glob('*.json'))
    for p in objects:
        if sha(p)!=p.stem: object_errors.append(p.name)
    indices=list((ROOT/'data/raw/requests').glob('*.json'))
    for p in indices:
        r=json.loads(p.read_text(encoding='utf-8'));dest=ROOT/r['path'].replace('\\','/')
        if hashlib.sha256(r['url'].encode()).hexdigest()!=p.stem or not dest.exists() or sha(dest)!=r['sha256']:index_errors.append(p.name)
        raw[r['url']]=json.loads(dest.read_text(encoding='utf-8'))
    source_count=0
    for r in c.execute('select * from raw_sources'):
        source_count+=1;dest=ROOT/r['raw_path'].replace('\\','/')
        if not dest.exists() or sha(dest)!=r['source_hash']: source_errors.append(dict(r))
    player_mismatches=[];team_diffs=[];bundle_mismatches=[];match_mismatches=[];checked_players=0
    infos={(r['game_id'],r['player_id']):dict(r) for r in c.execute('select * from player_game_info')}
    dbplayers={(r['game_id'],r['player_id']):dict(r) for r in c.execute('select * from player_game_box_scores')}
    dbteams={(r['game_id'],r['team_id']):dict(r) for r in c.execute('select * from team_game_box_scores')}
    match_raw={}
    for url,body in raw.items():
        if '/match/list?' in url:
            for m in body: match_raw[m['gmkey']]=m
    for g in c.execute('select * from games'):
        gid=g['game_id'];m=match_raw.get(gid)
        if m is None: match_mismatches.append({'game_id':gid,'missing_raw_match':True})
        else:
            for field,rfield in [('home_team_id','tcodeH'),('away_team_id','tcodeA'),('home_score','scoreH'),('away_score','scoreA')]:
                if g[field]!=m[rfield]:match_mismatches.append({'game_id':gid,'field':field,'db':g[field],'raw':m[rfield]})
            if g['game_date'].replace('-','')!=m['gameDate']:match_mismatches.append({'game_id':gid,'field':'game_date'})
        ps=raw.get('https://api.kbl.or.kr/match/'+gid+'/player-stat',[])
        if len(ps)!=sum(k[0]==gid for k in dbplayers):player_mismatches.append({'game_id':gid,'row_count_mismatch':True})
        for p in ps:
            pid=p['player']['pcode'];db=dbplayers.get((gid,pid));s=p['records'];checked_players+=1
            if db is None:player_mismatches.append({'game_id':gid,'player_id':pid,'missing_db':True});continue
            expected={field:s.get(rfield,0) for field,rfield in RAW_FIELDS.items()}
            expected.update(minutes_played=s.get('playMin',0)+s.get('playSec',0)/60,team_id=p['player']['tcode'],player_name=p['player']['pname'],
                is_starter=int(p.get('startFlag',0)==1),plus_minus=0 if s.get('marginCn',0)==999 else s.get('marginCn',0))
            for diff in compare(expected,{k:db[k] for k in expected}): player_mismatches.append({'game_id':gid,'player_id':pid,**diff})
            inf=infos.get((gid,pid),{})
            if inf.get('position')!=p['player'].get('pos','') or inf.get('player_kind')!=p['player'].get('playerFlag',''):
                player_mismatches.append({'game_id':gid,'player_id':pid,'metadata_mismatch':True})
        ts=raw.get('https://api.kbl.or.kr/match/'+gid+'/team-record',[])
        for t in ts:
            tid=t['tcode'];s=t['records'];db=dbteams.get((gid,tid),{})
            expected={field:s.get(rfield,0) for field,rfield in RAW_FIELDS.items()}
            expected['total_minutes']=s.get('playMin',0)+s.get('playSec',0)/60
            for diff in compare(expected,{k:db.get(k) for k in expected}): team_diffs.append({'game_id':gid,'team_id':tid,**diff})
    # The ingestion bundle is normalized, unlike the exact response archives.
    for v in c.execute('select * from game_ingestion_versions'):
        if hashlib.sha256(v['payload_json'].encode()).hexdigest()!=v['source_hash']:bundle_mismatches.append({'game_id':v['game_id'],'hash_mismatch':True})
        bundle=json.loads(v['payload_json'])
        for t in bundle['Teams']:
            db=dbteams[v['game_id'],t['tcode']];s=t['records']
            expected={field:s.get(rfield,0) for field,rfield in RAW_FIELDS.items()}
            expected['total_minutes']=s.get('playMin',0)+s.get('playSec',0)/60
            for diff in compare(expected,{k:db[k] for k in expected}):bundle_mismatches.append({'game_id':v['game_id'],'team_id':t['tcode'],**diff})
    return {'object_files_checked':len(objects),'object_hash_errors':object_errors,'request_indices_checked':len(indices),'request_index_errors':index_errors,
        'database_raw_sources_checked':source_count,'database_source_hash_errors':source_errors,'player_rows_checked':checked_players,'player_field_mismatches':player_mismatches,
        'match_mismatches':match_mismatches,'raw_team_vs_normalized_db_differences':team_diffs,'normalized_bundle_errors':bundle_mismatches}

def main():
    OUT.mkdir(parents=True,exist_ok=True);c=connect()
    stored=json.loads((SNAP/'backtest_2025').read_text(encoding='utf-8'))
    rerun=json.loads((OUT/'backtest_reproduced.json').read_text(encoding='utf-8'))
    original_timestamp=stored.pop('generated_at');rerun_timestamp=rerun.pop('generated_at')
    print('Auditing archived response hashes and rows...',flush=True)
    raw=audit_raw(c);dump('raw_reconciliation.json',raw)
    hist=aggregate(c);rows=stored['players'];active=[r for r in rows if r['actual']['gp']>0]
    actual_errors=[];baseline_errors=[];history_errors=[]
    for p in rows:
        pid=p['player_id']
        actual_errors+=compare(p['actual'],values(hist.get((pid,2025),{})),pid)
        baseline_errors+=compare({k:p['predictions'][k] for k in MODELS if k!='marcel'},baseline(hist,pid,2025),pid)
        hs=[hist[pid,y] for y in [2022,2023,2024] if (pid,y) in hist]
        history_errors+=compare({'n':p['training_seasons'],'minutes':p['training_minutes']},{'n':len(hs),'minutes':sum(h['minutes'] for h in hs)},pid)
    actual_all={pid:values(h) for (pid,y),h in hist.items() if y==2025}
    tables=metric_table(active)
    cohort_tables={'all_training_players':metric_table(rows),'three_seasons_history':metric_table([p for p in active if p['training_seasons']==3]),
        'training_minutes_600_plus':metric_table([p for p in active if p['training_minutes']>=600])}
    print('Recomputing paired 50,000-resample tests...',flush=True)
    tests=statistical_tests(active);dump('statistical_tests.json',tests)
    dump('team_cluster_sensitivity.json',team_cluster_sensitivity(active,hist))
    dump('independent_invariants.json',invariant_checks(c))
    bad_game='S47G01N52';excluded=aggregate(c,bad_game)
    sens_actual={pid:values(h) for (pid,y),h in excluded.items() if y==2025}
    sensitivity=metric_table(active,sens_actual)
    affected=[dict(x) for x in c.execute('SELECT player_id,player_name,team_id,minutes_played,points FROM player_game_box_scores WHERE game_id=? AND minutes_played>0',(bad_game,))]
    issues=[dict(x) for x in c.execute('select * from quality_issues order by season,game_id,detail')]
    team_balance=[dict(x) for x in c.execute('''SELECT b.season,b.game_id,b.team_id,sum(b.points) player_pts,t.points team_pts,
        sum(b.minutes_played) player_minutes,t.total_minutes team_minutes FROM player_game_box_scores b
        JOIN team_game_box_scores t USING(game_id,team_id) GROUP BY b.game_id,b.team_id
        HAVING abs(sum(b.points)-t.points)>0 OR abs(sum(b.minutes_played)-t.total_minutes)>.1''')]
    identities={str(r['player_id']):dict(r) for r in c.execute('select * from players')}
    case_ids=['291580','290763','290381','291488','291342'];case_rows=[]
    for pid in case_ids:
        p=next(x for x in rows if x['player_id']==pid)
        case_rows.append({'player_id':pid,'name':p['name'],'birth_date':identities[pid]['birth_date'],
            'actual':p['actual'],'prediction':p['predictions']['marcel'],'signed_ppg_error':p['predictions']['marcel']['ppg']-p['actual']['ppg'],
            'historical_mpg':{str(y):values(hist.get((pid,y),{}))['mpg'] for y in [2022,2023,2024]}})
    results={'scope':'Archived local snapshots; no fresh official-server authenticity check; floating comparison tolerance 1e-9.',
        'stored_generated_at':original_timestamp,'rerun_generated_at':rerun_timestamp,'rebuild_method':'Go source rebuilt after projection, metrics and end-to-end tests; isolated DB snapshot; offline backtest.',
        'sqlite_integrity':c.execute('pragma integrity_check').fetchone()[0],'foreign_key_violations':[list(x) for x in c.execute('pragma foreign_key_check')],
        'season_inventory':[dict(x) for x in c.execute('select s.*,count(g.game_id) ingested_games from seasons s left join games g using(season) group by s.season order by s.season')],
        'cohorts':{'historical_candidates':len(rows),'returning_active':len(active),'historical_without_target_games':sum(r['actual']['gp']==0 for r in rows),'target_active':len(actual_all),'unseen_active':len(set(actual_all)-{r['player_id'] for r in rows})},
        'rerun_differences_excluding_timestamp':compare(stored,rerun),'actual_vs_db_errors':actual_errors,'baselines_vs_db_errors':baseline_errors,'history_vs_db_errors':history_errors,
        'aggregate_metric_errors':compare(stored['models'],tables),'cohort_metric_errors':compare(stored['cohorts'],cohort_tables),
        'recomputed_models':tables,'all_training_models':cohort_tables['all_training_players'],'quality_issues':issues,'unresolved_team_player_balance':team_balance,
        'case_players':case_rows,'contexts_count':c.execute('select count(*) from player_season_context').fetchone()[0],
        'anomalous_game_exclusion_sensitivity':{'game_id':bad_game,'policy':'Exclude this entire game for both teams from target aggregates; unchanged frozen predictions, same cohort. Sensitivity only, not an official correction.','affected_appearances':affected,'models':sensitivity}}
    dump('audit_results.json',results);dump('corrected_player_cases.json',case_rows)
    dump('recomputed_metrics.json',{'main':tables,'cohorts':cohort_tables})
    print(json.dumps({'cohorts':results['cohorts'],'raw_players':raw['player_rows_checked'],'raw_player_diffs':len(raw['player_field_mismatches']),
        'raw_team_diffs':len(raw['raw_team_vs_normalized_db_differences']),'unresolved':team_balance,
        'reproduction_diffs':len(results['rerun_differences_excluding_timestamp']),'actual_errors':len(actual_errors),'baseline_errors':len(baseline_errors),
        'aggregate_errors':len(results['aggregate_metric_errors']),'stats':tests},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
