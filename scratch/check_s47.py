import os, json

for root, dirs, files in os.walk('data/raw/requests'):
    for f in files:
        if f.endswith('.json'):
            p = os.path.join(root, f)
            with open(p, 'r', encoding='utf-8') as jf:
                d = json.load(jf)
                u = d.get('url', '')
                if u.endswith('/match/S47G01N4/player-stat'):
                    obj_path = d.get('path')
                    with open(obj_path, 'r', encoding='utf-8') as of:
                        players = json.load(of)
                        t60_players = [p for p in players if p['player']['tcode'] == '60']
                        tot_pts = sum(p['records']['score'] for p in t60_players)
                        tot_fg = sum(p['records']['fg'] for p in t60_players)
                        tot_3p = sum(p['records']['threep'] for p in t60_players)
                        tot_ft = sum(p['records']['ft'] for p in t60_players)
                        print(f'Team 60 players sum: pts={tot_pts}, fg2={tot_fg}, 3p={tot_3p}, ft={tot_ft}')
                        for p in t60_players:
                            r = p['records']
                            calc = r['fg']*2 + r['threep']*3 + r['ft']
                            print(f"{p['player']['pname']} ({p['player']['pcode']}): score={r['score']}, calc={calc}, fg={r['fg']}, 3p={r['threep']}, ft={r['ft']}")
