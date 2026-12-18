"""2폴더 조합 추천.

- 후보: analysis 의 상태가 '후보'이고 모델 확률이 있는 선택만 (승패·핸디·언오바 모두)
- 기본: NBA 1 + KBL 1.  KBL 후보가 없으면 NBA 2.  (NBA 후보가 없으면 KBL 2 — 참고용)
- 같은 경기 중복 금지: 한 경기의 승패·핸디·언오바 중 두 개를 한 조합에 넣지 않음
- 합산 배당 = 배당1 × 배당2,  적중 확률 = 확률1 × 확률2 (두 경기 독립 가정)
- 조합 EV = 적중확률 × 합산배당 − 1
"""
from itertools import combinations, product

import pandas as pd

import config


def build_combos(sel: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    c = sel[(sel["상태"] == "후보") & sel["내확률"].notna()]
    nba = c[c["리그"] == "NBA"].to_dict("records")
    kbl = c[c["리그"] == "KBL"].to_dict("records")
    if nba and kbl:
        mode, pairs = "NBA 1경기 + KBL 1경기", product(nba, kbl)
    elif len({x["game_key"] for x in nba}) >= 2:
        mode, pairs = "NBA 2경기 (KBL 후보 없음)", combinations(nba, 2)
    elif len({x["game_key"] for x in kbl}) >= 2:
        mode, pairs = "KBL 2경기 (NBA 후보 없음)", combinations(kbl, 2)
    else:
        return pd.DataFrame(), "조합 불가: 후보 경기가 2경기 미만입니다"
    rows = []
    for a, b in pairs:
        if a["game_key"] == b["game_key"]:
            continue
        if (a["start_kst"], a["번호"]) > (b["start_kst"], b["번호"]):
            a, b = b, a
        odds = a["배당"] * b["배당"]
        prob = a["내확률"] * b["내확률"]
        rows.append({
            "경기1": f"[{a['리그']}] {a['번호']}번 {a['시작(KST)']} {a['홈']} vs {a['원정']}",
            "선택1": f"[{a['종류']}] {a['선택']}({a['선택내용']})", "배당1": a["배당"], "확률1": a["내확률"],
            "경기2": f"[{b['리그']}] {b['번호']}번 {b['시작(KST)']} {b['홈']} vs {b['원정']}",
            "선택2": f"[{b['종류']}] {b['선택']}({b['선택내용']})", "배당2": b["배당"], "확률2": b["내확률"],
            "합산배당": odds, "적중확률": prob, "조합EV": prob * odds - 1,
            "요약": f"{a['리그']} {a['요약']} + {b['리그']} {b['요약']}",
            # 리포트(HTML) 카드용
            "리그1": a["리그"], "시간1": a["시작(KST)"], "매치1": f"{a['홈']} vs {a['원정']}", "픽1": a["요약"],
            "리그2": b["리그"], "시간2": b["시작(KST)"], "매치2": f"{b['홈']} vs {b['원정']}", "픽2": b["요약"],
            "key1": a["sel_id"], "pick1": a["선택"], "key2": b["sel_id"], "pick2": b["선택"],
        })
    return pd.DataFrame(rows), mode


def top_combos(combos: pd.DataFrame, n=config.TOP_N):
    if combos.empty:
        return combos, combos
    by_ev = combos.sort_values(["조합EV", "적중확률"], ascending=False).head(n)
    by_p = combos.sort_values(["적중확률", "조합EV"], ascending=False).head(n)
    return by_ev.reset_index(drop=True), by_p.reset_index(drop=True)


def headline(top_ev: pd.DataFrame, top_p: pd.DataFrame, now) -> list[str]:
    """터미널 마지막과 output/날짜_추천.txt 에 들어갈 한 줄 요약."""
    day = f"{now.month}/{now.day}"
    if top_ev.empty:
        return [f"{day} 추천 조합 없음 (후보 경기가 부족합니다)"]
    fmt = lambda r: (f"{r['요약']} → 배당 {r['합산배당']:.2f}배 "
                     f"(적중확률 {r['적중확률']:.0%}, 기대값 {r['조합EV']:+.0%})")
    best = top_ev.iloc[0]
    lines = [f"★ {day} 최고의 조합: {fmt(best)}"]
    if best["조합EV"] <= 0:
        lines.append("  ※ 기대값이 0 이하입니다. 오늘은 배당 대비 유리한 조합이 없어 참고용입니다.")
    safe = top_p.iloc[0]
    if safe["key1"] != best["key1"] or safe["key2"] != best["key2"] or safe["pick1"] != best["pick1"] \
            or safe["pick2"] != best["pick2"]:
        lines.append(f"  (적중 우선 조합: {fmt(safe)})")
    return lines
