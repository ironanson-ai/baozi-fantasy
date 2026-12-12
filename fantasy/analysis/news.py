"""新聞動態：把 NBA 新聞對到聯盟裡的球員，判斷類型，算出誰受影響、誰受惠。"""
from __future__ import annotations

import re

from fantasy.core.models import norm_name

KINDS = [  # (代號, 中文, 關鍵字)；越前面越優先
    ("trade", "交易", ["trade", "traded", "deal", "acquire", "acquired", "swap", "sent to", "headed to"]),
    ("role", "角色", ["to start", "will start", "starting lineup", "enter the starting", "bigger role",
                      "expanded role", "more minutes", "promoted"]),
    ("susp", "禁賽", ["suspend"]),
    ("return", "復出", ["return", "cleared", "activated", "back in the lineup", "will play", "available"]),
    ("out", "傷病", ["out ", "out,", "out.", " miss", "sidelined", "surgery", "fracture", "sprain", "strain",
                     "injur", "day-to-day", "questionable", "doubtful", "soreness", "contusion", "illness"]),
    ("role", "角色", ["start", "starting", "lineup", "minutes", "role", "rotation", "bench"]),
]
TONE = {"trade": "info", "susp": "bad", "return": "good", "out": "bad", "role": "accent"}
GROUP = {"PG": "G", "SG": "G", "G": "G", "SF": "F", "PF": "F", "F": "F", "C": "C"}


def classify(text: str) -> tuple[str, str]:
    t = " " + (text or "").lower() + " "
    for code, zh, kws in KINDS:
        if any(k in t for k in kws):
            return code, zh
    return "other", "消息"


def _groups(p) -> set[str]:
    return {GROUP[x] for x in p.positions if x in GROUP}


def analyze(b, articles: list[dict], limit: int = 30) -> list[dict]:
    by_name = {}
    for k, p in b.players.items():
        by_name.setdefault(norm_name(p.name), k)
    full_names = sorted(((p.name, k) for k, p in b.players.items() if len(p.name) > 5), key=lambda x: -len(x[0]))
    fa = set(b.fa_keys)
    rostered = set(b.rostered_keys())
    opp = b.my_matchup.opponent(b.me) if b.my_matchup else None
    mine = {s.player_key for s in b.rosters.get(b.me, [])}
    out = []
    for a in articles[:80]:
        text = f"{a.get('headline', '')} {a.get('description', '')}"
        keys = []
        for nm in a.get("athletes", []):
            k = by_name.get(norm_name(nm))
            if k and k not in keys:
                keys.append(k)
        if not keys:
            for nm, k in full_names:
                if re.search(r"\b" + re.escape(nm) + r"\b", text) and k not in keys:
                    keys.append(k)
                if len(keys) >= 3:
                    break
        if not keys:
            continue
        code, zh = classify(text)
        impacts, rel, benefit, mine_hit = [], 0, [], []
        for k in keys:
            p = b.players[k]
            owner = b.owner_of(k)
            who = "你的球員" if k in mine else ("對手的球員" if owner == opp else (b.team_name(owner) if owner else "自由球員"))
            rel = max(rel, 3 if k in mine else (2 if owner == opp else (1 if k in fa else 0)))
            if k in mine:
                mine_hit.append(k)
            if code in ("out", "trade", "susp"):
                mates = [k2 for k2, p2 in b.players.items() if p2.team == p.team and k2 != k and k2 in fa
                         and _groups(p2) & _groups(p) and b.long_values.get(k2, -9) > -4]
                mates.sort(key=lambda k2: -b.long_values.get(k2, -9))
                if mates:
                    benefit.extend(m for m in mates[:2] if m not in benefit)
                    names = "、".join(b.players[m].name for m in mates[:2])
                    impacts.append(f"{p.name}（{who}）出狀況，同隊同位置的自由球員 {names} 上場時間可能變多")
                    if mates[0] in fa:
                        rel = max(rel, 1)
                elif k in mine:
                    impacts.append(f"{p.name} 是你的球員，留意他的出賽狀況")
            elif code == "return":
                if k in fa:
                    impacts.append(f"{p.name} 是自由球員，復出後可以考慮撿")
                elif k in mine:
                    impacts.append(f"你的 {p.name} 回來了，記得排回先發")
            elif code == "role" and k in fa:
                impacts.append(f"{p.name} 角色可能變重要，是自由球員")
            elif code == "role" and k in rostered:
                impacts.append(f"{p.name}（{who}）角色變化")
        out.append({"headline": a.get("headline", ""), "description": a.get("description", ""),
                    "published": a.get("published"), "link": a.get("link", ""), "kind": code, "kind_zh": zh,
                    "tone": TONE.get(code, ""), "keys": keys, "impacts": impacts, "relevance": rel,
                    "benefit": benefit, "mine": mine_hit})
    out.sort(key=lambda x: (-(x["relevance"] >= 1), -(x["published"].timestamp() if x["published"] else 0)))
    return out[:limit]
