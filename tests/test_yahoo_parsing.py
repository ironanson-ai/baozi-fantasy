"""用仿 Yahoo 格式的資料跑一遍真實的讀取流程：python -m tests.test_yahoo_parsing"""
from datetime import timedelta

from fantasy.analysis import league, radar, recommend, report
from fantasy.data.bundle import load_bundle
from fantasy.data.demo import DemoSource
from fantasy.core.projection import project_matchup
from fantasy.data.yahoo import YahooSource
from tests.mock_yahoo import DemoExternal, MockYahooClient


class FakeSource(YahooSource):
    def today(self):
        return self.ext.d.today()

    def now(self):
        return self.ext.d.now()


def test_live_code_path_with_yahoo_format():
    demo = DemoSource()
    client = MockYahooClient(demo)
    src = FakeSource(client, client.lk, DemoExternal(demo))
    assert src.list_leagues()[0]["key"] == client.lk
    b = load_bundle(src)
    lg = b.league
    assert [c.abbr for c in lg.categories] == ["FG%", "FT%", "3PM", "PTS", "REB", "AST", "ST", "BLK", "TO"], lg.categories
    assert not lg.categories[-1].higher_better
    assert lg.slots == ["PG", "SG", "G", "SF", "PF", "F", "C", "C", "Util", "Util"], lg.slots
    assert lg.bench_count == 3 and lg.il_count == 2 and lg.max_weekly_adds == 4
    assert len(lg.weeks) == len(demo.weeks)
    assert b.me == client.tk[demo._teams[0].key], b.me
    assert len(b.teams) == 10 and all(len(v) >= 13 for v in b.rosters.values())
    p = next(iter(b.players.values()))
    assert p.team in demo.sched.by_team, p.team
    ny = [x for x in b.players.values() if x.team == "NYK"]
    assert ny, "NY -> NYK 沒有轉換"
    assert len(b.season) > 150, len(b.season)
    k = b.rostered_keys()[0]
    dk = client.pk_rev[k]
    assert abs(b.season[k]["PTS"] - demo.season_rates[dk]["PTS"]) < 0.06, (b.season[k], demo.season_rates[dk])
    print("rates:", src.diag.get("rates:season"), "|", src.diag.get("rates:recent"))
    assert "總和" in src.diag["rates:recent"]
    assert b.fa_keys and any(o.type == "waivers" and o.waiver_date for o in b.fa_own.values())
    m = b.my_matchup
    assert m and m.totals[b.me].get("FGA"), m
    mp = project_matchup(b.ctx, m, b.rosters, b.me)
    print("matchup", mp.cur_score, mp.proj_score, round(mp.p_win, 3))
    base, rows = recommend.recommend(b)
    assert rows
    st = league.strengths(b)
    ap = league.allplay(b, st)
    sbs = {w: src.scoreboard(w) for w in range(1, lg.end_week + 1)}
    prev = sbs[lg.current_week - 1]
    assert prev[0].status == "postevent" and prev[0].cat_winners
    sim = league.simulate_season(b, sbs, src.standings(), n=500)
    assert abs(sum(v["playoff"] for v in sim["teams"].values()) - 6) < 0.01
    tx = src.transactions()
    assert tx and any(mv.action == "drop" and mv.from_team for t in tx for mv in t.moves)
    dr = radar.drop_radar(b, tx)
    assert dr["rows"], "被丟雷達沒有資料"
    print("drops:", [(r["name"], r["status"], r["waiver_date"]) for r in dr["rows"]])
    sr = radar.shooting_radar(b, src.baseline_pct(b.rostered_keys()[:50]))
    print("radar n", sr["n"], "baseline:", src.diag.get("baseline"))
    w = lg.current_week - 1
    s, e = lg.weeks[w]
    dates = [s + timedelta(days=i) for i in range((e - s).days + 1)]
    keys = [mv.player_key for t in tx for mv in t.moves]
    pt = src.period_totals(keys, w, dates)
    rep = report.build_report(b, w, prev, tx, pt, sbs[w + 1], ap["power"])
    assert "戰報" in rep["text"]
    # 新功能用到的端點
    assert src.draft_status() == "postdraft"
    dr = src.draft_results()
    assert len(dr) == 30 and dr[0]["pick"] == 1 and dr[0]["player"].startswith("466.p.")
    pool, _ = src.draft_pool(50)
    assert len(pool) == 50
    adp = src.draft_analysis(pool[:30])
    assert adp and all(v["adp"] > 0 for v in adp.values())
    day = src.team_day_totals(b.me, lg.weeks[lg.current_week][0])
    assert "FGA" in day and "PTS" in day
    from fantasy.analysis.service import Analysis
    an = Analysis(b)
    tr = an.trend()
    assert tr and tr[-1]["label"] == "現在"
    assert an.draft_rankings(()) and an.hot_pickups() is not None
    assert any(p.owned_delta is not None for p in b.players.values())
    print("calls:", len(client.calls))
    print("ALL OK")


if __name__ == "__main__":
    test_live_code_path_with_yahoo_format()
