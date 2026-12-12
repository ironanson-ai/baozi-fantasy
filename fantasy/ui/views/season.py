"""整季：每週對手、戰力排名、各隊優劣勢（含交易配對）、季後賽賽程。"""
from __future__ import annotations

import streamlit as st

from fantasy.analysis import league as L
from fantasy.config import SEARCH
from fantasy.ui import cards, components as C


def _rank_bg(rank: int, n: int) -> str:
    """名次底色：前三分之一綠、後三分之一紅、中間幾乎透明；越前／越後顏色越飽和。"""
    if not rank or n <= 1:
        return "transparent"
    x = (rank - 1) / (n - 1)
    if x <= 0.34:
        return f"rgba(34,197,94,{0.16 + 0.5 * (0.34 - x) / 0.34:.2f})"
    if x >= 0.66:
        return f"rgba(242,84,91,{0.14 + 0.46 * (x - 0.66) / 0.34:.2f})"
    return "rgba(255,255,255,.04)"


def _short(name: str, n: int) -> str:
    return name if len(name) <= n else name[:n] + "…"


def _team_av(b, t):
    team = b.teams.get(t)
    return C.avatar(b.team_name(t), t, team.logo if team else "")


def tab_weeks(an):
    b = an.b
    weeks = an.my_weeks()
    if not weeks:
        C.empty("讀不到每週對戰")
        return
    done = [r for r in weeks if "score" in r]
    wins = sum(1 for r in done if r["score"][0] > r["score"][1])
    fut = [r for r in weeks if "p_win" in r and r["week"] > b.league.current_week]
    C.tiles([("已結束", f"{wins}-{len(done) - wins}", "週勝-負"),
             ("本週勝率", next((C.pct(r["p_win"]) for r in weeks if r["week"] == b.league.current_week and "p_win" in r), "–"), ""),
             ("剩下預估", f"{sum(r['p_win'] for r in fut):.1f}", f"週勝（共 {len(fut)} 週）")])
    C.md(C.season_strip(weeks, b.league.current_week)
         + '<div class="bz-legend"><span><i class="lg g"></i>贏 <i class="lg r"></i>輸</span><span>數字＝之後的勝率</span>'
           '<span>橘框＝本週</span></div>')
    items = []
    for r in weeks:
        cur = r["week"] == b.league.current_week
        title = b.team_name(r["opp"]) + ("（本週）" if cur else "") + ("（季後賽）" if r.get("playoffs") else "")
        if "score" in r:
            w, l, t = r["score"]
            res = "贏" if w > l else ("輸" if l > w else "平")
            tone = {"贏": "good", "輸": "bad", "平": "warn"}[res]
            items.append({"title": title, "badge": f"W{r['week']}", "badge_color": {"good": "#1F9D55", "bad": "#D64545", "warn": "#D69E2E"}[tone],
                          "sub": f"比分 {w}-{l}-{t}", "right": res, "right_tone": tone, "right_sub": ""})
        elif "p_win" in r:
            gm, go = r["games"]
            items.append({"title": title, "badge": f"W{r['week']}", "badge_color": C.prob_color(r["p_win"]) if cur else "#94A3B8",
                          "sub": f"{C.mini_bar(r['p_win'])} 上場 {gm:.0f} : {go:.0f}",
                          "right": C.pct(r["p_win"]), "right_sub": "勝率", "right_tone": C.prob_tone(r["p_win"])})
    with st.expander("每一週的對手和比分"):
        C.player_rows(items)
    C.note("未來週次用真實 NBA 賽程和現在的陣容預估；越遠的週次變數越多。")
    fut2 = [r for r in weeks if "mp" in r]
    if fut2:
        w = st.selectbox("看某一週的類別細節", [r["week"] for r in fut2], format_func=lambda x: f"第 {x} 週",
                         key="season_week")
        mp = next(x for x in fut2 if x["week"] == w)["mp"]
        C.cat_rows(mp.rows, "我", "對手", show_current=False)


def tab_power(an):
    b = an.b
    ap = an.allplay()
    if not ap:
        C.empty("讀不到全聯盟陣容")
        return
    with st.spinner("模擬剩下的賽季…"):
        sim = an.season_sim() or {"teams": {}, "n_playoff": b.league.num_playoff_teams or 0}
    standings, lk, power = an.standings(), an.luck(), ap["power"]
    items = []
    for i, t in enumerate(an.power_order()):
        s = standings.get(t, {})
        sm = sim["teams"].get(t, {})
        luck = lk.get(t, {}).get("luck")
        pills = []
        if s:
            pills.append((f"戰績 {int(s.get('w', 0))}-{int(s.get('l', 0))}-{int(s.get('t', 0))}", ""))
        if luck is not None and abs(luck) >= 0.05:
            pills.append((f"運氣 {luck * 100:+.0f}%", "good" if luck > 0 else "bad"))
        sub = (f"🏆{C.mini_bar(sm.get('playoff', 0))}<b>{C.pct(sm.get('playoff'))}</b>" if sm else "")
        items.append({"title": b.team_name(t) + (" ⭐" if t == b.me else ""), "avatar_html": _team_av(b, t),
                      "pills": pills, "sub": sub, "right": C.pct(power[t]), "right_sub": f"戰力 #{i + 1}",
                      "right_tone": C.prob_tone(power[t])})
    C.player_rows(items)
    C.share_card("把戰力排名做成圖卡", "power", lambda: cards.power_card(b, an), f"week{b.league.current_week}-power.png")
    C.note(f"右邊的戰力＝用現在的陣容跟聯盟每一隊對打的平均勝率。🏆＝進季後賽的機率。運氣＝實際勝率減掉「每週跟全聯盟比」的勝率，正的代表抽到好對手。"
           f"季後賽機率用真實賽程模擬剩下的例行賽 {SEARCH.season_sims} 次（前 {sim.get('n_playoff', '?')} 名晉級）。")
    C.section("對每一隊", "選一隊，看它跟其他每一隊打的勝率")
    teams = list(b.teams)
    t0 = st.selectbox("用哪一隊看", teams, index=teams.index(b.me) if b.me in teams else 0,
                      format_func=b.team_name, key="vs_team")
    mat = ap["matrix"][t0]
    items = []
    for o in sorted(mat, key=lambda o: -mat[o]["p"]):
        x = mat[o]
        sub = f"預估 {x['ew']:.1f} : {x['el']:.1f}"
        if x["edge"]:
            sub += f"　佔優 {C.esc('、'.join(x['edge']))}"
        if x["behind"]:
            sub += f"　落後 {C.esc('、'.join(x['behind']))}"
        items.append({"title": b.team_name(o), "avatar_html": _team_av(b, o), "sub": sub,
                      "right": C.pct(x["p"]), "right_sub": "勝率", "right_tone": C.prob_tone(x["p"])})
    C.player_rows(items)


def tab_strengths(an):
    b = an.b
    mode = st.segmented_control("依據", ["現在的陣容", "本季實際數據"], default="現在的陣容", key="str_mode") or "現在的陣容"
    blk = an.strengths() if mode == "現在的陣容" else an.actual_strengths()
    if not blk or not blk["ranks"]:
        C.empty("還沒有資料")
        return
    cats = b.league.categories
    n = len(blk["ranks"])
    order = sorted(blk["ranks"], key=lambda t: sum(blk["ranks"][t].values()))
    rows, cls = [], []
    for t in order:
        r = [C.esc(_short(b.team_name(t), 3).replace("…", ""))]
        for c in cats:
            rk = blk["ranks"][t].get(c.abbr)
            r.append((str(rk) if rk else "–", _rank_bg(rk, n) if rk else "transparent"))
        rows.append(r)
        cls.append("me" if t == b.me else "")
    C.section("各類別名次", "綠色前段、紅色後段；依總名次排序")
    C.table(["隊伍"] + [c.abbr for c in cats], rows, ["l"] + ["c"] * len(cats), cls="heat", row_class=cls)
    prof = blk["profile"].get(b.me)
    if prof:
        pills = [(f"強 {x}", "good") for x in prof["strong"]] + [(f"弱 {x}", "bad") for x in prof["weak"]]
        pills += [(f"可能放棄 {x}", "") for x in prof["punts"]]
        C.card(f"你的隊伍：{b.team_name(b.me)}", [], pills)
    with st.expander("每隊的強弱和可能放棄的類別"):
        for t in order:
            p = blk["profile"][t]
            pills = [(f"強 {x}", "good") for x in p["strong"]] + [(f"弱 {x}", "bad") for x in p["weak"]]
            pills += [(f"放棄 {x}", "") for x in p["punts"]]
            C.card(b.team_name(t), [], pills)
    if mode == "現在的陣容":
        C.section("交易配對", "你強他弱、他強你弱的隊伍，和價值相近、雙方都補到弱項的交易")
        matches = L.trade_matches(b, blk)
        if not matches:
            C.empty("目前沒有互補明顯的隊伍")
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


def tab_playoffs(an):
    pg = an.playoff_games()
    if not pg or not pg.get("weeks"):
        C.empty("讀不到季後賽週次設定")
        return
    weeks = pg["weeks"]
    heads = ["球員"] + [f"W{w}" for w in weeks] + ["合計"]
    avg_total = sum(pg["avg"])
    rows = []
    for r in sorted(pg["mine"], key=lambda r: -sum(r["games"])):
        tot = sum(r["games"])
        tone = "good" if tot >= avg_total + 0.5 else ("bad" if tot <= avg_total - 0.5 else "")
        rows.append([C.esc(r["player"].name) + (" <small>IL</small>" if r["il"] else "")] + [str(g) for g in r["games"]]
                    + [C.pill(str(tot), tone)])
    rows.append(["<b>聯盟平均</b>"] + [f"{a:.1f}" for a in pg["avg"]] + [f"<b>{avg_total:.1f}</b>"])
    C.section("你的球員在季後賽週的場次", "綠色比聯盟平均多，紅色比較少")
    C.table(heads, rows, ["l"] + ["c"] * (len(weeks) + 1), raw=True)
    if pg["fa"]:
        C.section("季後賽賽程好的自由球員")
        C.table(heads, [[C.esc(r["player"].name)] + [str(g) for g in r["games"]] + [str(sum(r["games"]))]
                        for r in pg["fa"][:8]], ["l"] + ["c"] * (len(weeks) + 1), raw=True)
    best = sorted(pg["nba"].items(), key=lambda x: -sum(x[1]))[:10]
    C.section("季後賽場次最多的 NBA 球隊")
    C.md("".join(C.pill(f"{t} {sum(g)} 場", "accent") for t, g in best))
