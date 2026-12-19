"""피처 계산 (NBA/KBL 공통).

경기 데이터 공통 형식 (DataFrame 컬럼):
    game_id, season, date(현지 날짜 YYYY-MM-DD), home, away, home_pts, away_pts

경기를 날짜순으로 하나씩 처리하면서 '경기 시작 전' 시점의 팀 상태로 피처를 만든다
(미래 정보 누수 없음). 학습이 끝난 뒤 같은 상태로 오늘 경기의 피처도 만든다.

피처 (모두 홈팀 관점):
    elo_diff       홈 Elo + 홈어드밴티지 - 원정 Elo
    l10_diff       최근 10경기 승률 차 (홈 - 원정)
    home_home_wpct 홈팀의 이번 시즌 홈경기 승률
    away_away_wpct 원정팀의 이번 시즌 원정경기 승률
    margin_diff    이번 시즌 평균 득실마진 차 (홈 - 원정)
    home_b2b       홈팀이 연전(전날 경기)인지 0/1
    away_b2b       원정팀이 연전인지 0/1
    rest_diff      휴식일 수 차 (홈 - 원정), 0~REST_CAP 로 자름
"""
from collections import deque
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

import config

FEATURES = ["elo_diff", "l10_diff", "home_home_wpct", "away_away_wpct",
            "margin_diff", "home_b2b", "away_b2b", "rest_diff"]
# 점수차(핸디캡) 회귀: 승패 피처 그대로
MARGIN_FEATURES = FEATURES
# 총점(언더오버) 회귀: '현재 리그 평균 총점'에서 얼마나 벗어날지를 예측한다.
#   rel_season / rel_l10 = 양 팀 (득점+실점) 합 - 리그 평균의 4배  (시즌 / 최근 10경기)
# 시즌마다 리그 전체 득점이 크게 바뀌어도(예: KBL 156→168점) 치우치지 않게 하기 위함.
TOTAL_FEATURES = ["rel_season", "rel_l10", "home_b2b", "away_b2b", "rest_sum"]
if config.REF_IN_MODEL:
    TOTAL_FEATURES = TOTAL_FEATURES + ["ref_dev"]
# ref_dev: 오늘 심판들이 맡았던 과거 경기에서 총점이 '팀 기준 예상 총점'보다 평균 몇 점 높았/낮았는지
#          (경기 수가 적으면 0 쪽으로 축소). 심판 정보가 없으면 0.
REF_SHRINK = 15.0     # 심판 1명당 이 정도 경기 수가 쌓여야 성향을 절반쯤 믿는다


@dataclass
class RefState:
    n: int = 0
    dev_sum: float = 0.0     # (실제 총점 - 팀 기준 예상 총점) 합
    total_sum: float = 0.0
    overs: int = 0           # 팀 기준 예상보다 높게 나온 경기 수



@dataclass
class TeamState:
    elo: float = config.ELO_INIT
    season: str = ""
    last10: deque = field(default_factory=lambda: deque(maxlen=10))
    home_w: int = 0
    home_n: int = 0
    away_w: int = 0
    away_n: int = 0
    margin_sum: float = 0.0
    pf_sum: float = 0.0       # 이번 시즌 득점 합
    pa_sum: float = 0.0       # 이번 시즌 실점 합
    season_n: int = 0
    total_n: int = 0
    last_date: date | None = None


def _shrunk_pct(w, n, k=4.0):
    """경기 수가 적을 때 0.5 쪽으로 당겨주는 승률."""
    return (w + 0.5 * k) / (n + k)


class FeatureBuilder:
    def __init__(self, league: str, game_refs: dict | None = None):
        """game_refs: {game_id: [주심, 부심1, 부심2]} (없으면 심판 피처는 0)"""
        cfg = config.LEAGUES[league]
        self.game_refs = game_refs or {}
        self.refs: dict[str, RefState] = {}
        self.ref_all = RefState()   # 심판 정보가 있는 모든 경기 (기준선)
        self.league = league
        self.k = cfg["elo_k"]
        self.hfa = cfg["elo_home_adv"]
        self.carry = cfg["elo_season_carry"]
        self.teams: dict[str, TeamState] = {}
        # 리그 평균 팀 득점 (시즌별, 시즌 초반엔 지난 시즌 값 쪽으로 당김)
        self.lg_season = ""
        self.lg_prior = cfg["avg_team_pts"]
        self.lg_pts = 0.0
        self.lg_n = 0
        self.lg_k = cfg.get("lg_avg_k", 20.0)  # 시즌 초반 리그 평균을 지난 시즌 값에 붙잡아 둘 정도(팀-경기 수)

    # ---- 상태 관리 -------------------------------------------------------
    def _team(self, name: str, season: str) -> TeamState:
        t = self.teams.setdefault(name, TeamState())
        if t.season != season:           # 새 시즌: Elo 평균 회귀 + 시즌 기록 초기화
            if t.season:
                t.elo = self.carry * t.elo + (1 - self.carry) * config.ELO_INIT
            t.season = season
            t.home_w = t.home_n = t.away_w = t.away_n = 0
            t.margin_sum = 0.0
            t.pf_sum = t.pa_sum = 0.0
            t.season_n = 0
        return t

    def _league(self, season: str) -> float:
        if season != self.lg_season:
            if self.lg_n:
                self.lg_prior = self.lg_pts / self.lg_n
            self.lg_season, self.lg_pts, self.lg_n = season, 0.0, 0
        k = self.lg_k
        return (self.lg_pts + self.lg_prior * k) / (self.lg_n + k)

    @staticmethod
    def _rest(t: TeamState, d: date):
        if t.last_date is None:
            return config.REST_CAP, 0
        rest = (d - t.last_date).days - 1          # 전날 경기 = 휴식 0일
        rest = int(min(max(rest, 0), config.REST_CAP))
        return rest, int(rest == 0)

    def elo_prob(self, home: str, away: str) -> float:
        h = self.teams.get(home, TeamState()).elo
        a = self.teams.get(away, TeamState()).elo
        return 1.0 / (1.0 + 10 ** (-(h + self.hfa - a) / 400.0))

    # ---- 피처 ------------------------------------------------------------
    # ---- 심판 ------------------------------------------------------------
    def ref_dev(self, crew) -> float:
        """심판진의 총점 성향(점). 주심은 2배 가중."""
        crew = [c for c in (crew or []) if c]
        if not crew:
            return 0.0
        w = [2.0] + [1.0] * (len(crew) - 1)
        base = self.ref_all.dev_sum / self.ref_all.n if self.ref_all.n else 0.0
        devs = [((self.refs[c].dev_sum - base * self.refs[c].n) / (self.refs[c].n + REF_SHRINK))
                if c in self.refs else 0.0 for c in crew]
        return float(np.dot(w, devs) / sum(w))

    def ref_summary(self, name: str) -> dict:
        r = self.refs.get(name)
        if not r or not r.n:
            return {"경기수": 0}
        base = self.ref_all.dev_sum / self.ref_all.n if self.ref_all.n else 0.0
        return {"경기수": r.n, "평균총점": r.total_sum / r.n,
                "다른심판대비": r.dev_sum / r.n - base,          # + 면 총점이 더 높게 나오는 편
                "오버비율": r.overs / r.n,                        # 팀 기준 예상 총점보다 높았던 비율
                "성향(축소)": (r.dev_sum - base * r.n) / (r.n + REF_SHRINK)}

    def _update_refs(self, crew, total, naive):
        crew = [c for c in (crew or []) if c]
        if crew:
            self.ref_all.n += 1
            self.ref_all.dev_sum += total - naive
        for c in crew:
            st = self.refs.setdefault(c, RefState())
            st.n += 1
            st.dev_sum += total - naive
            st.total_sum += total
            st.overs += int(total > naive)

    def features_for(self, home: str, away: str, d: date, season: str, crew=None) -> dict:
        h = self._team(home, season)
        a = self._team(away, season)
        h_rest, h_b2b = self._rest(h, d)
        a_rest, a_b2b = self._rest(a, d)
        l10 = lambda t: _shrunk_pct(sum(x[0] for x in t.last10), len(t.last10))
        mg = lambda t: t.margin_sum / (t.season_n + 3.0)   # 시즌 초반 0 쪽으로 축소
        lg = self._league(season)
        avg = lambda total, n, k: (total + lg * k) / (n + k)  # 리그 평균 쪽으로 축소한 평균
        h_pf, h_pa = avg(h.pf_sum, h.season_n, 5), avg(h.pa_sum, h.season_n, 5)
        a_pf, a_pa = avg(a.pf_sum, a.season_n, 5), avg(a.pa_sum, a.season_n, 5)
        p10 = lambda t, i: avg(sum(x[i] for x in t.last10), len(t.last10), 3)
        return {
            "rel_season": h_pf + h_pa + a_pf + a_pa - 4 * lg,
            "rel_l10": p10(h, 2) + p10(h, 3) + p10(a, 2) + p10(a, 3) - 4 * lg,
            "lg_avg": lg,
            "naive_total": (h_pf + h_pa + a_pf + a_pa) / 2,   # 팀 득실만으로 본 예상 총점
            "ref_dev": self.ref_dev(crew),
            "rest_sum": h_rest + a_rest,
            "elo_diff": h.elo + self.hfa - a.elo,
            "l10_diff": l10(h) - l10(a),
            "home_home_wpct": _shrunk_pct(h.home_w, h.home_n),
            "away_away_wpct": _shrunk_pct(a.away_w, a.away_n),
            "margin_diff": mg(h) - mg(a),
            "home_b2b": h_b2b,
            "away_b2b": a_b2b,
            "rest_diff": h_rest - a_rest,
        }

    def update(self, home, away, d: date, season, home_pts, away_pts):
        h = self._team(home, season)
        a = self._team(away, season)
        margin = home_pts - away_pts
        hw = 1 if margin > 0 else 0
        # Elo (득실차 보정 포함)
        diff = h.elo + self.hfa - a.elo
        exp_h = 1.0 / (1.0 + 10 ** (-diff / 400.0))
        winner_diff = diff if hw else -diff
        mult = ((abs(margin) + 3) ** 0.8) / (7.5 + 0.006 * winner_diff)
        delta = self.k * mult * (hw - exp_h)
        h.elo += delta
        a.elo -= delta
        # 기록
        h.last10.append((hw, margin, home_pts, away_pts))
        a.last10.append((1 - hw, -margin, away_pts, home_pts))
        h.pf_sum += home_pts; h.pa_sum += away_pts
        a.pf_sum += away_pts; a.pa_sum += home_pts
        self._league(season)
        self.lg_pts += home_pts + away_pts
        self.lg_n += 2
        h.home_n += 1; h.home_w += hw
        a.away_n += 1; a.away_w += 1 - hw
        h.margin_sum += margin; a.margin_sum -= margin
        h.season_n += 1; a.season_n += 1
        h.total_n += 1; a.total_n += 1
        h.last_date = d; a.last_date = d

    # ---- 일괄 처리 -------------------------------------------------------
    def build(self, games: pd.DataFrame) -> pd.DataFrame:
        """모든 경기를 날짜순으로 처리하며 (피처 + 결과) 학습 테이블을 만든다."""
        g = games.sort_values(["date", "game_id"]).reset_index(drop=True)
        rows = []
        for r in g.itertuples(index=False):
            d = pd.Timestamp(r.date).date()
            crew = self.game_refs.get(str(r.game_id))
            f = self.features_for(r.home, r.away, d, r.season, crew)
            f["elo_prob"] = self.elo_prob(r.home, r.away)
            f["min_hist"] = min(self.teams[r.home].total_n, self.teams[r.away].total_n)
            f.update(game_id=r.game_id, season=r.season, date=r.date, home=r.home,
                     away=r.away, home_win=int(r.home_pts > r.away_pts),
                     margin=r.home_pts - r.away_pts, total=r.home_pts + r.away_pts,
                     total_dev=r.home_pts + r.away_pts - 2 * f["lg_avg"])
            rows.append(f)
            self._update_refs(crew, r.home_pts + r.away_pts, f["naive_total"])
            self.update(r.home, r.away, d, r.season, r.home_pts, r.away_pts)
        return pd.DataFrame(rows)


def season_of(league: str, d: date) -> str:
    """날짜가 속한 시즌 라벨 (예: 2026-27). 두 리그 모두 10월에 시즌 시작."""
    y = d.year if d.month >= 8 else d.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def validate_games(df: pd.DataFrame) -> pd.DataFrame:
    need = ["game_id", "season", "date", "home", "away", "home_pts", "away_pts"]
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ValueError(f"경기 데이터에 컬럼이 없습니다: {miss}")
    df = df[need].dropna().copy()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    df["home_pts"] = df["home_pts"].astype(int)
    df["away_pts"] = df["away_pts"].astype(int)
    df["season"] = df["season"].astype(str)
    df = df[df["home_pts"] != df["away_pts"]]
    return df.drop_duplicates("game_id").reset_index(drop=True)
