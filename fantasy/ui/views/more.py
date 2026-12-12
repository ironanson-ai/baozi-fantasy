"""更多：我的賽季、選秀、AI 教練、小工具、檢查。"""
from __future__ import annotations

import os

import streamlit as st

from fantasy.analysis import ai
from fantasy.analysis import draft as D
from fantasy.ui import cards, components as C
from fantasy.ui.runtime import ai_key, ai_model, secret
from fantasy.ui.views import check, league, season

POS = {"全部": None, "後衛": {"PG", "SG", "G"}, "前鋒": {"SF", "PF", "F"}, "中鋒": {"C"}}


def tab_draft(an):
    b = an.b
    lg = b.league
    status = an.draft_status()
    cats = [c.abbr for c in lg.categories]
    punts = tuple(sorted(st.multiselect("放棄的類別（punt）", cats, key="dr_punt", placeholder="不放棄任何類別",
                                        help="選了就不算這些類別，排名會改成適合這個策略的順序")))
    with st.spinner("整理球員池和 ADP…"):
        ranked = an.draft_rankings(punts)
        adp = an.adp()
    if not ranked:
        C.empty("讀不到選秀球員池")
        return
    mode = st.segmented_control("模式", ["排名", "選秀現場"], default="排名", key="dr_mode") or "排名"
    if mode == "排名":
        pos = st.segmented_control("位置", list(POS), default="全部", key="dr_pos") or "全部"
        items = []
        for r in ranked:
            p = b.players.get(r["key"])
            if not p or (POS[pos] and not (set(p.positions) & POS[pos])):
                continue
            a = adp.get(r["key"], {}).get("adp")
            pills = []
            if a and a - r["rank"] >= 15:
                pills.append((f"被低估 ADP {a:.0f}", "good"))
            elif a and r["rank"] - a >= 15:
                pills.append((f"被高估 ADP {a:.0f}", "bad"))
            elif a:
                pills.append((f"ADP {a:.0f}", ""))
            top = sorted(r["z"].items(), key=lambda x: -x[1])[:3]
            items.append({"p": p, "pills": pills, "sub": "強項 " + "、".join(k for k, v in top if v > 0),
                          "right": f"#{r['rank']}", "right_sub": f"價值 {r['value']:+.1f}"})
            if len(items) >= 40:
                break
        C.note(f"依你聯盟的 {len(cats) - len(punts)} 個類別排名" + (f"（放棄 {'、'.join(punts)}）" if punts else "")
               + "。ADP 是 Yahoo 所有聯盟的平均選秀順位。")
        C.player_rows(items)
        return
    picks = an.draft_results()
    live = bool(picks) and status != "postdraft"
    n = lg.num_teams
    if live:
        for p in picks:
            p["mine"] = p["team"] == b.me
        mine_first = next((p for p in picks if p["mine"] and p["round"] == 1), None)
        slot = mine_first["pick"] if mine_first else st.number_input("我的選秀順位", 1, n, 1, key="dr_slot")
        C.note("選秀進行中：每次打開都會讀最新的選秀結果。", show=True)
    else:
        C.note("現在不是選秀期間，用模擬選秀練習：別隊照 ADP 選、你照這裡的排名選。")
        c1, c2 = st.columns(2)
        slot = c1.number_input("我的順位", 1, n, min(4, n), key="dr_slot")
        upto = c2.number_input("模擬到第幾順位", 0, n * 12, n * 2 + 5, key="dr_upto")
        picks = D.mock_picks(b, ranked, adp, int(slot), int(upto))
    bd = D.board(b, ranked, adp, picks, int(slot), punts=set(punts))
    C.tiles([("目前", f"第 {bd['current']} 順位", f"剩 {bd['available']} 人"),
             ("你下一手", f"#{bd['next']}" if bd["next"] else "–", ""),
             ("再下一手", f"#{bd['after']}" if bd["after"] else "–", "")])
    if bd["need"]:
        C.md("".join(C.pill(f"需要 {x}", "warn") for x in bd["need"]))
    items = []
    for r in bd["recs"][:10]:
        p = b.players.get(r["key"])
        sv, reach = r["survive"], r.get("reach", 1.0)
        if reach < 0.3:
            tag = ("可能輪不到你", "")
        elif sv < 0.35:
            tag = ("這一手就要拿", "bad")
        elif sv > 0.7:
            tag = ("下一手可能還在", "good")
        else:
            tag = ("有點危險", "warn")
        sub = f"ADP {r['adp']:.0f}　" if r.get("adp") else ""
        sub += f"輪到你時還在 {reach * 100:.0f}%　撐到下一手 {sv * 100:.0f}%"
        if r["bonus"] > 0.05:
            sub += "　補你的弱項"
        items.append({"p": p, "pills": [tag], "sub": sub, "right": f"{r['score']:+.1f}", "right_sub": "推薦分數"})
    C.section("推薦這一手")
    C.player_rows(items)
    mine = [p for p in picks if p.get("mine")]
    if mine:
        C.section("你已經選的人")
        C.player_rows([{"p": b.players.get(p["player"]), "badge": f"R{p['round']}", "badge_color": "#94A3B8",
                        "sub": f"第 {p['pick']} 順位"} for p in mine])


def tab_coach(an):
    key = ai_key()
    if not key:
        C.card("AI 教練還沒啟用", [
            "在 Streamlit 的 Secrets 加一行 <code>ANTHROPIC_API_KEY = \"你的金鑰\"</code> 就能用。",
            "金鑰到 Claude 開發者平台（console.anthropic.com）申請；費用依使用量計算。",
            "啟用後可以直接問：「這週要簽誰？」「我該放棄哪個類別？」「要怎麼贏這週？」，"
            "AI 會讀你聯盟現在的數據回答。新聞分頁也會多一個「翻成中文重點」的按鈕。"])
        return
    hist = st.session_state.setdefault("coach", [])
    C.note("AI 會讀你聯盟現在的數據（本週對戰、陣容、推薦、今日行動）再回答。")
    quick = st.segmented_control("快速提問", ["這週要簽誰？", "怎麼贏這週？", "該放棄哪個類別？"], key="coach_q")
    for m in hist:
        with st.chat_message("user" if m["role"] == "user" else "assistant"):
            st.markdown(m["content"])
    q = st.chat_input("問 AI 教練…") or quick
    if q and (not hist or hist[-1].get("content") != q):
        hist.append({"role": "user", "content": q})
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
            with st.spinner("思考中…"):
                try:
                    ans = ai.chat(key, hist[-10:], system=ai.SYSTEM + "\n\n聯盟數據：\n" + ai.coach_context(an),
                                  model=ai_model())
                except ai.AIError as e:
                    ans = f"AI 回覆失敗：{e}"
            st.markdown(ans)
        hist.append({"role": "assistant", "content": ans})
    if hist and st.button("清除對話", key="coach_clear"):
        st.session_state["coach"] = []
        st.rerun()


def tab_cards(an):
    """所有分享圖卡集中在這裡。"""
    b, lg = an.b, an.league
    C.section("分享圖卡", "做成一張圖，手機長按就能存起來或直接分享到 LINE 群組。各畫面上也有一樣的按鈕。")
    if not an.ready:
        C.empty("NBA 賽程讀取失敗，暫時無法產生圖卡")
        return
    opp = b.my_matchup.opponent(b.me) if b.my_matchup else None
    items = [("本週戰況", "目前比分、各類別、你的勝率", "hub_matchup", lambda: cards.matchup_card(b, an),
              f"week{lg.current_week}-matchup.png"),
             ("戰力排名", "全聯盟戰力、戰績、季後賽機率", "hub_power",
              lambda: (an.season_sim(), cards.power_card(b, an))[1], f"week{lg.current_week}-power.png")]
    last = lg.current_week - 1
    if last >= lg.start_week and last in lg.weeks:
        items.append(("上週戰報", f"第 {last} 週的戰果、獎項、類別王", "hub_report",
                      lambda: cards.report_card(b, an.report(last)), f"week{last}-report.png"))
    items.append(("下週預告", "下週對手、勝率、每天場次、該補誰", "hub_preview",
                  lambda: cards.preview_card(b, an.preview(), an.standings()), f"week{lg.current_week + 1}-preview.png"))
    if opp:
        from fantasy.analysis import scout as S
        items.append(("對手球探", f"{b.team_name(opp)} 的球探報告", "hub_scout",
                      lambda: (lambda r: cards.scout_card(b, r, S.insights(b, r)))(an.scout(opp)), "scout-opponent.png"))
    icons = {"hub_matchup": "scoreboard", "hub_power": "leaderboard", "hub_report": "newspaper",
             "hub_preview": "event_upcoming", "hub_scout": "person_search"}
    for title, sub, key, build, fname in items:
        C.share_row(title, sub, icons.get(key, "image"), key, build, fname)
    C.note("交易提案的圖卡在「對戰 → 交易評估」，選好要換的人之後最下面就有。")


def tab_widget(an):
    tab_cards(an)
    C.section("iPhone 小工具與 Siri")
    C.note("設定好「被丟球員推播」後（說明文件），GitHub 每 30 分鐘也會把本週比分送到一個狀態頻道，"
           "iPhone 桌面小工具和 Siri 都從那裡讀。")
    topic = st.text_input("你的 ntfy 主題名稱", value=secret("NTFY_TOPIC"), placeholder="例如 baozi-radar-7f3k9",
                          key="w_topic").strip()
    status = f"{topic}-status" if topic else "你的主題名稱-status"
    C.section("桌面小工具（Scriptable）")
    C.md('<div class="bz-card"><div class="sub">1. App Store 安裝免費的 <b>Scriptable</b>。<br>'
         '2. 打開 Scriptable → 右上角「＋」→ 把下面整段貼上 → 名稱改成「包子 Fantasy」。<br>'
         '3. 回到桌面長按 → 左上角「＋」→ 找 Scriptable → 加小尺寸 → 長按小工具 → 編輯 → Script 選「包子 Fantasy」。</div></div>')
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                        "tools", "scriptable_widget.js")
    try:
        code = open(path, encoding="utf-8").read().replace('"你的主題名稱-status"', f'"{status}"')
    except OSError:
        code = "// 找不到 tools/scriptable_widget.js"
    st.code(code, language="javascript")
    C.section("Siri 捷徑：「嘿 Siri，包子戰況」")
    C.md(f'<div class="bz-card"><div class="sub">打開「捷徑」App → 新增捷徑，依序加入這 6 個動作：<br>'
         f'1. <b>取得 URL 內容</b>：<code>https://ntfy.sh/{C.esc(status)}/json?poll=1&since=latest</code><br>'
         f'2. <b>從輸入取得字典</b><br>'
         f'3. <b>取得字典值</b>：鍵「message」<br>'
         f'4. <b>從輸入取得字典</b><br>'
         f'5. <b>取得字典值</b>：鍵「speech」<br>'
         f'6. <b>朗讀文字</b><br>'
         f'把捷徑命名為「包子戰況」，之後說「嘿 Siri，包子戰況」就會念出比分、勝率和最重要的提醒。</div></div>')


def tab_season(an):
    if not an.ready:
        st.error("NBA 賽程讀取失敗，整季預估暫時無法使用。")
        return
    with st.spinner("讀取整季的每週對戰…"):
        an.scoreboards()
    C.section("每週對手", "已經打完的結果，和之後每一週的勝率")
    season.tab_weeks(an)
    C.section("上週複盤", "上週輸在哪、浪費了幾場")
    league.tab_review(an)
    C.section("季後賽賽程", "你的球員在季後賽週有幾場比賽")
    season.tab_playoffs(an)


def render(an, secrets_info: dict, settings=None):
    sub = C.subnav("更多", ["賽程", "選秀", "AI 教練", "小工具", "設定", "檢查"])
    if sub == "賽程":
        tab_season(an)
    elif sub == "選秀":
        tab_draft(an)
    elif sub == "AI 教練":
        tab_coach(an)
    elif sub == "小工具":
        tab_widget(an)
    elif sub == "設定":
        if settings:
            settings()
    else:
        check.render(an, secrets_info)
