"""KBL 데이터 수집.

1순위: 온라인 수집 (fetch_online, KBL 공식 사이트 API) → data/kbl/games_scraped.csv
       (예정 경기는 data/kbl/schedule.csv — today.txt 시간 보정용)
2순위: 직접 입력 CSV            → data/kbl/games.csv  (항상 함께 읽어서 합침)

온라인 수집이 막히거나 사이트 구조가 바뀌어 실패하면 CSV만으로 진행한다.
CSV 형식 (헤더 필수, 팀명은 한글/별칭 아무거나 — team_map.csv로 변환됨):
    date,home,away,home_pts,away_pts
    2025-10-03,서울SK,창원LG,78,72
season, game_id 컬럼은 없으면 자동으로 채운다.
"""
from datetime import date, datetime, timedelta

import pandas as pd
import requests

import config
from core.features import season_of, validate_games
from core.team_map import TeamMapper

DIR = config.DATA_DIR / "kbl"
MANUAL = DIR / "games.csv"
SCRAPED = DIR / "games_scraped.csv"


API = "https://api.kbl.or.kr/match/list"
HEADERS = {  # KBL 웹사이트가 API를 부를 때 보내는 헤더 (없으면 '필수 헤더 누락' 오류)
    "Channel": "WEB", "TeamCode": "XX", "lang": "ko", "X-Requested-With": "XMLHttpRequest",
    "Origin": "https://www.kbl.or.kr", "Referer": "https://www.kbl.or.kr/",
    "User-Agent": "Mozilla/5.0",
}


def fetch_online(log=print) -> pd.DataFrame | None:
    """KBL 공식 사이트(api.kbl.or.kr)에서 정규시즌 경기 결과를 수집. 실패하면 None.

    사이트 구조가 바뀌거나 막히면 None을 돌려주고 CSV로 대체된다.
    """
    if not config.KBL_SCRAPE_ENABLED:
        return None
    try:
        return _scrape_kbl(log)
    except Exception as e:
        log(f"  KBL 온라인 수집 실패 → CSV 사용: {type(e).__name__}: {str(e)[:100]}")
        return None


def _month_list(season_start_year: int, until: date):
    """시즌의 월 목록 (9월 ~ 다음 해 5월, until 이후는 제외)."""
    y, m = season_start_year, 9
    while (y, m) <= (season_start_year + 1, 5):
        first = date(y, m, 1)
        if first > until:
            break
        last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        yield first, min(last, until)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _fetch_range(d0: date, d1: date) -> list[dict]:
    r = requests.get(API, params={"fromDate": d0.strftime("%Y%m%d"), "toDate": d1.strftime("%Y%m%d"),
                                  "tcodeList": "all"}, headers=HEADERS, timeout=config.KBL_TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict):   # {"resultCode": "Fail", ...}
        raise RuntimeError(data.get("message", str(data)[:100]))
    return data


def _scrape_kbl(log) -> pd.DataFrame | None:
    today = datetime.now(config.KST).date()
    cur = int(season_of("KBL", today)[:4])
    n = config.LEAGUES["KBL"]["n_seasons"]
    old = pd.read_csv(SCRAPED, dtype=str) if SCRAPED.exists() else pd.DataFrame()
    have = set(old["season"]) if len(old) else set()
    rows, sched, fetched = [], [], []
    for y in range(cur - n + 1, cur + 1):
        season = f"{y}-{str(y + 1)[-2:]}"
        if season in have and y != cur:      # 지난 시즌은 캐시 사용
            continue
        fetched.append(season)
        until = today + timedelta(days=7) if y == cur else date(y + 1, 5, 31)
        for d0, d1 in _month_list(y, until):
            for g in _fetch_range(d0, d1):
                if g.get("seasonCategory") != "R":        # 정규시즌만 (D리그·컵대회·PO 제외)
                    continue
                gd = g["gameDate"]
                rec = {"game_id": g.get("gmkey") or f"KBL-{gd}-{g['tnameH']}",
                       "season": season, "date": f"{gd[:4]}-{gd[4:6]}-{gd[6:]}",
                       "home": g["tnameH"], "away": g["tnameA"]}
                st = str(g.get("gameStart") or "").zfill(4)
                if str(g.get("isEnded")) == "1" and g.get("scoreH") is not None:
                    rows.append(rec | {"home_pts": g["scoreH"], "away_pts": g["scoreA"]})
                elif st.isdigit():
                    sched.append(rec | {"start_kst": f"{rec['date']} {st[:2]}:{st[2:]}"})
    if sched:
        pd.DataFrame(sched).to_csv(DIR / "schedule.csv", index=False)
    new = pd.DataFrame(rows)
    if len(old):
        old = old[~old["season"].isin(fetched)]
        new = pd.concat([old, new], ignore_index=True)
    log(f"  KBL 온라인 수집: 시즌 {', '.join(fetched) or '(캐시)'} 갱신")
    return new


REFS = DIR / "referees.csv"


def _fetch_judges(gmkey: str) -> list[str] | None:
    """경기 1개의 심판 [주심, 부심1, 부심2]. 아직 배정 전이면 None."""
    r = requests.get(f"https://api.kbl.or.kr/match/{gmkey}", headers=HEADERS, timeout=config.KBL_TIMEOUT)
    r.raise_for_status()
    j = ((r.json() or {}).get("game") or {}).get("judges")
    if not j or not (j.get("main") or {}).get("name"):
        return None
    return [j["main"]["name"]] + [x.get("name", "") for x in (j.get("sub") or [])][:2]


def load_referees(game_ids, update: bool = True, log=print) -> pd.DataFrame:
    """경기별 심판 표 (game_id, chief, ref2, ref3). data/kbl/referees.csv 에 캐시.
    끝난 경기는 한 번만 받고, 아직 배정 전(None)인 경기는 저장하지 않아 다음 실행 때 다시 확인한다."""
    cols = ["game_id", "chief", "ref2", "ref3"]
    old = pd.read_csv(REFS, dtype=str).fillna("") if REFS.exists() else pd.DataFrame(columns=cols)
    have = set(old["game_id"])
    todo = [g for g in dict.fromkeys(game_ids) if g and g not in have and str(g).startswith("S")]
    rows = []
    if update and todo:
        log(f"  KBL 심판 정보 {len(todo)}경기 확인 중...")
        fails = 0
        for gid in todo:
            try:
                crew = _fetch_judges(gid)
            except Exception:
                fails += 1
                if fails >= 5:
                    log("  KBL 심판 정보 수집이 계속 실패해 중단합니다(다음 실행 때 이어서).")
                    break
                continue
            if crew:
                rows.append(dict(zip(cols, [gid] + (crew + ["", ""])[:3])))
    if rows:
        old = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
        old.to_csv(REFS, index=False)
    return old


def load_schedule(mapper: TeamMapper | None = None) -> pd.DataFrame | None:
    """KBL 예정 경기 (시작시각 KST). today.txt 의 KBL 시간 보정/검증용."""
    path = DIR / "schedule.csv"
    if not path.exists():
        return None
    mapper = mapper or TeamMapper()
    df = pd.read_csv(path, dtype=str)
    df["home"] = [mapper.to_data("KBL", x) for x in df["home"]]
    df["away"] = [mapper.to_data("KBL", x) for x in df["away"]]
    df["start_kst"] = pd.to_datetime(df["start_kst"]).dt.tz_localize(config.KST)
    return df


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
