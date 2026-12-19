"""선택지별 분석: 내 확률 vs 배당 확률, 엣지, 기대값.

종류별 선택 표기 (베트맨과 동일):
  승패   승 = 홈팀 승,           패 = 홈팀 패(원정팀 승)
  핸디   핸디승 = 홈팀 + 핸디 적용 후 승,  핸디패 = 그 반대
  언오바 언더 = 총점이 기준점 미만,  오버 = 기준점 초과
"""
from datetime import datetime, timedelta

import pandas as pd

import config

SIDES = {"승패": ("승", "패"), "핸디": ("핸디승", "핸디패"), "언오바": ("언더", "오버")}


def window(now: datetime) -> tuple[datetime, datetime]:
    """추천 후보 시간대: 지금(KST) 이후 ~ 다음 날 23:59:59 (KST)."""
    now = now.astimezone(config.KST)
    end = (now + timedelta(days=1)).replace(hour=23, minute=59, second=59, microsecond=0)
    return now, end


def match_key(it: dict) -> str:
    st = it["start_kst"]
    return (f"{it['league']}|{st:%Y-%m-%d %H:%M}|{it['home']}|{it['away']}" if st
            else f"{it['league']}|no{it['no']}")


def _describe(it, side_idx):
    m, ln = it["market"], it["line"]
    if m == "승패":
        return it["home_kr"] if side_idx == 0 else it["away_kr"]
    if m == "핸디":
        return f"{it['home_kr']} {ln:+g}" if side_idx == 0 else f"{it['away_kr']} {-ln:+g}"
    return f"{ln:g} 미만" if side_idx == 0 else f"{ln:g} 초과"


def _short(it, side_idx):
    """한 줄 요약용 짧은 표기: '댈러스 승', '뉴욕 핸디(+4.5)', '부산KCC-울산모비스 오버(165.5)'."""
    m, ln, h, a = it["market"], it["line"], it["home_kr"], it["away_kr"]
    if m == "승패":
        return f"{h if side_idx == 0 else a} 승"
    if m == "핸디":
        return f"{h} 핸디({ln:+g})" if side_idx == 0 else f"{a} 핸디({-ln:+g})"
    return f"{h}-{a} {'언더' if side_idx == 0 else '오버'}({ln:g})"


def _expect(it):
    if it.get("mu") is None:
        return ""
    if it["market"] == "승패":
        return f"홈승 {it['p1'] * 100:.0f}%"
    if it["market"] == "핸디":
        return f"예상 점수차 {it['mu']:+.1f}"
    ref = it.get("ref_dev")
    return f"예상 총점 {it['mu']:.1f}" + (f" (심판 성향 {ref:+.1f})" if ref is not None else "")


def analyze(items: list[dict], now: datetime) -> pd.DataFrame:
    """items: 선택지 dict (no, league, start_kst, home_kr, away_kr, home, away, market, line,
    odds1, odds2, p1, p2[None 가능], mu, note) → 선택별 1행씩."""
    w_start, w_end = window(now)
    rows = []
    for it in items:
        st = it["start_kst"]
        status = ("시간없음" if st is None else "이미시작" if st <= w_start
                  else "기간밖" if st > w_end else "후보")
        key = match_key(it)
        line = it["line"]
        sel_id = f"{key}|{it['market']}|{'' if line is None else f'{line:g}'}"
        for k, side in enumerate(SIDES[it["market"]]):
            odds = it["odds1"] if k == 0 else it["odds2"]
            p = it["p1"] if k == 0 else it["p2"]
            implied = 1 / odds if odds > 0 else None
            ev = None if p is None else p * odds - 1
            rows.append({
                "game_key": key, "sel_id": sel_id, "번호": it["no"], "리그": it["league"],
                "시작(KST)": st.strftime("%m-%d %H:%M") if st else "?",
                "start_kst": st.isoformat() if st else "",
                "홈": it["home_kr"], "원정": it["away_kr"], "home": it["home"], "away": it["away"],
                "종류": it["market"], "기준점": line, "선택": side, "선택내용": _describe(it, k),
                "요약": _short(it, k),
                "내확률": p, "배당": odds, "배당확률": implied,
                "엣지": None if p is None else p - implied, "EV": ev,
                "가치경기": "" if ev is None else ("★가치" if ev > 0 else ""),
                "예상": _expect(it), "상태": status, "비고": it.get("note", ""),
                "주심": (it.get("crew") or [""])[0], "심판진": " / ".join(it.get("crew") or []),
            })
    return pd.DataFrame(rows)


def settle_hit(market: str, side: str, line, home_pts: float, away_pts: float) -> int:
    """실제 점수로 선택의 적중 여부(1/0). 기준점과 같으면(정수 기준점) 미적중으로 본다."""
    if market == "승패":
        return int((home_pts > away_pts) == (side == "승"))
    if market == "핸디":
        adj = home_pts + float(line) - away_pts
        return int(adj > 0) if side == "핸디승" else int(adj < 0)
    total = home_pts + away_pts
    return int(total < float(line)) if side == "언더" else int(total > float(line))
