"""input/today.txt 읽기.

한 줄 = 한 선택지(경기번호 하나). 두 가지 형식을 모두 읽는다.
  (1) 승패 전용 7칸:  경기번호, 리그, 시작시간, 홈팀, 원정팀, 홈승배당, 원정승배당
  (2) 종류 포함 9칸:  경기번호, 리그, 시작시간, 홈팀, 원정팀, 종류, 기준점, 배당1, 배당2
      종류   기준점                      배당1          배당2
      승패   (비움)                      승(홈팀 승)    패(원정팀 승)
      핸디   홈팀 기준 핸디 (예: -5.5)   핸디승         핸디패
      언오바 총점 기준점 (예: 218.5)     언더           오버     ← 베트맨 표시 순서
      배당 앞에 U/O 를 붙이면(U1.85, O1.90) 순서와 상관없이 언더/오버로 인식한다.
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


MARKETS = {
    "승패": ["승패", "일반", "ML", "WL", "승"],
    "핸디": ["핸디", "핸디캡", "H", "HC", "HANDICAP"],
    "언오바": ["언오바", "언더오버", "언오", "UO", "U/O", "OU", "O/U"],
}


def market_of(s: str) -> str | None:
    u = s.strip().upper().replace(" ", "")
    for m, names in MARKETS.items():
        if u in [n.upper() for n in names]:
            return m
    return None


@dataclass
class ProtoGame:
    no: str
    league: str
    start_kst: datetime | None
    home_kr: str
    away_kr: str
    market: str          # 승패 / 핸디 / 언오바
    line: float | None   # 핸디: 홈팀 핸디, 언오바: 총점 기준점
    odds1: float         # 승패: 승, 핸디: 핸디승, 언오바: 언더
    odds2: float         # 승패: 패, 핸디: 핸디패, 언오바: 오버
    time_note: str = ""
    row: int = 0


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


def _is_time_token(tok: str) -> bool:
    return bool(re.match(r"^\d{1,2}:\d{2}$", tok)) or tok.upper() in TZ_ALIASES


def _split(line: str) -> list[str]:
    if "," in line:
        return [p.strip() for p in line.split(",")]
    if "\t" in line:
        return [p.strip() for p in line.split("\t")]
    # 공백 구분: 날짜 뒤의 시각·시간대 토큰을 시간 칸으로 합친다
    tok = line.split()
    if len(tok) < 3:
        return tok
    i, time_parts = 3, [tok[2]]
    while i < len(tok) and _is_time_token(tok[i]):
        time_parts.append(tok[i]); i += 1
    return tok[:2] + [" ".join(time_parts)] + tok[i:]


def _league(s: str) -> str:
    u = s.upper().replace(" ", "")
    if "NBA" in u:
        return "NBA"
    if "KBL" in u or "남자농구" in u or "남농" in u:
        return "KBL"
    raise ValueError(f"리그는 NBA 또는 KBL 이어야 합니다: '{s}'")


def _odds(tok: str) -> tuple[str, float]:
    """'1.85' / 'U1.85' / 'O 1.90' / '언1.85' → (태그, 배당)."""
    m = re.match(r"^\s*(U|O|언더|오버|언|오)?\s*([0-9]+(?:\.[0-9]+)?)\s*$", tok, re.I)
    if not m:
        raise ValueError(f"배당이 숫자가 아닙니다: '{tok}'")
    tag = (m.group(1) or "").upper()
    tag = {"언더": "U", "언": "U", "오버": "O", "오": "O"}.get(tag, tag)
    return tag, float(m.group(2))


def parse_line(parts: list[str], now: datetime, row: int = 0) -> ProtoGame:
    if len(parts) == 7:
        no, lg, tm, home, away, o1, o2 = parts
        market, line = "승패", None
    elif len(parts) in (8, 9) and market_of(parts[5]):
        no, lg, tm, home, away, mk = parts[:6]
        market = market_of(mk)
        rest = parts[6:]
        if len(rest) == 2:          # 기준점 칸 생략 (승패만 가능)
            rest = [""] + rest
        ln, o1, o2 = rest
        line = float(ln) if ln.strip() else None
        if market != "승패" and line is None:
            raise ValueError(f"{market} 은(는) 기준점이 필요합니다")
    else:
        raise ValueError(f"칸 수가 맞지 않습니다({len(parts)}칸). 승패 7칸 또는 종류 포함 9칸")
    (t1, v1), (t2, v2) = _odds(o1), _odds(o2)
    if market == "언오바" and {t1, t2} == {"U", "O"} and t1 == "O":
        v1, v2 = v2, v1                     # 항상 odds1=언더, odds2=오버
    start, note = parse_time(tm, now)
    return ProtoGame(no, _league(lg), start, home, away, market, line, v1, v2, note, row)


def read_today(path=config.TODAY_FILE, now: datetime | None = None):
    """(선택지 목록, 오류 메시지 목록). 잘못된 줄은 건너뛰고 오류로 보고."""
    now = now or datetime.now(config.KST)
    games, errors = [], []
    if not path.exists():
        return games, [f"{path} 파일이 없습니다."]
    for i, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = _split(line)
        if "경기번호" in parts[0] or parts[0] in ("번호", "no", "NO"):   # 제목줄
            continue
        try:
            games.append(parse_line(parts, now, i))
        except ValueError as e:
            errors.append(f"{i}행: {e} → {line}")
    return games, errors
