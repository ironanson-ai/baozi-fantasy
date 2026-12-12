"""App 主程式：登入、設定、頁首、切換畫面。"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time

import streamlit as st

from fantasy.analysis.service import Analysis
from fantasy.data import cache
from fantasy.data import nba as nba_data
from fantasy.data.bundle import load_bundle
from fantasy.data.demo import DemoSource
from fantasy.data.yahoo import YahooClient, YahooError, YahooRateLimit, YahooSource
from fantasy.data.yahoo_auth import AuthError, TokenManager, auth_url, check_state, exchange_code, make_state
from fantasy.ui import components as C
from fantasy.ui import theme
from fantasy.ui.views import league, more, players, versus, week

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
VIEWS = ["本週", "對戰", "球員", "聯盟", "更多"]
ICONS = {"本週": ":material/sports_basketball:", "對戰": ":material/swords:", "球員": ":material/groups:",
         "聯盟": ":material/leaderboard:", "更多": ":material/apps:"}
# 舊網址 → (畫面, 子分頁)
ALIASES = {"雷達": ("球員", "搶人"), "傷兵": ("球員", "傷兵"), "整季": ("聯盟", "排名"), "週報": ("聯盟", "週報"),
           "檢查": ("更多", "檢查")}
MODES = {"混合": "mix", "本季平均": "season", "近 30 天平均": "recent"}
LINEUPS = {"每天換": "daily", "每週固定": "weekly"}
BUNDLE_TTL = 55


from fantasy.ui.runtime import secret  # noqa: E402


def qp(k: str, default: str = "") -> str:
    v = st.query_params.get(k)
    return default if v is None else str(v)


class External:
    def schedule(self):
        return nba_data.load_schedule()

    def injuries(self):
        return nba_data.load_injuries()

    def news(self):
        return nba_data.load_news()


@st.cache_resource(show_spinner=False)
def demo_source() -> DemoSource:
    return DemoSource()


@st.cache_resource(show_spinner=False)
def shared_tm(refresh_token: str, cid: str, csec: str, ruri: str) -> TokenManager:
    return TokenManager(cid, csec, ruri, {"refresh_token": refresh_token, "expires_at": 0})


# ---------- 登入 ----------
def login_page(cid: str, csec: str, ruri: str, note: str | None = None):
    C.md('<div class="bz-login"><div class="ball">🏀</div><div class="t">包子 Fantasy</div>'
         '<div class="s">打開就知道這週會不會贏<br>今天該簽誰、換誰上場，一眼看懂</div></div>')
    if note:
        st.error(note)
    if cid and csec and ruri:
        st.link_button("用 Yahoo 帳號登入", auth_url(cid, ruri, make_state(csec)), type="primary",
                       use_container_width=True)
        C.note("會開新分頁到 Yahoo，同意授權後自動回到 App，之後用那個新分頁。", show=True)
    else:
        st.info("還沒設定 Yahoo 金鑰（Secrets），可以先看示範。設定方法請看說明文件。")
    if st.button("先看示範（虛構聯盟）", use_container_width=True):
        st.query_params["demo"] = "1"
        st.rerun()
    C.footer()
    st.stop()


def password_gate():
    pw = secret("APP_PASSWORD")
    if not pw or st.session_state.get("pw_ok"):
        return
    C.md('<div class="bz-login"><div class="ball">🏀</div><div class="t">包子 Fantasy</div></div>')
    x = st.text_input("密碼", type="password")
    if x and hmac.compare_digest(x, pw):
        st.session_state["pw_ok"] = True
        st.rerun()
    elif x:
        st.error("密碼不對")
    st.stop()


def get_source():
    cid, csec, ruri = secret("YAHOO_CLIENT_ID"), secret("YAHOO_CLIENT_SECRET"), secret("REDIRECT_URI")
    info = {"has_YAHOO_CLIENT_ID": bool(cid), "has_YAHOO_CLIENT_SECRET": bool(csec), "has_REDIRECT_URI": bool(ruri),
            "redirect_uri": ruri, "has_refresh": bool(secret("YAHOO_REFRESH_TOKEN"))}
    if qp("demo") == "1":
        return demo_source(), info
    password_gate()
    code = st.query_params.get("code")
    if code and cid and csec:
        chk = check_state(csec, st.query_params.get("state"))
        for k in ("code", "state"):
            if k in st.query_params:
                del st.query_params[k]
        if chk != "ok":
            login_page(cid, csec, ruri, "登入連結已過期，請再按一次登入。" if chk == "expired" else "登入驗證失敗，請再按一次登入。")
        try:
            tok = exchange_code(cid, csec, ruri, code)
        except AuthError as e:
            login_page(cid, csec, ruri, f"登入失敗：{e}")
        st.session_state["token"] = tok
        st.session_state["new_refresh"] = tok.get("refresh_token", "")
        st.rerun()
    if "token" in st.session_state:
        tm = st.session_state.get("tm") or TokenManager(cid, csec, ruri, st.session_state["token"])
        st.session_state["tm"] = tm
    elif secret("YAHOO_REFRESH_TOKEN") and cid and csec:
        tm = shared_tm(secret("YAHOO_REFRESH_TOKEN"), cid, csec, ruri)
    else:
        login_page(cid, csec, ruri)
    try:
        tm.access_token()
    except AuthError as e:
        for k in ("token", "tm"):
            st.session_state.pop(k, None)
        login_page(cid, csec, ruri, f"登入失效（{e}）。如果有設定 YAHOO_REFRESH_TOKEN，請到 Secrets 刪掉它，重新登入後再貼新的。")
    client = YahooClient(tm, prefix=hashlib.sha1(tm.refresh_token.encode()).hexdigest()[:10])
    try:
        leagues = YahooSource(client, "", External()).list_leagues()
    except YahooRateLimit:
        st.error("Yahoo 暫時限制讀取（999），等幾分鐘再試，自動更新先不要開。")
        st.stop()
    except YahooError as e:
        st.error(f"讀取聯盟清單失敗（{e.status}）：Fantasy API 權限可能還沒開通。請確認 Yahoo App 有勾 Fantasy Sports → Read，並等申請核准。")
        st.stop()
    if not leagues:
        st.warning("這個 Yahoo 帳號今年沒有 NBA 聯盟。")
        st.stop()
    st.session_state["leagues"] = leagues
    lk = qp("lg")
    if lk not in [x["key"] for x in leagues]:
        lk = leagues[0]["key"]
    return YahooSource(client, lk, External()), info


# ---------- 資料 ----------
def get_analysis(src, mode: str, lineup: str) -> Analysis:
    """同一份資料 55 秒內重複使用；分析結果跟著資料一起記住。"""
    key = (getattr(src, "lk", "demo"), mode, lineup, st.session_state.get("gen", 0))
    hit = st.session_state.get("analysis")
    if hit and hit[0] == key and time.time() - hit[1] < BUNDLE_TTL:
        return hit[2]
    an = Analysis(load_bundle(src, mode, lineup))
    st.session_state["analysis"] = (key, time.time(), an)
    return an


def refresh_all():
    cache.clear()
    st.session_state["gen"] = st.session_state.get("gen", 0) + 1
    st.session_state.pop("analysis", None)


# ---------- 側邊欄 ----------
def settings_values():
    """設定存在網址參數裡（加到主畫面後也記得）。"""
    mode = qp("mode", "mix")
    mode = mode if mode in MODES.values() else "mix"
    lineup = qp("lu", "daily")
    lineup = lineup if lineup in LINEUPS.values() else "daily"
    return mode, lineup, qp("at", "1") == "1", qp("auto", "0") == "1"


def settings_ui(src):
    """「更多 → 設定」裡的設定畫面。"""
    demo = getattr(src, "demo", False)
    mode, lineup, add_today, auto = settings_values()
    leagues = st.session_state.get("leagues") or []
    if not demo and len(leagues) > 1:
        keys = [x["key"] for x in leagues]
        cur = qp("lg", keys[0])
        sel = st.selectbox("聯盟", keys, index=keys.index(cur) if cur in keys else 0,
                           format_func=lambda k: next(x["name"] for x in leagues if x["key"] == k))
        if sel != cur:
            st.query_params["lg"] = sel
            st.rerun()
    inv_m = {v: k for k, v in MODES.items()}
    inv_l = {v: k for k, v in LINEUPS.items()}
    m2 = MODES[st.segmented_control("預測依據", list(MODES), default=inv_m[mode], key="set_mode",
                                    help="混合＝本季 60%＋近 30 天 40%") or inv_m[mode]]
    l2 = LINEUPS[st.segmented_control("換陣容方式", list(LINEUPS), default=inv_l[lineup], key="set_lu",
                                      help="對照你的聯盟設定：大部分是「每天換」。") or inv_l[lineup]]
    a2 = st.toggle("新簽的人今天就能上", value=add_today, key="set_at",
                   help="Yahoo 自由球員通常簽了當天就能上（比賽還沒開打的話）。")
    u2 = st.toggle("每 2 分鐘自動更新", value=auto, key="set_auto")
    changed = False
    for k, v in (("mode", m2), ("lu", l2), ("at", "1" if a2 else "0"), ("auto", "1" if u2 else "0")):
        if qp(k) != v:
            st.query_params[k] = v
            changed = True
    if changed:
        st.rerun()
    C.note("比分每 60 秒、陣容 5 分鐘、球員數據 30 分鐘更新一次；讀過的資料會保留，再打開會很快。")
    if demo:
        if st.button("離開示範", use_container_width=True):
            del st.query_params["demo"]
            st.rerun()
    elif "token" in st.session_state and st.button("登出", use_container_width=True):
        for k in ("token", "tm", "analysis", "new_refresh"):
            st.session_state.pop(k, None)
        st.rerun()


# ---------- 導覽 ----------
def _init_nav():
    if "nav" in st.session_state:
        return
    v = qp("v", VIEWS[0])
    if v in ALIASES:
        v, sub = ALIASES[v]
        st.query_params["s"] = sub
    st.session_state["nav"] = v if v in VIEWS else VIEWS[0]
    st.session_state["_prev_nav"] = st.session_state["nav"]


def _keep_nav():
    if st.session_state.get("nav") is None:
        st.session_state["nav"] = st.session_state.get("_prev_nav", VIEWS[0])
    st.session_state["_prev_nav"] = st.session_state["nav"]


def go(dest: str, state: dict | None = None):
    """從卡片跳到某個畫面（例如「球員 › 搶人」）；state 會先寫進 session_state（例如預先選好交易）。"""
    for k, v in (state or {}).items():
        st.session_state[k] = v
    view, _, sub = dest.partition(" › ")
    if view in VIEWS:
        st.session_state["nav"] = st.session_state["_prev_nav"] = view
    if sub:
        st.session_state[f"sub_{view}"] = st.session_state[f"_prev_sub_{view}"] = sub
        st.query_params["s"] = sub


def nav() -> str:
    """底部固定導覽列。"""
    _init_nav()
    view = st.segmented_control("畫面", VIEWS, key="nav", on_change=_keep_nav, label_visibility="collapsed",
                                format_func=lambda x: f"{ICONS[x]} {x}") or VIEWS[0]
    if qp("v") != view:
        st.query_params["v"] = view
    return view


# ---------- 主程式 ----------
def main():
    theme.inject()
    src, info = get_source()
    mode, lineup, add_today, auto = settings_values()
    demo = getattr(src, "demo", False)
    rt = st.session_state.get("new_refresh")
    if rt and not info.get("has_refresh") and not demo:
        with st.expander("📱 讓手機打開就自動登入（設定一次就好）", expanded=True):
            st.write("把下面這一行貼到 Streamlit 的 Secrets 最後一行並儲存，App 會重開：")
            st.code(f'YAHOO_REFRESH_TOKEN = "{rt}"', language="toml")
            C.note("貼好後記得把 App 設成私人（Settings → Sharing），或在 Secrets 加 APP_PASSWORD。", show=True)

    def content():
        view = nav()
        try:
            with st.spinner("讀取聯盟資料…"):
                an = get_analysis(src, mode, lineup)
        except YahooRateLimit:
            st.error("Yahoo 暫時限制讀取（999），等幾分鐘再試，自動更新先不要開。")
            return
        except YahooError as e:
            st.error(f"讀取 Yahoo 資料失敗（{e}）。可以到「更多 → 檢查」看看是哪一項出問題。")
            return
        b = an.b
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        with c1:
            C.header(b.league.name, b.team_name(b.me), demo, b.now, b.me)
        if c2.button("", icon=":material/refresh:", help="馬上更新", key="refresh_top", use_container_width=True):
            refresh_all()
            st.rerun()
        for w in b.warnings:
            C.note(f"⚠️ {C.esc(w)}", show=True)
        if view == "本週":
            week.render(an, add_today, go)
        elif view == "對戰":
            versus.render(an, go)
        elif view == "球員":
            players.render(an, add_today)
        elif view == "聯盟":
            league.render(an, go)
        else:
            more.render(an, info, lambda: settings_ui(src))

    if auto:
        st.fragment(run_every=120)(content)()
    else:
        content()
    C.footer()
