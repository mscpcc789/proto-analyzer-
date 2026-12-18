"""KBL 데이터 수집.

1순위: 온라인 수집 (fetch_online) → data/kbl/games_scraped.csv
2순위: 직접 입력 CSV            → data/kbl/games.csv  (항상 함께 읽어서 합침)

온라인 수집이 막히거나 사이트 구조가 바뀌어 실패하면 CSV만으로 진행한다.
CSV 형식 (헤더 필수, 팀명은 한글/별칭 아무거나 — team_map.csv로 변환됨):
    date,home,away,home_pts,away_pts
    2025-10-03,서울SK,창원LG,78,72
season, game_id 컬럼은 없으면 자동으로 채운다.
"""
import pandas as pd
import requests

import config
from core.features import season_of, validate_games
from core.team_map import TeamMapper

DIR = config.DATA_DIR / "kbl"
MANUAL = DIR / "games.csv"
SCRAPED = DIR / "games_scraped.csv"


def fetch_online(log=print) -> pd.DataFrame | None:
    """KBL 공개 경기 결과 수집. 실패하면 None.

    kbl.or.kr 일정/결과 페이지에서 경기 결과를 읽는다. 사이트는 예고 없이 구조가
    바뀔 수 있으므로 실패해도 전체 실행은 계속되고 CSV로 대체된다.
    """
    if not config.KBL_SCRAPE_ENABLED:
        return None
    try:
        return _scrape_kbl(log)
    except Exception as e:
        log(f"  KBL 온라인 수집 실패 → CSV 사용: {type(e).__name__}: {str(e)[:100]}")
        return None


def _scrape_kbl(log) -> pd.DataFrame | None:
    # 실제 엔드포인트는 접근 확인 후 이 함수에 구현한다 (README 'KBL 데이터' 참고).
    url = "https://www.kbl.or.kr/"
    requests.get(url, timeout=config.KBL_TIMEOUT).raise_for_status()
    log("  KBL 온라인 수집: 결과 파서가 아직 연결되지 않아 CSV를 사용합니다.")
    return None


def _normalize(df: pd.DataFrame, mapper: TeamMapper) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    df["home"] = [mapper.to_data("KBL", x) for x in df["home"]]
    df["away"] = [mapper.to_data("KBL", x) for x in df["away"]]
    if "season" not in df.columns:
        df["season"] = [season_of("KBL", pd.Timestamp(d).date()) for d in df["date"]]
    if "game_id" not in df.columns:
        df["game_id"] = "KBL-" + df["date"] + "-" + df["home"] + "-" + df["away"]
    return validate_games(df)


def load_games(update: bool = True, log=print) -> pd.DataFrame:
    DIR.mkdir(parents=True, exist_ok=True)
    mapper = TeamMapper()
    frames = []
    if update:
        online = fetch_online(log)
        if online is not None and len(online):
            online.to_csv(SCRAPED, index=False)
            log(f"  KBL 온라인: {len(online)}경기 수집")
    for path in (SCRAPED, MANUAL):
        if path.exists():
            df = pd.read_csv(path, dtype=str, comment="#")
            if len(df):
                frames.append(_normalize(df, mapper))
                log(f"  KBL {path.name}: {len(frames[-1])}경기")
    if not frames:
        log(f"  KBL 데이터 없음 → {MANUAL} 에 경기 결과를 입력하세요")
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    # 같은 날 같은 대진은 한 번만 (직접 입력이 뒤에 있으므로 수동 입력이 우선)
    df = df.drop_duplicates(["date", "home", "away"], keep="last")
    seasons = sorted(df["season"].unique())[-config.LEAGUES["KBL"]["n_seasons"]:]
    return df[df["season"].isin(seasons)].reset_index(drop=True)
