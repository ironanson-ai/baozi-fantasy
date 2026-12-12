"""NBA 賽程（NBA.com，讀不到改用 ESPN）與 ESPN 傷兵資料。"""
from __future__ import annotations

import re
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

from fantasy.config import TTL
from fantasy.data import cache
from fantasy.core.models import NBA_TEAMS, Game, Injury, norm_name, norm_team

ET = ZoneInfo("America/New_York")
TW = ZoneInfo("Asia/Taipei")
UA = {"User-Agent": "Mozilla/5.0 (baozi-fantasy personal dashboard)"}
NBA_SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ESPN_INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def today_et(now: datetime | None = None) -> date:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(ET).date()


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    if re.match(r".*T\d\d:\d\d\+", s):
        s = s.replace("+", ":00+", 1)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class Schedule:
    def __init__(self, games: list[Game], source: str):
        self.games = sorted(games, key=lambda g: (g.date, g.home))
        self.source = source
        self.by_team: dict[str, list[Game]] = defaultdict(list)
        for g in self.games:
            self.by_team[g.home].append(g)
            self.by_team[g.away].append(g)
        self._dates = {t: [g.date for g in gs] for t, gs in self.by_team.items()}

    def team_games(self, team: str, start: date, end: date) -> list[Game]:
        gs = self.by_team.get(team, [])
        ds = self._dates.get(team, [])
        i = bisect_left(ds, start)
        out = []
        while i < len(gs) and gs[i].date <= end:
            out.append(gs[i])
            i += 1
        return out

    def game_on(self, team: str, d: date) -> Game | None:
        gs = self.team_games(team, d, d)
        return gs[0] if gs else None

    def is_b2b_second(self, team: str, d: date) -> bool:
        return self.game_on(team, d - timedelta(days=1)) is not None

    def count(self, team: str, start: date, end: date) -> int:
        return len(self.team_games(team, start, end))

    def first_date(self) -> date | None:
        return self.games[0].date if self.games else None

    def last_date(self) -> date | None:
        return self.games[-1].date if self.games else None


def _season_window(today: date) -> tuple[date, date]:
    y = today.year if today.month >= 8 else today.year - 1
    return date(y, 10, 1), date(y + 1, 4, 30)


def _load_nba_cdn() -> list[Game]:
    r = requests.get(NBA_SCHEDULE_URL, headers=UA, timeout=20)
    r.raise_for_status()
    data = r.json()
    out = []
    for gd in data.get("leagueSchedule", {}).get("gameDates", []):
        for g in gd.get("games", []):
            gid = str(g.get("gameId", ""))
            if not gid.startswith("002"):
                continue  # 只算例行賽（盃賽冠軍戰 006 不計）
            home = norm_team((g.get("homeTeam") or {}).get("teamTricode"))
            away = norm_team((g.get("awayTeam") or {}).get("teamTricode"))
            if home not in NBA_TEAMS or away not in NBA_TEAMS:
                continue
            start = _parse_dt(g.get("gameDateTimeUTC"))
            est = g.get("gameDateEst") or ""
            if est[:10]:
                d = date.fromisoformat(est[:10])
            elif start:
                d = start.astimezone(ET).date()
            else:
                continue
            st = {1: "pre", 2: "in", 3: "post"}.get(g.get("gameStatus"), "pre")
            out.append(Game(d, home, away, start, st))
    if len(out) < 500:
        raise ValueError(f"NBA 賽程筆數太少（{len(out)}）")
    return out


def _load_espn(today: date) -> list[Game]:
    start, end = _season_window(today)
    out, seen = [], set()
    cur = start
    while cur <= end:
        nxt = min(end, (cur.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1))
        params = {"dates": f"{cur:%Y%m%d}-{nxt:%Y%m%d}", "limit": 1000}
        r = requests.get(ESPN_SCOREBOARD, params=params, headers=UA, timeout=20)
        r.raise_for_status()
        for e in r.json().get("events", []):
            if (e.get("season") or {}).get("type") not in (2, None):
                continue
            comp = (e.get("competitions") or [{}])[0]
            home = away = ""
            for c in comp.get("competitors", []):
                ab = norm_team((c.get("team") or {}).get("abbreviation"))
                if c.get("homeAway") == "home":
                    home = ab
                else:
                    away = ab
            if home not in NBA_TEAMS or away not in NBA_TEAMS:
                continue
            st_utc = _parse_dt(e.get("date"))
            if not st_utc:
                continue
            k = (st_utc, home)
            if k in seen:
                continue
            seen.add(k)
            state = ((e.get("status") or {}).get("type") or {}).get("state", "pre")
            out.append(Game(st_utc.astimezone(ET).date(), home, away, st_utc, state))
        cur = nxt + timedelta(days=1)
    if len(out) < 500:
        raise ValueError(f"ESPN 賽程筆數太少（{len(out)}）")
    return out


def load_schedule(today: date | None = None) -> Schedule:
    today = today or today_et()
    errors = []

    def _fetch():
        try:
            return Schedule(_load_nba_cdn(), "NBA.com")
        except Exception as e:  # noqa: BLE001
            errors.append(f"NBA.com：{e}")
        try:
            return Schedule(_load_espn(today), "ESPN")
        except Exception as e:  # noqa: BLE001
            errors.append(f"ESPN：{e}")
        raise RuntimeError("NBA 賽程讀取失敗（" + "；".join(errors) + "）")

    return cache.get_or_fetch("ext:schedule", TTL.schedule, _fetch)


# ---------------- 傷兵 ----------------
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "a": 1, "several": 3, "few": 2, "couple": 2}


def _estimate_from_text(text: str, base: date) -> date | None:
    t = (text or "").lower()
    m = re.search(r"(\d+|one|two|three|four|five|six|seven|eight|a|several|few|couple)"
                  r"(?:\s*(?:to|-)\s*(\d+|one|two|three|four|five|six|seven|eight))?\s*(day|week|month)s?", t)
    if not m:
        return None
    lo = _NUM.get(m.group(1), None) if not m.group(1).isdigit() else int(m.group(1))
    hi = m.group(2)
    hi = (_NUM.get(hi) if hi and not hi.isdigit() else int(hi)) if hi else None
    n = hi or lo
    if not n:
        return None
    unit = {"day": 1, "week": 7, "month": 30}[m.group(3)]
    return base + timedelta(days=n * unit)


def parse_espn_injuries(data: dict, today: date) -> dict[str, Injury]:
    out: dict[str, Injury] = {}
    for team in data.get("injuries", []) or []:
        for inj in team.get("injuries", []) or []:
            ath = inj.get("athlete") or {}
            name = ath.get("displayName") or ath.get("fullName")
            if not name:
                continue
            status = inj.get("status") or ((inj.get("type") or {}).get("description") or "")
            det = inj.get("details") or {}
            upd = _parse_dt(inj.get("date"))
            comment = inj.get("shortComment") or inj.get("longComment") or ""
            ret, src = None, ""
            if det.get("returnDate"):
                try:
                    ret, src = date.fromisoformat(str(det["returnDate"])[:10]), "ESPN 預估"
                except ValueError:
                    pass
            if ret is None:
                base = upd.astimezone(ET).date() if upd else today
                ret = _estimate_from_text(comment, base)
                if ret:
                    src = "報導推估"
            if ret is None:
                s = status.lower()
                ret = today + timedelta(days=1 if "day" in s else 7)
                src = "一般估計"
            detail = " ".join(str(x) for x in (det.get("side"), det.get("type"), det.get("detail"))
                              if x and str(x).lower() not in ("not specified", "none"))
            out[norm_name(name)] = Injury(status=status, return_date=ret, return_source=src,
                                          detail=detail, comment=comment, updated=upd)
    return out


def load_injuries(today: date | None = None) -> dict[str, Injury]:
    today = today or today_et()

    def _fetch():
        r = requests.get(ESPN_INJURIES, headers=UA, timeout=20)
        r.raise_for_status()
        return parse_espn_injuries(r.json(), today)

    return cache.get_or_fetch("ext:injuries", TTL.injuries, _fetch)


def fmt_date_tw(d: date) -> str:
    wk = "一二三四五六日"[d.weekday()]
    return f"{d.month}/{d.day}({wk})"


# ---------------- 新聞 ----------------
ESPN_NEWS = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news"
ESPN_RSS = "https://www.espn.com/espn/rss/nba/news"


def _parse_espn_news(data: dict) -> list[dict]:
    out = []
    for a in data.get("articles", []) or []:
        athletes = [c.get("description") or (c.get("athlete") or {}).get("description", "")
                    for c in a.get("categories", []) or [] if c.get("type") == "athlete"]
        teams = [norm_team((c.get("team") or {}).get("abbreviation") or "")
                 for c in a.get("categories", []) or [] if c.get("type") == "team"]
        link = ((a.get("links") or {}).get("web") or {}).get("href", "")
        out.append({"headline": a.get("headline", ""), "description": a.get("description", ""),
                    "published": _parse_dt(a.get("published") or a.get("lastModified")),
                    "athletes": [x for x in athletes if x], "teams": [t for t in teams if t], "link": link})
    return out


def _parse_rss(text: str) -> list[dict]:
    import xml.etree.ElementTree as ET_
    from email.utils import parsedate_to_datetime
    out = []
    root = ET_.fromstring(text)
    for it in root.iter("item"):
        pub = it.findtext("pubDate")
        try:
            ts = parsedate_to_datetime(pub) if pub else None
        except (TypeError, ValueError):
            ts = None
        out.append({"headline": it.findtext("title") or "", "description": it.findtext("description") or "",
                    "published": ts, "athletes": [], "teams": [], "link": it.findtext("link") or ""})
    return out


def load_news() -> list[dict]:
    def _fetch():
        try:
            r = requests.get(ESPN_NEWS, params={"limit": 60}, headers=UA, timeout=20)
            r.raise_for_status()
            items = _parse_espn_news(r.json())
            if items:
                return items
        except Exception:  # noqa: BLE001
            pass
        r = requests.get(ESPN_RSS, headers=UA, timeout=20)
        r.raise_for_status()
        return _parse_rss(r.text)

    return cache.get_or_fetch("ext:news", TTL.injuries, _fetch)
