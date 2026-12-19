"""프로젝트 전체 설정. 숫자를 바꿔 실험하려면 이 파일만 고치면 된다."""
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "models"
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

TODAY_FILE = INPUT_DIR / "today.txt"
TEAM_MAP_FILE = DATA_DIR / "team_map.csv"
HISTORY_FILE = OUTPUT_DIR / "history.csv"
COMBO_HISTORY_FILE = OUTPUT_DIR / "combo_history.csv"

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")

# 리그별 설정
LEAGUES = {
    "NBA": {
        "local_tz": ET,          # 데이터의 경기 날짜가 기록되는 현지 시간대
        "n_seasons": 3,          # 최근 몇 시즌을 학습에 쓸지
        "elo_k": 20.0,
        "elo_home_adv": 70.0,    # 홈 어드밴티지(Elo 점수)
        "elo_season_carry": 0.75,  # 새 시즌에 이전 Elo를 얼마나 유지할지(나머지는 평균으로 회귀)
        "avg_team_pts": 114.0,   # 첫 시즌 시작 시 리그 평균 팀 득점 초기값
        "lg_avg_k": 20.0,        # 새 시즌 리그 평균 득점을 얼마나 빨리 따라갈지 (작을수록 빠름)
    },
    "KBL": {
        "local_tz": KST,
        "n_seasons": 3,
        "elo_k": 24.0,
        "elo_home_adv": 50.0,
        "elo_season_carry": 0.70,
        "avg_team_pts": 80.0,
        "lg_avg_k": 20.0,
    },
}

ELO_INIT = 1500.0
REST_CAP = 3          # 휴식일 수 상한 (3일 이상은 같은 것으로 본다)
MIN_HISTORY_GAMES = 10  # 학습 시 양 팀 모두 이만큼 경기 기록이 쌓인 경기만 사용(초반 잡음 제거)

# 로지스틱 회귀 정규화 강도 (작을수록 강한 규제)
LOGREG_C = 1.0

# 심판 성향을 총점(언오바) 모델에 넣을지.
# KBL 실제 데이터 백테스트에서 효과가 없어(상관 0.02, 오차 개선 없음) 기본은 끔 → 리포트에 정보로만 표시.
REF_IN_MODEL = False
NBA_REF_MAX_PER_RUN = 300   # NBA 과거 심판 기록은 한 번 실행에 이만큼씩만 채움 (처음엔 3,000경기 이상이라 오래 걸림)

# 조합 추천
TOP_N = 3

# KBL 온라인 수집 (검증되지 않은 엔드포인트, 실패하면 CSV로 자동 대체)
KBL_SCRAPE_ENABLED = True
KBL_TIMEOUT = 15
