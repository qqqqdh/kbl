"""RCR v3 research reference: historical diagnostics, not calibrated probabilities.

Only past season observations and a separately frozen pre-season projection enter
the feature API. Actual target-season results are intentionally not accepted.
No automatic PPG adjustment, mean shrinkage or prediction-interval widening.
"""
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path
from collections import Counter
import hashlib
import json
import math
import sqlite3

VERSION='rcr-v3-research-reference'

@dataclass(frozen=True)
class Params:
    prior_df: float = 4.0
    rate_weight: float = 1.0
    mpg_weight: float = 1.0
    shift_weight: float = 1.0
    mpg_offset: float = 1.0
    min_pool_players: int = 20
    min_reference_rows: int = 50
    min_reference_seasons: int = 2

@dataclass(frozen=True)
class History:
    player_id: str
    season: int
    gp: int
    minutes: float
    points: float
    possessions: float
    last_game_date: str
    position: str
    player_kind: str

@dataclass(frozen=True)
class Forecast:
    player_id: str
    target_season: int
    forecast_cutoff: str
    projected_mpg: float
    max_input_season: int
    model_version: str
    params_hash: str
    complete_training_seasons: tuple[int, ...]
    data_mode: str = 'retrospective_corrected_snapshot'

def parameters_hash(p):
    return hashlib.sha256(json.dumps({'version':VERSION,**asdict(p)},sort_keys=True,separators=(',',':')).encode()).hexdigest()

def pos(value):
    return {'GD':'G','G':'G','FD':'F','F':'F','CT':'C','C':'C'}.get(value,'UNKNOWN')

def validate(history, forecast, p):
    if not forecast.player_id or not forecast.model_version or not forecast.params_hash:
        raise ValueError('missing forecast provenance')
    if forecast.max_input_season>=forecast.target_season:
        raise ValueError('target/future-season forecast input rejected')
    if set(forecast.complete_training_seasons)!=set(range(forecast.target_season-3,forecast.target_season)):
        raise ValueError('three complete training seasons are required')
    cutoff=date.fromisoformat(forecast.forecast_cutoff)
    if cutoff.year!=forecast.target_season:
        raise ValueError('forecast cutoff year must equal season starting year')
    if forecast.data_mode!='retrospective_corrected_snapshot':
        raise ValueError('reference implementation supports retrospective snapshots only; prospective vintage verification is separate')
    if not math.isfinite(forecast.projected_mpg) or not 0<=forecast.projected_mpg<=60:
        raise ValueError('invalid projected MPG')
    if p.prior_df<=0 or p.mpg_offset<=0 or min(p.rate_weight,p.mpg_weight,p.shift_weight)<0:
        raise ValueError('invalid research parameters')
    if not all(math.isfinite(x) for x in [p.prior_df,p.mpg_offset,p.rate_weight,p.mpg_weight,p.shift_weight]):
        raise ValueError('non-finite research parameters')
    if p.min_pool_players<2 or p.min_reference_rows<2 or p.min_reference_seasons<1:
        raise ValueError('invalid sample-size guard')
    seen=set()
    for h in history:
        if (h.player_id,h.season) in seen: raise ValueError('duplicate player season')
        seen.add((h.player_id,h.season))
        if not forecast.target_season-3<=h.season<forecast.target_season:
            raise ValueError('history outside strict pre-target training window')
        if date.fromisoformat(h.last_game_date)>=cutoff:
            raise ValueError('history contains a game at/after forecast cutoff')
        if h.gp<=0 or h.minutes<=0 or h.possessions<=0 or h.points<0:
            raise ValueError('invalid history denominator or count')
        if not all(math.isfinite(x) for x in [h.gp,h.minutes,h.points,h.possessions]):
            raise ValueError('non-finite history')

def summarize(history, target):
    if not history:return None
    history=sorted(history,key=lambda x:x.season)
    w=[(h.season-target+6)*h.gp for h in history]
    total=sum(w);a=[x/total for x in w];sum_a2=sum(x*x for x in a)
    neff=1/sum_a2;df=max(0.0,neff-1)
    mpg=[h.minutes/h.gp for h in history]
    rate=[math.log1p(100*h.points/h.possessions) for h in history]
    lm=[math.log1p(x) for x in mpg]
    def variance(x):
        if len(x)<2:return None
        mu=sum(v*z for v,z in zip(a,x))
        return sum(v*(z-mu)**2 for v,z in zip(a,x))/(1-sum_a2)
    last=history[-1]
    return {'player_id':last.player_id,'n_seasons':len(history),'effective_seasons':neff,'df':df,
        'base_mpg':sum(v*z for v,z in zip(a,mpg)),'rate_variance':variance(rate),'mpg_variance':variance(lm),
        'last_season':last.season,'position':pos(last.position),'player_kind':last.player_kind,
        'season_inputs':[asdict(h) for h in history]}

def quantile(values, probability):
    x=sorted(values);at=(len(x)-1)*probability;i=math.floor(at);f=at-i
    return x[i]*(1-f)+x[min(i+1,len(x)-1)]*f

def reference_grade(score, reference, forecast, p):
    if reference is None:return 'UNCALIBRATED',None
    if reference['rcr_params_hash']!=parameters_hash(p):raise ValueError('incompatible reference parameters')
    records=reference['rows']
    for r in records:
        if r['target_season']>=forecast.target_season or r['max_input_season']>=r['target_season']:
            raise ValueError('future or leaked reference row')
        if not math.isfinite(r['score']) or not 0<=r['score']<=1:raise ValueError('invalid reference score')
    if len(records)<p.min_reference_rows or len(set(r['target_season'] for r in records))<p.min_reference_seasons:
        return 'UNCALIBRATED',None
    q20=quantile([r['score'] for r in records],.2);q75=quantile([r['score'] for r in records],.75)
    if q20>=q75:return 'UNCALIBRATED',None
    grade='ROBUST_RELATIVE' if score>=q75 else ('FRAGILE_RELATIVE' if score<q20 else 'NORMAL_RELATIVE')
    return grade,{'q20':q20,'q75':q75,'reference_rows':len(records),'method':'linear empirical quantile'}

def assess(history, forecast, p=Params(), reference=None):
    validate(history,forecast,p)
    grouped={}
    for h in history:grouped.setdefault(h.player_id,[]).append(h)
    summaries={pid:summarize(h,forecast.target_season) for pid,h in grouped.items()}
    own=summaries.get(forecast.player_id)
    out={'version':VERSION,'status':'RESEARCH_ONLY','player_id':forecast.player_id,
        'score':None,'grade':'INSUFFICIENT_HISTORY','forecast':asdict(forecast),'rcr_params':asdict(p),
        'rcr_params_hash':parameters_hash(p),'history':own,'point_prediction_changed':False,'interval':None,
        'interval_status':'NOT_CALIBRATED','limitations':['NOT_A_PROBABILITY','NO_CLAIM_OF_CAUSAL_ROLE_SHOCK_DETECTION','NO_VALIDATED_ERROR_REDUCTION']}
    if own is None or own['n_seasons']<2:return out
    if own['last_season']!=forecast.target_season-1:
        out['grade']='STALE_HISTORY';return out
    eligible=[s for pid,s in summaries.items() if pid!=forecast.player_id and s['n_seasons']>=2]
    pools=[('POSITION_KIND',[s for s in eligible if s['position']==own['position'] and s['player_kind']==own['player_kind']]),
           ('KIND',[s for s in eligible if s['player_kind']==own['player_kind']]),('LEAGUE',eligible)]
    selected=next(((name,pool) for name,pool in pools if len(pool)>=p.min_pool_players),None)
    if selected is None:
        out['grade']='INSUFFICIENT_POOL';return out
    pool_name,pool=selected;total_df=sum(s['df'] for s in pool)
    prior_rate=sum(s['df']*s['rate_variance'] for s in pool)/total_df
    prior_mpg=sum(s['df']*s['mpg_variance'] for s in pool)/total_df
    w=own['df']/(own['df']+p.prior_df)
    vr=w*own['rate_variance']+(1-w)*prior_rate
    vm=w*own['mpg_variance']+(1-w)*prior_mpg
    # Additive role shock still contributes when historical rate variance is zero.
    signed_shift=math.log((forecast.projected_mpg+p.mpg_offset)/(own['base_mpg']+p.mpg_offset))
    severity=p.rate_weight*math.sqrt(vr)+p.mpg_weight*math.sqrt(vm)+p.shift_weight*abs(signed_shift)
    score=math.exp(-severity);grade,thresholds=reference_grade(score,reference,forecast,p)
    out.update(score=score,grade=grade,thresholds=thresholds,components={'rate_sd_log':math.sqrt(vr),'mpg_sd_log':math.sqrt(vm),
        'signed_log_mpg_shift':signed_shift,'absolute_log_mpg_shift':abs(signed_shift),'severity':severity,
        'player_variance_weight':w,'pool_level':pool_name,'pool_players_excluding_subject':len(pool),'prior_rate_variance':prior_rate,'prior_mpg_variance':prior_mpg})
    return out

def run_examples():
    root=Path(__file__).resolve().parents[1];out=root/'output/rcr';out.mkdir(parents=True,exist_ok=True)
    report=json.loads((root/'output/audit/backtest_reproduced.json').read_text(encoding='utf-8'))
    c=sqlite3.connect((root/'tmp/audit_snapshot/kbl_analytics.db').as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    query='''SELECT b.player_id,b.season,b.game_date,b.minutes_played,b.points,
        t.estimated_poss,t.total_minutes,i.position,i.player_kind
        FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id)
        JOIN player_game_info i USING(game_id,player_id)
        WHERE b.season>=? AND b.season<? AND b.minutes_played>0
        ORDER BY b.game_date,b.game_id,b.player_id'''
    h={};target=report['target_season']
    for r in c.execute(query,(target-3,target)):
        key=(r['player_id'],r['season'])
        if key not in h:h[key]={'player_id':r['player_id'],'season':r['season'],'gp':0,'minutes':0.,'points':0.,'possessions':0.}
        v=h[key];v['gp']+=1;v['minutes']+=r['minutes_played'];v['points']+=r['points']
        v['possessions']+=r['estimated_poss']*r['minutes_played']/(r['total_minutes']/5)
        v.update(last_game_date=r['game_date'],position=r['position'],player_kind=r['player_kind'])
    history=[History(**r) for r in h.values()]
    complete=tuple(r['season'] for r in c.execute('SELECT season FROM seasons WHERE complete=1 AND season>=? AND season<?',(target-3,target)))
    # Only identity and frozen projections cross the API boundary; no 'actual' values.
    forecasts=[Forecast(player_id=p['player_id'],target_season=target,forecast_cutoff=report['forecast_cutoff'][:10],
        projected_mpg=p['predictions']['marcel']['mpg'],max_input_season=max(report['training_seasons']),
        model_version=report['model_version'],params_hash=report['params_sha256'],complete_training_seasons=complete) for p in report['players']]
    results=[assess(history,f) for f in forecasts]
    result={'version':VERSION,'parameters_are_unvalidated_design_defaults':True,'reference_available':False,
        'grade_counts':dict(Counter(x['grade'] for x in results)),'players':results}
    (out/'rcr_diagnostics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({'counts':result['grade_counts'],'examples':[{k:x[k] for k in ['player_id','score','grade','components'] if k in x}
        for x in results if x['player_id'] in ['291580','290763','290381','291488']]},ensure_ascii=False,indent=2))

if __name__=='__main__':run_examples()
