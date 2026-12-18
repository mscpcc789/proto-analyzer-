"""한글 팀명(프로토 표기) <-> 데이터 팀명(NBA 약어, KBL 표준명) 매칭표.

data/team_map.csv 한 줄 = 한 팀.  aliases 칸에 '|'로 별칭을 원하는 만큼 넣으면 된다.
매칭 순서: (1) 공백·대소문자 무시 완전일치 → (2) 앞부분 일치가 한 팀뿐일 때.
"""
import csv
import re

import config


def _norm(s: str) -> str:
    return re.sub(r"[\s.\-_·]", "", str(s)).lower()


class TeamMapper:
    def __init__(self, path=config.TEAM_MAP_FILE):
        self.alias = {}   # (league, norm_alias) -> data_name
        self.names = {}   # league -> set(data_name)
        self.display = {}  # (league, data_name) -> 대표 한글명
        with open(path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                lg = row["league"].strip().upper()
                dn = row["data_name"].strip()
                self.names.setdefault(lg, set()).add(dn)
                self.display[(lg, dn)] = row["aliases"].split("|")[0].strip()
                for a in [dn] + row["aliases"].split("|"):
                    if a.strip():
                        self.alias[(lg, _norm(a))] = dn

    def to_data(self, league: str, name: str) -> str:
        """한글/별칭 팀명을 데이터 팀명으로 바꾼다. 못 찾으면 ValueError."""
        lg = league.upper()
        key = _norm(name)
        if (lg, key) in self.alias:
            return self.alias[(lg, key)]
        cands = {dn for (l, a), dn in self.alias.items()
                 if l == lg and len(key) >= 2 and (a.startswith(key) or key.startswith(a))}
        if len(cands) == 1:
            return cands.pop()
        hint = f" (후보 여러 개: {sorted(cands)})" if cands else ""
        raise ValueError(f"[{lg}] 팀명 '{name}'을(를) 매칭표에서 찾지 못했습니다{hint}. "
                         f"data/team_map.csv 의 aliases 칸에 추가하세요.")

    def korean(self, league: str, data_name: str) -> str:
        """표시용 대표 한글명 (aliases 첫 번째)."""
        return self.display.get((league.upper(), data_name), data_name)
