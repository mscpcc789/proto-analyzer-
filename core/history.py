"""예측 기록 누적 + 실제 결과 채점.

output/history.csv       선택지(경기번호)별 1행. 같은 선택지를 다시 분석하면 최신 예측으로 덮어씀
output/combo_history.csv 추천한 2폴더 조합 (EV 상위 / 확률 상위)
결과 칸(home_pts, away_pts, pick_hit, model_hit)은 나중에 settle()이 채운다.
"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import config
from core.analysis import SIDES, settle_hit

H_COLS = ["run_at", "sel_id", "game_key", "league", "no", "start_kst", "home_kr", "away_kr",
          "home", "away", "market", "line", "expect", "p1", "p2", "odds1", "odds2", "ev1", "ev2",
          "pick", "pick_prob", "pick_odds", "pick_ev", "value",
          "home_pts", "away_pts", "pick_hit", "model_hit"]
C_COLS = ["run_at", "kind", "rank", "key1", "pick1", "key2", "pick2", "odds", "prob", "ev", "result"]
TEXT = ("result", "pick", "pick1", "pick2", "sel_id", "game_key", "key1", "key2", "start_kst", "market")


def _read(path, cols):
    if path.exists():
        df = pd.read_csv(path, dtype={"no": str})
        if path == config.HISTORY_FILE and "sel_id" not in df.columns:   # 예전(승패 전용) 형식
            path.rename(path.with_name("history_old.csv"))
            df = pd.DataFrame(columns=cols)
        for c in cols:
            if c not in df.columns:
                df[c] = np.nan
        df = df[cols]
    else:
        df = pd.DataFrame(columns=cols)
    for c in TEXT:
        if c in df.columns:
            df[c] = df[c].astype(object).where(df[c].notna(), "")
    return df


def record(sel: pd.DataFrame, top_ev: pd.DataFrame, top_p: pd.DataFrame, now: datetime):
    run_at = now.isoformat(timespec="seconds")
    rows = []
    for sid, g in sel[sel["내확률"].notna()].groupby("sel_id", sort=False):
        a, b = g.iloc[0], g.iloc[1]
        best = a if a["EV"] >= b["EV"] else b
        rows.append({"run_at": run_at, "sel_id": sid, "game_key": a["game_key"], "league": a["리그"],
                     "no": a["번호"], "start_kst": a["start_kst"], "home_kr": a["홈"],
                     "away_kr": a["원정"], "home": a["home"], "away": a["away"],
                     "market": a["종류"], "line": a["기준점"], "expect": a["예상"],
                     "p1": round(a["내확률"], 4), "p2": round(b["내확률"], 4),
                     "odds1": a["배당"], "odds2": b["배당"],
                     "ev1": round(a["EV"], 4), "ev2": round(b["EV"], 4),
                     "pick": best["선택"], "pick_prob": round(best["내확률"], 4),
                     "pick_odds": best["배당"], "pick_ev": round(best["EV"], 4),
                     "value": int(best["EV"] > 0)})
    if rows:
        old = _read(config.HISTORY_FILE, H_COLS)
        new = pd.DataFrame(rows, columns=H_COLS)
        settled = set(old.loc[old["home_pts"].notna(), "sel_id"])   # 채점된 건 유지
        new = new[~new["sel_id"].isin(settled)]
        old = old[~old["sel_id"].isin(set(new["sel_id"]))]
        out = pd.concat([d for d in (old, new) if len(d)], ignore_index=True)
        out.sort_values(["start_kst", "no"]).to_csv(config.HISTORY_FILE, index=False, encoding="utf-8-sig")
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
        day = run_at[:10]   # 같은 날 다시 실행하면 그날 미채점 추천은 최신으로 교체
        old = old[~((old["run_at"].astype(str).str[:10] == day) & (old["result"] == ""))]
        out = pd.concat([d for d in (old, new) if len(d)], ignore_index=True)
        out.to_csv(config.COMBO_HISTORY_FILE, index=False, encoding="utf-8-sig")


def settle(games_by_league: dict[str, pd.DataFrame], now: datetime, log=print) -> int:
    """경기 데이터에서 실제 점수를 찾아 history 의 빈 결과 칸을 채운다."""
    h = _read(config.HISTORY_FILE, H_COLS)
    if h.empty:
        return 0
    n = 0
    for i, r in h[h["home_pts"].isna()].iterrows():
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
        hp, ap = float(m.iloc[0]["home_pts"]), float(m.iloc[0]["away_pts"])
        side1, side2 = SIDES[r["market"]]
        fav = side1 if float(r["p1"]) >= float(r["p2"]) else side2
        h.loc[i, ["home_pts", "away_pts"]] = [hp, ap]
        h.loc[i, "pick_hit"] = settle_hit(r["market"], r["pick"], r["line"], hp, ap)
        h.loc[i, "model_hit"] = settle_hit(r["market"], fav, r["line"], hp, ap)
        n += 1
    h.to_csv(config.HISTORY_FILE, index=False, encoding="utf-8-sig")
    # 조합 채점: 두 다리 모두 결과가 나오면 적중/실패, 한쪽이라도 틀리면 바로 실패
    c = _read(config.COMBO_HISTORY_FILE, C_COLS)
    if not c.empty:
        res = {r["sel_id"]: r for _, r in h[h["home_pts"].notna()].iterrows()}

        def leg(key, pick):
            if key not in res:
                return None
            r = res[key]
            return settle_hit(r["market"], pick, r["line"], r["home_pts"], r["away_pts"])
        for i, r in c.iterrows():
            if r["result"] in ("적중", "실패"):
                continue
            legs = [leg(r["key1"], r["pick1"]), leg(r["key2"], r["pick2"])]
            if 0 in legs:
                c.loc[i, "result"] = "실패"
            elif legs == [1, 1]:
                c.loc[i, "result"] = "적중"
        c.to_csv(config.COMBO_HISTORY_FILE, index=False, encoding="utf-8-sig")
    return n


def report() -> list[tuple[str, pd.DataFrame]]:
    """채점된 기록으로 성적표를 만든다 (리그·종류별)."""
    out = []
    h = _read(config.HISTORY_FILE, H_COLS)
    s = h[h["home_pts"].notna()].copy()
    if len(s):
        rows = []
        groups = [("전체", s)] + [(f"{lg} {mk}", g) for (lg, mk), g in s.groupby(["league", "market"])]
        for name, g in groups:
            v = g[g["value"] == 1]
            rows.append({
                "구분": name, "채점": len(g),
                "모델적중률": round(g["model_hit"].astype(float).mean(), 3),
                "가치선택수": len(v),
                "가치적중률": round(v["pick_hit"].astype(float).mean(), 3) if len(v) else None,
                "가치ROI(1단위)": round(float((v["pick_hit"].astype(float) * v["pick_odds"] - 1).mean()), 3) if len(v) else None,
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
