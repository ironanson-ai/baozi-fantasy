"""本週預估：剩餘賽程 × 先發位置 × 出賽機率 -> 各類別勝率與比分機率。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from fantasy.config import MODEL
from fantasy.core.cats import Category, cat_value, game_var, phi
from fantasy.core.models import (DOUBT_STATUS, OUT_STATUS, Injury, League, Matchup, Player, RosterSpot,
                     norm_name)


@dataclass
class Ctx:
    league: League
    schedule: object
    rates: dict[str, dict]
    values: dict[str, float]
    players: dict[str, Player]
    injuries: dict[str, Injury]
    now: datetime
    today: date
    lineup_mode: str = "daily"


@dataclass
class TeamProj:
    mean: dict = field(default_factory=dict)
    var: dict = field(default_factory=dict)
    binom: dict = field(default_factory=dict)
    games: dict = field(default_factory=dict)  # 球員 -> 預估計分場次
    raw_games: dict = field(default_factory=dict)  # 球員 -> 有比賽的場次
    days: list = field(default_factory=list)  # [{date, with_game, counted}]


def can_play(slot: str, positions) -> bool:
    if slot in positions or slot == "Util":
        return True
    if slot == "G":
        return bool({"PG", "SG"} & set(positions))
    if slot == "F":
        return bool({"SF", "PF"} & set(positions))
    return False


def assign_day(cands: list[tuple[str, float, list[str]]], slots: list[str]) -> dict[str, str]:
    """把當天有比賽的人排進先發：價值高的優先，必要時挪動已排的人（最佳解）。"""
    order = sorted(cands, key=lambda c: -c[1])
    elig = {k: [i for i, s in enumerate(slots) if can_play(s, pos)] for k, _, pos in order}
    owner: list[str | None] = [None] * len(slots)

    def try_assign(k, seen):
        for i in elig[k]:
            if i in seen:
                continue
            seen.add(i)
            if owner[i] is None or try_assign(owner[i], seen):
                owner[i] = k
                return True
        return False

    for k, _, _ in order:
        try_assign(k, set())
    return {k: slots[i] for i, k in enumerate(owner) if k}


def week_dates(league: League, week: int) -> list[date]:
    if week not in league.weeks:
        return []
    s, e = league.weeks[week]
    return [s + timedelta(days=i) for i in range((e - s).days + 1)]


def pending(ctx: Ctx, g) -> bool:
    if g.date > ctx.today:
        return True
    if g.date < ctx.today:
        return False
    if g.status != "pre":
        return False
    return g.start_utc is None or g.start_utc > ctx.now


def availability(ctx: Ctx, p: Player, d: date, idx: int) -> float:
    inj = ctx.injuries.get(norm_name(p.name))
    st = (p.status or "").upper()
    inj_out = bool(inj and "out" in inj.status.lower())
    inj_dtd = bool(inj and "day" in inj.status.lower())
    if st in OUT_STATUS or inj_out:
        if inj and inj.return_date and d >= inj.return_date:
            a = MODEL.return_rust
        else:
            return 0.0
    elif st in DOUBT_STATUS or inj_dtd:
        a = MODEL.gtd_next_game if idx == 0 else MODEL.gtd_later_games
    else:
        a = 1.0
    if ctx.schedule.is_b2b_second(p.team, d):
        a *= MODEL.back_to_back
    return a


def _add(proj: TeamProj, r: dict, a: float, bases: list[str], pct_pairs: list[tuple[str, str]]):
    for b in bases:
        v = r.get(b)
        if not v:
            continue
        proj.mean[b] = proj.mean.get(b, 0.0) + a * v
        proj.var[b] = proj.var.get(b, 0.0) + a * game_var(b, v) + a * (1 - a) * v * v
    for n, d in pct_pairs:
        att, made = r.get(d) or 0, r.get(n) or 0
        if att > 0:
            p = min(max(made / att, 0.0), 1.0)
            proj.binom[n] = proj.binom.get(n, 0.0) + a * att * p * (1 - p)


def cat_bases(cats: list[Category]) -> tuple[list[str], list[tuple[str, str]]]:
    bases, pairs = [], []
    for c in cats:
        for b in (c.base, c.num, c.den):
            if b and b not in bases:
                bases.append(b)
        if c.kind == "pct":
            pairs.append((c.num, c.den))
    return bases, pairs


def project_team(ctx: Ctx, spots: list[RosterSpot], dates: list[date],
                 add: list[tuple] | None = None, drop: set[str] | None = None,
                 only_pending: bool = True) -> TeamProj:
    """預估一隊在 dates 這幾天的產出。

    add=[(球員, 從哪天開始, 打到哪天=None)]；drop=今天起移除的球員。
    """
    lg = ctx.league
    bases, pairs = cat_bases(lg.categories)
    drop = drop or set()
    members: list[tuple] = []  # key, from_date, until_date, starting(週制)
    for s in spots:
        if s.on_il or s.player_key in drop:
            continue
        members.append((s.player_key, None, None, s.starting))
    for a in add or []:
        k, frm = a[0], a[1]
        until = a[2] if len(a) > 2 else None
        members.append((k, frm, until, False))
    proj = TeamProj()
    idx: dict[str, int] = {}
    for d in dates:
        cands, info = [], {}
        with_game = 0
        for k, frm, until, starting in members:
            p = ctx.players.get(k)
            r = ctx.rates.get(k)
            if not p or not r:
                continue
            g = ctx.schedule.game_on(p.team, d)
            if not g or (only_pending and not pending(ctx, g)):
                continue
            if (frm and d < frm) or (until and d > until):
                continue
            i = idx.get(k, 0)
            idx[k] = i + 1
            a = availability(ctx, p, d, i)
            proj.raw_games[k] = proj.raw_games.get(k, 0) + 1
            if a <= 0:
                continue
            with_game += 1
            info[k] = (r, a)
            if ctx.lineup_mode == "weekly":
                if starting:
                    cands.append((k, 0, []))
            else:
                cands.append((k, ctx.values.get(k, 0.0) * a + a, p.positions))
        if ctx.lineup_mode == "weekly":
            counted = [c[0] for c in cands]
        else:
            counted = list(assign_day(cands, lg.slots))
        for k in counted:
            r, a = info[k]
            _add(proj, r, a, bases, pairs)
            proj.games[k] = proj.games.get(k, 0.0) + a
        proj.days.append({"date": d, "with_game": with_game, "counted": len(counted)})
    return proj


def cat_dist(cat: Category, cur: dict, proj: TeamProj) -> tuple[float, float] | None:
    cur = cur or {}
    if cat.kind == "count":
        base = cur.get(cat.base)
        if base is None:
            base = (cur.get("_raw") or {}).get(cat.stat_id) or 0.0
        return base + proj.mean.get(cat.base, 0.0), proj.var.get(cat.base, 0.0)
    cn, cd = cur.get(cat.num), cur.get(cat.den)
    if cn is None or cd is None:
        raw = (cur.get("_raw") or {}).get(cat.stat_id)
        if raw is not None and not proj.mean.get(cat.den):
            return raw, 0.0
        cn, cd = cn or 0.0, cd or 0.0
    n = cn + proj.mean.get(cat.num, 0.0)
    d = cd + proj.mean.get(cat.den, 0.0)
    if cat.kind == "pct":
        if d <= 0:
            return None
        return n / d, proj.binom.get(cat.num, 0.0) * MODEL.pct_variance_factor / (d * d)
    dd = max(d, 0.5)
    r = n / dd
    v = (proj.var.get(cat.num, 0.0) + r * r * proj.var.get(cat.den, 0.0)) / (dd * dd)
    return r, v


def win_prob(cat: Category, a, b) -> tuple[float, float, float]:
    """(贏, 平, 輸) 的機率。"""
    if a is None and b is None:
        return 0.0, 1.0, 0.0
    if a is None:
        return 0.0, 0.0, 1.0
    if b is None:
        return 1.0, 0.0, 0.0
    d = a[0] - b[0] if cat.higher_better else b[0] - a[0]
    sd = math.sqrt(max(a[1] + b[1], 0.0))
    if sd < 1e-6:
        if abs(d) < 1e-9:
            return 0.0, 1.0, 0.0
        return (1.0, 0.0, 0.0) if d > 0 else (0.0, 0.0, 1.0)
    if cat.kind == "count":
        pw = 1 - phi((0.5 - d) / sd)
        pl = phi((-0.5 - d) / sd)
        return pw, max(0.0, 1 - pw - pl), pl
    pw = phi(d / sd)
    return pw, 0.0, 1 - pw


def score_dist(probs: list[tuple[float, float, float]]) -> dict[tuple[int, int], float]:
    dist = {(0, 0): 1.0}
    for pw, pt, pl in probs:
        nd: dict[tuple[int, int], float] = {}
        for (w, l), p in dist.items():
            if pw:
                nd[(w + 1, l)] = nd.get((w + 1, l), 0) + p * pw
            if pl:
                nd[(w, l + 1)] = nd.get((w, l + 1), 0) + p * pl
            if pt:
                nd[(w, l)] = nd.get((w, l), 0) + p * pt
        dist = nd
    return dist


@dataclass
class MatchupProj:
    me: str
    opp: str
    rows: list[dict]
    dist: dict
    p_win: float
    p_tie: float
    p_loss: float
    exp_w: float
    exp_l: float
    cur_score: tuple[int, int, int]
    proj_score: tuple[int, int, int]
    my_proj: TeamProj
    opp_proj: TeamProj


def summarize(cats: list[Category], cur_me: dict, cur_opp: dict, pm: TeamProj, po: TeamProj,
              me: str, opp: str) -> MatchupProj:
    rows, probs = [], []
    cw = cl = ct = 0
    fw = fl = ft = 0
    for c in cats:
        a_cur, b_cur = cat_value(c, cur_me or {}), cat_value(c, cur_opp or {})
        da, db = cat_dist(c, cur_me, pm), cat_dist(c, cur_opp, po)
        pw, pt, pl = win_prob(c, da, db)
        probs.append((pw, pt, pl))
        if a_cur is not None and b_cur is not None:
            if abs(a_cur - b_cur) < 1e-9:
                ct += 1
            elif (a_cur > b_cur) == c.higher_better:
                cw += 1
            else:
                cl += 1
        if pw >= max(pt, pl):
            fw += 1
        elif pl >= max(pt, pw):
            fl += 1
        else:
            ft += 1
        rows.append({"cat": c, "cur_me": a_cur, "cur_opp": b_cur,
                     "proj_me": da[0] if da else None, "proj_opp": db[0] if db else None,
                     "pw": pw, "pt": pt, "pl": pl})
    dist = score_dist(probs)
    p_win = sum(p for (w, l), p in dist.items() if w > l)
    p_tie = sum(p for (w, l), p in dist.items() if w == l)
    return MatchupProj(me, opp, rows, dist, p_win, p_tie, 1 - p_win - p_tie,
                       sum(r["pw"] for r in rows), sum(r["pl"] for r in rows),
                       (cw, cl, ct), (fw, fl, ft), pm, po)


def project_matchup(ctx: Ctx, m: Matchup, rosters: dict[str, list[RosterSpot]], me: str,
                    add: list | None = None, drop: set | None = None, opp_proj: TeamProj | None = None) -> MatchupProj:
    opp = m.opponent(me)
    dates = [d for d in week_dates(ctx.league, m.week) if d >= ctx.today] if m.week in ctx.league.weeks else []
    pm = project_team(ctx, rosters.get(me, []), dates, add, drop)
    po = opp_proj or project_team(ctx, rosters.get(opp, []), dates)
    return summarize(ctx.league.categories, m.totals.get(me, {}), m.totals.get(opp, {}), pm, po, me, opp)


def lineup_check(ctx: Ctx, spots: list[RosterSpot], d: date) -> list[dict]:
    """今天的先發檢查：只列出「改了會多算到場次」的問題，外加可以移到 IL 的傷兵。"""
    out = []
    cands, games = [], {}
    for s in spots:
        if s.on_il:
            continue
        p = ctx.players.get(s.player_key)
        if not p:
            continue
        g = ctx.schedule.game_on(p.team, d)
        a = availability(ctx, p, d, 0) if g else 0
        games[s.player_key] = (g, a)
        if g and a > 0 and pending(ctx, g):
            cands.append((s.player_key, ctx.values.get(s.player_key, 0) * a + a, p.positions))
    best = assign_day(cands, ctx.league.slots)
    benched = [s for s in spots if not s.on_il and not s.starting and s.player_key in best]
    if benched:
        for s in spots:
            if s.on_il or not s.starting or s.player_key in best:
                continue
            g, a = games.get(s.player_key, (None, 0))
            p = ctx.players[s.player_key]
            why = "今天沒比賽" if not g else ("受傷缺陣" if a == 0 else "比賽已開打或價值較低")
            out.append({"player": p, "issue": f"{why}卻佔先發（{s.slot}）", "kind": "start"})
        for s in benched:
            out.append({"player": ctx.players[s.player_key],
                        "issue": f"有比賽卻坐板凳，建議放 {best[s.player_key]}", "kind": "bench"})
    il_used = sum(1 for s in spots if s.on_il)
    free_il = max(0, ctx.league.il_count - il_used)
    if free_il:
        for s in spots:
            if s.on_il:
                continue
            p = ctx.players.get(s.player_key)
            if not p:
                continue
            inj = ctx.injuries.get(norm_name(p.name))
            long_out = (p.status or "").upper() in ("INJ", "O", "OUT") and (
                not inj or not inj.return_date or (inj.return_date - d).days >= 5)
            if long_out and free_il > 0:
                free_il -= 1
                out.append({"player": p, "issue": "可以移到 IL，空出名單位置", "kind": "il"})
    return out
