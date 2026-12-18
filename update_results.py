"""지난 예측 채점 + 성적표만 따로 보고 싶을 때: python update_results.py [--no-fetch]"""
import argparse
from datetime import datetime

import config
from core import display, history
from sports.kbl import collector as kbl
from sports.nba import collector as nba

ap = argparse.ArgumentParser()
ap.add_argument("--no-fetch", action="store_true")
ap.add_argument("--now", help="기준 시각(KST) 강제 지정 (테스트용), 예: '2026-12-20 12:00'")
a = ap.parse_args()
now = (datetime.strptime(a.now, "%Y-%m-%d %H:%M").replace(tzinfo=config.KST)
       if a.now else datetime.now(config.KST))
h = history._read(config.HISTORY_FILE, history.H_COLS)
leagues = set(h["league"].dropna())
data = {lg: c.load_games(update=not a.no_fetch) for lg, c in (("NBA", nba), ("KBL", kbl)) if lg in leagues}
n = history.settle(data, now)
print(f"새로 채점: {n}경기")
for title, df in history.report():
    display.table(df, title)
