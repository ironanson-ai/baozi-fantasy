"""核心計算的單元測試。"""
import math

from fantasy.core.cats import cat_value, make_category, stats_to_bases
from fantasy.core.projection import assign_day, score_dist, win_prob
from fantasy.core.values import zscores


def test_stats_to_bases_parses_composite_and_counts():
    st = [{"stat": {"stat_id": "9004003", "value": "250/520"}}, {"stat": {"stat_id": "5", "value": ".481"}},
          {"stat": {"stat_id": "12", "value": "1,234"}}, {"stat": {"stat_id": "19", "value": "-"}}]
    b = stats_to_bases(st)
    assert b["FGM"] == 250 and b["FGA"] == 520 and b["PTS"] == 1234
    assert "TO" not in b
    assert math.isclose(cat_value(make_category(5), b), 250 / 520)


def test_category_direction():
    assert make_category(19, "TO", "0").higher_better is False
    assert make_category(12, "PTS", "1").higher_better is True
    assert make_category(10, "3PTM").abbr == "3PM"


def test_assign_day_uses_augmenting_paths():
    # A 只能打 C，B 能打 C 或 PF：最佳是 A→C、B→PF
    slots = ["PF", "C"]
    got = assign_day([("B", 5, ["PF", "C"]), ("A", 4, ["C"])], slots)
    assert got == {"B": "PF", "A": "C"}


def test_win_prob_is_symmetric_and_sums_to_one():
    c = make_category(12)
    a, b = (500.0, 400.0), (480.0, 380.0)
    pw, pt, pl = win_prob(c, a, b)
    qw, qt, ql = win_prob(c, b, a)
    assert math.isclose(pw + pt + pl, 1, abs_tol=1e-9)
    assert math.isclose(pw, ql, abs_tol=1e-9) and math.isclose(pl, qw, abs_tol=1e-9)
    to = make_category(19, "TO", "0")
    assert win_prob(to, (60.0, 0.0), (70.0, 0.0)) == (1.0, 0.0, 0.0)


def test_score_dist_sums_to_one():
    d = score_dist([(0.6, 0.1, 0.3)] * 9)
    assert math.isclose(sum(d.values()), 1, abs_tol=1e-9)
    assert all(w + l <= 9 for w, l in d)


def test_zscores_turnovers_are_negative():
    cats = [make_category(12), make_category(19, "TO", "0")]
    rates = {str(i): {"PTS": 10 + i, "TO": 1 + i * 0.3} for i in range(30)}
    _, per = zscores(rates, cats, 30)
    assert per["29"]["PTS"] > 0 and per["29"]["TO"] < 0
