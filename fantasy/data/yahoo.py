"""Yahoo Fantasy API：讀取並轉成內部格式。Yahoo 的 JSON 很巢狀，解析都寫得比較寬鬆。"""
from __future__ import annotations

import logging
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests

from fantasy.config import SEARCH, TTL
from fantasy.data import cache
from fantasy.core.cats import make_category, stats_to_bases, to_float
from fantasy.core.models import (IL_SLOTS, League, Matchup, Move, Ownership, Player, RosterSpot,
                     TeamInfo, Transaction, norm_team)

BASE = "https://fantasysports.yahooapis.com/fantasy/v2/"
log = logging.getLogger("baozi.yahoo")


class YahooError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(f"{status}: {msg}")
        self.status = status


class YahooRateLimit(YahooError):
    pass


# ---------------- JSON 工具 ----------------
def merge(items) -> dict:
    """Yahoo 把一個物件的欄位拆成一串小 dict（中間還夾空陣列），合併回一個 dict。"""
    out: dict = {}
    if isinstance(items, dict):
        return dict(items)
    for it in items or []:
        if isinstance(it, dict):
            out.update(it)
        elif isinstance(it, list):
            out.update(merge(it))
    return out


def coll(obj, name: str):
    """走訪 Yahoo collection：{"count": n, "0": {name: ...}, "1": ...}"""
    if obj is None:
        return
    if isinstance(obj, list):
        for it in obj:
            if isinstance(it, dict) and name in it:
                yield it[name]
            elif isinstance(it, dict):
                yield from coll(it, name)
        return
    if isinstance(obj, dict):
        for k in sorted((k for k in obj if str(k).isdigit()), key=int):
            v = obj[k]
            if isinstance(v, dict) and name in v:
                yield v[name]


def find(obj, key: str, depth: int = 8):
    """在巢狀結構裡找第一個 key。"""
    if depth < 0:
        return None
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find(v, key, depth - 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find(v, key, depth - 1)
            if r is not None:
                return r
    return None


def split_entity(lst) -> tuple[dict, dict]:
    """[meta_list, {sub}, {sub}] -> (meta, subresources)"""
    if isinstance(lst, dict):
        return lst, {}
    if not isinstance(lst, list) or not lst:
        return {}, {}
    meta = merge(lst[0]) if isinstance(lst[0], list) else (lst[0] if isinstance(lst[0], dict) else {})
    extras: dict = {}
    for part in lst[1:]:
        if isinstance(part, dict):
            extras.update(part)
        elif isinstance(part, list):
            extras.update(merge(part))
    return meta, extras


def _int(v, default=None):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def parse_player(plist) -> tuple[Player, dict]:
    meta, extras = split_entity(plist)
    name = meta.get("name") or {}
    full = name.get("full") if isinstance(name, dict) else str(name)
    ep = meta.get("eligible_positions") or []
    positions = []
    if isinstance(ep, dict):
        ep = [ep]
    for e in ep:
        if isinstance(e, dict) and e.get("position"):
            positions.append(e["position"])
        elif isinstance(e, str):
            positions.append(e)
    po = pod = None
    if "percent_owned" in extras:
        pom = merge(extras["percent_owned"]) if isinstance(extras["percent_owned"], list) else extras["percent_owned"]
        if isinstance(pom, dict):
            po, pod = to_float(pom.get("value")), to_float(pom.get("delta"))
    p = Player(
        key=str(meta.get("player_key", "")),
        name=full or "?",
        team=norm_team(meta.get("editorial_team_abbr")),
        positions=positions,
        display_pos=meta.get("display_position", ""),
        status=str(meta.get("status") or ""),
        injury_note=str(meta.get("injury_note") or ""),
        percent_owned=po,
        undroppable=str(meta.get("is_undroppable", "0")) == "1",
        image=str(meta.get("image_url") or (meta.get("headshot") or {}).get("url") or ""),
        owned_delta=pod,
    )
    return p, extras


def selected_slot(extras: dict) -> str:
    sp = extras.get("selected_position")
    if sp is None:
        return "BN"
    m = merge(sp) if isinstance(sp, list) else sp
    return str(m.get("position") or "BN")


def parse_team_meta(tlist) -> tuple[TeamInfo, dict]:
    meta, extras = split_entity(tlist)
    mgr = ""
    is_mine = str(meta.get("is_owned_by_current_login", "0")) == "1"
    for m in meta.get("managers", []) or []:
        mm = m.get("manager", m) if isinstance(m, dict) else {}
        mgr = mgr or mm.get("nickname", "")
        if str(mm.get("is_current_login", "0")) == "1":
            is_mine = True
    logo = ""
    for lg in meta.get("team_logos", []) or []:
        tl = lg.get("team_logo", lg) if isinstance(lg, dict) else {}
        logo = logo or tl.get("url", "")
    ra = meta.get("roster_adds") or {}
    t = TeamInfo(key=str(meta.get("team_key", "")), name=str(meta.get("name", "?")), manager=mgr,
                 is_mine=is_mine, logo=logo, moves=_int(meta.get("number_of_moves")),
                 adds_this_week=_int(ra.get("value")) if isinstance(ra, dict) else None)
    return t, extras


def parse_matchups(fc) -> list[Matchup]:
    out = []
    sb = find(fc, "scoreboard")
    mus = find(sb, "matchups") if sb is not None else None
    for m in coll(mus, "matchup"):
        teams = find(m, "teams")
        keys, totals, pts = [], {}, {}
        for t in coll(teams, "team"):
            info, extras = parse_team_meta(t)
            keys.append(info.key)
            ts = extras.get("team_stats") or {}
            totals[info.key] = stats_to_bases(ts.get("stats", []))
            tp = extras.get("team_points") or {}
            v = to_float(tp.get("total"))
            if v is not None:
                pts[info.key] = v
        if len(keys) != 2:
            continue
        winners = {}
        for sw in m.get("stat_winners", []) or []:
            w = sw.get("stat_winner", sw)
            sid = _int(w.get("stat_id"))
            if sid is None:
                continue
            if str(w.get("is_tied", "0")) == "1":
                winners[sid] = "tie"
            elif w.get("winner_team_key"):
                winners[sid] = w["winner_team_key"]

        def _d(s):
            try:
                return date.fromisoformat(str(s)[:10])
            except (TypeError, ValueError):
                return None

        out.append(Matchup(week=_int(m.get("week"), 0), team_keys=(keys[0], keys[1]), totals=totals,
                           status=str(m.get("status", "")), start=_d(m.get("week_start")),
                           end=_d(m.get("week_end")),
                           is_playoffs=str(m.get("is_playoffs", "0")) == "1",
                           is_consolation=str(m.get("is_consolation", "0")) == "1",
                           cat_winners=winners, points=pts))
    return out


def _median_pts(raw: dict) -> float:
    vals = [v.get("PTS") for v in raw.values() if v.get("PTS")]
    if not vals:
        vals = [v.get("FGA") for v in raw.values() if v.get("FGA")]
        return (statistics.median(vals) * 0.8) if vals else 0.0
    return statistics.median(vals)


class YahooClient:
    def __init__(self, token_manager, on_token=None, prefix: str = ""):
        self.tm = token_manager
        self.prefix = prefix
        self.on_token = on_token
        self.calls = 0
        self.last_error = ""

    def get(self, path: str, ttl: float = 300):
        key = f"y:{self.prefix}:{path}"

        def _fetch():
            return self._request(path)

        return cache.get_or_fetch(key, ttl, _fetch, stale_ok=True)

    def _request(self, path: str, retry: int = 2):
        url = BASE + path + ("&" if "?" in path else "?") + "format=json"
        status = 0
        for attempt in range(retry + 1):
            tok = self.tm.access_token(force=attempt > 0 and status == 401)
            if self.on_token:
                self.on_token(self.tm.token)
            self.calls += 1
            t0 = time.time()
            r = requests.get(url, headers={"Authorization": f"Bearer {tok}"}, timeout=25)
            status = r.status_code
            log.debug("GET %s -> %s (%.2fs)", path, status, time.time() - t0)
            if status == 200:
                try:
                    return r.json().get("fantasy_content", {})
                except ValueError as e:
                    raise YahooError(200, f"不是 JSON：{r.text[:120]}") from e
            if status == 401 and attempt < retry:
                continue
            if status == 999 or "Request denied" in r.text[:200]:
                if attempt < retry:
                    time.sleep(2 + attempt * 3)
                    continue
                raise YahooRateLimit(999, "短時間讀太多次，Yahoo 暫時限制")
            if status >= 500 and attempt < retry:
                time.sleep(1.5)
                continue
            msg = r.text[:300]
            try:
                msg = r.json().get("error", {}).get("description", msg)
            except ValueError:
                pass
            self.last_error = f"{status} {path}: {msg}"
            log.warning("Yahoo %s", self.last_error)
            raise YahooError(status, msg)
        raise YahooError(-1, "重試失敗")


class YahooSource:
    """真的 Yahoo 聯盟。"""

    demo = False

    def __init__(self, client: YahooClient, league_key: str, external):
        self.c = client
        self.lk = league_key
        self.game_key = league_key.split(".l.")[0]
        self.ext = external  # 提供 schedule() / injuries()
        self.diag: dict[str, str] = {}
        self._players: dict[str, Player] = {}

    # ---- 基本 ----
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def today(self) -> date:
        from fantasy.data.nba import today_et
        return today_et()

    def list_leagues(self) -> list[dict]:
        fc = self.c.get("users;use_login=1/games;game_keys=nba/leagues", ttl=TTL.leagues)
        out = []
        for lg in self._iter_leagues(fc):
            m = merge(lg) if isinstance(lg, list) else lg
            out.append({"key": m.get("league_key"), "name": m.get("name"),
                        "season": m.get("season"), "game_code": "nba"})
        return out

    @staticmethod
    def _iter_leagues(fc):
        leagues = find(fc, "leagues")
        yield from coll(leagues, "league")

    def league(self) -> League:
        fc = self.c.get(f"league/{self.lk}/settings", ttl=TTL.settings)
        lg = fc.get("league") or []
        meta = merge(lg[0]) if lg and isinstance(lg[0], (list, dict)) else {}
        settings = find(lg, "settings")
        st = merge(settings) if isinstance(settings, list) else (settings or {})
        cats = []
        for s in (st.get("stat_categories") or {}).get("stats", []):
            stt = s.get("stat", s)
            if str(stt.get("is_only_display_stat", "0")) == "1":
                continue
            if str(stt.get("enabled", "1")) != "1":
                continue
            if stt.get("position_type") not in (None, "P", ""):
                continue
            c = make_category(int(stt["stat_id"]), stt.get("display_name"), stt.get("sort_order"))
            if c:
                cats.append(c)
        slots, bench, il = [], 0, 0
        for rp in st.get("roster_positions", []) or []:
            r = rp.get("roster_position", rp)
            pos, n = r.get("position"), _int(r.get("count"), 0)
            if pos == "BN":
                bench += n
            elif pos in IL_SLOTS:
                il += n
            else:
                slots += [pos] * n
        teams = self.teams()
        mine = next((t.key for t in teams if t.is_mine), teams[0].key if teams else "")
        weeks = self._weeks()
        self.diag["league"] = f"{meta.get('name')}｜{len(cats)} 類別｜先發 {len(slots)} 格"
        return League(
            key=self.lk, name=str(meta.get("name", "")), season=str(meta.get("season", "")),
            num_teams=_int(meta.get("num_teams"), len(teams)), current_week=_int(meta.get("current_week"), 1),
            start_week=_int(meta.get("start_week"), 1), end_week=_int(meta.get("end_week"), 1),
            my_team_key=mine, categories=cats, slots=slots, bench_count=bench, il_count=il,
            max_weekly_adds=_int(st.get("max_weekly_adds")) or None,
            waiver_days=_int(st.get("waiver_time"), 2),
            playoff_start_week=_int(st.get("playoff_start_week")) if str(st.get("uses_playoff", "1")) == "1" else None,
            num_playoff_teams=_int(st.get("num_playoff_teams")),
            weeks=weeks, scoring_type=str(meta.get("scoring_type", "head")),
        )

    def _weeks(self) -> dict[int, tuple[date, date]]:
        try:
            fc = self.c.get(f"game/{self.game_key}/game_weeks", ttl=TTL.game_weeks)
        except YahooError as e:
            self.diag["game_weeks"] = f"讀取失敗：{e}"
            return {}
        out = {}
        for gw in coll(find(fc, "game_weeks"), "game_week"):
            try:
                out[int(gw["week"])] = (date.fromisoformat(gw["start"]), date.fromisoformat(gw["end"]))
            except (KeyError, ValueError, TypeError):
                continue
        return out

    def teams(self) -> list[TeamInfo]:
        fc = self.c.get(f"league/{self.lk}/teams", ttl=TTL.roster_today)
        return [parse_team_meta(t)[0] for t in coll(find(fc, "teams"), "team")]

    def _parse_roster_players(self, roster) -> list[RosterSpot]:
        spots = []
        for pl in coll(find(roster, "players"), "player"):
            p, extras = parse_player(pl)
            if not p.key:
                continue
            self._players[p.key] = p
            spots.append(RosterSpot(p.key, selected_slot(extras)))
        return spots

    def rosters(self, d: date) -> tuple[dict[str, list[RosterSpot]], dict[str, Player]]:
        out: dict[str, list[RosterSpot]] = {}
        ttl = TTL.roster_today if d >= self.today() else TTL.roster_past
        try:
            fc = self.c.get(f"league/{self.lk}/teams/roster;date={d.isoformat()}", ttl=ttl)
            for t in coll(find(fc, "teams"), "team"):
                info, extras = parse_team_meta(t)
                out[info.key] = self._parse_roster_players(extras.get("roster"))
            if not out or not any(out.values()):
                raise YahooError(0, "聯盟陣容是空的")
        except YahooError as e:
            self.diag["rosters"] = f"整批讀取失敗，改逐隊讀：{e}"
            out = {t.key: self.team_roster(t.key, d) for t in self.teams()}
        return out, dict(self._players)

    def team_roster(self, team_key: str, d: date) -> list[RosterSpot]:
        ttl = TTL.roster_today if d >= self.today() else TTL.roster_past
        fc = self.c.get(f"team/{team_key}/roster;date={d.isoformat()}", ttl=ttl)
        return self._parse_roster_players(find(fc, "roster"))

    def players(self) -> dict[str, Player]:
        return dict(self._players)

    # ---- 球員數據 ----
    def _stats_raw(self, keys: list[str], stat_param: str, ttl: float = TTL.player_stats) -> dict[str, dict]:
        """每 25 人一批，最多同時送 SEARCH.yahoo_workers 批。"""
        chunks = [",".join(keys[i:i + 25]) for i in range(0, len(keys), 25)]

        def fetch(chunk):
            return self.c.get(f"league/{self.lk}/players;player_keys={chunk}/stats;{stat_param}", ttl=ttl)

        if len(chunks) > 1:
            with ThreadPoolExecutor(max_workers=SEARCH.yahoo_workers) as ex:
                results = list(ex.map(fetch, chunks))
        else:
            results = [fetch(c) for c in chunks]
        out: dict[str, dict] = {}
        for fc in results:
            for pl in coll(find(fc, "players"), "player"):
                p, extras = parse_player(pl)
                if p.key:
                    self._players.setdefault(p.key, p)
                    ps = extras.get("player_stats") or {}
                    out[p.key] = stats_to_bases(find(ps, "stats") or [])
        return out

    def _per_game(self, raw: dict[str, dict], kind: str) -> dict[str, dict]:
        sched = self.ext.schedule()
        today = self.today()
        if kind == "recent":
            start = today - timedelta(days=30)
        else:
            start = sched.first_date() or today - timedelta(days=60)
        out = {}
        for k, v in raw.items():
            gp = v.get("GP")
            est = False
            if not gp:
                team = self._players.get(k).team if k in self._players else ""
                gp = sched.count(team, start, today - timedelta(days=1)) if team else 0
                est = True
            if not gp:
                continue
            row = {b: (val / gp if isinstance(val, (int, float)) else val)
                   for b, val in v.items() if b not in ("GP", "_raw")}
            row["GP"] = gp
            row["_gp_est"] = est
            out[k] = row
        return out

    def player_rates(self, keys: list[str], kind: str) -> dict[str, dict]:
        keys = [k for k in dict.fromkeys(keys) if k]
        if not keys:
            return {}
        attempts = {
            "season": ["type=average_season", "type=season"],
            "recent": ["type=average_lastmonth", "type=lastmonth"],
        }[kind]
        errs = []
        for param in attempts:
            try:
                raw = self._stats_raw(keys, param)
            except YahooError as e:
                errs.append(f"{param}: {e}")
                continue
            raw = {k: v for k, v in raw.items() if any(b for b in v if b != "_raw")}
            if not raw:
                errs.append(f"{param}: 沒有數據")
                continue
            if _median_pts(raw) > 40:
                rates = self._per_game(raw, kind)
                how = "總和 ÷ 場次" + ("（場次用賽程估）" if any(r.get("_gp_est") for r in rates.values()) else "")
            else:
                rates = raw
                how = "每場平均"
            self.diag[f"rates:{kind}"] = f"{param}｜{how}｜{len(rates)} 人"
            return rates
        self.diag[f"rates:{kind}"] = "讀不到：" + "；".join(errs)
        return {}

    def baseline_pct(self, keys: list[str]) -> dict[str, dict]:
        """上一季命中數 / 出手數（只拿來算命中率基準，拿不到就算了）。"""
        try:
            prev = int(str(self.league_season())) - 1
            raw = self._stats_raw(keys, f"type=season;season={prev}", ttl=TTL.baseline)
            self.diag["baseline"] = f"上一季（{prev}）數據 {len(raw)} 人"
            return raw
        except (YahooError, ValueError) as e:
            self.diag["baseline"] = f"上一季數據讀不到：{e}"
            return {}

    def league_season(self) -> str:
        fc = self.c.get(f"league/{self.lk}/settings", ttl=TTL.settings)
        return str(merge((fc.get("league") or [{}])[0]).get("season", ""))

    def period_totals(self, keys: list[str], week: int, dates: list[date]) -> dict[str, dict]:
        keys = [k for k in dict.fromkeys(keys) if k]
        if not keys:
            return {}
        try:
            raw = self._stats_raw(keys, f"type=week;week={week}", ttl=TTL.scoreboard_past)
            if raw and any(len(v) > 1 for v in raw.values()):
                self.diag["period"] = f"type=week 成功（第 {week} 週）"
                return raw
        except YahooError as e:
            self.diag["period"] = f"type=week 失敗，改逐日加總：{e}"
        tot: dict[str, dict] = {}
        for d in dates:
            if d >= self.today():
                break
            try:
                day = self._stats_raw(keys, f"type=date;date={d.isoformat()}", ttl=TTL.scoreboard_past)
            except YahooError:
                continue
            for k, v in day.items():
                t = tot.setdefault(k, {})
                for b, val in v.items():
                    if isinstance(val, (int, float)):
                        t[b] = t.get(b, 0) + val
        return tot

    # ---- 自由球員 / 異動 ----
    def free_agents(self) -> tuple[list[str], dict[str, Player], dict[str, Ownership]]:
        keys: list[str] = []
        own: dict[str, Ownership] = {}
        queries = [("FA", "sort=AR;count=25"), ("FA", "sort=AR;sort_type=lastmonth;count=25"),
                   ("FA", "sort=AR;start=25;count=25"), ("W", "sort=AR;count=15")]
        for status, q in queries:
            try:  # 順便拿持有率和變化；不支援就退回只拿名單
                fc = self.c.get(f"league/{self.lk}/players;status={status};{q}/percent_owned", ttl=TTL.free_agents)
            except YahooError:
                try:
                    fc = self.c.get(f"league/{self.lk}/players;status={status};{q}", ttl=TTL.free_agents)
                except YahooError as e:
                    self.diag[f"fa:{status}:{q}"] = str(e)
                    continue
            for pl in coll(find(fc, "players"), "player"):
                p, _ = parse_player(pl)
                if p.key and p.key not in own:
                    self._players[p.key] = p
                    keys.append(p.key)
                    own[p.key] = Ownership("waivers" if status == "W" else "freeagents")
        wkeys = [k for k, o in own.items() if o.type == "waivers"]
        if wkeys:
            try:
                own.update({k: v for k, v in self.ownership(wkeys).items() if v.type == "waivers"})
            except YahooError:
                pass
        self.diag["fa"] = f"自由球員 {sum(o.type == 'freeagents' for o in own.values())} 人、waiver {len(wkeys)} 人"
        return keys, dict(self._players), own

    def ownership(self, keys: list[str]) -> dict[str, Ownership]:
        out = {}
        for i in range(0, len(keys), 25):
            chunk = ",".join(keys[i:i + 25])
            fc = self.c.get(f"league/{self.lk}/players;player_keys={chunk}/ownership", ttl=TTL.ownership)
            for pl in coll(find(fc, "players"), "player"):
                p, extras = parse_player(pl)
                self._players[p.key] = p
                o = extras.get("ownership") or {}
                wd = None
                if o.get("waiver_date"):
                    try:
                        wd = date.fromisoformat(str(o["waiver_date"])[:10])
                    except ValueError:
                        wd = None
                out[p.key] = Ownership(str(o.get("ownership_type", "freeagents")),
                                       str(o.get("owner_team_key", "")), wd)
        return out

    def players_info(self, keys: list[str]) -> dict[str, Player]:
        out = {}
        for i in range(0, len(keys), 25):
            chunk = ",".join(keys[i:i + 25])
            try:
                fc = self.c.get(f"league/{self.lk}/players;player_keys={chunk}/percent_owned", ttl=TTL.percent_owned)
            except YahooError:
                fc = self.c.get(f"league/{self.lk}/players;player_keys={chunk}", ttl=TTL.percent_owned)
            for pl in coll(find(fc, "players"), "player"):
                p, _ = parse_player(pl)
                if p.key:
                    self._players[p.key] = p
                    out[p.key] = p
        return out

    def transactions(self) -> list[Transaction]:
        try:
            fc = self.c.get(f"league/{self.lk}/transactions;count=80", ttl=TTL.transactions)
        except YahooError:
            fc = self.c.get(f"league/{self.lk}/transactions", ttl=TTL.transactions)
        out = []
        for tr in coll(find(fc, "transactions"), "transaction"):
            meta, extras = split_entity(tr)
            ts = datetime.fromtimestamp(int(meta.get("timestamp", 0) or 0), tz=timezone.utc)
            moves = []
            for pl in coll(extras.get("players") or find(tr, "players"), "player"):
                p, pex = parse_player(pl)
                self._players.setdefault(p.key, p)
                tds = pex.get("transaction_data") or []
                if isinstance(tds, dict):
                    tds = [tds]
                for td in tds:
                    moves.append(Move(p.key, p.name, str(td.get("type", "")), p.team,
                                      str(td.get("source_team_key", "")),
                                      str(td.get("destination_team_key", "")),
                                      str(td.get("source_type", "")), str(td.get("destination_type", ""))))
            out.append(Transaction(str(meta.get("transaction_key", "")), str(meta.get("type", "")), ts,
                                   str(meta.get("status", "")), moves))
        self.diag["transactions"] = f"{len(out)} 筆"
        return out

    # ---- 對戰 ----
    def scoreboard(self, week: int) -> list[Matchup]:
        cur = self.league_current_week()
        ttl = TTL.scoreboard_live if week == cur else (TTL.scoreboard_past if week < cur else TTL.scoreboard_future)
        fc = self.c.get(f"league/{self.lk}/scoreboard;week={week}", ttl=ttl)
        return parse_matchups(fc)

    def league_current_week(self) -> int:
        fc = self.c.get(f"league/{self.lk}/settings", ttl=TTL.settings)
        return _int(merge((fc.get("league") or [{}])[0]).get("current_week"), 1)

    def standings(self) -> dict[str, dict]:
        fc = self.c.get(f"league/{self.lk}/standings", ttl=TTL.standings)
        out = {}
        for t in coll(find(fc, "teams"), "team"):
            info, extras = parse_team_meta(t)
            ts = extras.get("team_standings") or find(t, "team_standings") or {}
            ot = ts.get("outcome_totals") or {}
            out[info.key] = {"rank": _int(ts.get("rank")), "w": to_float(ot.get("wins")) or 0,
                             "l": to_float(ot.get("losses")) or 0, "t": to_float(ot.get("ties")) or 0}
        return out

    # ---- 每天的隊伍數據（勝率走勢用） ----
    def team_day_totals(self, team_key: str, d: date) -> dict:
        ttl = TTL.scoreboard_live if d >= self.today() else TTL.scoreboard_past
        fc = self.c.get(f"team/{team_key}/stats;type=date;date={d.isoformat()}", ttl=ttl)
        ts = find(fc, "team_stats") or {}
        return stats_to_bases(ts.get("stats", []) if isinstance(ts, dict) else [])

    # ---- 選秀 ----
    def draft_status(self) -> str:
        fc = self.c.get(f"league/{self.lk}/settings", ttl=TTL.settings)
        return str(merge((fc.get("league") or [{}])[0]).get("draft_status", ""))

    def draft_results(self) -> list[dict]:
        fc = self.c.get(f"league/{self.lk}/draftresults", ttl=30)
        out = []
        for dr in coll(find(fc, "draft_results"), "draft_result"):
            d = merge(dr) if isinstance(dr, list) else dr
            if d.get("player_key"):
                out.append({"pick": _int(d.get("pick"), 0), "round": _int(d.get("round"), 0),
                            "team": str(d.get("team_key", "")), "player": str(d["player_key"])})
        return sorted(out, key=lambda x: x["pick"])

    def draft_analysis(self, keys: list[str]) -> dict[str, dict]:
        out = {}
        for i in range(0, len(keys), 25):
            chunk = ",".join(keys[i:i + 25])
            try:
                fc = self.c.get(f"league/{self.lk}/players;player_keys={chunk}/draft_analysis", ttl=TTL.settings)
            except YahooError as e:
                self.diag["draft_analysis"] = str(e)
                break
            for pl in coll(find(fc, "players"), "player"):
                p, extras = parse_player(pl)
                da = extras.get("draft_analysis") or {}
                da = merge(da) if isinstance(da, list) else da
                adp = to_float(da.get("average_pick"))
                if p.key and adp:
                    self._players.setdefault(p.key, p)
                    out[p.key] = {"adp": adp, "pct": to_float(da.get("percent_drafted")) or 0.0}
        return out

    def draft_pool(self, n: int = 200) -> tuple[list[str], dict[str, Player]]:
        """選秀用的球員池：依 Yahoo 排名抓前 n 人。"""
        keys: list[str] = []
        for start in range(0, n, 25):
            try:
                fc = self.c.get(f"league/{self.lk}/players;sort=OR;start={start};count=25", ttl=TTL.settings)
            except YahooError:
                fc = self.c.get(f"league/{self.lk}/players;sort=AR;start={start};count=25", ttl=TTL.settings)
            for pl in coll(find(fc, "players"), "player"):
                p, _ = parse_player(pl)
                if p.key and p.key not in keys:
                    self._players[p.key] = p
                    keys.append(p.key)
        return keys, dict(self._players)

    def news(self) -> list[dict]:
        return self.ext.news() if hasattr(self.ext, "news") else []

    # ---- 外部 ----
    def schedule(self):
        return self.ext.schedule()

    def injuries(self):
        return self.ext.injuries()
