import sqlite3

conn = sqlite3.connect('kbl_analytics.db')
cur = conn.cursor()
cur.execute('SELECT count(*), count(case when birth_date != "" then 1 end) FROM players;')
print('Players total and with birthdate:', cur.fetchone())

cur.execute('SELECT count(*) FROM player_game_box_scores;')
print('Total player game box scores:', cur.fetchone())

cur.execute('SELECT count(*) FROM team_game_box_scores;')
print('Total team game box scores:', cur.fetchone())

cur.execute('SELECT count(*) FROM games;')
print('Total games:', cur.fetchone())

cur.execute('SELECT count(*) FROM box_score_record_versions;')
print('Total record versions:', cur.fetchone())
