"""Rolling, multi-season descriptive validation of the research-only RCR score.

Targets 2023, 2024 and 2025 use three preceding complete seasons.  The Go
backtests are run separately and this script joins their forecasts to the
historical RCR reference implementation.  No RCR parameters are fitted here.
"""
from pathlib import Path
import hashlib, importlib.util, json, math, sqlite3, statistics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/research_restart"
TMP = ROOT / "tmp/multiseason_rcr"
DB = ROOT / "kbl_analytics.db"
PARAMS = ROOT / "configs/projection_params.json"

def sha256(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def load_rcr_reference():
    spec = importlib.util.spec_from_file_location("rcr_reference", ROOT / "tools/rcr_reference.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def ranks(values):
    order = sorted(range(len(values)), key=lambda i: (values[i], i)); out=[0.0]*len(values); i=0
    while i < len(order):
        j=i+1
        while j<len(order) and values[order[j]]==values[order[i]]: j+=1
        rank=(i+1+j)/2.0
        for k in order[i:j]: out[k]=rank
        i=j
    return out

def pearson(x,y):
    mx,my=statistics.fmean(x),statistics.fmean(y)
    den=math.sqrt(sum((a-mx)**2 for a in x)*sum((b-my)**2 for b in y))
    return sum((a-mx)*(b-my) for a,b in zip(x,y))/den if den else 0.0

def spearman(x,y): return pearson(ranks(x),ranks(y))

def auc(labels,signal):
    pos=[i for i,v in enumerate(labels) if v]; neg=[i for i,v in enumerate(labels) if not v]
    if not pos or not neg:return None
    r=ranks(signal); u=sum(r[i] for i in pos)-len(pos)*(len(pos)+1)/2
    return u/(len(pos)*len(neg))

def metric(rows, signal_name, signal, outcome, fold_field=None):
    y=[r[outcome] for r in rows]; k=max(1,math.ceil(len(rows)*.2)); threshold=sorted(y,reverse=True)[k-1]
    labels=[v>=threshold for v in y]; order=sorted(range(len(rows)),key=lambda i:(-signal[i],i)); top=order[:k]
    pos=sum(labels); top_pos=sum(labels[i] for i in top); base=statistics.fmean(y); top_mean=statistics.fmean(y[i] for i in top)
    return {'signal':signal_name,'outcome':outcome,'n':len(rows),'top_k':k,
        'spearman_rho':spearman(signal,y),'auroc_top20_label':auc(labels,signal),
        'precision_at_top20':top_pos/k,'recall_at_top20':top_pos/pos if pos else None,
        'top20_mean_absolute_error':top_mean,'overall_mean_absolute_error':base,
        'top20_lift':top_mean/base if base else None}

def build_history(conn, years):
    q='''SELECT b.player_id,b.season,b.game_date,b.minutes_played,b.points,
        t.estimated_poss,t.total_minutes,i.position,i.player_kind
        FROM player_game_box_scores b JOIN team_game_box_scores t USING(game_id,team_id)
        JOIN player_game_info i USING(game_id,player_id)
        WHERE b.season IN (%s) AND b.minutes_played>0
        ORDER BY b.game_date,b.game_id,b.player_id''' % ','.join('?'*len(years))
    grouped={}
    for r in conn.execute(q,years):
        key=(r['player_id'],r['season'])
        v=grouped.setdefault(key,{'player_id':r['player_id'],'season':r['season'],'gp':0,'minutes':0.,'points':0.,'possessions':0.,'last_game_date':r['game_date'],'position':r['position'],'player_kind':r['player_kind']})
        v['gp']+=1; v['minutes']+=r['minutes_played']; v['points']+=r['points']; v['possessions']+=r['estimated_poss']*r['minutes_played']/(r['total_minutes']/5)
        v['last_game_date']=r['game_date']; v['position']=r['position']; v['player_kind']=r['player_kind']
    return grouped

def run():
    ref=load_rcr_reference(); conn=sqlite3.connect(DB); conn.row_factory=sqlite3.Row
    all_rows=[]; fold_summaries=[]
    for target in [2023,2024,2025]:
        report=json.loads((TMP/f'backtest_{target}_current.json' if target==2025 else TMP/f'backtest_{target}.json').read_text(encoding='utf-8'))
        history=build_history(conn,list(range(target-3,target)))
        all_histories=[ref.History(**h) for h in history.values()]
        paired=[]; assessed=0
        for p in report['players']:
            pid=p['player_id']; hist=[]
            for y in range(target-3,target):
                h=history.get((pid,y))
                if h:
                    hist.append(ref.History(**h))
            pred=p['predictions']['marcel']['mpg']; params=ref.Params()
            forecast=ref.Forecast(pid,target,f'{target}-10-01',pred,target-1,'marcel-kbl-v2.0-holdout',ref.parameters_hash(params),tuple(range(target-3,target)))
            # assess() needs the complete training pool to compute the
            # position/kind prior; the subject history is selected internally.
            a=ref.assess(all_histories,forecast,params,None); assessed+=1
            if p['actual']['gp']<=0 or a['score'] is None: continue
            paired.append({'target_season':target,'player_id':pid,'score':a['score'],'H':a['components']['severity'],
                'absolute_ppg_error':abs(p['predictions']['marcel']['ppg']-p['actual']['ppg']),
                'absolute_mpg_error':abs(p['predictions']['marcel']['mpg']-p['actual']['mpg']),
                'training_gp':sum(h.gp for h in hist),'effective_seasons':a['history']['effective_seasons'],
                'rate_variance':a['history']['rate_variance'],'mpg_variance':a['history']['mpg_variance'],
                'grade':a['grade']})
        fold_summaries.append({'target_season':target,'training_seasons':list(range(target-3,target)),
            'backtest_players':len(report['players']),'assessed_players':assessed,'paired_score_and_actual_n':len(paired),
            'design_exposed':target==2025,'rows':paired})
        all_rows.extend(paired)
    conn.close()
    signals={
        'RCR_score_risk':lambda r:-r['score'],
        'history_volume_risk':lambda r:1/math.sqrt(max(r['training_gp'],1)),
        'effective_seasons_risk':lambda r:1/math.sqrt(max(r['effective_seasons'],1e-9)),
        'rate_variance_risk':lambda r:math.sqrt(max(r['rate_variance'],0)),
        'mpg_variance_risk':lambda r:math.sqrt(max(r['mpg_variance'],0)),
    }
    outcomes=['absolute_ppg_error','absolute_mpg_error']
    pooled=[metric(all_rows,n,[f(r) for r in all_rows],o) for o in outcomes for n,f in signals.items()]
    by_fold=[]
    for f in fold_summaries:
        rows=f['rows']; f['metrics']=[metric(rows,n,[fn(r) for r in rows],o) for o in outcomes for n,fn in signals.items()]
        by_fold.append({k:v for k,v in f.items() if k!='rows'})
    result={'benchmark_version':'rcr-multiseason-rolling-descriptive-v1','scope':'Three rolling retrospective evaluations; no fitted RCR parameters; 2025 is design-exposed','database':str(DB.relative_to(ROOT)),'database_sha256':sha256(DB),'parameter_file_sha256':sha256(PARAMS),'target_seasons':[2023,2024,2025],'pooled_n':len(all_rows),'pooled_metrics':pooled,'folds':by_fold,'limitations':['Historical vintage availability is not verified; results are retrospective corrected-snapshot evaluations.','2025 outcomes informed the current RCR design and is not an independent final holdout.','Top-20% labels are defined within each pooled or fold sample for descriptive ranking only.','No Game Score-based signal is included yet.','No RCR k or threshold was fitted or changed.'],'rows':all_rows}
    (OUT/'rcr_multiseason_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    md=['# 다중 시즌 RCR 검증 결과','', '2023·2024·2025 평가 시즌을 각각 직전 3개 시즌으로 학습하는 시간 순 구조로 재실행했다. RCR 파라미터는 고정했고, 현재 자료는 사후 정정 스냅샷이므로 연구용 결과다.', '', '## 평가 설계','', '| 평가 시즌 | 학습 시즌 | RCR 점수·실제 오차 쌍 | 설계 노출 여부 |','|---:|---|---:|---|']
    for f in fold_summaries: md.append(f"| {f['target_season']} | {','.join(map(str,f['training_seasons']))} | {f['paired_score_and_actual_n']} | {'예' if f['design_exposed'] else '아니오'} |")
    md += ['', '## 누적 결과', '', '| 오차 | 신호 | Spearman rho | AUROC | Precision@20 | Recall@20 | Top20 MAE | 전체 MAE | Lift |','|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for m in pooled: md.append(f"| {m['outcome']} | {m['signal']} | {m['spearman_rho']:+.3f} | {m['auroc_top20_label']:.3f} | {m['precision_at_top20']:.3f} | {m['recall_at_top20']:.3f} | {m['top20_mean_absolute_error']:.3f} | {m['overall_mean_absolute_error']:.3f} | {m['top20_lift']:.3f} |")
    md += ['', '## 해석', '', '누적 평가에서 RCR이 단순 표본 크기나 변동성 기준을 일관되게 능가하는지 확인하는 것이 목적이다. 현재 결과는 RCR k 조정이나 자동 보정을 정당화하는 근거가 아니다. 2025 평가는 설계에 사용된 시즌이므로 독립 검증으로 취급하지 않는다.', '', '다음 단계는 평가 시즌별 Game Score/40 후보를 같은 표본에 연결하고, 평가 시즌을 보지 않은 파라미터 선택과 독립 시즌 검증을 분리하는 것이다.', '']
    (OUT/'rcr_multiseason_validation.md').write_text('\n'.join(md),encoding='utf-8')
    print(json.dumps({'pooled_n':len(all_rows),'folds':[(f['target_season'],f['paired_score_and_actual_n']) for f in fold_summaries]},ensure_ascii=False,indent=2))

if __name__=='__main__': run()
