import sqlite3, json

db = sqlite3.connect('kbl_analytics.db')
c = db.cursor()
players = dict(c.execute('SELECT player_id, name FROM players').fetchall())

data = json.load(open('tmp/backtest_2025', encoding='utf-8'))
for p in data['players']:
    p['real_name'] = players.get(p['player_id'], p['name'])

active = [p for p in data['players'] if p['actual']['gp'] >= 10 and p['actual']['mpg'] >= 10]
active.sort(key=lambda p: abs(p['actual']['ppg'] - p['predictions']['marcel']['ppg']))

out = []
out.append("=== TOP 10 ACCURATE (PPG) ===")
for p in active[:10]:
    act = p['actual']
    m = p['predictions']['marcel']
    c_pred = p['predictions']['carryover']
    err_m = abs(act['ppg'] - m['ppg'])
    err_c = abs(act['ppg'] - c_pred['ppg'])
    out.append(f"{p['real_name']} ({p['player_id']}): Actual={act['ppg']:.2f}, Marcel={m['ppg']:.2f} (Err:{err_m:.2f}), Carry={c_pred['ppg']:.2f} (Err:{err_c:.2f}) | MPG act={act['mpg']:.1f}, pred={m['mpg']:.1f}")

star_ids = ['291244', '291085', '291511', '291492', '290407', '291206', '291322', '291688', '291008', '290993', '291699', '291667']
out.append("\n=== STAR PLAYERS ===")
for sid in star_ids:
    matches = [p for p in data['players'] if p['player_id'] == sid]
    if matches:
        p = matches[0]
        act = p['actual']
        m = p['predictions']['marcel']
        c_pred = p['predictions']['carryover']
        out.append(f"{p['real_name']} ({sid}): Actual PPG={act['ppg']:.1f}, RPG={act['rpg']:.1f}, APG={act['apg']:.1f}, MPG={act['mpg']:.1f} | Marcel PPG={m['ppg']:.1f}, RPG={m['rpg']:.1f}, APG={m['apg']:.1f}, MPG={m['mpg']:.1f} | Carryover PPG={c_pred['ppg']:.1f}")

with open('scratch/names_output.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print("Saved to scratch/names_output.txt")
