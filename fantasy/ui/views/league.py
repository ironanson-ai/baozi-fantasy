"""聯盟：排名、強弱、週報、紀錄、經理。"""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st

from fantasy.ui import cards, components as C
from fantasy.ui.views import data, season


def tab_report(an):
    lg = an.league
    done = [w for w in range(lg.start_week, lg.current_week) if w in lg.weeks]
    if not done:
        C.empty("第一週還沒打完，下週一就有週報了")
        return
    w = st.selectbox("哪一週", list(reversed(done)), format_func=lambda x: f"第 {x} 週", key="rep_week")
    with st.spinner("整理戰報…"):
        rep = an.report(w)
    if not rep:
        st.error(f"第 {w} 週的資料讀取失敗，可以到「更多 → 檢查」看原因。")
        return
    body = [f"<h4>{C.esc(rep['title'])}</h4>"]
    for h, lines in rep["sections"]:
        body.append(f"<h4>{C.esc(h)}</h4>")
        body += [f"<p>{C.esc(x)}</p>" for x in lines]
    C.md(f'<div class="bz-card bz-report">{"".join(body)}</div>')
    text = rep["text"]
    url = "https://line.me/R/share?text=" + quote(text)
    if len(url) > 7500:
        url = "https://line.me/R/share?text=" + quote("\n".join(text.split("\n")[:24]) + "\n…完整版請看 App")
    st.link_button("分享到 LINE", url, icon=":material/share:", use_container_width=True, type="primary")
    C.share_card("把週報做成圖卡", "report", lambda: cards.report_card(an.b, rep), f"week{w}-report.png")
    with st.expander("複製文字"):
        st.code(text, language=None, wrap_lines=True)


def tab_review(an):
    b = an.b
    with st.spinner("讀取上週每天的陣容…"):
        rv = an.review()
    if not rv:
        C.empty("還沒有上週的資料")
        return
    w, l, t = rv["score"]
    res = "贏" if w > l else ("輸" if l > w else "平")
    tone = {"贏": "good", "輸": "bad", "平": "warn"}[res]
    ms, os_ = rv["started"]
    mb, ob = rv["benched"]
    C.tiles([(f"第 {rv['week']} 週", f"{res} {w}-{l}-{t}", f"對 {b.team_name(rv['opp'])[:6]}", tone),
             ("上場場次", f"{ms if ms >= 0 else '–'} vs {os_ if os_ >= 0 else '–'}", "我 vs 對手",
              "good" if ms >= os_ else "bad"),
             ("坐板凳浪費", f"{mb if mb >= 0 else '–'} 場", f"對手 {ob if ob >= 0 else '–'} 場", "bad" if mb > 0 else "good")])
    C.section("各類別結果", "⚡ 代表差一點點")
    groups = []
    for res_, lbl, tone in (("win", "贏", "good"), ("tie", "平", "warn"), ("loss", "輸", "bad")):
        lst = [r for r in rv["rows"] if r["result"] == res_]
        if lst:
            groups.append(f'<div class="sub" style="margin:.2rem 0"><b>{lbl} {len(lst)} 項</b>　'
                          + "".join(C.pill(r["cat"].abbr + (" ⚡" if r["close"] else ""), tone) for r in lst) + "</div>")
    C.md(f'<div class="bz-card">{"".join(groups)}</div>')
    with st.expander("看每一項的數字"):
        C.table(["類別", "我", "對手"], [[f"<b>{C.esc(r['cat'].abbr)}</b>", C.esc(C.catv(r["cat"], r["me"])),
                                         C.esc(C.catv(r["cat"], r["opp"]))] for r in rv["rows"]], ["l", "r", "r"], raw=True)
    if rv["benched_who"]:
        C.section("可惜坐板凳的人", "那天先發還有空位，他有比賽卻沒排上")
        C.player_rows([{"p": b.players.get(k), "right": f"{n} 場", "right_sub": "有比賽沒上", "right_tone": "bad"}
                       for k, n in sorted(rv["benched_who"].items(), key=lambda x: -x[1]) if k in b.players])
    C.section("這週可以改進")
    if rv["tips"]:
        C.actions([{"icon": "💡", "tone": "info", "title": t, "detail": ""} for t in rv["tips"]])
    else:
        C.actions([{"icon": "✅", "tone": "good", "title": "上週陣容排得很好", "detail": "沒有浪費的場次，也沒有差一點就贏的類別"}])


def tab_records(an):
    b = an.b
    with st.spinner("讀取已結束的週次…"):
        rc = an.records()
    if not rc or not rc.get("best"):
        C.empty("還沒有已結束的週次")
        return
    C.section("單週紀錄", "本季每個類別最好的一週")
    items = []
    for a, r in rc["best"].items():
        c = r["cat"]
        team = b.teams.get(r["team"])
        items.append({"title": b.team_name(r["team"]), "badge": a, "badge_color": "#E8833A",
                      "sub": f"第 {r['week']} 週", "right": C.catv(c, r["value"]), "right_sub": c.zh})
    C.player_rows(items)
    C.section("成就徽章")
    items = []
    for t, badges in sorted(rc["badges"].items(), key=lambda x: -len(x[1])):
        if not badges:
            continue
        team = b.teams.get(t)
        items.append({"title": b.team_name(t), "avatar_html": C.avatar(b.team_name(t), t, team.logo if team else ""),
                      "sub": "　".join(f"{e} {C.esc(x)}" for e, x in badges)})
    if items:
        C.player_rows(items)
    else:
        C.empty("還沒有人拿到徽章")
    st_ = rc["streaks"]
    C.section("連勝與類別勝場")
    rows = []
    for t in sorted(st_, key=lambda t: -st_[t]["cat_wins"]):
        rows.append([C.esc(b.team_name(t)), str(st_[t]["cat_wins"]), str(st_[t]["current"]), str(st_[t]["longest"])])
    C.table(["隊伍", "類別勝", "目前連勝", "最長連勝"], rows, ["l", "r", "r", "r"], raw=True,
            row_class=["me" if t == b.me else "" for t in sorted(st_, key=lambda t: -st_[t]["cat_wins"])])


def tab_managers(an):
    b = an.b
    C.note("從最近的換人紀錄看每位經理的習慣：⏱ 是上次操作、🕗 是最常操作的時間（台灣時間）、右邊是 14 天內簽了幾個人。"
           "很久沒動的隊伍，通常是談交易的好對象。")
    items = []
    for m in an.managers():
        t = b.teams.get(m["team"])
        last = f"⏱ {C.ago(m['last'], b.now)}" if m["last"] else "⏱ 很久沒動"
        peak = f"　🕗 常在 {m['peak_hour']} 點" if m["peak_hour"] is not None else ""
        items.append({"title": b.team_name(m["team"]) + (" ⭐" if m["team"] == b.me else ""),
                      "avatar_html": C.avatar(b.team_name(m["team"]), m["team"], t.logo if t else ""),
                      "pills": [(m["style"], m["tone"])] + ([(f"經理 {t.manager}", "")] if t and t.manager else []),
                      "sub": last + peak, "right": f"{m['adds14']}", "right_sub": "14 天簽人"})
    C.player_rows(items)


def _fmt(c, v) -> str:
    return "–" if v is None else C.catv(c, v)


def _rank_pill(rank: int, n: int) -> str:
    tone = "good" if rank <= max(3, n // 3) else ("bad" if rank > n - max(3, n // 3) else "")
    return f'<span class="bz-pill {tone}">第 {rank} 名</span>'


def tab_scout(an, go=None):
    from fantasy.analysis import scout as S
    from fantasy.ui.runtime import ai_key, ai_model
    b = an.b
    if not an.ready:
        st.error("NBA 賽程讀取失敗，暫時無法分析。")
        return
    teams = [t for t in b.teams if t != b.me] + [b.me]
    opp = b.my_matchup.opponent(b.me) if b.my_matchup else teams[0]
    try:
        nxt = (an.next_week() or {}).get("opp")
    except Exception:  # noqa: BLE001
        nxt = None
    if st.session_state.get("scout_team") not in teams:
        st.session_state["scout_team"] = opp

    def lab(k):
        tag = "（這週對手）" if k == opp else ("（下週對手）" if k == nxt else ("（我）" if k == b.me else ""))
        return b.team_name(k) + tag
    t = st.selectbox("看哪一隊", teams, key="scout_team", format_func=lab)
    with st.spinner("整理球探報告…"):
        an.scoreboards()
        r = an.scout(t)
    if not r:
        C.empty("資料不足，暫時無法分析這一隊")
        return
    n = r["n"]
    team = b.teams.get(t)
    w, l, ti = r["record"]
    mg = r["manager"]
    chips = [C.chip("排名", f"#{r['standing']}" if r["standing"] else "–"),
             C.chip("戰績", f"{int(w or 0)}-{int(l or 0)}-{int(ti or 0)}"),
             C.chip("戰力", f"#{r['power_rank']}" if r["power_rank"] else "–")]
    form = []
    for lbl, x in (("上週", r["last"]), ("本週", r["cur"])):
        if x:
            res = "贏" if x["w"] > x["l"] else ("輸" if x["l"] > x["w"] else "平")
            tone = "good" if x["w"] > x["l"] else ("bad" if x["l"] > x["w"] else "warn")
            form.append(f'<span class="bz-pill {tone}">{lbl} {x["w"]}-{x["l"]}-{x["t"]} {res}</span>'
                        f'<span class="bz-fresh">vs {C.esc(b.team_name(x["opp"]))}</span>　')
    C.md(f'<div class="bz-card"><div style="display:flex;align-items:center;gap:.7rem">'
         f'{C.avatar(b.team_name(t), t, team.logo if team else "", large=True)}<div style="min-width:0">'
         f'<div style="font-size:1.08rem;font-weight:800">{C.esc(b.team_name(t))}</div>'
         + (f'<span class="bz-pill {mg["tone"]}">{C.esc(mg["style"])}</span>' if mg else "")
         + f'</div></div><div class="meta" style="display:flex;gap:.4rem;margin-top:.6rem;flex-wrap:wrap">{"".join(chips)}</div>'
         + (f'<div style="margin-top:.5rem">{"".join(form)}</div>' if form else "") + "</div>")
    if t == nxt and go:
        st.button("這隊是你下週的對手，看下週預告 ›", key="scout_to_pv", use_container_width=True, type="primary",
                  on_click=go, args=("對戰 › 下週預告",))

    ins = S.insights(b, r)
    if ins:
        C.section("球探總評", "根據下面的數據自動整理的重點；按最下面「分享」可以把這段傳到 LINE。")
        C.md('<div class="bz-ins">' + "".join(
            f'<div class="it"><div class="ic {x["tone"]}">{x["icon"]}</div><div style="min-width:0">'
            f'<div class="tt">{C.esc(x["title"])}</div><div class="tx">{C.esc(x["text"])}</div></div></div>' for x in ins) + "</div>")

    vm = r.get("vs_me")
    if vm:
        C.section("如果跟你對上", "用兩隊現在的陣容打一般週（每人約 3.5 場）。條是你的勝率；下面是你穩拿、他穩拿、還有決定勝負的類別。")
        chips = ([f'<span class="bz-pill good">{C.esc(c.abbr)}</span>' for c in vm["edge"]]
                 + [f'<span class="bz-pill bad">{C.esc(c.abbr)}</span>' for c in vm["behind"]]
                 + [f'<span class="bz-pill warn">{C.esc(c.abbr)}</span>' for c in vm["swing"]])
        h2h = ""
        if vm["h2h"]:
            h2h = '<div class="bz-fresh" style="margin-top:.45rem">本季交手　' + "　".join(
                f'W{x["week"]} <b style="color:{C.WIN if x["score"][0] > x["score"][1] else (C.LOSS if x["score"][0] < x["score"][1] else C.TIE)}">'
                f'{x["score"][0]}-{x["score"][1]}</b>' for x in vm["h2h"]) + "</div>"
        C.md(f'<div class="bz-card">{C.wp_bar(vm["p_win"])}<div class="bz-legend" style="margin-top:.2rem"><span>你</span>'
             f'<span>預估 {vm["exp"][0]:.1f} : {vm["exp"][1]:.1f}</span><span>{C.esc(b.team_name(t))}</span></div>'
             f'<div style="margin-top:.55rem"><span class="bz-fresh">你穩拿・他穩拿・勝負關鍵　</span>{"".join(chips)}</div>{h2h}</div>')

    def faces(players, show_val=None):
        out = []
        for x in players:
            p = b.players.get(x["key"])
            if not p:
                continue
            v = ""
            if show_val is not None and x.get("season") is not None:
                v = f' <span class="bz-fresh">{C.esc(_fmt(show_val, x["season"]))}'
                if x.get("recent") is not None and show_val.kind == "pct":
                    v += f'→<b style="color:{C.prob_color(0.5 + (x["recent"] - x["season"]) * 8)}">{C.esc(_fmt(show_val, x["recent"]))}</b>'
                v += "</span>"
            out.append(f'<span style="display:inline-flex;align-items:center;gap:.3rem;white-space:nowrap">'
                       f'{C.face(p, small=True)}<span>{C.esc(p.name.split()[-1])}</span>{v}</span>')
        return f'<div class="bz-ben" style="color:#B4BAC5">{"".join(out)}</div>' if out else ""

    if r["strong"]:
        C.section("強項", "這隊在全聯盟名次最好的類別（現在陣容的一般週預估），下面是撐起這一項的人。")
        C.player_rows([{"title": x["cat"].zh, "badge": x["cat"].abbr, "badge_color": C.WIN, "p": None,
                        "sub": faces(x["players"]), "right": f"#{x['rank']}", "right_sub": f"共 {n} 隊", "right_tone": "good"}
                       for x in r["strong"]])
    if r["weak"]:
        C.section("弱項", "名次最差的類別，下面是拖累的人；命中率類別會顯示「本季 → 近 30 天」。")
        C.player_rows([{"title": x["cat"].zh, "badge": x["cat"].abbr, "badge_color": C.LOSS, "p": None,
                        "sub": faces(x["players"], x["cat"]), "right": f"#{x['rank']}", "right_sub": f"共 {n} 隊",
                        "right_tone": "bad"} for x in r["weak"]])
    if r["team_fg"] or r["cold"]:
        C.section("手感", "色條是近 30 天的命中率，白線是平常。")
        items = []
        if r["team_fg"]:
            s0, s1 = r["team_fg"]
            items.append({"title": "全隊 FG%", "p": None, "badge": "隊", "badge_color": C.team_color(t),
                          "sub": C.cmp_bar("FG%", s1, s0, 0.40, 0.52), "right": f"{(s1 - s0) * 1000:+.0f}",
                          "right_sub": "千分點", "right_tone": "good" if s1 >= s0 else "bad"})
        for x in r["cold"] + r["hot"]:
            items.append({"p": x["player"], "sub": C.cmp_bar("FG%", x["fg_r"], x["fg_b"], 0.35, 0.65),
                          "right": f"{(x['fg_r'] - x['fg_b']) * 1000:+.0f}", "right_sub": "千分點",
                          "right_tone": "good" if x["fg_r"] >= x["fg_b"] else "bad"})
        C.player_rows(items)
    if r["injured"]:
        C.section("傷兵", "健康回來的戰力：假設這些人全部回來、照平常上場，對聯盟每一隊的平均勝率排名。")
        items = []
        for x in r["injured"]:
            p = b.players.get(x["key"])
            icon, zh = C.injury_zh(x["detail"])
            gp = f'<span class="bz-fresh">本季 {int(x["gp"])} 場</span>' if x.get("gp") else ""
            items.append({"p": p, "pills": [(C.status_zh(x["status"]) if x["status"] else "傷兵", "bad")],
                          "sub": f'<span class="bz-inj">{icon} {C.esc(zh)}</span><span class="bz-back{"" if x["ret"] else " no"}">'
                                 f'⏱ {C.back_in(x["ret"], b.today)}</span> {gp}'})
        C.player_rows(items)
        if r["healthy_rank"] and r["power_rank"]:
            up = r["power_rank"] - r["healthy_rank"]
            C.tiles([("現在戰力", f"#{r['power_rank']}", C.pct(r["power"])),
                     ("健康回來", f"#{r['healthy_rank']}", C.pct(r["healthy_power"]), "good" if up > 0 else ""),
                     ("差距", f"{up:+d}", "名", "good" if up > 0 else "")])

    tdn = r.get("trend") or {}
    if tdn.get("up") or tdn.get("down"):
        C.section("類別趨勢", f"最近三週的平均名次跟整季（{tdn['weeks']} 週）比，差兩名以上的類別。")
        C.player_rows([{"title": c.zh, "badge": c.abbr, "badge_color": C.WIN, "p": None,
                        "sub": f'<span class="bz-fresh">整季平均第 {rk + d:.1f} 名 → 最近三週第 {rk:.1f} 名</span>', "right": f"▲{d:.1f}",
                        "right_sub": "名", "right_tone": "good"} for c, d, rk in tdn.get("up", [])]
                      + [{"title": c.zh, "badge": c.abbr, "badge_color": C.LOSS, "p": None,
                          "sub": f'<span class="bz-fresh">整季平均第 {rk - d:.1f} 名 → 最近三週第 {rk:.1f} 名</span>', "right": f"▼{d:.1f}",
                          "right_sub": "名", "right_tone": "bad"} for c, d, rk in tdn.get("down", [])])

    if r.get("roster"):
        C.section("陣容總覽", "依整季價值排序。右邊是在全聯盟已簽球員的排名；標籤是他最強的兩項（每場）。")
        role_tone = {"主力": "accent", "輪替": "info", "板凳": "", "傷兵": "bad"}

        def roster_item(x):
            p = b.players.get(x["key"])
            pills = [(x["role"], role_tone[x["role"]])] + [(f"{c.abbr} {_fmt(c, v)}", "good") for c, v in x["top"]]
            fm = x.get("form")
            if fm is not None and abs(fm) >= 0.8:
                pills.append(("近況 ↑" if fm > 0 else "近況 ↓", "good" if fm > 0 else "bad"))
            return {"p": p, "pills": pills, "right": f"#{x['vrank']}" if x["vrank"] else "–", "right_sub": "全聯盟"}
        C.player_rows([roster_item(x) for x in r["roster"][:6]])
        if len(r["roster"]) > 6:
            with st.expander(f"其他 {len(r['roster']) - 6} 人", icon=":material/groups:"):
                C.player_rows([roster_item(x) for x in r["roster"][6:]])

    sc = r.get("sched")
    if sc:
        C.section("賽程", "名單上健康球員的 NBA 比賽場次總和（不扣先發位置），跟聯盟平均比。")
        t2 = [("本週剩下", f"{sc['now']}", f"平均 {sc['now_avg']:.0f}", "good" if sc["now"] > sc["now_avg"] + 1 else
               ("bad" if sc["now"] < sc["now_avg"] - 1 else ""))]
        if sc.get("next") is not None:
            t2.append((f"第 {sc['next_week']} 週", f"{sc['next']}", f"平均 {sc['next_avg']:.0f}",
                       "good" if sc["next"] > sc["next_avg"] + 1.5 else ("bad" if sc["next"] < sc["next_avg"] - 1.5 else "")))
            t2.append(("下週場次", f"#{sc['next_rank']}", f"共 {n} 隊（多→少）",
                       "good" if sc["next_rank"] <= 3 else ("bad" if sc["next_rank"] > n - 3 else "")))
        C.tiles(t2)

    if r.get("moves"):
        C.section("最近動態", "最近 14 天的簽人、丟人和交易。")
        lab = {"add": ("簽入", "add"), "drop": ("丟掉", "drop"), "trade_in": ("換來", "trade"), "trade_out": ("換走", "trade")}
        rows = []
        for m in r["moves"][:8]:
            p = b.players.get(m["key"])
            a, cls = lab[m["action"]]
            av = C.avatar(p.name, p.team, p.image) if p else C.avatar(m["name"], m["name"])
            rows.append(f'<div class="bz-mv">{av}<span class="a {cls}">{a}</span><span class="n">{C.esc(m["name"])}</span>'
                        f'<span class="t">{C.esc(C.ago(m["ts"], b.now))}</span></div>')
        C.md(f'<div class="bz-list" style="padding:.2rem .8rem">{"".join(rows)}</div>')

    tr = r["trade"]
    if tr:
        C.section("對你的交易價值", f"你的弱項：{'、'.join(c.abbr for c in tr['my_weak'])}；他的弱項："
                  f"{'、'.join(c.abbr for c in tr['their_weak'])}。綠色標籤是高於聯盟平均的數字。")

        def stat_pills(lines):
            return [(f"{x['cat'].abbr} {_fmt(x['cat'], x['v'])}", "good" if x["z"] > 0.5 else ("" if x["z"] > -0.3 else "bad"))
                    for x in lines]
        if tr["fixers"]:
            C.md('<div class="bz-sec" style="margin-top:.3rem"><div class="hd"><span class="bz-pill good">他能補你的</span></div></div>')
            C.player_rows([{"p": b.players.get(x["key"]), "pills": stat_pills(x["lines"]),
                            "right": f"+{x['fit']:.1f}", "right_sub": "補強度", "right_tone": "good"} for x in tr["fixers"]])
        if tr["wants"]:
            C.md('<div class="bz-sec" style="margin-top:.3rem"><div class="hd"><span class="bz-pill info">他會想要你的</span></div></div>')
            C.player_rows([{"p": b.players.get(x["key"]), "pills": stat_pills(x["lines"]),
                            "right": f"+{x['fit']:.1f}", "right_sub": "對他", "right_tone": ""} for x in tr["wants"]])
        d = tr["deal"]
        if d:
            gp, tp = b.players.get(d["give"]), b.players.get(d["get"])
            col = C.WIN if d["dp"] >= 0.01 else (C.LOSS if d["dp"] <= -0.01 else C.TIE)
            C.md(f'<div class="bz-card"><div class="bz-legend" style="margin:0 0 .4rem 0"><span>建議交易</span></div>'
                 f'<div style="display:flex;align-items:center;gap:.5rem">{C.face(gp, "−", "bad")}'
                 f'<span style="font-weight:700">{C.esc(gp.name.split()[-1])}</span><span class="arr" style="color:#6F7787">⇄</span>'
                 f'{C.face(tp, "+", "good")}<span style="font-weight:700">{C.esc(tp.name.split()[-1])}</span></div>'
                 f'<div style="display:flex;gap:.4rem;margin-top:.6rem;flex-wrap:wrap">'
                 f'<span class="bz-chip">你的戰力 <b style="color:{col}">{d["dp"] * 100:+.1f}%</b></span>'
                 f'<span class="bz-chip">對方接受 <b>{d["accept"] * 100:.0f}%</b></span></div></div>')
            if go:
                st.button("拿去交易評估 ›", key="scout_to_trade", use_container_width=True, type="primary", on_click=go,
                          args=("對戰 › 交易評估", {"tr_partner": t, f"tr_give_{t}": [d["give"]], f"tr_get_{t}": [d["get"]]}))

    txt = S.text(b, r)
    C.section("分享")
    C.share_card("做成圖卡", "scout", lambda: cards.scout_card(b, r, ins), f"scout-{t.split('.')[-1]}.png")
    c1, c2 = st.columns(2)
    c1.link_button("傳到 LINE", icon=":material/share:", url="https://line.me/R/share?text=" + quote(txt), use_container_width=True)
    key = ai_key()
    if key:
        if c2.button("AI 寫成報告", icon=":material/auto_awesome:", use_container_width=True, key=f"scout_ai_{t}"):
            from fantasy.analysis import ai
            with st.spinner("AI 撰寫中…"):
                try:
                    st.session_state[f"scout_ai_txt_{t}"] = ai.chat(key, [{"role": "user", "content": S.ai_prompt(b, r)}],
                                                                     model=ai_model(), max_tokens=900)
                except ai.AIError as e:
                    st.error(f"AI 暫時無法使用：{e}")
    else:
        c2.button("AI 寫成報告", icon=":material/auto_awesome:", use_container_width=True, disabled=True, key="scout_ai_off",
                  help="在 Secrets 加 ANTHROPIC_API_KEY 就能用")
    ai_txt = st.session_state.get(f"scout_ai_txt_{t}")
    with st.expander("報告文字（可以複製）", expanded=bool(ai_txt), icon=":material/content_copy:"):
        st.code(ai_txt or txt, language=None, wrap_lines=True)
        if ai_txt:
            st.link_button("把 AI 版傳到 LINE", icon=":material/share:", url="https://line.me/R/share?text=" + quote(ai_txt), use_container_width=True)
    with st.expander("全部經理的換人習慣", icon=":material/badge:"):
        tab_managers(an)


def render(an, go=None):
    if st.query_params.get("s") == "強弱":  # 舊網址
        st.query_params["s"] = "數據"
    sub = C.subnav("聯盟", ["排名", "數據", "球探", "週報", "紀錄"])
    if sub in ("排名", "數據"):
        if not an.ready:
            st.error("NBA 賽程讀取失敗，暫時無法計算。")
            return
        with st.spinner("讀取整季的每週對戰…"):
            an.scoreboards()
    if sub == "排名":
        season.tab_power(an)
    elif sub == "球探":
        tab_scout(an, go)
    elif sub == "數據":
        data.render(an)
    elif sub == "週報":
        tab_report(an)
    else:
        tab_records(an)
