"""用 Streamlit 的 AppTest 在背景把每個畫面跑一遍（示範模式），確認沒有錯誤。"""
import os

import pytest
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")

EXPECT = {"本週": "串流規劃", "對戰": "交易提案訊息", "雷達": "持有率", "聯盟": "成就徽章",
          "傷兵": "我的隊伍", "整季": "戰力", "更多": "逐項測試"}


@pytest.mark.parametrize("view", list(EXPECT))
def test_view_renders_without_errors(view):
    at = AppTest.from_file(APP, default_timeout=120)
    at.query_params["demo"] = "1"
    at.query_params["v"] = view
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    text = " ".join(m.value for m in at.markdown)
    assert EXPECT[view] in text, f"{view} 沒有畫出預期的內容"


def test_login_page_without_secrets():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    assert any("示範" in b.label for b in at.button)


def test_check_view_runs_all_checks():
    at = AppTest.from_file(APP, default_timeout=120)
    at.query_params["demo"] = "1"
    at.query_params["v"] = "更多"
    at.run()
    btn = next(b for b in at.button if b.label == "開始檢查")
    btn.click().run()
    assert not at.exception
    assert any("檢查報告" in c.value for c in at.code)


def test_old_links_still_work():
    """舊網址的 v=週報、v=檢查 會自動導到新的「聯盟」「更多」。"""
    for old, text in (("週報", "成就徽章"), ("檢查", "逐項測試")):
        at = AppTest.from_file(APP, default_timeout=120)
        at.query_params["demo"] = "1"
        at.query_params["v"] = old
        at.run()
        assert not at.exception
        assert text in " ".join(m.value for m in at.markdown)
