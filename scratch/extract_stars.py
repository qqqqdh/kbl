import json

data = json.load(open('tmp/backtest_2025', encoding='utf-8'))
p_dict = {p['player_id']: p for p in data['players']}

target_stars = [
    ('291085', '허훈 (KT)'),
    ('290776', '허웅 (KCC)'),
    ('291511', '이선 알바노 (DB)'),
    ('291488', '이정현 (소노)'),
    ('291248', '자밀 워니 (SK)'),
    ('291432', '아셈 마레이 (LG)'),
    ('291492', '하윤기 (KT)'),
    ('290407', '김선형 (SK)'),
    ('291640', '유기상 (LG)'),
    ('290993', '최준용 (KCC)'),
    ('291008', '박지훈 (정관장)'),
    ('291699', '칼 타마요 (LG)'),
    ('290661', '문성곤 (KT)'),
    ('291667', '문정현 (KT)'),
]

lines = []
for pid, name in target_stars:
    if pid in p_dict:
        p = p_dict[pid]
        act = p['actual']
        m = p['predictions']['marcel']
        c_pred = p['predictions']['carryover']
        lines.append(f"{name} [{pid}]:")
        lines.append(f"  GP: 실제 {act['gp']}경기 | Marcel {m['gp']:.1f}경기 | Carry {c_pred['gp']}경기")
        lines.append(f"  MPG: 실제 {act['mpg']:.1f}분 | Marcel {m['mpg']:.1f}분 | Carry {c_pred['mpg']:.1f}분")
        lines.append(f"  PPG: 실제 {act['ppg']:.2f}점 | Marcel {m['ppg']:.2f}점 (오차 {abs(act['ppg']-m['ppg']):.2f}점) | Carry {c_pred['ppg']:.2f}점 (오차 {abs(act['ppg']-c_pred['ppg']):.2f}점)")
        lines.append(f"  RPG: 실제 {act['rpg']:.2f}개 | Marcel {m['rpg']:.2f}개 | Carry {c_pred['rpg']:.2f}개")
        lines.append(f"  APG: 실제 {act['apg']:.2f}개 | Marcel {m['apg']:.2f}개 | Carry {c_pred['apg']:.2f}개")
        lines.append(f"  3PM: 실제 {act['3pm']:.2f}개 | Marcel {m['3pm']:.2f}개 | Carry {c_pred['3pm']:.2f}개")
        lines.append(f"  총득점: 실제 {act['total_pts']}점 | Marcel {m['total_pts']:.1f}점 | Carry {c_pred['total_pts']}점")

with open('scratch/stars_comparison.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print("Saved scratch/stars_comparison.txt")
