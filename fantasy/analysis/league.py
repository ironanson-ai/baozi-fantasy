"""全聯盟分析：各隊優劣勢、戰力（對全聯盟勝率）、運氣、整季與季後賽模擬。"""
from __future__ import annotations

import math

import numpy as np

from fantasy.config import MODEL, SEARCH
from fantasy.core.cats import cat_value, game_var
from fantasy.core.models import DOUBT_STATUS, OUT_STATUS, norm_name
from fantasy.core.projection import (TeamProj, cat_bases, cat_dist, project_matchup, project_team,
                         score_dist, summarize, week_dates, win_prob)


# ---------- 一般週（每人約 3.5 場） ----------
def typical_proj(ctx, spots, games: float = MODEL.typical_games, healthy: bool = False) -> TeamProj:
    """一般週的預估。healthy=True：假設傷兵（含 IL）全部健康回來。"""
    lg = ctx.league
    bases, pairs = cat_bases(lg.categories)
    items = []
    for s in spots:
        if s.on_il and not healthy:
            continue
        p, r = ctx.players.get(s.player_key), ctx.rates.get(s.player_key)
        if not p or not r:
            continue
        inj = ctx.injuries.get(norm_name(p.name))
        st = (p.status or "").upper()
        if healthy:
            a = 1.0
        elif st in OUT_STATUS or (inj and "out" in inj.status.lower()):
            ret = inj.return_date if inj else None
            a = 0.5 if ret and (ret - ctx.today).days <= 7 else 0.0
        elif st in DOUBT_STATUS:
            a = MODEL.typical_doubtful
        else:
            a = 1.0
        items.append((ctx.values.get(s.player_key, 0), s.player_key, r, a))
    items.sort(key=lambda x: -x[0])
    cap = len(lg.slots) + MODEL.bench_overflow
    proj = TeamProj()
    for _, k, r, a in items[:cap]:
        g = games * a
        for b in bases:
            v = r.get(b) or 0
            if v:
                proj.mean[b] = proj.mean.get(b, 0) + g * v
                proj.var[b] = proj.var.get(b, 0) + g * game_var(b, v) + games * a * (1 - a) * v * v
        for n, d in pairs:
            att, made = r.get(d) or 0, r.get(n) or 0
            if att > 0:
                pp = min(max(made / att, 0), 1)
                proj.binom[n] = proj.binom.get(n, 0) + g * att * pp * (1 - pp)
        proj.games[k] = g
    return proj


def strengths(b) -> dict:
    """現在陣容的各隊各類別預估、名次、z 值、可能放棄的類別。"""
    ctx = b.ctx
    cats = b.league.categories
    projs = {tk: typical_proj(ctx, spots) for tk, spots in b.rosters.items()}
    vals = {tk: {c.abbr: cat_dist(c, {}, p) for c in cats} for tk, p in projs.items()}
    return _rank_block(b, vals, projs)


def _rank_block(b, vals, projs=None) -> dict:
    cats = b.league.categories
    teams = list(vals)
    ranks, z = {t: {} for t in teams}, {t: {} for t in teams}
    for c in cats:
        xs = [(t, (vals[t][c.abbr] or (None,))[0]) for t in teams]
        xs = [(t, v) for t, v in xs if v is not None]
        xs.sort(key=lambda x: -x[1] if c.higher_better else x[1])
        for i, (t, _) in enumerate(xs):
            ranks[t][c.abbr] = i + 1
        arr = [v for _, v in xs]
        if len(arr) >= 2:
            mu = sum(arr) / len(arr)
            sd = math.sqrt(sum((v - mu) ** 2 for v in arr) / len(arr)) or 1
            for t, v in xs:
                z[t][c.abbr] = ((v - mu) / sd) * (1 if c.higher_better else -1)
    n = len(teams)
    profile = {}
    for t in teams:
        rk = ranks[t]
        strong = sorted(rk, key=lambda a: rk[a])[:3]
        weak = sorted(rk, key=lambda a: -rk[a])[:3]
        punts = [a for a in rk if rk[a] >= n - 1 and z[t].get(a, 0) <= -1.0]
        profile[t] = {"strong": strong, "weak": weak, "punts": punts}
    return {"vals": vals, "ranks": ranks, "z": z, "profile": profile, "projs": projs}


def allplay(b, st: dict) -> dict:
    """每隊對其他每一隊的勝率（一般週），算戰力排名。"""
    cats = b.league.categories
    vals = st["vals"]
    teams = list(vals)
    mat: dict[str, dict[str, dict]] = {t: {} for t in teams}
    for a in teams:
        for o in teams:
            if a == o:
                continue
            probs = [win_prob(c, vals[a][c.abbr], vals[o][c.abbr]) for c in cats]
            dist = score_dist(probs)
            pw = sum(p for (w, l), p in dist.items() if w > l)
            pt = sum(p for (w, l), p in dist.items() if w == l)
            mat[a][o] = {"p": pw, "tie": pt, "ew": sum(x[0] for x in probs), "el": sum(x[2] for x in probs),
                         "edge": [c.abbr for c, x in zip(cats, probs) if x[0] >= 0.6],
                         "behind": [c.abbr for c, x in zip(cats, probs) if x[2] >= 0.6]}
    power = {t: sum(v["p"] + 0.5 * v["tie"] for v in mat[t].values()) / max(1, len(mat[t])) for t in teams}
    return {"matrix": mat, "power": power}


def actual_season(b, scoreboards: dict[int, list]) -> dict:
    """本季實際數據：已結束各週的平均。"""
    cats = b.league.categories
    sums: dict[str, dict] = {}
    weeks: dict[str, int] = {}
    for w, ms in scoreboards.items():
        for m in ms:
            if m.status != "postevent":
                continue
            for tk, tot in m.totals.items():
                s = sums.setdefault(tk, {})
                for k, v in tot.items():
                    if isinstance(v, (int, float)):
                        s[k] = s.get(k, 0) + v
                weeks[tk] = weeks.get(tk, 0) + 1
    vals = {}
    for tk, s in sums.items():
        nw = max(1, weeks.get(tk, 1))
        avg = {k: v / nw for k, v in s.items()}
        vals[tk] = {c.abbr: ((cat_value(c, avg)), 0.0) if cat_value(c, avg) is not None else None for c in cats}
    return _rank_block(b, vals)


def week_allplay(cats, matchups) -> dict[str, dict]:
    """某一週每隊跟所有隊比（類別勝負與對戰勝負）。"""
    tot = {}
    for m in matchups:
        tot.update(m.totals)
    teams = list(tot)
    out = {}
    for a in teams:
        cw = cl = ct = mw = ml = mt = 0
        for o in teams:
            if a == o:
                continue
            w = l = 0
            for c in cats:
                va, vo = cat_value(c, tot[a]), cat_value(c, tot[o])
                if va is None or vo is None or abs(va - vo) < 1e-12:
                    ct += 1
                    continue
                if (va > vo) == c.higher_better:
                    w += 1
                else:
                    l += 1
            cw += w
            cl += l
            if w > l:
                mw += 1
            elif l > w:
                ml += 1
            else:
                mt += 1
        out[a] = {"cw": cw, "cl": cl, "ct": ct, "mw": mw, "ml": ml, "mt": mt,
                  "pct": (mw + 0.5 * mt) / max(1, mw + ml + mt)}
    return out


def luck(b, scoreboards: dict[int, list]) -> dict[str, dict]:
    cats = b.league.categories
    acc: dict[str, dict] = {}
    for w, ms in scoreboards.items():
        if not ms or any(m.status != "postevent" for m in ms):
            continue
        ap = week_allplay(cats, ms)
        for m in ms:
            a, o = m.team_keys
            for t in (a, o):
                won = _matchup_result(cats, m, t)
                x = acc.setdefault(t, {"w": 0, "l": 0, "t": 0, "ap": 0.0, "n": 0})
                x[won] += 1
                x["ap"] += ap[t]["pct"]
                x["n"] += 1
    out = {}
    for t, x in acc.items():
        actual = (x["w"] + 0.5 * x["t"]) / max(1, x["n"])
        exp = x["ap"] / max(1, x["n"])
        out[t] = {"record": f"{x['w']}-{x['l']}-{x['t']}", "actual": actual, "allplay": exp,
                  "luck": actual - exp}
    return out


def _matchup_result(cats, m, team) -> str:
    o = m.opponent(team)
    w = l = 0
    for c in cats:
        win = m.cat_winners.get(c.stat_id)
        if win is None:
            va, vo = cat_value(c, m.totals.get(team, {})), cat_value(c, m.totals.get(o, {}))
            if va is None or vo is None or abs(va - vo) < 1e-12:
                continue
            win = team if (va > vo) == c.higher_better else o
        if win == "tie":
            continue
        if win == team:
            w += 1
        else:
            l += 1
    return "w" if w > l else ("l" if l > w else "t")


def matchup_score(cats, m, team) -> tuple[int, int, int]:
    o = m.opponent(team)
    w = l = t = 0
    for c in cats:
        win = m.cat_winners.get(c.stat_id)
        if win is None:
            va, vo = cat_value(c, m.totals.get(team, {})), cat_value(c, m.totals.get(o, {}))
            if va is None or vo is None or abs(va - vo) < 1e-12:
                t += 1
                continue
            win = team if (va > vo) == c.higher_better else o
        if win == "tie":
            t += 1
        elif win == team:
            w += 1
        else:
            l += 1
    return w, l, t


# ---------- 整季 ----------
def week_probs(b, m) -> list[tuple[float, float, float]]:
    """一組對戰的各類別 (贏, 平, 輸)；本週用即時數據，未來週用真實賽程。"""
    ctx = b.ctx
    a, o = m.team_keys
    if m.week == b.league.current_week:
        mp = project_matchup(ctx, m, b.rosters, a)
        return [(r["pw"], r["pt"], r["pl"]) for r in mp.rows]
    dates = week_dates(b.league, m.week)
    pa = project_team(ctx, b.rosters.get(a, []), dates)
    po = project_team(ctx, b.rosters.get(o, []), dates)
    mp = summarize(b.league.categories, {}, {}, pa, po, a, o)
    return [(r["pw"], r["pt"], r["pl"]) for r in mp.rows]


def my_weeks(b, scoreboards: dict[int, list]) -> list[dict]:
    rows = []
    cats = b.league.categories
    for w in sorted(scoreboards):
        m = next((x for x in scoreboards[w] if b.me in x.team_keys), None)
        if not m:
            continue
        opp = m.opponent(b.me)
        row = {"week": w, "opp": opp, "status": m.status, "playoffs": m.is_playoffs}
        if m.status == "postevent":
            row["score"] = matchup_score(cats, m, b.me)
        else:
            if w == b.league.current_week:
                mp = project_matchup(b.ctx, m, b.rosters, b.me)
            else:
                dates = week_dates(b.league, w)
                pm = project_team(b.ctx, b.rosters.get(b.me, []), dates)
                po = project_team(b.ctx, b.rosters.get(opp, []), dates)
                mp = summarize(cats, {}, {}, pm, po, b.me, opp)
            row.update({"p_win": mp.p_win, "p_tie": mp.p_tie, "exp": (mp.exp_w, mp.exp_l),
                        "games": (sum(mp.my_proj.games.values()), sum(mp.opp_proj.games.values())),
                        "mp": mp})
        rows.append(row)
    return rows


def simulate_season(b, scoreboards: dict[int, list], standings: dict, n: int = SEARCH.season_sims, seed: int = 7) -> dict:
    lg = b.league
    cats = lg.categories
    teams = list(b.teams)
    idx = {t: i for i, t in enumerate(teams)}
    reg_end = (lg.playoff_start_week - 1) if lg.playoff_start_week else lg.end_week
    headone = lg.scoring_type == "headone"
    w0 = np.zeros(len(teams))
    l0 = np.zeros(len(teams))
    t0 = np.zeros(len(teams))
    for t, s in standings.items():
        if t in idx:
            w0[idx[t]], l0[idx[t]], t0[idx[t]] = s.get("w", 0), s.get("l", 0), s.get("t", 0)
    rng = np.random.default_rng(seed)
    W = np.tile(w0, (n, 1))
    L = np.tile(l0, (n, 1))
    T = np.tile(t0, (n, 1))
    weeks_used = []
    for w in range(lg.current_week, reg_end + 1):
        ms = scoreboards.get(w) or []
        if not ms:
            continue
        weeks_used.append(w)
        for m in ms:
            if m.status == "postevent":
                continue
            a, o = m.team_keys
            if a not in idx or o not in idx:
                continue
            probs = np.array(week_probs(b, m))  # cats x 3
            u = rng.random((n, len(cats)))
            win = u < probs[:, 0]
            tie = (u >= probs[:, 0]) & (u < probs[:, 0] + probs[:, 1])
            loss = ~(win | tie)
            ia, io = idx[a], idx[o]
            if headone:
                cw, cl = win.sum(1), loss.sum(1)
                W[:, ia] += cw > cl
                L[:, ia] += cl > cw
                T[:, ia] += cw == cl
                W[:, io] += cl > cw
                L[:, io] += cw > cl
                T[:, io] += cw == cl
            else:
                W[:, ia] += win.sum(1)
                L[:, ia] += loss.sum(1)
                T[:, ia] += tie.sum(1)
                W[:, io] += loss.sum(1)
                L[:, io] += win.sum(1)
                T[:, io] += tie.sum(1)
    games = W + L + T
    pct = (W + 0.5 * T) / np.maximum(games, 1) + rng.random(W.shape) * 1e-6
    order = np.argsort(-pct, axis=1)
    ranks = np.empty_like(order)
    rows = np.arange(n)[:, None]
    ranks[rows, order] = np.arange(len(teams))[None, :] + 1
    npo = lg.num_playoff_teams or max(2, len(teams) // 2)
    out = {}
    for t, i in idx.items():
        out[t] = {"playoff": float((ranks[:, i] <= npo).mean()), "first": float((ranks[:, i] == 1).mean()),
                  "rank": float(ranks[:, i].mean()), "w": float(W[:, i].mean()), "l": float(L[:, i].mean()),
                  "t": float(T[:, i].mean())}
    return {"teams": out, "weeks": weeks_used, "n_playoff": npo}


def playoff_games(b) -> dict:
    lg = b.league
    if not lg.playoff_start_week or b.schedule is None:
        return {}
    weeks = [w for w in range(lg.playoff_start_week, lg.end_week + 1) if w in lg.weeks]
    sched = b.schedule

    def cnt(team, w):
        s, e = lg.weeks[w]
        return sched.count(team, s, e)

    mine = []
    for s in b.rosters.get(b.me, []):
        p = b.players.get(s.player_key)
        if p:
            mine.append({"player": p, "games": [cnt(p.team, w) for w in weeks], "il": s.on_il})
    allk = [b.players[k] for k in b.rostered_keys() if k in b.players]
    avg = [sum(cnt(p.team, w) for p in allk) / max(1, len(allk)) for w in weeks]
    fa = []
    for k in b.fa_keys[:60]:
        p = b.players.get(k)
        if p and b.long_values.get(k, -9) > -2:
            fa.append({"player": p, "games": [cnt(p.team, w) for w in weeks], "value": b.long_values.get(k, 0)})
    fa.sort(key=lambda r: (-sum(r["games"]), -r["value"]))
    team_games = {t: [cnt(t, w) for w in weeks] for t in sched.by_team}
    return {"weeks": weeks, "mine": mine, "avg": avg, "fa": fa[:10], "nba": team_games}


def trade_matches(b, st_now: dict, top: int = 3) -> list[dict]:
    """找互補的隊伍：你強他弱、他強你弱，並挑一組價值相近、雙方都補到弱項的交易。"""
    z = st_now["z"]
    me = b.me
    cats = [c.abbr for c in b.league.categories]
    out = []
    for t in z:
        if t == me:
            continue
        give = [c for c in cats if z[me].get(c, 0) > 0.4 and z[t].get(c, 0) < -0.3]
        want = [c for c in cats if z[me].get(c, 0) < -0.3 and z[t].get(c, 0) > 0.4]
        if not give or not want:
            continue
        score = sum(z[me][c] - z[t][c] for c in give) + sum(z[t][c] - z[me][c] for c in want)
        theirs = [s.player_key for s in b.rosters.get(t, []) if not s.on_il and s.player_key in b.zcat]
        mine = [s.player_key for s in b.rosters.get(me, []) if not s.on_il and s.player_key in b.zcat]
        best = None
        for tp in theirs:
            gain = sum(b.zcat[tp].get(c, 0) for c in want) - sum(b.zcat[tp].get(c, 0) for c in give)
            for mk in mine:
                if abs(b.long_values.get(tp, 0) - b.long_values.get(mk, 0)) > 1.5:
                    continue
                give_v = sum(b.zcat[mk].get(c, 0) for c in give) - sum(b.zcat[mk].get(c, 0) for c in want)
                sc = gain + give_v
                if best is None or sc > best[0]:
                    best = (sc, mk, tp)
        out.append({"team": t, "give": give, "want": want, "score": score, "deal": best})
    out.sort(key=lambda x: -x["score"])
    return out[:top]
