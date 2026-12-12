"""經理側寫：每位經理多常換人、通常幾點操作、是不是佛系或已經放棄。"""
from __future__ import annotations

from datetime import timedelta

from fantasy.data.nba import TW


def profiles(b, transactions: list) -> list[dict]:
    now = b.now
    acts: dict[str, list] = {t: [] for t in b.teams}
    for t in transactions:
        if t.status not in ("successful", ""):
            continue
        for mv in t.moves:
            team = mv.to_team if mv.action == "add" else (mv.from_team if mv.action == "drop" else "")
            if team in acts:
                acts[team].append((t.timestamp, mv.action))
    out = []
    for tk, info in b.teams.items():
        events = sorted(acts.get(tk, []), key=lambda x: x[0])
        adds14 = sum(1 for ts, a in events if a == "add" and now - ts <= timedelta(days=14))
        last = events[-1][0] if events else None
        hours = [ts.astimezone(TW).hour for ts, _ in events]
        peak = max(set(hours), key=hours.count) if hours else None
        idle_days = (now - last).days if last else None
        if idle_days is None or idle_days >= 21:
            style, tone = "可能已經放棄", "bad"
        elif adds14 >= 6:
            style, tone = "串流狂", "accent"
        elif adds14 == 0:
            style, tone = "佛系", ""
        else:
            style, tone = "穩健", "good"
        out.append({"team": tk, "moves": info.moves, "adds14": adds14, "last": last, "idle_days": idle_days,
                    "peak_hour": peak, "style": style, "tone": tone, "adds_week": info.adds_this_week})
    out.sort(key=lambda x: (-(x["adds14"]), x["idle_days"] if x["idle_days"] is not None else 999))
    return out
