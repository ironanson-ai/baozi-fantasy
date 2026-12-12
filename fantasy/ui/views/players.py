"""球員：簽誰、搶人、傷兵、新聞、手感。"""
from __future__ import annotations

import streamlit as st

from fantasy.analysis import recommend
from fantasy.config import TH
from fantasy.ui import components as C
from fantasy.ui.views import injury, radar

SUBS = ["簽誰", "搶人", "傷兵", "新聞", "手感"]


def _name_html(b, k, cls: str) -> str:
    p = b.players.get(k)
    if not p:
        return '<span class="out">?</span>'
    return f'{C.avatar(p.name, p.team, p.image)}<span class="{cls}">{C.esc(p.name)}</span>'


def tab_sign(an, add_today: bool):
    b = an.b
    left = an.adds_left()
    with st.spinner("試算每位自由球員…"):
        _, rows = an.recommendations(add_today)
    good = [r for r in rows if r["delta"] > TH.fa_min_gain]
    tone = "bad" if left == 0 else ("warn" if left == 1 else "")
    best = max((r["dwin"] for r in good), default=None)
    C.tiles([("還能簽", "–" if left is None else f"{left}", f"上限 {b.league.max_weekly_adds}" if b.league.max_weekly_adds else "沒有上限", tone),
             ("值得簽", f"{len(good)}", "人"),
             ("勝率最多", f"{best * 100:+.0f}%" if best is not None else "–", "", "good" if good else "")])
    if left == 0:
        C.note("這週不能再簽人了，下面的推薦給下週參考。", show=True)

    sp = an.stream_plan(add_today)
    if sp and sp.get("steps"):
        C.section("串流規劃", "照這個順序簽，剩下的日子能上場的人最多。綠點是新簽的人能打的場次。",
                  right=f'<span class="bz-pill good">勝率 {sp["dwin"] * 100:+.0f}%</span>')
        items = []
        for x in sp["steps"]:
            own = b.fa_own.get(x["add"])
            items.append({"date": f"{x['from'].month}/{x['from'].day}", "wd": "週" + "一二三四五六日"[x["from"].weekday()],
                          "add": b.players.get(x["add"]), "drop": b.players.get(x["drop"]), "games": x["games"],
                          "waiver": bool(own and own.type == "waivers")})
        C.steps(items)
    else:
        C.section("串流規劃")
        C.empty((sp or {}).get("reason", "目前沒有值得做的串流"))

    C.section("推薦簽下", "右邊是簽了之後本週勝率會變多少；灰色小頭像是要換掉的人。")
    if b.ctx.lineup_mode == "weekly":
        C.note("每週固定陣容：新簽的人本週無法上場，請看下面的長期推薦。", show=True)
    if not good:
        C.empty("目前沒有能明顯提高本週勝率的自由球員")
    items = []
    for r in good[:8]:
        p, d = b.players.get(r["add"]), b.players.get(r["drop"])
        pills = []
        ups = [a for a, x, y, _ in r["changes"] if y > x][:3]
        if ups:
            pills.append(("補 " + "、".join(ups), "good"))
        if r["waiver"]:
            pills.append((f"waiver，{C.d_tw(r['from'])} 起", "warn"))
        if r["long"] > 0.5:
            pills.append(("長期也更好", "info"))
        elif r["long"] < -1:
            pills.append(("短期串流", ""))
        if p and p.status:
            pills.append((C.status_zh(p.status), "bad"))
        items.append({"p": p, "pills": pills, "sub": f'{C.face(d, "−", "bad", True, small=True)} '
                      f'<span style="color:#8B93A3">{C.esc(d.name.split()[-1] if d else "?")}</span>',
                      "right": f"{r['dwin'] * 100:+.0f}%", "right_sub": "勝率", "right_tone": "good"})
    C.player_rows(items)

    nw = an.next_week()
    if nw and nw["fa"]:
        C.section("下週賽程多", f"第 {nw['week']} 週（{nw['start'].month}/{nw['start'].day}–{nw['end'].month}/{nw['end'].day}）"
                  f"比賽場次最多的自由球員。你的球員下週共 {nw['mine']} 場。")
        C.player_rows([{"p": b.players.get(k), "sub": C.dots(g, 5, "good" if g >= 4 else "warn"),
                        "right": f"{g}", "right_sub": "場", "right_tone": "good" if g >= 4 else ""}
                       for k, g in nw["fa"][:6]])
    lt = an.long_term()
    if lt:
        C.section("長期值得換", "不看本週，整季比你名單上最弱的人好")
        C.player_rows([{"p": b.players.get(r["add"]), "sub": f'{C.face(b.players.get(r["drop"]), "−", "bad", True, small=True)} '
                        f'<span style="color:#8B93A3">{C.esc(b.players[r["drop"]].name.split()[-1])}</span>'}
                       for r in lt[:6]])

    with st.expander("自己試試換人", icon=":material/science:"):
        fa_opts = [k for k in b.fa_keys if k in b.rates][:60]
        my = [s.player_key for s in b.rosters.get(b.me, []) if not s.on_il]
        if not fa_opts or not my:
            C.empty("沒有可以模擬的球員")
            return
        add_k = st.selectbox("簽進", fa_opts, format_func=lambda k: C.player_label(b.players.get(k)), key="sim_add")
        drop_k = st.selectbox("換掉", my, format_func=lambda k: C.player_label(b.players.get(k)), key="sim_drop",
                              index=len(my) - 1)
        b0, b1 = recommend.simulate_swap(b, add_k, drop_k, add_today, an.my_proj())
        C.tiles([("本週勝率", C.pct(b1.p_win), f"原本 {C.pct(b0.p_win)}", "good" if b1.p_win >= b0.p_win else "bad"),
                 ("預估比分", f"{b1.proj_score[0]}:{b1.proj_score[1]}", f"原本 {b0.proj_score[0]}:{b0.proj_score[1]}"),
                 ("類別", f"{b1.exp_w - b0.exp_w:+.1f}", "多拿幾項")])
        C.cat_rows(b1.rows, "換後", "對手", show_current=False, summary=False)


def tab_grab(an):
    C.section("剛被丟的球員", "比你名單最弱的人好的會標 🔥，趁早搶")
    radar.tab_drops(an)
    C.section("持有率暴漲", "大家正在搶的自由球員，通常是有人受傷或角色變重要")
    radar.tab_hot(an)


def render(an, add_today: bool):
    sub = C.subnav("球員", SUBS)
    if sub == "簽誰":
        if not an.ready:
            st.error("NBA 賽程讀取失敗，暫時無法試算。")
            return
        tab_sign(an, add_today)
    elif sub == "搶人":
        tab_grab(an)
    elif sub == "傷兵":
        injury.render(an)
    elif sub == "新聞":
        radar.tab_news(an)
    else:
        radar.tab_luck(an)
