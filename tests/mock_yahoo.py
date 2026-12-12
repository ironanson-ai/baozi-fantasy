"""仿 Yahoo Fantasy API 格式的假伺服器：用示範聯盟的資料，回傳 Yahoo 那種巢狀 JSON。"""
from __future__ import annotations

import re
from datetime import date, timedelta

from fantasy.data.demo import SLOTS, DemoSource
from fantasy.data.yahoo import YahooError

Y_ABBR = {"GSW": "GS", "NYK": "NY", "NOP": "NO", "SAS": "SA", "PHX": "Pho", "UTA": "Uta", "WAS": "Was",
          "BKN": "Bkn", "BOS": "Bos", "PHI": "Phi", "TOR": "Tor", "CHI": "Chi", "CLE": "Cle", "DET": "Det"}
SID = {"FGA": 3, "FGM": 4, "FTA": 6, "FTM": 7, "3PA": 9, "3PM": 10, "PTS": 12, "REB": 15, "AST": 16,
       "ST": 17, "BLK": 18, "TO": 19}
CAT_IDS = [5, 8, 10, 12, 15, 16, 17, 18, 19]


class MockYahooClient:
    def __init__(self, demo: DemoSource, fail_average_recent=True):
        self.d = demo
        self.lk = "466.l.777"
        self.calls = []
        self.fail_average_recent = fail_average_recent
        self.tk = {t.key: f"466.l.777.t.{i + 1}" for i, t in enumerate(demo._teams)}
        self.tk_rev = {v: k for k, v in self.tk.items()}
        self.pk = {k: k.replace("demo.p.", "466.p.") for k in demo._pl}
        self.pk_rev = {v: k for k, v in self.pk.items()}

    # ---------- helpers ----------
    def _meta(self):
        lg = self.d.league()
        return {"league_key": self.lk, "league_id": "777", "name": "包子聯盟（仿 Yahoo）", "num_teams": 10,
                "current_week": lg.current_week, "start_week": "1", "end_week": str(lg.end_week),
                "season": self.d.season, "scoring_type": "head", "draft_status": "postdraft"}

    def _team_meta(self, demo_key):
        t = next(x for x in self.d._teams if x.key == demo_key)
        return [{"team_key": self.tk[demo_key]}, {"team_id": self.tk[demo_key].split(".")[-1]}, {"name": t.name},
                {"is_owned_by_current_login": 1} if t.is_mine else [], {"url": "https://x"},
                {"team_logos": [{"team_logo": {"size": "large", "url": "https://logo"}}]}, [],
                {"waiver_priority": 3}, {"number_of_moves": str(t.moves)}, {"number_of_trades": 0},
                {"roster_adds": {"coverage_type": "week", "coverage_value": "8", "value": str(t.adds_this_week)}},
                [], {"league_scoring_type": "head"}, [], [],
                {"managers": [{"manager": {"manager_id": "1", "nickname": t.manager,
                                           "is_current_login": "1" if t.is_mine else "0"}}]}]

    def _player_meta(self, demo_key):
        p = self.d._pl[demo_key]
        first, last = p.name.split(" ", 1)
        m = [{"player_key": self.pk[demo_key]}, {"player_id": self.pk[demo_key].split(".")[-1]},
             {"name": {"full": p.name, "first": first, "last": last, "ascii_first": first}},
             {"editorial_player_key": "nba.p.1"}, {"editorial_team_key": "nba.t.1"},
             {"editorial_team_full_name": "Team"}, {"editorial_team_abbr": Y_ABBR.get(p.team, p.team.title())},
             {"uniform_number": "1"}, {"display_position": p.display_pos}, {"headshot": {"url": "x", "size": "small"}},
             {"image_url": "x"}, {"is_undroppable": "0"}, {"position_type": "P"},
             {"primary_position": p.display_pos.split(",")[0]},
             {"eligible_positions": [{"position": x} for x in p.positions]}, {"has_player_notes": 1}, []]
        if p.status:
            m.append({"status": p.status, "status_full": "x", "injury_note": p.injury_note})
        return m

    @staticmethod
    def _coll(items, name):
        out = {str(i): {name: it} for i, it in enumerate(items)}
        out["count"] = len(items)
        return out

    def _stats(self, bases: dict, avg: bool):
        out = []

        def f(v):
            return f"{v:.1f}" if avg else str(int(round(v)))

        if "FGM" in bases:
            out.append({"stat": {"stat_id": "9004003", "value": f"{f(bases['FGM'])}/{f(bases['FGA'])}"}})
            out.append({"stat": {"stat_id": "5", "value": f"{bases['FGM'] / max(bases['FGA'], 1e-9):.3f}".lstrip('0')}})
        if "FTM" in bases:
            out.append({"stat": {"stat_id": "9007006", "value": f"{f(bases['FTM'])}/{f(bases['FTA'])}"}})
            out.append({"stat": {"stat_id": "8", "value": f"{bases['FTM'] / max(bases['FTA'], 1e-9):.3f}".lstrip('0')}})
        for b in ("3PM", "PTS", "REB", "AST", "ST", "BLK", "TO"):
            if b in bases:
                out.append({"stat": {"stat_id": str(SID[b]), "value": f(bases[b])}})
        return out

    def _players_with(self, keys, sub_fn):
        items = []
        for yk in keys:
            dk = self.pk_rev.get(yk)
            if not dk:
                continue
            sub = sub_fn(dk)
            items.append([self._player_meta(dk)] + ([sub] if sub is not None else []))
        return {"league": [self._meta(), {"players": self._coll(items, "player")}]}

    # ---------- dispatcher ----------
    def get(self, path, ttl=0):
        self.calls.append(path)
        d = self.d
        if path.startswith("users;use_login=1"):
            lg = [{"league_key": self.lk, "league_id": "777", "name": "包子聯盟（仿 Yahoo）", "season": d.season}]
            game = [{"game_key": "466", "code": "nba", "season": d.season}, {"leagues": self._coll([lg], "league")}]
            return {"users": self._coll([[{"guid": "G"}, {"games": self._coll([game], "game")}]], "user")}
        if path == f"league/{self.lk}/settings":
            rp = []
            for pos in ["PG", "SG", "G", "SF", "PF", "F", "C", "Util"]:
                rp.append({"roster_position": {"position": pos, "position_type": "P", "count": SLOTS.count(pos),
                                               "is_starting_position": 1}})
            rp += [{"roster_position": {"position": "BN", "count": 3, "is_starting_position": 0}},
                   {"roster_position": {"position": "IL", "count": 2, "is_starting_position": 0}}]
            disp = {5: "FG%", 8: "FT%", 10: "3PTM", 12: "PTS", 15: "REB", 16: "AST", 17: "ST", 18: "BLK", 19: "TO"}
            stats = [{"stat": {"stat_id": 9004003, "enabled": "1", "display_name": "FGM/A", "sort_order": "1",
                               "position_type": "P", "is_only_display_stat": "1"}}]
            for sid in CAT_IDS:
                stats.append({"stat": {"stat_id": sid, "enabled": "1", "name": disp[sid], "display_name": disp[sid],
                                       "sort_order": "0" if sid == 19 else "1", "position_type": "P",
                                       "stat_position_types": [{"stat_position_type": {"position_type": "P"}}]}})
            st = [{"draft_type": "live", "max_weekly_adds": "4", "waiver_time": "2", "uses_playoff": "1",
                   "playoff_start_week": str(d.playoff_start), "num_playoff_teams": "6",
                   "roster_positions": rp, "stat_categories": {"stats": stats}}]
            return {"league": [self._meta(), {"settings": st}]}
        if path == "game/466/game_weeks":
            gws = [{"week": str(w), "display_name": str(w), "start": s.isoformat(), "end": e.isoformat()}
                   for w, (s, e) in d.weeks.items()]
            return {"game": [{"game_key": "466"}, {"game_weeks": self._coll(gws, "game_week")}]}
        if path == f"league/{self.lk}/teams":
            teams = [[self._team_meta(t.key)] for t in d._teams]
            return {"league": [self._meta(), {"teams": self._coll(teams, "team")}]}
        m = re.match(rf"league/{re.escape(self.lk)}/teams/roster;date=(\S+)", path)
        if m:
            dd = date.fromisoformat(m.group(1))
            teams = []
            for t in d._teams:
                pls = []
                for s in d.team_roster(t.key, dd):
                    pls.append([self._player_meta(s.player_key),
                                {"selected_position": [{"coverage_type": "date", "date": dd.isoformat()},
                                                       {"position": s.slot}, {"is_flex": 0}]}])
                teams.append([self._team_meta(t.key), {"roster": {"coverage_type": "date", "date": dd.isoformat(),
                                                                   "is_editable": 1,
                                                                   "0": {"players": self._coll(pls, "player")}}}])
            return {"league": [self._meta(), {"teams": self._coll(teams, "team")}]}
        m = re.match(r"team/(\S+?)/roster;date=(\S+)", path)
        if m:
            dk, dd = self.tk_rev[m.group(1)], date.fromisoformat(m.group(2))
            pls = [[self._player_meta(s.player_key), {"selected_position": [{"position": s.slot}]}]
                   for s in d.team_roster(dk, dd)]
            return {"team": [self._team_meta(dk), {"roster": {"0": {"players": self._coll(pls, "player")}}}]}
        m = re.match(rf"league/{re.escape(self.lk)}/players;player_keys=([^/]+)/(\w+)(?:;(.*))?$", path)
        if m:
            keys, sub, param = m.group(1).split(","), m.group(2), m.group(3) or ""
            if len(keys) > 25:
                raise YahooError(400, "too many keys")
            if sub == "stats":
                if param == "type=average_season":
                    return self._players_with(keys, lambda k: {"player_stats": {"0": {"coverage_type": "season"},
                                                                                "stats": self._stats(d.season_rates[k], True)}})
                if param == "type=average_lastmonth":
                    if self.fail_average_recent:
                        raise YahooError(400, "Invalid stat type")
                    return self._players_with(keys, lambda k: {"player_stats": {"stats": self._stats(d.recent_rates[k], True)}})
                if param == "type=lastmonth":
                    def tot(k):
                        r = d.recent_rates[k]
                        g = r.get("GP", 0)
                        return {"player_stats": {"coverage_type": "lastmonth",
                                                 "stats": self._stats({b: v * g for b, v in r.items() if b != "GP"}, False)}}
                    return self._players_with(keys, tot)
                mm = re.match(r"type=season;season=(\d+)", param)
                if mm:
                    return self._players_with(keys, lambda k: {"player_stats": {"stats": self._stats(d.last_totals[k], False)}})
                mm = re.match(r"type=week;week=(\d+)", param)
                if mm:
                    w = int(mm.group(1))
                    s, e = d.weeks[w]
                    dates = [s + timedelta(days=i) for i in range((e - s).days + 1)]
                    pt = d.period_totals([self.pk_rev[k] for k in keys if k in self.pk_rev], w, dates)
                    return self._players_with(keys, lambda k: {"player_stats": {"stats": self._stats(pt.get(k, {}), False)}})
                raise YahooError(400, f"unsupported {param}")
            if sub == "ownership":
                own = d.ownership([self.pk_rev[k] for k in keys if k in self.pk_rev])

                def o(k):
                    x = own.get(k)
                    if x.type == "team":
                        return {"ownership": {"ownership_type": "team", "owner_team_key": self.tk[x.owner],
                                              "owner_team_name": "x"}}
                    if x.type == "waivers":
                        return {"ownership": {"ownership_type": "waivers", "waiver_date": x.waiver_date.isoformat()}}
                    return {"ownership": {"ownership_type": "freeagents"}}
                return self._players_with(keys, o)
            if sub == "draft_analysis":
                da = d.draft_analysis([self.pk_rev[k] for k in keys if k in self.pk_rev])
                return self._players_with(keys, lambda k: {"draft_analysis": [
                    {"average_pick": f"{da[k]['adp']:.1f}"}, {"average_round": "1.0"}, {"average_cost": "-"},
                    {"percent_drafted": f"{da[k]['pct']:.2f}"}]} if k in da else None)
            if sub == "percent_owned":
                return self._players_with(keys, lambda k: {"percent_owned": [{"coverage_type": "week", "week": "8"},
                                                                             {"value": str(int(d._pl[k].percent_owned or 0))},
                                                                             {"delta": "+1"}]})
        m = re.match(rf"league/{re.escape(self.lk)}/players;status=(\w+);(.*)$", path)
        if m:
            status, q = m.group(1), m.group(2)
            keys, _, own = d.free_agents()
            pool = [k for k in keys if (own[k].type == "waivers") == (status == "W")]
            start = int(re.search(r"start=(\d+)", q).group(1)) if "start=" in q else 0
            if "sort_type=lastmonth" in q:
                pool = sorted(pool, key=lambda k: -sum(d.recent_rates[k].get(b, 0) for b in ("PTS", "REB", "AST")))
            cnt = int(re.search(r"count=(\d+)", q).group(1))
            sel = pool[start:start + cnt]
            if q.endswith("/percent_owned"):
                items = [[self._player_meta(k), {"percent_owned": [{"coverage_type": "week"},
                                                                   {"value": str(int(d._pl[k].percent_owned or 0))},
                                                                   {"delta": f"{d._pl[k].owned_delta or 0:+.0f}"}]}] for k in sel]
            else:
                items = [[self._player_meta(k)] for k in sel]
            return {"league": [self._meta(), {"players": self._coll(items, "player")}]}
        m = re.match(rf"league/{re.escape(self.lk)}/scoreboard;week=(\d+)", path)
        if m:
            w = int(m.group(1))
            mus = []
            for mu in d.scoreboard(w):
                teams = []
                for tk in mu.team_keys:
                    teams.append([self._team_meta(tk), {"team_stats": {"coverage_type": "week", "week": str(w),
                                                                       "stats": self._stats(mu.totals.get(tk) or {}, False)},
                                                        "team_points": {"coverage_type": "week", "week": str(w),
                                                                        "total": str(int(mu.points.get(tk, 0)))}}])
                sw = []
                for sid, win in mu.cat_winners.items():
                    sw.append({"stat_winner": {"stat_id": str(sid), "is_tied": 1} if win == "tie" else
                               {"stat_id": str(sid), "winner_team_key": self.tk[win]}})
                mus.append({"week": str(w), "week_start": mu.start.isoformat(), "week_end": mu.end.isoformat(),
                            "status": mu.status, "is_playoffs": "0", "is_consolation": "0", "stat_winners": sw,
                            "0": {"teams": self._coll(teams, "team")}})
            return {"league": [self._meta(), {"scoreboard": {"0": {"matchups": self._coll(mus, "matchup")}, "week": str(w)}}]}
        if path == f"league/{self.lk}/standings":
            stn = d.standings()
            teams = [[self._team_meta(tk), {"team_points": {"total": "0"}},
                      {"team_standings": {"rank": v["rank"], "outcome_totals": {"wins": str(v["w"]), "losses": str(v["l"]),
                                                                               "ties": v["t"], "percentage": ".5"}}}]
                     for tk, v in stn.items()]
            return {"league": [self._meta(), {"standings": [{"teams": self._coll(teams, "team")}]}]}
        if path.startswith(f"league/{self.lk}/transactions"):
            trs = []
            for t in d.transactions():
                pls = []
                for mv in t.moves:
                    td = {"type": mv.action, "source_type": mv.source_type, "destination_type": mv.dest_type}
                    if mv.from_team:
                        td["source_team_key"] = self.tk[mv.from_team]
                    if mv.to_team:
                        td["destination_team_key"] = self.tk[mv.to_team]
                    pls.append([self._player_meta(mv.player_key), {"transaction_data": [td] if mv.action == "add" else td}])
                trs.append([{"transaction_key": t.key, "transaction_id": t.key[-3:], "type": t.type,
                             "status": "successful", "timestamp": str(int(t.timestamp.timestamp()))},
                            {"players": self._coll(pls, "player")}])
            return {"league": [self._meta(), {"transactions": self._coll(trs, "transaction")}]}
        if path == f"league/{self.lk}/draftresults":
            order = sorted(d._pl, key=lambda k: -d.values[k])[:30]
            res = [{"pick": i + 1, "round": i // 10 + 1, "team_key": self.tk[d._teams[i % 10].key],
                    "player_key": self.pk[k]} for i, k in enumerate(order)]
            return {"league": [self._meta(), {"draft_results": self._coll(res, "draft_result")}]}
        m = re.match(r"team/(\S+?)/stats;type=date;date=(\S+)", path)
        if m:
            dk, dd = self.tk_rev[m.group(1)], date.fromisoformat(m.group(2))
            return {"team": [self._team_meta(dk), {"team_stats": {"coverage_type": "date", "date": dd.isoformat(),
                                                                  "stats": self._stats(d.team_day_totals(dk, dd), False)}}]}
        m = re.match(rf"league/{re.escape(self.lk)}/players;sort=(\w+);start=(\d+);count=(\d+)$", path)
        if m:
            start, cnt = int(m.group(2)), int(m.group(3))
            keys, _ = d.draft_pool(200)
            return {"league": [self._meta(), {"players": self._coll([[self._player_meta(k)] for k in keys[start:start + cnt]], "player")}]}
        raise YahooError(404, f"mock 沒有這個路徑：{path}")


class DemoExternal:
    def __init__(self, demo):
        self.d = demo

    def schedule(self):
        return self.d.sched

    def injuries(self):
        return self.d.injuries()
