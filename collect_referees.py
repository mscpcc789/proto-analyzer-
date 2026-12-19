"""NBA 과거 심판 기록을 한 번에 모두 받기 (처음 한 번, 수십 분 걸림): python collect_referees.py
평소에는 run_daily.py 가 한 번에 일부씩 알아서 채운다."""
from sports.kbl import collector as kbl
from sports.nba import collector as nba

g = nba.load_games(update=True)
if len(g):
    r = nba.load_referees(g["game_id"], update=True, max_new=None)
    print(f"NBA 심판 기록: {len(r)}경기")
k = kbl.load_games(update=True)
if len(k):
    r = kbl.load_referees(k["game_id"], update=True)
    print(f"KBL 심판 기록: {len(r)}경기")
