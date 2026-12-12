"""本週（首頁）：這週會不會贏、今天要做的事、類別戰況、今晚出賽。"""
from __future__ import annotations

import streamlit as st

from fantasy.analysis.league import matchup_score
from fantasy.data.nba import TW
from fantasy.ui import cards, components as C


def _hero(an, mp):
    b = an.b
    me, opp = b.teams.get(mp.me), b.teams.get(mp.opp)
    fw, fl, ft = mp.proj_score
    s, e = an.week_window()
    left = max(0, (e - b.today).days + 1)
    try:
        sd = an.standings()
    except Exception:  # noqa: BLE001  戰績讀不到就不顯示
        sd = {}
    st_me, st_op = sd.get(mp.me, {}), sd.get(mp.opp, {})

    def rec(x):
        return f"{int(x.get('w', 0))}-{int(x.get('l', 0))}-{int(x.get('t', 0))}" if x else ""
    C.hero({"name": me.name if me else "我", "key": mp.me, "logo": me.logo if me else "", "who": rec(st_me) or "我"},
           {"name": opp.name if opp else "對手", "key": mp.opp, "logo": opp.logo if opp else "", "who": rec(st_op) or "對手"},
           tuple(mp.cur_score), "目前比分", mp.p_win,
           top=f"第 {b.league.current_week} 週 · {s.month}/{s.day}–{e.month}/{e.day}",
           chips=[C.chip("預估", f"{fw}-{fl}" + (f"-{ft}" if ft else "")), C.chip("還剩", f"{left} 天"),
                  C.chip("平手", C.pct(mp.p_tie))])


def _tonight(an, mp):
    b = an.b
    if b.schedule is None:
        return
    items = []
    for s in b.rosters.get(b.me, []):
        p = b.players.get(s.player_key)
        if not p:
            continue
        g = b.schedule.game_on(p.team, b.today)
        if not g:
            continue
        opp = g.away if g.home == p.team else g.home
        vs = f"vs {opp}" if g.home == p.team else f"@ {opp}"
        if g.status == "in":
            when = "比賽中"
        elif g.status == "post":
            when = "已結束"
        elif g.start_utc:
            when = g.start_utc.astimezone(TW).strftime("%H:%M")
        else:
            when = ""
        out = (p.status or "").upper() in ("O", "OUT", "INJ", "SUSP", "NA")
        role = "IL" if s.on_il else ("缺陣" if out else ("先發" if s.starting else "板凳"))
        items.append((0 if s.starting and not out else 1, {"p": p, "sub": role, "sub2": f"{vs} {when}".strip(),
                                                            "bench": not s.starting or out}))
    starters = sum(1 for k, _ in items if k == 0)
    C.section("今天出賽", "時間是台灣時間。半透明的是坐板凳或缺陣的人。",
              right=f'<span class="bz-pill accent">{starters} 先發 / {len(items)} 人</span>' if items else "")
    if items:
        C.tonight([x for _, x in sorted(items, key=lambda x: x[0])])
    else:
        C.empty("今天你的球員都沒有比賽")


def _categories(an, mp):
    C.section("類別", "大字是目前累積、小字是預估的最終數字；亮起來、有圓點的一邊是預估會贏的。中間的條和百分比是我拿下這一項的機率。")
    C.cat_rows(mp.rows, "我", "對手", show_current=True)


def _league(an):
    b = an.b
    items = []
    for m, mp in an.league_matchups():
        a, o = m.team_keys
        if o == b.me:
            a, o = o, a
            p, (wa, wb) = mp.p_loss, (mp.cur_score[1], mp.cur_score[0])
        else:
            p, (wa, wb) = mp.p_win, (mp.cur_score[0], mp.cur_score[1])
        ta, tb = b.teams.get(a), b.teams.get(o)
        items.append({"a": (b.team_name(a), a, ta.logo if ta else ""), "b": (b.team_name(o), o, tb.logo if tb else ""),
                      "wa": wa, "wb": wb, "p": p, "me": b.me in m.team_keys})
    items.sort(key=lambda x: not x["me"])
    if items:
        C.section("聯盟本週", "左右滑看每一組對戰。數字是目前拿下的類別數，條是上面那隊的勝率。")
        C.matchup_carousel(items)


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
        if b.me in (o,):
            a, o = o, a
            pw = mp.p_loss
            w, l, t = mp.cur_score[1], mp.cur_score[0], mp.cur_score[2]
        else:
            pw = mp.p_win
            w, l, t = mp.cur_score
        ta = b.teams.get(a)
        items.append({"title": f"{b.team_name(a)}　vs　{b.team_name(o)}" + (" ⭐" if b.me in m.team_keys else ""),
                      "avatar_html": C.avatar(b.team_name(a), a, ta.logo if ta else ""),
                      "sub": f"目前 {w}-{l}-{t}　{C.mini_bar(pw)}", "right": C.pct(pw), "right_sub": "前者勝率",
                      "right_tone": C.prob_tone(pw)})
    if not items:
        C.empty("這週沒有對戰資料")
        return
    C.player_rows(items)


def render(an, add_today: bool, go=None):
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
    acts = [a for a in an.actions(add_today) if not a["title"].startswith("拉鋸類別")]
    if acts:
        C.section("今天要做的事", "點卡片會直接跳到要處理的畫面。")
        C.actions(acts[:3], go=go, key="home")
        if len(acts) > 3:
            with st.expander(f"還有 {len(acts) - 3} 件事"):
                C.actions(acts[3:], go=go, key="home_more")
    _categories(an, mp)
    C.share_card("把這週戰況做成圖卡", "matchup", lambda: cards.matchup_card(b, an),
                 f"week{b.league.current_week}-matchup.png")
    _tonight(an, mp)
    C.trend_chart(an.trend())
    _league(an)
    C.section("更多細節")
    with st.expander("各種最終比分的機率", icon=":material/bar_chart:"):
        C.score_chart(mp.dist, "")
    with st.expander("上場場次、對手異動", icon=":material/compare_arrows:"):
        tab_compare(an, mp)
    with st.expander("兩隊球員（手感、坐板凳）", icon=":material/groups:"):
        tab_players(an, mp)
