"""兩個雷達：賣高買低（手感 vs 角色）、被丟球員。"""
from __future__ import annotations

from datetime import timedelta

from fantasy.data.nba import ET
from fantasy.core.values import Valuer


def _pct(r, n, d):
    if not r:
        return None
    a = r.get(d) or 0
    return (r.get(n) or 0) / a if a > 0 else None


def valuer(b) -> Valuer:
    return Valuer(b.rates, b.league.categories, b.league.num_teams * 13, pool_keys=b.rostered_keys())


def shooting_radar(b, baseline: dict | None = None, min_fga: float = 5.0) -> dict:
    cats = {c.abbr for c in b.league.categories}
    has_fg, has_ft = "FG%" in cats, "FT%" in cats
    V = valuer(b)
    baseline = baseline or {}
    rows = []
    keys = list(dict.fromkeys(b.rostered_keys() + b.fa_keys))
    for k in keys:
        sea, rec = b.season.get(k), b.recent.get(k)
        p = b.players.get(k)
        if not sea or not rec or not p:
            continue
        if rec.get("GP") is not None and rec["GP"] < 5:
            continue
        if (rec.get("FGA") or 0) < min_fga or (sea.get("FGA") or 0) < min_fga:
            continue
        last = baseline.get(k) or {}
        fg_s, ft_s = _pct(sea, "FGM", "FGA"), _pct(sea, "FTM", "FTA")
        fg_l = _pct(last, "FGM", "FGA") if (last.get("FGA") or 0) >= 250 else None
        ft_l = _pct(last, "FTM", "FTA") if (last.get("FTA") or 0) >= 60 else None
        base_fg = fg_s if fg_l is None else 0.5 * fg_s + 0.5 * fg_l
        base_ft = ft_s if (ft_l is None or ft_s is None) else 0.5 * ft_s + 0.5 * ft_l
        fg_r, ft_r = _pct(rec, "FGM", "FGA"), _pct(rec, "FTM", "FTA")
        if base_fg is None or fg_r is None:
            continue
        norm = dict(rec)
        d_fgm = rec["FGA"] * base_fg - rec.get("FGM", 0)
        norm["FGM"] = rec.get("FGM", 0) + d_fgm
        d_ftm = 0.0
        if base_ft is not None and rec.get("FTA"):
            d_ftm = rec["FTA"] * base_ft - rec.get("FTM", 0)
            norm["FTM"] = rec.get("FTM", 0) + d_ftm
        if "PTS" in norm:
            norm["PTS"] = rec["PTS"] + 2 * d_fgm + d_ftm
        v_rec, _ = V.value(rec)
        v_norm, _ = V.value(norm)
        v_sea, _ = V.value(sea)
        vol = (rec.get("FGA") or 0) / max(sea.get("FGA") or 0.1, 0.1) - 1
        owner = b.owner_of(k)
        rows.append({"key": k, "player": p, "owner": owner, "luck": v_rec - v_norm,
                     "role": v_norm - v_sea, "v_sea": v_sea, "v_rec": v_rec, "vol": vol,
                     "fg_r": fg_r, "fg_b": base_fg, "ft_r": ft_r, "ft_b": base_ft,
                     "fga_r": rec.get("FGA"), "fga_s": sea.get("FGA"), "used_last": fg_l is not None})
    me = b.me
    good = sorted(rows, key=lambda r: -r["v_sea"])
    top_cut = good[min(len(good) - 1, b.league.num_teams * 15)]["v_sea"] if good else -99
    sell = [r for r in rows if r["owner"] == me and r["luck"] >= 0.5 and r["role"] <= 0.6]
    hold = [r for r in rows if r["owner"] == me and r["luck"] <= -0.5]
    buy = [r for r in rows if r["owner"] not in (None, me) and r["luck"] <= -0.5 and r["vol"] >= -0.12
           and r["v_sea"] >= top_cut]
    rise = [r for r in rows if r["owner"] is None and r["role"] >= 0.7 and r["vol"] >= 0.12]
    cold_fa = [r for r in rows if r["owner"] is None and r["luck"] <= -0.5 and r["vol"] >= -0.1
               and r["v_sea"] >= top_cut - 1.0]
    return {
        "sell": sorted(sell, key=lambda r: -r["luck"]),
        "hold": sorted(hold, key=lambda r: r["luck"]),
        "buy": sorted(buy, key=lambda r: r["luck"])[:12],
        "rise": sorted(rise, key=lambda r: -r["role"])[:10],
        "cold_fa": sorted(cold_fa, key=lambda r: r["luck"])[:8],
        "has_fg": has_fg, "has_ft": has_ft, "n": len(rows), "rows": rows,
    }


def drop_radar(b, transactions: list, days: float = 3.0) -> dict:
    src = b.src
    cutoff = b.now - timedelta(days=days)
    events = []
    for t in sorted(transactions, key=lambda t: t.timestamp):
        if t.status not in ("successful", ""):
            continue
        for mv in t.moves:
            events.append((t.timestamp, mv))
    drops = [(ts, mv) for ts, mv in events if mv.action == "drop" and ts >= cutoff]
    if not drops:
        return {"rows": [], "weakest": None}
    keys = list(dict.fromkeys(mv.player_key for _, mv in drops))
    try:
        own = src.ownership(keys)
    except Exception:  # noqa: BLE001
        own = {}
    try:
        info = src.players_info(keys)
    except Exception:  # noqa: BLE001
        info = {}
    missing = [k for k in keys if k not in b.rates]
    extra_s, extra_r = {}, {}
    if missing:
        try:
            extra_s = src.player_rates(missing, "season")
            extra_r = src.player_rates(missing, "recent")
        except Exception:  # noqa: BLE001
            pass
    V = valuer(b)
    from fantasy.core.values import blend
    from fantasy.analysis.recommend import _drop_candidates
    weak = _drop_candidates(b, 1)
    weakest = weak[0].player_key if weak else None
    w_val = b.long_values.get(weakest, 0) if weakest else None
    pool_vals = sorted(b.long_values.get(k, -99) for k in b.rostered_keys())
    pool_recent = [V.value(b.recent[k])[0] for k in b.rostered_keys() if k in b.recent]
    rows = []
    for ts, mv in drops:
        k = mv.player_key
        p = info.get(k) or b.players.get(k)
        sea = b.season.get(k) or extra_s.get(k)
        rec = b.recent.get(k) or extra_r.get(k)
        r = b.rates.get(k) or blend(sea, rec, "mix")
        lv = V.value(sea)[0] if sea else (V.value(r)[0] if r else None)
        rv = V.value(rec)[0] if rec else None
        later = [(t2, m2) for t2, m2 in events if m2.player_key == k and m2.action == "add" and t2 > ts]
        o = own.get(k)
        if later:
            status, picked = "picked", later[-1][1].to_team
        elif o and o.type == "team":
            status, picked = "picked", o.owner
        elif o and o.type == "waivers":
            status, picked = "waivers", ""
        else:
            status, picked = "fa", ""
        wd = o.waiver_date if o and o.type == "waivers" else None
        if status == "waivers" and wd is None:
            wd = ts.astimezone(ET).date() + timedelta(days=b.league.waiver_days)
        rank = None
        if lv is not None:
            rank = 1 + sum(1 for v in pool_vals if v > lv)
        rrank = (1 + sum(1 for v in pool_recent if v > rv)) if (rv is not None and pool_recent) else None
        rows.append({"key": k, "player": p, "name": mv.player_name, "by": mv.from_team, "ts": ts,
                     "status": status, "picked_by": picked, "waiver_date": wd, "value": lv,
                     "recent_value": rv, "rank": rank, "recent_rank": rrank,
                     "better_than_mine": (lv is not None and w_val is not None and lv > w_val + 0.2),
                     "hot": (lv is not None and w_val is not None and lv > w_val + 0.2 and status != "picked")})
    rows.sort(key=lambda r: (r["status"] == "picked", -(r["value"] if r["value"] is not None else -99)))
    return {"rows": rows, "weakest": weakest, "weakest_value": w_val}
