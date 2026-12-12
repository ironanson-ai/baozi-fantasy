"""Analysis：同一次資料讀取上的所有分析，算過一次就記住。

畫面只跟這個物件拿結果，不直接呼叫計算程式，所以切換畫面、按按鈕都不用重算；
任何一項失敗只會影響那一區，錯誤訊息記在 errors，給「檢查」畫面看。
"""
from __future__ import annotations

import logging
from datetime import timedelta

from fantasy.analysis import draft as D
from fantasy.analysis import league as L
from fantasy.analysis import managers, news, radar, records, recommend, report, review, stream, trade, trend, versus
from fantasy.config import TH
from fantasy.core.projection import lineup_check, project_matchup, week_dates
from fantasy.data.nba import ET

log = logging.getLogger("baozi.analysis")
_MISSING = object()


class Analysis:
    def __init__(self, bundle):
        self.b = bundle
        self._memo: dict = {}
        self.errors: dict[str, str] = {}

    # ---------- 工具 ----------
    def _get(self, key, fn, default=None):
        hit = self._memo.get(key, _MISSING)
        if hit is not _MISSING:
            return hit
        try:
            val = fn()
        except Exception as e:  # noqa: BLE001  一區壞掉不影響其他區
            log.exception("analysis %s failed", key)
            self.errors[str(key)] = f"{type(e).__name__}: {e}"
            val = default
        self._memo[key] = val
        return val

    @property
    def ready(self) -> bool:
        return self.b.ctx is not None

    @property
    def league(self):
        return self.b.league

    # ---------- 本週 ----------
    def my_proj(self):
        m = self.b.my_matchup
        if not m or not self.ready:
            return None
        return self._get("my_proj", lambda: project_matchup(self.b.ctx, m, self.b.rosters, self.b.me))

    def lineup_issues(self) -> list[dict]:
        if not self.ready:
            return []
        return self._get("lineup", lambda: lineup_check(self.b.ctx, self.b.rosters.get(self.b.me, []), self.b.today), [])

    def recommendations(self, add_today: bool):
        if not self.ready or not self.b.my_matchup:
            return None, []
        return self._get(("rec", add_today), lambda: recommend.recommend(self.b, add_today=add_today), (None, []))

    def long_term(self) -> list[dict]:
        return self._get("long_term", lambda: recommend.long_term(self.b), [])

    def adds_left(self):
        return recommend.adds_left(self.b)

    def valuer(self):
        return self._get("valuer", lambda: radar.valuer(self.b))

    def form(self) -> dict[str, float]:
        """近 30 天價值 − 本季價值（正的是手感好）。"""
        def calc():
            V = self.valuer()
            out = {}
            for k in self.b.rostered_keys() + self.b.fa_keys:
                s, r = self.b.season.get(k), self.b.recent.get(k)
                if s and r:
                    out[k] = V.value(r)[0] - V.value(s)[0]
            return out
        return self._get("form", calc, {})

    def league_matchups(self) -> list[tuple]:
        def calc():
            out = []
            for m in self.b.matchups:
                a, _ = m.team_keys
                out.append((m, project_matchup(self.b.ctx, m, self.b.rosters, a)))
            return out
        return self._get("league_matchups", calc, []) if self.ready else []

    def bench_counts(self, team: str):
        def calc():
            dates = [d for d in week_dates(self.league, self.league.current_week) if d < self.b.today]
            played, benched = {}, {}
            for d in dates:
                for s in self.b.src.team_roster(team, d):
                    p = self.b.players.get(s.player_key)
                    if not p or s.on_il or not self.b.schedule.game_on(p.team, d):
                        continue
                    played[s.player_key] = played.get(s.player_key, 0) + 1
                    if not s.starting:
                        benched[s.player_key] = benched.get(s.player_key, 0) + 1
            return played, benched
        return self._get(("bench", team), calc, (None, None))

    # ---------- 全聯盟 ----------
    def strengths(self):
        return self._get("strengths", lambda: L.strengths(self.b)) if self.ready else None

    def allplay(self):
        st = self.strengths()
        return self._get("allplay", lambda: L.allplay(self.b, st)) if st else None

    def power_order(self) -> list[str]:
        ap = self.allplay()
        if not ap:
            return []
        return sorted(ap["power"], key=lambda t: -ap["power"][t])

    def scoreboards(self) -> dict[int, list]:
        def calc():
            out = {}
            for w in range(self.league.start_week, self.league.end_week + 1):
                try:
                    out[w] = self.b.src.scoreboard(w)
                except Exception as e:  # noqa: BLE001
                    self.errors[f"scoreboard {w}"] = str(e)
                    out[w] = []
            return out
        return self._get("scoreboards", calc, {})

    def past_scoreboards(self) -> dict[int, list]:
        def calc():
            out = {}
            for w in range(self.league.start_week, self.league.current_week):
                try:
                    out[w] = self.b.src.scoreboard(w)
                except Exception as e:  # noqa: BLE001
                    self.errors[f"scoreboard {w}"] = str(e)
                    out[w] = []
            return out
        if "scoreboards" in self._memo:
            return {w: v for w, v in self._memo["scoreboards"].items() if w < self.league.current_week}
        return self._get("past_scoreboards", calc, {})

    def standings(self) -> dict:
        return self._get("standings", self.b.src.standings, {})

    def luck(self) -> dict:
        return self._get("luck", lambda: L.luck(self.b, self.past_scoreboards()), {})

    def season_sim(self) -> dict | None:
        return self._get("season_sim", lambda: L.simulate_season(self.b, self.scoreboards(), self.standings()))

    def my_weeks(self) -> list[dict]:
        return self._get("my_weeks", lambda: L.my_weeks(self.b, self.scoreboards()), [])

    def weekly_allplay(self) -> dict[int, dict]:
        """每一週（已結束）每隊跟全聯盟比的勝率：{week: {team: pct}}。"""
        def calc():
            out = {}
            for w, ms in sorted(self.past_scoreboards().items()):
                if not ms or any(m.status != "postevent" for m in ms):
                    continue
                ap = L.week_allplay(self.b.league.categories, ms)
                out[w] = {t: x["pct"] for t, x in ap.items()}
            return out
        return self._get("weekly_allplay", calc, {})

    def actual_strengths(self):
        return self._get("actual_strengths", lambda: L.actual_season(self.b, self.past_scoreboards()))

    def playoff_games(self) -> dict:
        return self._get("playoff_games", lambda: L.playoff_games(self.b), {})

    # ---------- 雷達 ----------
    def transactions(self) -> list:
        return self._get("transactions", self.b.src.transactions, [])

    def drop_radar(self, days: float = 3.0) -> dict:
        return self._get(("drops", days), lambda: radar.drop_radar(self.b, self.transactions(), days=days),
                         {"rows": [], "weakest": None})

    def baseline(self) -> dict:
        keys = list(dict.fromkeys(self.b.rostered_keys() + self.b.fa_keys))
        return self._get("baseline", lambda: self.b.src.baseline_pct(keys), {})

    def shooting(self, with_baseline: bool = True) -> dict:
        key = ("shooting", with_baseline)
        if not with_baseline and ("shooting", True) in self._memo:
            return self._memo[("shooting", True)]
        base = self.baseline() if with_baseline else {}
        return self._get(key, lambda: radar.shooting_radar(self.b, base),
                         {"sell": [], "hold": [], "buy": [], "rise": [], "cold_fa": [], "n": 0,
                          "has_fg": False, "has_ft": False})

    # ---------- 週報 ----------
    def report(self, week: int) -> dict | None:
        def calc():
            lg = self.league
            ms = self.b.src.scoreboard(week)
            tx = self.transactions()
            s, e = lg.weeks[week]
            keys = list({mv.player_key for t in tx if s <= t.timestamp.astimezone(ET).date() <= e for mv in t.moves})
            try:
                pt = self.b.src.period_totals(keys, week, week_dates(lg, week)) if keys else {}
            except Exception as ex:  # noqa: BLE001
                self.errors["period_totals"] = str(ex)
                pt = {}
            nxt = None
            if week + 1 in lg.weeks:
                try:
                    nxt = self.b.src.scoreboard(week + 1)
                except Exception:  # noqa: BLE001
                    nxt = None
            ap = self.allplay()
            return report.build_report(self.b, week, ms, tx, pt, nxt, ap["power"] if ap else None)
        return self._get(("report", week), calc)

    # ---------- 對戰 ----------
    def versus(self, a: str, o: str, basis: str, week: int | None = None):
        return self._get(("versus", a, o, basis, week), lambda: versus.simulate(self.b, a, o, basis, week))

    # ---------- 首頁：今日行動 ----------
    def actions(self, add_today: bool) -> list[dict]:
        def calc():
            out = []
            b = self.b
            issues = self.lineup_issues()
            bench = [i for i in issues if i["kind"] == "bench"]
            start = [i for i in issues if i["kind"] == "start"]
            if bench or start:
                names = "、".join(i["player"].name for i in bench[:2])
                out.append({"icon": "📋", "tone": "warn", "dest": "", "short": "先發可以調整",
                            "faces": [{"p": i["player"], "mark": "↑", "tone": "good"} for i in bench[:3]]
                            + [{"p": i["player"], "mark": "↓", "tone": "bad", "out": True} for i in start[:2]],
                            "title": "今天的先發可以調整",
                            "detail": (f"{names} 有比賽卻坐板凳" if bench else "")
                            + ("；" if bench and start else "")
                            + (f"{len(start)} 人沒比賽或缺陣卻佔先發" if start else "")})
            for i in issues:
                if i["kind"] == "il":
                    out.append({"icon": "🏥", "tone": "info", "dest": "球員 › 傷兵", "short": "可以移到 IL",
                                "faces": [{"p": i["player"], "mark": "IL", "tone": "info"}],
                                "title": f"{i['player'].name} 可以移到 IL", "detail": "空出名單位置，多簽一個人"})
                    break
            left = self.adds_left()
            _, rows = self.recommendations(add_today)
            good = [r for r in rows if r["delta"] >= TH.action_fa_gain]
            if good and left != 0:
                r = good[0]
                p, d = b.players.get(r["add"]), b.players.get(r["drop"])
                out.append({"icon": "➕", "tone": "good", "dest": "球員 › 簽誰",
                            "short": f"簽 {p.name.split()[-1] if p else '?'}",
                            "faces": [{"p": p, "mark": "+", "tone": "good"}, {"p": d, "mark": "−", "tone": "bad", "out": True}],
                            "badge": f"{r['dwin'] * 100:+.0f}%", "badge_sub": "勝率",
                            "title": f"簽 {p.name if p else '?'}、丟 {d.name if d else '?'}",
                            "detail": f"本週預估多拿 {r['delta']:+.2f} 個類別，勝率 {r['dwin'] * 100:+.0f}%"})
            elif left == 0:
                out.append({"icon": "⛔", "tone": "info", "dest": "", "short": "本週簽人用完了",
                            "title": "本週簽人次數用完了", "detail": "下週一重新計算"})
            hot = [r for r in self.drop_radar(2.0)["rows"] if r["hot"]]
            if hot:
                r = hot[0]
                when = "waiver 中，可以先送 claim" if r["status"] == "waivers" else "現在就能簽"
                hp = b.players.get(r["key"]) if r.get("key") else None
                out.append({"icon": "🔥", "tone": "good", "dest": "球員 › 搶人",
                            "short": f"{r['name'].split()[-1]} 剛被丟",
                            "faces": [{"p": hp, "mark": "🔥", "tone": "warn"}] if hp else [],
                            "badge": "waiver" if r["status"] == "waivers" else "可簽", "badge_sub": f"還有 {len(hot) - 1} 人" if len(hot) > 1 else "",
                            "title": f"{r['name']} 剛被丟" + (f"（還有 {len(hot) - 1} 人）" if len(hot) > 1 else ""),
                            "detail": f"比你名單最弱的人好，{when}"})
            hotp = [r for r in self.hot_pickups() if (r["delta"] or 0) >= 8]
            if hotp:
                p = b.players.get(hotp[0]["key"])
                out.append({"icon": "🚀", "tone": "good", "dest": "球員 › 搶人",
                            "short": f"{p.name.split()[-1] if p else '?'} 被搶中",
                            "faces": [{"p": p, "mark": "↗", "tone": "good"}] if p else [],
                            "badge": f"+{hotp[0]['delta']:.0f}%", "badge_sub": "持有率",
                            "title": f"{p.name if p else '?'} 持有率暴漲 +{hotp[0]['delta']:.0f}%",
                            "detail": "大家正在搶，還是自由球員"})
            try:
                mine_news = [x for x in self.news() if x["relevance"] >= 3]
            except Exception:  # noqa: BLE001
                mine_news = []
            if mine_news:
                x = mine_news[0]
                p = b.players.get(x["keys"][0]) if x["keys"] else None
                out.append({"icon": "📰", "tone": "info", "dest": "球員 › 新聞",
                            "short": f"{p.name.split()[-1] if p else '球員'} 有新消息",
                            "faces": [{"p": p, "mark": "!", "tone": "info"}] if p else [],
                            "badge": x["kind_zh"], "badge_sub": "",
                            "title": f"你的 {p.name if p else '球員'} 有新消息（{x['kind_zh']}）",
                            "detail": x["headline"][:60]})
            sh = self.shooting(with_baseline=False)
            if sh["sell"]:
                r = sh["sell"][0]
                out.append({"icon": "💰", "tone": "info", "dest": "球員 › 手感",
                            "short": f"{r['player'].name.split()[-1]} 手感正熱",
                            "faces": [{"p": r["player"], "mark": "🔥", "tone": "warn"}],
                            "badge": "趁高賣", "badge_sub": "",
                            "title": f"{r['player'].name} 手感正熱", "detail": "命中率高於平常、出手沒變多，適合趁高交易"})
            s_, e_ = self.week_window()
            if e_ and (e_ - b.today).days <= 2:
                try:
                    pv = self.preview()
                except Exception as ex:  # noqa: BLE001
                    self.errors["preview"] = str(ex)
                    pv = None
                if pv:
                    pm = pv["mp"]
                    out.append({"icon": "🔮", "tone": "info", "dest": "對戰 › 下週預告",
                                "teams": [(b.team_name(b.me), b.me), (b.team_name(pv["opp"]), pv["opp"])],
                                "short": f"下週對 {b.team_name(pv['opp'])[:6]}",
                                "badge": f"{pm.p_win * 100:.0f}%", "badge_sub": "勝率",
                                "title": f"下週對上 {b.team_name(pv['opp'])}",
                                "detail": f"場次 {pv['games_me']} vs {pv['games_opp']}"
                                + (f"，拉鋸 {'、'.join(c.abbr for c in pv['swing'][:3])}" if pv["swing"] else "")})
            mp = self.my_proj()
            if mp:
                tight = [r["cat"].abbr for r in mp.rows if TH.win_tight_low <= r["pw"] <= TH.win_tight_high]
                if tight:
                    out.append({"icon": "⚡", "tone": "info", "dest": "",
                                "title": f"拉鋸類別：{'、'.join(tight)}", "detail": "勝負還沒定，最值得補強"})
            pv_i = next((i for i, a in enumerate(out) if a.get("dest") == "對戰 › 下週預告"), None)
            if pv_i is not None and pv_i > 2:
                out.insert(2, out.pop(pv_i))
            return out
        return self._get(("actions", add_today), calc, [])

    # ---------- 新功能 ----------
    def stream_plan(self, add_today: bool):
        return self._get(("stream", add_today), lambda: stream.plan(self.b, add_today))

    def trend(self) -> list[dict]:
        return self._get("trend", lambda: trend.winprob_trend(self.b), []) if self.ready else []

    def opponent_moves(self) -> list[dict]:
        def calc():
            b = self.b
            m = b.my_matchup
            if not m:
                return []
            opp = m.opponent(b.me)
            s, e = self.week_window()
            out = []
            for t in self.transactions():
                if not (s <= t.timestamp.astimezone(ET).date() <= e):
                    continue
                for mv in t.moves:
                    if (mv.action == "add" and mv.to_team == opp) or (mv.action == "drop" and mv.from_team == opp):
                        out.append({"ts": t.timestamp, "action": mv.action, "key": mv.player_key, "name": mv.player_name})
            return sorted(out, key=lambda x: x["ts"], reverse=True)
        return self._get("opp_moves", calc, [])

    def next_week(self) -> dict:
        def calc():
            b, lg = self.b, self.league
            w = lg.current_week + 1
            if w not in lg.weeks or b.schedule is None:
                return {}
            s, e = lg.weeks[w]
            cnt = lambda k: b.schedule.count(b.players[k].team, s, e) if k in b.players else 0  # noqa: E731
            mine = sum(cnt(x.player_key) for x in b.rosters.get(b.me, []) if not x.on_il)
            nxt_opp = None
            try:
                ms = b.src.scoreboard(w)
                m = next((x for x in ms if b.me in x.team_keys), None)
                nxt_opp = m.opponent(b.me) if m else None
            except Exception:  # noqa: BLE001
                pass
            opp_g = sum(cnt(x.player_key) for x in b.rosters.get(nxt_opp, []) if not x.on_il) if nxt_opp else None
            fa = [k for k in b.fa_keys if cnt(k) >= 4 and b.long_values.get(k, -9) > -2.5]
            fa.sort(key=lambda k: (-cnt(k), -b.long_values.get(k, -9)))
            teams = sorted(((t, b.schedule.count(t, s, e)) for t in b.schedule.by_team), key=lambda x: -x[1])
            return {"week": w, "start": s, "end": e, "mine": mine, "opp": nxt_opp, "opp_games": opp_g,
                    "fa": [(k, cnt(k)) for k in fa[:8]], "teams": teams}
        return self._get("next_week", calc, {})

    def hot_pickups(self) -> list[dict]:
        def calc():
            b = self.b
            rows = [{"key": k, "delta": b.players[k].owned_delta, "owned": b.players[k].percent_owned,
                     "value": b.long_values.get(k), "recent": b.values.get(k)}
                    for k in b.fa_keys if k in b.players and (b.players[k].owned_delta or 0) >= 2]
            rows.sort(key=lambda r: -(r["delta"] or 0))
            return rows[:12]
        return self._get("hot", calc, [])

    def news(self) -> list[dict]:
        return self._get("news", lambda: news.analyze(self.b, self.b.src.news()), [])

    def trade_eval(self, partner: str, give: tuple, get: tuple):
        st, ap = self.strengths(), self.allplay()
        if not st or not give and not get:
            return None
        return self._get(("trade", partner, give, get),
                         lambda: trade.evaluate(self.b, partner, list(give), list(get), st, ap, self.scoreboards()))

    def trade_message(self, partner: str, give: tuple, get: tuple) -> str:
        return trade.message(self.b, partner, list(give), list(get), self.strengths())

    def preview(self):
        from fantasy.analysis import preview as P
        return self._get("preview", lambda: P.preview(self))

    def scout(self, team: str):
        from fantasy.analysis import scout as S
        return self._get(("scout", team), lambda: S.scout(self, team))

    def review(self):
        return self._get("review", lambda: review.last_week(self.b, self.past_scoreboards(), self.transactions()))

    def managers(self) -> list[dict]:
        return self._get("managers", lambda: managers.profiles(self.b, self.transactions()), [])

    def records(self) -> dict:
        return self._get("records", lambda: records.records(self.b, self.past_scoreboards()), {})

    # ---------- 選秀 ----------
    def draft_status(self) -> str:
        return self._get("draft_status", self.b.src.draft_status, "")

    def draft_pool(self) -> tuple[list[str], dict]:
        def calc():
            b = self.b
            keys, players = b.src.draft_pool(200)
            for k, p in players.items():
                b.players.setdefault(k, p)
            missing = [k for k in keys if k not in b.rates]
            rates = dict(b.rates)
            if missing:
                extra = b.src.player_rates(missing, "season")
                rates.update(extra)
            return keys, rates
        return self._get("draft_pool", calc, ([], {}))

    def adp(self) -> dict:
        keys, _ = self.draft_pool()
        return self._get("adp", lambda: self.b.src.draft_analysis(keys), {})

    def draft_rankings(self, punts: tuple) -> list[dict]:
        keys, rates = self.draft_pool()
        return self._get(("draft_rank", punts), lambda: D.rankings(self.b, keys, rates, set(punts)), [])

    def draft_results(self) -> list[dict]:
        return self._get("draft_results", self.b.src.draft_results, [])

    def week_window(self):
        lg = self.league
        return lg.weeks.get(lg.current_week, (self.b.today, self.b.today + timedelta(days=6)))
