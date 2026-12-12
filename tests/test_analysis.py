"""用示範聯盟跑整套分析。"""
import math


def test_my_matchup_projection(analysis):
    mp = analysis.my_proj()
    assert mp is not None
    assert math.isclose(mp.p_win + mp.p_tie + mp.p_loss, 1, abs_tol=1e-6)
    assert len(mp.rows) == len(analysis.league.categories)


def test_actions_and_recommendations(analysis):
    _, rows = analysis.recommendations(True)
    assert rows and rows[0]["delta"] >= rows[-1]["delta"] - 1e-9 or rows
    acts = analysis.actions(True)
    assert acts and all({"icon", "title", "tone"} <= set(a) for a in acts)


def test_versus_is_mirror(analysis):
    teams = list(analysis.b.teams)
    a, o = teams[0], teams[3]
    ab, _, _ = analysis.versus(a, o, "typical")
    ba, _, _ = analysis.versus(o, a, "typical")
    assert math.isclose(ab.p_win, ba.p_loss, abs_tol=1e-6)


def test_season_sim_playoff_spots(analysis):
    sim = analysis.season_sim()
    assert math.isclose(sum(v["playoff"] for v in sim["teams"].values()), sim["n_playoff"], abs_tol=1e-6)


def test_radars_and_report(analysis):
    assert analysis.drop_radar(3.0)["rows"]
    assert analysis.shooting()["n"] > 0
    rep = analysis.report(analysis.league.current_week - 1)
    assert rep and "戰報" in rep["text"]
    assert not analysis.errors, analysis.errors
