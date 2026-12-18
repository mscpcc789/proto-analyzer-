"""경기별 분석: 내 확률 vs 배당 확률, 엣지, 기대값.

프로토 농구 승패 표기: '승' = 홈팀 승, '패' = 홈팀 패(=원정팀 승).
"""
from datetime import datetime, timedelta

import pandas as pd

import config


def window(now: datetime) -> tuple[datetime, datetime]:
    """추천 후보 시간대: 지금(KST) 이후 ~ 다음 날 23:59:59 (KST)."""
    now = now.astimezone(config.KST)
    end = (now + timedelta(days=1)).replace(hour=23, minute=59, second=59, microsecond=0)
    return now, end


def analyze(items: list[dict], now: datetime) -> pd.DataFrame:
    """items: 경기별 dict (no, league, start_kst, home_kr, away_kr, home, away,
    odds_home, odds_away, p_home[None 가능], note).
    → 선택(승/패)별 1행씩의 분석표."""
    w_start, w_end = window(now)
    rows = []
    for g in items:
        st = g["start_kst"]
        if st is None:
            status = "시간없음"
        elif st <= w_start:
            status = "이미시작"
        elif st > w_end:
            status = "기간밖"
        else:
            status = "후보"
        key = f"{g['league']}|{st:%Y-%m-%d %H:%M}|{g['home']}|{g['away']}" if st else f"{g['league']}|{g['no']}"
        for side in ("승", "패"):
            odds = g["odds_home"] if side == "승" else g["odds_away"]
            p = None if g["p_home"] is None else (g["p_home"] if side == "승" else 1 - g["p_home"])
            implied = 1 / odds if odds > 0 else None
            pick_team = g["home_kr"] if side == "승" else g["away_kr"]
            rows.append({
                "game_key": key, "번호": g["no"], "리그": g["league"],
                "시작(KST)": st.strftime("%m-%d %H:%M") if st else "?",
                "start_kst": st.isoformat() if st else "",
                "홈": g["home_kr"], "원정": g["away_kr"], "home": g["home"], "away": g["away"],
                "선택": side, "선택팀": pick_team,
                "내확률": p, "배당": odds, "배당확률": implied,
                "엣지": None if p is None else p - implied,
                "EV": None if p is None else p * odds - 1,
                "가치경기": "" if p is None else ("★가치" if p * odds - 1 > 0 else ""),
                "상태": status, "비고": g.get("note", ""),
            })
    return pd.DataFrame(rows)
