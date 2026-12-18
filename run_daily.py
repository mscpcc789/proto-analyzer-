"""매일 실행: python run_daily.py

1) 데이터 갱신 (NBA: nba_api, KBL: 온라인 수집 → 실패 시 data/kbl/games.csv)
2) 리그별 피처 생성 → 로지스틱 회귀 검증(마지막 시즌) → 전체 재학습
3) input/today.txt 읽기 (승패·핸디·언오바) → 선택지별 확률·엣지·EV
4) 지금~내일 23:59(KST) 경기의 모든 선택지로 2폴더 조합 추천 (EV 상위 3 / 확률 상위 3)
5) output/날짜.csv, output/날짜_조합.csv 저장 + history.csv 누적 + 지난 예측 자동 채점
"""
import argparse
import sys
from datetime import datetime, timedelta

import pandas as pd

import config
from core import display, history, model, report
from core.analysis import analyze, window
from core.combos import build_combos, headline, top_combos
from core.features import FeatureBuilder, season_of
from core.proto_input import read_today
from core.team_map import TeamMapper
from sports.kbl import collector as kbl
from sports.nba import collector as nba

COLLECTORS = {"NBA": nba, "KBL": kbl}


def parse_args():
    ap = argparse.ArgumentParser(description="NBA/KBL 승패 예측 + 프로토 2폴더 조합 추천")
    ap.add_argument("--no-fetch", action="store_true", help="인터넷 수집 없이 저장된 데이터만 사용")
    ap.add_argument("--now", help="기준 시각(KST) 강제 지정, 예: '2026-12-18 15:00' (테스트용)")
    ap.add_argument("--input", default=str(config.TODAY_FILE), help="배당 입력 파일 경로")
    ap.add_argument("--no-open", action="store_true", help="실행 후 리포트를 브라우저로 열지 않음")
    return ap.parse_args()


def fill_time(item, schedule, now):
    """시간이 비어 있으면 공식 일정(NBA: UTC→KST, KBL: KST)으로 채우고, 입력값과 다르면 경고."""
    if schedule is None:
        return
    s = schedule[(schedule["home"] == item["home"]) & (schedule["away"] == item["away"])]
    if s.empty:
        return
    ref = item["start_kst"] or now
    s = s.assign(gap=(s["start_kst"] - ref).abs()).sort_values("gap")
    best = s.iloc[0]
    if best["gap"] > timedelta(hours=36):
        return
    official = best["start_kst"].to_pydatetime()
    if item["start_kst"] is None:
        item["start_kst"] = official
        src = "UTC→KST" if item["league"] == "NBA" else "KBL"
        item["note"] = (item["note"] + f" 공식일정 시간 사용({src})").strip()
    elif abs(official - item["start_kst"]) > timedelta(minutes=20):
        item["note"] = (item["note"] + f" ⚠공식일정 {official:%m-%d %H:%M} KST").strip()


def main():
    args = parse_args()
    now = (datetime.strptime(args.now, "%Y-%m-%d %H:%M").replace(tzinfo=config.KST)
           if args.now else datetime.now(config.KST))
    w0, w1 = window(now)
    print(f"실행 시각: {now:%Y-%m-%d %H:%M} KST   추천 대상: {w0:%m-%d %H:%M} ~ {w1:%m-%d %H:%M} KST")

    # ---------- 입력 ----------
    from pathlib import Path
    games, errors = read_today(Path(args.input), now)
    warnings = [f"입력 오류 {e}" for e in errors]   # 리포트 맨 위 경고 배너에 표시
    for e in errors:
        print(f"  [입력 오류] {e}")
    print(f"today.txt: {len(games)}경기 읽음")

    mapper = TeamMapper()
    pend = history._read(config.HISTORY_FILE, history.H_COLS)
    pending_leagues = set(pend.loc[pend["home_pts"].isna(), "league"].dropna())
    leagues = sorted({g.league for g in games} | pending_leagues)

    # ---------- 데이터 + 모델 ----------
    data, builders, models, score_models, model_info = {}, {}, {}, {}, {}
    for lg in leagues:
        print(f"\n[{lg}] 데이터 준비")
        df = COLLECTORS[lg].load_games(update=not args.no_fetch)
        data[lg] = df
        if df.empty:
            print(f"  {lg} 경기 데이터가 없어 예측을 건너뜁니다.")
            if any(g.league == lg for g in games):
                warnings.append(f"{lg} 경기 데이터가 없어 {lg} 경기는 분석하지 못했습니다. "
                                f"인터넷 연결을 확인하고 다시 실행하세요.")
            continue
        last = pd.Timestamp(df["date"].max()).date()
        gap = (now.astimezone(config.LEAGUES[lg]["local_tz"]).date() - last).days
        if gap > 4 and now.month in (10, 11, 12, 1, 2, 3, 4) and any(g.league == lg for g in games):
            warnings.append(f"{lg} 데이터가 {gap}일 전 경기({last})까지만 있습니다. 최신 결과가 반영되지 않았을 수 있어요.")
        print(f"  총 {len(df)}경기, 시즌: {', '.join(sorted(df['season'].unique()))}, 마지막 경기일 {df['date'].max()}")
        fb = FeatureBuilder(lg)
        table = fb.build(df)
        v = model.validate(table)
        if "error" in v:
            print(f"  검증 생략: {v['error']}")
        else:
            if v["accuracy"] < v["home_always_acc"]:
                warnings.append(f"{lg} 승패 모델이 최근 시즌 검증에서 '홈팀 무조건'보다 못했습니다 "
                                f"({v['accuracy']:.0%} vs {v['home_always_acc']:.0%}). 승패 확률은 참고만 하세요.")
            print(f"  검증({v['valid_season']} 시즌, 학습 {v['train_games']} / 검증 {v['valid_games']}경기)")
            print(f"    적중률 {v['accuracy']:.3f}  로그손실 {v['log_loss']:.4f}  브라이어 {v['brier']:.4f}")
            print(f"    비교: 홈팀 무조건 {v['home_always_acc']:.3f} / Elo만 {v['elo_only_acc']:.3f}"
                  f" (로그손실 {v['elo_only_log_loss']:.4f})")
            display.table(v["calibration"], f"{lg} 보정(calibration): 예측 구간별 실제 홈승률")
        sv = model.validate_scores(table)
        if sv:
            mg, tt = sv["margin"], sv["total"]
            print(f"  점수 모델 검증: 점수차 평균오차 {mg['mae']:.1f}점(표준편차 {mg['rmse']:.1f}), "
                  f"총점 평균오차 {tt['mae']:.1f}점(표준편차 {tt['rmse']:.1f})")
            print(f"    ±1 표준편차 안에 든 비율: 점수차 {mg['within_1sd']:.0%}, 총점 {tt['within_1sd']:.0%}"
                  f" (정규분포 가정이 맞으면 약 68%)")
        m, n = model.train_full(table)
        model.save(lg, m, {k: val for k, val in v.items()} | {"trained_games": n, "scores": sv})
        sm = model.train_scores(table, sv)
        model.save_scores(lg, sm)
        display.table(model.coefficients(m), f"{lg} 승패 모델 계수 (전체 {n}경기로 재학습)")
        builders[lg], models[lg], score_models[lg] = fb, m, sm
        model_info[lg] = {"valid": v, "scores": sv, "games": n}

    # ---------- 지난 예측 채점 ----------
    n_set = history.settle(data, now)
    if n_set:
        print(f"\n지난 예측 {n_set}경기 결과 채점 완료")

    # ---------- 오늘 경기 예측 ----------
    schedules = {"NBA": nba.load_schedule() if "NBA" in leagues else None,
                 "KBL": kbl.load_schedule(mapper) if "KBL" in leagues else None}
    items = []
    for g in games:
        try:
            home, away = mapper.to_data(g.league, g.home_kr), mapper.to_data(g.league, g.away_kr)
        except ValueError as e:
            print(f"  [팀명 오류] {g.no}번: {e}")
            warnings.append(f"팀명 오류 {g.no}번: {e}")
            continue
        items.append({"no": g.no, "league": g.league, "start_kst": g.start_kst,
                      "home_kr": g.home_kr, "away_kr": g.away_kr, "home": home, "away": away,
                      "market": g.market, "line": g.line, "odds1": g.odds1, "odds2": g.odds2,
                      "note": g.time_note, "p1": None, "p2": None, "mu": None})
    for it in items:
        fill_time(it, schedules[it["league"]], now)
        if it["start_kst"] is None:
            it["note"] = (it["note"] + " 시작시간을 입력하세요(조합 제외)").strip()
    items.sort(key=lambda x: (x["start_kst"] or now, x["no"]))
    feats = {}   # 같은 경기의 승패/핸디/언오바는 같은 피처를 쓴다
    for it in items:
        lg = it["league"]
        if lg not in models:
            it["note"] = (it["note"] + " 모델없음").strip()
            continue
        fb = builders[lg]
        d = (it["start_kst"] or now).astimezone(config.LEAGUES[lg]["local_tz"]).date()
        fk = (lg, it["home"], it["away"], d)
        if fk not in feats:
            feats[fk] = fb.features_for(it["home"], it["away"], d, season_of(lg, d))
            for t in (it["home"], it["away"]):   # 같은 팀이 이틀 연속 나오면 다음 경기를 연전으로 인식
                st = fb.teams[t]
                if st.last_date is None or d > st.last_date:
                    st.last_date = d
        f = feats[fk]
        if it["market"] == "승패":
            ph = float(model.predict(models[lg], [f])[0])
            it.update(p1=ph, p2=1 - ph, mu=ph)
        else:
            pred = model.predict_score(score_models[lg], f)
            if it["market"] == "핸디":     # 핸디승: 점수차 + 핸디 > 0
                mu, sd = pred["margin"]
                it.update(mu=mu, p1=model.p_above(mu, sd, -it["line"]),
                          p2=model.p_below(mu, sd, -it["line"]))
            else:                           # 언더: 총점 < 기준점
                mu, sd = pred["total"]
                it.update(mu=mu, p1=model.p_below(mu, sd, it["line"]),
                          p2=model.p_above(mu, sd, it["line"]))

    sel = analyze(items, now)
    stamp = now.strftime("%Y-%m-%d")
    config.OUTPUT_DIR.mkdir(exist_ok=True)
    if sel.empty:
        print("\n분석할 경기가 없습니다. input/today.txt 를 확인하세요.")
        return 1
    sel.drop(columns=["game_key", "sel_id", "home", "away", "start_kst"]).to_csv(
        config.OUTPUT_DIR / f"{stamp}.csv", index=False, encoding="utf-8-sig")

    show = sel.copy()
    for c in ("내확률", "배당확률"):
        show[c] = show[c].map(display.fmt_pct)
    for c in ("엣지", "EV"):
        show[c] = show[c].map(display.fmt_signed_pct)
    show["경기"] = show["홈"] + " vs " + show["원정"]
    display.table(show[["번호", "리그", "시작(KST)", "경기", "종류", "선택", "선택내용", "예상",
                        "내확률", "배당", "배당확률", "엣지", "EV", "가치경기", "상태", "비고"]],
                  "선택지별 분석 (승패: 승=홈승/패=원정승, 핸디: 홈팀 기준, 언오바: 총점)")

    # ---------- 2폴더 조합 ----------
    combos, mode = build_combos(sel)
    print(f"\n조합 방식: {mode}  (후보 조합 {len(combos)}개)")
    top_ev, top_p = top_combos(combos)
    out_rows = []
    for title, df in (("기대값(EV) 상위 3", top_ev), ("적중확률 상위 3", top_p)):
        if df.empty:
            display.table(df, title)
            continue
        t = df.copy()
        t.insert(0, "순위", range(1, len(t) + 1))
        out_rows.append(t.assign(구분=title))
        for c in ("확률1", "확률2", "적중확률"):
            t[c] = t[c].map(display.fmt_pct)
        t["조합EV"] = t["조합EV"].map(display.fmt_signed_pct)
        t["합산배당"] = t["합산배당"].map(lambda x: f"{x:.2f}")
        display.table(t[["순위", "경기1", "선택1", "배당1", "경기2", "선택2", "배당2",
                         "합산배당", "확률1", "확률2", "적중확률", "조합EV"]], title)
        if (df["조합EV"] <= 0).all():
            print("  ※ 이 목록의 조합 기대값이 모두 0 이하입니다 (장기적으로 손해 예상).")
    if out_rows:
        pd.concat(out_rows).drop(columns=["key1", "key2", "pick1", "pick2", "요약", "리그1", "시간1",
                                    "매치1", "픽1", "리그2", "시간2", "매치2", "픽2"]).to_csv(
            config.OUTPUT_DIR / f"{stamp}_조합.csv", index=False, encoding="utf-8-sig")

    history.record(sel, top_ev, top_p, now)
    perf = history.report()
    for title, df in perf:
        display.table(df, title)
    html = report.render(now, w0, w1, sel, top_ev, top_p, mode, model_info, perf, warnings)
    for name in (f"{stamp}.html", "latest.html"):
        (config.OUTPUT_DIR / name).write_text(html, encoding="utf-8")
    lines = headline(top_ev, top_p, now)
    (config.OUTPUT_DIR / f"{stamp}_추천.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n저장: output/{stamp}.html (보기 좋은 리포트), output/{stamp}.csv, output/{stamp}_조합.csv, "
          f"output/{stamp}_추천.txt, output/history.csv")
    print("\n" + "=" * 70)
    for ln in lines:
        print(ln)
    print("=" * 70)
    if not args.no_open and sys.stdout.isatty():   # 직접 실행했을 때만 브라우저로 열기 (자동 실행 땐 안 염)
        import webbrowser
        webbrowser.open((config.OUTPUT_DIR / f"{stamp}.html").resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
