"""Descriptive, design-exposed 2025 RCR check; no fitting or production changes."""
from pathlib import Path
from collections import Counter
import json, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/rcr/exploratory_error_check'
OUT.mkdir(parents=True, exist_ok=True)
rp = ROOT / 'output/rcr/rcr_diagnostics.json'
bp = ROOT / 'output/audit/backtest_reproduced.json'
r = json.loads(rp.read_text(encoding='utf-8'))
b = json.loads(bp.read_text(encoding='utf-8'))
by_id = {p['player_id']: p for p in b['players']}
assert len(by_id) == len(b['players']) == len(r['players'])
assert len({p['player_id'] for p in r['players']}) == len(r['players'])

def ranks(x):
    x = np.asarray(x)
    _, inv, counts = np.unique(x, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    return ((ends - counts + 1 + ends) / 2)[inv]

def rho(x, y):
    return float(np.corrcoef(ranks(x), ranks(y))[0, 1])

rows, active_counts = [], Counter()
for p in r['players']:
    q = by_id[p['player_id']]
    if q['actual']['gp'] <= 0:
        continue  # Per-game actuals undefined for absent players, not zero errors.
    active_counts[p['grade']] += 1
    if p['score'] is None:
        continue
    assert np.isfinite(p['score'])
    rows.append(dict(player_id=p['player_id'], name=q['name'], grade=p['grade'],
        score=p['score'], H=p['components']['severity'], actual_gp=q['actual']['gp'],
        predicted_mpg=q['predictions']['marcel']['mpg'],
        training_gp=sum(h['gp'] for h in p['history']['season_inputs']),
        absolute_ppg_error=abs(q['predictions']['marcel']['ppg']-q['actual']['ppg']),
        absolute_mpg_error=abs(q['predictions']['marcel']['mpg']-q['actual']['mpg'])))

stats = {}
for outcome in ['absolute_ppg_error', 'absolute_mpg_error']:
    stats[outcome] = {feature: rho([x[feature] for x in rows], [x[outcome] for x in rows])
        for feature in ['score', 'H', 'predicted_mpg', 'training_gp']}
score_all = [p['score'] for p in r['players'] if p['score'] is not None]
result = dict(scope='Research reference implementation with archived audit snapshot; not production RCR',
    reference_available=r['reference_available'],
    all_candidates=len(r['players']), all_grade_counts=r['grade_counts'],
    active_returning_players=sum(active_counts.values()), active_grade_counts=dict(active_counts),
    paired_n=len(rows), scoreable_without_target_appearance=len(score_all)-len(rows),
    all_score_range=[min(score_all), max(score_all)],
    paired_score_range=[min(x['score'] for x in rows),max(x['score'] for x in rows)],
    spearman=stats,
    limitations=['2025 outcomes already informed RCR design: exploratory only.',
      'One season; no independent validation or causal/error-reduction claim.',
      'Only players with a score AND positive actual GP; no imputation of missing scores.',
      'Simple correlations do not establish incremental value beyond role/volume.',
      'No significance tests; dependent players and design selection not accounted for.'],
    source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [rp,bp]},
    pairs=rows)
(OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

font_path = 'C:/Windows/Fonts/arial.ttf'
font = ImageFont.truetype(font_path,22)
small = ImageFont.truetype(font_path,18)
title = ImageFont.truetype(font_path,28)
im = Image.new('RGB',(1280,630),'white'); d=ImageDraw.Draw(im)
d.text((38,20),f'RCR score vs actual absolute error | n = {len(rows)}',fill='#162438',font=title)
d.text((38,62),'2025 season: exploratory, already used in design; no independent validation',fill='#526173',font=small)
for j,(key,label) in enumerate([('absolute_ppg_error','PPG absolute error'),('absolute_mpg_error','MPG absolute error')]):
    left=80+j*630; top=170; width=500; height=330
    xmin=.1; xmax=.6
    ymax=float(np.ceil(max(x[key] for x in rows)/2)*2)
    d.text((left,112),f'{label} | Spearman rho = {stats[key]["score"]:+.3f}',font=font,fill='#162438')
    for k in range(5):
        y=top+height-height*k/4
        d.line((left,y,left+width,y),fill='#e3e8ef')
        d.text((left-45,y-10),f'{ymax*k/4:g}',font=small,fill='#526173')
    d.line((left,top,left,top+height,left+width,top+height),fill='#526173',width=2)
    for k in range(6):
        value=.1+k*.1; x=left+(value-xmin)/(xmax-xmin)*width
        d.text((x-14,top+height+12),f'{value:.1f}',font=small,fill='#526173')
    for row in rows:
        x=left+(row['score']-xmin)/(xmax-xmin)*width; y=top+height-row[key]/ymax*height
        d.ellipse((x-4,y-4,x+4,y+4),fill='#227eae',outline='white')
    d.text((left+110,top+height+48),'RCR score (higher = intended safer)',font=small,fill='#526173')
d.text((38,592),'Missing scores and GP=0 excluded. Same calibration status does not imply the same score.',font=small,fill='#526173')
im.save(OUT/'scatter.png')
print(json.dumps({k:v for k,v in result.items() if k!='pairs'},ensure_ascii=False,indent=2))
