"""聯盟：週報、上週複盤、紀錄榜、經理側寫。"""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st

from fantasy.ui import components as C


def tab_report(an):
    lg = an.league
    done = [w for w in range(lg.start_week, lg.current_week) if w in lg.weeks]
    if not done:
        C.empty("第一週還沒打完，下週一就有週報了")
        return
    w = st.selectbox("哪一週", list(reversed(done)), format_func=lambda x: f"第 {x} 週", key="rep_week")
    with st.spinner("整理戰報…"):
        rep = an.report(w)
    if not rep:
        st.error(f"第 {w} 週的資料讀取失敗，可以到「更多 → 檢查」看原因。")
        return
    body = [f"<h4>{C.esc(rep['title'])}</h4>"]
    for h, lines in rep["sections"]:
        body.append(f"<h4>{C.esc(h)}</h4>")
        body += [f"<p>{C.esc(x)}</p>" for x in lines]
    C.md(f'<div class="bz-card bz-report">{"".join(body)}</div>')
    text = rep["text"]
    url = "https://line.me/R/share?text=" + quote(text)
    if len(url) > 7500:
        url = "https://line.me/R/share?text=" + quote("\n".join(text.split("\n")[:24]) + "\n…完整版請看 App")
    st.link_button("💬 分享到 LINE", url, use_container_width=True, type="primary")
    with st.expander("複製文字"):
        st.code(text, language=None, wrap_lines=True)


def tab_review(an):
    b = an.b
    with st.spinner("讀取上週每天的陣容…"):
        rv = an.review()
    if not rv:
        C.empty("還沒有上週的資料")
        return
    w, l, t = rv["score"]
    res = "贏" if w > l else ("輸" if l > w else "平")
    tone = {"贏": "good", "輸": "bad", "平": "warn"}[res]
    ms, os_ = rv["started"]
    mb, ob = rv["benched"]
    C.tiles([(f"第 {rv['week']} 週", f"{res} {w}-{l}-{t}", f"對 {b.team_name(rv['opp'])[:6]}", tone),
             ("上場場次", f"{ms if ms >= 0 else '–'} vs {os_ if os_ >= 0 else '–'}", "我 vs 對手",
              "good" if ms >= os_ else "bad"),
             ("坐板凳浪費", f"{mb if mb >= 0 else '–'} 場", f"對手 {ob if ob >= 0 else '–'} 場", "bad" if mb > 0 else "good")])
    rows = []
    for r in rv["rows"]:
        c = r["cat"]
        pill = {"win": ("贏", "good"), "loss": ("輸", "bad"), "tie": ("平", "warn")}[r["result"]]
        close = " ⚡" if r["close"] else ""
        rows.append([f"<b>{C.esc(c.abbr)}</b>", C.esc(C.catv(c, r["me"])), C.esc(C.catv(c, r["opp"])),
                     C.pill(pill[0] + close, pill[1])])
    C.section("各類別結果", "⚡ 代表差距很小")
    C.table(["類別", "我", "對手", "結果"], rows, ["l", "r", "r", "c"], raw=True)
    if rv["benched_who"]:
        C.section("可惜坐板凳的人", "那天先發還有空位，他有比賽卻沒排上")
        C.player_rows([{"p": b.players.get(k), "right": f"{n} 場", "right_sub": "有比賽沒上", "right_tone": "bad"}
                       for k, n in sorted(rv["benched_who"].items(), key=lambda x: -x[1]) if k in b.players])
    C.section("這週可以改進")
    if rv["tips"]:
        C.actions([{"icon": "💡", "tone": "info", "title": t, "detail": ""} for t in rv["tips"]])
    else:
        C.actions([{"icon": "✅", "tone": "good", "title": "上週陣容排得很好", "detail": "沒有浪費的場次，也沒有差一點就贏的類別"}])


def tab_records(an):
    b = an.b
    with st.spinner("讀取已結束的週次…"):
        rc = an.records()
    if not rc or not rc.get("best"):
        C.empty("還沒有已結束的週次")
        return
    C.section("單週紀錄", "本季每個類別最好的一週")
    items = []
    for a, r in rc["best"].items():
        c = r["cat"]
        team = b.teams.get(r["team"])
        items.append({"title": b.team_name(r["team"]), "badge": a, "badge_color": "#E8833A",
                      "sub": f"第 {r['week']} 週", "right": C.catv(c, r["value"]), "right_sub": c.zh})
    C.player_rows(items)
    C.section("成就徽章")
    items = []
    for t, badges in sorted(rc["badges"].items(), key=lambda x: -len(x[1])):
        if not badges:
            continue
        team = b.teams.get(t)
        items.append({"title": b.team_name(t), "avatar_html": C.avatar(b.team_name(t), t, team.logo if team else ""),
                      "sub": "　".join(f"{e} {C.esc(x)}" for e, x in badges)})
    if items:
        C.player_rows(items)
    else:
        C.empty("還沒有人拿到徽章")
    st_ = rc["streaks"]
    C.section("連勝與類別勝場")
    rows = []
    for t in sorted(st_, key=lambda t: -st_[t]["cat_wins"]):
        rows.append([C.esc(b.team_name(t)), str(st_[t]["cat_wins"]), str(st_[t]["current"]), str(st_[t]["longest"])])
    C.table(["隊伍", "類別勝", "目前連勝", "最長連勝"], rows, ["l", "r", "r", "r"], raw=True,
            row_class=["me" if t == b.me else "" for t in sorted(st_, key=lambda t: -st_[t]["cat_wins"])])


def tab_managers(an):
    b = an.b
    C.note("從最近的換人紀錄看每位經理的習慣。很久沒動的隊伍，通常是談交易的好對象。")
    items = []
    for m in an.managers():
        t = b.teams.get(m["team"])
        last = f"上次操作 {C.ago(m['last'], b.now)}" if m["last"] else "最近沒有操作紀錄"
        peak = f"　常在 {m['peak_hour']} 點左右操作" if m["peak_hour"] is not None else ""
        items.append({"title": b.team_name(m["team"]) + (" ⭐" if m["team"] == b.me else ""),
                      "avatar_html": C.avatar(b.team_name(m["team"]), m["team"], t.logo if t else ""),
                      "pills": [(m["style"], m["tone"])] + ([(f"經理 {t.manager}", "")] if t and t.manager else []),
                      "sub": last + peak, "right": f"{m['adds14']}", "right_sub": "14 天簽人"})
    C.player_rows(items)


def render(an):
    t1, t2, t3, t4 = st.tabs(["週報", "上週複盤", "紀錄榜", "經理側寫"])
    with t1:
        tab_report(an)
    with t2:
        tab_review(an)
    with t3:
        tab_records(an)
    with t4:
        tab_managers(an)
