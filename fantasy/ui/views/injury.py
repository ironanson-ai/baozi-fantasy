"""傷兵。"""
from __future__ import annotations

import streamlit as st

from fantasy.core.models import OUT_STATUS, norm_name
from fantasy.ui import components as C

ESPN_ZH = {"out": "缺陣", "day-to-day": "每日觀察", "questionable": "出賽成疑", "doubtful": "可能缺陣",
           "probable": "可能出賽", "suspension": "禁賽"}


def _info(an, k):
    b = an.b
    p = b.players.get(k)
    if not p:
        return None
    inj = b.injuries.get(norm_name(p.name))
    if not p.status and not inj:
        return None
    _, week_end = an.week_window()
    missed = 0
    out_now = (p.status or "").upper() in OUT_STATUS or bool(inj and "out" in inj.status.lower())
    if b.schedule is not None and out_now:
        for g in b.schedule.team_games(p.team, b.today, week_end):
            if inj and inj.return_date and g.date >= inj.return_date:
                continue
            missed += 1
    label = C.status_zh(p.status) if p.status else ESPN_ZH.get((inj.status or "").lower(), inj.status)
    tone = "bad" if out_now else "warn"
    return {"p": p, "label": label, "tone": tone, "inj": inj, "missed": missed,
            "detail": (inj.detail if inj and inj.detail else "") or p.injury_note}


def _rows(an, keys, empty="沒有傷兵 👍", news=True):
    items, comments = [], []
    for k in keys:
        x = _info(an, k)
        if not x:
            continue
        inj = x["inj"]
        sub = C.esc(x["detail"] or "傷勢未說明")
        if inj and inj.return_date:
            sub += f"　預估 {C.d_tw(inj.return_date)} 回歸（{C.esc(inj.return_source)}）"
        items.append({"p": x["p"], "pills": [(x["label"], x["tone"])], "sub": sub,
                      "right": str(x["missed"]) if x["missed"] else "–", "right_sub": "本週缺"})
        if inj and inj.comment:
            comments.append((x["p"].name, inj.comment))
    if not items:
        C.empty(empty)
        return
    C.player_rows(items)
    if news and comments:
        with st.expander("ESPN 最新消息"):
            for n, c in comments:
                C.md(f"<p style='font-size:.85rem'><b>{C.esc(n)}</b>：{C.esc(c)}</p>")


def render(an):
    b = an.b
    me = b.me
    m = b.my_matchup
    opp = m.opponent(me) if m else None
    alerts = []
    for s in b.rosters.get(me, []):
        x = _info(an, s.player_key)
        if x and s.starting and x["missed"]:
            alerts.append({"icon": "🚑", "tone": "bad", "title": f"{x['p'].name} 在先發但{x['label']}",
                           "detail": "建議換成今天有比賽的人"})
    for i in an.lineup_issues():
        if i.get("kind") == "il":
            alerts.append({"icon": "🏥", "tone": "info", "title": f"{i['player'].name} 可以移到 IL",
                           "detail": "空出名單位置，多簽一個人"})
    C.actions(alerts)
    C.note("預估回歸日會標明來源：ESPN 預估、從報導推估，或依狀況的一般估計；這些日期也會算進本週和整季的預測。")
    C.section(f"我的隊伍：{b.team_name(me)}")
    _rows(an, [s.player_key for s in b.rosters.get(me, [])])
    if opp:
        C.section(f"本週對手：{b.team_name(opp)}")
        _rows(an, [s.player_key for s in b.rosters.get(opp, [])])
    soon = []
    for k in b.fa_keys:
        x = _info(an, k)
        if x and x["inj"] and x["inj"].return_date and (x["inj"].return_date - b.today).days <= 10:
            soon.append((b.long_values.get(k, -9), k))
    soon.sort(reverse=True)
    C.section("快回來的自由球員", "10 天內預估回歸、整季價值較高的人，可以提早撿起來放板凳")
    _rows(an, [k for v, k in soon[:8] if v > -3], empty="目前沒有", news=False)
    with st.expander("其他隊伍的傷兵"):
        for tk in b.teams:
            if tk in (me, opp):
                continue
            C.section(b.team_name(tk))
            _rows(an, [s.player_key for s in b.rosters.get(tk, [])], news=False)
