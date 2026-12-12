"""AI 教練與新聞翻譯（選用）：在 Secrets 設定 ANTHROPIC_API_KEY 才會啟用。"""
from __future__ import annotations

import requests

from fantasy.config import AI

API = "https://api.anthropic.com/v1/messages"
SYSTEM = ("你是包子的 Yahoo Fantasy NBA（H2H 類別制）顧問。只根據提供的聯盟數據回答，數字要具體，"
          "用繁體中文、口語、簡短，先講結論再講理由。不知道的就說不知道，不要編造球員或數據。")


class AIError(Exception):
    pass


def chat(key: str, messages: list[dict], system: str = SYSTEM, model: str | None = None,
         max_tokens: int = 900) -> str:
    r = requests.post(API, timeout=60, headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                                "content-type": "application/json"},
                      json={"model": model or AI.model, "max_tokens": max_tokens, "system": system,
                            "messages": messages})
    if r.status_code != 200:
        raise AIError(f"{r.status_code}: {r.text[:200]}")
    data = r.json()
    return "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")


def coach_context(an) -> str:
    b = an.b
    lg = b.league
    lines = [f"聯盟：{lg.name}，{lg.num_teams} 隊，類別：{'、'.join(c.abbr for c in lg.categories)}，第 {lg.current_week} 週。",
             f"我的隊伍：{b.team_name(b.me)}。"]
    mp = an.my_proj()
    if mp:
        lines.append(f"本週對手：{b.team_name(mp.opp)}，目前比分 {'-'.join(map(str, mp.cur_score))}，"
                     f"預估 {mp.exp_w:.1f}:{mp.exp_l:.1f}，勝率 {mp.p_win * 100:.0f}%。")
        lines.append("各類別（我預估/對手預估/我贏的機率）：" + "；".join(
            f"{r['cat'].abbr} {r['proj_me']:.3g}/{r['proj_opp']:.3g}/{r['pw'] * 100:.0f}%"
            for r in mp.rows if r["proj_me"] is not None and r["proj_opp"] is not None))
    roster = []
    for s in b.rosters.get(b.me, []):
        p = b.players.get(s.player_key)
        if p:
            roster.append(f"{p.name}({p.team},{p.display_pos},{s.slot}{',' + p.status if p.status else ''},"
                          f"價值{b.long_values.get(s.player_key, 0):+.1f})")
    lines.append("我的陣容：" + "、".join(roster))
    _, recs = an.recommendations(True)
    if recs:
        lines.append("自由球員推薦（本週多拿類別）：" + "、".join(
            f"{b.players[r['add']].name} 丟 {b.players[r['drop']].name} {r['delta']:+.2f}" for r in recs[:5]))
    lines.append("今日行動：" + "；".join(f"{a['title']}（{a['detail']}）" for a in an.actions(True)))
    return "\n".join(lines)


def translate_news(key: str, items: list[dict]) -> list[str]:
    if not items:
        return []
    text = "\n".join(f"{i + 1}. {x['headline']} — {x['description'][:200]}" for i, x in enumerate(items))
    out = chat(key, [{"role": "user", "content": "把下面每則 NBA 新聞各翻成一行繁體中文重點（20 字內），"
                                                 "照編號輸出，每行格式「編號. 內容」：\n" + text}],
               system="你是 NBA 新聞編輯，用繁體中文。", max_tokens=700)
    lines = {}
    for ln in out.splitlines():
        ln = ln.strip()
        if "." in ln and ln.split(".", 1)[0].isdigit():
            lines[int(ln.split(".", 1)[0])] = ln.split(".", 1)[1].strip()
    return [lines.get(i + 1, "") for i in range(len(items))]
