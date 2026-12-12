"""雷達：被丟球員、賣高買低。"""
from __future__ import annotations

import re

import streamlit as st

from fantasy.analysis import ai
from fantasy.ui import components as C
from fantasy.ui.runtime import ai_key


INJ_ZH = {"out": "缺陣", "day-to-day": "每日觀察", "questionable": "出賽成疑", "doubtful": "可能缺陣",
          "probable": "可能出賽", "available": "可以上場", "suspended": "禁賽"}


def tab_drops(an):
    b = an.b
    days = st.segmented_control("看最近幾天", [1, 2, 3, 5, 7], default=3, format_func=lambda d: f"{d} 天",
                                key="drop_days") or 3
    with st.spinner("讀取聯盟異動…"):
        res = an.drop_radar(float(days))
    rows = res["rows"]
    if not rows:
        C.empty(f"最近 {days} 天沒有人被丟")
        return
    weakest = b.players.get(res["weakest"]) if res.get("weakest") else None
    hot = [r for r in rows if r["hot"]]
    C.tiles([("被丟", f"{len(rows)}", f"最近 {days} 天"),
             ("🔥 值得搶", f"{len(hot)}", "比你最弱的好", "good" if hot else ""),
             ("你最弱", weakest.name.split()[-1] if weakest else "–", "")])
    items = []
    for r in rows:
        p = r["player"]
        pills = []
        if r["status"] == "waivers":
            pills.append((f"waiver 到 {C.d_tw(r['waiver_date'])}", "warn"))
        elif r["status"] == "fa":
            pills.append(("現在就能簽", "good"))
        else:
            pills.append((f"已被 {b.team_name(r['picked_by'])} 撿走", "bad"))
        if r["hot"]:
            pills.insert(0, ("🔥", "good"))
        if p and p.status:
            pills.append((C.status_zh(p.status), "bad"))
        tm = b.teams.get(r["by"])
        sub = (f'<span class="bz-face sm">{C.avatar(b.team_name(r["by"]), r["by"], tm.logo if tm else "")}</span> '
               f'<span class="bz-fresh">⏱ {C.ago(r["ts"], b.now)}</span>')
        items.append({"p": p, "title": None if p else r["name"], "pills": pills, "sub": sub,
                      "right": f"#{r['rank']}" if r["rank"] else "–", "right_sub": "整季排名",
                      "right_tone": "good" if r["hot"] else ""})
    C.player_rows(items)
    C.note("🔥 代表比你名單上最弱的人好。左下小圖是丟掉他的隊伍。右邊是整季價值在全聯盟已簽球員中的名次。")


def _luck_items(lst, b, show_owner):
    items = []
    for r in lst:
        sub = C.cmp_bar("FG%", r["fg_r"], r["fg_b"], 0.35, 0.65)
        if r.get("ft_r") is not None and r.get("ft_b") is not None and abs(r["ft_r"] - r["ft_b"]) >= 0.025:
            sub += C.cmp_bar("FT%", r["ft_r"], r["ft_b"], 0.55, 0.95)
        pills = [(f"出手 {r['vol'] * 100:+.0f}%", "good" if r["vol"] > 0.05 else ("bad" if r["vol"] < -0.05 else "")),
                 (f"💪 {r['role']:+.1f}", "good" if r["role"] > 0 else ("bad" if r["role"] < 0 else ""))]
        if show_owner:
            pills.insert(0, (b.team_name(r["owner"]) if r["owner"] else "自由球員", "info"))
        items.append({"p": r["player"], "pills": pills, "sub": sub, "right": C.signed(r["luck"]), "right_sub": "🎲 手感",
                      "right_tone": "good" if r["luck"] > 0 else "bad"})
    return items


def tab_luck(an):
    b = an.b
    C.note("色條是近 30 天的命中率，白線是平常（本季＋上一季）。🎲 手感：命中率帶來的價值，大多會回到平常水準；"
           "💪 角色：出手、籃板、助攻等真實的增減，比較能持續。")
    with st.spinner("分析每位球員的手感…"):
        res = an.shooting(with_baseline=True)
    if not res["has_fg"] and not res["has_ft"]:
        C.empty("你的聯盟沒有命中率類別，手感雷達不適用")
        return
    if res["n"] == 0:
        C.empty("還沒有足夠的近 30 天數據（每人至少 5 場）")
        return
    sections = [
        ("🔥 趁高賣", "你的球員：命中率遠高於平常、出手沒增加，之後很可能回落，現在交易價值最高", res["sell"], False),
        ("🧊 別急著丟", "你的球員：只是手感冷，出手量還在，通常會回升", res["hold"], False),
        ("💎 買低目標", "別隊球員：整季價值高但近期手感冷，對方可能便宜賣", res["buy"][:8], True),
        ("📈 真的變強", "自由球員：出手和數據量都變多，角色升級，不只是手感", res["rise"][:8], False),
        ("👀 冷手自由球員", "能力不錯只是手感差，先放觀察名單", res["cold_fa"][:6], False),
    ]
    for title, desc, lst, own in sections:
        C.section(title, desc)
        if lst:
            C.player_rows(_luck_items(lst, b, own))
        else:
            C.empty("目前沒有")


def tab_hot(an):
    b = an.b
    rows = an.hot_pickups()
    if not rows:
        C.empty("最近沒有持有率明顯上升的自由球員")
        return
    items = []
    for r in rows:
        p = b.players.get(r["key"])
        own = b.fa_own.get(r["key"])
        pills = [("waiver", "warn")] if own and own.type == "waivers" else [("現在就能簽", "good")]
        if p and p.status:
            pills.append((C.status_zh(p.status), "bad"))
        sub = C.own_bar(r["owned"], r["delta"]) if r.get("owned") is not None else ""
        items.append({"p": p, "pills": pills, "sub": sub, "right": f"+{r['delta']:.0f}%", "right_sub": "持有率",
                      "right_tone": "good"})
    C.player_rows(items)


def tab_news(an):
    b = an.b
    with st.spinner("讀取 NBA 新聞…"):
        items = an.news()
    C.note("ESPN 最新消息，只列跟你聯盟球員有關的。「受惠」是同隊同位置、可能多打的自由球員，傷病和交易常常是撿人的機會。")
    if not items:
        C.empty("目前沒有跟聯盟球員有關的新聞")
        return
    key = ai_key()
    zh = st.session_state.get("news_zh", {})
    if key and st.button("🤖 用 AI 翻成中文重點", use_container_width=True):
        try:
            with st.spinner("AI 翻譯中…"):
                lines = ai.translate_news(key, items[:15])
            zh = {items[i]["headline"]: ln for i, ln in enumerate(lines) if ln}
            st.session_state["news_zh"] = zh
        except ai.AIError as e:
            st.error(f"AI 翻譯失敗：{e}")
    icons = {"trade": "🔁", "out": "🚑", "return": "✅", "susp": "⛔", "role": "⬆"}
    tones = {"trade": "info", "out": "bad", "return": "good", "susp": "bad", "role": "good"}
    rows = []
    for x in items:
        p = b.players.get(x["keys"][0]) if x["keys"] else None
        head = zh.get(x["headline"]) or x["headline"]
        when = C.ago(x["published"], b.now) if x.get("published") else ""
        m = None if zh.get(x["headline"]) else re.search(r"\(([^)]+)\)\s*([A-Za-z\- ]+)$", head)
        if m and x["kind"] in ("out", "return", "susp"):
            icon, what = C.injury_zh(m.group(1))
            st_zh = INJ_ZH.get(m.group(2).strip().lower(), m.group(2).strip())
            sub = f'<div class="bz-inj">{icon} {C.esc(what)}・<b>{C.esc(st_zh)}</b></div>'
        else:
            sub = f'<div class="bz-clamp">{C.esc(head)}</div>'
        if x.get("benefit"):
            sub += ('<div class="bz-ben">受惠 ' + "".join(
                C.face(b.players.get(k), "↑", "good", small=True) + f'<span>{C.esc(b.players[k].name.split()[-1])}</span>'
                for k in x["benefit"][:2] if k in b.players) + "</div>")
        pills = [(x["kind_zh"], x["tone"])]
        if x.get("mine"):
            pills.append(("你的球員", "accent"))
        elif x["relevance"] >= 2:
            pills.append(("對手", "accent"))
        rows.append({"p": p, "avatar_html": C.face(p, icons.get(x["kind"], "!"), tones.get(x["kind"], "info"), large=False) if p else None,
                     "pills": pills, "sub": sub, "right": when.replace(" 小時前", "h").replace(" 分鐘前", "m").replace(" 天前", "d"),
                     "right_sub": "前"})
    C.player_rows(rows)
