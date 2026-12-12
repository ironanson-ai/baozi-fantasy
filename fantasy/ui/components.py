"""可重複使用的畫面元件：主卡、機率條、類別拔河、球員列、標籤、表格、圖表。"""
from __future__ import annotations

import html
from datetime import date, datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st

from fantasy.core.cats import fmt_cat
from fantasy.data.nba import TW
from fantasy.ui.theme import LOSS, TIE, WIN, style_chart, team_color

STATUS_ZH = {"O": "缺陣", "OUT": "缺陣", "INJ": "受傷", "GTD": "出賽成疑", "DTD": "每日觀察",
             "SUSP": "禁賽", "NA": "非現役", "Q": "出賽成疑", "IL": "傷兵名單"}
STATUS_TONE = {"O": "bad", "OUT": "bad", "INJ": "bad", "SUSP": "bad", "NA": "bad", "GTD": "warn", "DTD": "warn",
               "Q": "warn"}


# ---------- 格式 ----------
def esc(s) -> str:
    return html.escape("" if s is None else str(s))


def md(s: str):
    st.markdown(s, unsafe_allow_html=True)


def pct(p: float | None, digits: int = 0) -> str:
    return "–" if p is None else f"{p * 100:.{digits}f}%"


def signed(x: float, digits: int = 1) -> str:
    return f"{x:+.{digits}f}"


def catv(cat, v) -> str:
    return fmt_cat(cat, v)


def status_zh(s: str) -> str:
    return STATUS_ZH.get((s or "").upper(), s or "")


def d_tw(d: date | None) -> str:
    return "–" if not d else f"{d.month}/{d.day}（{'一二三四五六日'[d.weekday()]}）"


def dt_tw(ts: datetime) -> str:
    t = ts.astimezone(TW)
    return f"{t.month}/{t.day} {t:%H:%M}"


def ago(ts: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    sec = max(0, (now - ts).total_seconds())
    if sec < 3600:
        return f"{int(sec // 60)} 分鐘前"
    if sec < 86400:
        return f"{int(sec // 3600)} 小時前"
    return f"{int(sec // 86400)} 天前"


def prob_tone(p: float) -> str:
    return "good" if p >= 0.6 else ("warn" if p >= 0.4 else "bad")


def prob_color(p: float) -> str:
    return WIN if p >= 0.6 else (TIE if p >= 0.4 else LOSS)


# ---------- 小元件（回傳 HTML 字串） ----------
def initials(name: str) -> str:
    name = (name or "?").strip()
    if name and ord(name[0]) > 0x2E80:  # 中文名：取前兩個字
        return name[:2]
    parts = [p for p in name.replace("-", " ").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def avatar(name: str, color_key: str = "", image: str = "", large: bool = False) -> str:
    cls = "bz-av lg" if large else "bz-av"
    if image:
        return f'<img class="{cls}" src="{esc(image)}" alt="" loading="lazy"/>'
    return f'<span class="{cls}" style="background:{team_color(color_key or name)}">{esc(initials(name))}</span>'


def pill(text: str, tone: str = "") -> str:
    return f'<span class="bz-pill {tone}">{esc(text)}</span>'


def mini_bar(p: float, color: str | None = None) -> str:
    p = max(0.0, min(1.0, p or 0))
    return f'<span class="bz-mini"><span style="width:{p * 100:.0f}%;background:{color or prob_color(p)}"></span></span>'


def prob_bar(pw: float, pt: float, pl: float) -> str:
    return (f'<div class="bz-pbar"><span class="w" style="width:{pw * 100:.1f}%"></span>'
            f'<span class="t" style="width:{pt * 100:.1f}%"></span><span class="l" style="width:{pl * 100:.1f}%"></span></div>')


def player_meta(p) -> str:
    if p is None:
        return ""
    pos = p.display_pos or "/".join(x for x in p.positions if x not in ("Util", "G", "F"))
    return f"{p.team} · {pos}" if p.team else pos


def player_label(p) -> str:
    return "?" if p is None else f"{p.name}（{player_meta(p)}）"


# ---------- 區塊（直接畫出來） ----------
def section(title: str, caption: str | None = None):
    md(f'<div class="bz-sec"><div class="t">{esc(title)}</div>'
       + (f'<div class="c">{caption}</div>' if caption else "") + "</div>")


def note(text: str):
    md(f'<div class="bz-note">{text}</div>')


def empty(text: str):
    md(f'<div class="bz-empty">{esc(text)}</div>')


def tiles(items: list[tuple]):
    """[(標籤, 數值, 小字, 語氣)]"""
    out = []
    for it in items:
        label, value, sub = it[0], it[1], (it[2] if len(it) > 2 else "")
        tone = it[3] if len(it) > 3 else ""
        cls = {"good": "bz-good", "bad": "bz-bad", "warn": "bz-warn"}.get(tone, "")
        out.append(f'<div class="bz-tile"><div class="l">{esc(label)}</div><div class="v {cls}">{esc(value)}</div>'
                   f'<div class="s">{esc(sub)}</div></div>')
    md(f'<div class="bz-tiles">{"".join(out)}</div>')


def hero(a: dict, b: dict, big: str, big_label: str, pw: float, pt: float, pl: float,
         foot: list[tuple[str, str]]):
    """a/b = {name, key, logo, who}"""
    def team(t):
        return (f'<div class="team">{avatar(t["name"], t["key"], t.get("logo", ""), large=True)}'
                f'<div class="nm">{esc(t["name"])}</div><div class="who">{esc(t.get("who", ""))}</div></div>')
    ft = "".join(f"<span>{esc(lb)} <b>{esc(v)}</b></span>" for lb, v in foot)
    md(f'<div class="bz-hero"><div class="row">{team(a)}<div class="score"><div class="big">{esc(big)}</div>'
       f'<div class="lb">{esc(big_label)}</div></div>{team(b)}</div>{prob_bar(pw, pt, pl)}'
       f'<div class="foot">{ft}</div></div>')


SHORT_ZH = {"FG%": "命中率", "FT%": "罰球率", "3P%": "三分率", "A/T": "助失比", "3PM": "三分", "OREB": "進攻板",
            "DREB": "防守板"}


def cat_rows(rows: list[dict], a_label: str, b_label: str, show_current: bool = True, win_label: str = "勝率"):
    """類別拔河：綠色越長代表 A 越有機會贏。"""
    head = (f'<div class="bz-cats-head"><span>類別</span><span>{esc(a_label)}</span><span></span>'
            f'<span class="r">{esc(b_label)}</span><span class="r">{esc(win_label)}</span></div>')
    out = []
    for r in rows:
        c = r["cat"]
        pw = r["pw"]
        tight = 0.4 <= pw <= 0.6
        sub_a = f"<small>目前 {esc(catv(c, r['cur_me']))}</small>" if show_current and r.get("cur_me") is not None else ""
        sub_b = f"<small>目前 {esc(catv(c, r['cur_opp']))}</small>" if show_current and r.get("cur_opp") is not None else ""
        out.append(
            f'<div class="bz-cat{" tight" if tight else ""}">'
            f'<div class="lb">{esc(c.abbr)}<small>{esc(SHORT_ZH.get(c.abbr, c.zh))}{" ⚡" if tight else ""}</small></div>'
            f'<div class="v">{esc(catv(c, r["proj_me"]))}{sub_a}</div>'
            f'<div class="bar"><div class="f" style="width:{pw * 100:.0f}%"></div><div class="m"></div></div>'
            f'<div class="v r">{esc(catv(c, r["proj_opp"]))}{sub_b}</div>'
            f'<div class="p" style="color:{prob_color(pw)}">{pw * 100:.0f}%</div></div>')
    md(f'<div class="bz-cats">{head}{"".join(out)}</div>')


def player_rows(items: list[dict]):
    """items: {p, color_key?, pills?, sub?, right?, right_sub?, right_tone?, title?}"""
    out = []
    for it in items:
        p = it.get("p")
        name = it.get("title") or (p.name if p else "?")
        if it.get("avatar_html"):
            av = it["avatar_html"]
        elif it.get("badge"):
            av = (f'<span class="bz-av" style="background:{it.get("badge_color", "#94A3B8")};border-radius:10px;'
                  f'font-size:.66rem">{esc(it["badge"])}</span>')
        elif it.get("no_avatar"):
            av = ""
        else:
            av = avatar(p.name if p else name, (p.team if p else "") or name, p.image if p else "")
        meta = f'<span class="meta">{esc(player_meta(p))}</span>' if p and not it.get("title") else ""
        pills = "".join(pill(t, tone) for t, tone in it.get("pills", []))
        right = ""
        if it.get("right") is not None:
            tone = {"good": "bz-good", "bad": "bz-bad", "warn": "bz-warn"}.get(it.get("right_tone", ""), "")
            right = (f'<div class="right"><div class="big {tone}">{esc(it["right"])}</div>'
                     f'<div class="sm">{esc(it.get("right_sub", ""))}</div></div>')
        sub = f'<div class="sub">{it["sub"]}</div>' if it.get("sub") else ""
        pl = f"<div>{pills}</div>" if pills else ""
        out.append(f'<div class="bz-prow">{av}<div class="mid"><div class="nm">{esc(name)}{meta}</div>{pl}{sub}</div>{right}</div>')
    if out:
        md(f'<div class="bz-list">{"".join(out)}</div>')


def actions(items: list[dict]):
    if not items:
        return
    out = []
    for a in items:
        go = f'<div class="go">{esc(a.get("view", ""))} ›</div>' if a.get("view") else ""
        out.append(f'<div class="bz-act {a.get("tone", "")}"><div class="ic">{a.get("icon", "")}</div>'
                   f'<div><div class="t">{esc(a["title"])}</div><div class="s">{esc(a.get("detail", ""))}</div></div>{go}</div>')
    md(f'<div class="bz-acts">{"".join(out)}</div>')


def table(headers: list, rows: list[list], align: list[str] | None = None, cls: str = "",
          row_class: list[str] | None = None, raw: bool = False):
    align = align or ["l"] * len(headers)
    th = "".join(f'<th class="{a}">{esc(h)}</th>' for h, a in zip(headers, align))
    body = []
    for i, r in enumerate(rows):
        tds = []
        for v, a in zip(r, align):
            if isinstance(v, tuple):  # (內容, 背景色)
                content, bg = v
                tds.append(f'<td class="{a}" style="background:{bg}">{content if raw else esc(content)}</td>')
            else:
                tds.append(f'<td class="{a}">{v if raw else esc(v)}</td>')
        rc = (row_class[i] if row_class and i < len(row_class) else "")
        body.append(f'<tr class="{rc}">' + "".join(tds) + "</tr>")
    md(f'<div class="bz-wrap"><table class="bz {cls}"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def card(title: str, lines: list[str], pills: list[tuple[str, str]] | None = None, icon_html: str = ""):
    pl = "".join(pill(t, tone) for t, tone in (pills or []))
    body = "".join(f'<div class="sub">{ln}</div>' for ln in lines)
    md(f'<div class="bz-card"><div class="bz-prow" style="padding:0;border:none">{icon_html}<div class="mid">'
       f'<div class="nm">{esc(title)}</div>{f"<div>{pl}</div>" if pl else ""}{body}</div></div></div>')


def score_chart(dist_map: dict, title: str = "各種最終比分的機率"):
    dist = sorted(dist_map.items(), key=lambda x: (-(x[0][0] - x[0][1]), -x[0][0]))
    df = pd.DataFrame([{"比分": f"{w}:{l}", "機率": p, "結果": "贏" if w > l else ("平" if w == l else "輸")}
                       for (w, l), p in dist if p >= 0.004])
    if df.empty:
        return
    ch = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("比分:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, ticks=False)),
        y=alt.Y("機率:Q", axis=alt.Axis(format="%", tickCount=4), title=None),
        color=alt.Color("結果:N", scale=alt.Scale(domain=["贏", "平", "輸"], range=[WIN, TIE, LOSS]), legend=None),
        tooltip=["比分", alt.Tooltip("機率:Q", format=".1%")]).properties(height=170)
    section(title)
    st.altair_chart(style_chart(ch), use_container_width=True)


def trend_chart(points: list[dict], title: str = "本週勝率走勢"):
    if len(points) < 2:
        return
    df = pd.DataFrame([{"日": p["label"], "勝率": p["p_win"], "順序": i} for i, p in enumerate(points)])
    base = alt.Chart(df).encode(x=alt.X("日:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, ticks=False)))
    line = base.mark_line(color=WIN, strokeWidth=3, point=alt.OverlayMarkDef(size=60, filled=True, color=WIN)).encode(
        y=alt.Y("勝率:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5), title=None),
        tooltip=["日", alt.Tooltip("勝率:Q", format=".0%")])
    labels = base.mark_text(dy=-12, fontSize=11, fontWeight="bold", color="#1F2328").encode(
        y="勝率:Q", text=alt.Text("勝率:Q", format=".0%"))
    rule = alt.Chart(pd.DataFrame({"y": [0.5]})).mark_rule(strokeDash=[4, 4], color="#C9CDD4").encode(y="y:Q")
    section(title, "每一天開賽前的勝率（用當時的累積數據加上剩下的賽程重算）")
    st.altair_chart(style_chart((rule + line + labels).properties(height=190)), use_container_width=True)


def header(league_name: str, team_name: str, demo: bool, fresh: datetime | None):
    tag = '<span class="bz-tag">示範</span>' if demo else ""
    fr = f"更新 {dt_tw(fresh)}" if fresh else ""
    md(f'<div class="bz-head">{avatar(team_name, team_name)}<div><div class="lg">{esc(league_name)}{tag}</div>'
       f'<div class="sub">{esc(team_name)}　<span class="bz-fresh">{esc(fr)}</span></div></div></div>')


def footer():
    md('<div class="bz-foot">Fantasy data provided by Yahoo Fantasy · 包子 Fantasy 分析</div>')
