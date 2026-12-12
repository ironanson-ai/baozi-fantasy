"""示範資料：一個假的 10 隊聯盟（球員名字都是虛構的），讓 App 不用登入也能完整操作。"""
from __future__ import annotations

import random
import zlib
from datetime import date, datetime, time, timedelta, timezone

from fantasy.core.cats import default_categories
from fantasy.core.models import (NBA_TEAMS, Game, Injury, League, Matchup, Move, Ownership, Player,
                     RosterSpot, TeamInfo, Transaction, norm_name)
from fantasy.data.nba import ET, Schedule, today_et
from fantasy.core.projection import assign_day
from fantasy.core.values import zscores

FIRST = ["Avery", "Blake", "Cyrus", "Dorian", "Ezra", "Felix", "Gideon", "Hollis", "Idris", "Jasper",
         "Kellan", "Lionel", "Marlon", "Nico", "Orson", "Pierce", "Quincy", "Rocco", "Silas", "Thatcher",
         "Ulric", "Vaughn", "Wendell", "Xavi", "Yusuf", "Zane", "Ansel", "Bram", "Callum", "Desmond",
         "Emory", "Flint", "Grady", "Hugo", "Ignatius", "Jules", "Knox", "Lazlo", "Monty", "Nash"]
LAST = ["Ashgrove", "Blackwood", "Calloway", "Dunmore", "Everly", "Fairbanks", "Galloway", "Hartwell",
        "Ironside", "Jessup", "Kingsley", "Lockhart", "Merriweather", "Northcott", "Oakhurst", "Pemberton",
        "Quarles", "Ravensworth", "Stanhope", "Thornbury", "Underhill", "Vanterpool", "Whitlock", "Yardley",
        "Zeller", "Ambrose", "Bellamy", "Crowther", "Delacroix", "Easton", "Fenwick", "Greer", "Holloway",
        "Inglewood", "Jarrell", "Kessler", "Langford", "Mayweather", "Nightingale", "Ormsby", "Prescott",
        "Redfield", "Sinclair", "Tolliver", "Upshaw", "Vickers", "Wexford", "Ainsley", "Brightman", "Colfax",
        "Draper", "Ellery", "Fitzgerald", "Gallant", "Huxley", "Ingram", "Juniper", "Kincaid", "Lowell", "Marchetti"]
TEAM_NAMES = ["包子大軍", "小籠包特攻", "夜市牛排", "珍奶戰士", "臭豆腐軍團", "雞排大帝",
              "滷肉飯聯盟", "蚵仔煎旋風", "芒果冰風暴", "鹽酥雞之王"]
MANAGERS = ["包子", "阿明", "小華", "大雄", "阿傑", "小美", "阿凱", "胖虎", "小智", "志明"]

ROLE = {  # (基礎, 隨能力增加)
    "PG": dict(fga=(5, 13), tps=0.42, fta=(1, 5.5), reb=(2, 4), ast=(2.5, 7.5), st=(0.5, 1.1),
               blk=(0.1, 0.3), to=(1.0, 2.6), fg=0.435, ft=0.82, tp=0.355),
    "SG": dict(fga=(5, 12), tps=0.46, fta=(1, 4.5), reb=(2.5, 3), ast=(1.2, 3.5), st=(0.5, 0.9),
               blk=(0.15, 0.35), to=(0.8, 1.8), fg=0.445, ft=0.81, tp=0.365),
    "SF": dict(fga=(5, 11), tps=0.40, fta=(1, 4.5), reb=(3.5, 4), ast=(1, 3), st=(0.6, 0.8),
               blk=(0.3, 0.5), to=(0.8, 1.7), fg=0.46, ft=0.78, tp=0.355),
    "PF": dict(fga=(5, 10), tps=0.28, fta=(1.2, 4.5), reb=(5, 5), ast=(1, 2.5), st=(0.5, 0.6),
               blk=(0.5, 0.9), to=(0.9, 1.6), fg=0.49, ft=0.74, tp=0.345),
    "C": dict(fga=(4.5, 9.5), tps=0.10, fta=(1.5, 4.5), reb=(6, 7), ast=(1, 2.5), st=(0.4, 0.6),
              blk=(0.8, 1.6), to=(1.0, 1.8), fg=0.555, ft=0.67, tp=0.33),
}
TEAM_ROLES = [("PG",), ("SG",), ("SF",), ("PF",), ("C",), ("PG", "SG"), ("SF", "PF"), ("PF", "C")]
SLOTS = ["PG", "SG", "G", "SF", "PF", "F", "C", "C", "Util", "Util"]


def _elig(roles) -> list[str]:
    out = list(roles)
    if {"PG", "SG"} & set(roles):
        out.append("G")
    if {"SF", "PF"} & set(roles):
        out.append("F")
    out.append("Util")
    return out


def _seed(*parts) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


class DemoSource:
    demo = True

    def __init__(self):
        self.rng = random.Random(20261212)
        self.diag: dict[str, str] = {"來源": "示範資料（虛構球員與聯盟）"}
        real = today_et()
        y = real.year if real.month >= 8 else real.year - 1
        start = date(y, 10, 20)
        while start.weekday() != 1:
            start += timedelta(days=1)
        self.season_start, self.season_end = start, date(y + 1, 4, 12)
        if not (start + timedelta(days=21) <= real <= self.season_end - timedelta(days=3)):
            real = date(y, 12, 11)
        self._today = real
        self._now = datetime.combine(real, time(18, 40), ET).astimezone(timezone.utc)
        self.season = str(y)
        self._build_weeks()
        self._build_schedule()
        self._build_players()
        self._build_rosters()
        self._build_weeks_results()
        self._build_transactions()

    # ---------- 建立 ----------
    def _build_weeks(self):
        weeks, w, s = {}, 1, self.season_start
        e = s + timedelta(days=(6 - s.weekday()))
        while s <= self.season_end:
            weeks[w] = (s, min(e, self.season_end))
            w += 1
            s = e + timedelta(days=1)
            e = s + timedelta(days=6)
        self.weeks = weeks
        self.end_week = max(weeks)
        self.playoff_start = self.end_week - 2
        self.current_week = next(k for k, (a, b) in weeks.items() if a <= self._today <= b)

    def _build_schedule(self):
        rng = self.rng
        y = self.season_start.year
        thanks = date(y, 11, 22)
        while thanks.weekday() != 3:
            thanks += timedelta(days=1)
        off = {thanks, date(y, 12, 24)} | {date(y + 1, 2, d) for d in range(13, 19)}
        days = [self.season_start + timedelta(days=i) for i in range((self.season_end - self.season_start).days + 1)]
        days = [d for d in days if d not in off]
        need = 82 * 30 // 2
        played = {t: [] for t in NBA_TEAMS}
        games = []
        for i, d in enumerate(days):
            left_days = len(days) - i
            n = round((need - len(games)) / left_days + rng.uniform(-3, 3))
            n = max(2, min(14, n))
            elig = [t for t in NBA_TEAMS
                    if not (played[t][-2:] == [d - timedelta(days=2), d - timedelta(days=1)])]
            elig.sort(key=lambda t: len(played[t]) + rng.random() * 2.5)
            pick = elig[:2 * n]
            rng.shuffle(pick)
            for a, b in zip(pick[::2], pick[1::2]):
                late = rng.random() < 0.3
                st = datetime.combine(d, time(22, 0) if late else time(19, 30), ET).astimezone(timezone.utc)
                status = "post" if d < self._today else "pre"
                games.append(Game(d, a, b, st, status))
                played[a].append(d)
                played[b].append(d)
        self.sched = Schedule(games, "示範賽程")

    def _gen_rates(self, roles, q, rng):
        ps = [ROLE[r] for r in roles]

        def mix(k):
            vals = [p[k] for p in ps]
            if isinstance(vals[0], tuple):
                b = sum(v[0] for v in vals) / len(vals)
                s = sum(v[1] for v in vals) / len(vals)
                return (b + s * q) * rng.uniform(0.85, 1.15)
            return sum(vals) / len(vals)

        fga = mix("fga")
        tpa = fga * mix("tps") * rng.uniform(0.6, 1.4)
        fta = mix("fta")
        true = {"FGA": fga, "3PA": tpa, "FTA": fta, "REB": mix("reb"), "AST": mix("ast"),
                "ST": mix("st"), "BLK": mix("blk"), "TO": mix("to"),
                "fg": mix("fg") + rng.gauss(0, 0.022), "ft": min(0.93, mix("ft") + rng.gauss(0, 0.05)),
                "tp": mix("tp") + rng.gauss(0, 0.025)}
        return true

    @staticmethod
    def _line(t, fg, ft, tp, vol=1.0, other=1.0):
        fga, fta, tpa = t["FGA"] * vol, t["FTA"] * vol, t["3PA"] * vol
        fgm, ftm = fga * fg, fta * ft
        tpm = min(tpa * tp, fgm * 0.9)
        r = {"FGA": fga, "FGM": fgm, "FTA": fta, "FTM": ftm, "3PA": tpa, "3PM": tpm,
             "PTS": 2 * fgm + tpm + ftm}
        for b in ("REB", "AST", "ST", "BLK", "TO"):
            r[b] = t[b] * (other if b != "TO" else (other + vol) / 2)
        return r

    def _build_players(self):
        rng = self.rng
        names = set()
        self._pl: dict[str, Player] = {}
        self.true: dict[str, dict] = {}
        self.season_rates: dict[str, dict] = {}
        self.recent_rates: dict[str, dict] = {}
        self.last_totals: dict[str, dict] = {}
        self._inj: dict[str, Injury] = {}
        tiers = [0.95, 0.75, 0.62, 0.52, 0.42, 0.33, 0.26, 0.2]
        pid = 1000
        played_so_far = {t: self.sched.count(t, self.season_start, self._today - timedelta(days=1)) for t in NBA_TEAMS}
        recent_games = {t: self.sched.count(t, self._today - timedelta(days=30), self._today - timedelta(days=1)) for t in NBA_TEAMS}
        for team in NBA_TEAMS:
            tf = rng.uniform(0.9, 1.1)
            qs = [min(1.05, max(0.1, q * tf * rng.uniform(0.82, 1.18))) for q in tiers]
            rng.shuffle(qs)
            for roles, q in zip(TEAM_ROLES, qs):
                while True:
                    nm = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                    if nm not in names:
                        names.add(nm)
                        break
                pid += 1
                key = f"demo.p.{pid}"
                self._pl[key] = Player(key, nm, team, _elig(roles), ",".join(roles))
                t = self._gen_rates(roles, q, rng)
                self.true[key] = t
                kind = rng.random()
                vol = 1.0 + rng.gauss(0, 0.05)
                if kind < 0.10:
                    vol = rng.uniform(1.22, 1.4)
                elif kind < 0.18:
                    vol = rng.uniform(0.7, 0.82)
                luck = rng.gauss(0, 0.016)
                ftl = rng.gauss(0, 0.03)
                if q >= 0.33 and rng.random() < 0.11:
                    luck = rng.uniform(0.055, 0.085) * rng.choice([1, -1])
                fg_r, ft_r, tp_r = t["fg"] + luck, min(0.97, t["ft"] + ftl), t["tp"] + luck * 0.8
                rec = self._line(t, fg_r, ft_r, tp_r, vol, (vol + 1) / 2)
                sea = self._line(t, t["fg"] + luck * 0.3 + rng.gauss(0, 0.006), t["ft"] + ftl * 0.3,
                                 t["tp"] + luck * 0.25, 1 + (vol - 1) * 0.3, 1 + (vol - 1) * 0.15)
                gp = max(1, round(played_so_far[team] * rng.uniform(0.82, 1.0)))
                rgp = max(0, min(gp, round(recent_games[team] * rng.uniform(0.8, 1.0))))
                sea["GP"], rec["GP"] = gp, rgp
                self.season_rates[key] = sea
                self.recent_rates[key] = rec
                g_last = rng.randint(55, 78)
                self.last_totals[key] = {"FGA": t["FGA"] * g_last, "FGM": t["FGA"] * g_last * (t["fg"] + rng.gauss(0, 0.006)),
                                         "FTA": t["FTA"] * g_last, "FTM": t["FTA"] * g_last * t["ft"],
                                         "GP": g_last}
        self.cats = default_categories()
        self.values, _ = zscores(self.season_rates, self.cats, 130)

        # 傷兵
        keys = sorted(self._pl, key=lambda k: -self.values[k])
        top = keys[:170]
        rng.shuffle(top)
        plans = [("O", "Out", (3, 12))] * 5 + [("INJ", "Out", (35, 60))] * 2 + [("GTD", "Day-To-Day", (1, 2))] * 4 + [("DTD", "Day-To-Day", (1, 3))] * 2
        details = ["Left Ankle Sprain", "Right Knee Soreness", "Hamstring Strain", "Back Spasms",
                   "Right Calf Strain", "Illness", "Left Wrist Sprain", "Hip Contusion"]
        for k, (ys, es, (lo, hi)) in zip(top, plans):
            p = self._pl[k]
            p.status = ys
            det = rng.choice(details)
            p.injury_note = det.split()[-2] if len(det.split()) > 1 else det
            ret = self._today + timedelta(days=rng.randint(lo, hi))
            comment = (f"{p.name} is expected to miss about {max(1, (ret - self._today).days // 7)} weeks."
                       if es == "Out" and (ret - self._today).days >= 7 else
                       f"{p.name} is listed as {es.lower()} for the next game.")
            self._inj[norm_name(p.name)] = Injury(es, ret, "ESPN 預估", det, comment,
                                                      self._now - timedelta(hours=rng.randint(1, 40)))
            if ys == "INJ":
                self.recent_rates[k]["GP"] = 0

    def _build_rosters(self):
        rng = self.rng
        order = sorted(self._pl, key=lambda k: -(self.values[k] + rng.gauss(0, 0.9)))
        self._teams = [TeamInfo(f"demo.l.1.t.{i + 1}", TEAM_NAMES[i], MANAGERS[i], i == 0,
                               moves=rng.randint(5, 40), adds_this_week=rng.randint(0, 3)) for i in range(10)]
        self._teams[0].adds_this_week = 1
        roster = {t.key: [] for t in self._teams}
        pool = list(order)
        for rnd in range(13):
            seq = self._teams if rnd % 2 == 0 else list(reversed(self._teams))
            for t in seq:
                roster[t.key].append(pool.pop(0))
        il = {t.key: [] for t in self._teams}
        for t in self._teams:
            for k in list(roster[t.key]):
                if self._pl[k].status == "INJ" and len(il[t.key]) < 2:
                    roster[t.key].remove(k)
                    il[t.key].append(k)
                    roster[t.key].append(pool.pop(0))
        self.fa_pool = pool
        # 示範：我的隊伍有一位出賽成疑、自由球員有一位快回來
        mine = sorted(roster[self._teams[0].key], key=lambda k: -self.values[k])
        for k in mine[2:]:
            p = self._pl[k]
            if not p.status:
                p.status, p.injury_note = "GTD", "Ankle"
                self._inj[norm_name(p.name)] = Injury("Day-To-Day", self._today + timedelta(days=1), "ESPN 預估",
                                                      "Left Ankle Sprain", f"{p.name} is questionable for the next game.",
                                                      self._now - timedelta(hours=6))
                break
        for k in sorted(pool, key=lambda k: -self.values[k])[:8]:
            p = self._pl[k]
            if not p.status:
                p.status, p.injury_note = "O", "Knee"
                self._inj[norm_name(p.name)] = Injury("Out", self._today + timedelta(days=4), "ESPN 預估",
                                                      "Right Knee Soreness",
                                                      f"{p.name} is expected to return early next week.",
                                                      self._now - timedelta(hours=20))
                break
        self.roster_keys = roster
        self.il_keys = il
        self.owner = {k: tk for tk, ks in roster.items() for k in ks} | {k: tk for tk, ks in il.items() for k in ks}
        n = len(self._pl)
        rank = {k: i for i, k in enumerate(sorted(self._pl, key=lambda k: -self.values[k]))}
        drng = random.Random(4242)
        for k, p in self._pl.items():
            r = rank[k] / n
            p.percent_owned = round(max(1, (100 - r * 120) if k in self.owner else (45 - r * 50)), 0)
            p.owned_delta = round(drng.gauss(0, 1.5), 0)
        hot = sorted(self.fa_pool, key=lambda k: -self.values[k])[3:30]
        for k in drng.sample(hot, 5):  # 示範：幾位自由球員持有率暴漲
            self._pl[k].owned_delta = float(drng.randint(6, 19))

    def _lineup(self, team_key: str, d: date) -> dict[str, str]:
        cands = []
        for k in self.roster_keys[team_key]:
            p = self._pl[k]
            if self.sched.game_on(p.team, d) and not self._out_on(k, d):
                cands.append((k, self.values[k], p.positions))
        return assign_day(cands, SLOTS)

    def _out_on(self, k: str, d: date) -> bool:
        p = self._pl[k]
        inj = self._inj.get(norm_name(p.name))
        if not inj or "out" not in inj.status.lower():
            return False
        start = inj.updated.astimezone(ET).date() - timedelta(days=4) if inj.updated else self._today
        return start <= d < (inj.return_date or d + timedelta(days=1))

    def _sim_line(self, k: str, rng: random.Random) -> dict:
        r = self.season_rates[k]
        rec = self.recent_rates[k]
        base = {b: 0.6 * r[b] + 0.4 * rec[b] for b in ("FGA", "FTA", "3PA", "REB", "AST", "ST", "BLK", "TO")}
        fg = (0.6 * r["FGM"] + 0.4 * rec["FGM"]) / max(base["FGA"], 0.1)
        ft = (0.6 * r["FTM"] + 0.4 * rec["FTM"]) / max(base["FTA"], 0.1)
        tp = (0.6 * r["3PM"] + 0.4 * rec["3PM"]) / max(base["3PA"], 0.1)

        def cnt(mu, disp=1.3):
            return max(0, round(rng.gauss(mu, (disp * max(mu, 0.05)) ** 0.5)))

        fga = cnt(base["FGA"], 2.0)
        fgm = sum(rng.random() < fg for _ in range(fga))
        tpa = min(fga, cnt(base["3PA"], 1.5))
        tpm = min(fgm, sum(rng.random() < tp for _ in range(tpa)))
        fta = cnt(base["FTA"], 2.0)
        ftm = sum(rng.random() < ft for _ in range(fta))
        line = {"FGA": fga, "FGM": fgm, "3PA": tpa, "3PM": tpm, "FTA": fta, "FTM": ftm,
                "PTS": 2 * fgm + tpm + ftm}
        for b in ("REB", "AST", "ST", "BLK", "TO"):
            line[b] = cnt(base[b], 1.3)
        return line

    def _build_weeks_results(self):
        keys = [t.key for t in self._teams]
        rounds, arr = [], keys[:]
        for _ in range(len(arr) - 1):
            rounds.append([(arr[i], arr[-1 - i]) for i in range(len(arr) // 2)])
            arr = [arr[0]] + [arr[-1]] + arr[1:-1]
        self.pairings = {w: rounds[(w - 1) % len(rounds)] for w in range(1, self.playoff_start)}
        self.ptot: dict[tuple[int, str], dict] = {}
        self.week_totals: dict[tuple[int, str], dict] = {}
        self.day_totals: dict[tuple[str, date], dict] = {}
        for w in range(1, self.current_week + 1):
            s, e = self.weeks[w]
            for tk in keys:
                tot: dict = {}
                rng = random.Random(_seed("wk", w, tk))
                d = s
                while d <= min(e, self._today - timedelta(days=1)):
                    day: dict = {}
                    for k in self._lineup(tk, d):
                        line = self._sim_line(k, rng)
                        pt = self.ptot.setdefault((w, k), {"GP": 0})
                        pt["GP"] += 1
                        for b, v in line.items():
                            tot[b] = tot.get(b, 0) + v
                            pt[b] = pt.get(b, 0) + v
                            day[b] = day.get(b, 0) + v
                    self.day_totals[(tk, d)] = day
                    d += timedelta(days=1)
                self.week_totals[(w, tk)] = tot

    def _build_transactions(self):
        rng = random.Random(77)
        tx = []
        teams = [t.key for t in self._teams]
        fa_mid = sorted(self.fa_pool, key=lambda k: -self.values[k])
        added_cands = {tk: sorted(self.roster_keys[tk], key=lambda k: self.values[k])[:4] for tk in teams}
        used = set()
        n = 0

        def mk(ts, moves, typ="add/drop"):
            nonlocal n
            n += 1
            tx.append(Transaction(f"demo.tr.{n}", typ, ts, "successful", moves))

        # 一般換人
        for i in range(24):
            tk = rng.choice(teams)
            adds = [k for k in added_cands[tk] if k not in used]
            drops = [k for k in fa_mid[12:80] if k not in used]
            if not adds or not drops:
                continue
            a, dk = adds[0], rng.choice(drops)
            used |= {a, dk}
            ts = self._now - timedelta(hours=rng.uniform(50, 24 * 20))
            pa, pd = self._pl[a], self._pl[dk]
            mk(ts, [Move(a, pa.name, "add", pa.team, "", tk, "freeagents", "team"),
                    Move(dk, pd.name, "drop", pd.team, tk, "", "team", "waivers")])
        # 值得注意：最近 48 小時被丟的好球員
        self.waiver = {}
        notable = [k for k in fa_mid[:10] if k not in used][:3]
        for j, dk in enumerate(notable):
            tk = teams[2 + j * 2]
            adds = [k for k in added_cands[tk] if k not in used]
            hours = [5, 20, 40][j]
            ts = self._now - timedelta(hours=hours)
            pd = self._pl[dk]
            moves = [Move(dk, pd.name, "drop", pd.team, tk, "", "team", "waivers")]
            if adds:
                a = adds[0]
                used.add(a)
                moves.insert(0, Move(a, self._pl[a].name, "add", self._pl[a].team, "", tk, "freeagents", "team"))
            used.add(dk)
            mk(ts, moves, "add/drop" if len(moves) > 1 else "drop")
            self.waiver[dk] = (ts.astimezone(ET).date() + timedelta(days=2))
        # 被丟後馬上被別隊撿走
        tk_drop, tk_add = teams[5], teams[8]
        cand = [k for k in sorted(self.roster_keys[tk_add], key=lambda k: -self.values[k])[5:9] if k not in used]
        if cand:
            k = cand[0]
            used.add(k)
            p = self._pl[k]
            mk(self._now - timedelta(hours=70), [Move(k, p.name, "drop", p.team, tk_drop, "", "team", "waivers")], "drop")
            mk(self._now - timedelta(hours=18), [Move(k, p.name, "add", p.team, "", tk_add, "waivers", "team")], "add")
        tx.sort(key=lambda t: t.timestamp, reverse=True)
        self.tx = tx

    # ---------- Source 介面 ----------
    def now(self) -> datetime:
        return self._now

    def today(self) -> date:
        return self._today

    def list_leagues(self):
        return [{"key": "demo.l.1", "name": "包子示範聯盟", "season": self.season, "game_code": "nba"}]

    def league(self) -> League:
        return League(key="demo.l.1", name="包子示範聯盟", season=self.season, num_teams=10,
                      current_week=self.current_week, start_week=1, end_week=self.end_week,
                      my_team_key=self._teams[0].key, categories=self.cats, slots=list(SLOTS),
                      bench_count=3, il_count=2, max_weekly_adds=4, waiver_days=2,
                      playoff_start_week=self.playoff_start, num_playoff_teams=6,
                      weeks=dict(self.weeks), scoring_type="head")

    def teams(self) -> list[TeamInfo]:
        return list(self._teams)

    def team_roster(self, team_key: str, d: date) -> list[RosterSpot]:
        lineup = self._lineup(team_key, d)
        spots = [RosterSpot(k, lineup.get(k, "BN")) for k in self.roster_keys[team_key]]
        if d >= self._today and team_key == self._teams[0].key:
            # 示範：故意讓一位有比賽的人坐板凳、一位沒比賽的人佔先發，讓先發檢查有東西看
            from fantasy.core.projection import can_play
            started = sorted([s for s in spots if s.slot != "BN"], key=lambda s: self.values[s.player_key])
            idle = [s for s in spots if s.slot == "BN" and not self.sched.game_on(self._pl[s.player_key].team, d)]
            done = False
            for victim in started:
                for s in idle:
                    if can_play(victim.slot, self._pl[s.player_key].positions):
                        s.slot, victim.slot = victim.slot, "BN"
                        done = True
                        break
                if done:
                    break
        spots += [RosterSpot(k, "IL") for k in self.il_keys[team_key]]
        return spots

    def rosters(self, d: date):
        return {t.key: self.team_roster(t.key, d) for t in self._teams}, dict(self._pl)

    def players(self):
        return dict(self._pl)

    def player_rates(self, keys, kind):
        src = self.season_rates if kind == "season" else self.recent_rates
        self.diag[f"rates:{kind}"] = "示範資料｜每場平均"
        return {k: dict(src[k]) for k in keys if k in src}

    def baseline_pct(self, keys):
        self.diag["baseline"] = "示範資料（上一季）"
        return {k: dict(self.last_totals[k]) for k in keys if k in self.last_totals}

    def period_totals(self, keys, week, dates):
        out = {}
        for k in keys:
            if (week, k) in self.ptot:
                out[k] = dict(self.ptot[(week, k)])
            elif k in self._pl:
                rng = random.Random(_seed("fa", week, k))
                tot = {"GP": 0}
                for d in dates:
                    if d < self._today and self.sched.game_on(self._pl[k].team, d) and not self._out_on(k, d):
                        for b, v in self._sim_line(k, rng).items():
                            tot[b] = tot.get(b, 0) + v
                        tot["GP"] += 1
                out[k] = tot
        return out

    def free_agents(self):
        keys = sorted(self.fa_pool, key=lambda k: -self.values[k])[:75]
        own = {}
        for k in keys:
            if k in self.waiver and self.waiver[k] >= self._today:
                own[k] = Ownership("waivers", "", self.waiver[k])
            else:
                own[k] = Ownership("freeagents")
        return keys, dict(self._pl), own

    def ownership(self, keys):
        out = {}
        for k in keys:
            if k in self.owner:
                out[k] = Ownership("team", self.owner[k])
            elif k in self.waiver and self.waiver[k] >= self._today:
                out[k] = Ownership("waivers", "", self.waiver[k])
            else:
                out[k] = Ownership("freeagents")
        return out

    def players_info(self, keys):
        return {k: self._pl[k] for k in keys if k in self._pl}

    def transactions(self):
        return list(self.tx)

    def scoreboard(self, week: int) -> list[Matchup]:
        if week not in self.pairings:
            return []
        s, e = self.weeks[week]
        status = "postevent" if week < self.current_week else ("midevent" if week == self.current_week else "preevent")
        out = []
        for a, b in self.pairings[week]:
            totals = {a: dict(self.week_totals.get((week, a), {})), b: dict(self.week_totals.get((week, b), {}))}
            m = Matchup(week, (a, b), totals, status, s, e)
            if status == "postevent":
                from fantasy.core.cats import cat_value
                wins = {a: 0, b: 0}
                for c in self.cats:
                    va, vb = cat_value(c, totals[a]), cat_value(c, totals[b])
                    if va is None or vb is None or abs(va - vb) < 1e-12:
                        m.cat_winners[c.stat_id] = "tie"
                    else:
                        w = a if (va > vb) == c.higher_better else b
                        m.cat_winners[c.stat_id] = w
                        wins[w] += 1
                m.points = {k: float(v) for k, v in wins.items()}
            out.append(m)
        return out

    def standings(self):
        rec = {t.key: {"w": 0, "l": 0, "t": 0} for t in self._teams}
        for w in range(1, self.current_week):
            for m in self.scoreboard(w):
                a, b = m.team_keys
                for sid, win in m.cat_winners.items():
                    if win == "tie":
                        rec[a]["t"] += 1
                        rec[b]["t"] += 1
                    else:
                        rec[win]["w"] += 1
                        rec[b if win == a else a]["l"] += 1
        order = sorted(rec, key=lambda k: -(rec[k]["w"] + 0.5 * rec[k]["t"]))
        for i, k in enumerate(order):
            rec[k]["rank"] = i + 1
        return rec

    def team_day_totals(self, team_key: str, d: date) -> dict:
        return dict(self.day_totals.get((team_key, d), {}))

    def draft_status(self) -> str:
        return "postdraft"

    def draft_results(self) -> list[dict]:
        return []

    def draft_analysis(self, keys):
        rng = random.Random(99)
        order = sorted(self._pl, key=lambda k: -(self.true_value(k) + rng.gauss(0, 1.2)))
        rank = {k: i + 1 for i, k in enumerate(order)}
        return {k: {"adp": float(rank[k]) + round(rng.uniform(-0.4, 0.4), 1), "pct": 1.0 if rank[k] < 160 else 0.4}
                for k in keys if k in rank}

    def true_value(self, k: str) -> float:
        return self.values.get(k, -9)

    def draft_pool(self, n: int = 200):
        keys = sorted(self._pl, key=lambda k: -self.values[k])[:n]
        return keys, dict(self._pl)

    def news(self) -> list[dict]:
        out = []
        inj = sorted(self._inj.items(), key=lambda x: x[1].updated or self._now, reverse=True)
        byname = {norm_name(p.name): p for p in self._pl.values()}
        for nm, i in inj[:6]:
            p = byname.get(nm)
            if not p:
                continue
            out.append({"headline": f"{p.name} ({i.detail}) {i.status.lower()}",
                        "description": i.comment, "published": i.updated, "athletes": [p.name],
                        "teams": [p.team], "link": ""})
        movers = sorted(self._pl.values(), key=lambda p: -self.values[p.key])[40:42]
        if len(movers) == 2:
            a, b = movers
            out.insert(1, {"headline": f"{a.name} traded to {b.team} in four-player deal",
                           "description": f"{a.name} is headed to {b.team}, while {b.name} moves the other way.",
                           "published": self._now - timedelta(hours=3), "athletes": [a.name, b.name],
                           "teams": [a.team, b.team], "link": ""})
        starter = sorted(self._pl.values(), key=lambda p: -self.values[p.key])[150]
        out.append({"headline": f"{starter.name} to start with teammates sidelined",
                    "description": f"{starter.name} will enter the starting lineup and should see a bigger role.",
                    "published": self._now - timedelta(hours=9), "athletes": [starter.name],
                    "teams": [starter.team], "link": ""})
        return out

    def schedule(self):
        return self.sched

    def injuries(self):
        return dict(self._inj)
