"""예측 기록 누적 + 실제 결과 채점.

output/history.csv       경기별 1행 (같은 경기를 다시 분석하면 최신 예측으로 덮어씀)
output/combo_history.csv 추천한 2폴더 조합 (EV 상위 / 확률 상위)
결과 칸(home_pts, away_pts, home_win, pick_hit, model_hit)은 나중에 settle()이 채운다.
"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import config

H_COLS = ["run_at", "game_key", "league", "no", "start_kst", "home_kr", "away_kr", "home", "away",
          "p_home", "odds_home", "odds_away", "ev_home", "ev_away", "pick", "pick_prob",
          "pick_odds", "pick_ev", "value", "home_pts", "away_pts", "home_win", "pick_hit", "model_hit"]
C_COLS = ["run_at", "kind", "rank", "key1", "pick1", "key2", "pick2", "odds", "prob", "ev", "result"]


def _read(path, cols):
    if path.exists():
        df = pd.read_csv(path, dtype={"no": str})
        for c in cols:
            if c not in df.columns:
                df[c] = np.nan
        df = df[cols]
    else:
        df = pd.DataFrame(columns=cols)
    for c in ("result", "pick", "pick1", "pick2", "game_key", "key1", "key2", "start_kst"):
        if c in df.columns:
            df[c] = df[c].astype(object).where(df[c].notna(), "")
    return df


def record(sel: pd.DataFrame, top_ev: pd.DataFrame, top_p: pd.DataFrame, now: datetime):
    run_at = now.isoformat(timespec="seconds")
    rows = []
    for key, g in sel[sel["내확률"].notna()].groupby("game_key", sort=False):
        w, l = g[g["선택"] == "승"].iloc[0], g[g["선택"] == "패"].iloc[0]
        best = w if w["EV"] >= l["EV"] else l
        rows.append({"run_at": run_at, "game_key": key, "league": w["리그"], "no": w["번호"],
                     "start_kst": w["start_kst"], "home_kr": w["홈"], "away_kr": w["원정"],
                     "home": w["home"], "away": w["away"], "p_home": round(w["내확률"], 4),
                     "odds_home": w["배당"], "odds_away": l["배당"],
                     "ev_home": round(w["EV"], 4), "ev_away": round(l["EV"], 4),
                     "pick": best["선택"], "pick_prob": round(best["내확률"], 4),
                     "pick_odds": best["배당"], "pick_ev": round(best["EV"], 4),
                     "value": int(best["EV"] > 0)})
    if rows:
        old = _read(config.HISTORY_FILE, H_COLS)
        new = pd.DataFrame(rows, columns=H_COLS)
        # 이미 채점된 경기는 덮어쓰지 않음
        settled = set(old.loc[old["home_win"].notna(), "game_key"])
        new = new[~new["game_key"].isin(settled)]
        old = old[~old["game_key"].isin(set(new["game_key"]))]
        out = pd.concat([d for d in (old, new) if len(d)], ignore_index=True)
        out.sort_values("start_kst").to_csv(config.HISTORY_FILE, index=False, encoding="utf-8-sig")
    crow = []
    for kind, df in (("EV상위", top_ev), ("확률상위", top_p)):
        for i, r in df.iterrows():
            crow.append({"run_at": run_at, "kind": kind, "rank": i + 1, "key1": r["key1"],
                         "pick1": r["pick1"], "key2": r["key2"], "pick2": r["pick2"],
                         "odds": round(r["합산배당"], 3), "prob": round(r["적중확률"], 4),
                         "ev": round(r["조합EV"], 4), "result": ""})
    if crow:
        old = _read(config.COMBO_HISTORY_FILE, C_COLS)
        new = pd.DataFrame(crow, columns=C_COLS)
        # 같은 날 다시 실행하면 그날(같은 run 날짜) 추천은 최신으로 교체
        day = run_at[:10]
        old = old[~((old["run_at"].astype(str).str[:10] == day) & (old["result"].fillna("") == ""))]
        out = pd.concat([d for d in (old, new) if len(d)], ignore_index=True)
        out.to_csv(config.COMBO_HISTORY_FILE, index=False, encoding="utf-8-sig")


def settle(games_by_league: dict[str, pd.DataFrame], now: datetime, log=print) -> int:
    """경기 데이터에서 실제 결과를 찾아 history 의 빈 결과 칸을 채운다."""
    h = _read(config.HISTORY_FILE, H_COLS)
    if h.empty:
        return 0
    n = 0
    for i, r in h[h["home_win"].isna()].iterrows():
        g = games_by_league.get(r["league"])
        if g is None or g.empty or not r["start_kst"]:
            continue
        st = datetime.fromisoformat(r["start_kst"])
        if st > now:
            continue
        local = st.astimezone(config.LEAGUES[r["league"]]["local_tz"]).date()
        days = {(local + timedelta(days=k)).isoformat() for k in (-1, 0, 1)}
        m = g[(g["home"] == r["home"]) & (g["away"] == r["away"]) & g["date"].isin(days)]
        if m.empty:
            continue
        m = m.iloc[0]
        hw = int(m["home_pts"] > m["away_pts"])
        h.loc[i, ["home_pts", "away_pts", "home_win"]] = [m["home_pts"], m["away_pts"], hw]
        h.loc[i, "pick_hit"] = int((r["pick"] == "승") == bool(hw))
        h.loc[i, "model_hit"] = int((r["p_home"] > 0.5) == bool(hw))
        n += 1
    h.to_csv(config.HISTORY_FILE, index=False, encoding="utf-8-sig")
    # 조합 채점
    c = _read(config.COMBO_HISTORY_FILE, C_COLS)
    if not c.empty:
        res = {r["game_key"]: r for _, r in h[h["home_win"].notna()].iterrows()}
        for i, r in c.iterrows():
            if r["result"] in ("적중", "실패"):
                continue
            legs = [(r["key1"], r["pick1"]), (r["key2"], r["pick2"])]
            if any(k in res and (p == "승") != bool(res[k]["home_win"]) for k, p in legs):
                c.loc[i, "result"] = "실패"
            elif all(k in res for k, _ in legs):
                c.loc[i, "result"] = "적중"
        c.to_csv(config.COMBO_HISTORY_FILE, index=False, encoding="utf-8-sig")
    return n


def report() -> list[tuple[str, pd.DataFrame]]:
    """채점된 기록으로 성적표를 만든다."""
    out = []
    h = _read(config.HISTORY_FILE, H_COLS)
    s = h[h["home_win"].notna()].copy()
    if len(s):
        rows = []
        for name, g in [("전체", s)] + list(s.groupby("league")):
            y, p = g["home_win"].astype(float), g["p_home"].astype(float).clip(1e-6, 1 - 1e-6)
            v = g[g["value"] == 1]
            rows.append({
                "구분": name, "채점경기": len(g),
                "모델적중률": round(g["model_hit"].astype(float).mean(), 3),
                "로그손실": round(float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean()), 3),
                "가치경기수": len(v),
                "가치경기적중률": round(v["pick_hit"].astype(float).mean(), 3) if len(v) else None,
                "가치경기ROI(1단위)": round(float((v["pick_hit"] * v["pick_odds"] - 1).mean()), 3) if len(v) else None,
            })
        out.append(("예측 성적 (history.csv)", pd.DataFrame(rows)))
    c = _read(config.COMBO_HISTORY_FILE, C_COLS)
    c = c[c["result"].isin(["적중", "실패"])]
    if len(c):
        rows = []
        for kind, g in c.groupby("kind"):
            hit = (g["result"] == "적중").astype(int)
            rows.append({"구분": kind, "조합수": len(g), "적중률": round(hit.mean(), 3),
                         "평균예상확률": round(g["prob"].mean(), 3),
                         "ROI(1단위)": round(float((hit * g["odds"] - 1).mean()), 3)})
        out.append(("조합 성적 (combo_history.csv)", pd.DataFrame(rows)))
    return out
