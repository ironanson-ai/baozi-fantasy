"""交易評估：交易前後兩隊各類別、戰力、剩下賽季勝率、季後賽場次的變化，加上談判訊息。"""
from __future__ import annotations

import copy
import math

from fantasy.analysis import league as L
from fantasy.core.models import RosterSpot

UNIT = {"PTS": "分", "REB": "籃板", "AST": "助攻", "ST": "抄截", "BLK": "阻攻", "3PM": "三分", "TO": "失誤",
        "DD": "雙十", "OREB": "進攻籃板", "DREB": "防守籃板", "FGM": "投進", "FTM": "罰進"}


def _swap(b, partner: str, give: list[str], get: list[str]):
    me = b.me
    mine = [s for s in b.rosters.get(me, []) if s.player_key not in give] + [RosterSpot(k, "BN") for k in get]
    theirs = [s for s in b.rosters.get(partner, []) if s.player_key not in get] + [RosterSpot(k, "BN") for k in give]
    dropped = {}
    for team, spots, before in ((me, mine, b.rosters.get(me, [])), (partner, theirs, b.rosters.get(partner, []))):
        extra = len(spots) - len(before)
        if extra > 0:  # 人數變多要丟人：丟整季價值最低、不是這次換來的人
            pool = [s for s in spots if not s.on_il and s.player_key not in (get if team == me else give)]
            pool.sort(key=lambda s: b.long_values.get(s.player_key, -9))
            out = [s.player_key for s in pool[:extra]]
            spots[:] = [s for s in spots if s.player_key not in out]
            dropped[team] = out
    rosters = dict(b.rosters)
    rosters[me], rosters[partner] = mine, theirs
    b2 = copy.copy(b)
    b2.rosters = rosters
    return b2, dropped


def evaluate(b, partner: str, give: list[str], get: list[str], st0: dict, ap0: dict,
             scoreboards: dict | None = None) -> dict:
    me = b.me
    b2, dropped = _swap(b, partner, give, get)
    st1 = L.strengths(b2)
    ap1 = L.allplay(b2, st1)
    cats = []
    for c in b.league.categories:
        v0 = (st0["vals"][me][c.abbr] or (None,))[0]
        v1 = (st1["vals"][me][c.abbr] or (None,))[0]
        cats.append({"cat": c, "before": v0, "after": v1, "rank0": st0["ranks"][me].get(c.abbr),
                     "rank1": st1["ranks"][me].get(c.abbr)})
    out = {"cats": cats, "dropped": dropped,
           "power_me": (ap0["power"][me], ap1["power"][me]),
           "power_partner": (ap0["power"][partner], ap1["power"][partner]),
           "value_give": sum(b.long_values.get(k, 0) for k in give),
           "value_get": sum(b.long_values.get(k, 0) for k in get)}
    if scoreboards:
        cur = b.league.current_week
        fut = {w: v for w, v in scoreboards.items() if w > cur}
        w0 = [r for r in L.my_weeks(b, fut) if "p_win" in r]
        w1 = [r for r in L.my_weeks(b2, fut) if "p_win" in r]
        out["rest_season"] = (sum(r["p_win"] for r in w0), sum(r["p_win"] for r in w1), len(w0))
    pg = L.playoff_games(b)
    if pg.get("weeks"):
        lg, sched = b.league, b.schedule

        def games(keys):
            tot = 0
            for w in pg["weeks"]:
                s, e = lg.weeks[w]
                tot += sum(sched.count(b.players[k].team, s, e) for k in keys if k in b.players)
            return tot

        out["playoff_games"] = (games(give), games(get))
    dp = out["power_partner"][1] - out["power_partner"][0]
    dv = out["value_give"] - out["value_get"]
    out["accept"] = 1 / (1 + math.exp(-(10 * dp + 0.7 * dv)))
    return out


def message(b, partner: str, give: list[str], get: list[str], st0: dict) -> str:
    """幫你寫好給對方的交易提案。"""
    t = b.teams.get(partner)
    who = (t.manager or t.name) if t else "你好"
    ranks = st0["ranks"].get(partner, {})
    n = len(ranks) or b.league.num_teams
    weak = sorted(ranks, key=lambda a: -ranks[a])[:3]
    weak = [a for a in weak if ranks[a] >= max(2, n - 3)]
    lines = [f"嗨 {who}！"]
    if weak:
        lines.append(f"我看了一下你的隊伍，{'、'.join(weak)} 在聯盟比較後段（第 {'、'.join(str(ranks[a]) for a in weak)} 名）。")
    for k in give:
        p, r = b.players.get(k), b.rates.get(k, {})
        if not p:
            continue
        z = b.zcat.get(k, {})
        best = sorted([a for a in z if a in UNIT and a != "TO"], key=lambda a: -(z[a] + (1.5 if a in weak else 0)))[:2]
        stat = "、".join(f"{r.get(a, 0):.1f} {UNIT[a]}" for a in best if r.get(a))
        lines.append(f"我這邊的 {p.name} 每場 {stat}" + ("，剛好可以補你這幾項。" if weak else "。"))
    names = "、".join(b.players[k].name for k in get if k in b.players)
    lines.append(f"想跟你換 {names}，你覺得呢？可以再討論 🙌")
    return "\n".join(lines)
