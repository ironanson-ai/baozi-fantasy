"""新功能：串流規劃、交易評估、新聞、選秀、複盤、紀錄榜、經理側寫、勝率走勢。"""
import math

from fantasy.analysis import draft as D
from fantasy.analysis.league import trade_matches
from fantasy.analysis.news import classify


def test_stream_plan_improves_or_explains(analysis):
    sp = analysis.stream_plan(True)
    assert sp is not None
    if sp["steps"]:
        assert sp["gain"] > 0
        first = sp["steps"][0]
        assert first["from"] <= first["until"]
        if len(sp["steps"]) == 2:
            assert sp["steps"][1]["from"] > first["until"]
            assert sp["steps"][1]["drop"] == first["add"]
    else:
        assert sp.get("reason")


def test_trade_evaluation_and_message(analysis):
    b = analysis.b
    m = trade_matches(b, analysis.strengths())
    assert m and m[0]["deal"]
    _, give, get = m[0]["deal"]
    ev = analysis.trade_eval(m[0]["team"], (give,), (get,))
    assert ev and 0 < ev["accept"] < 1
    assert len(ev["cats"]) == len(b.league.categories)
    assert ev["rest_season"][2] > 0
    msg = analysis.trade_message(m[0]["team"], (give,), (get,))
    assert b.players[give].name in msg and b.players[get].name in msg


def test_news_classify_and_analyze(analysis):
    assert classify("X traded to BOS in three-team deal")[0] == "trade"
    assert classify("X to start with teammates sidelined")[0] == "role"
    assert classify("X (ankle) out Friday")[0] == "out"
    assert classify("X cleared to return")[0] == "return"
    items = analysis.news()
    assert items and all(x["keys"] for x in items)


def test_draft_board_and_mock(analysis):
    b = analysis.b
    ranked = analysis.draft_rankings(())
    adp = analysis.adp()
    assert len(ranked) >= 100 and ranked[0]["rank"] == 1
    punt = analysis.draft_rankings(("FT%",))
    assert all("FT%" in r["z"] for r in punt[:5])
    picks = D.mock_picks(b, ranked, adp, 4, 25)
    assert len(picks) == 25 and len({p["player"] for p in picks}) == 25
    bd = D.board(b, ranked, adp, picks, 4)
    assert bd["current"] == 26 and bd["next"] >= 26 and bd["recs"]
    assert D.snake_picks(4, 10, 3) == [4, 17, 24]
    assert math.isclose(D.survive(10, 10), 0.5, abs_tol=1e-9)


def test_review_records_managers_trend(analysis):
    rv = analysis.review()
    assert rv and len(rv["rows"]) == len(analysis.league.categories)
    rc = analysis.records()
    assert rc["best"] and rc["streaks"]
    ms = analysis.managers()
    assert len(ms) == len(analysis.b.teams)
    tr = analysis.trend()
    assert tr and tr[-1]["label"] == "現在" and all(0 <= x["p_win"] <= 1 for x in tr)
    assert analysis.hot_pickups()
    assert analysis.next_week()["fa"] is not None
    assert not analysis.errors, analysis.errors
