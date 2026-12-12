"""球探報告：任選一隊，整理成一份能直接拿去談交易的分析。

內容：排名和戰績、上週和本週戰況、強項（和撐起的人）、弱項（和拖累的人）、
命中率低迷的球員、傷兵和「健康回來的話」戰力、他能補你的人、他會想要你的人、建議交易。
"""
from __future__ import annotations

from datetime import timedelta

from fantasy.analysis.league import matchup_score, typical_proj
from fantasy.analysis.versus import head_to_head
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


BIG = {"REB", "OREB", "DREB", "BLK", "DD", "FG%"}
GUARD = {"AST", "3PM", "ST", "FT%", "A/T", "3P%"}
SCORE = {"PTS", "3PM", "FTM", "FGM"}


def _healthy_ranks(b, st: dict, team: str) -> dict[str, int]:
    """傷兵全部回來的話，各類別在聯盟的名次。"""
    cats = b.league.categories
    proj = typical_proj(b.ctx, b.rosters.get(team, []), healthy=True)
    out = {}
    for c in cats:
        mine = cat_dist(c, {}, proj)
        if not mine:
            continue
        v = mine[0]
        others = [(st["vals"][t].get(c.abbr) or (None,))[0] for t in st["vals"] if t != team]
        others = [x for x in others if x is not None]
        better = sum(1 for x in others if (x > v if c.higher_better else x < v))
        out[c.abbr] = better + 1
    return out


def _player_cat_rank(b, pk: str, abbr: str) -> int | None:
    keys = [k for k in b.rostered_keys() if abbr in b.zcat.get(k, {})]
    if pk not in keys:
        return None
    keys.sort(key=lambda k: -b.zcat[k][abbr])
    return keys.index(pk) + 1


def _archetype(strong_abbrs: list[str], ranks: dict, n: int) -> str:
    st_ = set(strong_abbrs)
    score = {"長人禁區型": len(st_ & BIG), "後場控球型": len(st_ & GUARD), "得分火力型": len(st_ & SCORE)}
    best = max(score, key=score.get)
    if score[best] >= 2:
        return best
    avg = sum(ranks.values()) / max(1, len(ranks))
    if avg <= n * 0.4:
        return "全面型強隊"
    if avg >= n * 0.6:
        return "整體偏弱"
    return "均衡型"


def _cat_trend(b, past: dict, team: str) -> dict:
    """每週類別名次：整季平均 vs 最近三週，找出變強／變弱的類別。"""
    cats = b.league.categories
    hist = []
    for w in sorted(past):
        ms = past[w]
        if not ms or any(m.status != "postevent" for m in ms):
            continue
        tot = {}
        for m in ms:
            tot.update(m.totals)
        if team not in tot:
            continue
        rk = {}
        for c in cats:
            vals = {t: cat_value(c, x) for t, x in tot.items()}
            v = vals.get(team)
            if v is None:
                continue
            rk[c.abbr] = 1 + sum(1 for t, x in vals.items() if t != team and x is not None
                                 and (x > v if c.higher_better else x < v))
        hist.append(rk)
    if len(hist) < 4:
        return {"up": [], "down": [], "weeks": len(hist)}
    up, down = [], []
    for c in cats:
        a = [h[c.abbr] for h in hist if c.abbr in h]
        r = [h[c.abbr] for h in hist[-3:] if c.abbr in h]
        if len(a) < 4 or not r:
            continue
        d = sum(a) / len(a) - sum(r) / len(r)
        if d >= 2:
            up.append((c, d, sum(r) / len(r)))
        elif d <= -2:
            down.append((c, -d, sum(r) / len(r)))
    up.sort(key=lambda x: -x[1])
    down.sort(key=lambda x: -x[1])
    return {"up": up[:3], "down": down[:3], "weeks": len(hist)}


def _games(b, spots, start, end) -> int:
    if b.schedule is None or not start or not end or end < start:
        return 0
    n = 0
    for s in spots:
        if s.on_il:
            continue
        p = b.players.get(s.player_key)
        if p:
            n += len(b.schedule.team_games(p.team, start, end))
    return n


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
        for fx in fixers:
            best_a = max(my_weak, key=lambda a: b.zcat.get(fx["key"], {}).get(a, -9)) if my_weak else None
            fx["best_cat"] = cat_of[best_a] if best_a else None
            fx["best_rank"] = _player_cat_rank(b, fx["key"], best_a) if best_a else None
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

    healthy_ranks = _healthy_ranks(b, st, team) if injured else {}

    # 陣容總覽
    rostered = sorted(b.rostered_keys(), key=lambda k: -b.long_values.get(k, -99))
    vrank = {k: i + 1 for i, k in enumerate(rostered)}
    form = an.form()
    roster_rows = []
    order_in_team = sorted(roster, key=lambda s_: -b.long_values.get(s_.player_key, -99))
    for i, s_ in enumerate(order_in_team):
        pk = s_.player_key
        p = b.players[pk]
        out_ = s_.on_il or (p.status or "").upper() in OUT_STATUS
        role = "傷兵" if out_ else ("主力" if i < 3 else ("輪替" if i < 8 else "板凳"))
        zc = b.zcat.get(pk, {})
        top = sorted(zc, key=lambda a: -zc[a])[:2]
        roster_rows.append({"key": pk, "role": role, "vrank": vrank.get(pk), "value": b.long_values.get(pk, 0),
                            "top": [(cat_of[a], _per_game(cat_of[a], b.season.get(pk) or b.rates.get(pk))) for a in top if zc[a] > 0.3],
                            "form": form.get(pk)})

    # 賽程：本週剩下、下週，跟聯盟平均比
    lg = b.league
    ws, we = an.week_window()
    nxt = lg.weeks.get(lg.current_week + 1)
    sched = None
    if b.schedule is not None:
        now_g = {t: _games(b, sp, b.today, we) for t, sp in b.rosters.items()}
        nxt_g = {t: _games(b, sp, nxt[0], nxt[1]) for t, sp in b.rosters.items()} if nxt else {}
        sched = {"now": now_g.get(team, 0), "now_avg": sum(now_g.values()) / max(1, len(now_g)),
                 "next": nxt_g.get(team) if nxt_g else None,
                 "next_avg": (sum(nxt_g.values()) / max(1, len(nxt_g))) if nxt_g else None,
                 "next_week": lg.current_week + 1 if nxt else None,
                 "next_rank": (1 + sum(1 for x in nxt_g.values() if x > nxt_g.get(team, 0))) if nxt_g else None}

    # 最近 14 天的換人
    moves = []
    cutoff = b.now - timedelta(days=14)
    for tx in an.transactions():
        if tx.timestamp < cutoff:
            continue
        for mv in tx.moves:
            if mv.to_team == team and mv.action in ("add", "trade"):
                moves.append({"ts": tx.timestamp, "action": "add" if mv.action == "add" else "trade_in", "key": mv.player_key,
                              "name": mv.player_name})
            elif mv.from_team == team and mv.action in ("drop", "trade"):
                moves.append({"ts": tx.timestamp, "action": "drop" if mv.action == "drop" else "trade_out", "key": mv.player_key,
                              "name": mv.player_name})
    moves.sort(key=lambda x: x["ts"], reverse=True)

    # 跟我對上
    vs_me = None
    if team != b.me:
        res = an.versus(b.me, team, "typical")
        mp = res[0] if res else None
        if mp:
            edge = [r["cat"] for r in mp.rows if r["pw"] >= 0.65]
            behind = [r["cat"] for r in mp.rows if r["pw"] <= 0.35]
            swing = sorted([r for r in mp.rows if 0.35 < r["pw"] < 0.65], key=lambda r: abs(r["pw"] - 0.5))
            vs_me = {"p_win": mp.p_win, "p_tie": mp.p_tie, "exp": (mp.exp_w, mp.exp_l), "edge": edge, "behind": behind,
                     "swing": [r["cat"] for r in swing[:3]],
                     "h2h": head_to_head(b, b.me, team, an.past_scoreboards())}

    trend = _cat_trend(b, past, team)
    proj_fga = {t: (pj.mean.get("FGA") or 0) for t, pj in (st.get("projs") or {}).items()}
    fga_rank = None
    if team in proj_fga and proj_fga[team]:
        fga_rank = 1 + sum(1 for t, v in proj_fga.items() if t != team and v > proj_fga[team])

    mgr = next((m for m in an.managers() if m["team"] == team), None)
    rec = sd.get(team, {})
    return {"team": team, "n": n, "standing": rec.get("rank"), "record": (rec.get("w"), rec.get("l"), rec.get("t")),
            "power": power.get(team), "power_rank": order.index(team) + 1 if team in order else None,
            "last": last, "last_week": last_w, "cur": cur, "strong": strong_rows, "weak": weak_rows,
            "cold": cold, "hot": hot, "team_fg": team_fg, "injured": injured[:4], "healthy_power": hp,
            "healthy_rank": healthy_rank, "healthy_ranks": healthy_ranks, "trade": trade, "manager": mgr,
            "roster": roster_rows, "sched": sched, "moves": moves, "vs_me": vs_me, "trend": trend, "fga_rank": fga_rank,
            "archetype": _archetype([x["cat"].abbr for x in strong_rows], ranks, n), "ranks": ranks}


def _fmt(c, v) -> str:
    if v is None:
        return "–"
    if c.kind == "pct":
        return f"{v:.3f}".lstrip("0")
    if c.kind == "ratio":
        return f"{v:.2f}"
    return f"{v:.1f}"


def _last(name: str) -> str:
    return name.split()[-1] if name else "?"


def _result_phrase(x: dict, opp: str, this_week: bool) -> str:
    w, l = x["w"], x["l"]
    d = w - l
    sc = f"{w}-{l}" + (f"-{x['t']}" if x["t"] else "")
    if this_week:
        st_ = "領先" if d > 0 else ("落後" if d < 0 else "打平")
        return f"這週對 {opp} 以 {sc} {st_}"
    if d <= -6:
        return f"上週 {sc} 慘敗給 {opp}"
    if d >= 6:
        return f"上週 {sc} 大勝 {opp}"
    if d < 0:
        return f"上週 {sc} 輸給 {opp}"
    if d > 0:
        return f"上週 {sc} 贏 {opp}"
    return f"上週和 {opp} {sc} 打平"


def insights(b, r: dict) -> list[dict]:
    """把數據寫成幾句球探總評：[{icon, tone, title, text}]。icon 是 Material Symbols 的名字。"""
    out = []
    n = r["n"]
    w, l, t = r["record"]
    # 1. 現況
    parts = [f"第 {r['standing'] or '?'} 名（{int(w or 0)}-{int(l or 0)}-{int(t or 0)}）"]
    if r["power_rank"]:
        parts.append(f"戰力第 {r['power_rank']} 名")
    form = []
    if r["last"]:
        form.append(_result_phrase(r["last"], b.team_name(r["last"]["opp"]), False))
    if r["cur"]:
        form.append(_result_phrase(r["cur"], b.team_name(r["cur"]["opp"]), True))
    txt = "，".join(parts) + "。" + ("，".join(form) + "。" if form else "")
    if r["standing"] and r["power_rank"]:
        gap = r["standing"] - r["power_rank"]
        if gap >= 3:
            txt += "陣容其實比戰績強，接下來可能往上爬。"
        elif gap <= -3:
            txt += "戰績比陣容實力好，可能會往下掉。"
    out.append({"icon": "leaderboard", "tone": "info", "title": "現況", "text": txt})

    # 2. 定位
    if r["strong"]:
        cats = "、".join(f"{x['cat'].abbr} 第 {x['rank']}" for x in r["strong"])
        names = list(dict.fromkeys(_last(b.players[p["key"]].name) for x in r["strong"] for p in x["players"]))[:4]
        lead = {"整體偏弱": f"整體偏弱，拿得出手的只有 {cats}", "全面型強隊": f"全面型強隊，最強的是 {cats}"}.get(
            r["archetype"], f"{r['archetype']}，強項是 {cats}")
        out.append({"icon": "shield", "tone": "good", "title": "定位",
                    "text": lead + (f"，主要靠 {'、'.join(names)} 撐起來。" if names else "。")})

    # 3. 弱點與原因
    if r["weak"]:
        cats = "、".join(f"{x['cat'].abbr} 第 {x['rank']}" for x in r["weak"])
        cause = []
        weak_abbr = {x["cat"].abbr for x in r["weak"]}
        if r["cold"]:
            cs = "、".join(f"{_last(x['player'].name)} 平常 {x['fg_b']:.3f} 近期 {x['fg_r']:.3f}".replace("0.", ".")
                          for x in r["cold"][:2])
            cause.append(f"FG% 冷掉的有 {cs}")
        if "FG%" in weak_abbr and r.get("fga_rank") and r["fga_rank"] <= max(3, n // 3):
            cause.append("全隊出手數多但準度差，有點亂槍打鳥")
        for x in r["weak"]:
            if x["cat"].kind in ("pct", "ratio") and x["players"] and x["cat"].abbr != "FG%":
                ps = "、".join(f"{_last(b.players[p['key']].name)} {_fmt(x['cat'], p['season'])}" for p in x["players"][:2]
                               if p.get("season") is not None)
                if ps:
                    cause.append(f"{x['cat'].abbr} 被 {ps} 拖累")
        out.append({"icon": "warning", "tone": "bad", "title": "弱點",
                    "text": f"弱項是 {cats}。" + ("；".join(cause[:2]) + "。" if cause else "")})

    # 4. 傷兵展望
    if r["injured"]:
        names = "、".join(_last(b.players[x["key"]].name) + (f"（本季 {int(x['gp'])} 場）" if x.get("gp") else "")
                          for x in r["injured"][:3])
        txt = f"希望在傷兵：{names}。"
        if r["healthy_rank"] and r["power_rank"]:
            if r["healthy_rank"] < r["power_rank"]:
                txt += f"全部健康回來的話，戰力能從第 {r['power_rank']} 爬到第 {r['healthy_rank']} 名"
            else:
                txt += f"就算全部回來，戰力也只在第 {r['healthy_rank']} 名左右"
            still = [x["cat"].abbr for x in r["weak"] if r["healthy_ranks"].get(x["cat"].abbr, 0) > n - max(2, n // 3)]
            fixed = [x["cat"].abbr for x in r["weak"] if x["cat"].abbr not in still]
            if still:
                txt += f"，但 {'、'.join(still)} 的弱點還是補不起來。"
            elif fixed:
                txt += f"，連 {'、'.join(fixed)} 都會補起來。"
            else:
                txt += "。"
        out.append({"icon": "healing", "tone": "warn", "title": "傷兵展望", "text": txt})

    # 5. 交易切入點
    tr = r.get("trade")
    if tr and (tr["fixers"] or tr["wants"]):
        txt = ""
        if tr["fixers"]:
            fx = tr["fixers"][0]
            line = "、".join(f"{x['cat'].abbr} {_fmt(x['cat'], x['v'])}" for x in fx["lines"])
            rank_txt = ""
            if fx.get("best_rank") and fx.get("best_cat"):
                rank_txt = f"，{fx['best_cat'].abbr} 在全聯盟已簽球員排第 {fx['best_rank']}"
            txt += f"{b.players[fx['key']].name} 最能補你的 {'、'.join(c.abbr for c in tr['my_weak'])}（{line}{rank_txt}）。"
        if tr["wants"]:
            names = "、".join(b.players[x["key"]].name for x in tr["wants"][:2])
            txt += f"他缺的是 {'、'.join(c.abbr for c in tr['their_weak'])}，你的 {names} 是他會想要的籌碼。"
        out.append({"icon": "swap_horiz", "tone": "accent", "title": "交易切入點", "text": txt})

    # 6. 跟你對上
    vm = r.get("vs_me")
    if vm:
        txt = f"一般週跟你對打，你的勝率 {vm['p_win'] * 100:.0f}%（預估 {vm['exp'][0]:.1f} : {vm['exp'][1]:.1f}）。"
        if vm["edge"]:
            txt += f"你穩拿 {'、'.join(c.abbr for c in vm['edge'][:4])}"
        if vm["behind"]:
            txt += ("，" if vm["edge"] else "") + f"他穩拿 {'、'.join(c.abbr for c in vm['behind'][:4])}"
        if vm["swing"]:
            txt += f"；勝負看 {'、'.join(c.abbr for c in vm['swing'])}"
        txt += "。"
        if vm["h2h"]:
            ww = sum(1 for x in vm["h2h"] if x["score"][0] > x["score"][1])
            ll = sum(1 for x in vm["h2h"] if x["score"][0] < x["score"][1])
            txt += f"本季交手你 {ww} 勝 {ll} 敗。"
        out.append({"icon": "sports_kabaddi", "tone": "info", "title": "如果跟你對上", "text": txt})

    # 7. 動態與趨勢
    bits = []
    mg = r.get("manager")
    if mg:
        bits.append(f"經理屬於「{mg['style']}」，14 天簽了 {mg['adds14']} 人")
    adds = [m for m in r["moves"] if m["action"] in ("add", "trade_in")][:2]
    if adds:
        bits.append("最近補進 " + "、".join(_last(m["name"]) for m in adds))
    tdn = r.get("trend") or {}
    if tdn.get("up"):
        bits.append("最近三週變強：" + "、".join(c.abbr for c, _, _ in tdn["up"]))
    if tdn.get("down"):
        bits.append("變弱：" + "、".join(c.abbr for c, _, _ in tdn["down"]))
    sc = r.get("sched")
    if sc and sc.get("next") is not None and sc.get("next_avg"):
        d = sc["next"] - sc["next_avg"]
        if abs(d) >= 2:
            bits.append(f"下週賽程{'多' if d > 0 else '少'}（{sc['next']} 場，聯盟平均 {sc['next_avg']:.0f}）")
    if bits:
        out.append({"icon": "insights", "tone": "", "title": "動態", "text": "；".join(bits) + "。"})
    return out


def text(b, r: dict) -> str:
    """純文字版球探報告（LINE 分享用），寫法像人寫的球探筆記。"""
    head = f"{b.team_name(r['team'])}｜{r['archetype']}"
    lines = [head]
    mark = {"現況": "📍", "定位": "💪", "弱點": "⚠️", "傷兵展望": "🩹", "交易切入點": "✅", "如果跟你對上": "⚔️", "動態": "📈"}
    for x in insights(b, r):
        lines.append(f"\n{mark.get(x['title'], '💪')} {x['title']}：{x['text']}")
    tr = r.get("trade")
    if tr and tr.get("deal"):
        d = tr["deal"]
        lines.append(f"\n💡 試試看：{b.players[d['give']].name} 換 {b.players[d['get']].name}"
                     f"（你的戰力 {d['dp'] * 100:+.1f}%，對方接受機會約 {d['accept'] * 100:.0f}%）")
    return "\n".join(lines)


def ai_prompt(b, r: dict) -> str:
    return ("把下面這份 Fantasy NBA 隊伍分析，寫成一段給聯盟朋友看的球探報告（繁體中文、台灣用語、輕鬆但有料，"
            "用條列，最後兩行用 ✅ 寫對我的交易價值）。不要編造資料裡沒有的數字。\n\n" + text(b, r))
