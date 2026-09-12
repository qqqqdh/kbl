import subprocess, json

res = subprocess.run(['.\\kbl.exe', 'standings', '-season', '2026'], capture_output=True, text=True, encoding='utf-8')
data = json.loads(res.stdout)

for t in data['teams']:
    foreigns = [p['player_name'] + f"({p['normalized_mpg']}m, {p['normalized_ppg']}p)" for p in t['roster'] if p.get('player_kind') == '1']
    print(f"{t['team_name']} ({t['team_id']}): Wins={t['projected_wins']}, PPG={t['projected_ppg']}, OppPPG={t['projected_opp_ppg']}, Net={t['projected_net_rating']}, Foreign={foreigns}")
