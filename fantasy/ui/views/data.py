"""聯盟數據：各隊分析與比較。

可以切換「本季實際」（已結束各週的平均）和「現在陣容」（用現在的名單預估一般週）。
"""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from fantasy.analysis import league as L
from fantasy.ui import components as C
from fantasy.ui.theme import ACCENT, style_chart
from fantasy.ui.views.season import _rank_bg, _short

BASIS = ["本季實際", "現在陣容"]


def _blk(an, basis: str):
    return an.actual_strengths() if basis == "本季實際" else an.strengths()


def _val(blk, t, abbr):
    v = (blk["vals"].get(t) or {}).get(abbr)
    return v[0] if v else None


def _nm(b, t, k=4):
    return _short(b.team_name(t), k).replace("…", "")


def sec_radar(an, blk, n):
    b = an.b
    cats = b.league.categories
    teams = list(blk["ranks"])
    order = an.power_order() or teams
    opp = b.my_matchup.opponent(b.me) if b.my_matchup else None
    default = [t for t in dict.fromkeys([b.me, opp, order[0] if order else None]) if t in teams][:3]
    C.section("各隊比較", "越往外越強：外圈是全聯盟第 1 名，中心是最後一名。最多選 4 隊。上方可以切換「本季實際」"
              "（已打完各週的平均）和「現在陣容」（用現在名單和傷兵狀況預估一般一週）。")
    sel = st.multiselect("比較哪幾隊", teams, default=default, max_selections=4, format_func=b.team_name,
                         key="data_radar", placeholder="選隊伍")
    if not sel:
        C.empty("選一隊以上")
        return
    axes = [c.abbr for c in cats]
    series = []
    for i, t in enumerate(sel):
        vals = [(n - blk["ranks"][t].get(a, n)) / max(1, n - 1) for a in axes]
        series.append((_nm(b, t, 6), vals, C.RADAR_COLORS[i % 4]))
    C.md(C.radar(axes, series))


def sec_leaders(an, blk, n):
    b = an.b
    cats = b.league.categories
    my_r = blk["ranks"].get(b.me, {})
    worst = max(my_r, key=lambda a: my_r[a]) if my_r else cats[0].abbr
    C.section("類別排行", "選一個類別看全聯盟每一隊的數字。橘色是你，白線是聯盟平均。")
    abbr = st.segmented_control("類別", [c.abbr for c in cats], default=worst, key="data_cat",
                                label_visibility="collapsed") or worst
    c = next(x for x in cats if x.abbr == abbr)
    rows = [(t, _val(blk, t, abbr)) for t in blk["ranks"]]
    rows = [(t, v) for t, v in rows if v is not None]
    if not rows:
        C.empty("這個類別沒有資料")
        return
    rows.sort(key=lambda x: -x[1] if c.higher_better else x[1])
    vals = [v for _, v in rows]
    avg = sum(vals) / len(vals)
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.25 or (abs(hi) * 0.05 or 0.01)
    lo_, hi_ = lo - (hi - lo) * 0.7 - pad * 0.2, hi + pad * 0.15
    if not c.higher_better:  # 越少越好：條越長越好，倒過來畫
        lo_, hi_ = hi + (hi - lo) * 0.7 + pad * 0.2, lo - pad * 0.15
    C.leaderboard([{"name": _nm(b, t, 4), "key": t, "logo": (b.teams.get(t).logo if b.teams.get(t) else ""),
                    "value": v, "label": C.catv(c, v), "me": t == b.me} for t, v in rows], avg, lo_, hi_)
    mine = next(((i + 1, v) for i, (t, v) in enumerate(rows) if t == b.me), None)
    if mine:
        rk, v = mine
        gap_top = abs(rows[0][1] - v)
        gap_avg = (v - avg) * (1 if c.higher_better else -1)
        C.tiles([("你的名次", f"#{rk}", f"共 {len(rows)} 隊", "good" if rk <= 3 else ("bad" if rk > len(rows) - 3 else "")),
                 ("差第 1 名", C.catv(c, gap_top) if rk > 1 else "–", ""),
                 ("比平均", ("+" if gap_avg >= 0 else "−") + C.catv(c, abs(gap_avg)), "", "good" if gap_avg >= 0 else "bad")])


def sec_heat(an, blk, n):
    b = an.b
    cats = b.league.categories
    order = sorted(blk["ranks"], key=lambda t: sum(blk["ranks"][t].values()))
    rows, cls = [], []
    for t in order:
        r = [C.esc(_nm(b, t, 3))]
        for c in cats:
            rk = blk["ranks"][t].get(c.abbr)
            r.append((str(rk) if rk else "–", _rank_bg(rk, n) if rk else "transparent"))
        rows.append(r)
        cls.append("me" if t == b.me else "")
    C.section("各類別名次", "綠色前段、紅色後段；依總名次排序，橘底是你。")
    C.table(["隊伍"] + [c.abbr for c in cats], rows, ["l"] + ["c"] * len(cats), cls="heat", row_class=cls)


def sec_matrix(an):
    """誰剋誰：現在陣容一般週互打的勝率。"""
    b = an.b
    ap = an.allplay()
    if not ap:
        return
    order = an.power_order()
    C.section("誰剋誰", "用現在的陣容，左邊這隊對上面那隊的勝率（一般週）。綠色越深越有利。")
    head = ["隊伍"] + [_nm(b, t, 2) for t in order]
    rows, cls = [], []
    for a in order:
        r = [C.esc(_nm(b, a, 3))]
        for o in order:
            if a == o:
                r.append(("·", "transparent"))
                continue
            p = ap["matrix"][a][o]["p"]
            r.append((f"{p * 100:.0f}", _rank_bg(1 + (1 - p) * 9, 10)))
        rows.append(r)
        cls.append("me" if a == b.me else "")
    C.table(head, rows, ["l"] + ["c"] * len(order), cls="heat", row_class=cls)


def sec_quadrant(an):
    """實力（現在陣容戰力）vs 戰績（本季類別勝率）。"""
    b = an.b
    ap = an.allplay()
    sd = an.standings() or {}
    if not ap or not sd:
        return
    pts = []
    for t, pw in ap["power"].items():
        x = sd.get(t) or {}
        g = (x.get("w") or 0) + (x.get("l") or 0) + (x.get("t") or 0)
        if g:
            pts.append({"team": t, "name": _nm(b, t, 3), "x": ((x.get("w") or 0) + 0.5 * (x.get("t") or 0)) / g,
                        "y": pw, "me": t == b.me})
    if len(pts) < 3:
        return
    mx = sorted(p["x"] for p in pts)[len(pts) // 2]
    my = sorted(p["y"] for p in pts)[len(pts) // 2]
    for p in pts:
        p["res"] = (p["y"] - my) - (p["x"] - mx)
    up = sorted([p for p in pts if p["res"] > 0.05], key=lambda p: -p["res"])[:2]
    down = sorted([p for p in pts if p["res"] < -0.05], key=lambda p: p["res"])[:2]
    for p in up + down:
        p["label"] = True
    C.section("實力 vs 戰績", "橫軸是本季的類別勝率（戰績），縱軸是用現在的陣容算的戰力。"
              "左上的隊伍戰績不好但陣容強，接下來可能變強；右下的隊伍戰績好但陣容變弱，可能下滑。")
    C.md(C.scatter(pts, "戰績", "現在的戰力"))

    def chips(lst, tone):
        return "".join(f'<span class="bz-pill {tone}">{C.esc(b.team_name(p["team"]))}</span>' for p in lst)
    if up or down:
        C.md('<div style="margin:0 .15rem">' + (f'<span class="bz-fresh">可能變強 </span>{chips(up, "good")}' if up else "")
             + (f'　<span class="bz-fresh">可能下滑 </span>{chips(down, "bad")}' if down else "") + "</div>")


def sec_trend(an):
    b = an.b
    wa = an.weekly_allplay()
    if len(wa) < 2:
        return
    C.section("本季走勢", "每一週跟全聯盟每隊都比一次的勝率（排除抽到強弱對手的運氣）。"
              "灰色帶是聯盟最高到最低，虛線是中位數；橘線是你，可以另外挑一隊（藍線）比較。")
    teams = list(next(iter(wa.values())))
    others = [t for t in teams if t != b.me]
    pick = st.selectbox("再比較一隊", ["none"] + others, key="data_trend_pick",
                        format_func=lambda k: "不比較" if k == "none" else b.team_name(k))
    band, lines = [], []
    for w, d in wa.items():
        vs = sorted(d.values())
        band.append({"週": w, "lo": vs[0], "hi": vs[-1], "mid": vs[len(vs) // 2]})
        for t in (b.me, pick):
            if t in d:
                lines.append({"週": w, "隊": b.team_name(t), "勝率": d[t], "我": t == b.me})
    bd, ld = pd.DataFrame(band), pd.DataFrame(lines)
    x = alt.X("週:O", title=None, axis=alt.Axis(labelAngle=0, labelExpr="'W' + datum.value"))
    y = alt.Y("勝率:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=3), title=None)
    area = alt.Chart(bd).mark_area(color="#232A36", opacity=.9).encode(
        x=x, y=alt.Y("lo:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=3), title=None), y2="hi:Q")
    mid = alt.Chart(bd).mark_line(strokeDash=[3, 3], color="#5B6475").encode(x=x, y="mid:Q")
    ln = alt.Chart(ld).mark_line(strokeWidth=3, point=alt.OverlayMarkDef(size=40, filled=True)).encode(
        x=x, y=y, color=alt.Color("我:N", scale=alt.Scale(domain=[True, False], range=[ACCENT, "#4C8DFF"]), legend=None),
        detail="隊:N", tooltip=["隊", "週", alt.Tooltip("勝率:Q", format=".0%")])
    st.altair_chart(style_chart((area + mid + ln).properties(height=190)), use_container_width=True)
    avg = {t: sum(d[t] for d in wa.values() if t in d) / len(wa) for t in teams}
    last3 = {t: sum(d[t] for w, d in list(wa.items())[-3:] if t in d) / min(3, len(wa)) for t in teams}
    hot = sorted(teams, key=lambda t: -(last3[t] - avg[t]))
    C.md('<div class="bz-sec" style="margin-top:.2rem"><div class="hd"><span class="t" style="font-size:.88rem">最近三週誰在變強</span></div></div>')
    C.player_rows([{"title": b.team_name(t), "avatar_html": C.avatar(b.team_name(t), t, (b.teams.get(t).logo if b.teams.get(t) else "")),
                    "sub": f'{C.mini_bar(last3[t])}<span class="bz-fresh">近 3 週 {C.pct(last3[t])} · 整季 {C.pct(avg[t])}</span>',
                    "right": f"{(last3[t] - avg[t]) * 100:+.0f}", "right_sub": "百分點",
                    "right_tone": "good" if last3[t] >= avg[t] else "bad"}
                   for t in hot[:3] + hot[-2:]])


def sec_profiles(an, blk):
    b = an.b
    order = sorted(blk["ranks"], key=lambda t: sum(blk["ranks"][t].values()))
    with st.expander("每隊的強項、弱項、可能放棄的類別", icon=":material/groups:"):
        items = []
        for t in order:
            p = blk["profile"][t]
            pills = [(f"強 {x}", "good") for x in p["strong"]] + [(f"弱 {x}", "bad") for x in p["weak"]]
            pills += [(f"放棄 {x}", "") for x in p["punts"]]
            team = b.teams.get(t)
            items.append({"title": b.team_name(t) + (" ⭐" if t == b.me else ""), "pills": pills,
                          "avatar_html": C.avatar(b.team_name(t), t, team.logo if team else "")})
        C.player_rows(items)


def sec_trades(an):
    b = an.b
    blk = an.strengths()
    matches = L.trade_matches(b, blk) if blk else []
    C.section("交易配對", "你強他弱、他強你弱的隊伍，和價值相近、雙方都補到弱項的交易。")
    if not matches:
        C.empty("目前沒有互補明顯的隊伍")
        return
    items = []
    for x in matches:
        pills = [("給 " + a, "info") for a in x["give"]] + [("要 " + a, "good") for a in x["want"]]
        sub = ""
        if x["deal"]:
            _, mk, tk = x["deal"]
            mp_, tp_ = b.players.get(mk), b.players.get(tk)
            if mp_ and tp_:
                sub = (f'<div class="bz-ben" style="color:#B4BAC5">{C.face(mp_, "−", "bad", small=True)}'
                       f'<span>{C.esc(mp_.name.split()[-1])}</span>⇄{C.face(tp_, "+", "good", small=True)}'
                       f'<span>{C.esc(tp_.name.split()[-1])}</span></div>')
        team = b.teams.get(x["team"])
        items.append({"title": b.team_name(x["team"]), "pills": pills, "sub": sub,
                      "avatar_html": C.avatar(b.team_name(x["team"]), x["team"], team.logo if team else "")})
    C.player_rows(items)


def render(an):
    basis = st.segmented_control("依據", BASIS, default=BASIS[0], key="data_basis", label_visibility="collapsed") or BASIS[0]
    blk = _blk(an, basis)
    if (not blk or not blk["ranks"]) and basis == "本季實際":
        C.note("本季還沒有打完的週次，先用現在的陣容預估。", show=True)
        basis, blk = "現在陣容", an.strengths()
    if not blk or not blk["ranks"]:
        C.empty("還沒有資料")
        return
    n = len(blk["ranks"])
    sec_radar(an, blk, n)
    sec_leaders(an, blk, n)
    sec_heat(an, blk, n)
    sec_quadrant(an)
    sec_trend(an)
    sec_matrix(an)
    sec_profiles(an, blk)
    sec_trades(an)
