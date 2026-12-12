"""本週：主卡、今日行動、類別、對手比較、自由球員、球員、全聯盟。"""
from __future__ import annotations

import streamlit as st

from fantasy.analysis import recommend
from fantasy.analysis.league import matchup_score
from fantasy.config import TH
from fantasy.ui import components as C


def _hero(an, mp):
    b = an.b
    me, opp = b.teams.get(mp.me), b.teams.get(mp.opp)
    w, l, t = mp.cur_score
    fw, fl, ft = mp.proj_score
    s, e = an.week_window()
    C.hero({"name": me.name if me else "我", "key": mp.me, "logo": me.logo if me else "", "who": "我"},
           {"name": opp.name if opp else "對手", "key": mp.opp, "logo": opp.logo if opp else "", "who": "對手"},
           f"{w}–{l}–{t}", f"第 {b.league.current_week} 週目前比分（{s.month}/{s.day}–{e.month}/{e.day}）",
           mp.p_win, mp.p_tie, mp.p_loss,
           [("預估", f"{fw} : {fl}" + (f"（{ft} 平）" if ft else "")), ("勝率", C.pct(mp.p_win)),
            ("平手", C.pct(mp.p_tie))])


def tab_categories(an, mp):
    C.cat_rows(mp.rows, "我", "對手", show_current=True)
    C.note("數字是預估的最終值，下面小字是目前的值；綠色越長代表你越有機會贏。⚡ 是勝率 40–60% 的拉鋸類別。")
    C.trend_chart(an.trend())
    C.score_chart(mp.dist)


def tab_compare(an, mp):
    b = an.b
    gm, go = sum(mp.my_proj.games.values()), sum(mp.opp_proj.games.values())
    C.tiles([("我剩餘可上場", f"{gm:.1f}", "場"), ("對手剩餘可上場", f"{go:.1f}", "場"),
             ("差距", C.signed(gm - go), "我 − 對手", "good" if gm >= go else "bad")])
    slots = len(b.league.slots)
    rows = []
    for dm, do in zip(mp.my_proj.days, mp.opp_proj.days):
        over = dm["with_game"] - dm["counted"]
        rows.append([C.d_tw(dm["date"]), f"{dm['counted']}/{slots}" + (f"　{over} 人坐板凳" if over else ""),
                     f"{do['counted']}/{slots}"])
    C.section("每天能上場幾人", "美東日期，算到先發位置的上限")
    C.table(["日期", "我", "對手"], rows, ["l", "r", "r"])
    moves = an.opponent_moves()
    C.section("對手本週異動", "對手這週簽了誰、丟了誰")
    if moves:
        C.player_rows([{"p": b.players.get(x["key"]), "title": None if b.players.get(x["key"]) else x["name"],
                        "pills": [("簽入", "bad") if x["action"] == "add" else ("釋出", "good")],
                        "sub": C.ago(x["ts"], b.now)} for x in moves[:6]])
    else:
        C.empty("對手這週還沒換人")
    for tk, proj, title in ((mp.me, mp.my_proj, "我的陣容"), (mp.opp, mp.opp_proj, "對手陣容")):
        items = []
        for s in sorted(b.rosters.get(tk, []), key=lambda s: (s.on_il, -b.values.get(s.player_key, 0))):
            p = b.players.get(s.player_key)
            if not p:
                continue
            pills = [(s.slot, "accent" if s.starting else "")]
            if p.status:
                pills.append((C.status_zh(p.status), C.STATUS_TONE.get(p.status.upper(), "warn")))
            items.append({"p": p, "pills": pills, "right": f"{proj.games.get(s.player_key, 0):.1f}",
                          "right_sub": f"有賽 {proj.raw_games.get(s.player_key, 0)} 場"})
        with st.expander(f"{title}：{b.team_name(tk)}", expanded=(tk == mp.me)):
            C.player_rows(items)


def tab_fa(an, add_today: bool):
    b = an.b
    left = an.adds_left()
    with st.spinner("試算每位自由球員…"):
        _, rows = an.recommendations(add_today)
    good = [r for r in rows if r["delta"] > TH.fa_min_gain]
    tone = "bad" if left == 0 else ("warn" if left == 1 else "")
    C.tiles([("本週還能簽", "–" if left is None else f"{left} 人",
              f"上限 {b.league.max_weekly_adds}" if b.league.max_weekly_adds else "沒有上限", tone),
             ("值得簽", f"{len(good)} 人", "本週有幫助"),
             ("最多多拿", C.signed(good[0]["delta"], 2) if good else "–", "個類別", "good" if good else "")])
    if left == 0:
        C.note("這週不能再簽人了，下面的推薦給下週參考。")
    sp = an.stream_plan(add_today)
    C.section("串流規劃", "剩下的日子怎麼簽、打完幾場再換人，讓上場場次和勝率最大")
    if sp and sp.get("steps"):
        items = []
        for i, x in enumerate(sp["steps"]):
            p, d = b.players.get(x["add"]), b.players.get(x["drop"])
            when = f"{C.d_tw(x['from'])}簽" + (f"，打到 {C.d_tw(x['until'])}" if i < len(sp["steps"]) - 1 else "，打到週末")
            items.append({"p": p, "badge": f"第{i + 1}步", "badge_color": "#E8833A",
                          "sub": f"{when}　丟 <b>{C.esc(d.name if d else '?')}</b>　可打 {x['games']} 場",
                          "pills": [("waiver", "warn")] if b.fa_own.get(x["add"]) and b.fa_own[x["add"]].type == "waivers" else []})
        C.player_rows(items)
        C.tiles([("整套做完", C.signed(sp["gain"], 2), "個類別", "good"), ("勝率", f"{sp['dwin'] * 100:+.0f}%", "變化",
                  "good" if sp["dwin"] >= 0 else "bad"), ("用掉", f"{len(sp['steps'])} 次", "簽人次數")])
    else:
        C.empty((sp or {}).get("reason", "目前沒有值得做的串流"))
    C.section("推薦簽下（本週）", "把「簽 A、丟 B」的每種組合都試算一次，排序看本週預估多拿幾個類別")
    if b.ctx.lineup_mode == "weekly":
        C.note("每週固定陣容：新簽的人本週無法上場，請看下面的長期推薦。")
    if not good:
        C.empty("目前沒有能明顯提高本週勝率的自由球員")
    items = []
    for r in good[:8]:
        p, d = b.players.get(r["add"]), b.players.get(r["drop"])
        pills = []
        if r["waiver"]:
            pills.append((f"waiver，{C.d_tw(r['from'])} 起", "warn"))
        if r["long"] > 0.5:
            pills.append(("長期也更好", "good"))
        elif r["long"] < -1:
            pills.append(("純串流", ""))
        if p and p.status:
            pills.append((C.status_zh(p.status), "bad"))
        chg = "　".join(f"{a} {x * 100:.0f}→{y * 100:.0f}%" for a, x, y, _ in r["changes"][:3])
        sub = (f"丟 <b>{C.esc(d.name if d else '?')}</b> · 上場 {r['games_add']:.1f} vs {r['games_drop']:.1f} 場"
               + (f"<br>{chg}" if chg else ""))
        items.append({"p": p, "pills": pills, "sub": sub, "right": C.signed(r["delta"], 2),
                      "right_sub": f"勝率 {r['dwin'] * 100:+.0f}%", "right_tone": "good"})
    C.player_rows(items)
    nw = an.next_week()
    if nw:
        C.section(f"下週（第 {nw['week']} 週）賽程", f"{nw['start'].month}/{nw['start'].day}–{nw['end'].month}/{nw['end'].day}")
        tl = [("你的球員", f"{nw['mine']} 場", "下週總場次")]
        if nw.get("opp_games") is not None:
            tl.append(("下週對手", f"{nw['opp_games']} 場", b.team_name(nw["opp"])[:6]))
        tl.append(("4 場的球隊", f"{sum(1 for _, g in nw['teams'] if g >= 4)} 隊", "黃金賽程"))
        C.tiles(tl)
        if nw["fa"]:
            C.player_rows([{"p": b.players.get(k), "sub": f"整季價值 {b.long_values.get(k, 0):+.1f}",
                            "right": f"{g} 場", "right_sub": "下週", "right_tone": "good"} for k, g in nw["fa"][:6]])
    lt = an.long_term()
    if lt:
        C.section("長期值得換", "不管本週，整季價值比你名單上最弱的人高")
        C.player_rows([{"p": b.players.get(r["add"]), "sub": f"取代 {C.esc(b.players[r['drop']].name)}",
                        "right": C.signed(r["gain"]), "right_sub": "價值差", "right_tone": "good"} for r in lt[:6]])
    C.section("換人模擬", "自己選一組，看本週的預估怎麼變")
    fa_opts = [k for k in b.fa_keys if k in b.rates][:60]
    my = [s.player_key for s in b.rosters.get(b.me, []) if not s.on_il]
    if not fa_opts or not my:
        C.empty("沒有可以模擬的球員")
        return
    c1, c2 = st.columns(2)
    add_k = c1.selectbox("簽進", fa_opts, format_func=lambda k: C.player_label(b.players.get(k)), key="sim_add")
    drop_k = c2.selectbox("釋出", my, format_func=lambda k: C.player_label(b.players.get(k)), key="sim_drop",
                          index=len(my) - 1)
    base = an.my_proj()
    b0, b1 = recommend.simulate_swap(b, add_k, drop_k, add_today, base)
    C.tiles([("預估比分", f"{b1.proj_score[0]} : {b1.proj_score[1]}", f"原本 {b0.proj_score[0]} : {b0.proj_score[1]}"),
             ("本週勝率", C.pct(b1.p_win), f"{(b1.p_win - b0.p_win) * 100:+.0f}%",
              "good" if b1.p_win >= b0.p_win else "bad"),
             ("預估類別", f"{b1.exp_w:.1f}", f"{b1.exp_w - b0.exp_w:+.2f}")])
    C.cat_rows(b1.rows, "換後", "對手", show_current=False)


def tab_players(an, mp):
    b = an.b
    form = an.form()
    for tk, proj, title in ((mp.me, mp.my_proj, "我"), (mp.opp, mp.opp_proj, "對手")):
        played, benched = an.bench_counts(tk)
        items = []
        for s in sorted(b.rosters.get(tk, []), key=lambda s: (s.on_il, -b.long_values.get(s.player_key, -9))):
            p = b.players.get(s.player_key)
            if not p:
                continue
            f = form.get(s.player_key)
            pills = []
            if f is not None and f >= 1:
                pills.append(("🔥 手感好", "good"))
            elif f is not None and f <= -1:
                pills.append(("🧊 手感差", "info"))
            if p.status:
                pills.append((C.status_zh(p.status), C.STATUS_TONE.get(p.status.upper(), "warn")))
            pl = played.get(s.player_key, 0) if played is not None else None
            bn = benched.get(s.player_key, 0) if benched is not None else 0
            sub = "已打 –" if pl is None else f"本週球隊已賽 {pl} 場" + (f"，其中坐板凳 {bn} 場" if bn else "")
            items.append({"p": p, "pills": pills, "sub": sub, "right": f"{proj.games.get(s.player_key, 0):.1f}",
                          "right_sub": "剩餘場次"})
        C.section(f"{title}：{b.team_name(tk)}")
        C.player_rows(items)
    C.note("坐板凳的場次不計分。手感是近 30 天和本季平均比。")


def tab_league(an):
    b = an.b
    items = []
    for m, mp in an.league_matchups():
        a, o = m.team_keys
        w, l, t = mp.cur_score
        items.append([b.team_name(a), f"{w}-{l}-{t}", f'{C.mini_bar(mp.p_win)}{C.pct(mp.p_win)}', b.team_name(o)])
    if not items:
        C.empty("這週沒有對戰資料")
        return
    C.table(["隊伍", "目前", "勝率", "對手"], items, ["l", "c", "l", "l"], raw=True,
            row_class=["me" if b.me in m.team_keys else "" for m, _ in an.league_matchups()])


def render(an, add_today: bool):
    b = an.b
    m = b.my_matchup
    if not m:
        C.empty("這週沒有你的對戰（可能是季後賽沒晉級，或還沒開打）")
        return
    if not an.ready:
        st.error("NBA 賽程讀取失敗，10 分鐘後會自動重試。現在只顯示目前比分。")
        w, l, t = matchup_score(b.league.categories, m, b.me)
        C.tiles([("目前比分", f"{w}-{l}-{t}", "")])
        return
    mp = an.my_proj()
    _hero(an, mp)
    acts = an.actions(add_today)
    if acts:
        C.section("今日行動", "幫你整理現在最值得做的事")
        C.actions(acts[:5])
    t1, t2, t3, t4, t5 = st.tabs(["類別", "對手比較", "自由球員", "球員", "全聯盟"])
    with t1:
        tab_categories(an, mp)
    with t2:
        tab_compare(an, mp)
    with t3:
        tab_fa(an, add_today)
    with t4:
        tab_players(an, mp)
    with t5:
        tab_league(an)
