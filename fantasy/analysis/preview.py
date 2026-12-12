"""下週對手預告：下週對誰、用下週真實賽程預估勝負、兩隊每天場次、該補誰。"""
from __future__ import annotations

from fantasy.analysis import versus as V
from fantasy.analysis.recommend import _drop_candidates
from fantasy.core.projection import project_team, summarize, week_dates

WEEKDAY = "一二三四五六日"


def preview(an) -> dict | None:
    b, lg = an.b, an.league
    nw = an.next_week()
    if not nw or not nw.get("opp") or b.ctx is None:
        return None
    w, o = nw["week"], nw["opp"]
    res = an.versus(b.me, o, "week", w)
    if not res:
        return None
    mp, note, gpp = res
    dates = week_dates(lg, w)

    # 每天能上場的人數（扣掉先發位置的上限）
    days = []
    for dm, do in zip(mp.my_proj.days, mp.opp_proj.days):
        d = dm["date"]
        days.append({"date": d, "wd": WEEKDAY[d.weekday()], "me": dm["counted"], "me_all": dm["with_game"],
                     "opp": do["counted"], "opp_all": do["with_game"]})
    games_me = sum(x["me"] for x in days)
    games_opp = sum(x["opp"] for x in days)

    edge = [r["cat"] for r in mp.rows if r["pw"] >= 0.65]
    behind = [r["cat"] for r in mp.rows if r["pw"] <= 0.35]
    swing = [r["cat"] for r in sorted(mp.rows, key=lambda r: abs(r["pw"] - 0.5)) if 0.35 < r["pw"] < 0.65]
    swings = V.swings(b, mp, gpp)

    # 下週可以補誰：場次多的自由球員，換掉你最可以丟的人，看下週多拿幾個類別
    n = len(lg.categories)
    cand = [k for k, _ in nw.get("fa", [])]
    cand += [k for k in b.fa_keys if k in b.rates and k not in cand][:12]
    drops = _drop_candidates(b, 3)
    me_spots = b.rosters.get(b.me, [])
    picks = []
    for k in cand[:16]:
        if k not in b.rates:
            continue
        best = None
        for d in drops:
            pm = project_team(b.ctx, me_spots, dates, add=[(k, dates[0])], drop={d.player_key})
            m2 = summarize(lg.categories, {}, {}, pm, mp.opp_proj, b.me, o)
            gain = m2.exp_w - mp.exp_w
            if best is None or gain > best["gain"]:
                ups = [r1["cat"].abbr for r0, r1 in zip(mp.rows, m2.rows) if r1["pw"] - r0["pw"] >= 0.05]
                best = {"key": k, "drop": d.player_key, "gain": gain, "dwin": m2.p_win - mp.p_win,
                        "games": pm.raw_games.get(k, 0), "ups": ups[:3]}
        if best and best["gain"] >= 0.06:
            picks.append(best)
    picks.sort(key=lambda x: -(x["gain"] + 0.02 * b.long_values.get(x["key"], 0)))

    # 對手：從球探報告挑重點，加上下週會回來的傷兵
    from fantasy.analysis import scout as S
    sc = an.scout(o)
    focus = [x for x in S.insights(b, sc) if x["title"] in ("定位", "弱點", "傷兵展望", "動態")] if sc else []
    back = []
    if sc:
        s, e = lg.weeks[w]
        for x in sc["injured"]:
            if x.get("ret") and x["ret"] <= e:
                back.append({"key": x["key"], "ret": x["ret"], "early": x["ret"] <= s})
    ap = an.allplay()
    order = an.power_order()
    return {"week": w, "start": nw["start"], "end": nw["end"], "opp": o, "mp": mp, "note": note,
            "days": days, "games_me": games_me, "games_opp": games_opp, "edge": edge, "behind": behind,
            "swing": swing[:4], "swings": swings, "picks": picks[:5], "focus": focus, "back": back,
            "opp_power_rank": (order.index(o) + 1) if o in order else None,
            "opp_power": ap["power"].get(o) if ap else None, "n": n}


def text(b, pv: dict) -> str:
    mp = pv["mp"]
    s, e = pv["start"], pv["end"]
    lines = [f"🔮 第 {pv['week']} 週預告（{s.month}/{s.day}–{e.month}/{e.day}）",
             f"{b.team_name(b.me)} vs {b.team_name(pv['opp'])}",
             f"勝率 {mp.p_win * 100:.0f}%，預估 {mp.exp_w:.1f} : {mp.exp_l:.1f}",
             f"能上場場次 {pv['games_me']} vs {pv['games_opp']}"]
    if pv["edge"]:
        lines.append("佔優：" + "、".join(c.abbr for c in pv["edge"]))
    if pv["behind"]:
        lines.append("落後：" + "、".join(c.abbr for c in pv["behind"]))
    if pv["swing"]:
        lines.append("拉鋸：" + "、".join(c.abbr for c in pv["swing"]))
    if pv["picks"]:
        p = pv["picks"][0]
        lines.append(f"建議補 {b.players[p['key']].name}（下週 {p['games']} 場，多拿 {p['gain']:+.1f} 類）")
    return "\n".join(lines)
