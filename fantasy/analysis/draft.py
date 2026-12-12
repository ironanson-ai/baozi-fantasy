"""選秀助手：依你的聯盟類別排名、可選擇放棄的類別、ADP 比較、選秀現場推薦（含撐到下一手的機率）、模擬選秀。"""
from __future__ import annotations

import random

from fantasy.core.cats import phi


def snake_picks(slot: int, n_teams: int, rounds: int) -> list[int]:
    out = []
    for r in range(1, rounds + 1):
        out.append((r - 1) * n_teams + (slot if r % 2 == 1 else n_teams - slot + 1))
    return out


def rankings(b, pool: list[str], rates: dict, punts: set[str] | None = None) -> list[dict]:
    from fantasy.core.values import Valuer as V  # noqa: N813
    punts = punts or set()
    keys = [k for k in pool if k in rates]
    if not keys:
        return []
    val = V(rates, b.league.categories, b.league.num_teams * 13, pool_keys=keys, skip=punts)
    rows = []
    for k in keys:
        v, z = val.value(rates[k])
        rows.append({"key": k, "value": v, "z": z})
    rows.sort(key=lambda r: -r["value"])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return rows


def survive(adp: float | None, pick: int) -> float:
    """這位球員撐到第 pick 順位還沒被選走的機率。"""
    if not adp:
        return 0.9
    sd = max(4.0, 0.22 * adp)
    return 1 - phi((pick - adp) / sd)


def board(b, ranked: list[dict], adp: dict, picks: list[dict], my_slot: int, rounds: int = 13,
          punts: set[str] | None = None) -> dict:
    punts = punts or set()
    n = b.league.num_teams
    drafted = {p["player"] for p in picks}
    cur = len(picks) + 1
    mine_all = snake_picks(my_slot, n, rounds)
    upcoming = [p for p in mine_all if p >= cur]
    nxt = upcoming[0] if upcoming else None
    after = upcoming[1] if len(upcoming) > 1 else None
    my_players = [p["player"] for p in picks if p.get("mine")]
    zsum: dict[str, float] = {}
    for r in ranked:
        if r["key"] in my_players:
            for a, z in r["z"].items():
                zsum[a] = zsum.get(a, 0) + z
    cats = [c.abbr for c in b.league.categories if c.abbr not in punts]
    need = sorted(cats, key=lambda a: zsum.get(a, 0))[:3] if my_players else []
    avail = [r for r in ranked if r["key"] not in drafted]
    recs = []
    for r in avail[:60]:
        a = adp.get(r["key"], {}).get("adp")
        bonus = sum(max(0.0, r["z"].get(c, 0)) for c in need) * 0.25
        s_after = survive(a, after) if after else 0.0
        s_next = 1.0 if (nxt is None or nxt == cur) else survive(a, nxt)
        score = r["value"] + bonus - (1 - s_next) * 1.5  # 輪不到你的人往後排
        recs.append({**r, "adp": a, "score": score, "bonus": bonus, "survive": s_after, "reach": s_next})
    recs.sort(key=lambda x: -x["score"])
    return {"current": cur, "next": nxt, "after": after, "my_players": my_players, "need": need,
            "recs": recs[:12], "available": len(avail), "my_picks": mine_all}


def value_vs_adp(ranked: list[dict], adp: dict, gap: int = 15) -> dict:
    under, over = [], []
    for r in ranked[:150]:
        a = adp.get(r["key"], {}).get("adp")
        if not a:
            continue
        d = a - r["rank"]
        if d >= gap:
            under.append({**r, "adp": a, "gap": d})
        elif d <= -gap:
            over.append({**r, "adp": a, "gap": d})
    under.sort(key=lambda x: -x["gap"])
    over.sort(key=lambda x: x["gap"])
    return {"under": under[:10], "over": over[:10]}


def mock_picks(b, ranked: list[dict], adp: dict, my_slot: int, upto: int, seed: int = 11) -> list[dict]:
    """模擬選秀到第 upto 順位：別隊照 ADP（加一點隨機），你照我們的排名。"""
    rng = random.Random(seed)
    n = b.league.num_teams
    mine = set(snake_picks(my_slot, n, 20))
    left = [r["key"] for r in ranked]
    adp_of = {k: (adp.get(k, {}).get("adp") or (i + 1) * 1.1) for i, k in enumerate(left)}
    picks = []
    for pk in range(1, upto + 1):
        if pk in mine:
            k = left[0]
        else:
            k = min(left[:40], key=lambda x: adp_of[x] + rng.gauss(0, 2.5 + 0.08 * adp_of[x]))
        left.remove(k)
        picks.append({"pick": pk, "round": (pk - 1) // n + 1, "team": "me" if pk in mine else f"t{(pk - 1) % n}",
                      "player": k, "mine": pk in mine})
    return picks
