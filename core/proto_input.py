"""input/today.txt 읽기.

한 줄 = 한 경기:  경기번호, 리그, 시작시간, 홈팀, 원정팀, 홈승배당, 원정승배당
- 구분자: 쉼표 또는 탭 (공백 구분도 대부분 인식)
- '#'으로 시작하는 줄과 빈 줄은 무시, 첫 줄이 제목줄이어도 자동으로 건너뜀
- 시작시간 예:  2026-12-19 09:30 / 12-19 09:30 / 12/19(토) 19:00 / 2026.12.19 19:00
  기본은 한국시간(KST). 끝에 ET/EST/EDT(미국 동부), CT, MT, PT 를 붙이면 미국 시간으로 보고
  한국시간으로 변환한다.  NBA 경기는 시간을 '?' 로 두면 NBA 공식 일정에서 찾아 채운다.
"""
import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import config

TZ_ALIASES = {
    "KST": config.KST, "ET": config.ET, "EST": config.ET, "EDT": config.ET,
    "CT": ZoneInfo("America/Chicago"), "CST": ZoneInfo("America/Chicago"), "CDT": ZoneInfo("America/Chicago"),
    "MT": ZoneInfo("America/Denver"), "MST": ZoneInfo("America/Denver"), "MDT": ZoneInfo("America/Denver"),
    "PT": ZoneInfo("America/Los_Angeles"), "PST": ZoneInfo("America/Los_Angeles"),
    "PDT": ZoneInfo("America/Los_Angeles"),
}


@dataclass
class ProtoGame:
    no: str
    league: str
    start_kst: datetime | None
    home_kr: str
    away_kr: str
    odds_home: float
    odds_away: float
    time_note: str = ""
    line: int = 0


def parse_time(text: str, now: datetime) -> tuple[datetime | None, str]:
    """시간 문자열 → (KST aware datetime, 메모). '?'/빈값이면 (None, '')."""
    t = text.strip()
    if t in ("", "?", "-"):
        return None, ""
    t = re.sub(r"\([^)]*\)", " ", t)          # (토), (Sat) 같은 요일 제거
    tz, note = config.KST, ""
    m = re.search(r"\b([A-Za-z]{2,3})\s*$", t)
    if m and m.group(1).upper() in TZ_ALIASES:
        tz = TZ_ALIASES[m.group(1).upper()]
        if tz is not config.KST:
            note = f"{m.group(1).upper()}→KST 변환"
        t = t[:m.start()].strip()
    m = re.match(r"^(?:(\d{4})[-./])?(\d{1,2})[-./](\d{1,2})\.?\s+(\d{1,2}):(\d{2})$", re.sub(r"\s+", " ", t))
    if not m:
        raise ValueError(f"시간 형식을 알 수 없습니다: '{text}' (예: 2026-12-19 09:30)")
    y, mo, d, hh, mm = m.groups()
    local_now = now.astimezone(tz)
    if y:
        dt = datetime(int(y), int(mo), int(d), int(hh), int(mm), tzinfo=tz)
    else:  # 연도 생략: 지금과 가장 가까운 연도로 (12월에 1월 경기 입력하는 경우 대비)
        cands = [datetime(local_now.year + k, int(mo), int(d), int(hh), int(mm), tzinfo=tz)
                 for k in (-1, 0, 1)]
        dt = min(cands, key=lambda c: abs((c - local_now).total_seconds()))
    return dt.astimezone(config.KST), note


def _split(line: str) -> list[str]:
    if "," in line:
        parts = [p.strip() for p in line.split(",")]
    elif "\t" in line:
        parts = [p.strip() for p in line.split("\t")]
    else:   # 공백 구분: 시간 부분(2~3토큰)을 다시 합친다
        tok = line.split()
        extra = len(tok) - 7
        if extra < 0:
            return tok
        parts = tok[:2] + [" ".join(tok[2:3 + extra])] + tok[3 + extra:]
    return [p for p in parts if p != ""] if len(parts) > 7 else parts


def _league(s: str) -> str:
    u = s.upper().replace(" ", "")
    if "NBA" in u:
        return "NBA"
    if "KBL" in u or "남자농구" in u or "남농" in u:
        return "KBL"
    raise ValueError(f"리그는 NBA 또는 KBL 이어야 합니다: '{s}'")


def read_today(path=config.TODAY_FILE, now: datetime | None = None):
    """(경기 목록, 오류 메시지 목록)을 돌려준다. 잘못된 줄은 건너뛰고 오류로 보고."""
    now = now or datetime.now(config.KST)
    games, errors = [], []
    if not path.exists():
        return games, [f"{path} 파일이 없습니다."]
    for i, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = _split(line)
        if len(parts) != 7:
            errors.append(f"{i}행: 칸이 7개가 아닙니다({len(parts)}개) → {line}")
            continue
        no, lg, tm, home, away, oh, oa = parts
        try:
            oh_f, oa_f = float(oh), float(oa)
        except ValueError:
            if i == 1 or not games:   # 제목줄
                continue
            errors.append(f"{i}행: 배당이 숫자가 아닙니다 → {line}")
            continue
        try:
            start, note = parse_time(tm, now)
            games.append(ProtoGame(no, _league(lg), start, home, away, oh_f, oa_f, note, i))
        except ValueError as e:
            errors.append(f"{i}행: {e}")
    return games, errors
