"""用 Streamlit 的 AppTest 在背景把每個畫面跑一遍（示範模式），確認沒有錯誤。"""
import os

import pytest
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")

# (畫面, 子分頁) → 畫面上一定要出現的字
EXPECT = {
    ("本週", ""): "今天要做的事",
    ("對戰", "兩隊對戰"): "類別戰況",
    ("對戰", "交易評估"): "交易提案訊息",
    ("球員", "簽誰"): "串流規劃",
    ("球員", "搶人"): "持有率暴漲",
    ("球員", "傷兵"): "我的隊伍",
    ("球員", "新聞"): "ESPN 最新消息",
    ("球員", "手感"): "趁高賣",
    ("聯盟", "排名"): "戰力",
    ("聯盟", "數據"): "各類別名次",
    ("聯盟", "週報"): "bz-report",
    ("聯盟", "紀錄"): "成就徽章",
    ("聯盟", "球探"): "對你的交易價值",
    ("更多", "賽程"): "每週對手",
    ("更多", "選秀"): "ADP",
    ("更多", "AI 教練"): "AI 教練",
    ("更多", "小工具"): "Scriptable",
    ("更多", "設定"): "比分每 60 秒",
    ("更多", "檢查"): "逐項測試",
}


def _run(v: str, s: str = "", timeout: int = 120) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=timeout)
    at.query_params["demo"] = "1"
    at.query_params["v"] = v
    if s:
        at.query_params["s"] = s
    at.run()
    return at


def _text(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown)


@pytest.mark.parametrize("view,sub", list(EXPECT))
def test_view_renders_without_errors(view, sub):
    at = _run(view, sub)
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    assert EXPECT[(view, sub)] in _text(at), f"{view}/{sub} 沒有畫出預期的內容"


def test_login_page_without_secrets():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    assert any("示範" in b.label for b in at.button)


def test_check_view_runs_all_checks():
    at = _run("更多", "檢查")
    btn = next(b for b in at.button if b.label == "開始檢查")
    btn.click().run()
    assert not at.exception
    assert any("檢查報告" in c.value for c in at.code)


def test_action_card_jumps_to_screen():
    """首頁卡片右邊的箭頭會直接跳到對應的畫面。"""
    at = _run("本週")
    go = [b for b in at.button if (b.key or "").startswith("go_home_")]
    assert go, "首頁應該有可以跳轉的卡片"
    sign = next((b for b in go if "簽誰" in (b.help or "")), go[0])
    sign.click().run()
    assert not at.exception
    assert at.session_state["nav"] == "球員"


def test_old_links_still_work():
    """舊網址（v=雷達、傷兵、整季、週報、檢查）會自動導到新的畫面。"""
    for old, text in (("雷達", "持有率暴漲"), ("傷兵", "我的隊伍"), ("整季", "戰力"), ("週報", "bz-report"),
                      ("檢查", "逐項測試")):
        at = _run(old)
        assert not at.exception, old
        assert text in _text(at), old


def test_scout_to_trade_preset():
    """球探報告的建議交易，一鍵帶到交易評估並預先選好兩邊的人。"""
    at = _run("聯盟", "球探")
    btn = [b for b in at.button if b.key == "scout_to_trade"]
    assert btn, "示範聯盟應該有建議交易"
    btn[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["nav"] == "對戰"
    partner = at.session_state["tr_partner"]
    assert at.session_state[f"tr_give_{partner}"] and at.session_state[f"tr_get_{partner}"]
    assert "交易提案訊息" in _text(at)
    assert not at.warning, [w.value for w in at.warning]


def test_data_view_projection_basis():
    """聯盟數據切到「現在陣容」也能正常畫。"""
    at = _run("聯盟", "數據")
    seg = next(s for s in at.button_group if s.key == "data_basis")
    seg.set_value("現在陣容").run()
    assert not at.exception, [e.value for e in at.exception]
    assert "誰剋誰" in _text(at) and "各隊比較" in _text(at)
