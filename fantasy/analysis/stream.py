"""串流規劃：這週剩下的日子，先簽誰、打完幾場再換誰，讓上場場次和類別勝率最大。"""
from __future__ import annotations

from datetime import timedelta

from fantasy.analysis.recommend import _drop_candidates, _score, adds_left, start_date
from fantasy.core.projection import pending, project_matchup, project_team, week_dates


def _games(b, key: str, frm, end) -> list:
    p = b.players.get(key)
    if not p or b.schedule is None:
        return []
    return [g.date for g in b.schedule.team_games(p.team, frm, end) if pending(b.ctx, g)]


def plan(b, add_today: bool = True, pool: int = 30, pair_pool: int = 8) -> dict | None:
    m = b.my_matchup
    if not m or b.ctx is None:
        return None
    left = adds_left(b)
    if left == 0:
        return {"steps": [], "gain": 0.0, "reason": "本週簽人次數用完了"}
    n = len(b.league.categories)
    dates = [d for d in week_dates(b.league, m.week) if d >= b.today]
    if not dates:
        return None
    end = dates[-1]
    opp = m.opponent(b.me)
    opp_proj = project_team(b.ctx, b.rosters.get(opp, []), dates)
    base = project_matchup(b.ctx, m, b.rosters, b.me, opp_proj=opp_proj)
    s0 = _score(base, n)
    drops = _drop_candidates(b, 1)
    if not drops:
        return None
    drop = drops[0].player_key

    def run(add):
        mp = project_matchup(b.ctx, m, b.rosters, b.me, add=add, drop={drop}, opp_proj=opp_proj)
        return _score(mp, n) - s0, mp

    singles = []
    for c in [k for k in b.fa_keys if k in b.rates][:pool]:
        frm = start_date(b, c, add_today)
        gl = _games(b, c, frm, end)
        if not gl:
            continue
        gain, mp = run([(c, frm, None)])
        singles.append({"gain": gain, "key": c, "from": frm, "games": gl, "mp": mp})
    if not singles:
        return {"steps": [], "gain": 0.0, "reason": "剩下的日子沒有自由球員有比賽"}
    singles.sort(key=lambda x: -x["gain"])
    best = {"gain": singles[0]["gain"], "mp": singles[0]["mp"],
            "steps": [{"add": singles[0]["key"], "from": singles[0]["from"], "until": end,
                       "games": len(singles[0]["games"]), "drop": drop}]}
    if left is None or left >= 2:
        top = singles[:pair_pool]
        for a in top:
            for k in range(1, len(a["games"])):
                until = a["games"][k - 1]
                nxt = until + timedelta(days=1)
                for c in top:
                    if c["key"] == a["key"]:
                        continue
                    frm2 = max(nxt, start_date(b, c["key"], add_today))
                    gl2 = _games(b, c["key"], frm2, end)
                    if not gl2:
                        continue
                    gain, mp = run([(a["key"], a["from"], until), (c["key"], frm2, None)])
                    if gain > best["gain"] + 0.03:
                        best = {"gain": gain, "mp": mp, "steps": [
                            {"add": a["key"], "from": a["from"], "until": until, "games": k, "drop": drop},
                            {"add": c["key"], "from": frm2, "until": end, "games": len(gl2), "drop": a["key"]}]}
    best["dwin"] = best["mp"].p_win - base.p_win
    best["base"] = base
    best["singles"] = singles[:5]
    return best
