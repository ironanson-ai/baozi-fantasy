"""紀錄榜與成就：單週紀錄、橫掃、連勝。"""
from __future__ import annotations

from fantasy.analysis.league import matchup_score
from fantasy.core.cats import cat_value


def records(b, scoreboards: dict) -> dict:
    cats = b.league.categories
    best: dict[str, dict] = {}
    results: dict[str, list] = {t: [] for t in b.teams}
    sweeps = []
    for w in sorted(scoreboards):
        for m in scoreboards[w]:
            if m.status != "postevent":
                continue
            for t in m.team_keys:
                tot = m.totals.get(t, {})
                for c in cats:
                    v = cat_value(c, tot)
                    if v is None:
                        continue
                    cur = best.get(c.abbr)
                    better = cur is None or (v > cur["value"] if c.higher_better else v < cur["value"])
                    if better:
                        best[c.abbr] = {"cat": c, "team": t, "week": w, "value": v}
                ws, ls, ts = matchup_score(cats, m, t)
                results[t].append((w, "w" if ws > ls else ("l" if ls > ws else "t"), ws, ls))
                if ws >= len(cats) - 1 and ls == 0 or ws == len(cats):
                    sweeps.append({"team": t, "week": w, "score": (ws, ls, ts)})
    streaks = {}
    for t, rs in results.items():
        longest = cur = 0
        for _, r, _, _ in rs:
            cur = cur + 1 if r == "w" else 0
            longest = max(longest, cur)
        now = 0
        for _, r, _, _ in reversed(rs):
            if r != "w":
                break
            now += 1
        streaks[t] = {"longest": longest, "current": now, "cat_wins": sum(x[2] for x in rs)}
    badges: dict[str, list] = {t: [] for t in b.teams}
    for a, r in best.items():
        badges[r["team"]].append(("🏅", f"單週 {a} 紀錄"))
    for s in sweeps:
        badges[s["team"]].append(("🧹", f"第 {s['week']} 週橫掃 {s['score'][0]}-{s['score'][1]}"))
    for t, s in streaks.items():
        if s["current"] >= 3:
            badges[t].append(("🔥", f"目前 {s['current']} 連勝"))
        elif s["longest"] >= 3:
            badges[t].append(("⭐", f"最長 {s['longest']} 連勝"))
    if streaks:
        top = max(streaks, key=lambda t: streaks[t]["cat_wins"])
        badges[top].append(("👑", "本季拿最多類別"))
    return {"best": best, "sweeps": sweeps, "streaks": streaks, "badges": badges}
