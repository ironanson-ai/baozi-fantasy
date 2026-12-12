"""雷達：被丟球員、賣高買低。"""
from __future__ import annotations

import streamlit as st

from fantasy.analysis import ai
from fantasy.ui import components as C
from fantasy.ui.runtime import ai_key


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
    C.tiles([("被丟", f"{len(rows)} 人", f"最近 {days} 天"),
             ("值得搶", f"{len(hot)} 人", "比你最弱的人好", "good" if hot else ""),
             ("你最弱", weakest.name.split()[-1] if weakest else "–", "名單上整季價值最低")])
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
            pills.append(("🔥 比你最弱的人好", "good"))
        if p and p.status:
            pills.append((C.status_zh(p.status), "bad"))
        sub = f"{C.esc(b.team_name(r['by']))} 在 {C.ago(r['ts'], b.now)}丟掉"
        if r.get("recent_rank"):
            sub += f"　近況約第 {r['recent_rank']} 名"
        if p and p.percent_owned is not None:
            sub += f"　持有率 {p.percent_owned:.0f}%"
        items.append({"p": p, "title": None if p else r["name"], "pills": pills, "sub": sub,
                      "right": f"#{r['rank']}" if r["rank"] else "–", "right_sub": "整季排名",
                      "right_tone": "good" if r["hot"] else ""})
    C.player_rows(items)
    C.note("排名是在全聯盟已簽球員中的整季價值名次。想要手機推播：照說明文件設定 GitHub 自動檢查。")


def _luck_items(lst, b, show_owner):
    items = []
    for r in lst:
        parts = [f"FG% <b>{r['fg_r']:.3f}</b>（平常 {r['fg_b']:.3f}）".replace("0.", ".")]
        if r.get("ft_r") is not None and r.get("ft_b") is not None and abs(r["ft_r"] - r["ft_b"]) >= 0.025:
            parts.append(f"FT% <b>{r['ft_r']:.3f}</b>（平常 {r['ft_b']:.3f}）".replace("0.", "."))
        parts.append(f"出手 {r['vol'] * 100:+.0f}%")
        sub = "　".join(parts) + f"<br>💪 角色 {r['role']:+.1f}"
        if show_owner:
            sub = f"{C.esc(b.team_name(r['owner']) if r['owner'] else '自由球員')}　" + sub
        items.append({"p": r["player"], "sub": sub, "right": C.signed(r["luck"]), "right_sub": "🎲 手感",
                      "right_tone": "good" if r["luck"] > 0 else "bad"})
    return items


def tab_luck(an):
    b = an.b
    C.note("比較近 30 天和平常（本季＋上一季）的命中率。🎲 手感：命中率帶來的價值，大多會回到平常水準；"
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
    C.note("Yahoo 持有率最近上升最多的自由球員：通常是有人受傷、角色變重要，大家正在搶。")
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
        sub = f"持有率 {r['owned']:.0f}%" if r.get("owned") is not None else ""
        if r.get("value") is not None:
            sub += f"　整季價值 {r['value']:+.1f}"
        if r.get("recent") is not None:
            sub += f"　近況 {r['recent']:+.1f}"
        items.append({"p": p, "pills": pills, "sub": sub, "right": f"+{r['delta']:.0f}%", "right_sub": "持有率變化",
                      "right_tone": "good"})
    C.player_rows(items)


def tab_news(an):
    b = an.b
    with st.spinner("讀取 NBA 新聞…"):
        items = an.news()
    C.note("ESPN 最新消息，只列跟你聯盟球員有關的；同隊同位置的自由球員會標出來，傷病和交易常常是撿人的機會。")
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
    rows = []
    for x in items:
        p = b.players.get(x["keys"][0]) if x["keys"] else None
        head = zh.get(x["headline"]) or x["headline"]
        when = C.ago(x["published"], b.now) if x.get("published") else ""
        sub = (f'<span class="bz-fresh">{when}</span>　' if when else "") + C.esc(head)
        if x["impacts"]:
            sub += "<br>" + "<br>".join("👉 " + C.esc(t) for t in x["impacts"][:2])
        rows.append({"p": p, "pills": [(x["kind_zh"], x["tone"])] + ([("與你有關", "accent")] if x["relevance"] >= 2 else []),
                     "sub": sub})
    C.player_rows(rows)


def render(an):
    t1, t2, t3, t4 = st.tabs(["被丟球員", "熱門搶人", "賣高買低", "新聞"])
    with t1:
        tab_drops(an)
    with t2:
        tab_hot(an)
    with t3:
        tab_luck(an)
    with t4:
        tab_news(an)
