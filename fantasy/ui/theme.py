"""設計系統 v6（深色運動風・計分板）。

參考：Apple Sports（一眼看比分、窄體粗數字、淡漸層、低調的次要控制）、
Yahoo 2025 改版（間距縮小、整張卡片可點）、ESPN 2025 改版（比分固定在上方、可左右滑看聯盟對戰），
並避開 ESPN 改版被抱怨的「字級亂、畫面太放大、全部混在一起」。

字級：11 / 12 / 13 / 15 / 17 / 20，數字另用窄體 BZNum。間距：4 的倍數。
"""
from __future__ import annotations

import streamlit as st

from fantasy.core.models import norm_team
from fantasy.ui.fonts import font_css

# ---- 顏色 ----
BG = "#0A0D12"
SURFACE = "#12161E"
SURFACE2 = "#1A1F29"
BORDER = "#232A36"
TEXT = "#F2F4F7"
TEXT2 = "#A9B0BC"
MUTED = "#6F7787"
ACCENT = "#FF7A1A"
WIN = "#22C55E"
TIE = "#F5B83D"
LOSS = "#F2545B"
INFO = "#4C8DFF"
TEAM_COLORS = ["#FF7A1A", "#4C8DFF", "#22C55E", "#A78BFA", "#F2545B", "#22D3EE", "#F5B83D",
               "#2DD4BF", "#F472B6", "#818CF8", "#A3E635", "#94A3B8"]
NBA_COLORS = {
    "ATL": "#E03A3E", "BOS": "#007A33", "BKN": "#6B7280", "CHA": "#00788C", "CHI": "#CE1141", "CLE": "#860038",
    "DAL": "#0064B1", "DEN": "#1D428A", "DET": "#C8102E", "GSW": "#1D428A", "HOU": "#CE1141", "IND": "#002D62",
    "LAC": "#C8102E", "LAL": "#552583", "MEM": "#5D76A9", "MIA": "#98002E", "MIL": "#00471B", "MIN": "#236192",
    "NOP": "#0C2340", "NYK": "#F58426", "OKC": "#007AC1", "ORL": "#0077C0", "PHI": "#006BB6", "PHX": "#E56020",
    "POR": "#E03A3E", "SAC": "#5A2D81", "SAS": "#6B7280", "TOR": "#CE1141", "UTA": "#3E2680", "WAS": "#002B5C",
}
FONT = ('-apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", '
        '"Segoe UI", Roboto, "Helvetica Neue", sans-serif')
NUM = "'BZNum', 'Barlow Condensed', 'Arial Narrow', sans-serif"

CSS = f"""
<style>
{font_css()}
:root {{
  --bg:{BG}; --sf:{SURFACE}; --sf2:{SURFACE2}; --bd:{BORDER}; --tx:{TEXT}; --tx2:{TEXT2}; --mu:{MUTED};
  --ac:{ACCENT}; --win:{WIN}; --tie:{TIE}; --loss:{LOSS}; --info:{INFO};
  --line: rgba(255,255,255,.06); --r: 14px; --num: {NUM};
}}
html, body, .stApp, .stMarkdown, .stMarkdown p, button, input, textarea, select, label {{ font-family: {FONT} !important; }}
.stApp {{ background: var(--bg); color: var(--tx); }}
header[data-testid="stHeader"], [data-testid="stSidebarCollapsedControl"], section[data-testid="stSidebar"] {{ display: none !important; }}
.block-container {{ padding: .6rem .8rem 6.5rem .8rem; max-width: 680px; }}
[data-testid="stVerticalBlock"] {{ gap: .55rem; }}
[data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[data-testid="stMarkdownContainer"] > p:last-child {{ margin-bottom: 0; }}
.stMarkdown p {{ font-size: .94rem; line-height: 1.5; }}
.bz-n, .bz-n * {{ font-family: var(--num) !important; font-variant-numeric: tabular-nums; letter-spacing: .01em; }}
@media (max-width: 640px) {{
  [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: .5rem !important; }}
  [data-testid="stColumn"], [data-testid="column"] {{ min-width: 0 !important; }}
}}
/* 輸入元件 */
.stButton button, .stLinkButton a, .stDownloadButton button {{ min-height: 44px; border-radius: 12px !important; font-weight: 650;
  background: var(--sf) !important; border: 1px solid var(--bd) !important; }}
.stButton button:hover {{ border-color: #3A4354 !important; }}
.stButton button[kind="primary"] {{ background: var(--ac) !important; border-color: var(--ac) !important; color: #fff !important; }}
div[data-baseweb="select"] > div {{ min-height: 44px; border-radius: 12px; background: var(--sf); border-color: var(--bd); }}
.stSelectbox label p, .stMultiSelect label p, .stRadio label p, .stToggle label p, .stSegmentedControl label p {{ font-size: .8rem; color: var(--tx2); }}
[data-testid="stExpander"] details {{ border-radius: var(--r); border: none; background: var(--sf); }}
[data-testid="stExpander"] summary {{ min-height: 46px; padding: .2rem .9rem; }}
[data-testid="stExpander"] summary p {{ font-weight: 650; font-size: .92rem; }}
[data-testid="stExpander"] [data-testid="stExpanderDetails"] {{ padding: 0 .7rem .7rem .7rem; }}

/* ---- 底部導覽 ---- */
.st-key-nav {{ position: fixed; left: 0; right: 0; bottom: 0; z-index: 1000; width: 100% !important;
  background: rgba(10,13,18,.92); backdrop-filter: saturate(180%) blur(18px); -webkit-backdrop-filter: saturate(180%) blur(18px);
  border-top: 1px solid var(--line); padding: 2px 6px calc(2px + env(safe-area-inset-bottom)); }}
.st-key-nav [data-testid="stButtonGroup"] {{ width: 100%; }}
.st-key-nav [role="radiogroup"] {{ display: grid !important; grid-template-columns: repeat(5, 1fr); gap: 0;
  width: 100%; max-width: 560px; margin: 0 auto; }}
.st-key-nav button {{ border: none !important; background: transparent !important; box-shadow: none !important;
  border-radius: 12px !important; min-height: 54px; padding: 2px 0 !important; color: var(--mu) !important; }}
.st-key-nav button > div > span {{ display: flex !important; flex-direction: column !important; align-items: center !important; gap: 0; }}
.st-key-nav button [data-testid="stIconMaterial"] {{ font-size: 1.45rem !important; margin: 0 !important; }}
.st-key-nav button p {{ font-size: .68rem !important; font-weight: 650; }}
.st-key-nav button[aria-checked="true"] {{ color: var(--tx) !important; }}
.st-key-nav button[aria-checked="true"] [data-testid="stIconMaterial"] {{ color: var(--ac); }}

/* ---- 子分頁：低調的分段控制（Apple Sports 的作法） ---- */
[class*="st-key-sub_"] [data-testid="stButtonGroup"] {{ width: 100%; overflow-x: auto; scrollbar-width: none;
  background: var(--sf); border-radius: 12px; padding: 3px; }}
[class*="st-key-sub_"] [data-testid="stButtonGroup"]::-webkit-scrollbar {{ display: none; }}
[class*="st-key-sub_"] [role="radiogroup"] {{ display: flex !important; flex-wrap: nowrap !important; gap: 2px; width: 100%; }}
[class*="st-key-sub_"] button {{ flex: 1 0 auto; border: none !important; border-radius: 9px !important; background: transparent !important;
  min-height: 34px; padding: 0 .7rem !important; color: var(--mu) !important; box-shadow: none !important; }}
[class*="st-key-sub_"] button p {{ font-size: .84rem !important; font-weight: 650; white-space: nowrap; }}
[class*="st-key-sub_"] button[aria-checked="true"] {{ background: #2A303C !important; color: var(--tx) !important; }}
/* 多選標籤：低調、用色條對應圖例 */
[data-testid="stMultiSelect"] span[data-tag] {{ background: #2A303C !important; border-radius: 8px !important; color: var(--tx) !important; }}
[data-testid="stMultiSelect"] span[data-tag] span {{ color: var(--tx) !important; font-weight: 650; }}
[data-testid="stMultiSelect"] span[data-tag] button {{ color: var(--mu) !important; }}
.st-key-data_radar span[data-tag-index="0"] {{ box-shadow: inset 3px 0 0 #FF7A1A; }}
.st-key-data_radar span[data-tag-index="1"] {{ box-shadow: inset 3px 0 0 #4C8DFF; }}
.st-key-data_radar span[data-tag-index="2"] {{ box-shadow: inset 3px 0 0 #22C55E; }}
.st-key-data_radar span[data-tag-index="3"] {{ box-shadow: inset 3px 0 0 #C084FC; }}
/* 其他分段控制：同一套低調樣式 */
[data-testid="stButtonGroup"] {{ background: var(--sf); border-radius: 12px; padding: 3px; max-width: 100%; overflow-x: auto; scrollbar-width: none; }}
[data-testid="stButtonGroup"] [role="radiogroup"], [data-testid="stButtonGroup"] > div {{ gap: 2px; flex-wrap: nowrap; }}
[data-testid="stButtonGroup"] button {{ min-height: 34px; border: none !important; border-radius: 9px !important; background: transparent !important;
  color: var(--mu) !important; box-shadow: none !important; padding: 0 .75rem !important; }}
[data-testid="stButtonGroup"] button {{ flex: 0 0 auto !important; min-width: max-content !important; }}
[data-testid="stButtonGroup"] button p {{ font-size: .84rem !important; font-weight: 650; white-space: nowrap; overflow: visible !important;
  text-overflow: clip !important; }}
[data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: #2A303C !important; color: var(--tx) !important; }}
[class*="st-key-sub_"] {{ width: 100% !important; }}
.st-key-nav [data-testid="stButtonGroup"] {{ background: transparent; padding: 0; overflow: visible; }}

/* ---- 整張卡片可點：透明按鈕蓋在卡片上 ---- */
[class*="st-key-tap_"] {{ position: relative; gap: 0 !important; }}
[class*="st-key-tap_"] [data-testid="stElementContainer"]:has(.stButton) {{ position: absolute !important; inset: 0;
  width: 100% !important; height: 100% !important; z-index: 3; margin: 0; }}
[class*="st-key-tap_"] .stButton, [class*="st-key-tap_"] .stButton button {{ width: 100% !important; height: 100% !important;
  opacity: 0; min-height: 0; }}
[class*="st-key-tap_"]:active .bz-act {{ background: var(--sf2); }}

/* ---- 固定在上方的比分列 ---- */
:has(> .st-key-pin) {{ position: sticky; top: 0; z-index: 60; }}
:has(> .st-key-heroB) {{ margin-top: -.55rem; }}

/* ---- 頁首 ---- */
.bz-head {{ display:flex; align-items:center; gap:.6rem; padding: .2rem 0; }}
.bz-head .lg {{ font-size: .95rem; font-weight: 750; color: var(--tx); line-height:1.2; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-head .sub {{ font-size: .74rem; color: var(--mu); }}
.bz-tag {{ display:inline-block; padding:0 .4rem; border-radius:5px; font-size:.64rem; font-weight:750;
          background: rgba(255,122,26,.16); color: var(--ac); vertical-align: 2px; margin-left:.3rem; }}
.st-key-refresh_top button {{ min-height: 36px; border-radius: 10px !important; padding: 0 !important; }}

/* ---- 區塊 ---- */
.bz-card {{ background: var(--sf); border-radius: var(--r); padding: .8rem .9rem; }}
.bz-card .sub {{ color: var(--tx2); font-size: .88rem; line-height: 1.6; }}
.bz-sec {{ margin: .75rem .15rem -.15rem .15rem; }}
.bz-sec summary {{ list-style:none; cursor:pointer; display:flex; align-items:center; gap:.4rem; }}
.bz-sec summary::-webkit-details-marker {{ display:none; }}
.bz-sec .hd {{ display:flex; align-items:center; gap:.4rem; }}
.bz-sec .t {{ font-size: 1.02rem; font-weight: 800; color: var(--tx); }}
.bz-sec .rt {{ margin-left:auto; }}
.bz-sec .i, .bz-tip .i {{ display:inline-flex; align-items:center; justify-content:center; width:16px; height:16px; border-radius:50%;
  border:1.5px solid #3D4553; color: var(--mu); font-size:.6rem; font-weight:800; font-style: italic; font-family: Georgia, serif; }}
.bz-sec[open] .i {{ border-color: var(--ac); color: var(--ac); }}
.bz-sec .c, .bz-tip > div {{ font-size: .84rem; color: var(--tx2); margin-top:.4rem; line-height:1.6; background: var(--sf);
  border-radius: 12px; padding: .55rem .75rem; }}
.bz-tip {{ margin: 0 .15rem .15rem .15rem; }}
.bz-tip summary {{ list-style:none; cursor:pointer; display:inline-flex; align-items:center; gap:.3rem; font-size:.76rem; color: var(--mu); }}
.bz-tip summary::-webkit-details-marker {{ display:none; }}
.bz-empty {{ background: var(--sf); border-radius: var(--r); padding: .9rem; text-align:center; color: var(--mu); font-size: .88rem; }}
.bz-note {{ font-size: .8rem; color: var(--mu); line-height: 1.55; }}
.bz-note.show {{ background: rgba(245,184,61,.09); color: #FCD34D; border-radius: 12px; padding:.55rem .75rem; }}
.bz-fresh {{ font-size: .74rem; color: var(--mu); }}
.bz-good {{ color: var(--win) !important; }} .bz-bad {{ color: var(--loss) !important; }} .bz-warn {{ color: var(--tie) !important; }}

/* ---- 對戰主卡（上半固定、下半捲走） ---- */
.bz-sb {{ position: relative; overflow: hidden; border-radius: 18px 18px 0 0; padding: .7rem .9rem .55rem .9rem;
  background: var(--sf); }}
.bz-sb::before {{ content:""; position:absolute; inset:0; pointer-events:none;
  background: linear-gradient(100deg, var(--ca) 0%, transparent 38%, transparent 62%, var(--cb) 100%); opacity:.28; }}
.bz-sb .wk {{ position:relative; font-size:.7rem; color: var(--tx2); text-align:center; letter-spacing:.02em; }}
.bz-sb .row {{ position:relative; display:grid; grid-template-columns: 1fr auto 1fr; align-items:center; gap:.5rem; margin-top:.25rem; }}
.bz-sb .tm {{ display:flex; align-items:center; gap:.5rem; min-width:0; }}
.bz-sb .tm.r {{ flex-direction: row-reverse; text-align:right; }}
.bz-sb .tm .nm {{ font-size:.84rem; font-weight:750; color: var(--tx); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-sb .tm .who {{ font-size:.66rem; color: var(--tx2); }}
.bz-sb .sc {{ font-family: var(--num); font-weight: 800; font-size: 2.6rem; line-height: 1; color: #fff; letter-spacing: .02em;
  font-variant-numeric: tabular-nums; }}
.bz-sb .sc.txt {{ font-size: 2rem; }}
.bz-sb .sc i {{ font-style: normal; color: var(--mu); font-weight: 600; margin: 0 .12em; }}
.bz-sb .sc .lead {{ color: #fff; }} .bz-sb .sc .trail {{ color: #C9CED6; }}
.bz-hb {{ background: var(--sf); border-radius: 0 0 18px 18px; padding: .3rem .9rem .8rem .9rem; }}
.bz-wp {{ display:flex; align-items:center; gap:.55rem; }}
.bz-wp .p {{ font-family: var(--num); font-weight: 800; font-size: 1.35rem; font-variant-numeric: tabular-nums; min-width: 2.7rem; }}
.bz-wp .p.r {{ text-align:right; }}
.bz-wp .bar {{ flex:1; height: 8px; border-radius: 999px; background: var(--loss); overflow:hidden; display:flex; }}
.bz-wp .bar span {{ display:block; height:100%; }}
.bz-hb .vd {{ text-align:center; font-size:.92rem; font-weight:800; margin-top:.35rem; }}
.bz-hb .meta {{ display:flex; justify-content:center; gap:.4rem; flex-wrap:wrap; margin-top:.45rem; }}
.bz-chip {{ display:inline-flex; align-items:center; gap:.3rem; background: var(--sf2); border-radius: 8px; padding: .22rem .5rem;
  font-size: .74rem; color: var(--tx2); white-space:nowrap; }}
.bz-chip b {{ font-family: var(--num); font-size: .95rem; color: var(--tx); font-weight: 700; }}

/* ---- 類別計分板 ---- */
.bz-cb {{ background: var(--sf); border-radius: var(--r); padding: .15rem .8rem .3rem .8rem; }}
.bz-cb .hdr {{ display:grid; grid-template-columns: 1fr 5.6rem 1fr; padding: .55rem 0 .35rem 0; font-size:.7rem; color: var(--mu);
  border-bottom: 1px solid var(--line); }}
.bz-cb .hdr span:nth-child(2) {{ text-align:center; }} .bz-cb .hdr span:last-child {{ text-align:right; }}
.bz-cb .rw {{ display:grid; grid-template-columns: 1fr 5.6rem 1fr; align-items:center; padding: .42rem 0; border-bottom: 1px solid var(--line); }}
.bz-cb .rw:last-child {{ border-bottom: none; }}
.bz-cb .v {{ font-family: var(--num); font-weight: 700; font-size: 1.28rem; color: #7D8596; font-variant-numeric: tabular-nums; line-height:1.05; }}
.bz-cb .v.on {{ color: var(--tx); }}
.bz-cb .v small {{ display:block; font-family: {FONT}; font-weight: 500; font-size: .62rem; color: var(--mu); margin-top:.1rem; }}
.bz-cb .v.vr {{ text-align:right; }}
.bz-cb .v .dot {{ display:inline-block; width:6px; height:6px; border-radius:50%; background: var(--win); vertical-align: middle; margin: 0 .3rem; }}
.bz-cb .v.vr .dot {{ background: var(--loss); }}
.bz-cb .c {{ text-align:center; }}
.bz-cb .c .a {{ font-family: var(--num); font-weight: 700; font-size: .98rem; color: var(--tx); letter-spacing:.03em; }}
.bz-cb .c .z {{ font-size: .62rem; color: var(--mu); }}
.bz-cb .c .pb {{ height: 4px; border-radius: 999px; background: rgba(242,84,91,.55); margin: .22rem .35rem 0 .35rem; overflow:hidden; }}
.bz-cb .c .pb span {{ display:block; height:100%; border-radius:999px; }}
.bz-cb .c .pp {{ font-family: var(--num); font-size: .78rem; font-weight: 700; margin-top: .1rem; }}
.bz-cnt {{ display:flex; gap:.4rem; }}
.bz-cnt span {{ font-size:.74rem; color: var(--tx2); background: var(--sf2); border-radius: 7px; padding:.12rem .45rem; }}
.bz-cnt b {{ font-family: var(--num); font-size: .92rem; margin-right:.15rem; }}

/* ---- 標籤 ---- */
.bz-pill {{ display:inline-block; padding:.08rem .42rem; border-radius:6px; font-size:.7rem; font-weight:700;
           margin: .1rem .22rem .1rem 0; white-space: nowrap; background: var(--sf2); color: var(--tx2); }}
.bz-pill.good {{ background: rgba(34,197,94,.14); color: #4ADE80; }}
.bz-pill.bad  {{ background: rgba(242,84,91,.14); color: #F87171; }}
.bz-pill.warn {{ background: rgba(245,184,61,.14); color: #FCD34D; }}
.bz-pill.info {{ background: rgba(76,141,255,.14); color: #93B8FF; }}
.bz-pill.accent {{ background: rgba(255,122,26,.14); color: #FFA05C; }}

/* ---- 頭像 ---- */
.bz-av {{ display:inline-flex; align-items:center; justify-content:center; width:36px; height:36px; border-radius:50%;
         color:#fff; font-size:.72rem; font-weight:800; flex-shrink:0; object-fit:cover; background:#334155; }}
.bz-av.lg {{ width:44px; height:44px; font-size:.86rem; }}
img.bz-av {{ background: #1F2633; }}

/* ---- 列表（群組平台、分隔線從頭像後開始） ---- */
.bz-list {{ background: var(--sf); border-radius: var(--r); padding: 0 .8rem; }}
.bz-prow {{ display:flex; align-items:center; gap:.65rem; padding:.62rem 0; position: relative; }}
.bz-prow + .bz-prow::before {{ content:""; position:absolute; top:0; left: 2.9rem; right:0; height:1px; background: var(--line); }}
.bz-prow .mid {{ flex:1; min-width:0; }}
.bz-prow .nm {{ font-weight:700; font-size:.94rem; color: var(--tx); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-prow .meta {{ font-size:.7rem; color: var(--mu); font-weight:500; margin-left:.3rem; }}
.bz-prow .sub {{ font-size:.8rem; color: var(--tx2); margin-top:.12rem; line-height:1.45; }}
.bz-prow .right {{ text-align:right; white-space:nowrap; }}
.bz-prow .right .big {{ font-family: var(--num); font-weight:800; font-size:1.3rem; color: var(--tx); font-variant-numeric: tabular-nums; line-height:1.05; }}
.bz-prow .right .sm {{ font-size:.66rem; color: var(--mu); }}

/* ---- 今天要做的事 ---- */
.bz-act {{ display:flex; gap:.7rem; align-items:center; background: var(--sf); border-radius: var(--r); padding:.65rem .8rem; }}
.bz-act .ic {{ width: 36px; height: 36px; border-radius: 10px; display:flex; align-items:center; justify-content:center;
              font-size: 1.1rem; flex-shrink:0; background: var(--sf2); }}
.bz-act .t {{ font-weight:750; font-size:.92rem; color: var(--tx); line-height:1.3; }}
.bz-act .s {{ font-size:.78rem; color: var(--mu); margin-top:.1rem; line-height:1.4; }}
.bz-act .mid {{ min-width:0; flex:1; }}
.bz-act .faces {{ display:flex; align-items:center; gap:.3rem; flex-shrink:0; }}
.bz-act .arr, .bz-step .arr {{ color: var(--mu); font-size: .9rem; }}
.bz-act .bdg {{ text-align:right; white-space:nowrap; font-family: var(--num); font-weight:800; font-size:1.25rem; color: var(--tx); line-height:1.05; }}
.bz-act .bdg.good {{ color: var(--win); }} .bz-act .bdg.bad {{ color: var(--loss); }} .bz-act .bdg.warn {{ color: var(--tie); }}
.bz-act .bdg.info {{ color: #93B8FF; font-family: {FONT}; font-size: .82rem; font-weight: 750; }}
.bz-act .bdg small {{ display:block; font-family: {FONT}; font-size:.62rem; font-weight:600; color: var(--mu); }}
.bz-act .chev {{ color: #4B5363; font-size: 1.3rem; margin-left: .1rem; }}
.bz-face {{ position:relative; display:inline-flex; flex-shrink:0; }}
.bz-face .mk {{ position:absolute; right:-4px; bottom:-4px; min-width:17px; height:17px; padding:0 3px; border-radius:999px;
  font-size:.6rem; font-weight:900; display:flex; align-items:center; justify-content:center; color:#fff;
  background:#4B5563; border:2px solid var(--sf); line-height:1; }}
.bz-face .mk.good {{ background: var(--win); }} .bz-face .mk.bad {{ background: var(--loss); }}
.bz-face .mk.warn {{ background: #3A2A12; }} .bz-face .mk.info {{ background: var(--info); }}
.bz-face.out .bz-av {{ opacity:.42; filter: grayscale(.7); }}
.bz-face.sm .bz-av {{ width: 24px; height: 24px; font-size: .54rem; }}
.bz-face.sm .mk {{ min-width:13px; height:13px; font-size:.5rem; right:-4px; bottom:-4px; border-width:1.5px; }}

/* ---- 小圖形 ---- */
.bz-dots {{ display:inline-flex; gap:3px; vertical-align: middle; }}
.bz-dots i {{ width:8px; height:8px; border-radius:50%; background: #2A3140; display:inline-block; }}
.bz-dots.good i.on {{ background: var(--win); }} .bz-dots.bad i.on {{ background: var(--loss); }}
.bz-dots.warn i.on {{ background: var(--tie); }} .bz-dots.ac i.on {{ background: var(--ac); }}
.bz-dots.mix i.good {{ background: var(--win); }} .bz-dots.mix i.bad {{ background: var(--loss); }}
.bz-dots.mix i.warn {{ background: var(--tie); }} .bz-dots.mix i.ac {{ background: var(--ac); }}
.bz-mini {{ display:inline-block; width:64px; height:6px; border-radius:999px; background:#2A3140; overflow:hidden; vertical-align:middle; margin: 0 .35rem; }}
.bz-mini span {{ display:block; height:100%; border-radius:999px; }}
.bz-own {{ display:inline-flex; align-items:center; gap:.4rem; font-size:.76rem; color: var(--mu); }}
.bz-own .tr {{ position:relative; width:100px; height:6px; border-radius:999px; background:#2A3140; overflow:hidden; }}
.bz-own .tr i {{ position:absolute; top:0; bottom:0; left:0; border-radius:999px; }}
.bz-cmp {{ display:flex; align-items:center; gap:.45rem; font-size:.76rem; color: var(--mu); margin:.12rem 0; }}
.bz-cmp .lb {{ width:2.4rem; font-weight:700; color: var(--tx2); }}
.bz-cmp .tr {{ position:relative; flex:1; max-width:140px; height:6px; border-radius:999px; background:#2A3140; }}
.bz-cmp .tr .f {{ position:absolute; left:0; top:0; bottom:0; border-radius:999px; }}
.bz-cmp .tr .b {{ position:absolute; top:-3px; bottom:-3px; width:2px; background:#E5E7EB; border-radius:2px; }}
.bz-cmp .v {{ font-family: var(--num); font-weight:700; font-size:.92rem; }}
.bz-strip {{ display:grid; grid-template-columns: repeat(auto-fill, minmax(28px, 1fr)); gap:4px; }}
.bz-strip div {{ aspect-ratio: 1; border-radius:7px; display:flex; flex-direction:column; align-items:center; justify-content:center;
  font-family: var(--num); font-size:.72rem; color:#fff; font-weight:700; line-height:1; }}
.bz-strip div small {{ font-size:.55rem; font-weight:600; opacity:.8; }}
.bz-strip div.cur {{ box-shadow: 0 0 0 2px var(--ac); }}
.bz-strip div.po {{ outline: 1px dashed #FCD34D; outline-offset: 1px; }}
.bz-legend {{ display:flex; justify-content:space-between; font-size:.7rem; color: var(--mu); margin:.3rem .2rem 0 .2rem; }}
.bz-legend .lg {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin:0 .25rem; vertical-align:0; }}
.bz-legend .lg.g {{ background: var(--win); }} .bz-legend .lg.r {{ background: var(--loss); }} .bz-legend .lg.x {{ background:#4B5563; }}
.bz-clamp {{ display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; font-size:.8rem; color: var(--tx2); }}
.bz-ben {{ display:flex; align-items:center; gap:.3rem; margin-top:.3rem; font-size:.74rem; color: var(--win); font-weight:700; flex-wrap:wrap; }}
.bz-ben span {{ color: var(--tx); font-weight:650; margin-right:.25rem; }}
.bz-inj {{ display:inline-flex; align-items:center; gap:.3rem; font-size:.82rem; color: var(--tx); }}
.bz-back {{ font-size:.76rem; font-weight:700; color: var(--win); margin-left:.4rem; }}
.bz-back.no {{ color: var(--mu); font-weight:600; }}

/* ---- 今天出賽 ---- */
.bz-tonight {{ display:flex; gap:.5rem; overflow-x:auto; scrollbar-width:none; background: var(--sf); border-radius: var(--r); padding:.7rem .6rem; }}
.bz-tonight::-webkit-scrollbar {{ display:none; }}
.bz-tonight .p {{ flex: 0 0 auto; width: 64px; text-align:center; }}
.bz-tonight .p .n {{ font-size: .72rem; font-weight: 700; margin-top:.3rem; color: var(--tx); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-tonight .p .s {{ font-size: .62rem; color: var(--mu); white-space:nowrap; }}
.bz-tonight .p .s.tm {{ font-family: var(--num); font-size: .78rem; color: var(--tx2); }}
.bz-tonight .p.bench {{ opacity: .45; }}

/* ---- 聯盟對戰（左右滑） ---- */
.bz-car {{ display:flex; gap:.55rem; overflow-x:auto; scroll-snap-type: x mandatory; scrollbar-width:none; padding-bottom:.1rem; }}
.bz-car::-webkit-scrollbar {{ display:none; }}
.bz-mu {{ flex: 0 0 78%; scroll-snap-align: start; background: var(--sf); border-radius: var(--r); padding:.65rem .75rem; }}
.bz-mu.me {{ box-shadow: inset 0 0 0 1.5px rgba(255,122,26,.55); }}
.bz-mu .tr {{ display:flex; align-items:center; gap:.5rem; padding:.18rem 0; }}
.bz-mu .tr .nm {{ flex:1; min-width:0; font-size:.84rem; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-mu .tr .w {{ font-family: var(--num); font-weight:800; font-size:1.2rem; min-width:1.2rem; text-align:right; }}
.bz-mu .tr.lo .nm, .bz-mu .tr.lo .w {{ color: var(--mu); }}
.bz-mu .ft {{ display:flex; align-items:center; gap:.4rem; margin-top:.35rem; font-size:.7rem; color: var(--mu); }}
.bz-mu .ft .bar {{ flex:1; height:4px; border-radius:999px; background: rgba(242,84,91,.6); overflow:hidden; }}
.bz-mu .ft .bar span {{ display:block; height:100%; background: var(--win); }}
.bz-mu .ft b {{ font-family: var(--num); font-size: .85rem; color: var(--tx2); }}

/* ---- 數字方塊 ---- */
.bz-tiles {{ display:grid; grid-template-columns: repeat(3, 1fr); gap:.45rem; }}
.bz-tile {{ background: var(--sf); border-radius: 12px; padding:.55rem .7rem; }}
.bz-tile .l {{ font-size:.7rem; color: var(--mu); }}
.bz-tile .v {{ font-family: var(--num); font-size:1.6rem; font-weight:800; font-variant-numeric: tabular-nums; color: var(--tx); line-height:1.1; }}
.bz-tile .s {{ font-size:.68rem; color: var(--mu); }}

/* ---- 串流規劃 ---- */
.bz-steps {{ background: var(--sf); border-radius: var(--r); padding: 0 .8rem; }}
.bz-step {{ display:flex; align-items:center; gap:.7rem; padding:.6rem 0; position:relative; }}
.bz-step + .bz-step {{ border-top: 1px solid var(--line); }}
.bz-step .dt {{ text-align:center; min-width: 2.6rem; }}
.bz-step .dt b {{ display:block; font-family: var(--num); font-size:1.2rem; font-weight:800; color: var(--ac); line-height:1; }}
.bz-step .dt small {{ font-size:.64rem; color: var(--mu); }}
.bz-step .sw {{ display:flex; align-items:center; gap:.45rem; flex:1; min-width:0; }}
.bz-step .nm {{ min-width:0; margin-left:.25rem; }}
.bz-step .nm .in {{ font-weight:750; font-size:.9rem; color: var(--tx); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-step .g {{ font-size:.72rem; color: var(--mu); }}

/* ---- 交易名次變化 ---- */
.bz-delta {{ background: var(--sf); border-radius: var(--r); padding: 0 .8rem; }}
.bz-delta .r {{ display:grid; grid-template-columns: 3rem 1fr 3.4rem; gap:.6rem; align-items:center; padding:.5rem 0; }}
.bz-delta .r + .r {{ border-top:1px solid var(--line); }}
.bz-delta .c {{ font-family: var(--num); font-weight:700; font-size:1rem; }}
.bz-delta .rk {{ display:flex; gap:.3rem; align-items:center; font-size:.74rem; color: var(--mu); }}
.bz-delta .dots {{ position:relative; height: 6px; border-radius:999px; background: var(--sf2); }}
.bz-delta .dots i {{ position:absolute; top:-3px; width:12px; height:12px; border-radius:50%; transform: translateX(-50%); }}
.bz-delta .v {{ text-align:right; font-family: var(--num); font-weight:800; font-size:1.05rem; }}

/* ---- 球探總評 ---- */
.bz-ins {{ background: var(--sf); border-radius: var(--r); padding: .2rem .85rem; }}
.bz-ins .it {{ display:flex; gap:.7rem; padding:.7rem 0; }}
.bz-ins .it + .it {{ border-top: 1px solid var(--line); }}
.bz-ins .ic {{ width:30px; height:30px; border-radius:9px; flex-shrink:0; display:flex; align-items:center; justify-content:center;
  background: var(--sf2); color: var(--tx2); font-family: 'Material Symbols Rounded'; font-size: 18px; line-height:1;
  font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased; }}
.bz-ins .ic.good {{ background: rgba(34,197,94,.14); color: #4ADE80; }} .bz-ins .ic.bad {{ background: rgba(242,84,91,.14); color: #F87171; }}
.bz-ins .ic.warn {{ background: rgba(245,184,61,.14); color: #FCD34D; }} .bz-ins .ic.info {{ background: rgba(76,141,255,.14); color: #93B8FF; }}
.bz-ins .ic.accent {{ background: rgba(255,122,26,.14); color: #FFA05C; }}
.bz-ins .tt {{ font-size:.78rem; font-weight:800; color: var(--tx2); letter-spacing:.02em; }}
.bz-ins .tx {{ font-size:.9rem; color: var(--tx); line-height:1.6; margin-top:.1rem; }}
.bz-mv {{ display:flex; align-items:center; gap:.5rem; padding:.45rem 0; }}
.bz-mv + .bz-mv {{ border-top: 1px solid var(--line); }}
.bz-mv .a {{ font-size:.7rem; font-weight:800; border-radius:6px; padding:.1rem .4rem; }}
.bz-mv .a.add {{ background: rgba(34,197,94,.14); color:#4ADE80; }} .bz-mv .a.drop {{ background: rgba(242,84,91,.14); color:#F87171; }}
.bz-mv .a.trade {{ background: rgba(76,141,255,.14); color:#93B8FF; }}
.bz-mv .n {{ flex:1; font-size:.88rem; font-weight:650; }} .bz-mv .t {{ font-size:.72rem; color: var(--mu); }}

/* ---- 下週每天場次 ---- */
.bz-days {{ display:grid; grid-template-columns: 2.4rem repeat(7, minmax(0,1fr)) 2.3rem; gap:4px; align-items:center;
  background: var(--sf); border-radius: var(--r); padding:.75rem .6rem; }}
.bz-days .h {{ text-align:center; font-size:.78rem; font-weight:800; color: var(--tx2); line-height:1.15; padding-bottom:.15rem; }}
.bz-days .h span {{ display:block; font-size:.6rem; font-weight:600; color: var(--mu); font-family: var(--num); letter-spacing:.02em; }}
.bz-days .lb {{ font-size:.74rem; font-weight:800; color: var(--tx2); }}
.bz-days .c {{ height:2.5rem; border-radius:9px; display:flex; flex-direction:column; align-items:center; justify-content:center; line-height:1; }}
.bz-days .c {{ background: var(--sf2); }}
.bz-days .c.me.on {{ background: #FF7A1A; }}
.bz-days .c.op.on {{ background: #4C8DFF; }}
.bz-days .c b {{ font-family: var(--num); font-size:1.18rem; font-weight:700; color: var(--tx2); }}
.bz-days .c.on b {{ color:#fff; }}
.bz-days .c i {{ font-style:normal; font-family: var(--num); font-size:.62rem; color: var(--mu); margin-top:2px; white-space:nowrap; }}
.bz-days .c.on i {{ color: rgba(255,255,255,.8); }}
.bz-days .t {{ text-align:center; font-family: var(--num); font-size:1.2rem; font-weight:800; color: var(--tx2); white-space:nowrap; }}
.bz-days .h.t {{ font-family: inherit; font-size:.7rem; }}
.bz-days .t.good {{ color:#4ADE80; }}

/* ---- 圖卡中心 ---- */
.bz-act .ic.ms {{ font-family: 'Material Symbols Rounded'; font-size: 24px; line-height:1; color: #FFA05C;
  background: rgba(255,122,26,.13); font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased; }}
.bz-hubt {{ display:flex; align-items:baseline; gap:.5rem; margin:.7rem 0 .3rem; }}
.bz-hubt b {{ font-size:.95rem; font-weight:800; }}
.bz-hubt span {{ font-size:.76rem; color: var(--mu); }}

/* ---- 排行長條 ---- */
.bz-lb {{ background: var(--sf); border-radius: var(--r); padding: .35rem .8rem; }}
.bz-lb .lb {{ display:grid; grid-template-columns: 1.1rem 24px 4.2rem 1fr 3.4rem; align-items:center; gap:.5rem; padding:.36rem 0; }}
.bz-lb .lb .bz-av {{ width:24px; height:24px; font-size:.52rem; }}
.bz-lb .rk {{ font-family: var(--num); font-weight:700; font-size:.9rem; color: var(--mu); text-align:right; }}
.bz-lb .nm {{ font-size:.82rem; font-weight:650; color: var(--tx2); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.bz-lb .tr {{ position:relative; height:10px; border-radius:999px; background:#1E242F; }}
.bz-lb .tr i {{ position:absolute; left:0; top:0; bottom:0; border-radius:999px; }}
.bz-lb .tr b {{ position:absolute; top:-4px; bottom:-4px; width:2px; border-radius:2px; background: rgba(255,255,255,.55); }}
.bz-lb .v {{ font-family: var(--num); font-weight:700; font-size:1rem; text-align:right; color: var(--tx2); }}
.bz-lb .lb.me .rk, .bz-lb .lb.me .nm, .bz-lb .lb.me .v {{ color: var(--ac); }}

/* ---- 半圓儀表（交易接受機會） ---- */
.bz-gauge {{ display:flex; flex-direction:column; align-items:center; }}
.bz-gauge svg {{ width: 170px; height: 96px; }}

/* ---- 表格 ---- */
.bz-wrap {{ overflow-x:auto; -webkit-overflow-scrolling: touch; border-radius: var(--r); background: var(--sf); }}
table.bz {{ border-collapse: collapse; width:100%; font-size:.84rem; color: var(--tx); }}
table.bz th {{ background: var(--sf); color: var(--mu); font-weight:650; font-size:.7rem; padding:.5rem .45rem;
              text-align:left; white-space:nowrap; border-bottom:1px solid var(--line); }}
table.bz td {{ padding:.45rem .45rem; border-bottom:1px solid var(--line); vertical-align: middle; font-variant-numeric: tabular-nums; }}
table.bz tr:last-child td {{ border-bottom:none; }}
table.bz td.r, table.bz th.r {{ text-align:right; }}
table.bz td.c, table.bz th.c {{ text-align:center; }}
table.bz tr.me td {{ background: rgba(255,122,26,.09); font-weight:700; }}
table.heat {{ border-collapse: separate; border-spacing: 3px; }}
table.heat th {{ background: transparent; border: none; text-align:center; font-family: var(--num); font-size:.74rem; letter-spacing:.02em; padding:.3rem 0; }}
table.heat td {{ font-family: var(--num); font-size: .95rem; font-weight: 700; border: none; border-radius: 7px; text-align:center;
  padding:.42rem 0; min-width: 1.9rem; }}
table.heat td:first-child, table.heat th:first-child {{ white-space:nowrap; text-align:left; padding-left:.3rem; font-family: {FONT};
  font-size:.78rem; font-weight:650; color: var(--tx2); background: transparent !important; }}
table.heat tr.me td {{ background-color: inherit; }}
table.heat tr.me td:first-child {{ color: var(--ac); box-shadow: inset 3px 0 0 var(--ac); }}

/* ---- 週報 ---- */
.bz-report h4 {{ margin:.9rem 0 .3rem 0; font-size:.95rem; color: var(--ac); }}
.bz-report p {{ margin:.15rem 0; font-size:.9rem; line-height:1.6; color: var(--tx2); }}
.bz-foot {{ font-size:.68rem; color: #4B5363; text-align:center; margin-top:1.6rem; }}

/* ---- 登入頁 ---- */
.bz-login {{ text-align:center; margin: 3rem 0 1.4rem 0; }}
.bz-login .ball {{ font-size: 3.2rem; filter: drop-shadow(0 0 24px rgba(255,122,26,.45)); }}
.bz-login .t {{ font-family: var(--num); font-size: 2.2rem; font-weight: 800; margin-top: .3rem; letter-spacing:.02em; }}
.bz-login .s {{ font-size: .92rem; color: var(--tx2); margin-top: .4rem; line-height: 1.6; }}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def team_color(key: str) -> str:
    t = norm_team(key or "")
    if t in NBA_COLORS:
        return NBA_COLORS[t]
    h = 0
    for ch in key or "":
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return TEAM_COLORS[h % len(TEAM_COLORS)]


def style_chart(ch):
    """Altair 圖表統一樣式（深色、極簡座標軸）。"""
    return (ch.configure(font=FONT, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor="#1B212B", domain=False, ticks=False,
                            labelFontSize=11, labelPadding=6)
            .configure_legend(labelColor=MUTED, titleColor=MUTED))
