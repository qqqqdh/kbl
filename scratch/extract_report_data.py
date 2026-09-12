import json, sqlite3

data = json.load(open('tmp/backtest_2025', encoding='utf-8'))
db = sqlite3.connect('kbl_analytics.db')
c = db.cursor()

models = ['carryover', 'mean_3yr', 'naive_marcel', 'marcel']
metrics = ['ppg', 'rpg', 'apg', 'spg', 'bpg', '3pm', 'mpg', 'gp', 'total_pts']

print("=== MODEL COMPARISON TABLE ===")
for m in metrics:
    row = [m.upper()]
    for mod in models:
        mae = data['models'][mod]['metrics'][m]['mae']
        rmse = data['models'][mod]['metrics'][m]['rmse']
        row.append(f"{mae:.3f} (R:{rmse:.3f})")
    print(" | ".join(row))

print("\n=== IMPROVEMENT VS CARRYOVER ===")
for mod in ['mean_3yr', 'naive_marcel', 'marcel']:
    p_imp = data['models'][mod].get('ppg_improvement_vs_carryover_pct', 0)
    print(f"{mod}: PPG improvement vs carryover = {p_imp:.2f}%")

active_returning = [p for p in data['players'] if p['actual']['gp'] >= 10 and p['actual']['mpg'] >= 10]
print(f"\nActive returning players (GP>=10, MPG>=10): {len(active_returning)}")

active_returning.sort(key=lambda p: abs(p['actual']['ppg'] - p['predictions']['marcel']['ppg']))
print("\n=== TOP 10 MOST ACCURATE MARCEL PREDICTIONS (PPG) ===")
for p in active_returning[:10]:
    act = p['actual']
    m = p['predictions']['marcel']
    c_pred = p['predictions']['carryover']
    err_m = abs(act['ppg'] - m['ppg'])
    err_c = abs(act['ppg'] - c_pred['ppg'])
    print(f"{p['name']} ({p['player_id']}): Actual={act['ppg']:.2f}, Marcel={m['ppg']:.2f} (Err:{err_m:.2f}), Carry={c_pred['ppg']:.2f} (Err:{err_c:.2f}) | MPG {act['mpg']:.1f} vs {m['mpg']:.1f}")

print("\n=== TOP 5 BIGGEST DEVIATIONS (Outliers) ===")
for p in active_returning[-5:]:
    act = p['actual']
    m = p['predictions']['marcel']
    c_pred = p['predictions']['carryover']
    err_m = abs(act['ppg'] - m['ppg'])
    err_c = abs(act['ppg'] - c_pred['ppg'])
    print(f"{p['name']} ({p['player_id']}): Actual={act['ppg']:.2f}, Marcel={m['ppg']:.2f} (Err:{err_m:.2f}), Carry={c_pred['ppg']:.2f} (Err:{err_c:.2f}) | Flags: {p['flags']}")

star_names = ['이선 알바노', '허훈', '이정현', '하윤기', '김선형', '자밀 워니', '디드릭 로슨', '아셈 마레이', '유기상', '문성곤', '이관희', '전성현', '안영준', '양홍석', '강상재', '원디']
print("\n=== KEY LEAGUE STARS ===")
for p in data['players']:
    if any(s in p['name'] for s in star_names):
        act = p['actual']
        m = p['predictions']['marcel']
        c_pred = p['predictions']['carryover']
        print(f"{p['name']}: GP {act['gp']}(act)/{m['gp']:.1f}(pred) | PPG {act['ppg']:.1f}(act) / {m['ppg']:.1f}(pred) / {c_pred['ppg']:.1f}(carry) | RPG {act['rpg']:.1f}/{m['rpg']:.1f} | APG {act['apg']:.1f}/{m['apg']:.1f}")
