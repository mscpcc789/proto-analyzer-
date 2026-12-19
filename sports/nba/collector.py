"""NBA 데이터 수집 (nba_api → stats.nba.com).

- 최근 N시즌 정규시즌 경기 결과  → data/nba/games_<시즌>.csv
- 시즌별 팀 스탯(Advanced)       → data/nba/team_stats_<시즌>.csv  (참고용)
- 이번 시즌 일정(UTC 시각 포함)   → data/nba/schedule_<시즌>.csv  (today.txt 시간 보정/검증용)

지난 시즌은 한 번 받으면 캐시를 그대로 쓰고, 진행 중인 시즌만 매일 다시 받는다.
네트워크가 막히면 캐시로 진행한다.
"""
import time

import requests
from datetime import date, datetime

import pandas as pd

import config
from core.features import season_of, validate_games

DIR = config.DATA_DIR / "nba"
TIMEOUT = 30


def recent_seasons(n: int, today: date | None = None) -> list[str]:
    today = today or datetime.now(config.ET).date()
    cur = int(season_of("NBA", today)[:4])
    return [f"{y}-{str(y + 1)[-2:]}" for y in range(cur - n + 1, cur + 1)]


def _retry(fn, tries=2, wait=3):
    last = None
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # 네트워크/타임아웃
            last = e
            time.sleep(wait * (i + 1))
    raise last


def fetch_season_games(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguegamefinder
    raw = _retry(lambda: leaguegamefinder.LeagueGameFinder(
        player_or_team_abbreviation="T", season_nullable=season,
        league_id_nullable="00", season_type_nullable="Regular Season",
        timeout=TIMEOUT).get_data_frames()[0])
    return team_rows_to_games(raw, season)


def team_rows_to_games(raw: pd.DataFrame, season: str) -> pd.DataFrame:
    """LeagueGameFinder 결과(팀별 1줄)를 경기별 1줄(홈/원정)로 합친다.
    MATCHUP 'BOS vs. NYK' = BOS 홈, 'BOS @ NYK' = BOS 원정."""
    raw = raw.copy()
    raw["is_home"] = raw["MATCHUP"].str.contains("vs.", regex=False)
    h = raw[raw["is_home"]][["GAME_ID", "GAME_DATE", "TEAM_ABBREVIATION", "PTS"]]
    a = raw[~raw["is_home"]][["GAME_ID", "TEAM_ABBREVIATION", "PTS"]]
    g = h.merge(a, on="GAME_ID", suffixes=("_h", "_a"))
    out = pd.DataFrame({
        "game_id": g["GAME_ID"].astype(str), "season": season, "date": g["GAME_DATE"],
        "home": g["TEAM_ABBREVIATION_h"], "away": g["TEAM_ABBREVIATION_a"],
        "home_pts": g["PTS_h"], "away_pts": g["PTS_a"]})
    return validate_games(out)


def fetch_team_stats(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguedashteamstats
    return _retry(lambda: leaguedashteamstats.LeagueDashTeamStats(
        season=season, measure_type_detailed_defense="Advanced",
        per_mode_detailed="PerGame", timeout=TIMEOUT).get_data_frames()[0])


def fetch_schedule(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import scheduleleaguev2
    df = _retry(lambda: scheduleleaguev2.ScheduleLeagueV2(
        season=season, timeout=TIMEOUT).get_data_frames()[0])
    df = df[["gameId", "gameDateTimeUTC", "homeTeam_teamTricode", "awayTeam_teamTricode"]].copy()
    df.columns = ["game_id", "utc", "home", "away"]
    df["start_kst"] = pd.to_datetime(df["utc"], utc=True).dt.tz_convert(config.KST)
    return df


def load_games(update: bool = True, log=print) -> pd.DataFrame:
    DIR.mkdir(parents=True, exist_ok=True)
    seasons = recent_seasons(config.LEAGUES["NBA"]["n_seasons"])
    current = seasons[-1]
    frames = []
    online = update          # 한 번 실패하면 이번 실행에서는 더 기다리지 않고 캐시 사용
    for s in seasons:
        path = DIR / f"games_{s}.csv"
        need = online and (s == current or not path.exists())
        if need:
            try:
                df = fetch_season_games(s)
                df.to_csv(path, index=False)
                log(f"  NBA {s}: {len(df)}경기 수집")
                try:
                    fetch_team_stats(s).to_csv(DIR / f"team_stats_{s}.csv", index=False)
                except Exception as e:
                    log(f"  NBA {s} 팀 스탯 수집 실패(무시): {type(e).__name__}")
            except Exception as e:
                online = False
                log(f"  NBA {s} 수집 실패 → 이번 실행은 저장된 데이터 사용: {type(e).__name__}: {str(e)[:80]}")
        if path.exists():
            frames.append(pd.read_csv(path, dtype={"game_id": str}))
        else:
            log(f"  NBA {s}: 데이터 없음")
    if online:
        try:
            fetch_schedule(current).to_csv(DIR / f"schedule_{current}.csv", index=False)
        except Exception as e:
            log(f"  NBA 일정 수집 실패(무시): {type(e).__name__}")
    if not frames:
        return pd.DataFrame()
    return validate_games(pd.concat(frames, ignore_index=True))


def load_schedule() -> pd.DataFrame | None:
    s = recent_seasons(1)[-1]
    path = DIR / f"schedule_{s}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df["start_kst"] = pd.to_datetime(df["utc"], utc=True).dt.tz_convert(config.KST)
    return df


# ---------------------------------------------------------------------------
# 심판
#  - 과거 경기 심판: BoxScoreSummaryV3 의 Officials (경기마다 1번 호출 → data/nba/referees.csv 캐시)
#    목록 첫 번째를 주심(Crew Chief)으로 본다.
#  - 오늘 배정: NBA 공식 심판 배정표 (official.nba.com/referee-assignments, 보통 경기 당일 오전 발표)
# ---------------------------------------------------------------------------
REFS = DIR / "referees.csv"
REF_COLS = ["game_id", "chief", "ref2", "ref3"]
ASSIGN_URL = "https://official.nba.com/referee-assignments/"


def _fetch_officials(game_id: str) -> list[str] | None:
    from nba_api.stats.endpoints import boxscoresummaryv3
    dfs = boxscoresummaryv3.BoxScoreSummaryV3(game_id=game_id, timeout=TIMEOUT).get_dict()
    rs = dfs.get("boxScoreSummary", {}).get("officials") or []
    names = [f"{o.get('firstName', '')} {o.get('familyName', '')}".strip() for o in rs]
    return [n for n in names if n][:3] or None


def load_referees(game_ids, update: bool = True, max_new: int | None = None, log=print) -> pd.DataFrame:
    """경기별 심판 표. 처음엔 경기 수가 많아 오래 걸리므로 한 번 실행에 max_new 경기까지만 받고
    (최근 경기부터), 나머지는 다음 실행 때 이어서 받는다. 전부 한 번에: python collect_referees.py"""
    old = pd.read_csv(REFS, dtype=str).fillna("") if REFS.exists() else pd.DataFrame(columns=REF_COLS)
    have = set(old["game_id"])
    todo = [g for g in sorted(set(map(str, game_ids)) - have, reverse=True)]
    if max_new is not None:
        todo = todo[:max_new]
    rows, fails = [], 0
    if update and todo:
        log(f"  NBA 심판 기록 {len(todo)}경기 수집 중 (남은 경기는 다음 실행 때)...")
        for i, gid in enumerate(todo, 1):
            try:
                crew = _fetch_officials(gid)
            except Exception:
                fails += 1
                if fails >= 3:
                    log("  NBA 심판 기록 수집이 계속 실패해 중단합니다.")
                    break
                continue
            if crew:
                rows.append(dict(zip(REF_COLS, [gid] + (crew + ["", ""])[:3])))
            if i % 50 == 0:   # 중간 저장
                pd.concat([old, pd.DataFrame(rows)], ignore_index=True).to_csv(REFS, index=False)
            time.sleep(0.6)
    if rows:
        old = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
        old.to_csv(REFS, index=False)
    return old


def _team_lookup():
    from nba_api.stats.static import teams
    look = {}
    for t in teams.get_teams():
        for k in (t["abbreviation"], t["nickname"], t["city"], t["full_name"]):
            look[k.lower()] = t["abbreviation"]
    look["la clippers"] = "LAC"; look["la lakers"] = "LAL"
    return look


def fetch_today_assignments(log=print) -> dict:
    """{(홈 약어, 원정 약어): [주심, 부심, 부심]} — 공식 배정표. 실패하면 {}."""
    import re

    from bs4 import BeautifulSoup
    try:
        r = requests.get(ASSIGN_URL, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
    except Exception as e:
        log(f"  NBA 심판 배정표를 받지 못했습니다: {type(e).__name__}")
        return {}
    look, out = _team_lookup(), {}
    soup = BeautifulSoup(r.text, "html.parser")
    for tr in soup.select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if len(cells) < 4 or "@" not in cells[0]:
            continue
        away_s, home_s = [x.strip().lower() for x in cells[0].split("@", 1)]
        home, away = look.get(home_s), look.get(away_s)
        if not home or not away:
            continue
        crew = [re.sub(r"\s*\(#?\d+\)\s*", "", c).strip() for c in cells[1:4]]
        out[(home, away)] = [c for c in crew if c]
    if not out:
        log("  NBA 심판 배정표에서 경기를 찾지 못했습니다 (아직 미발표이거나 페이지 형식 변경).")
    return out
