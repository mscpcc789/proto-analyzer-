"""input/referees.txt — 심판을 직접 입력/수정할 때 (자동 수집보다 우선).

한 줄 = 한 경기:  리그, 홈팀, 원정팀, 주심, 부심1, 부심2
  NBA, 뉴욕, 워싱턴, Zach Zarba, Scott Foster, Dannica Baroody
  KBL, 부산KCC, 울산모비스, 장준혁, 이태희, 김수연
NBA 심판 이름은 영어 그대로(공식 표기) 적어야 과거 기록과 연결됩니다.
"""
import config
from core.team_map import TeamMapper

PATH = config.INPUT_DIR / "referees.txt"


def read_manual(mapper: TeamMapper, log=print) -> dict:
    out = {}
    if not PATH.exists():
        return out
    for i, raw in enumerate(PATH.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in (line.split(",") if "," in line else line.split("\t"))]
        if len(parts) < 4:
            log(f"  [심판 입력 오류] {i}행: 리그, 홈팀, 원정팀, 주심 은 꼭 필요합니다 → {line}")
            continue
        lg = parts[0].upper()
        try:
            key = (lg, mapper.to_data(lg, parts[1]), mapper.to_data(lg, parts[2]))
        except ValueError as e:
            log(f"  [심판 입력 오류] {i}행: {e}")
            continue
        out[key] = [p for p in parts[3:6] if p]
    return out
