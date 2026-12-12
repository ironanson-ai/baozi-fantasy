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


def test_scout_report(analysis, bundle):
    """球探報告：排名、強弱、傷兵健康戰力、交易建議，文字版可以分享。"""
    from fantasy.analysis import scout as S
    b = bundle
    opp = b.my_matchup.opponent(b.me)
    r = analysis.scout(opp)
    assert r and r["team"] == opp
    assert r["strong"] and r["weak"]
    assert all(1 <= x["rank"] <= r["n"] for x in r["strong"] + r["weak"])
    assert r["trade"] is not None and r["trade"]["my_weak"]
    for x in r["trade"]["fixers"]:
        assert b.owner_of(x["key"]) == opp
    for x in r["trade"]["wants"]:
        assert b.owner_of(x["key"]) == b.me
    if r["injured"]:
        assert r["healthy_rank"] is None or 1 <= r["healthy_rank"] <= r["n"]
    txt = S.text(b, r)
    assert b.team_name(opp) in txt and "定位" in txt
    me = analysis.scout(b.me)
    assert me and me["trade"] is None


def test_weekly_allplay_and_radar(analysis, bundle):
    """聯盟數據：每週全聯盟勝率介於 0~1；雷達圖畫得出來。"""
    from fantasy.ui import components as C
    wa = analysis.weekly_allplay()
    assert wa, "示範聯盟應該有打完的週次"
    for w, d in wa.items():
        assert set(d) <= set(bundle.teams)
        assert all(0 <= p <= 1 for p in d.values())
    svg = C.radar(["A", "B", "C", "D"], [("我", [1, .5, .2, 0], "#FF7A1A"), ("他", [.3, .9, .6, .4], "#4C8DFF")])
    assert svg.count("<polygon") >= 6 and "我" in svg


def test_scout_insights_and_sections(analysis, bundle):
    """球探總評：至少有現況、定位、弱點；陣容、賽程、對上你都有資料。"""
    from fantasy.analysis import scout as S
    b = bundle
    opp = b.my_matchup.opponent(b.me)
    r = analysis.scout(opp)
    titles = [x["title"] for x in S.insights(b, r)]
    assert "現況" in titles and "定位" in titles and "弱點" in titles
    assert len(r["roster"]) == len([s for s in b.rosters[opp] if s.player_key in b.players])
    assert r["roster"][0]["role"] in ("主力", "傷兵")
    assert r["vs_me"] and 0 <= r["vs_me"]["p_win"] <= 1
    assert r["sched"] and r["sched"]["now"] >= 0
    txt = S.text(b, r)
    assert "現況" in txt and "弱點" in txt



def test_next_week_preview(analysis, bundle):
    from fantasy.analysis import preview as P
    b = bundle
    pv = analysis.preview()
    assert pv and pv["opp"] in b.teams and pv["opp"] != b.me
    assert len(pv["days"]) == 7
    assert pv["games_me"] == sum(x["me"] for x in pv["days"])
    assert all(x["me"] <= x["me_all"] for x in pv["days"])
    assert 0 <= pv["mp"].p_win <= 1
    assert "預告" in P.text(b, pv)


def test_share_cards_render(analysis, bundle):
    from PIL import Image
    import io
    from fantasy.ui import cards
    b = bundle
    analysis.season_sim()
    pngs = [cards.matchup_card(b, analysis), cards.power_card(b, analysis),
            cards.report_card(b, analysis.report(b.league.current_week - 1)),
            cards.preview_card(b, analysis.preview(), analysis.standings())]
    for png in pngs:
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        im = Image.open(io.BytesIO(png))
        assert im.width == 1080 and 1000 < im.height < 3000


def test_card_text_helpers():
    from fantasy.ui import cards
    assert cards.clean("🔥火鍋隊🏀") == "火鍋隊"
    assert cards.initials("Night Market Steak") == "NM"
    assert cards.initials("夜市牛排") == "夜市"
    c = cards.Card(10)
    lines = c.wrap("強項是 FG% 第 1、REB 第 1、BLK 第 1，主要靠 Ingram、Kessler、Sinclair、Kincaid 撐起來。", 26, 400)
    assert all(not ln.startswith(("、", "，", "。")) for ln in lines)


def test_notify_dry_run(monkeypatch, capsys, bundle):
    """推播腳本用示範資料跑一次：早報、下週預告、上週戰報都會產生內容。"""
    import tools.notify as N

    class FakeSrc:
        def __init__(self, *a, **k):
            pass

        def list_leagues(self):
            return [{"key": "demo"}]

        def transactions(self):
            return bundle.src.transactions()

    monkeypatch.setattr(N, "TokenManager", lambda *a, **k: None)
    monkeypatch.setattr(N, "YahooClient", lambda tm: type("C", (), {"calls": 0})())
    monkeypatch.setattr(N, "YahooSource", FakeSrc)
    monkeypatch.setattr(N, "load_bundle", lambda src: bundle)
    for k, v in {"YAHOO_CLIENT_ID": "x", "YAHOO_CLIENT_SECRET": "x", "YAHOO_REFRESH_TOKEN": "x", "NTFY_TOPIC": "t",
                 "DRY_RUN": "1", "FORCE_BRIEF": "1", "FORCE_PREVIEW": "1", "FORCE_REPORT": "1"}.items():
        monkeypatch.setenv(k, v)
    assert N.main() == 0
    out = capsys.readouterr().out
    assert "[DRY_RUN preview]" in out and "勝率" in out
    assert "[DRY_RUN report]" in out
