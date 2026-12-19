"""보기 좋은 HTML 리포트 (output/YYYY-MM-DD.html, output/latest.html).

외부 파일·인터넷 없이 한 파일로 열린다. 휴대폰 화면에서도 보기 좋게 카드형으로 구성.
"""
from html import escape

import pandas as pd

WEEK = "월화수목금토일"

CSS = """
:root{--bg:#f4f5f7;--card:#fff;--ink:#16181d;--sub:#646a73;--line:#e6e8eb;
--accent:#4338ca;--accent-soft:#eef0ff;--pos:#0f8a5f;--pos-soft:#e6f6ef;--neg:#c9372c;
--neg-soft:#fdecea;--gold:#b7791f;--gold-soft:#fdf6e3;--nba:#1d428a;--kbl:#d9480f}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;
font-size:15px;line-height:1.5;-webkit-font-smoothing:antialiased}
.wrap{max-width:880px;margin:0 auto;padding:24px 16px 48px}
header h1{font-size:22px;margin:0 0 4px;letter-spacing:-.02em}
header p{margin:0;color:var(--sub);font-size:13px}
h2{font-size:17px;margin:32px 0 12px;letter-spacing:-.01em}
.card{background:var(--card);border-radius:16px;padding:18px;box-shadow:0 1px 2px rgba(16,24,40,.06);
border:1px solid var(--line)}
.hero{margin-top:20px;padding:22px;border:none;color:#fff;
background:linear-gradient(135deg,#312e81 0%,#4338ca 55%,#6366f1 100%);box-shadow:0 8px 24px rgba(67,56,202,.25)}
.hero .label{font-size:13px;opacity:.85;font-weight:600;letter-spacing:.02em}
.hero .odds{font-size:44px;font-weight:800;letter-spacing:-.03em;margin:4px 0 2px}
.hero .odds small{font-size:20px;font-weight:700;opacity:.85;margin-left:2px}
.legs{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:stretch;margin:16px 0}
.leg{background:rgba(255,255,255,.12);border-radius:12px;padding:12px 14px}
.leg .meta{font-size:12px;opacity:.85}
.leg .pick{font-size:17px;font-weight:700;margin:4px 0 2px;word-break:keep-all}
.leg .match{font-size:12px;opacity:.8}
.leg .nums{font-size:13px;margin-top:6px;opacity:.95}
.plus{display:flex;align-items:center;font-size:22px;font-weight:700;opacity:.8}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{background:rgba(255,255,255,.16);border-radius:999px;padding:5px 12px;font-size:13px;font-weight:600}
.warn{margin-top:12px;background:rgba(255,255,255,.95);color:var(--gold);border-radius:10px;
padding:10px 12px;font-size:13px;font-weight:600}
.alt{margin-top:12px;display:flex;justify-content:space-between;gap:12px;align-items:center}
.alt .t{font-size:12px;color:var(--sub);font-weight:600}
.alt .s{font-weight:700;margin-top:2px;word-break:keep-all}
.alt .o{font-size:22px;font-weight:800;color:var(--accent);white-space:nowrap}
.badge{display:inline-block;font-size:11px;font-weight:700;color:#fff;border-radius:6px;padding:1px 7px;
vertical-align:1px}
.NBA{background:var(--nba)}.KBL{background:var(--kbl)}
.hero .badge{background:rgba(255,255,255,.25)}
.list .row{display:grid;grid-template-columns:28px 1fr auto;gap:12px;align-items:center;padding:12px 0;
border-top:1px solid var(--line)}
.list .row:first-of-type{border-top:none}
.rank{width:26px;height:26px;border-radius:50%;background:var(--accent-soft);color:var(--accent);
font-weight:800;display:flex;align-items:center;justify-content:center;font-size:13px}
.list .picks{font-weight:600;word-break:keep-all}
.list .picks .sep{color:var(--sub);margin:0 4px}
.list .sub{font-size:12px;color:var(--sub)}
.list .right{text-align:right;white-space:nowrap}
.list .right b{font-size:18px}
.pos{color:var(--pos)}.neg{color:var(--neg)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.listhead{font-size:13px;font-weight:700;color:var(--sub);margin-bottom:4px}
.match-card{margin-bottom:12px}
.mh{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:6px}
.mh .teams{font-weight:700;font-size:16px}
.mh .when{font-size:12px;color:var(--sub);white-space:nowrap}
.status{font-size:11px;font-weight:700;border-radius:6px;padding:1px 7px;margin-left:6px;
background:#f0f1f3;color:var(--sub)}
.status.ok{background:var(--accent-soft);color:var(--accent)}
.mk{border-top:1px solid var(--line);padding-top:10px;margin-top:10px}
.mk .mkt{font-size:12px;font-weight:700;color:var(--sub);display:flex;justify-content:space-between}
.opt{display:grid;grid-template-columns:minmax(110px,1.2fr) 2fr 64px 70px;gap:10px;align-items:center;
padding:6px 0;font-size:14px}
.opt .nm{font-weight:600;word-break:keep-all}
.bar{position:relative;height:8px;background:#eceef1;border-radius:99px}
.bar i{position:absolute;left:0;top:0;bottom:0;border-radius:99px;background:#9aa3b2}
.bar.v i{background:var(--pos)}
.bar b{position:absolute;top:-4px;width:2px;height:16px;background:var(--ink);border-radius:2px;opacity:.55}
.opt .pp{font-size:12px;color:var(--sub);text-align:right;white-space:nowrap}
.opt .ev{text-align:right;font-weight:700;white-space:nowrap}
.val{display:inline-block;background:var(--gold-soft);color:var(--gold);font-size:11px;font-weight:800;
border-radius:6px;padding:0 6px;margin-left:4px}
.legend{font-size:12px;color:var(--sub);margin:-4px 0 12px}
.legend b{display:inline-block;width:2px;height:10px;background:var(--ink);opacity:.55;vertical-align:-1px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 6px;text-align:right;border-top:1px solid var(--line);white-space:nowrap}
th:first-child,td:first-child{text-align:left}
th{color:var(--sub);font-weight:600;border-top:none}
.note{font-size:12px;color:var(--sub);margin-top:8px}
.refs{font-size:12px;color:var(--sub);margin:-2px 0 4px}
.refs b{color:var(--ink);font-weight:700}
.alerts{margin-top:16px;background:var(--gold-soft);border:1px solid #f1dfb0;color:#7a5410;border-radius:12px;
padding:12px 14px;font-size:13px}
.alerts b{display:block;margin-bottom:4px}
.alerts ul{margin:0;padding-left:18px}
footer{margin-top:36px;font-size:12px;color:var(--sub);line-height:1.6}
@media (max-width:640px){
 .legs{grid-template-columns:1fr}.plus{justify-content:center;margin:-4px 0}
 .grid2{grid-template-columns:1fr}
 .opt{grid-template-columns:1fr 64px 64px;row-gap:4px}
 .opt .bar{grid-column:1/-1;order:5}
 .hero .odds{font-size:38px}
 .mh{flex-direction:column;gap:2px}
}
"""


def _pct(x, signed=False):
    if x is None or pd.isna(x):
        return "-"
    if signed:
        return "0%" if abs(x) < 0.005 else f"{x * 100:+.0f}%"
    return f"{x * 100:.0f}%"


def _cls(x):
    return "pos" if x is not None and not pd.isna(x) and x > 0 else "neg"


def _leg(r, i):
    return (f'<div class="leg"><div class="meta"><span class="badge">{escape(r[f"리그{i}"])}</span> '
            f'{escape(r[f"시간{i}"])}</div>'
            f'<div class="pick">{escape(r[f"픽{i}"])}</div>'
            f'<div class="match">{escape(r[f"매치{i}"])}</div>'
            f'<div class="nums">배당 {r[f"배당{i}"]:.2f} · 확률 {_pct(r[f"확률{i}"])}</div></div>')


def _hero(top_ev, top_p, day):
    if top_ev.empty:
        return (f'<div class="card hero"><div class="label">{day} 최고의 조합</div>'
                f'<div class="pick" style="font-size:18px;font-weight:700;margin-top:8px">'
                f'추천할 조합이 없습니다</div><div class="leg" style="margin-top:12px">'
                f'지금부터 내일 23:59 사이에 시작하는 경기가 2개 이상 필요합니다.</div></div>')
    b = top_ev.iloc[0]
    warn = ('<div class="warn">⚠ 기대값이 0 이하입니다. 오늘은 배당 대비 유리한 조합이 없어 참고용입니다.</div>'
            if b["조합EV"] <= 0 else "")
    html = (f'<div class="card hero"><div class="label">★ {day} 최고의 조합</div>'
            f'<div class="odds">{b["합산배당"]:.2f}<small>배</small></div>'
            f'<div class="chips"><span class="chip">적중확률 {_pct(b["적중확률"])}</span>'
            f'<span class="chip">기대값 {_pct(b["조합EV"], True)}</span></div>'
            f'<div class="legs">{_leg(b, 1)}<div class="plus">+</div>{_leg(b, 2)}</div>{warn}</div>')
    s = top_p.iloc[0]
    if (s["key1"], s["pick1"], s["key2"], s["pick2"]) != (b["key1"], b["pick1"], b["key2"], b["pick2"]):
        html += (f'<div class="card alt"><div><div class="t">적중 우선 조합 · 적중확률 {_pct(s["적중확률"])}'
                 f' · 기대값 {_pct(s["조합EV"], True)}</div>'
                 f'<div class="s">{escape(s["리그1"])} {escape(s["픽1"])} + {escape(s["리그2"])} '
                 f'{escape(s["픽2"])}</div></div><div class="o">{s["합산배당"]:.2f}배</div></div>')
    return html


def _combo_list(df, title, key):
    if df.empty:
        return f'<div class="card"><div class="listhead">{title}</div><div class="sub">없음</div></div>'
    rows = []
    for i, r in df.reset_index(drop=True).iterrows():
        val = f'{_pct(r["조합EV"], True)}' if key == "ev" else _pct(r["적중확률"])
        sub = (f'적중 {_pct(r["적중확률"])}' if key == "ev" else f'기대값 {_pct(r["조합EV"], True)}')
        rows.append(
            f'<div class="row"><div class="rank">{i + 1}</div>'
            f'<div><div class="picks"><span class="badge {r["리그1"]}">{r["리그1"]}</span> {escape(r["픽1"])}'
            f'<span class="sep">+</span><span class="badge {r["리그2"]}">{r["리그2"]}</span> '
            f'{escape(r["픽2"])}</div><div class="sub">{escape(r["시간1"])} · {escape(r["시간2"])} · {sub}</div></div>'
            f'<div class="right"><b>{r["합산배당"]:.2f}배</b><div class="sub '
            f'{_cls(r["조합EV"]) if key == "ev" else ""}">{val}</div></div></div>')
    return f'<div class="card list"><div class="listhead">{title}</div>{"".join(rows)}</div>'


def _ref_line(info):
    if not info or not info.get("crew"):
        return '<div class="refs">심판: 아직 발표 전 (발표 후 다시 실행하면 반영)</div>'
    parts = []
    for i, (name, st) in enumerate(info["ref_info"]):
        label = "주심 " if i == 0 else ""
        if st.get("경기수"):
            parts.append(f'{label}<b>{escape(name)}</b>({st["경기수"]}경기, {st["다른심판대비"]:+.1f}점)')
        else:
            parts.append(f'{label}<b>{escape(name)}</b>(기록 없음)')
    dev = info.get("ref_dev")
    tail = f' → 심판진 총점 성향 <b>{dev:+.1f}점</b>' if dev is not None else ""
    return f'<div class="refs">심판: {" · ".join(parts)}{tail}</div>'


def _ref_table(refs):
    rows = []
    for info in (refs or {}).values():
        if not info.get("crew"):
            continue
        name, st = info["ref_info"][0]
        rows.append([f'{info["league"]} {info["home_kr"]} vs {info["away_kr"]}', name,
                     st.get("경기수", 0),
                     f'{st["평균총점"]:.1f}' if st.get("경기수") else "-",
                     f'{st["다른심판대비"]:+.1f}' if st.get("경기수") else "-",
                     _pct(st["오버비율"]) if st.get("경기수") else "-",
                     f'{info["ref_dev"]:+.1f}' if info.get("ref_dev") is not None else "-"])
    if not rows:
        return ""
    df = pd.DataFrame(rows, columns=["경기", "주심", "경기수", "평균 총점", "다른 심판 대비",
                                     "오버 비율", "심판진 성향"])
    return (f'<h2>오늘의 심판</h2><div class="card">{_table(df)}'
            f'<div class="note">"다른 심판 대비" = 이 주심이 맡은 경기의 총점이 팀 전력으로 본 예상보다 '
            f'다른 심판들에 비해 평균 몇 점 높았/낮았는지. "오버 비율" = 팀 기준 예상 총점보다 높게 나온 비율. '
            f'KBL 백테스트에서는 심판 성향이 다음 경기 총점을 거의 예측하지 못해(상관 0.02) '
            f'모델에는 넣지 않고 참고 정보로만 보여줍니다.</div></div>')


def _matches(sel, refs=None):
    out = []
    status_name = {"후보": ("추천 후보", "ok"), "이미시작": ("이미 시작", ""),
                   "기간밖": ("기간 밖", ""), "시간없음": ("시간 없음", "")}
    for _, g in sel.groupby("game_key", sort=False):
        f = g.iloc[0]
        st, cls = status_name.get(f["상태"], (f["상태"], ""))
        parts = [f'<div class="card match-card"><div class="mh"><div class="teams">'
                 f'<span class="badge {f["리그"]}">{f["리그"]}</span> {escape(f["홈"])} '
                 f'<span style="color:var(--sub);font-weight:500">vs</span> {escape(f["원정"])}</div>'
                 f'<div class="when">{escape(f["시작(KST)"])} KST<span class="status {cls}">{st}</span></div></div>',
                 _ref_line((refs or {}).get(f["game_key"]))]
        for _, m in g.groupby("sel_id", sort=False):
            h = m.iloc[0]
            line = "" if pd.isna(h["기준점"]) else f' {h["기준점"]:+g}' if h["종류"] == "핸디" else f' {h["기준점"]:g}'
            parts.append(f'<div class="mk"><div class="mkt"><span>{h["번호"]}번 · {h["종류"]}{line}</span>'
                         f'<span>{escape(h["예상"])}</span></div>')
            for _, o in m.iterrows():
                p, imp, ev = o["내확률"], o["배당확률"], o["EV"]
                has = p is not None and not pd.isna(p)
                bar = (f'<div class="bar{" v" if has and ev > 0 else ""}"><i style="width:{p * 100:.1f}%"></i>'
                       f'<b style="left:calc({min(imp, 1) * 100:.1f}% - 1px)"></b></div>' if has
                       else '<div class="bar"></div>')
                star = '<span class="val">가치</span>' if has and ev > 0 else ""
                parts.append(f'<div class="opt"><div class="nm">{escape(o["선택"])} · {escape(o["선택내용"])}{star}</div>'
                             f'{bar}<div class="pp">{_pct(p) if has else "-"} / {o["배당"]:.2f}</div>'
                             f'<div class="ev {_cls(ev) if has else ""}">{_pct(ev, True) if has else "모델없음"}</div></div>')
            parts.append("</div>")
        parts.append("</div>")
        out.append("".join(parts))
    return "".join(out)


def _table(df):
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(
        f"<td>{'-' if v is None or (isinstance(v, float) and pd.isna(v)) else escape(f'{v:.3f}' if isinstance(v, float) else str(v))}</td>"
        for v in r) + "</tr>" for r in df.itertuples(index=False))
    return f'<div style="overflow-x:auto"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _models(info):
    rows = []
    for lg, d in info.items():
        v, sv = d.get("valid") or {}, d.get("scores") or {}
        if "accuracy" not in v:
            rows.append([lg, d.get("games", 0), "-", "-", "-", "-", "-"])
            continue
        rows.append([lg, d.get("games", 0), _pct(v["accuracy"]), _pct(v["home_always_acc"]),
                     f'{v["log_loss"]:.3f}',
                     f'{sv["margin"]["mae"]:.1f}점' if sv else "-", f'{sv["total"]["mae"]:.1f}점' if sv else "-"])
    if not rows:
        return ""
    df = pd.DataFrame(rows, columns=["리그", "학습 경기", "승패 적중률", "홈팀 무조건", "로그손실",
                                     "점수차 오차", "총점 오차"])
    return (f'<h2>모델 상태</h2><div class="card">{_table(df)}'
            f'<div class="note">마지막 시즌으로 검증한 값입니다. 승패 적중률이 "홈팀 무조건"보다 낮으면 '
            f'아직 모델을 믿기 어렵다는 뜻입니다. 오차는 평균적으로 빗나간 점수입니다.</div></div>')


def _alerts(warnings):
    if not warnings:
        return ""
    items = "".join(f"<li>{escape(w)}</li>" for w in warnings)
    return f'<div class="alerts"><b>⚠ 확인이 필요해요</b><ul>{items}</ul></div>'


def render(now, w0, w1, sel, top_ev, top_p, mode, model_info, perf, warnings=(), refs=None) -> str:
    day = f"{now.month}/{now.day}({WEEK[now.weekday()]})"
    perf_html = "".join(f'<h2>{escape(t)}</h2><div class="card">{_table(d)}</div>' for t, d in perf)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>프로토 분석 {now:%Y-%m-%d}</title><style>{CSS}</style></head>
<body><div class="wrap">
<header><h1>프로토 농구 분석 리포트</h1>
<p>{now:%Y-%m-%d} {day[-3:]} {now:%H:%M} KST 기준 · 추천 대상 {w0:%m/%d %H:%M} ~ {w1:%m/%d %H:%M} · {escape(mode)}</p></header>
{_alerts(warnings)}
{_hero(top_ev, top_p, day)}
<h2>추천 조합 TOP 3</h2>
<div class="grid2">{_combo_list(top_ev, "기대값 순", "ev")}{_combo_list(top_p, "적중확률 순", "p")}</div>
<h2>경기별 분석</h2>
<div class="legend">막대 = 모델 확률, <b></b> = 배당이 말하는 확률(1/배당). 막대가 선을 넘으면 초록색(가치).</div>
{_matches(sel, refs)}
{_ref_table(refs)}
{_models(model_info)}
{perf_html}
<footer>확률은 과거 경기 데이터로 만든 추정치이며 결과를 보장하지 않습니다. 두 경기는 서로 독립이라고 가정해
조합 확률을 계산했습니다. 프로토 배당에는 수수료가 포함되어 있어 장기적으로 이기기 어렵습니다.</footer>
</div></body></html>"""
