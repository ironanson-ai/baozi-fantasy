"""自由球員推薦：試算「簽 A、丟 B」對本週勝率的影響，再參考長期價值。"""
from __future__ import annotations

from datetime import timedelta

from fantasy.config import SEARCH
from fantasy.core.projection import MatchupProj, project_matchup, project_team, week_dates


def _drop_candidates(b, n: int):
    spots = [s for s in b.rosters.get(b.me, []) if not s.on_il]
    spots = [s for s in spots if not b.players.get(s.player_key) or not b.players[s.player_key].undroppable]
    return sorted(spots, key=lambda s: b.long_values.get(s.player_key, -50) * 0.6
                  + b.values.get(s.player_key, -50) * 0.4)[:n]


def _score(mp: MatchupProj, n: int) -> float:
    return mp.exp_w + 0.5 * (n - mp.exp_w - mp.exp_l)


def adds_left(b) -> int | None:
    t = b.teams.get(b.me)
    if b.league.max_weekly_adds is None or not t or t.adds_this_week is None:
        return None
    return max(0, b.league.max_weekly_adds - t.adds_this_week)


def start_date(b, key: str, add_today: bool):
    frm = b.today if add_today else b.today + timedelta(days=1)
    own = b.fa_own.get(key)
    if own and own.type == "waivers":
        wd = own.waiver_date or (b.today + timedelta(days=b.league.waiver_days))
        frm = max(frm, wd)
    return frm


def simulate_swap(b, add_key: str | None, drop_key: str | None, add_today: bool = True,
                  base: MatchupProj | None = None):
    m = b.my_matchup
    opp = m.opponent(b.me)
    dates = [d for d in week_dates(b.league, m.week) if d >= b.today]
    opp_proj = base.opp_proj if base else project_team(b.ctx, b.rosters.get(opp, []), dates)
    base = base or project_matchup(b.ctx, m, b.rosters, b.me, opp_proj=opp_proj)
    add = [(add_key, start_date(b, add_key, add_today))] if add_key else None
    drop = {drop_key} if drop_key else None
    new = project_matchup(b.ctx, m, b.rosters, b.me, add=add, drop=drop, opp_proj=opp_proj)
    return base, new


def recommend(b, add_today: bool = True, n_drop: int = SEARCH.drop_candidates,
              max_cands: int = SEARCH.fa_candidates):
    m = b.my_matchup
    if not m or b.ctx is None:
        return None, []
    n = len(b.league.categories)
    opp = m.opponent(b.me)
    dates = [d for d in week_dates(b.league, m.week) if d >= b.today]
    opp_proj = project_team(b.ctx, b.rosters.get(opp, []), dates)
    base = project_matchup(b.ctx, m, b.rosters, b.me, opp_proj=opp_proj)
    s0 = _score(base, n)
    drops = _drop_candidates(b, n_drop)
    cands = [k for k in b.fa_keys if k in b.rates][:max_cands]
    rows = []
    for fa in cands:
        frm = start_date(b, fa, add_today)
        best = None
        for d in drops:
            mp = project_matchup(b.ctx, m, b.rosters, b.me, add=[(fa, frm)], drop={d.player_key},
                                 opp_proj=opp_proj)
            de = _score(mp, n) - s0
            lt = b.long_values.get(fa, 0) - b.long_values.get(d.player_key, 0)
            key = de + 0.03 * lt
            if best is None or key > best[0]:
                best = (key, d.player_key, mp, de, lt)
        if not best:
            continue
        _, dk, mp, de, lt = best
        changes = []
        for r0, r1 in zip(base.rows, mp.rows):
            delta = r1["pw"] - r0["pw"]
            if abs(delta) >= 0.03:
                changes.append((r0["cat"].abbr, r0["pw"], r1["pw"], delta))
        changes.sort(key=lambda x: -abs(x[3]))
        own = b.fa_own.get(fa)
        rows.append({
            "add": fa, "drop": dk, "from": frm, "delta": de, "dwin": mp.p_win - base.p_win,
            "long": lt, "games_add": mp.my_proj.games.get(fa, 0.0),
            "games_drop": base.my_proj.games.get(dk, 0.0), "changes": changes,
            "waiver": bool(own and own.type == "waivers"), "proj": mp,
        })
    rows.sort(key=lambda r: -(r["delta"] + 0.03 * r["long"]))
    return base, rows


def long_term(b, top: int = 10):
    """不管這週，長期來說比你名單最弱的人好的自由球員。"""
    drops = _drop_candidates(b, 1)
    if not drops:
        return []
    worst = drops[0].player_key
    wv = b.long_values.get(worst, 0)
    rows = []
    for k in b.fa_keys:
        v = b.long_values.get(k)
        if v is None:
            continue
        if v > wv + 0.3:
            rows.append({"add": k, "drop": worst, "gain": v - wv, "value": v, "recent": b.values.get(k, 0)})
    rows.sort(key=lambda r: -r["gain"])
    return rows[:top]
