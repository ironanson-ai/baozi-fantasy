"""聯盟週報：自動產生一份帶點吐槽的戰報，可以直接貼到 LINE 群組。"""
from __future__ import annotations

import random

from fantasy.core.cats import cat_value, fmt_cat
from fantasy.analysis.league import matchup_score, week_allplay
from fantasy.data.nba import ET
from fantasy.core.values import zscores

SWEEP = ["根本是單方面輾壓", "打到對手懷疑人生", "這週可以直接改名叫屠宰場", "對手應該想重新選秀"]
CLOSE = ["最後一刻才分出勝負", "心臟不夠大顆的別看", "差一點點就翻盤", "勝負只在一念之間"]
TIE = ["握手言和，誰都不服誰", "平手，下週再來"]
NORMAL = ["穩穩拿下", "贏得乾淨俐落", "照劇本演出", "沒什麼懸念"]


def _pick(rng, xs):
    return rng.choice(xs)


def build_report(b, week: int, matchups: list, transactions: list, period_totals: dict,
                 next_matchups: list | None = None, power: dict | None = None) -> dict:
    lg = b.league
    cats = lg.categories
    rng = random.Random(week * 7919)
    name = b.team_name
    s, e = lg.weeks.get(week, (None, None))
    title = f"🏀 {lg.name} 第 {week} 週戰報"
    if s:
        title += f"（{s.month}/{s.day}–{e.month}/{e.day}）"
    sections = []

    # 戰果
    results, margins = [], []
    res_data, award_data, king_data = [], [], []
    for m in matchups:
        a, o = m.team_keys
        wa, la, ta = matchup_score(cats, m, a)
        if wa < la:
            a, o, wa, la = o, a, la, wa
        diff = wa - la
        if diff == 0:
            note = _pick(rng, TIE)
        elif diff >= 5:
            note = _pick(rng, SWEEP)
        elif diff == 1:
            note = _pick(rng, CLOSE)
        else:
            note = _pick(rng, NORMAL)
        t_str = f"-{ta}" if ta else ""
        results.append(f"• {name(a)} {wa}:{la}{t_str} {name(o)}　{note}")
        res_data.append({"a": a, "o": o, "wa": wa, "la": la, "ta": ta, "note": note})
        margins.append((diff, a, o, wa, la, ta))
    sections.append(("📋 本週戰果", results))

    # 獎項
    ap = week_allplay(cats, matchups)
    awards = []
    if ap:
        best = max(ap, key=lambda t: (ap[t]["pct"], ap[t]["cw"]))
        x = ap[best]
        awards.append(f"🏆 本週霸主：{name(best)}，跟全聯盟每隊比都是 {x['mw']}-{x['ml']}-{x['mt']}")
        award_data.append({"tag": "本週霸主", "tone": "accent", "team": best,
                           "text": f"跟全聯盟每隊比都是 {x['mw']}-{x['ml']}-{x['mt']}"})
        winners = {mm[1] for mm in margins if mm[0] > 0}
        losers = {mm[2] for mm in margins if mm[0] > 0}
        lucky = [t for t in winners if ap[t]["pct"] < 0.5]
        if lucky:
            t = min(lucky, key=lambda t: ap[t]["pct"])
            awards.append(f"🍀 最幸運：{name(t)}，實力只贏得了 {ap[t]['mw']} 隊，剛好抽到對的對手")
            award_data.append({"tag": "最幸運", "tone": "good", "team": t,
                               "text": f"實力只贏得了 {ap[t]['mw']} 隊，剛好抽到對的對手"})
        unlucky = [t for t in losers if ap[t]["pct"] > 0.5]
        if unlucky:
            t = max(unlucky, key=lambda t: ap[t]["pct"])
            awards.append(f"😭 最衰：{name(t)}，能贏 {ap[t]['mw']} 隊卻偏偏輸給本週對手")
            award_data.append({"tag": "最衰", "tone": "bad", "team": t,
                               "text": f"能贏 {ap[t]['mw']} 隊卻偏偏輸給本週對手"})
    if margins:
        big = max(margins, key=lambda x: x[0])
        if big[0] >= 3:
            awards.append(f"💥 最大差距：{name(big[1])} {big[3]}:{big[4]} 痛宰 {name(big[2])}")
            award_data.append({"tag": "最大差距", "tone": "info", "team": big[1],
                               "text": f"{big[3]}:{big[4]} 痛宰 {name(big[2])}"})
        close = [mm for mm in margins if mm[0] == 1]
        if close:
            c = close[0]
            awards.append(f"🎯 最驚險：{name(c[1])} {c[3]}:{c[4]} 險勝 {name(c[2])}")
            award_data.append({"tag": "最驚險", "tone": "warn", "team": c[1],
                               "text": f"{c[3]}:{c[4]} 險勝 {name(c[2])}"})
    # 類別王
    tot = {}
    for m in matchups:
        tot.update(m.totals)
    kings = []
    for c in cats:
        vals = [(t, cat_value(c, tv)) for t, tv in tot.items()]
        vals = [(t, v) for t, v in vals if v is not None]
        if not vals:
            continue
        t, v = (max if c.higher_better else min)(vals, key=lambda x: x[1])
        kings.append(f"{c.abbr} {name(t)}（{fmt_cat(c, v)}）")
        king_data.append({"cat": c.abbr, "team": t, "val": fmt_cat(c, v)})
    sections.append(("🏅 本週獎項", awards))
    if kings:
        sections.append(("📊 類別王", ["、".join(kings[i:i + 3]) for i in range(0, len(kings), 3)]))

    # 異動
    moves_lines = []
    if s:
        in_week = [t for t in transactions if s <= t.timestamp.astimezone(ET).date() <= e
                   and t.status in ("successful", "")]
        adds = [(t, mv) for t in in_week for mv in t.moves if mv.action == "add"]
        drops = [(t, mv) for t in in_week for mv in t.moves if mv.action == "drop"]
        keys = list({mv.player_key for _, mv in adds + drops})
        rates = {}
        for k in keys:
            pt = period_totals.get(k)
            if pt and (pt.get("GP") or pt.get("PTS")):
                gp = pt.get("GP") or 1
                rates[f"wk:{k}"] = {bb: v / gp for bb, v in pt.items() if isinstance(v, (int, float))}
                rates[f"wk:{k}"]["_gp"] = gp
        if rates:
            pool = {**b.rates, **rates}
            vals, _ = zscores(pool, cats, lg.num_teams * 13, pool_keys=b.rostered_keys())

            def tv(k):
                r = rates.get(f"wk:{k}")
                return None if not r else vals.get(f"wk:{k}", 0) * r["_gp"]

            scored = [(tv(mv.player_key), t, mv) for t, mv in adds if tv(mv.player_key) is not None]
            if scored:
                v, t, mv = max(scored, key=lambda x: x[0])
                if v > 0:
                    pt = period_totals[mv.player_key]
                    moves_lines.append(f"🛒 最神撿人：{name(mv.to_team)} 撿到 {mv.player_name}，"
                                       f"本週 {int(pt.get('GP', 0))} 場 {int(pt.get('PTS', 0))} 分 "
                                       f"{int(pt.get('REB', 0))} 籃板 {int(pt.get('AST', 0))} 助攻")
            dscored = [(tv(mv.player_key), t, mv) for t, mv in drops if tv(mv.player_key) is not None]
            if dscored:
                v, t, mv = max(dscored, key=lambda x: x[0])
                if v > 2:
                    moves_lines.append(f"🗑️ 最可惜的丟人：{name(mv.from_team)} 丟掉的 {mv.player_name}，本週還是打得不錯")
        cnt = {}
        for t, mv in adds:
            cnt[mv.to_team] = cnt.get(mv.to_team, 0) + 1
        if cnt:
            busy = max(cnt, key=cnt.get)
            if cnt[busy] >= 2:
                moves_lines.append(f"🔁 最忙碌經理：{name(busy)}，一週換了 {cnt[busy]} 個人")
        lazy = [tk for tk in b.teams if tk not in cnt]
        if lazy and len(lazy) <= 4:
            moves_lines.append("🐢 佛系經理：" + "、".join(name(t) for t in lazy) + "，這週一個人都沒動")
    if moves_lines:
        sections.append(("🛒 換人觀察", moves_lines))

    # 下週預告
    if next_matchups and power:
        nxt = []
        for m in next_matchups:
            a, o = m.team_keys
            pa, po = power.get(a, 0.5), power.get(o, 0.5)
            fav, dog = (a, o) if pa >= po else (o, a)
            gap = abs(pa - po)
            tag = "勢均力敵" if gap < 0.08 else ("小幅看好" if gap < 0.2 else "大幅看好")
            nxt.append(f"• {name(a)} vs {name(o)}：{tag} {name(fav)}" if gap >= 0.08 else f"• {name(a)} vs {name(o)}：{tag}")
        sections.append(("🔮 下週預告", nxt))

    lines = [title, ""]
    for h, ls in sections:
        lines.append(h)
        lines += ls
        lines.append("")
    lines.append("— 包子 Fantasy 分析自動產生")
    return {"title": title, "sections": sections, "text": "\n".join(lines).strip(), "week": week, "start": s, "end": e,
            "results": res_data, "awards": award_data, "kings": king_data}
