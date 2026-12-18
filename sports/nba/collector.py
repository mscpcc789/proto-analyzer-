"""NBA 데이터 수집 (nba_api → stats.nba.com).

- 최근 N시즌 정규시즌 경기 결과  → data/nba/games_<시즌>.csv
- 시즌별 팀 스탯(Advanced)       → data/nba/team_stats_<시즌>.csv  (참고용)
- 이번 시즌 일정(UTC 시각 포함)   → data/nba/schedule_<시즌>.csv  (today.txt 시간 보정/검증용)

지난 시즌은 한 번 받으면 캐시를 그대로 쓰고, 진행 중인 시즌만 매일 다시 받는다.
네트워크가 막히면 캐시로 진행한다.
"""
import time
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
