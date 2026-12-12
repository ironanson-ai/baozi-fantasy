"""對戰：任選兩隊，看戰力和誰會贏。"""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st

from fantasy.analysis import versus as V
from fantasy.core.models import OUT_STATUS
from fantasy.ui import components as C

BASIS = {"typical": "一般週", "now": "本週", "week": "指定週次"}


def _profile_card(an, t, proj, label):
    b = an.b
    ap, stn = an.allplay(), an.strengths()
    order = an.power_order()
    prof = stn["profile"].get(t, {}) if stn else {}
    out = [p.name for s in b.rosters.get(t, []) if (p := b.players.get(s.player_key))
           and (p.status or "").upper() in OUT_STATUS]
    team = b.teams.get(t)
    lines = [f"戰力第 <b>{order.index(t) + 1}</b> 名　對全聯盟勝率 {C.pct(ap['power'][t])}" if ap and t in order else "",
             f"強項 {'、'.join(prof.get('strong', []))}　弱項 {'、'.join(prof.get('weak', []))}",
             f"{label}可上場約 {sum(proj.games.values()):.1f} 場"]
    pills = [(f"可能放棄 {x}", "") for x in prof.get("punts", [])]
    if out:
        lines.append("缺陣：" + "、".join(C.esc(x) for x in out))
    C.card(b.team_name(t), [x for x in lines if x], pills,
           icon_html=C.avatar(b.team_name(t), t, team.logo if team else "", large=True))


def tab_versus(an):
    b = an.b
    lg = b.league
    teams = list(b.teams)
    C.note("任選兩隊，看陣容戰力，和如果兩隊對上誰會贏。")
    c1, c2 = st.columns(2)
    a = c1.selectbox("隊伍 A", teams, index=teams.index(b.me) if b.me in teams else 0,
                     format_func=b.team_name, key="vs_a")
    o_default = V.real_opponent(b, a) or next(t for t in teams if t != a)
    o = c2.selectbox("隊伍 B", teams, index=teams.index(o_default), format_func=b.team_name, key="vs_b")
    if a == o:
        C.empty("請選兩支不同的隊伍")
        return
    basis = st.segmented_control("用什麼來比", list(BASIS), format_func=BASIS.get, default="typical",
                                 key="vs_basis") or "typical"
    week = None
    if basis == "week":
        fut = [w for w in range(lg.current_week + 1, lg.end_week + 1) if w in lg.weeks]
        if not fut:
            C.empty("沒有之後的週次了")
            return
        week = st.selectbox("哪一週", fut, key="vs_week", format_func=lambda w: f"第 {w} 週" + (
            "（季後賽）" if lg.playoff_start_week and w >= lg.playoff_start_week else ""))
    res = an.versus(a, o, basis, week)
    if not res:
        st.error("模擬失敗，可以到「檢查」看原因。")
        return
    mp, note, gpp = res
    ta, to = b.teams.get(a), b.teams.get(o)
    C.hero({"name": b.team_name(a), "key": a, "logo": ta.logo if ta else "", "who": "A"},
           {"name": b.team_name(o), "key": o, "logo": to.logo if to else "", "who": "B"},
           f"{mp.exp_w:.1f} : {mp.exp_l:.1f}", "預估拿下的類別數",
           mp.p_win, mp.p_tie, mp.p_loss,
           [("A 勝率", C.pct(mp.p_win)), ("平手", C.pct(mp.p_tie)), ("B 勝率", C.pct(mp.p_loss))])
    C.note(note)
    C.cat_rows(mp.rows, "A", "B", show_current=(basis == "now"), win_label="A 贏")
    C.score_chart(mp.dist, "A 的各種比分機率")

    sw = V.swings(b, mp, gpp)
    if sw:
        C.section("勝負關鍵", "勝率 30–70% 的類別：差多少、怎麼補")
        items = []
        for x in sw:
            c = x["cat"]
            if c.kind == "count":
                close, gap = x["gap"] < 1, f"差約 {x['gap']:.0f} 個"
            elif c.kind == "pct":
                close, gap = x["gap"] < 0.0015, f"差約 {x['gap'] * 1000:.0f} 個千分點"
            else:
                close, gap = x["gap"] < 0.02, f"差約 {x['gap']:.2f}"
            lead = "幾乎打平" if close else (f"A 小幅領先，{gap}" if x["ahead"] else f"B 小幅領先，{gap}")
            sub = lead
            if not x["ahead"] and not close and c.kind == "count" and x.get("per_game"):
                sub += f"<br>A 想追上：換一個人的話，新人每場要比被換掉的人多 {x['per_game']:.1f} 個"
            if x.get("fa"):
                fp = b.players.get(x["fa"][0])
                sub += f"<br>自由球員裡最能補的：<b>{C.esc(C.player_label(fp))}</b>"
            items.append({"title": c.zh, "p": None, "badge": c.abbr, "badge_color": C.prob_color(x["pw"]),
                          "sub": sub, "right": C.pct(x["pw"]),
                          "right_sub": "A 贏", "right_tone": C.prob_tone(x["pw"])})
        C.player_rows(items)

    lbl = {"typical": "一般週", "now": "本週剩下", "week": f"第 {week} 週"}[basis]
    C.section("兩隊戰力")
    _profile_card(an, a, mp.my_proj, lbl)
    _profile_card(an, o, mp.opp_proj, lbl)

    with st.expander("誰撐起每個類別"):
        Vr = an.valuer()
        rows = []
        for r in mp.rows:
            c = r["cat"]
            cells = []
            for proj in (mp.my_proj, mp.opp_proj):
                cs = V.contributors(b, proj, c, Vr)
                if c.kind == "count":
                    cells.append("<br>".join(f"{C.esc(b.players[k].name)} {sh * 100:.0f}%" for k, _, sh in cs if k in b.players))
                else:
                    cells.append("<br>".join(f"{C.esc(b.players[k].name)} {v:+.1f}" for k, v, _ in cs if k in b.players))
            rows.append([f"<b>{C.esc(c.abbr)}</b>", cells[0] or "–", cells[1] or "–"])
        C.table(["類別", "A", "B"], rows, ["l", "l", "l"], raw=True)
        C.note("數量類別是佔全隊的比例；命中率類別是比聯盟平均多投進幾球（負的是拖累）；失誤列的是失誤最多的人。")

    with st.expander("陣容比較"):
        for t, proj in ((a, mp.my_proj), (o, mp.opp_proj)):
            items = []
            for s in sorted(b.rosters.get(t, []), key=lambda s: (s.on_il, -b.long_values.get(s.player_key, -9))):
                p = b.players.get(s.player_key)
                if p:
                    pills = [(s.slot, "accent" if s.starting else "")]
                    if p.status:
                        pills.append((C.status_zh(p.status), C.STATUS_TONE.get(p.status.upper(), "warn")))
                    items.append({"p": p, "pills": pills, "right": f"{proj.games.get(s.player_key, 0):.1f}",
                                  "right_sub": "計分場次"})
            C.section(b.team_name(t))
            C.player_rows(items)

    if st.toggle("看本季交手紀錄", key="vs_h2h"):
        with st.spinner("讀取已結束的週次…"):
            h = V.head_to_head(b, a, o, an.past_scoreboards())
        if not h:
            C.empty("本季兩隊還沒交手過")
        else:
            rows = []
            for x in h:
                w_, l_, t_ = x["score"]
                res_ = "贏" if w_ > l_ else ("輸" if l_ > w_ else "平")
                rows.append([f"第 {x['week']} 週", f"A {res_}", f"{w_}-{l_}-{t_}"])
            C.table(["週次", "結果", "比分"], rows, ["l", "l", "c"])

    text = V.share_text(b, a, o, mp, lbl)
    st.link_button("💬 把這場模擬分享到 LINE", "https://line.me/R/share?text=" + quote(text), use_container_width=True)


def tab_trade(an):
    b = an.b
    st_now = an.strengths()
    if not st_now:
        C.empty("讀不到全聯盟陣容")
        return
    from fantasy.analysis.league import trade_matches
    matches = trade_matches(b, st_now)
    others = [t for t in b.teams if t != b.me]
    default_partner = matches[0]["team"] if matches else others[0]
    C.note("選對象和雙方要換的人，看交易前後你的各類別、戰力、剩下賽季和季後賽的變化；最後幫你寫好提案訊息。")
    partner = st.selectbox("交易對象", others, index=others.index(default_partner), format_func=b.team_name,
                           key="tr_partner")
    deal = next((m["deal"] for m in matches if m["team"] == partner and m["deal"]), None)
    mine = [s_.player_key for s_ in b.rosters.get(b.me, []) if s_.player_key in b.players]
    theirs = [s_.player_key for s_ in b.rosters.get(partner, []) if s_.player_key in b.players]
    lab = lambda k: C.player_label(b.players.get(k))  # noqa: E731
    give = st.multiselect("我送出", mine, default=[deal[1]] if deal and deal[1] in mine else [], format_func=lab,
                          key=f"tr_give_{partner}", placeholder="選你的球員")
    get = st.multiselect("我換來", theirs, default=[deal[2]] if deal and deal[2] in theirs else [], format_func=lab,
                         key=f"tr_get_{partner}", placeholder="選對方的球員")
    if deal:
        C.note("已幫你預先選好「交易配對」找到的組合，可以自己改。")
    if not give or not get:
        C.empty("雙方都至少選一位球員")
        return
    with st.spinner("試算交易前後的整季…"):
        ev = an.trade_eval(partner, tuple(sorted(give)), tuple(sorted(get)))
    if not ev:
        st.error("試算失敗，可以到「檢查」看原因。")
        return
    p0, p1 = ev["power_me"]
    q0, q1 = ev["power_partner"]
    acc = ev["accept"]
    acc_lbl = "高" if acc >= 0.6 else ("中" if acc >= 0.35 else "低")
    C.tiles([("我的戰力", C.pct(p1), f"原本 {C.pct(p0)}（{(p1 - p0) * 100:+.1f}）", "good" if p1 >= p0 else "bad"),
             ("對方戰力", C.pct(q1), f"原本 {C.pct(q0)}（{(q1 - q0) * 100:+.1f}）"),
             ("對方接受", acc_lbl, f"約 {C.pct(acc)}", "good" if acc >= 0.6 else ("warn" if acc >= 0.35 else "bad"))])
    rows = []
    for x in ev["cats"]:
        c = x["cat"]
        d = (x["rank0"] or 0) - (x["rank1"] or 0)
        arrow = f'<span class="bz-good">▲{d}</span>' if d > 0 else (f'<span class="bz-bad">▼{-d}</span>' if d < 0 else "–")
        rows.append([f"<b>{C.esc(c.abbr)}</b>", C.esc(C.catv(c, x["before"])), C.esc(C.catv(c, x["after"])),
                     f"{x['rank0']} → {x['rank1']}", arrow])
    C.section("你的各類別（一般週）", "名次是全聯盟排名，▲ 代表變好")
    C.table(["類別", "交易前", "交易後", "名次", "變化"], rows, ["l", "r", "r", "c", "c"], raw=True)
    lines = []
    if ev.get("rest_season"):
        a, b2, n = ev["rest_season"]
        lines.append(f"剩下 {n} 週預估贏 <b>{a:.1f} → {b2:.1f}</b> 週（{b2 - a:+.2f}）")
    if ev.get("playoff_games"):
        g0, g1 = ev["playoff_games"]
        lines.append(f"季後賽週場次：送出的人 {g0} 場，換來的人 <b>{g1}</b> 場（{g1 - g0:+d}）")
    lines.append(f"整季價值：送出 {ev['value_give']:+.1f}，換來 <b>{ev['value_get']:+.1f}</b>"
                 + ("（你賺）" if ev["value_get"] > ev["value_give"] + 0.3 else ("（對方賺）" if ev["value_give"] > ev["value_get"] + 0.3 else "（大致公平）")))
    for team, ks in ev.get("dropped", {}).items():
        who = "你" if team == b.me else "對方"
        lines.append(f"人數變多，{who}要丟掉 " + "、".join(C.esc(b.players[k].name) for k in ks if k in b.players))
    C.card("整季影響", lines)
    msg = an.trade_message(partner, tuple(give), tuple(get))
    C.section("交易提案訊息", "依對方的弱項寫好的，可以直接傳")
    st.code(msg, language=None, wrap_lines=True)
    st.link_button("💬 用 LINE 傳給對方", "https://line.me/R/share?text=" + quote(msg), use_container_width=True)


def render(an):
    if not an.ready:
        st.error("NBA 賽程讀取失敗，暫時無法模擬。")
        return
    t1, t2 = st.tabs(["兩隊對戰", "交易評估"])
    with t1:
        tab_versus(an)
    with t2:
        tab_trade(an)
