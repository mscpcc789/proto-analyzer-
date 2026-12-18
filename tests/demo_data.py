"""오프라인 테스트용 가짜 경기 데이터 생성기 (실제 데이터 아님!)."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

NBA_TEAMS = ["ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW", "HOU", "IND",
             "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK", "OKC", "ORL", "PHI", "PHX",
             "POR", "SAC", "SAS", "TOR", "UTA", "WAS"]
KBL_TEAMS = ["SK", "LG", "현대모비스", "KT", "정관장", "소노", "DB", "KCC", "가스공사", "삼성"]


def make(teams, seasons, per_day, n_games, last_day=None, seed=0, hfa=2.5):
    rng = np.random.default_rng(seed)
    strength = {t: rng.normal(0, 5) for t in teams}
    rows = []
    for s in seasons:
        y = int(s[:4])
        d = date(y, 10, 20)
        end = last_day if (last_day and s == seasons[-1]) else None
        for t in teams:
            strength[t] = 0.7 * strength[t] + rng.normal(0, 3)
        k = 0
        while k < n_games:
            if end and d > end:
                break
            order = rng.permutation(teams)
            for i in range(0, min(per_day * 2, len(order)) - 1, 2):
                h, a = order[i], order[i + 1]
                mu = strength[h] - strength[a] + hfa
                m = int(round(rng.normal(mu, 12))) or 1
                base = int(rng.normal(108, 8))
                rows.append({"game_id": f"{s}-{k}", "season": s, "date": d.isoformat(),
                             "home": h, "away": a, "home_pts": base + max(m, 0),
                             "away_pts": base + max(-m, 0)})
                k += 1
            d += timedelta(days=1)
    return pd.DataFrame(rows)
