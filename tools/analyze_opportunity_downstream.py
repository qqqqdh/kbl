"""Fixed-model downstream test. Run with Python; writes only its research folder."""
from datetime import datetime, timezone
import json
import math
import numpy as np
import analyze_opportunity_parsimony as prior

ROOT = prior.ROOT
OUT = ROOT / 'output/research_restart/opportunity_downstream'
MODELS = ['baseline', 'simple', 'full']
TARGETS = ['gp', 'minutes', 'points']
PAIRS = [('full', 'simple'), ('full', 'baseline'), ('simple', 'baseline')]
B, SEED = 1000, 20260921


def totals(rows, probabilities):
    base = np.array([[r['baseline']['gp'],
                      r['baseline']['gp'] * r['baseline']['mpg'],
                      r['baseline']['gp'] * r['baseline']['mpg'] * r['baseline']['rate']]
                     for r in rows])
    return {m: probabilities[m][:, None] * base for m in MODELS}


def score(actual, predictions, weights=None):
    out = {}
    for m in MODELS:
        e = predictions[m] - actual
        out[m] = {t: dict(mae=float(np.average(abs(e[:, j]), weights=weights)),
                          rmse=float(np.sqrt(np.average(e[:, j] ** 2, weights=weights))),
                          bias=float(np.average(e[:, j], weights=weights)))
                  for j, t in enumerate(TARGETS)}
    return out


def contrasts(s):
    return {f'{a}-{b}/{t}/{metric}': s[a][t][metric] - s[b][t][metric]
            for a, b in PAIRS for t in TARGETS for metric in ['mae', 'rmse']}


def main():
    paths = [prior.SOURCE, prior.OUT / 'results.json', OUT / 'protocol.md',
             ROOT / 'tools/analyze_opportunity_history.py',
             ROOT / 'tools/analyze_opportunity_parsimony.py', __file__]
    paths = [prior.Path(p) for p in paths]
    hashes = {str(p.relative_to(ROOT)): prior.sha(p) for p in paths}
    old = json.loads((prior.OUT / 'results.json').read_text(encoding='utf-8'))
    source = json.loads(prior.SOURCE.read_text(encoding='utf-8'))
    rows = source['rows']
    assert len(rows) == 1504
    assert len({(r['season'], r['player_id']) for r in rows}) == len(rows)
    assert all(r['max_input_date'] < r['cutoff'][:10] for r in rows)
    evaluation, cache = prior.evaluate(rows)
    test = [r for _, fold in cache for r in fold]
    saved = {(r['season'], r['player_id']): r for r in old['evaluation']['predictions']}
    rr = evaluation['predictions']
    assert len(rr) == len(test) == len(saved) == 906
    reproduction = max(abs(r['p'][m] - saved[r['season'], r['player_id']]['p'][m])
                       for r in rr for m in MODELS)
    assert reproduction < 1e-10
    probabilities = {m: np.array([r['p'][m] for r in rr]) for m in MODELS}
    assert all(np.all((p >= 0) & (p <= 1)) for p in probabilities.values())
    actual = np.array([[r['actual'][t] for t in TARGETS] for r in test])
    predictions = totals(test, probabilities)
    assert np.isfinite(actual).all() and all(np.isfinite(p).all() for p in predictions.values())
    pooled = score(actual, predictions)
    # Independent scalar arithmetic catches axis/weight/target-order mistakes.
    max_scalar_error = 0.
    for m in MODELS:
        for j, t in enumerate(TARGETS):
            errors = [float(predictions[m][i, j] - actual[i, j]) for i in range(len(test))]
            scalar = dict(mae=math.fsum(abs(x) for x in errors) / len(errors),
                          rmse=math.sqrt(math.fsum(x*x for x in errors) / len(errors)),
                          bias=math.fsum(errors) / len(errors))
            max_scalar_error = max(max_scalar_error, *(abs(scalar[k]-pooled[m][t][k]) for k in scalar))
        assert abs(pooled[m]['gp']['mae']-old['evaluation']['pooled']['models'][m]['expected_gp_mae']) < 1e-9
    assert max_scalar_error < 1e-9
    for m, stage in [('baseline', 'baseline'), ('full', 'new_p')]:
        for t in ['minutes', 'points']:
            assert abs(pooled[m][t]['mae']-source['evaluation']['pooled']['stages'][stage][t]['mae']) < 1e-9
    masks = {str(y): np.array([r['season'] == y for r in test]) for y in [2023, 2024, 2025]}
    masks.update({f'without_{y}': np.array([r['season'] != y for r in test]) for y in [2023, 2024, 2025]})
    masks.update({label: np.array([bool(r['actual']['active']) == active for r in test])
                  for label, active in [('active', True), ('inactive', False)]})
    subgroups = {k: dict(n=int(mask.sum()), metrics=score(actual[mask], {m:p[mask] for m,p in predictions.items()}))
                for k, mask in masks.items()}
    ids = sorted({r['player_id'] for r in rows})
    index = {pid:i for i,pid in enumerate(ids)}
    draws = np.random.default_rng(SEED).multinomial(len(ids), np.ones(len(ids))/len(ids), size=B)
    values = {k:[] for k in contrasts(pooled)}
    print('Predictions and scalar metrics verified; refit bootstrap starts.', flush=True)
    for n, draw in enumerate(draws):
        fold_predictions = {m:[] for m in MODELS}
        for train, fold in cache:
            p, _ = prior.predict(train, fold, draw[[index[r['player_id']] for r in train]])
            for m, a in totals(fold, p).items():
                fold_predictions[m].append(a)
        w = draw[[index[r['player_id']] for r in test]]
        s = score(actual, {m:np.concatenate(v) for m,v in fold_predictions.items()}, w)
        for key, value in contrasts(s).items():
            values[key].append(value)
        if (n+1) % 250 == 0:
            print(f'Bootstrap {n+1}/{B}', flush=True)
    intervals = {k:np.quantile(v, [.025, .975]).tolist() for k,v in values.items()}
    key = 'full-simple/points/rmse'
    improved_seasons = sum(subgroups[str(y)]['metrics']['full']['points']['rmse'] <
                           subgroups[str(y)]['metrics']['simple']['points']['rmse'] for y in [2023,2024,2025])
    relative = 1-pooled['full']['points']['rmse']/pooled['simple']['points']['rmse']
    decision = dict(relative_rmse_improvement=relative, ci_upper_negative=intervals[key][1]<0,
                    improved_seasons=improved_seasons,
                    continue_evidence=relative>=.02 and intervals[key][1]<0 and improved_seasons>=2)
    assert all(prior.sha(p) == hashes[str(p.relative_to(ROOT))] for p in paths)
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), input_hashes=hashes,
                  n=len(test), unique_players=len({r['player_id'] for r in test}), pooled=pooled,
                  subgroups=subgroups, differences=contrasts(pooled),
                  bootstrap=dict(draws=B, seed=SEED, ci95=intervals), decision=decision,
                  verification=dict(status='PASS', max_probability_difference=reproduction,
                                    max_scalar_loss_difference=max_scalar_error, input_hashes_unchanged=True),
                  predictions=[dict(season=r['season'], player_id=r['player_id'], actual=r['actual'],
                                    probabilities={m:float(probabilities[m][i]) for m in MODELS},
                                    totals={m:{t:float(predictions[m][i,j]) for j,t in enumerate(TARGETS)} for m in MODELS})
                               for i,r in enumerate(test)])
    (OUT/'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['pooled','decision','verification']}))
    print(json.dumps(intervals))


if __name__ == '__main__':
    main()
