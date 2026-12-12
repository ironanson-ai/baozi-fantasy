"""球探報告：任選一隊，整理成一份能直接拿去談交易的分析。

內容：排名和戰績、上週和本週戰況、強項（和撐起的人）、弱項（和拖累的人）、
命中率低迷的球員、傷兵和「健康回來的話」戰力、他能補你的人、他會想要你的人、建議交易。
"""
from __future__ import annotations

from fantasy.analysis.league import matchup_score, typical_proj
from fantasy.core.cats import cat_value
from fantasy.core.models import DOUBT_STATUS, OUT_STATUS, norm_name
from fantasy.core.projection import cat_dist, score_dist, win_prob


def _per_game(c, r: dict | None):
    """一個類別的每場數字（命中率類算命中率）。"""
    if not r:
        return None
    return cat_value(c, r)


def _week_result(cats, matchups, team):
    for m in matchups or []:
        if team in m.team_keys:
            w, l, t = matchup_score(cats, m, team)
            return {"opp": m.opponent(team), "w": w, "l": l, "t": t}
    return None


def _healthy_power(b, st: dict, team: str) -> float | None:
    """這隊傷兵全部回來的話，對聯盟其他隊的平均勝率。"""
    cats = b.league.categories
    proj = typical_proj(b.ctx, b.rosters.get(team, []), healthy=True)
    mine = {c.abbr: cat_dist(c, {}, proj) for c in cats}
    ps = []
    for o, vals in st["vals"].items():
        if o == team:
            continue
        probs = [win_prob(c, mine[c.abbr], vals[c.abbr]) for c in cats]
        dist = score_dist(probs)
        ps.append(sum(p for (w, l), p in dist.items() if w > l) + 0.5 * sum(p for (w, l), p in dist.items() if w == l))
    return sum(ps) / len(ps) if ps else None


def scout(an, team: str) -> dict | None:
    b = an.b
    cats = b.league.categories
    st = an.strengths()
    if not st or team not in st["ranks"]:
        return None
    n = len(st["ranks"])
    ranks, z = st["ranks"][team], st["z"][team]
    roster = [s for s in b.rosters.get(team, []) if s.player_key in b.players]
    keys = [s.player_key for s in roster]
    ap = an.allplay() or {}
    power = ap.get("power", {})
    order = sorted(power, key=lambda t: -power[t]) if power else []
    sd = an.standings() or {}

    # 戰況
    past = an.past_scoreboards()
    last_w = max(past) if past else None
    last = _week_result(cats, past.get(last_w), team) if last_w else None
    cur = _week_result(cats, b.matchups, team)

    # 強項 / 弱項：名次 + 撐起或拖累的人
    by_rank = sorted(ranks, key=lambda a: ranks[a])
    strong = [a for a in by_rank[:3] if ranks[a] <= max(3, n // 3)]
    weak = [a for a in reversed(by_rank[-3:]) if ranks[a] >= n - max(2, n // 3) + 1]
    cat_of = {c.abbr: c for c in cats}

    def players_for(abbr: str, best: bool, k: int = 3):
        xs = [(b.zcat.get(pk, {}).get(abbr), pk) for pk in keys]
        xs = [x for x in xs if x[0] is not None]
        xs.sort(key=lambda x: -x[0] if best else x[0])
        out = []
        for zz, pk in xs[:k]:
            if (best and zz <= 0.3) or (not best and zz >= -0.3):
                continue
            c = cat_of[abbr]
            out.append({"key": pk, "z": zz, "season": _per_game(c, b.season.get(pk)),
                        "recent": _per_game(c, b.recent.get(pk))})
        return out
    strong_rows = [{"cat": cat_of[a], "rank": ranks[a], "players": players_for(a, True)} for a in strong]
    weak_rows = [{"cat": cat_of[a], "rank": ranks[a], "players": players_for(a, False)} for a in weak]

    # 命中率：全隊近況和這隊手感最冷 / 最熱的人
    sh = an.shooting(False) or {}
    sh_rows = [r for r in sh.get("rows", []) if r["owner"] == team]
    cold = sorted([r for r in sh_rows if r["fg_r"] < r["fg_b"] - 0.03], key=lambda r: r["fg_r"] - r["fg_b"])[:3]
    hot = sorted([r for r in sh_rows if r["fg_r"] > r["fg_b"] + 0.03], key=lambda r: r["fg_b"] - r["fg_r"])[:2]
    team_fg = None
    sm = sum((b.season.get(k) or {}).get("FGM") or 0 for k in keys)
    sa = sum((b.season.get(k) or {}).get("FGA") or 0 for k in keys)
    rm = sum((b.recent.get(k) or {}).get("FGM") or 0 for k in keys)
    ra = sum((b.recent.get(k) or {}).get("FGA") or 0 for k in keys)
    if sa > 0 and ra > 0:
        team_fg = (sm / sa, rm / ra)

    # 傷兵和健康戰力
    injured = []
    for s in roster:
        p = b.players[s.player_key]
        inj = b.injuries.get(norm_name(p.name))
        stt = (p.status or "").upper()
        if s.on_il or stt in OUT_STATUS or stt in DOUBT_STATUS or (inj and "out" in inj.status.lower()):
            injured.append({"key": s.player_key, "status": p.status or ("IL" if s.on_il else ""), "il": s.on_il,
                            "detail": (inj.detail if inj else "") or "", "ret": inj.return_date if inj else None,
                            "gp": (b.season.get(s.player_key) or {}).get("GP"),
                            "value": b.long_values.get(s.player_key, 0)})
    injured.sort(key=lambda x: -x["value"])
    hp = _healthy_power(b, st, team) if injured else None
    healthy_rank = None
    if hp is not None and power:
        others = [power[t] for t in power if t != team]
        healthy_rank = 1 + sum(1 for v in others if v > hp)

    # 交易：他能補你的 / 他會想要你的 / 建議交易
    trade = None
    if team != b.me and b.me in st["ranks"]:
        my_r, my_z = st["ranks"][b.me], st["z"][b.me]
        my_weak = [a for a in sorted(my_r, key=lambda a: -my_r[a]) if my_z.get(a, 0) < 0][:3]
        their_weak = [a for a in sorted(ranks, key=lambda a: -ranks[a]) if z.get(a, 0) < 0][:3]

        def fit(pk, need):
            zc = b.zcat.get(pk, {})
            return sum(max(0.0, zc.get(a, 0)) for a in need)

        def lines(pk, need):
            out = []
            for a in need:
                c = cat_of[a]
                out.append({"cat": c, "v": _per_game(c, b.season.get(pk) or b.rates.get(pk)), "z": b.zcat.get(pk, {}).get(a, 0)})
            return out
        theirs = [s.player_key for s in roster]
        mine = [s.player_key for s in b.rosters.get(b.me, []) if s.player_key in b.players]
        fixers = sorted(((fit(k, my_weak), k) for k in theirs), reverse=True)
        fixers = [{"key": k, "fit": f, "lines": lines(k, my_weak), "value": b.long_values.get(k, 0)}
                  for f, k in fixers[:3] if f > 0.8]
        wants = sorted(((fit(k, their_weak), k) for k in mine), reverse=True)
        wants = [{"key": k, "fit": f, "lines": lines(k, their_weak), "value": b.long_values.get(k, 0)}
                 for f, k in wants[:3] if f > 0.8]
        deal = None
        best = None
        for fx in fixers:
            for wt in wants:
                gap = abs(fx["value"] - wt["value"])
                if gap > 2.0:
                    continue
                sc = fx["fit"] + wt["fit"] - 0.5 * gap
                if best is None or sc > best[0]:
                    best = (sc, wt["key"], fx["key"])
        if best:
            ev = an.trade_eval(team, (best[1],), (best[2],))
            if ev:
                deal = {"give": best[1], "get": best[2], "dp": ev["power_me"][1] - ev["power_me"][0],
                        "accept": ev["accept"]}
        trade = {"my_weak": [cat_of[a] for a in my_weak], "their_weak": [cat_of[a] for a in their_weak],
                 "fixers": fixers, "wants": wants, "deal": deal}

    mgr = next((m for m in an.managers() if m["team"] == team), None)
    rec = sd.get(team, {})
    return {"team": team, "n": n, "standing": rec.get("rank"), "record": (rec.get("w"), rec.get("l"), rec.get("t")),
            "power": power.get(team), "power_rank": order.index(team) + 1 if team in order else None,
            "last": last, "last_week": last_w, "cur": cur, "strong": strong_rows, "weak": weak_rows,
            "cold": cold, "hot": hot, "team_fg": team_fg, "injured": injured[:4], "healthy_power": hp,
            "healthy_rank": healthy_rank, "trade": trade, "manager": mgr}


def _fmt(c, v) -> str:
    if v is None:
        return "–"
    if c.kind == "pct":
        return f"{v:.3f}".lstrip("0")
    if c.kind == "ratio":
        return f"{v:.2f}"
    return f"{v:.1f}"


def text(b, r: dict) -> str:
    """純文字版（LINE 分享用）。"""
    t = r["team"]
    name = b.team_name(t)
    w, l, ti = r["record"]
    out = [f"{name}：第 {r['standing'] or '?'} 名，{int(w or 0)}-{int(l or 0)}-{int(ti or 0)}"]
    form = []
    if r["last"]:
        x = r["last"]
        form.append(f"上週 {x['w']}-{x['l']}-{x['t']} {'贏' if x['w'] > x['l'] else ('輸給' if x['l'] > x['w'] else '平')} {b.team_name(x['opp'])}")
    if r["cur"]:
        x = r["cur"]
        form.append(f"這週對 {b.team_name(x['opp'])} {x['w']}-{x['l']}-{x['t']} {'領先' if x['w'] > x['l'] else ('落後' if x['l'] > x['w'] else '平手')}")
    if form:
        out.append("，".join(form) + "。")
    if r["strong"]:
        parts = [f"{x['cat'].abbr} 第 {x['rank']}" for x in r["strong"]]
        who = [b.players[p["key"]].name for x in r["strong"] for p in x["players"]][:4]
        out.append("\n- 強項：" + "、".join(parts) + (f"（{'、'.join(dict.fromkeys(who))}）" if who else ""))
    if r["weak"]:
        parts = [f"{x['cat'].abbr} 第 {x['rank']}" for x in r["weak"]]
        out.append("\n- 弱項：" + "、".join(parts))
        for x in r["cold"]:
            out.append(f"  {x['player'].name} 平常 FG% {x['fg_b']:.3f}，近 30 天 {x['fg_r']:.3f}".replace("0.", "."))
    if r["injured"]:
        inj = "、".join(f"{b.players[x['key']].name}" + (f"（本季 {int(x['gp'])} 場）" if x.get("gp") else "")
                       for x in r["injured"][:3])
        line = f"\n- 傷兵：{inj}"
        if r["healthy_rank"]:
            line += f"。健康回來的話戰力約第 {r['healthy_rank']} 名（現在第 {r['power_rank']} 名）"
        out.append(line)
    tr = r.get("trade")
    if tr:
        if tr["fixers"]:
            fx = tr["fixers"][0]
            detail = "、".join(f"{x['cat'].abbr} {_fmt(x['cat'], x['v'])}" for x in fx["lines"])
            out.append(f"\n✅ 能補你弱項的：{b.players[fx['key']].name}（{detail}）")
        if tr["wants"]:
            out.append("✅ 他會想要的：" + "、".join(b.players[x["key"]].name for x in tr["wants"][:2]))
        if tr["deal"]:
            d = tr["deal"]
            out.append(f"💡 試試看：{b.players[d['give']].name} 換 {b.players[d['get']].name}"
                       f"（你的戰力 {d['dp'] * 100:+.1f}%，對方接受機會約 {d['accept'] * 100:.0f}%）")
    return "\n".join(out)


def ai_prompt(b, r: dict) -> str:
    return ("把下面這份 Fantasy NBA 隊伍分析，寫成一段給聯盟朋友看的球探報告（繁體中文、台灣用語、輕鬆但有料，"
            "用條列，最後兩行用 ✅ 寫對我的交易價值）。不要編造資料裡沒有的數字。\n\n" + text(b, r))
