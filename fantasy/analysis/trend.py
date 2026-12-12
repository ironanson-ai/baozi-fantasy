"""本週勝率走勢：用每天累積的數據，重算「那一天開始時」的勝率。"""
from __future__ import annotations

from fantasy.core.projection import project_team, summarize, week_dates


def winprob_trend(b) -> list[dict]:
    m = b.my_matchup
    if not m or b.ctx is None:
        return []
    lg = b.league
    me, opp = b.me, m.opponent(b.me)
    dates = week_dates(lg, m.week)
    past = [d for d in dates if d < b.today]
    tot = {me: {}, opp: {}}
    out = []
    for i, d in enumerate(past + [b.today]):
        remaining = [x for x in dates if x >= d]
        pm = project_team(b.ctx, b.rosters.get(me, []), remaining, only_pending=(d == b.today))
        po = project_team(b.ctx, b.rosters.get(opp, []), remaining, only_pending=(d == b.today))
        mp = summarize(lg.categories, dict(tot[me]), dict(tot[opp]), pm, po, me, opp)
        out.append({"date": d, "p_win": mp.p_win, "p_tie": mp.p_tie, "exp_w": mp.exp_w, "exp_l": mp.exp_l,
                    "label": "現在" if d == b.today else f"{d.month}/{d.day}"})
        if d in past:
            for t in (me, opp):
                day = b.src.team_day_totals(t, d)
                for k, v in day.items():
                    if isinstance(v, (int, float)):
                        tot[t][k] = tot[t].get(k, 0) + v
    return out
