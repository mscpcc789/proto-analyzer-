"""네트워크 없이 도는 기본 테스트:  python -m pytest tests  (또는 python tests/test_offline.py)"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from core.analysis import analyze, settle_hit, window
from core.model import p_above, p_below
from core.proto_input import parse_line
from core.combos import build_combos
from core.features import FeatureBuilder
from core.model import train_full, validate
from core.proto_input import parse_time
from core.team_map import TeamMapper
from tests.demo_data import NBA_TEAMS, make

NOW = datetime(2026, 12, 18, 15, 0, tzinfo=config.KST)


def test_time_parsing():
    assert parse_time("2026-12-19 09:30", NOW)[0].strftime("%m-%d %H:%M") == "12-19 09:30"
    assert parse_time("12/19(토) 09:30", NOW)[0].day == 19
    et, note = parse_time("2026-12-18 19:30 ET", NOW)          # 미국 동부 19:30 = KST 다음날 09:30
    assert et.strftime("%m-%d %H:%M") == "12-19 09:30" and "ET" in note
    assert parse_time("01-02 19:00", NOW)[0].year == 2027       # 연말에 1월 경기 입력
    assert parse_time("?", NOW)[0] is None


def test_window():
    s, e = window(NOW)
    assert e.strftime("%Y-%m-%d %H:%M") == "2026-12-19 23:59"


def test_team_map():
    m = TeamMapper()
    assert m.to_data("NBA", "골든스테이트") == "GSW"
    assert m.to_data("NBA", "LA 레이커스") == "LAL"
    assert m.to_data("KBL", "울산모비스") == "현대모비스"
    try:
        m.to_data("NBA", "LA")
        raise AssertionError("모호한 이름은 오류여야 함")
    except ValueError:
        pass


def _item(no, lg, t, h, a, p, market="승패", line=None):
    return {"no": no, "league": lg, "start_kst": datetime.fromisoformat(t).replace(tzinfo=config.KST),
            "home_kr": h, "away_kr": a, "home": h, "away": a, "market": market, "line": line,
            "odds1": 1.9, "odds2": 1.9, "p1": p, "p2": 1 - p, "mu": 0.0, "note": ""}


def test_combos_rules():
    items = [_item("1", "NBA", "2026-12-19 09:00", "A", "B", 0.6),
             _item("2", "NBA", "2026-12-19 10:00", "C", "D", 0.4),
             _item("3", "NBA", "2026-12-18 14:00", "E", "F", 0.7),   # 이미 시작
             _item("4", "NBA", "2026-12-20 09:00", "G", "H", 0.7)]   # 기간 밖
    sel = analyze(items, NOW)
    combos, mode = build_combos(sel)
    assert mode.startswith("NBA 2경기")
    assert len(combos) == 4                                          # 경기 2개 × 선택 2 × 2
    assert (combos["key1"] != combos["key2"]).all()
    items.append(_item("9", "KBL", "2026-12-19 14:00", "X", "Y", 0.5))
    combos, mode = build_combos(analyze(items, NOW))
    assert mode.startswith("NBA 1경기 + KBL")
    assert all(("NBA" in a) != ("NBA" in b) for a, b in zip(combos["경기1"], combos["경기2"]))
    r = combos.iloc[0]
    assert abs(r["합산배당"] - r["배당1"] * r["배당2"]) < 1e-9
    assert abs(r["조합EV"] - (r["적중확률"] * r["합산배당"] - 1)) < 1e-9


def test_same_game_other_market_not_combined():
    items = [_item("1", "NBA", "2026-12-19 09:00", "A", "B", 0.6),
             _item("2", "NBA", "2026-12-19 09:00", "A", "B", 0.7, "언오바", 220.5),
             _item("3", "KBL", "2026-12-19 14:00", "X", "Y", 0.5, "핸디", -3.5)]
    combos, mode = build_combos(analyze(items, NOW))
    assert len(combos) == 8                     # NBA 선택 4개 × KBL 선택 2개, 같은 경기끼리는 없음
    assert all(("|A|B|" in a) != ("|A|B|" in b) for a, b in zip(combos["key1"], combos["key2"]))


def test_input_markets():
    g = parse_line("1,NBA,2026-12-19 09:00,보스턴,뉴욕,언오바,221.5,O1.90,U1.80".split(","), NOW)
    assert (g.market, g.line, g.odds1, g.odds2) == ("언오바", 221.5, 1.80, 1.90)   # odds1 = 언더
    g = parse_line("2,KBL,12-19 14:00,서울SK,창원LG,핸디,-3.5,1.85,1.85".split(","), NOW)
    assert (g.market, g.line) == ("핸디", -3.5)
    g = parse_line("3,KBL,12-19 14:00,서울SK,창원LG,1.6,2.1".split(","), NOW)
    assert g.market == "승패"


def test_settle_and_probs():
    assert settle_hit("핸디", "핸디승", -4.5, 110, 105) == 1     # 110-4.5 > 105
    assert settle_hit("핸디", "핸디패", -4.5, 110, 107) == 1
    assert settle_hit("언오바", "오버", 220.5, 110, 111) == 1
    assert settle_hit("언오바", "언더", 220, 110, 110) == 0      # 같은 값 = 미적중 처리
    assert abs(p_above(220, 15, 220.5) + p_below(220, 15, 220.5) - 1) < 1e-9
    assert p_above(220, 15, 220) + p_below(220, 15, 220) < 1    # 정수 기준점: 같은 값 확률 제외


def test_referee_tendency():
    games = make(NBA_TEAMS, ["2025-26", "2026-27"], 8, 300)
    refs = {gid: (["Hot Ref", "A", "B"] if i % 2 else ["Cold Ref", "A", "B"]) for i, gid in enumerate(games["game_id"])}
    games.loc[games.index % 2 == 1, "home_pts"] += 10          # Hot Ref 경기만 총점 +10
    fb = FeatureBuilder("NBA", refs)
    fb.build(games)
    assert fb.ref_summary("Hot Ref")["다른심판대비"] > 3 > -3 > fb.ref_summary("Cold Ref")["다른심판대비"]
    assert fb.ref_dev(["Hot Ref", "A", "B"]) > 0 > fb.ref_dev(["Cold Ref", "A", "B"])
    assert fb.ref_dev([]) == 0 and fb.ref_summary("없는심판") == {"경기수": 0}


def test_model_pipeline():
    games = make(NBA_TEAMS, ["2024-25", "2025-26", "2026-27"], 8, 600)
    table = FeatureBuilder("NBA").build(games)
    v = validate(table)
    assert 0.4 < v["accuracy"] < 0.9 and v["log_loss"] < 0.75
    m, n = train_full(table)
    assert n > 1000


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("OK", name)
