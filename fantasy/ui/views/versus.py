"""對戰：任選兩隊，看戰力和誰會贏。"""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st

from fantasy.analysis import versus as V
from fantasy.core.models import OUT_STATUS
from fantasy.ui import cards, components as C

BASIS = {"typical": "一般週", "now": "本週", "week": "指定週次"}


def _profile_item(an, t, proj, label):
    b = an.b
    ap, stn = an.allplay(), an.strengths()
    order = an.power_order()
    prof = stn["profile"].get(t, {}) if stn else {}
    outs = [p for s in b.rosters.get(t, []) if (p := b.players.get(s.player_key))
            and (p.status or "").upper() in OUT_STATUS]
    team = b.teams.get(t)
    pills = ([("強 " + x, "good") for x in prof.get("strong", [])] + [("弱 " + x, "bad") for x in prof.get("weak", [])]
             + [("放棄 " + x, "") for x in prof.get("punts", [])])
    sub = f'<span class="bz-fresh">🏀 {label} {sum(proj.games.values()):.0f} 場</span>'
    if outs:
        sub += "　" + "".join(C.face(p, "O", "bad", True, small=True) for p in outs[:4])
    rank = order.index(t) + 1 if ap and t in order else None
    return {"title": b.team_name(t), "avatar_html": C.avatar(b.team_name(t), t, team.logo if team else ""),
            "pills": pills, "sub": sub, "right": f"#{rank}" if rank else "–",
            "right_sub": f"戰力 {C.pct(ap['power'][t])}" if ap and t in ap["power"] else "戰力",
            "right_tone": C.prob_tone(ap["power"][t]) if ap and t in ap["power"] else ""}


def tab_versus(an):
    b = an.b
    lg = b.league
    teams = list(b.teams)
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
           f"{mp.exp_w:.1f} : {mp.exp_l:.1f}", "預估拿下幾個類別", mp.p_win,
           top=BASIS[basis] + (f" · 第 {week} 週" if week else ""), gauge_label="A 的勝率",
           sub=f"B 勝率 {C.pct(mp.p_loss)}　平手 {C.pct(mp.p_tie)}")
    C.note(note)
    C.section("類別戰況")
    C.cat_rows(mp.rows, "A", "B", show_current=(basis == "now"), win_label="A 贏")
    with st.expander("A 的各種比分機率", icon=":material/bar_chart:"):
        C.score_chart(mp.dist, "")

    sw = V.swings(b, mp, gpp)
    if sw:
        C.section("勝負關鍵", "勝率 30–70% 的類別。標籤是差距（例如「B +11」是 B 多 11 個）；"
                  "「每場 +3.2」是 A 換一個人時，新人每場要比被換掉的人多幾個才追得上；小頭像是自由球員裡最能補這一項的人。")
        items = []
        for x in sw:
            c = x["cat"]
            if c.kind == "count":
                close, gap = x["gap"] < 1, f"{x['gap']:.0f}"
            elif c.kind == "pct":
                close, gap = x["gap"] < 0.0015, f"{x['gap'] * 1000:.0f}‰"
            else:
                close, gap = x["gap"] < 0.02, f"{x['gap']:.2f}"
            pills = [("幾乎打平", "warn")] if close else [(("A +" if x["ahead"] else "B +") + gap, "good" if x["ahead"] else "bad")]
            if not x["ahead"] and not close and c.kind == "count" and x.get("per_game"):
                pills.append((f"每場 +{x['per_game']:.1f}", ""))
            sub = ""
            if x.get("fa"):
                fp = b.players.get(x["fa"][0])
                if fp:
                    sub = (f'<div class="bz-ben">補 {C.face(fp, "+", "good", small=True)}'
                           f'<span>{C.esc(fp.name.split()[-1])}</span></div>')
            items.append({"title": c.zh, "p": None, "badge": c.abbr, "badge_color": C.prob_color(x["pw"]),
                          "pills": pills, "sub": sub, "right": C.pct(x["pw"]),
                          "right_sub": "A 贏", "right_tone": C.prob_tone(x["pw"])})
        C.player_rows(items)

    lbl = {"typical": "一般週", "now": "本週剩下", "week": f"第 {week} 週"}[basis]
    C.section("兩隊戰力", "右邊是全聯盟戰力排名。綠色是強項、紅色是弱項，小頭像是缺陣的人，🏀 是能上場的場次。")
    C.player_rows([_profile_item(an, a, mp.my_proj, lbl), _profile_item(an, o, mp.opp_proj, lbl)])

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
    st.link_button("把這場模擬分享到 LINE", icon=":material/share:", url="https://line.me/R/share?text=" + quote(text), use_container_width=True)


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
    C.note("一開始會先幫你選好「交易配對」找到的組合，可以自己改。選對象和雙方要換的人，看交易前後你的各類別、戰力、剩下賽季和季後賽的變化；最後幫你寫好提案訊息。")
    if st.session_state.get("tr_partner") not in others:
        st.session_state["tr_partner"] = default_partner
    partner = st.selectbox("交易對象", others, format_func=b.team_name, key="tr_partner")
    deal = next((m["deal"] for m in matches if m["team"] == partner and m["deal"]), None)
    mine = [s_.player_key for s_ in b.rosters.get(b.me, []) if s_.player_key in b.players]
    theirs = [s_.player_key for s_ in b.rosters.get(partner, []) if s_.player_key in b.players]
    lab = lambda k: C.player_label(b.players.get(k))  # noqa: E731
    if f"tr_give_{partner}" not in st.session_state:
        st.session_state[f"tr_give_{partner}"] = [deal[1]] if deal and deal[1] in mine else []
    if f"tr_get_{partner}" not in st.session_state:
        st.session_state[f"tr_get_{partner}"] = [deal[2]] if deal and deal[2] in theirs else []
    st.session_state[f"tr_give_{partner}"] = [k for k in st.session_state[f"tr_give_{partner}"] if k in mine]
    st.session_state[f"tr_get_{partner}"] = [k for k in st.session_state[f"tr_get_{partner}"] if k in theirs]
    give = st.multiselect("我送出", mine, format_func=lab, key=f"tr_give_{partner}", placeholder="選你的球員")
    get = st.multiselect("我換來", theirs, format_func=lab, key=f"tr_get_{partner}", placeholder="選對方的球員")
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
    dp = p1 - p0
    if dp >= 0.02:
        vd, col = "這筆交易對你有利", C.WIN
    elif dp <= -0.02:
        vd, col = "這筆交易對你不利", C.LOSS
    else:
        vd, col = "差不多，看你想補哪幾項", C.TIE
    C.md(f'<div class="bz-card" style="text-align:center;border-color:{col}55">'
         f'<div style="font-size:1.25rem;font-weight:900;color:{col}">{vd}</div>'
         f'<div class="bz-gauge" style="margin-top:.2rem">{C.gauge(acc, "對方接受機會")}</div></div>')
    C.tiles([("我的戰力", C.pct(p1), f"{(p1 - p0) * 100:+.1f}", "good" if p1 >= p0 else "bad"),
             ("對方戰力", C.pct(q1), f"{(q1 - q0) * 100:+.1f}"),
             ("類別名次", f"▲{sum(1 for x in ev['cats'] if (x['rank0'] or 0) > (x['rank1'] or 0))} "
                         f"▼{sum(1 for x in ev['cats'] if (x['rank0'] or 0) < (x['rank1'] or 0))}", "變好／變差")])
    C.section("你的各類別名次會怎麼變", "一般週的全聯盟排名，▲ 代表變好")
    C.delta_rows([{"label": x["cat"].abbr, "r0": x["rank0"], "r1": x["rank1"]} for x in ev["cats"]], len(b.teams))
    with st.expander("看交易前後的數字"):
        rows = [[f"<b>{C.esc(x['cat'].abbr)}</b>", C.esc(C.catv(x["cat"], x["before"])), C.esc(C.catv(x["cat"], x["after"]))]
                for x in ev["cats"]]
        C.table(["類別", "交易前", "交易後"], rows, ["l", "r", "r"], raw=True)
    C.section("整季影響", "剩下週勝＝之後每週預估贏的週數加總；季後賽場次＝送出和換來的人在季後賽週的比賽數；"
              "價值＝整季平均每場的綜合價值。")
    t = []
    if ev.get("rest_season"):
        a, b2, n = ev["rest_season"]
        t.append(("剩下週勝", f"{b2:.1f}", f"原本 {a:.1f}（{b2 - a:+.1f}）", "good" if b2 >= a else "bad"))
    if ev.get("playoff_games"):
        g0, g1 = ev["playoff_games"]
        t.append(("季後賽場次", f"{g1}", f"送出 {g0}（{g1 - g0:+d}）", "good" if g1 >= g0 else "bad"))
    vg, vv = ev["value_get"], ev["value_give"]
    t.append(("價值", f"{vg - vv:+.1f}", "你賺" if vg > vv + 0.3 else ("對方賺" if vv > vg + 0.3 else "大致公平"),
              "good" if vg > vv + 0.3 else ("bad" if vv > vg + 0.3 else "warn")))
    C.tiles(t)
    for team, ks in ev.get("dropped", {}).items():
        who = "你" if team == b.me else "對方"
        C.md(f'<div class="bz-ben" style="color:#F87171">{who}人數變多要丟 '
             + "".join(C.face(b.players[k], "−", "bad", True, small=True) + f'<span>{C.esc(b.players[k].name.split()[-1])}</span>'
                       for k in ks if k in b.players) + "</div>")
    msg = an.trade_message(partner, tuple(give), tuple(get))
    C.section("交易提案訊息", "依對方的弱項寫好的，可以直接傳")
    st.code(msg, language=None, wrap_lines=True)
    st.link_button("用 LINE 傳給對方", icon=":material/send:", url="https://line.me/R/share?text=" + quote(msg), use_container_width=True)
    C.share_card("把提案做成圖卡", "trade", lambda: cards.trade_card(b, partner, list(give), list(get), ev, st_now, msg),
                 "trade-proposal.png")


def tab_preview(an, go=None):
    from fantasy.analysis import preview as P
    b = an.b
    with st.spinner("用下週的賽程模擬…"):
        pv = an.preview()
    if not pv:
        C.empty("還讀不到下週的對手（可能已經是最後一週，或聯盟還沒排好賽程）")
        return
    mp, o = pv["mp"], pv["opp"]
    s, e = pv["start"], pv["end"]
    tm, to = b.teams.get(b.me), b.teams.get(o)
    std = an.standings()

    def rec(t):
        x = std.get(t) or {}
        return f"{int(x.get('w', 0))}-{int(x.get('l', 0))}-{int(x.get('t', 0))}" if x else ""
    chips = [C.chip("能上場", f"{pv['games_me']} vs {pv['games_opp']} 場")]
    if pv["opp_power_rank"]:
        chips.append(C.chip("對手戰力", f"#{pv['opp_power_rank']}"))
    chips.append(C.chip("平手", C.pct(mp.p_tie)))
    C.hero({"name": b.team_name(b.me), "key": b.me, "logo": tm.logo if tm else "", "who": rec(b.me) or "我"},
           {"name": b.team_name(o), "key": o, "logo": to.logo if to else "", "who": rec(o) or "對手"},
           f"{mp.exp_w:.1f} : {mp.exp_l:.1f}", "預估拿下幾個類別", mp.p_win,
           top=f"第 {pv['week']} 週預告 · {s.month}/{s.day}–{e.month}/{e.day}", chips=chips)
    C.note("用下週的真實 NBA 賽程、兩隊現在的陣容和傷兵預估。下週一開打前隨時會變，週日晚上再看一次最準。")
    C.share_card("做成圖卡", "preview", lambda: cards.preview_card(b, pv, std), f"week{pv['week']}-preview.png")

    C.section("每天能上場幾人", "數字是扣掉先發位置上限後真的能算分的人數，亮起來的是那天比較多的一方；"
              "小字 +1 是那天有比賽卻沒有先發位置、會坐板凳的人數。日期是美東時間。")

    def cell(v, allv, other, cls):
        extra = f'<i>+{allv - v}</i>' if allv > v else ""
        return f'<div class="c {cls}{" on" if v > other else ""}"><b>{v}</b>{extra}</div>'
    head = "".join(f'<div class="h">{x["wd"]}<span>{x["date"].month}/{x["date"].day}</span></div>' for x in pv["days"])
    row_me = "".join(cell(x["me"], x["me_all"], x["opp"], "me") for x in pv["days"])
    row_op = "".join(cell(x["opp"], x["opp_all"], x["me"], "op") for x in pv["days"])
    gm, go_ = pv["games_me"], pv["games_opp"]
    C.md(f'<div class="bz-days"><div class="lb"></div>{head}<div class="h t">合計</div>'
         f'<div class="lb">我</div>{row_me}<div class="t {"good" if gm >= go_ else ""}">{gm}</div>'
         f'<div class="lb">對手</div>{row_op}<div class="t {"good" if go_ > gm else ""}">{go_}</div></div>')

    C.section("類別預估", "左邊是你、右邊是對手，中間是你贏這一類的機率。")
    C.cat_rows(mp.rows, "我", "對手", show_current=False, win_label="我贏")

    if pv["picks"]:
        C.section("下週可以補誰", "下週場次多、又能補到拉鋸類別的自由球員；右邊是換進來後下週多拿幾個類別。週日先簽好，週一就能上場。")
        items = []
        for x in pv["picks"]:
            p, d = b.players.get(x["key"]), b.players.get(x["drop"])
            pills = [(f"下週 {x['games']} 場", "good" if x["games"] >= 4 else "")]
            if x["ups"]:
                pills.append(("補 " + "、".join(x["ups"]), "info"))
            own = b.fa_own.get(x["key"])
            if own and own.type == "waivers":
                pills.append(("waiver", "warn"))
            items.append({"p": p, "pills": pills,
                          "sub": f'{C.face(d, "−", "bad", True, small=True)} <span style="color:#8B93A3">換掉 {C.esc(d.name.split()[-1] if d else "?")}</span>',
                          "right": f"{x['gain']:+.1f}", "right_sub": "類別", "right_tone": "good"})
        C.player_rows(items)
    else:
        C.section("下週可以補誰")
        C.empty("自由球員裡沒有明顯比你現在陣容好的，下週不用急著換")

    if pv["back"]:
        C.section("對手下週回來的傷兵", "預計下週前或下週中復出，對手會變強。")
        C.player_rows([{"p": b.players.get(x["key"]), "pills": [("下週開打前回來" if x["early"] else f"{C.d_tw(x['ret'])} 回來", "warn")],
                        "right": f"#{_vrank(b, x['key'])}", "right_sub": "全聯盟"} for x in pv["back"] if x["key"] in b.players])

    if pv["focus"]:
        C.section("對手重點", "從球探報告挑出來的重點。")
        C.md('<div class="bz-ins">' + "".join(
            f'<div class="it"><div class="ic {x["tone"]}">{x["icon"]}</div><div style="min-width:0">'
            f'<div class="tt">{C.esc(x["title"])}</div><div class="tx">{C.esc(x["text"])}</div></div></div>' for x in pv["focus"]) + "</div>")
        if go:
            st.button("看完整球探報告 ›", key="pv_scout", use_container_width=True,
                      on_click=go, args=("聯盟 › 球探", {"scout_team": o}))

    text = P.text(b, pv)
    st.link_button("傳到 LINE", "https://line.me/R/share?text=" + quote(text), icon=":material/share:",
                   use_container_width=True)


def _vrank(b, key):
    keys = sorted(b.rostered_keys(), key=lambda k: -b.long_values.get(k, -99))
    return keys.index(key) + 1 if key in keys else "–"


def render(an, go=None):
    if not an.ready:
        st.error("NBA 賽程讀取失敗，暫時無法模擬。")
        return
    sub = C.subnav("對戰", ["兩隊對戰", "下週預告", "交易評估"])
    if sub == "兩隊對戰":
        tab_versus(an)
    elif sub == "下週預告":
        tab_preview(an, go)
    else:
        tab_trade(an)
