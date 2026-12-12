"""Yahoo NBA 計分類別與數據換算。

所有數據在程式內部都換成「基本數據」(base)：FGM、FGA、PTS、REB…，
命中率類別一律由「命中數 / 出手數」加總後再算，不直接平均百分比。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# Yahoo NBA stat_id -> 基本數據代號
STAT_BASE = {
    0: "GP", 2: "MIN", 3: "FGA", 4: "FGM", 6: "FTA", 7: "FTM", 9: "3PA", 10: "3PM",
    12: "PTS", 13: "OREB", 14: "DREB", 15: "REB", 16: "AST", 17: "ST", 18: "BLK",
    19: "TO", 21: "PF", 27: "DD", 28: "TD",
}
# 顯示用的組合數據，值像 "250/520"
COMPOSITE = {9004003: ("FGM", "FGA"), 9007006: ("FTM", "FTA"), 9010009: ("3PM", "3PA")}
PCT_DEF = {5: ("FGM", "FGA"), 8: ("FTM", "FTA"), 11: ("3PM", "3PA")}
RATIO_DEF = {20: ("AST", "TO")}

ABBR = {
    5: "FG%", 8: "FT%", 11: "3P%", 20: "A/T", 3: "FGA", 4: "FGM", 6: "FTA", 7: "FTM",
    9: "3PA", 10: "3PM", 12: "PTS", 13: "OREB", 14: "DREB", 15: "REB", 16: "AST",
    17: "ST", 18: "BLK", 19: "TO", 21: "PF", 27: "DD", 28: "TD", 2: "MIN",
}
ZH = {
    "FG%": "命中率", "FT%": "罰球命中率", "3P%": "三分命中率", "A/T": "助攻失誤比",
    "FGM": "投進", "FGA": "出手", "FTM": "罰進", "FTA": "罰球數", "3PM": "三分球",
    "3PA": "三分出手", "PTS": "得分", "OREB": "進攻籃板", "DREB": "防守籃板",
    "REB": "籃板", "AST": "助攻", "ST": "抄截", "BLK": "阻攻", "TO": "失誤",
    "PF": "犯規", "DD": "雙十", "TD": "大三元", "MIN": "上場時間",
}
LOWER_BETTER_DEFAULT = {19, 21}
DEFAULT_9CAT = [5, 8, 10, 12, 15, 16, 17, 18, 19]

# 每場變異 / 平均：球員單場數據的離散程度（實測大約值）
DISPERSION = {
    "PTS": 2.6, "REB": 1.3, "OREB": 1.3, "DREB": 1.3, "AST": 1.3, "ST": 1.1, "BLK": 1.3,
    "TO": 1.1, "3PM": 1.3, "3PA": 1.4, "FGM": 1.2, "FGA": 1.4, "FTM": 1.6, "FTA": 1.6,
    "PF": 0.8, "MIN": 2.0,
}


@dataclass(frozen=True)
class Category:
    stat_id: int
    abbr: str
    zh: str
    kind: str  # count | pct | ratio
    higher_better: bool
    base: str | None = None
    num: str | None = None
    den: str | None = None

    @property
    def label(self) -> str:
        return self.abbr


def make_category(stat_id: int, display_name: str | None = None,
                  sort_order: str | int | None = None) -> Category | None:
    stat_id = int(stat_id)
    abbr = ABBR.get(stat_id) or (display_name or str(stat_id))
    if display_name in ("3PTM",):
        abbr = "3PM"
    if sort_order is None or str(sort_order) == "":
        hb = stat_id not in LOWER_BETTER_DEFAULT
    else:
        hb = str(sort_order) != "0"
    zh = ZH.get(abbr, display_name or abbr)
    if stat_id in PCT_DEF:
        n, d = PCT_DEF[stat_id]
        return Category(stat_id, abbr, zh, "pct", hb, num=n, den=d)
    if stat_id in RATIO_DEF:
        n, d = RATIO_DEF[stat_id]
        return Category(stat_id, abbr, zh, "ratio", hb, num=n, den=d)
    if stat_id in STAT_BASE:
        return Category(stat_id, abbr, zh, "count", hb, base=STAT_BASE[stat_id])
    return None


def default_categories() -> list[Category]:
    return [make_category(s) for s in DEFAULT_9CAT]


def needed_bases(cats: list[Category]) -> list[str]:
    out: list[str] = []
    for c in cats:
        for b in (c.base, c.num, c.den):
            if b and b not in out:
                out.append(b)
    return out


def to_float(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s in ("", "-", "--", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def stats_to_bases(stat_list) -> dict:
    """Yahoo stats 陣列 -> {base: value}；無法換成基本數據的放在 _raw。"""
    out: dict = {}
    raw: dict = {}
    for s in stat_list or []:
        st = s.get("stat", s) if isinstance(s, dict) else None
        if not isinstance(st, dict) or "stat_id" not in st:
            continue
        try:
            sid = int(st["stat_id"])
        except (TypeError, ValueError):
            continue
        val = st.get("value")
        if sid in COMPOSITE:
            if val and "/" in str(val):
                m, a = str(val).split("/", 1)
                mv, av = to_float(m), to_float(a)
                if mv is not None:
                    out[COMPOSITE[sid][0]] = mv
                if av is not None:
                    out[COMPOSITE[sid][1]] = av
            continue
        fv = to_float(val)
        if sid in STAT_BASE:
            if fv is not None:
                out[STAT_BASE[sid]] = fv
        else:
            raw[sid] = fv
    if raw:
        out["_raw"] = raw
    return out


def cat_value(cat: Category, totals: dict) -> float | None:
    """用基本數據算出一個類別的值。"""
    if cat.kind == "count":
        v = totals.get(cat.base)
        if v is None and "_raw" in totals:
            v = totals["_raw"].get(cat.stat_id)
        return v
    n, d = totals.get(cat.num), totals.get(cat.den)
    if n is None or d is None:
        raw = totals.get("_raw", {}) if isinstance(totals.get("_raw"), dict) else {}
        return raw.get(cat.stat_id)
    if d <= 0:
        return None
    return n / d


def fmt_cat(cat: Category, v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "–"
    if cat.kind == "pct":
        return f"{v:.3f}".lstrip("0") if v < 1 else f"{v:.3f}"
    if cat.kind == "ratio":
        return f"{v:.2f}"
    if abs(v - round(v)) < 1e-6:
        return f"{int(round(v))}"
    return f"{v:.1f}"


def game_var(base: str, rate: float) -> float:
    if rate <= 0:
        return 0.0
    if base in ("DD", "TD"):
        p = min(rate, 0.99)
        return p * (1 - p)
    return DISPERSION.get(base, 1.3) * rate


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))
