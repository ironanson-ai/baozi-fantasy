"""球員價值：混合數據、z 值。"""
from __future__ import annotations

import math

from fantasy.config import MODEL
from fantasy.core.cats import Category

COUNT_BASES = ("FGM", "FGA", "FTM", "FTA", "3PM", "3PA", "PTS", "OREB", "DREB", "REB",
               "AST", "ST", "BLK", "TO", "PF", "DD", "TD", "MIN")


def blend(season: dict | None, recent: dict | None, mode: str = "mix",
          w_recent: float = MODEL.recent_weight) -> dict | None:
    """mode: mix（混合）/ season（本季）/ recent（近 30 天）。"""
    if mode == "season" or not recent or (recent.get("GP") or 99) < MODEL.min_recent_gp:
        return season or recent
    if mode == "recent" or not season:
        return recent
    out = {}
    for b in COUNT_BASES:
        s, r = season.get(b), recent.get(b)
        if s is None and r is None:
            continue
        if s is None:
            out[b] = r
        elif r is None:
            out[b] = s
        else:
            out[b] = (1 - w_recent) * s + w_recent * r
    out["GP"] = season.get("GP")
    return out


def blend_all(season: dict, recent: dict, mode: str) -> dict[str, dict]:
    keys = set(season) | set(recent)
    out = {}
    for k in keys:
        r = blend(season.get(k), recent.get(k), mode)
        if r:
            out[k] = r
    return out


def _metric(cat: Category, r: dict, league_ratio: float) -> float | None:
    if cat.kind == "count":
        v = r.get(cat.base)
        return None if v is None else v
    n, d = r.get(cat.num), r.get(cat.den)
    if n is None or d is None:
        return None
    if cat.kind == "pct":
        if d <= 0:
            return 0.0
        return (n / d - league_ratio) * d
    return n - league_ratio * d  # ratio，例如助攻失誤比


class Valuer:
    """用聯盟球員池算出的平均／標準差，替任何一組每場數據打分數。"""

    def __init__(self, rates: dict[str, dict], cats: list[Category], pool_size: int,
                 pool_keys: list[str] | None = None, skip: set[str] | None = None):
        self.cats = cats
        self.skip = skip or set()
        keys = [k for k in (pool_keys or list(rates)) if k in rates]
        self.rat, self.nm = self._fit([rates[k] for k in keys])
        if keys:
            first = sorted(keys, key=lambda k: -self.value(rates[k])[0])[:max(pool_size, 20)]
            self.rat, self.nm = self._fit([rates[k] for k in first])

    def _fit(self, sample: list[dict]):
        rat = {}
        for c in self.cats:
            if c.kind in ("pct", "ratio"):
                n = sum(r.get(c.num) or 0 for r in sample)
                d = sum(r.get(c.den) or 0 for r in sample)
                rat[c.abbr] = n / d if d > 0 else 0.0
        nm = {}
        for c in self.cats:
            vals = [m for r in sample if (m := _metric(c, r, rat.get(c.abbr, 0))) is not None]
            if len(vals) < 3:
                nm[c.abbr] = (0.0, 1.0)
                continue
            mu = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals)) or 1.0
            nm[c.abbr] = (mu, sd)
        return rat, nm

    def value(self, r: dict) -> tuple[float, dict]:
        pz = {}
        for c in self.cats:
            m = _metric(c, r, self.rat.get(c.abbr, 0))
            if m is None:
                continue
            mu, sd = self.nm.get(c.abbr, (0.0, 1.0))
            z = (m - mu) / sd
            pz[c.abbr] = z if c.higher_better else -z
        return sum(v for a, v in pz.items() if a not in self.skip), pz

    def league_ratio(self, abbr: str) -> float:
        return self.rat.get(abbr, 0.0)


def zscores(rates: dict[str, dict], cats: list[Category], pool_size: int,
            pool_keys: list[str] | None = None, skip: set[str] | None = None):
    """回傳 (總價值, 各類別 z 值)。用排名前段的球員當比較基準（兩輪）。"""
    if not rates:
        return {}, {}
    v = Valuer(rates, cats, pool_size, pool_keys, skip)
    tot, per = {}, {}
    for k, r in rates.items():
        tot[k], per[k] = v.value(r)
    return tot, per
