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
