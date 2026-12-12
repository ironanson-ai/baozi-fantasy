"""分享圖卡：把對戰、戰力排名、週報、下週預告畫成 PNG，手機長按就能存起來傳 LINE。

中文字用 Noto Sans CJK（Streamlit Cloud 靠 packages.txt 的 fonts-noto-cjk 安裝），數字用 Barlow Condensed。
畫在兩倍大的畫布上再縮小，圓形和圓角才不會有鋸齒。
"""
from __future__ import annotations

import glob
import io
import os
import re
import unicodedata
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from fantasy.core.cats import fmt_cat
from fantasy.ui.theme import team_color

S = 2          # 超取樣倍數
W = 1080       # 輸出寬度
PAD = 60

BG = (10, 13, 18)
SF = (18, 22, 30)
SF2 = (26, 31, 41)
LINE = (34, 40, 51)
TEXT = (236, 238, 242)
TEXT2 = (169, 176, 188)
MUTED = (111, 119, 135)
ACC = (255, 122, 26)
WIN = (34, 197, 94)
LOSS = (242, 84, 91)
TIE = (245, 184, 61)
INFO = (76, 141, 255)
TONE = {"good": WIN, "bad": LOSS, "warn": TIE, "info": INFO, "accent": ACC, "": TEXT2}

HERE = os.path.dirname(os.path.abspath(__file__))
NUM_FILES = {"semi": "BarlowCondensed-SemiBold.ttf", "bold": "BarlowCondensed-Bold.ttf", "heavy": "BarlowCondensed-ExtraBold.ttf"}
CJK_NAMES = {"bold": ["NotoSansCJK-Bold.ttc", "NotoSansCJKtc-Bold.otf", "NotoSansTC-Bold.otf", "NotoSansTC-Bold.ttf"],
             "regular": ["NotoSansCJK-Regular.ttc", "NotoSansCJK-Medium.ttc", "NotoSansCJKtc-Regular.otf",
                         "NotoSansTC-Regular.otf", "NotoSansTC-Regular.ttf"]}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), os.path.join(HERE, "fonts_ttf")]


def _rgb(hex_: str) -> tuple:
    h = hex_.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


@lru_cache(maxsize=None)
def _cjk(weight: str):
    """找系統上的思源黑體，回傳 (路徑, ttc 裡繁中的 index)。"""
    for name in CJK_NAMES[weight] + (CJK_NAMES["regular"] if weight == "bold" else []):
        for d in FONT_DIRS:
            for path in glob.glob(os.path.join(d, "**", name), recursive=True):
                if not path.endswith(".ttc"):
                    return path, 0
                for i in range(10):
                    try:
                        if "TC" in ImageFont.truetype(path, 12, index=i).getname()[0]:
                            return path, i
                    except OSError:
                        break
                return path, 0
    return None


def has_cjk_font() -> bool:
    return _cjk("regular") is not None


@lru_cache(maxsize=128)
def font(size: int, weight: str = "bold", num: bool = False):
    px = round(size * S)
    if num:
        return ImageFont.truetype(os.path.join(HERE, "fonts_ttf", NUM_FILES.get(weight, NUM_FILES["bold"])), px)
    found = _cjk("bold" if weight in ("bold", "heavy") else "regular")
    if found:
        return ImageFont.truetype(found[0], px, index=found[1])
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if weight == "bold" else "DejaVuSans.ttf", px)
    except OSError:
        return ImageFont.load_default(px)


CLOSE_PUNCT = set("、，。；：！？）」』》%…,.;:!?)")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def clean(s) -> str:
    """去掉字型畫不出來的 emoji。"""
    s = _EMOJI.sub("", str(s or ""))
    return "".join(ch for ch in s if unicodedata.category(ch) not in ("So", "Cs", "Co")).strip() or "?"


def initials(name: str) -> str:
    name = clean(name)
    if name and ord(name[0]) > 0x2E80:
        return name[:2]
    parts = [p for p in name.replace("-", " ").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


class Card:
    def __init__(self, h: int):
        self.h = h
        self.im = Image.new("RGB", (W * S, h * S), BG)
        self.d = ImageDraw.Draw(self.im)

    # 基本形狀（座標都是輸出尺寸，畫的時候乘上 S）
    def rect(self, x0, y0, x1, y1, r=0, fill=SF, outline=None, width=1):
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S, fill=fill,
                                 outline=outline, width=width * S)

    def circle(self, cx, cy, r, fill):
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill)

    def line(self, x0, y0, x1, y1, fill=LINE, width=2):
        self.d.line([x0 * S, y0 * S, x1 * S, y1 * S], fill=fill, width=width * S)

    def tw(self, s, size, weight="bold", num=False) -> float:
        return font(size, weight, num).getlength(s) / S

    def text(self, x, y, s, size, fill=TEXT, weight="bold", anchor="ls", num=False, maxw=None):
        s = str(s) if num else clean(s)
        if maxw:
            s = self.fit(s, size, maxw, weight, num)
        self.d.text((x * S, y * S), s, font=font(size, weight, num), fill=fill, anchor=anchor)
        return self.tw(s, size, weight, num)

    def fit(self, s, size, maxw, weight="bold", num=False):
        if self.tw(s, size, weight, num) <= maxw:
            return s
        while s and self.tw(s + "…", size, weight, num) > maxw:
            s = s[:-1]
        return s + "…"

    def wrap(self, s, size, maxw, weight="regular") -> list[str]:
        s = clean(s)
        toks = re.findall(r"[A-Za-z0-9.%+\-#:/'’]+|\s+|.", s)
        lines, cur = [], ""
        for t in toks:
            if self.tw(cur + t, size, weight) <= maxw or not cur or t in CLOSE_PUNCT:
                cur += t
            else:
                lines.append(cur.rstrip())
                cur = t.lstrip()
        if cur.strip():
            lines.append(cur.rstrip())
        return lines

    def avatar(self, cx, cy, r, name, key):
        self.circle(cx, cy, r, _rgb(team_color(key or name)))
        ini = initials(name)
        self.text(cx, cy + 1, ini, int(r * (0.62 if ord(ini[0]) > 0x2E80 else 0.78)), (255, 255, 255), anchor="mm")

    def pill(self, x, y, s, tone="", size=24, solid=False) -> float:
        """左上角在 (x, y) 的膠囊標籤，回傳寬度。"""
        col = TONE.get(tone, TEXT2)
        w = self.tw(clean(s), size) + size * 1.1
        h = size * 1.7
        self.rect(x, y, x + w, y + h, h / 2, fill=col if solid else _mix(SF, col, 0.2))
        self.text(x + w / 2, y + h / 2 + 1, s, size, (255, 255, 255) if solid else _mix(col, TEXT, 0.25), anchor="mm")
        return w

    def glow(self, x0, y0, x1, y1, r, colors: list[tuple[float, tuple]]):
        """在圓角框 (x0,y0)-(x1,y1) 裡加上柔和的光暈（x 位置比例, 顏色），不會溢出框外。
        用 1/4 大小畫再放大，省時間。"""
        q = 4
        ww, hh = (x1 - x0) * S, (y1 - y0) * S
        lay = Image.new("RGB", (ww // q, hh // q), SF)
        dd = ImageDraw.Draw(lay)
        for fx, col in colors:
            cx, rr = fx * ww / q, 210 * S / q
            dd.ellipse([cx - rr, hh / q * 0.5 - rr * 0.8, cx + rr, hh / q * 0.5 + rr * 0.8], fill=col)
        lay = lay.filter(ImageFilter.GaussianBlur(70 * S / q)).resize((ww, hh))
        box = (x0 * S, y0 * S, x1 * S, y1 * S)
        base = self.im.crop(box)
        mask = Image.new("L", (ww, hh), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, ww - 1, hh - 1], radius=r * S, fill=255)
        self.im.paste(Image.composite(Image.blend(base, lay, 0.36), base, mask), box)

    def header(self, label, sub, tag=""):
        self.rect(PAD, 52, PAD + 8, 96, 4, fill=ACC)
        self.text(PAD + 26, 88, label, 40, TEXT)
        self.text(PAD + 26, 132, sub, 24, TEXT2, weight="regular", maxw=W - 2 * PAD - 260)
        if tag:
            w = self.tw(clean(tag), 24) + 26
            self.pill(W - PAD - w, 58, tag, "accent", 24)

    def footer(self):
        y = self.h - 92
        self.line(PAD, y, W - PAD, y, LINE, 2)
        self.rect(PAD, y + 26, PAD + 44, y + 70, 12, fill=ACC)
        self.text(PAD + 22, y + 49, "包", 26, (255, 255, 255), anchor="mm")
        self.text(PAD + 58, y + 58, "包子 Fantasy 分析", 26, TEXT)
        self.text(W - PAD, y + 58, "Fantasy data provided by Yahoo Fantasy", 20, MUTED, weight="regular", anchor="rs")

    def prob_bar(self, y, p, left_label="我的勝率"):
        self.text(PAD, y, left_label, 24, TEXT2, weight="regular")
        w = self.tw(clean(left_label), 24, "regular")
        self.text(PAD + w + 12, y + 2, f"{p * 100:.0f}%", 40, WIN if p >= 0.5 else LOSS, "heavy", num=True)
        self.text(W - PAD, y + 2, f"{(1 - p) * 100:.0f}%", 40, MUTED, "heavy", anchor="rs", num=True)
        x0, x1, by = PAD, W - PAD, y + 22
        self.rect(x0, by, x1, by + 14, 7, fill=_mix(SF2, LOSS, 0.55))
        xm = x0 + (x1 - x0) * max(0.02, min(0.98, p))
        self.rect(x0, by, xm, by + 14, 7, fill=WIN)

    def team_hero(self, y0, a, o, rec_a, rec_o, center, center_label, tone_a=TEXT, tone_o=TEXT):
        """兩隊對峙的大卡：頭像、隊名、中間比分。"""
        h = 330
        self.rect(PAD - 20, y0, W - PAD + 20, y0 + h, 36, fill=SF)
        self.glow(PAD - 20, y0, W - PAD + 20, y0 + h, 36, [(0.18, _rgb(team_color(a[1]))), (0.82, _rgb(team_color(o[1])))])
        for cx, (name, key), rec in ((215, a, rec_a), (W - 215, o, rec_o)):
            self.avatar(cx, y0 + 112, 66, name, key)
            self.text(cx, y0 + 230, name, 32, TEXT, anchor="ms", maxw=300)
            if rec:
                self.text(cx, y0 + 270, rec, 24, TEXT2, "semi", anchor="ms", num=True)
        center(y0)
        self.text(W / 2, y0 + 262, center_label, 22, TEXT2, weight="regular", anchor="ms")
        return y0 + h

    def png(self) -> bytes:
        out = self.im.resize((W, self.h), Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "PNG")
        return buf.getvalue()


def _rec(std: dict, t: str) -> str:
    x = std.get(t) or {}
    return f"{int(x.get('w', 0))}-{int(x.get('l', 0))}-{int(x.get('t', 0))}" if x else ""


def _dates(s, e) -> str:
    return f"{s.month}/{s.day}–{e.month}/{e.day}" if s and e else ""


# ---------------------------------------------------------------- 本週對戰
def matchup_card(b, an) -> bytes:
    mp = an.my_proj()
    m = b.my_matchup
    lg = b.league
    final = bool(m and m.status == "postevent")
    rows = mp.rows
    std = an.standings()
    s, e = lg.weeks.get(lg.current_week, (None, None))
    H = 180 + 330 + 30 + (0 if final else 100) + 60 + len(rows) * 78 + 40 + 100
    c = Card(H)
    c.header(f"第 {lg.current_week} 週對戰", f"{lg.name}・{_dates(s, e)}", "最終比分" if final else "進行中")
    w, l, t = mp.cur_score

    def center(y0):
        x = W / 2
        c.text(x - 26, y0 + 172, str(w), 150, TEXT if w >= l else MUTED, "heavy", anchor="rs", num=True)
        c.text(x, y0 + 158, ":", 90, MUTED, "bold", anchor="ms", num=True)
        c.text(x + 26, y0 + 172, str(l), 150, TEXT if l >= w else MUTED, "heavy", anchor="ls", num=True)
        if t:
            c.text(x, y0 + 214, f"平手 {t}", 22, TIE, anchor="ms")
    y = c.team_hero(180, (b.team_name(b.me), b.me), (b.team_name(mp.opp), mp.opp),
                    _rec(std, b.me), _rec(std, mp.opp), center, "最終比分" if final else "目前比分")
    y += 30
    if not final:
        c.prob_bar(y + 34, mp.p_win)
        y += 100
    c.text(PAD + 110, y + 34, "我", 22, MUTED, anchor="ms")
    c.text(W / 2, y + 34, "類別", 22, MUTED, anchor="ms")
    c.text(W - PAD - 110, y + 34, "對手", 22, MUTED, anchor="ms")
    y += 60
    for i, r in enumerate(rows):
        cat = r["cat"]
        a_v, o_v = r["cur_me"], r["cur_opp"]
        lead = 0
        if a_v is not None and o_v is not None and abs(a_v - o_v) > 1e-9:
            lead = 1 if (a_v > o_v) == cat.higher_better else -1
        if i % 2 == 0:
            c.rect(PAD - 20, y, W - PAD + 20, y + 78, 18, fill=_mix(BG, SF, 0.7))
        cy = y + 39
        for side, v, on in ((-1, a_v, lead == 1), (1, o_v, lead == -1)):
            x = W / 2 + side * 330
            c.text(x, cy + 16, fmt_cat(cat, v), 46, TEXT if on else MUTED, "bold", anchor="ms", num=True)
            if on:
                c.circle(x - side * 104, cy + 1, 7, WIN)
        c.text(W / 2, cy - 2, cat.abbr, 28, TEXT, anchor="ms")
        if not final:
            bx0, bx1, by = W / 2 - 70, W / 2 + 70, cy + 14
            c.rect(bx0, by, bx1, by + 8, 4, fill=_mix(SF2, LOSS, 0.5))
            c.rect(bx0, by, bx0 + (bx1 - bx0) * max(0.04, min(0.96, r["pw"])), by + 8, 4, fill=WIN)
        y += 78
    c.footer()
    return c.png()


# ---------------------------------------------------------------- 戰力排名
def power_card(b, an) -> bytes:
    ap = an.allplay()
    order = an.power_order()
    power = ap["power"]
    std = an.standings()
    sim = an._memo.get("season_sim") if hasattr(an, "_memo") else None
    n_po = (sim or {}).get("n_playoff") or b.league.num_playoff_teams or 0
    lg = b.league
    RH = 92
    H = 190 + len(order) * RH + (34 if n_po else 0) + 40 + 100
    c = Card(H)
    c.header(f"第 {lg.current_week} 週戰力排名", f"{lg.name}・用現在的陣容跟每一隊對打的平均勝率")
    y = 190
    for i, t in enumerate(order):
        if n_po and i == n_po:
            c.line(PAD, y + 17, W - PAD, y + 17, _mix(BG, TIE, 0.45), 2)
            c.rect(W / 2 - 80, y + 2, W / 2 + 80, y + 32, 15, fill=BG)
            c.text(W / 2, y + 26, "季後賽線", 20, TIE, anchor="ms")
            y += 34
        me = t == b.me
        if me:
            c.rect(PAD - 20, y + 4, W - PAD + 20, y + RH - 4, 20, fill=_mix(SF, ACC, 0.12))
            c.rect(PAD - 20, y + 18, PAD - 12, y + RH - 18, 4, fill=ACC)
        elif i % 2 == 0:
            c.rect(PAD - 20, y + 4, W - PAD + 20, y + RH - 4, 20, fill=_mix(BG, SF, 0.7))
        cy = y + RH / 2
        c.text(PAD + 30, cy + 16, str(i + 1), 46, ACC if i < 3 else TEXT2, "heavy", anchor="ms", num=True)
        c.avatar(PAD + 108, cy, 30, b.team_name(t), t)
        c.text(PAD + 156, cy - 2, b.team_name(t), 30, TEXT, maxw=380)
        sub = _rec(std, t)
        sm = (sim or {}).get("teams", {}).get(t)
        if sm:
            sub += f"　季後賽 {sm.get('playoff', 0) * 100:.0f}%"
        c.text(PAD + 156, cy + 30, sub, 21, TEXT2, weight="regular")
        p = power.get(t, 0)
        bx0, bx1 = 640, 860
        c.rect(bx0, cy - 5, bx1, cy + 5, 5, fill=SF2)
        c.rect(bx0, cy - 5, bx0 + (bx1 - bx0) * max(0.03, p), cy + 5, 5, fill=ACC if me else _mix(INFO, TEXT2, 0.2))
        c.text(W - PAD, cy + 16, f"{p * 100:.0f}%", 46, TEXT, "bold", anchor="rs", num=True)
        y += RH
    c.footer()
    return c.png()


# ---------------------------------------------------------------- 週報
def report_card(b, rep: dict) -> bytes:
    lg = b.league
    c0 = Card(10)  # 先量文字高度
    award_lines = [(a, c0.wrap(f"{b.team_name(a['team'])}，{a['text']}", 27, W - 2 * PAD - 190)) for a in rep["awards"]]
    kings = rep["kings"]
    k_rows = (len(kings) + 2) // 3
    H = (190 + 50 + len(rep["results"]) * 84 + 30
         + (60 + sum(max(1, len(ls)) * 40 + 30 for _, ls in award_lines) if award_lines else 0)
         + (70 + k_rows * 118 if kings else 0) + 40 + 100)
    c = Card(H)
    c.header(f"第 {rep['week']} 週戰報", f"{lg.name}・{_dates(rep.get('start'), rep.get('end'))}", "週報")
    y = 190
    c.text(PAD, y + 30, "本週戰果", 26, ACC)
    y += 50
    for i, r in enumerate(rep["results"]):
        if i % 2 == 0:
            c.rect(PAD - 20, y, W - PAD + 20, y + 84, 18, fill=_mix(BG, SF, 0.7))
        cy = y + 42
        tie = r["wa"] == r["la"]
        c.avatar(PAD + 20, cy, 22, b.team_name(r["a"]), r["a"])
        c.text(W / 2 - 100, cy + 11, b.team_name(r["a"]), 30, TEXT if not tie else TEXT2, anchor="rs", maxw=300)
        c.text(W / 2, cy + 18, f"{r['wa']}:{r['la']}", 52, TEXT, "heavy", anchor="ms", num=True)
        c.text(W / 2 + 100, cy + 11, b.team_name(r["o"]), 30, TEXT2 if tie else MUTED, weight="regular", maxw=300)
        c.avatar(W - PAD - 20, cy, 22, b.team_name(r["o"]), r["o"])
        y += 84
    y += 30
    if award_lines:
        c.text(PAD, y + 30, "本週獎項", 26, ACC)
        y += 60
        for a, ls in award_lines:
            c.pill(PAD, y - 2, a["tag"], a["tone"], 24, solid=False)
            for j, ln in enumerate(ls):
                c.text(PAD + 190, y + 32 + j * 40, ln, 27, TEXT, weight="regular")
            y += max(1, len(ls)) * 40 + 30
    if kings:
        c.text(PAD, y + 30, "類別王", 26, ACC)
        y += 70
        cw = (W - 2 * PAD - 2 * 16) / 3
        for i, k in enumerate(kings):
            x = PAD + (i % 3) * (cw + 16)
            yy = y + (i // 3) * 118
            c.rect(x, yy, x + cw, yy + 102, 20, fill=SF)
            c.text(x + 20, yy + 34, k["cat"], 22, ACC)
            c.text(x + cw - 20, yy + 36, k["val"], 34, TEXT, "bold", anchor="rs", num=True)
            c.text(x + 20, yy + 80, b.team_name(k["team"]), 24, TEXT2, maxw=cw - 40)
        y += k_rows * 118
    c.footer()
    return c.png()


# ---------------------------------------------------------------- 下週預告
def preview_card(b, pv: dict, std: dict | None = None) -> bytes:
    mp, o = pv["mp"], pv["opp"]
    c0 = Card(10)
    focus = [(x, c0.wrap(x["text"], 26, W - 2 * PAD - 40)) for x in pv["focus"][:2]]
    groups = [("你佔優", "good", pv["edge"]), ("拉鋸", "warn", pv["swing"]), ("對手佔優", "bad", pv["behind"])]
    groups = [g for g in groups if g[2]]
    H = (190 + 330 + 30 + 100 + 60 + 250 + 40 + 60 + len(groups) * 64 + 30
         + (60 + sum(len(ls) * 38 + 70 for _, ls in focus) if focus else 0)
         + (120 if pv["picks"] else 0) + 40 + 100)
    c = Card(H)
    c.header(f"第 {pv['week']} 週預告", f"{b.league.name}・{_dates(pv['start'], pv['end'])}", "下週對手")
    std = std or {}

    def center(y0):
        x = W / 2
        c.text(x - 22, y0 + 165, f"{mp.exp_w:.1f}", 112, TEXT if mp.exp_w >= mp.exp_l else MUTED, "heavy", anchor="rs", num=True)
        c.text(x, y0 + 152, ":", 72, MUTED, "bold", anchor="ms", num=True)
        c.text(x + 22, y0 + 165, f"{mp.exp_l:.1f}", 112, TEXT if mp.exp_l >= mp.exp_w else MUTED, "heavy", anchor="ls", num=True)
    y = c.team_hero(190, (b.team_name(b.me), b.me), (b.team_name(o), o), _rec(std, b.me), _rec(std, o), center, "預估拿下幾個類別")
    y += 30
    c.prob_bar(y + 34, mp.p_win)
    y += 100
    # 每天能上場
    c.text(PAD, y + 30, "每天能上場幾人", 26, ACC)
    c.text(W - PAD, y + 30, f"合計 {pv['games_me']} vs {pv['games_opp']}・亮起來的是那天比較多的一方", 22, TEXT2,
           weight="regular", anchor="rs")
    y += 60
    c.rect(PAD - 20, y, W - PAD + 20, y + 250, 28, fill=SF)
    days = pv["days"]
    x0, cw = PAD + 90, (W - 2 * PAD - 90) / 7
    for i, dd in enumerate(days):
        cx = x0 + i * cw + cw / 2
        c.text(cx, y + 48, dd["wd"], 26, TEXT2, anchor="ms")
        c.text(cx, y + 76, f"{dd['date'].month}/{dd['date'].day}", 18, MUTED, "semi", anchor="ms", num=True)
        for row, (k, other, col) in enumerate((("me", "opp", ACC), ("opp", "me", INFO))):
            v, on = dd[k], dd[k] > dd[other]
            yy = y + 96 + row * 74
            c.rect(cx - cw / 2 + 6, yy, cx + cw / 2 - 6, yy + 64, 14, fill=col if on else SF2)
            c.text(cx, yy + 46, str(v), 38, (255, 255, 255) if on else TEXT2, "bold", anchor="ms", num=True)
    c.text(PAD, y + 140, "我", 24, ACC)
    c.text(PAD, y + 214, "對手", 24, _mix(INFO, TEXT, 0.3))
    y += 250 + 40
    # 類別
    c.text(PAD, y + 30, "類別預估", 26, ACC)
    y += 60
    for label, tone, cats in groups:
        c.text(PAD, y + 36, label, 26, TONE[tone])
        x = PAD + 150
        for cat in cats:
            wpill = c.tw(cat.abbr, 24) + 26
            if x + wpill > W - PAD:
                break
            x += c.pill(x, y + 4, cat.abbr, tone, 24) + 12
        y += 64
    y += 30
    if focus:
        c.text(PAD, y + 30, "對手重點", 26, ACC)
        y += 60
        for x_, ls in focus:
            hh = len(ls) * 38 + 56
            c.rect(PAD - 20, y, W - PAD + 20, y + hh, 22, fill=SF)
            c.text(PAD, y + 36, x_["title"], 22, TONE.get(x_["tone"], TEXT2))
            for j, ln in enumerate(ls):
                c.text(PAD, y + 76 + j * 38, ln, 26, TEXT, weight="regular")
            y += hh + 14
        y += 0
    if pv["picks"]:
        p = pv["picks"][0]
        pl = b.players.get(p["key"])
        y += 10
        c.rect(PAD - 20, y, W - PAD + 20, y + 96, 22, fill=_mix(SF, WIN, 0.12))
        c.text(PAD, y + 40, "建議補", 22, WIN)
        c.text(PAD, y + 78, f"{pl.name if pl else '?'}（下週 {p['games']} 場）", 30, TEXT, maxw=W - 2 * PAD - 200)
        c.text(W - PAD, y + 70, f"{p['gain']:+.1f} 類", 40, WIN, "bold", anchor="rs", num=False)
    c.footer()
    return c.png()


# ---------------------------------------------------------------- 球探報告
def scout_card(b, r: dict, insights: list[dict]) -> bytes:
    lg = b.league
    t = r["team"]
    c0 = Card(10)
    ins = [(x, c0.wrap(x["text"], 26, W - 2 * PAD - 40)) for x in insights[:6]]
    tr = r.get("trade") or {}
    deal = tr.get("deal")
    H = (190 + 250 + 30 + 150 + 10 + 60 + sum(len(ls) * 38 + 70 for _, ls in ins)
         + (116 if deal else 0) + 30 + 100)
    c = Card(H)
    c.header("球探報告", f"{lg.name}・第 {lg.current_week} 週", r.get("archetype", ""))
    y = 190
    c.rect(PAD - 20, y, W - PAD + 20, y + 250, 32, fill=SF)
    c.glow(PAD - 20, y, W - PAD + 20, y + 250, 32, [(0.15, _rgb(team_color(t)))])
    c.avatar(PAD + 70, y + 92, 60, b.team_name(t), t)
    c.text(PAD + 154, y + 86, b.team_name(t), 42, TEXT, maxw=W - 2 * PAD - 180)
    mg = r.get("manager")
    if mg:
        c.text(PAD + 154, y + 128, f"經理風格：{mg['style']}", 22, TEXT2, weight="regular")
    w_, l_, t_ = r["record"]
    tiles = [("排名", f"#{r['standing'] or '–'}"), ("戰績", f"{int(w_ or 0)}-{int(l_ or 0)}-{int(t_ or 0)}"),
             ("戰力", f"#{r['power_rank'] or '–'}")]
    tw_ = (W - 2 * PAD - 2 * 16) / 3
    for i, (lab, val) in enumerate(tiles):
        x = PAD + i * (tw_ + 16)
        c.rect(x, y + 160, x + tw_, y + 230, 18, fill=SF2)
        c.text(x + 20, y + 205, lab, 22, TEXT2, weight="regular")
        c.text(x + tw_ - 20, y + 210, val, 40, TEXT, "bold", anchor="rs", num=True)
    y += 250 + 30
    for label, tone, rows in (("強項", "good", r["strong"]), ("弱項", "bad", r["weak"])):
        c.text(PAD, y + 40, label, 26, TONE[tone])
        x = PAD + 100
        for row in rows:
            s_ = f"{row['cat'].abbr} 第 {row['rank']}"
            if x + c.tw(s_, 24) + 26 > W - PAD:
                break
            x += c.pill(x, y + 8, s_, tone, 24) + 12
        y += 70
    y += 10
    c.text(PAD, y + 30, "球探總評", 26, ACC)
    y += 60
    for x_, ls in ins:
        hh = len(ls) * 38 + 56
        c.rect(PAD - 20, y, W - PAD + 20, y + hh, 22, fill=SF)
        c.text(PAD, y + 36, x_["title"], 22, TONE.get(x_["tone"], TEXT2))
        for j, ln in enumerate(ls):
            c.text(PAD, y + 76 + j * 38, ln, 26, TEXT, weight="regular")
        y += hh + 14
    if deal:
        y += 6
        gp, kp = b.players.get(deal["give"]), b.players.get(deal["get"])
        c.rect(PAD - 20, y, W - PAD + 20, y + 110, 22, fill=_mix(SF, ACC, 0.12))
        c.text(PAD, y + 40, "建議交易", 22, ACC)
        c.text(PAD, y + 84, f"{gp.name if gp else '?'} 換 {kp.name if kp else '?'}", 30, TEXT, maxw=W - 2 * PAD - 260)
        c.text(W - PAD, y + 50, f"{deal['dp'] * 100:+.1f}%", 36, WIN if deal["dp"] >= 0 else LOSS, "bold", anchor="rs", num=True)
        c.text(W - PAD, y + 86, f"對方接受 {deal['accept'] * 100:.0f}%", 22, TEXT2, weight="regular", anchor="rs")
    c.footer()
    return c.png()


# ---------------------------------------------------------------- 交易提案（給對方看）
def trade_card(b, partner: str, give: list[str], get: list[str], ev: dict, st0: dict, msg: str) -> bytes:
    lg = b.league
    ranks = st0["ranks"].get(partner, {})
    n = len(ranks) or lg.num_teams
    weak = [a for a in sorted(ranks, key=lambda a: -ranks[a])[:3] if ranks[a] >= max(2, n - 3)]
    c0 = Card(10)
    body = [ln for ln in msg.split("\n")[1:] if ln.strip()]
    msg_lines = [ln2 for ln in body for ln2 in c0.wrap(ln, 26, W - 2 * PAD - 40)]
    q0, q1 = ev["power_partner"]
    show_power = q1 >= q0 - 0.005
    rows = max(len(give), len(get))
    H = (190 + 60 + rows * 150 + 30 + (70 if weak else 0) + (120 if show_power else 0)
         + 50 + len(msg_lines) * 38 + 40 + 30 + 100)
    c = Card(H)
    c.header("交易提案", f"給 {b.team_name(partner)}・{lg.name}", "提案")
    y = 190
    colw = (W - 2 * PAD - 60) / 2
    for i, (lab, tone, keys) in enumerate((("你拿到", "good", give), ("我拿到", "info", get))):
        x = PAD + i * (colw + 60)
        c.text(x, y + 34, lab, 26, TONE[tone])
        for j, k in enumerate(keys):
            p = b.players.get(k)
            if not p:
                continue
            yy = y + 60 + j * 150
            c.rect(x - 10, yy, x + colw + 10, yy + 136, 22, fill=SF)
            c.avatar(x + 42, yy + 52, 34, p.name, p.team)
            c.text(x + 90, yy + 50, p.name, 28, TEXT, maxw=colw - 100)
            c.text(x + 90, yy + 84, f"{p.team} · {', '.join(p.positions[:2]) if p.positions else ''}", 20, TEXT2, weight="regular")
            r = b.rates.get(k, {})
            z = b.zcat.get(k, {})
            cats = [cc for cc in lg.categories if cc.abbr in z and cc.abbr != "TO"]
            cats.sort(key=lambda cc: -(z[cc.abbr] + (1.5 if (i == 0 and cc.abbr in weak) else 0)))
            xs = x + 14
            for cc in cats[:3]:
                if cc.kind == "count":
                    v = r.get(cc.base)
                    s_ = f"{cc.abbr} {v:.1f}" if v is not None else ""
                else:
                    sv = (b.season.get(k) or {})
                    num_, den_ = sv.get(cc.num), sv.get(cc.den)
                    s_ = f"{cc.abbr} {fmt_cat(cc, num_ / den_)}" if num_ is not None and den_ else ""
                if not s_:
                    continue
                hit = i == 0 and cc.abbr in weak
                wpx = c.pill(xs, yy + 96, s_, "good" if hit else "", 18)
                xs += wpx + 8
    my_ = y + 60 + rows * 150 / 2
    c.text(W / 2, my_ - 4, "→", 30, MUTED, anchor="ms")
    c.text(W / 2, my_ + 26, "←", 30, MUTED, anchor="ms")
    y += 60 + rows * 150 + 30
    if weak:
        c.text(PAD, y + 36, "你比較缺", 26, TEXT2)
        x = PAD + 150
        for a in weak:
            x += c.pill(x, y + 4, f"{a} 第 {ranks[a]}", "bad", 24) + 12
        y += 70
    if show_power:
        c.rect(PAD - 20, y, W - PAD + 20, y + 100, 22, fill=_mix(SF, WIN, 0.12))
        c.text(PAD, y + 42, "你的戰力（跟每一隊對打的平均勝率）", 22, WIN)
        c.text(PAD, y + 84, f"{q0 * 100:.0f}%", 36, TEXT2, "bold", num=True)
        c.text(PAD + 80, y + 82, "→", 30, MUTED)
        c.text(PAD + 130, y + 84, f"{q1 * 100:.0f}%", 36, TEXT, "bold", num=True)
        c.text(W - PAD, y + 76, f"{(q1 - q0) * 100:+.1f}", 44, WIN, "heavy", anchor="rs", num=True)
        y += 120
    c.text(PAD, y + 34, "提案", 26, ACC)
    y += 50
    c.rect(PAD - 20, y, W - PAD + 20, y + len(msg_lines) * 38 + 40, 22, fill=SF)
    for j, ln in enumerate(msg_lines):
        c.text(PAD, y + 46 + j * 38, ln, 26, TEXT, weight="regular")
    c.footer()
    return c.png()
