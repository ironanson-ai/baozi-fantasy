"""上週複盤：輸在哪、差多少、有沒有人坐板凳浪費掉。"""
from __future__ import annotations

from fantasy.analysis.league import matchup_score
from fantasy.core.cats import cat_value
from fantasy.core.projection import week_dates
from fantasy.data.nba import ET


def _close(c, a, b) -> bool:
    if a is None or b is None:
        return False
    if c.kind == "pct":
        return abs(a - b) <= 0.012
    if c.kind == "ratio":
        return abs(a - b) <= 0.08
    return abs(a - b) <= max(3, 0.04 * max(abs(a), abs(b)))


def _benched(b, team: str, dates) -> tuple[int, int, dict]:
    """回傳 (先發上場場次, 可避免的坐板凳場次, 誰坐板凳)。

    只有「當天還有先發空位（或先發的人沒比賽）卻讓有比賽的人坐板凳」才算浪費，
    先發位置本來就滿了的不算。
    """
    started = wasted = 0
    who: dict[str, int] = {}
    n_slots = len(b.league.slots)
    for d in dates:
        try:
            spots = b.src.team_roster(team, d)
        except Exception:  # noqa: BLE001
            return -1, -1, {}
        on, off = 0, []
        for s in spots:
            p = b.players.get(s.player_key)
            if not p or s.on_il or not b.schedule or not b.schedule.game_on(p.team, d):
                continue
            if s.starting:
                on += 1
            else:
                off.append(s.player_key)
        started += on
        waste = min(len(off), max(0, n_slots - on))
        wasted += waste
        for k in off[:waste]:
            who[k] = who.get(k, 0) + 1
    return started, wasted, who


def last_week(b, scoreboards: dict, transactions: list) -> dict | None:
    lg = b.league
    w = lg.current_week - 1
    ms = scoreboards.get(w) or []
    m = next((x for x in ms if b.me in x.team_keys), None)
    if not m:
        return None
    opp = m.opponent(b.me)
    score = matchup_score(lg.categories, m, b.me)
    rows = []
    for c in lg.categories:
        a, o = cat_value(c, m.totals.get(b.me, {})), cat_value(c, m.totals.get(opp, {}))
        res = "tie" if a is None or o is None or abs(a - o) < 1e-12 else ("win" if (a > o) == c.higher_better else "loss")
        rows.append({"cat": c, "me": a, "opp": o, "result": res, "close": _close(c, a, o)})
    dates = week_dates(lg, w)
    my_started, my_benched, who = _benched(b, b.me, dates)
    opp_started, opp_benched, _ = _benched(b, opp, dates)
    s, e = lg.weeks[w]
    adds = [mv for t in transactions if s <= t.timestamp.astimezone(ET).date() <= e
            for mv in t.moves if mv.action == "add" and mv.to_team == b.me]
    tips = []
    close_losses = [r["cat"].abbr for r in rows if r["result"] == "loss" and r["close"]]
    close_wins = [r["cat"].abbr for r in rows if r["result"] == "win" and r["close"]]
    if close_losses:
        tips.append(f"{'、'.join(close_losses)} 只差一點點就贏了，這週優先補這幾項")
    if my_benched > 0:
        tips.append(f"有 {my_benched} 場明明先發還有空位，有比賽的人卻坐板凳；每天開賽前看一下「今日行動」")
    if my_started >= 0 and opp_started >= 0 and opp_started - my_started >= 3:
        tips.append(f"對手多上場 {opp_started - my_started} 場；賽程少的時候可以多用串流規劃補場次")
    if not adds and close_losses:
        tips.append("上週沒有簽人，接近的類別可以靠自由球員翻盤")
    return {"week": w, "opp": opp, "score": score, "rows": rows, "started": (my_started, opp_started),
            "benched": (my_benched, opp_benched), "benched_who": who, "adds": len(adds),
            "close_losses": close_losses, "close_wins": close_wins, "tips": tips}
