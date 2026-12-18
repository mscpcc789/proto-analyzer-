"""네트워크 없이 도는 기본 테스트:  python -m pytest tests  (또는 python tests/test_offline.py)"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from core.analysis import analyze, window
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


def _item(no, lg, t, h, a, p):
    return {"no": no, "league": lg, "start_kst": datetime.fromisoformat(t).replace(tzinfo=config.KST),
            "home_kr": h, "away_kr": a, "home": h, "away": a, "odds_home": 1.9, "odds_away": 1.9,
            "p_home": p, "note": ""}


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
