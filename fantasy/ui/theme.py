"""設計系統：顏色、字體、間距。所有畫面共用同一套樣式。"""
from __future__ import annotations

import streamlit as st

ACCENT = "#E8833A"
WIN = "#1F9D55"
TIE = "#D69E2E"
LOSS = "#D64545"
TEXT = "#1F2328"
MUTED = "#6B7280"
BORDER = "#E7E8EC"
SOFT = "#F5F6F8"
TEAM_COLORS = ["#E8833A", "#3B82F6", "#10B981", "#8B5CF6", "#EF4444", "#0EA5E9", "#F59E0B",
               "#14B8A6", "#EC4899", "#6366F1", "#84CC16", "#64748B"]
FONT = ('-apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", '
        '"Segoe UI", Roboto, "Helvetica Neue", sans-serif')

CSS = f"""
<style>
:root {{
  --bz-accent:{ACCENT}; --bz-win:{WIN}; --bz-tie:{TIE}; --bz-loss:{LOSS};
  --bz-text:{TEXT}; --bz-muted:{MUTED}; --bz-border:{BORDER}; --bz-soft:{SOFT};
  --bz-radius: 14px;
}}
html, body, .stApp, .stMarkdown, .stMarkdown p, button, input, textarea, select, label {{ font-family: {FONT} !important; }}
.block-container {{ padding: 2.4rem .75rem 2rem .75rem; max-width: 760px; }}
h1, h2, h3, h4 {{ letter-spacing: -.01em; }}
.bz-num, .bz-num * {{ font-variant-numeric: tabular-nums; }}
@media (max-width: 640px) {{
  [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: .45rem !important; }}
  [data-testid="stColumn"], [data-testid="column"] {{ min-width: 0 !important; }}
}}
[data-testid="stButtonGroup"] button {{ padding-left: .55rem !important; padding-right: .55rem !important; min-width: 0 !important; }}
[data-testid="stTabs"] [role="tab"] p {{ font-size: .92rem; }}
[data-testid="stExpander"] details {{ border-radius: var(--bz-radius); border-color: var(--bz-border); }}

/* 頁首 */
.bz-head {{ display:flex; align-items:center; gap:.6rem; margin: .1rem 0 .55rem 0; }}
.bz-head .lg {{ font-size: 1.12rem; font-weight: 700; color: var(--bz-text); line-height:1.2; }}
.bz-head .sub {{ font-size: .76rem; color: var(--bz-muted); }}
.bz-tag {{ display:inline-block; padding:.05rem .45rem; border-radius:999px; font-size:.7rem; font-weight:600;
          background: rgba(232,131,58,.14); color:#B45F1E; vertical-align: middle; margin-left:.3rem; }}

/* 卡片與區塊 */
.bz-card {{ background:#fff; border:1px solid var(--bz-border); border-radius: var(--bz-radius);
           padding: .8rem .9rem; margin: .5rem 0; box-shadow: 0 1px 2px rgba(16,24,40,.04); }}
.bz-sec {{ margin: 1.1rem 0 .35rem 0; }}
.bz-sec .t {{ font-size: 1rem; font-weight: 700; color: var(--bz-text); }}
.bz-sec .c {{ font-size: .78rem; color: var(--bz-muted); margin-top:.1rem; }}
.bz-empty {{ border: 1px dashed var(--bz-border); border-radius: var(--bz-radius); padding: .8rem; text-align:center;
            color: var(--bz-muted); font-size: .85rem; margin: .4rem 0; }}
.bz-note {{ font-size: .76rem; color: var(--bz-muted); margin: .25rem 0 .6rem 0; }}
.bz-fresh {{ font-size: .72rem; color: var(--bz-muted); }}

/* 對戰主卡 */
.bz-hero {{ background: linear-gradient(180deg, #FFF7F0 0%, #FFFFFF 70%); border:1px solid #F3E2D3;
           border-radius: 18px; padding: .9rem .9rem .75rem .9rem; margin: .3rem 0 .6rem 0; }}
.bz-hero .row {{ display:grid; grid-template-columns: 1fr auto 1fr; align-items:center; gap:.4rem; }}
.bz-hero .team {{ display:flex; flex-direction:column; align-items:center; text-align:center; min-width:0; }}
.bz-hero .team .nm {{ font-weight:700; font-size:.92rem; margin-top:.3rem; max-width:100%; overflow:hidden;
                      text-overflow:ellipsis; white-space:nowrap; }}
.bz-hero .team .who {{ font-size:.7rem; color: var(--bz-muted); }}
.bz-hero .score {{ text-align:center; }}
.bz-hero .score .big {{ font-size: 1.9rem; font-weight: 800; letter-spacing: .02em; font-variant-numeric: tabular-nums; }}
.bz-hero .score .lb {{ font-size:.7rem; color: var(--bz-muted); }}
.bz-hero .foot {{ display:flex; justify-content:space-between; font-size:.8rem; color: var(--bz-muted); margin-top:.45rem; }}
.bz-hero .foot b {{ color: var(--bz-text); font-size: .95rem; font-variant-numeric: tabular-nums; }}

/* 機率條 */
.bz-pbar {{ display:flex; height:10px; border-radius:999px; overflow:hidden; background: var(--bz-soft); margin-top:.6rem; }}
.bz-pbar span {{ display:block; height:100%; }}
.bz-pbar .w {{ background: var(--bz-win); }} .bz-pbar .t {{ background: var(--bz-tie); }} .bz-pbar .l {{ background: var(--bz-loss); }}
.bz-mini {{ display:inline-block; width:64px; height:7px; border-radius:999px; background: var(--bz-soft); vertical-align: middle;
           overflow:hidden; margin-right:.35rem; }}
.bz-mini span {{ display:block; height:100%; border-radius:999px; }}

/* 類別拔河 */
.bz-cats {{ background:#fff; border:1px solid var(--bz-border); border-radius: var(--bz-radius); padding:.25rem .7rem; }}
.bz-cat {{ display:grid; grid-template-columns: 3.1rem 3.7rem 1fr 3.7rem 2.6rem; align-items:center; gap:.4rem;
          padding:.45rem 0; border-bottom:1px solid #F0F1F4; font-variant-numeric: tabular-nums; }}
.bz-cat:last-child {{ border-bottom:none; }}
.bz-cat .lb {{ font-weight:700; font-size:.82rem; }}
.bz-cat .lb small {{ display:block; font-weight:400; font-size:.64rem; color: var(--bz-muted); }}
.bz-cat .v {{ font-size:.86rem; font-weight:600; }}
.bz-cat .v small {{ display:block; font-size:.66rem; font-weight:400; color: var(--bz-muted); }}
.bz-cat .v.r {{ text-align:right; }}
.bz-cat .bar {{ position:relative; height:8px; border-radius:999px; background: rgba(214,69,69,.22); overflow:hidden; }}
.bz-cat .bar .f {{ position:absolute; left:0; top:0; bottom:0; background: var(--bz-win); border-radius:999px 0 0 999px; }}
.bz-cat .bar .m {{ position:absolute; left:50%; top:-2px; bottom:-2px; width:2px; background:#fff; }}
.bz-cat .p {{ text-align:right; font-weight:700; font-size:.84rem; }}
.bz-cat.tight {{ background: linear-gradient(90deg, rgba(214,158,46,.10), rgba(214,158,46,0)); }}
.bz-cats-head {{ display:grid; grid-template-columns: 3.1rem 3.7rem 1fr 3.7rem 2.6rem; gap:.4rem; font-size:.68rem;
                color: var(--bz-muted); padding:.45rem 0 .1rem 0; }}
.bz-cats-head .r {{ text-align:right; }}

/* 標籤 */
.bz-pill {{ display:inline-block; padding:.08rem .5rem; border-radius:999px; font-size:.7rem; font-weight:600;
           margin: .1rem .25rem .1rem 0; white-space: nowrap; background: var(--bz-soft); color: var(--bz-muted); }}
.bz-pill.good {{ background: rgba(31,157,85,.12); color:#137A40; }}
.bz-pill.bad  {{ background: rgba(214,69,69,.12); color:#B42318; }}
.bz-pill.warn {{ background: rgba(214,158,46,.16); color:#8A5A0B; }}
.bz-pill.info {{ background: rgba(59,130,246,.12); color:#1D4ED8; }}
.bz-pill.accent {{ background: rgba(232,131,58,.14); color:#B45F1E; }}

/* 頭像 */
.bz-av {{ display:inline-flex; align-items:center; justify-content:center; width:34px; height:34px; border-radius:50%;
         color:#fff; font-size:.74rem; font-weight:700; flex-shrink:0; object-fit:cover; background:#CBD5E1; }}
.bz-av.lg {{ width:46px; height:46px; font-size:.95rem; }}

/* 球員列 */
.bz-list {{ background:#fff; border:1px solid var(--bz-border); border-radius: var(--bz-radius); padding: .1rem .75rem; margin:.35rem 0 .7rem 0; }}
.bz-prow {{ display:flex; align-items:flex-start; gap:.6rem; padding:.6rem 0; border-bottom:1px solid #F0F1F4; }}
.bz-prow:last-child {{ border-bottom:none; }}
.bz-prow .mid {{ flex:1; min-width:0; }}
.bz-prow .nm {{ font-weight:650; font-size:.92rem; color: var(--bz-text); }}
.bz-prow .meta {{ font-size:.72rem; color: var(--bz-muted); font-weight:400; margin-left:.25rem; }}
.bz-prow .sub {{ font-size:.78rem; color: #4B5563; margin-top:.15rem; line-height:1.45; }}
.bz-prow .right {{ text-align:right; font-variant-numeric: tabular-nums; white-space:nowrap; }}
.bz-prow .right .big {{ font-weight:800; font-size:1rem; }}
.bz-prow .right .sm {{ font-size:.68rem; color: var(--bz-muted); }}
.bz-good {{ color: var(--bz-win) !important; }} .bz-bad {{ color: var(--bz-loss) !important; }} .bz-warn {{ color: #B7791F !important; }}

/* 今日行動 */
.bz-acts {{ display:flex; flex-direction:column; gap:.45rem; margin:.2rem 0 .6rem 0; }}
.bz-act {{ display:flex; gap:.6rem; align-items:flex-start; background:#fff; border:1px solid var(--bz-border);
          border-left:4px solid var(--bz-muted); border-radius: 12px; padding:.55rem .7rem; }}
.bz-act.good {{ border-left-color: var(--bz-win); }} .bz-act.warn {{ border-left-color: var(--bz-tie); }}
.bz-act.bad {{ border-left-color: var(--bz-loss); }} .bz-act.info {{ border-left-color: #3B82F6; }}
.bz-act .ic {{ font-size:1.1rem; line-height:1.3; }}
.bz-act .t {{ font-weight:650; font-size:.88rem; }}
.bz-act .s {{ font-size:.76rem; color: var(--bz-muted); margin-top:.1rem; }}
.bz-act .go {{ margin-left:auto; font-size:.7rem; color: var(--bz-muted); white-space:nowrap; padding-top:.15rem; }}

/* 數字方塊 */
.bz-tiles {{ display:grid; grid-template-columns: repeat(3, 1fr); gap:.5rem; margin:.3rem 0 .6rem 0; }}
.bz-tile {{ background:#fff; border:1px solid var(--bz-border); border-radius: 12px; padding:.55rem .65rem; }}
.bz-tile .l {{ font-size:.7rem; color: var(--bz-muted); }}
.bz-tile .v {{ font-size:1.25rem; font-weight:800; font-variant-numeric: tabular-nums; margin-top:.05rem; }}
.bz-tile .s {{ font-size:.68rem; color: var(--bz-muted); }}

/* 表格 */
.bz-wrap {{ overflow-x:auto; -webkit-overflow-scrolling: touch; border:1px solid var(--bz-border); border-radius: var(--bz-radius);
           background:#fff; margin:.35rem 0 .8rem 0; }}
table.bz {{ border-collapse: collapse; width:100%; font-size:.84rem; font-variant-numeric: tabular-nums; }}
table.bz th {{ background: var(--bz-soft); color: var(--bz-muted); font-weight:600; font-size:.72rem; padding:.45rem .45rem;
              text-align:left; white-space:nowrap; border-bottom:1px solid var(--bz-border); }}
table.bz td {{ padding:.42rem .45rem; border-bottom:1px solid #F0F1F4; vertical-align: middle; }}
table.bz tr:last-child td {{ border-bottom:none; }}
table.bz td.r, table.bz th.r {{ text-align:right; }}
table.bz td.c, table.bz th.c {{ text-align:center; }}
table.bz tr.me td {{ background: rgba(232,131,58,.07); font-weight:600; }}
table.heat th, table.heat td {{ padding:.38rem .2rem; font-size:.76rem; }}
table.heat td:first-child, table.heat th:first-child {{ white-space:nowrap; padding-left:.5rem; }}

/* 週報 */
.bz-report h4 {{ margin:.9rem 0 .3rem 0; font-size:.95rem; }}
.bz-report p {{ margin:.15rem 0; font-size:.88rem; line-height:1.55; }}
.bz-foot {{ font-size:.7rem; color: var(--bz-muted); text-align:center; margin-top:2.2rem; }}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def team_color(key: str) -> str:
    h = 0
    for ch in key or "":
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return TEAM_COLORS[h % len(TEAM_COLORS)]


def style_chart(ch):
    """Altair 圖表統一樣式。"""
    return (ch.configure(font=FONT)
            .configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor="#EEF0F3", domainColor=BORDER,
                            tickColor=BORDER, labelFontSize=11)
            .configure_legend(labelColor=MUTED, titleColor=MUTED))
