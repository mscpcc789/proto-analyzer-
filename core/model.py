"""로지스틱 회귀 학습·검증·저장 (종목별로 따로)."""
import inspect
import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import config
from core.features import FEATURES


def _new_model():
    # scikit-learn 1.10부터 C 대신 alpha(=1/C)를 쓴다. 버전에 맞게 선택.
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        lr = LogisticRegression(alpha=1.0 / config.LOGREG_C, max_iter=1000)
    else:
        lr = LogisticRegression(C=config.LOGREG_C, max_iter=1000)
    return make_pipeline(StandardScaler(), lr)


def _usable(table: pd.DataFrame) -> pd.DataFrame:
    return table[table["min_hist"] >= config.MIN_HISTORY_GAMES]


def calibration_table(y, p, bins=10) -> pd.DataFrame:
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    rows = []
    for b in range(bins):
        m = idx == b
        if m.sum() == 0:
            continue
        rows.append({"구간": f"{edges[b]:.0%}~{edges[b+1]:.0%}", "경기수": int(m.sum()),
                     "평균예측": round(float(p[m].mean()), 3),
                     "실제홈승률": round(float(y[m].mean()), 3),
                     "차이": round(float(y[m].mean() - p[m].mean()), 3)})
    return pd.DataFrame(rows)


def validate(table: pd.DataFrame, valid_season: str | None = None) -> dict:
    """마지막 시즌을 떼어 검증: 이전 시즌으로 학습 → 마지막 시즌 예측."""
    t = _usable(table)
    seasons = sorted(t["season"].unique())
    if len(seasons) < 2:
        return {"error": f"검증하려면 시즌이 2개 이상 필요합니다 (현재 {seasons})"}
    vs = valid_season or seasons[-1]
    tr, te = t[t["season"] != vs], t[t["season"] == vs]
    tr = tr[tr["season"] < vs]
    if len(te) < 20 or len(tr) < 50:
        return {"error": f"검증 데이터 부족 (학습 {len(tr)}, 검증 {len(te)})"}
    m = _new_model().fit(tr[FEATURES], tr["home_win"])
    p = m.predict_proba(te[FEATURES])[:, 1]
    y = te["home_win"].to_numpy()
    pe = te["elo_prob"].to_numpy()
    return {
        "valid_season": vs, "train_games": len(tr), "valid_games": len(te),
        "accuracy": accuracy_score(y, p > 0.5),
        "log_loss": log_loss(y, p, labels=[0, 1]),
        "brier": brier_score_loss(y, p),
        "home_always_acc": float(y.mean()),
        "elo_only_acc": accuracy_score(y, pe > 0.5),
        "elo_only_log_loss": log_loss(y, pe, labels=[0, 1]),
        "calibration": calibration_table(y, p),
    }


def train_full(table: pd.DataFrame):
    t = _usable(table)
    return _new_model().fit(t[FEATURES], t["home_win"]), len(t)


def save(league: str, model, meta: dict):
    config.MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(model, config.MODEL_DIR / f"{league.lower()}_logreg.joblib")
    meta = {k: v for k, v in meta.items() if k != "calibration"}
    meta["saved_at"] = datetime.now(config.KST).isoformat(timespec="seconds")
    with open(config.MODEL_DIR / f"{league.lower()}_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2, default=float)


def coefficients(model) -> pd.DataFrame:
    lr = model[-1]
    return pd.DataFrame({"피처": FEATURES, "계수(표준화)": np.round(lr.coef_[0], 3)})


def predict(model, feats: list[dict]) -> np.ndarray:
    return model.predict_proba(pd.DataFrame(feats)[FEATURES])[:, 1]


# ---------------------------------------------------------------------------
# 점수 모델: 점수차(핸디캡용)와 총점(언더오버용)을 선형 회귀로 예측하고,
# 실제 값이 '예측값 ± 표준편차(sd)'의 정규분포를 따른다고 보고 확률을 계산한다.
# sd 는 검증 시즌의 실제 오차(RMSE)를 쓴다 → 확률이 과신하지 않도록.
# ---------------------------------------------------------------------------
from math import erf, sqrt

from sklearn.linear_model import Ridge

from core.features import MARGIN_FEATURES, TOTAL_FEATURES

# 이름: (피처, 학습 목표 컬럼, 기준값 컬럼)
#   총점은 '리그 평균 총점(2×lg_avg)에서 벗어난 정도'를 학습하고, 예측할 때 기준값을 다시 더한다.
SCORE_TARGETS = {"margin": (MARGIN_FEATURES, "margin", None),
                 "total": (TOTAL_FEATURES, "total_dev", "lg_avg")}


def _base(df, base_col):
    return 0.0 if base_col is None else 2 * df[base_col].to_numpy()


def _reg():
    return make_pipeline(StandardScaler(), Ridge(alpha=10.0))


def validate_scores(table: pd.DataFrame, valid_season: str | None = None) -> dict:
    t = _usable(table)
    seasons = sorted(t["season"].unique())
    if len(seasons) < 2:
        return {}
    vs = valid_season or seasons[-1]
    tr, te = t[t["season"] < vs], t[t["season"] == vs]
    if len(te) < 20 or len(tr) < 50:
        return {}
    out = {}
    for target, (feats, y, base) in SCORE_TARGETS.items():
        m = _reg().fit(tr[feats], tr[y])
        err = te[target].to_numpy() - (m.predict(te[feats]) + _base(te, base))
        rmse = float(np.sqrt((err ** 2).mean()))
        out[target] = {"mae": float(np.abs(err).mean()), "rmse": rmse, "bias": float(err.mean()),
                       "within_1sd": float((np.abs(err) <= rmse).mean())}
    return out


def train_scores(table: pd.DataFrame, valid: dict) -> dict:
    """{'margin': (모델, sd), 'total': (모델, sd)}"""
    t = _usable(table)
    out = {}
    for target, (feats, y, base) in SCORE_TARGETS.items():
        m = _reg().fit(t[feats], t[y])
        sd = valid.get(target, {}).get("rmse")
        if not sd:   # 검증 불가 시 학습 오차를 조금 키워서 사용
            sd = float(np.std(t[y] - m.predict(t[feats]))) * 1.1
        out[target] = (m, sd)
    return out


def predict_score(score_models: dict, feat: dict) -> dict:
    X = pd.DataFrame([feat])
    out = {}
    for t, (m, sd) in score_models.items():
        feats, _, base = SCORE_TARGETS[t]
        mu = float(m.predict(X[feats])[0]) + (float(_base(X, base)[0]) if base else 0.0)
        out[t] = (mu, sd)
    return out


def _cdf(x, mu, sd):
    return 0.5 * (1 + erf((x - mu) / (sd * sqrt(2))))


def p_above(mu, sd, t):
    """P(실제 점수 > t). 점수는 정수이므로 연속성 보정.
    t가 정수(예: 기준점 220)면 같은 값은 적중 아님(보수적으로 '미적중' 처리)."""
    cut = t + 0.5 if float(t).is_integer() else t
    return 1 - _cdf(cut, mu, sd)


def p_below(mu, sd, t):
    cut = t - 0.5 if float(t).is_integer() else t
    return _cdf(cut, mu, sd)


def save_scores(league: str, score_models: dict):
    joblib.dump(score_models, config.MODEL_DIR / f"{league.lower()}_scores.joblib")
