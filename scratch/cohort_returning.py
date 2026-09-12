import json, sqlite3

db = sqlite3.connect('kbl_analytics.db')
c = db.cursor()
data = json.load(open('tmp/backtest_2025', encoding='utf-8'))

players = dict(c.execute('SELECT player_id, birth_date FROM players').fetchall())
positions = dict(c.execute('SELECT player_id, position FROM player_game_info GROUP BY player_id').fetchall())

returning_cohort = [p for p in data['players'] if p['actual']['gp'] > 0]
print(f"Evaluated Returning Cohort: N={len(returning_cohort)}")

def eval_group(group_name, p_list):
    if not p_list:
        return
    n = len(p_list)
    mae_ppg_m = sum(abs(p['actual']['ppg'] - p['predictions']['marcel']['ppg']) for p in p_list) / n
    rmse_ppg_m = (sum((p['actual']['ppg'] - p['predictions']['marcel']['ppg'])**2 for p in p_list) / n) ** 0.5
    mae_ppg_c = sum(abs(p['actual']['ppg'] - p['predictions']['carryover']['ppg']) for p in p_list) / n
    rmse_ppg_c = (sum((p['actual']['ppg'] - p['predictions']['carryover']['ppg'])**2 for p in p_list) / n) ** 0.5
    imp = (mae_ppg_c - mae_ppg_m) / mae_ppg_c * 100 if mae_ppg_c > 0 else 0
    print(f"{group_name:25} | N={n:3} | Marcel MAE={mae_ppg_m:.3f} (R:{rmse_ppg_m:.3f}) | Carry MAE={mae_ppg_c:.3f} (R:{rmse_ppg_c:.3f}) | 개선율={imp:+.2f}%")

print("=== 연령대별 분석 (실제 출전 146명) ===")
young = []
prime = []
vet = []
for p in returning_cohort:
    b = players.get(p['player_id'], '')
    if b:
        birth_year = int(b[:4])
        age = 2025 - birth_year
        if age <= 26:
            young.append(p)
        elif age <= 31:
            prime.append(p)
        else:
            vet.append(p)

eval_group("청년/유망주 (<=26세)", young)
eval_group("전성기 (27~31세)", prime)
eval_group("베테랑 (>=32세)", vet)

print("\n=== 출전시간 그룹별 분석 (예측 MPG 기준) ===")
starter = [p for p in returning_cohort if p['predictions']['marcel']['mpg'] >= 25]
rotation = [p for p in returning_cohort if 15 <= p['predictions']['marcel']['mpg'] < 25]
bench = [p for p in returning_cohort if p['predictions']['marcel']['mpg'] < 15]

eval_group("주전 그룹 (MPG >= 25)", starter)
eval_group("로테이션 그룹 (15 <= MPG < 25)", rotation)
eval_group("벤치 그룹 (MPG < 15)", bench)

print("\n=== 포지션별 분석 ===")
g_list = [p for p in returning_cohort if positions.get(p['player_id'], '') == 'GD']
f_list = [p for p in returning_cohort if positions.get(p['player_id'], '') == 'FD']
c_list = [p for p in returning_cohort if positions.get(p['player_id'], '') == 'CT']

eval_group("가드 (Guard, GD)", g_list)
eval_group("포워드 (Forward, FD)", f_list)
eval_group("센터 (Center, CT)", c_list)
