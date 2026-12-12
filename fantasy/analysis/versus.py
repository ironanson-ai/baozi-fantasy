"""任選兩隊：戰力分析與對戰模擬。"""
from __future__ import annotations

from fantasy.analysis.league import matchup_score, typical_proj
from fantasy.core.projection import project_team, summarize, week_dates

BASES = {"typical": "一般週", "now": "本週", "week": "指定週次"}


def _week_totals(b, team: str) -> dict:
    for m in b.matchups:
        if team in m.team_keys:
            return m.totals.get(team, {}) or {}
    return {}


def real_opponent(b, team: str) -> str | None:
    for m in b.matchups:
        if team in m.team_keys:
            return m.opponent(team)
    return None


def simulate(b, a: str, o: str, basis: str, week: int | None = None):
    """回傳 (MatchupProj, 說明文字, 平均每人場次)。"""
    ctx, lg = b.ctx, b.league
    cats = lg.categories
    if basis == "typical":
        pa, po = typical_proj(ctx, b.rosters.get(a, [])), typical_proj(ctx, b.rosters.get(o, []))
        mp = summarize(cats, {}, {}, pa, po, a, o)
        return mp, "一般週：每位健康球員約打 3.5 場，不看真實賽程，最能看出兩隊陣容本身的強弱。", 3.5
    if basis == "now":
        dates = [d for d in week_dates(lg, lg.current_week) if d >= b.today]
        pa = project_team(ctx, b.rosters.get(a, []), dates)
        po = project_team(ctx, b.rosters.get(o, []), dates)
        mp = summarize(cats, _week_totals(b, a), _week_totals(b, o), pa, po, a, o)
        if real_opponent(b, a) == o:
            note = "本週兩隊真的對上：用目前比分加上剩下的賽程。"
        else:
            note = "假設兩隊這週對上：用各自本週到目前的數據，加上剩下的賽程。"
        n = max(1, sum(1 for s in b.rosters.get(a, []) if not s.on_il))
        return mp, note, sum(pa.raw_games.values()) / n
    dates = week_dates(lg, week)
    pa = project_team(ctx, b.rosters.get(a, []), dates)
    po = project_team(ctx, b.rosters.get(o, []), dates)
    mp = summarize(cats, {}, {}, pa, po, a, o)
    s, e = lg.weeks[week]
    n = max(1, sum(1 for x in b.rosters.get(a, []) if not x.on_il))
    return mp, f"第 {week} 週（{s.month}/{s.day}–{e.month}/{e.day}）：用真實 NBA 賽程和現在的陣容、傷兵預估。", \
        sum(pa.raw_games.values()) / n


def contributors(b, proj, cat, V, top: int = 3) -> list[tuple[str, float, float]]:
    """某隊某類別靠誰：(球員, 貢獻, 佔比)。命中率類別用「比聯盟平均多投進幾球」。"""
    items = []
    for k, g in proj.games.items():
        r = b.rates.get(k)
        if not r or g <= 0:
            continue
        if cat.kind == "count":
            v = g * (r.get(cat.base) or 0)
        else:
            v = g * ((r.get(cat.num) or 0) - V.league_ratio(cat.abbr) * (r.get(cat.den) or 0))
        items.append((k, v))
    if cat.kind == "count":
        tot = sum(v for _, v in items) or 1
        items.sort(key=lambda x: -x[1])
        return [(k, v, v / tot) for k, v in items[:top]]
    items.sort(key=lambda x: -x[1])
    best = [(k, v, 0.0) for k, v in items[:2] if v > 0]
    worst = [(k, v, 0.0) for k, v in items[::-1][:1] if v < 0]
    return best + worst


def best_fa_for(b, cat, exclude: set[str] | None = None):
    exclude = exclude or set()
    best = None
    for k in b.fa_keys:
        if k in exclude:
            continue
        r = b.rates.get(k)
        if not r or b.long_values.get(k, -9) < -3.5:
            continue
        if cat.kind == "count":
            v = r.get(cat.base) or 0
            if not cat.higher_better:
                continue
        elif cat.kind == "pct":
            att = r.get(cat.den) or 0
            if att < 1:
                continue
            v = (r.get(cat.num) or 0) / att * min(att, 12) / 12
        else:
            continue
        if best is None or v > best[1]:
            best = (k, v)
    return best


def swings(b, mp, games_per_player: float) -> list[dict]:
    """拉鋸類別：差多少、怎麼補。"""
    out = []
    for r in mp.rows:
        c = r["cat"]
        if not (0.3 <= r["pw"] <= 0.7) or r["proj_me"] is None or r["proj_opp"] is None:
            continue
        gap = r["proj_me"] - r["proj_opp"]
        ahead = (gap > 0) == c.higher_better
        x = {"cat": c, "pw": r["pw"], "ahead": ahead, "gap": abs(gap)}
        if c.kind == "count":
            x["per_game"] = (abs(gap) + 0.5) / max(games_per_player, 1)
        fa = None if ahead else best_fa_for(b, c)
        x["fa"] = fa
        out.append(x)
    out.sort(key=lambda x: abs(x["pw"] - 0.5))
    return out[:5]


def head_to_head(b, a: str, o: str, scoreboards: dict[int, list]) -> list[dict]:
    rows = []
    for w in sorted(scoreboards):
        for m in scoreboards[w]:
            if set(m.team_keys) == {a, o} and m.status == "postevent":
                rows.append({"week": w, "score": matchup_score(b.league.categories, m, a)})
    return rows


def share_text(b, a: str, o: str, mp, basis_label: str) -> str:
    na, no = b.team_name(a), b.team_name(o)
    edge = [r["cat"].abbr for r in mp.rows if r["pw"] >= 0.6]
    behind = [r["cat"].abbr for r in mp.rows if r["pl"] >= 0.6]
    tight = [r["cat"].abbr for r in mp.rows if r["pw"] < 0.6 and r["pl"] < 0.6]
    lines = [f"🏀 {na} vs {no} 對戰模擬（{basis_label}）",
             f"{na} 勝率 {mp.p_win * 100:.0f}%（平手 {mp.p_tie * 100:.0f}%），預估 {mp.exp_w:.1f} : {mp.exp_l:.1f}"]
    if edge:
        lines.append(f"{na} 佔優：{'、'.join(edge)}")
    if behind:
        lines.append(f"{no} 佔優：{'、'.join(behind)}")
    if tight:
        lines.append(f"拉鋸：{'、'.join(tight)}")
    lines.append("— 包子 Fantasy 分析")
    return "\n".join(lines)
