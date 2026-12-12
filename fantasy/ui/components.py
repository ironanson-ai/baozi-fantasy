"""可重複使用的畫面元件：主卡、機率條、類別拔河、球員列、標籤、表格、圖表。"""
from __future__ import annotations

import html
from datetime import date, datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st

from fantasy.core.cats import fmt_cat
from fantasy.data.nba import TW
from fantasy.ui.theme import ACCENT as ACC, LOSS, MUTED, TEXT, TIE, WIN, style_chart, team_color  # noqa: F401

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
def section(title: str, caption: str | None = None, right: str = ""):
    """區塊標題；說明文字收在 ⓘ 裡，點一下才出現。right 是標題右邊的小東西（例如徽章）。"""
    r = f'<span class="rt">{right}</span>' if right else ""
    if caption:
        md(f'<details class="bz-sec"><summary><span class="t">{esc(title)}</span><span class="i">i</span>{r}</summary>'
           f'<div class="c">{caption}</div></details>')
    else:
        md(f'<div class="bz-sec"><div class="hd"><span class="t">{esc(title)}</span>{r}</div></div>')


def note(text: str, show: bool = False):
    """補充說明：預設收起來（點「怎麼看」才展開）；show=True 直接顯示（重要提醒）。"""
    if show:
        md(f'<div class="bz-note show">{text}</div>')
    else:
        md(f'<details class="bz-tip"><summary><span class="i">i</span>怎麼看</summary><div>{text}</div></details>')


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


def verdict(p: float) -> tuple[str, str]:
    """把勝率變成一句話。"""
    if p >= 0.75:
        return "穩穩領先", WIN
    if p >= 0.58:
        return "很有機會贏", WIN
    if p >= 0.42:
        return "五五波，拚到最後", TIE
    if p >= 0.25:
        return "稍微落後，還能追", "#FB923C"
    return "處於劣勢", LOSS


def gauge(p: float, label: str = "勝率") -> str:
    """半圓勝率儀表。"""
    p = max(0.0, min(1.0, p or 0))
    L = 3.14159 * 80
    col = prob_color(p)
    return (f'<svg viewBox="0 0 200 112" aria-label="{esc(label)} {p * 100:.0f}%">'
            f'<path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="#252C39" stroke-width="16" stroke-linecap="round"/>'
            f'<path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="{col}" stroke-width="16" stroke-linecap="round" '
            f'stroke-dasharray="{p * L:.1f} {L:.1f}" style="filter:drop-shadow(0 0 6px {col}88)"/>'
            f'<text x="100" y="84" text-anchor="middle" font-size="40" font-weight="900" fill="#fff">{p * 100:.0f}%</text>'
            f'<text x="100" y="104" text-anchor="middle" font-size="12" fill="{MUTED}">{esc(label)}</text></svg>')


def wp_bar(p: float, left_label: str = "", right_label: str = "") -> str:
    """左右兩隊的勝率條：左邊綠、右邊紅，兩端是百分比。"""
    p = max(0.0, min(1.0, p or 0))
    return (f'<div class="bz-wp"><div class="p" style="color:{prob_color(p)}">{p * 100:.0f}%</div>'
            f'<div class="bar"><span style="width:{p * 100:.1f}%;background:{WIN}"></span></div>'
            f'<div class="p r" style="color:{prob_color(1 - p)}">{(1 - p) * 100:.0f}%</div></div>'
            + (f'<div class="bz-legend" style="margin-top:.15rem"><span>{esc(left_label)}</span><span>{esc(right_label)}</span></div>'
               if left_label or right_label else ""))


def chip(label: str, value: str = "") -> str:
    return f'<span class="bz-chip">{esc(label)}' + (f' <b>{esc(value)}</b>' if value else "") + "</span>"


def hero(a: dict, b: dict, score: tuple | str, big_label: str, p_win: float, top: str = "",
         gauge_label: str = "勝率", sub: str = "", chips: list[str] | None = None, pin: bool = True):
    """計分板主卡。上半（隊伍＋比分）往下滑時固定在畫面上方，下半（勝率條＋結論）跟著捲走。
    a/b = {name, key, logo, who}；score 是 (w, l, t) 或一段文字。"""
    def team(t, right=False):
        return (f'<div class="tm{" r" if right else ""}">{avatar(t["name"], t["key"], t.get("logo", ""))}'
                f'<div style="min-width:0"><div class="nm">{esc(t["name"])}</div><div class="who">{esc(t.get("who", ""))}</div></div></div>')
    if isinstance(score, tuple):
        w, l, t = score
        sc = (f'<span class="{"lead" if w >= l else "trail"}">{w}</span><i>-</i>'
              f'<span class="{"lead" if l >= w else "trail"}">{l}</span><i>-</i><span class="trail">{t}</span>')
    else:
        sc = esc(score)
    ca, cb = team_color(a["key"]), team_color(b["key"])
    top_html = (f'<div class="bz-sb" style="--ca:{ca};--cb:{cb}">' + (f'<div class="wk">{esc(top)}</div>' if top else "")
                + f'<div class="row">{team(a)}<div class="sc{"" if isinstance(score, tuple) else " txt"}">{sc}</div>{team(b, True)}</div></div>')
    vd, col = verdict(p_win)
    body = (f'<div class="bz-hb">{wp_bar(p_win)}'
            f'<div class="vd" style="color:{col}">{esc(vd)}</div>'
            + (f'<div class="bz-note" style="text-align:center">{sub}</div>' if sub else "")
            + (f'<div class="meta">{"".join(chips)}</div>' if chips else "") + "</div>")
    with st.container(key="pin" if pin else "pinx"):
        md(top_html)
    with st.container(key="heroB"):
        md(body)


def _cat_state(pw: float) -> tuple[str, str]:
    if pw >= 0.8:
        return "穩拿", "good"
    if pw >= 0.6:
        return "領先", "good"
    if pw > 0.4:
        return "拉鋸", "warn"
    if pw > 0.2:
        return "落後", "bad"
    return "很難", "bad"


def cat_rows(rows: list[dict], a_label: str = "我", b_label: str = "對手", show_current: bool = True,
             win_label: str = "勝率", summary: bool = True, group: bool = False):
    """類別計分板（Yahoo 對戰頁的看法）：左邊是我、右邊是對手，領先的一邊亮起來；
    中間是類別和勝率條。有目前數字時大字是目前、小字是預估。"""
    lead = sum(1 for r in rows if r["pw"] >= 0.6)
    tight = sum(1 for r in rows if 0.4 < r["pw"] < 0.6)
    behind = sum(1 for r in rows if r["pw"] <= 0.4)
    out = []
    for r in rows:
        c, pw = r["cat"], r["pw"]
        cur = show_current and r.get("cur_me") is not None and r.get("cur_opp") is not None
        mv, ov = (r["cur_me"], r["cur_opp"]) if cur else (r["proj_me"], r["proj_opp"])
        ms = f'<small>預估 {esc(catv(c, r["proj_me"]))}</small>' if cur else ""
        os_ = f'<small>預估 {esc(catv(c, r["proj_opp"]))}</small>' if cur else ""
        me_on, op_on = pw >= 0.5, pw < 0.5
        col = prob_color(pw)
        out.append(f'<div class="rw"><div class="v{" on" if me_on else ""}">{esc(catv(c, mv))}'
                   f'{"<span class=dot></span>" if me_on else ""}{ms}</div>'
                   f'<div class="c"><div class="a">{esc(c.abbr)}</div><div class="pb"><span style="width:{pw * 100:.0f}%;background:{col}"></span></div>'
                   f'<div class="pp" style="color:{col}">{pw * 100:.0f}%</div></div>'
                   f'<div class="v vr{" on" if op_on else ""}">{"<span class=dot></span>" if op_on else ""}{esc(catv(c, ov))}{os_}</div></div>')
    cnt = (f'<div class="bz-cnt"><span><b class="bz-good">{lead}</b>領先</span><span><b class="bz-warn">{tight}</b>拉鋸</span>'
           f'<span><b class="bz-bad">{behind}</b>落後</span></div>') if summary else ""
    head = (f'<div class="hdr"><span>{esc(a_label)}{"（目前）" if show_current else ""}</span><span>{esc(win_label)}</span>'
            f'<span>{esc(b_label)}</span></div>')
    md((f'<div style="margin:0 .15rem .4rem .15rem">{cnt}</div>' if cnt else "") + f'<div class="bz-cb">{head}{"".join(out)}</div>')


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


def face(p, mark: str = "", tone: str = "", out: bool = False, small: bool = False, large: bool = True) -> str:
    """球員頭像＋角落小標記（+、−、↑、🔥…）。"""
    if p is None:
        return ""
    av = avatar(p.name, p.team, p.image, large=large and not small)
    mk = f'<span class="mk {tone}">{esc(mark)}</span>' if mark else ""
    return f'<span class="bz-face{" out" if out else ""}{" sm" if small else ""}" title="{esc(p.name)}">{av}{mk}</span>'


def dots(n: int, total: int | None = None, tone: str = "good") -> str:
    """場次圓點：●●●○○"""
    total = max(total or n, n)
    return (f'<span class="bz-dots {tone}">' + "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(total))
            + "</span>")


def own_bar(now: float, delta: float) -> str:
    """持有率：灰色是原本、綠色是這幾天增加的。"""
    now = max(0.0, min(100.0, now or 0))
    before = max(0.0, now - max(0.0, delta or 0))
    return (f'<span class="bz-own"><span class="tr"><i style="width:{now:.0f}%;background:{WIN}"></i>'
            f'<i style="width:{before:.0f}%;background:#4B5563"></i></span>{now:.0f}%</span>')


def cmp_bar(label: str, now: float, base: float, lo: float, hi: float, fmt: str = "{:.3f}") -> str:
    """近況和平常比：條是現在、白線是平常。"""
    def x(v):
        return max(0.0, min(1.0, (v - lo) / (hi - lo))) * 100
    col = WIN if now >= base else LOSS
    arrow = "↑" if now > base else ("↓" if now < base else "")
    return (f'<div class="bz-cmp"><span class="lb">{esc(label)}</span><span class="tr"><span class="f" style="width:{x(now):.0f}%;'
            f'background:{col}"></span><span class="b" style="left:{x(base):.0f}%"></span></span>'
            f'<span class="v" style="color:{col}">{fmt.format(now).replace("0.", ".")}{arrow}</span></div>')


def season_strip(weeks: list[dict], current: int) -> str:
    """整季每一週一格：打完的綠贏紅輸，之後的依勝率深淺。"""
    out = []
    for r in weeks:
        cls = []
        if r["week"] == current:
            cls.append("cur")
        if r.get("playoffs"):
            cls.append("po")
        if "score" in r:
            w, l, _ = r["score"]
            col, lab = (WIN, "W") if w > l else ((LOSS, "L") if l > w else (TIE, "T"))
        elif "p_win" in r:
            col, lab = prob_color(r["p_win"]), f"{r['p_win'] * 100:.0f}"
            col = col + "B3"
        else:
            col, lab = "#2A3140", ""
        out.append(f'<div class="{" ".join(cls)}" style="background:{col}"><small>{r["week"]}</small>{esc(lab)}</div>')
    return f'<div class="bz-strip">{"".join(out)}</div>'


RADAR_COLORS = ["#FF7A1A", "#4C8DFF", "#22C55E", "#C084FC"]


def leaderboard(rows: list[dict], avg: float | None = None, lo: float = 0.0, hi: float = 1.0):
    """排行長條：[{name, key, logo, value, label, me}]（已排好序）。白線是平均。"""
    span = (hi - lo) or 1.0

    def x(v):
        return max(2.0, min(100.0, (v - lo) / span * 100))
    out = []
    for i, r in enumerate(rows, 1):
        col = "var(--ac)" if r.get("me") else ("#5B6475" if i <= 3 else "#353C49")
        out.append(f'<div class="lb{" me" if r.get("me") else ""}"><span class="rk">{i}</span>'
                   f'{avatar(r["name"], r["key"], r.get("logo", ""))}<span class="nm">{esc(r["name"])}</span>'
                   f'<span class="tr"><i style="width:{x(r["value"]):.1f}%;background:{col}"></i>'
                   + (f'<b style="left:{x(avg):.1f}%"></b>' if avg is not None else "")
                   + f'</span><span class="v">{esc(r["label"])}</span></div>')
    md(f'<div class="bz-lb">{"".join(out)}</div>')


def scatter(points: list[dict], xlab: str, ylab: str, size: int = 340) -> str:
    """散佈圖（SVG）：[{name, x, y, me, label}]，只替 label=True 的點寫名字，避免文字疊在一起。
    左上淡綠、右下淡紅。"""
    if not points:
        return ""
    xs, ys = [p["x"] for p in points], [p["y"] for p in points]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    px, py = (x1 - x0) * 0.15 or 0.05, (y1 - y0) * 0.15 or 0.05
    x0, x1, y0, y1 = x0 - px, x1 + px, y0 - py, y1 + py
    W, H, L, B = size, size * 0.78, 34, 26

    def sx(v):
        return L + (v - x0) / (x1 - x0) * (W - L - 8)

    def sy(v):
        return 8 + (1 - (v - y0) / (y1 - y0)) * (H - B - 8)
    mx, my = sorted(xs)[len(xs) // 2], sorted(ys)[len(ys) // 2]
    g = [f'<rect x="{L}" y="8" width="{sx(mx) - L:.1f}" height="{sy(my) - 8:.1f}" fill="rgba(34,197,94,.07)"/>',
         f'<rect x="{sx(mx):.1f}" y="{sy(my):.1f}" width="{W - 8 - sx(mx):.1f}" height="{H - B - sy(my):.1f}" fill="rgba(242,84,91,.07)"/>',
         f'<line x1="{sx(mx):.1f}" y1="8" x2="{sx(mx):.1f}" y2="{H - B}" stroke="#2A3140"/>',
         f'<line x1="{L}" y1="{sy(my):.1f}" x2="{W - 8}" y2="{sy(my):.1f}" stroke="#2A3140"/>',
         f'<text x="{L + 6}" y="22" font-size="11" font-weight="700" fill="{WIN}">可能變強</text>',
         f'<text x="{W - 14}" y="{H - B - 8}" font-size="11" font-weight="700" fill="{LOSS}" text-anchor="end">可能下滑</text>',
         f'<text x="{(L + W) / 2}" y="{H - 4}" font-size="11" fill="{MUTED}" text-anchor="middle">{esc(xlab)} →</text>',
         f'<text x="12" y="{(H - B) / 2}" font-size="11" fill="{MUTED}" text-anchor="middle" '
         f'transform="rotate(-90 12 {(H - B) / 2})">{esc(ylab)} →</text>']
    for p in sorted(points, key=lambda p: p.get("me", False)):
        c = ACC if p.get("me") else "#7D8596"
        r = 6.5 if p.get("me") else 5
        g.append(f'<circle cx="{sx(p["x"]):.1f}" cy="{sy(p["y"]):.1f}" r="{r}" fill="{c}" stroke="#12161E" stroke-width="2"/>')
        if p.get("label") or p.get("me"):
            g.append(f'<text x="{sx(p["x"]):.1f}" y="{sy(p["y"]) - 10:.1f}" font-size="11" font-weight="700" '
                     f'fill="{c if p.get("me") else "#C9CED6"}" text-anchor="middle">{esc(p["name"])}</text>')
    return f'<div class="bz-card" style="padding:.5rem"><svg viewBox="0 0 {W} {H:.0f}" style="width:100%">{"".join(g)}</svg></div>'


def radar(axes: list[str], series: list[tuple[str, list[float], str]], size: int = 300) -> str:
    """雷達圖（SVG）。series = [(名稱, 每個軸 0~1 的值, 顏色)]；外圈＝第 1 名。"""
    import math
    n = len(axes)
    if n < 3:
        return ""
    cx = cy = size / 2
    R = size / 2 - 34

    def pt(i, v):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + R * v * math.cos(a), cy + R * v * math.sin(a)
    g = []
    for lv in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, lv) for i in range(n)))
        g.append(f'<polygon points="{pts}" fill="none" stroke="{"#2A3140" if lv < 1 else "#3A4354"}" stroke-width="1"/>')
    for i, a in enumerate(axes):
        x, y = pt(i, 1.0)
        g.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#232A36" stroke-width="1"/>')
        lx, ly = pt(i, 1.17)
        anchor = "middle" if abs(lx - cx) < 8 else ("start" if lx > cx else "end")
        g.append(f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anchor}" font-size="12" font-weight="700" '
                 f'fill="#A9B0BC" font-family="BZNum, sans-serif">{esc(a)}</text>')
    for name, vals, col in series:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, max(0.04, v)) for i, v in enumerate(vals)))
        g.append(f'<polygon points="{pts}" fill="{col}" fill-opacity=".14" stroke="{col}" stroke-width="2.2" stroke-linejoin="round"/>')
        for i, v in enumerate(vals):
            x, y = pt(i, max(0.04, v))
            g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" fill="{col}"/>')
    legend = "".join(f'<span class="bz-chip"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;'
                     f'background:{col}"></i>{esc(name)}</span>' for name, _, col in series)
    return (f'<div class="bz-card" style="text-align:center"><svg viewBox="0 0 {size} {size}" style="width:100%;max-width:{size + 40}px">'
            f'{"".join(g)}</svg><div style="display:flex;gap:.4rem;justify-content:center;flex-wrap:wrap">{legend}</div></div>')


def dots_seq(seq: list[str]) -> str:
    """每個圓點各自的顏色：good / bad / warn / ac / off"""
    return '<span class="bz-dots mix">' + "".join(f'<i class="{t}"></i>' for t in seq) + "</span>"


_PARTS = [("achilles", "阿基里斯腱", "🦶"), ("ankle", "腳踝", "🦶"), ("heel", "腳跟", "🦶"), ("toe", "腳趾", "🦶"),
          ("foot", "腳", "🦶"), ("knee", "膝蓋", "🦵"), ("hamstring", "大腿後側", "🦵"), ("quad", "大腿", "🦵"),
          ("thigh", "大腿", "🦵"), ("calf", "小腿", "🦵"), ("shin", "小腿", "🦵"), ("groin", "鼠蹊", "🦵"),
          ("adductor", "大腿內側", "🦵"), ("hip", "髖部", "🦵"), ("leg", "腿", "🦵"), ("back", "背部", "🩻"),
          ("spine", "脊椎", "🩻"), ("rib", "肋骨", "🩻"), ("oblique", "側腹", "🩻"), ("abdominal", "腹部", "🩻"),
          ("chest", "胸口", "🩻"), ("neck", "脖子", "🩻"), ("shoulder", "肩膀", "💪"), ("elbow", "手肘", "💪"),
          ("wrist", "手腕", "✋"), ("thumb", "拇指", "✋"), ("finger", "手指", "✋"), ("hand", "手", "✋"),
          ("concussion", "腦震盪", "🧠"), ("head", "頭部", "🧠"), ("eye", "眼睛", "👁️"), ("nose", "鼻子", "👃"),
          ("face", "臉部", "😷"), ("illness", "生病", "🤒"), ("sick", "生病", "🤒"), ("rest", "休息", "😴"),
          ("personal", "個人因素", "🏠"), ("suspension", "禁賽", "⛔"), ("conditioning", "體能", "🏃")]
_TYPES = [("sprain", "扭傷"), ("strain", "拉傷"), ("soreness", "痠痛"), ("sore", "痠痛"), ("contusion", "挫傷"),
          ("bruise", "挫傷"), ("fracture", "骨折"), ("surgery", "手術"), ("tear", "撕裂"), ("torn", "撕裂"),
          ("tendinitis", "肌腱炎"), ("tendinopathy", "肌腱炎"), ("inflammation", "發炎"), ("tightness", "緊繃"),
          ("spasm", "痙攣"), ("dislocat", "脫臼"), ("management", "保護"), ("injury", "受傷")]


def injury_zh(detail: str) -> tuple[str, str]:
    """「Left Ankle Sprain」→（🦶, 左腳踝扭傷）。看不懂就回原文。"""
    t = (detail or "").lower()
    if not t:
        return "🩹", "傷勢未說明"
    part = next(((zh, ic) for k, zh, ic in _PARTS if k in t), None)
    kind = next((zh for k, zh in _TYPES if k in t), "")
    if not part:
        return "🩹", detail[:24]
    side = "左" if "left" in t else ("右" if "right" in t else "")
    if part[0] in ("生病", "休息", "個人因素", "禁賽", "體能", "腦震盪"):
        return part[1], part[0]
    return part[1], f"{side}{part[0]}{kind or '受傷'}"


def back_in(d, today) -> str:
    if not d:
        return "回歸日未定"
    n = (d - today).days
    return "今天可能回來" if n <= 0 else ("明天回來" if n == 1 else f"{n} 天後回來")


def action_html(a: dict) -> str:
    faces = a.get("faces") or []
    if a.get("teams"):
        (n1, k1), (n2, k2) = a["teams"]
        left = f'<div class="faces">{avatar(n1, k1)}<span class="arr">vs</span>{avatar(n2, k2)}</div>'
    elif faces:
        parts = []
        for i, f in enumerate(faces):
            if i and f.get("out") and not faces[i - 1].get("out"):
                parts.append('<span class="arr">⇄</span>')
            parts.append(face(f.get("p"), f.get("mark", ""), f.get("tone", ""), f.get("out", False)))
        left = f'<div class="faces">{"".join(parts)}</div>'
    else:
        left = f'<div class="ic">{a.get("icon", "")}</div>'
    title = a.get("short") or a["title"]
    detail = "" if a.get("short") else (f'<div class="s">{esc(a.get("detail", ""))}</div>' if a.get("detail") else "")
    badge = ""
    if a.get("badge"):
        badge = (f'<div class="bdg {a.get("tone", "")}">{esc(a["badge"])}'
                 + (f'<small>{esc(a.get("badge_sub", ""))}</small>' if a.get("badge_sub") else "") + "</div>")
    chev = '<div class="chev">›</div>' if a.get("_chev") else ""
    return (f'<div class="bz-act {a.get("tone", "")}">{left}<div class="mid"><div class="t">{esc(title)}</div>{detail}</div>'
            f'{badge}{chev}</div>')


def actions(items: list[dict], go=None, key: str = "act"):
    """今天要做的事。給了 go(dest) 的話，整張卡片都可以點，點了直接跳到那個畫面。"""
    for i, a in enumerate(items or []):
        if go and a.get("dest"):
            with st.container(key=f"tap_{key}_{i}"):
                md(action_html({**a, "_chev": True}))
                st.button("前往", key=f"go_{key}_{i}", on_click=go, args=(a["dest"],), help=f"去 {a['dest']}")
        else:
            md(action_html(a))


def matchup_carousel(items: list[dict]):
    """聯盟每一組對戰，左右滑：[{a, b, wa, wb, p, me}]，a/b = (name, key, logo)。"""
    out = []
    for x in items:
        def row(t, w, lo):
            return (f'<div class="tr{" lo" if lo else ""}">{avatar(t[0], t[1], t[2])}<div class="nm">{esc(t[0])}</div>'
                    f'<div class="w">{w}</div></div>')
        out.append(f'<div class="bz-mu{" me" if x.get("me") else ""}">{row(x["a"], x["wa"], x["wa"] < x["wb"])}'
                   f'{row(x["b"], x["wb"], x["wb"] < x["wa"])}<div class="ft"><span>勝率</span>'
                   f'<div class="bar"><span style="width:{x["p"] * 100:.0f}%"></span></div><b>{x["p"] * 100:.0f}%</b></div></div>')
    md(f'<div class="bz-car">{"".join(out)}</div>')


def steps(items: list[dict]):
    """串流規劃時間軸：[{date, wd, add, drop, games, waiver}]"""
    out = []
    for i, x in enumerate(items, 1):
        w = '<span class="bz-pill warn">waiver</span>' if x.get("waiver") else ""
        out.append(f'<div class="bz-step" data-n="{i}"><div class="dt"><b>{esc(x["date"])}</b><small>{esc(x["wd"])}</small></div>'
                   f'<div class="sw">{face(x["add"], "+", "good")}<span class="arr">⇄</span>{face(x["drop"], "−", "bad", True)}'
                   f'<div class="nm"><div class="in">{esc(x["add"].name.split()[-1] if x["add"] else "?")}</div>'
                   f'<div>{dots(x["games"])} <span class="g">{x["games"]} 場</span> {w}</div></div></div></div>')
    md(f'<div class="bz-steps">{"".join(out)}</div>')


def tonight(items: list[dict]):
    """[{p, sub, bench}] 今晚有比賽的人，橫向滑動。"""
    out = []
    for x in items:
        p = x["p"]
        out.append(f'<div class="p{" bench" if x.get("bench") else ""}">{avatar(p.name, p.team, p.image, large=True)}'
                   f'<div class="n">{esc(p.name.split()[-1] if p.name else "?")}</div><div class="s">{esc(x.get("sub", ""))}</div>'
                   f'<div class="s tm">{esc(x.get("sub2", ""))}</div></div>')
    md(f'<div class="bz-tonight">{"".join(out)}</div>')


def delta_rows(rows: list[dict], n: int):
    """交易前後各類別名次：[{label, r0, r1, v0, v1}]；圓點左邊是第 1 名。"""
    out = []
    for r in rows:
        r0, r1 = r["r0"] or n, r["r1"] or n
        x0 = (r0 - 1) / max(1, n - 1) * 100
        x1 = (r1 - 1) / max(1, n - 1) * 100
        d = r0 - r1
        col = WIN if d > 0 else (LOSS if d < 0 else MUTED)
        txt = f"▲{d}" if d > 0 else (f"▼{-d}" if d < 0 else "持平")
        out.append(f'<div class="r"><div class="c">{esc(r["label"])}</div>'
                   f'<div><div class="dots"><i style="left:{x0:.0f}%;background:#4B5563"></i>'
                   f'<i style="left:{x1:.0f}%;background:{col};box-shadow:0 0 8px {col}"></i></div>'
                   f'<div class="rk" style="margin-top:.35rem">第 {r0} → <b style="color:{TEXT}">{r1}</b> 名</div></div>'
                   f'<div class="v" style="color:{col}">{txt}</div></div>')
    md(f'<div class="bz-delta">{"".join(out)}</div>'
       f'<div class="bz-legend"><span>◀ 第 1 名</span><span><i class="lg x"></i>前　<i class="lg g"></i>後</span><span>第 {n} 名 ▶</span></div>')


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
    if title:
        section(title)
    st.altair_chart(style_chart(ch), use_container_width=True)


def trend_chart(points: list[dict], title: str = "本週勝率走勢"):
    if len(points) < 2:
        return
    df = pd.DataFrame([{"日": p["label"], "勝率": p["p_win"]} for p in points])
    x = alt.X("日:N", sort=None, title=None, axis=alt.Axis(labelAngle=0))
    y = alt.Y("勝率:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=3), title=None)
    grad = alt.Gradient(gradient="linear", stops=[alt.GradientStop(color="rgba(34,197,94,.35)", offset=0),
                                                  alt.GradientStop(color="rgba(34,197,94,0)", offset=1)],
                        x1=1, x2=1, y1=0, y2=1)
    area = alt.Chart(df).mark_area(color=grad, line={"color": WIN, "strokeWidth": 2.5}, interpolate="monotone").encode(
        x=x, y=y, tooltip=["日", alt.Tooltip("勝率:Q", format=".0%")])
    last = alt.Chart(df.tail(1)).mark_circle(size=70, color=WIN, opacity=1).encode(x=x, y="勝率:Q")
    lbl = alt.Chart(df.tail(1)).mark_text(dy=-12, fontSize=12, fontWeight="bold", color=TEXT).encode(
        x=x, y="勝率:Q", text=alt.Text("勝率:Q", format=".0%"))
    rule = alt.Chart(pd.DataFrame({"y": [0.5]})).mark_rule(strokeDash=[3, 4], color="#3A4354").encode(y="y:Q")
    if title:
        section(title, "每一天開賽前的勝率（用當時的累積數據加上剩下的賽程重算）。虛線是 50%。")
    st.altair_chart(style_chart((rule + area + last + lbl).properties(height=150)), use_container_width=True)


def header(league_name: str, team_name: str, demo: bool, fresh: datetime | None, team_key: str = ""):
    tag = '<span class="bz-tag">示範</span>' if demo else ""
    fr = f"{dt_tw(fresh)} 更新" if fresh else ""
    md(f'<div class="bz-head">{avatar(team_name, team_key or team_name)}<div style="min-width:0"><div class="lg">{esc(league_name)}{tag}</div>'
       f'<div class="sub">{esc(team_name)}　<span class="bz-fresh">{esc(fr)}</span></div></div></div>')


def subnav(name: str, options: list[str]) -> str:
    """一排子分頁（存在網址的 s 參數，換頁也記得）。"""
    key = f"sub_{name}"
    if key not in st.session_state:
        cur = st.query_params.get("s")
        st.session_state[key] = cur if cur in options else options[0]
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]

    def keep():
        if st.session_state.get(key) is None:
            st.session_state[key] = st.session_state.get(f"_prev_{key}", options[0])
        st.session_state[f"_prev_{key}"] = st.session_state[key]
    st.session_state.setdefault(f"_prev_{key}", st.session_state[key])
    v = st.segmented_control(name, options, key=key, on_change=keep, label_visibility="collapsed") or options[0]
    if st.query_params.get("s") != v:
        st.query_params["s"] = v
    return v


def footer():
    md('<div class="bz-foot">Fantasy data provided by Yahoo Fantasy · 包子 Fantasy 分析</div>')


# ---------- 分享圖卡 ----------
@st.dialog("分享圖卡", width="large")
def _card_dialog(png: bytes, fname: str):
    from fantasy.ui import cards
    if not cards.has_cjk_font():
        st.warning("伺服器還沒裝中文字型，圖卡上的中文會變方塊。請確認 GitHub 上有 packages.txt，再到 Streamlit 按 Reboot app。")
    st.image(png, width="stretch")
    st.download_button("下載圖片", png, file_name=fname, mime="image/png", icon=":material/download:",
                       on_click="ignore", type="primary", width="stretch")
    st.caption("手機：長按圖片 →「儲存影像」，或「分享」→ LINE。")


def share_row(title: str, sub: str, icon: str, key: str, build, fname: str):
    """圖卡中心的一列：整張卡片都可以點，點了產生圖卡。icon 是 Material Symbols 的名字。"""
    with st.container(key=f"tap_card_{key}"):
        md(f'<div class="bz-act"><div class="ic ms">{esc(icon)}</div><div class="mid"><div class="t">{esc(title)}</div>'
           f'<div class="s">{esc(sub)}</div></div><div class="chev">›</div></div>')
        clicked = st.button("做成圖卡", key=f"card_{key}")
    if clicked:
        try:
            png = build()
        except Exception as e:  # noqa: BLE001
            st.error(f"圖卡產生失敗：{e}")
            return
        _card_dialog(png, fname)


def share_card(label: str, key: str, build, fname: str):
    """一個按鈕：按下去產生 PNG 圖卡，跳出視窗可以長按存圖或下載。"""
    if st.button(label, key=f"card_{key}", icon=":material/imagesmode:", width="stretch"):
        try:
            png = build()
        except Exception as e:  # noqa: BLE001
            st.error(f"圖卡產生失敗：{e}")
            return
        _card_dialog(png, fname)
