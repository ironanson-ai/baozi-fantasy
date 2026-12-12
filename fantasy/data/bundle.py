"""把一個聯盟需要的資料一次讀好，組成 Bundle 給各畫面使用。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from fantasy.core.models import League, Matchup, Ownership, Player, RosterSpot, TeamInfo
from fantasy.core.projection import Ctx
from fantasy.core.values import blend_all, zscores


@dataclass
class Bundle:
    src: object
    league: League
    teams: dict[str, TeamInfo]
    rosters: dict[str, list[RosterSpot]]
    players: dict[str, Player]
    season: dict[str, dict]
    recent: dict[str, dict]
    rates: dict[str, dict]
    values: dict[str, float]
    long_values: dict[str, float]
    zcat: dict[str, dict]
    schedule: object | None
    injuries: dict
    fa_keys: list[str]
    fa_own: dict[str, Ownership]
    matchups: list[Matchup]
    today: date
    now: datetime
    ctx: Ctx | None
    warnings: list[str] = field(default_factory=list)

    @property
    def me(self) -> str:
        return self.league.my_team_key

    @property
    def my_matchup(self) -> Matchup | None:
        return next((m for m in self.matchups if self.me in m.team_keys), None)

    def owner_of(self, key: str) -> str | None:
        for tk, spots in self.rosters.items():
            if any(s.player_key == key for s in spots):
                return tk
        return None

    def team_name(self, key: str) -> str:
        t = self.teams.get(key)
        return t.name if t else "?"

    def rostered_keys(self) -> list[str]:
        return [s.player_key for spots in self.rosters.values() for s in spots]


def load_bundle(src, mode: str = "mix", lineup_mode: str = "daily") -> Bundle:
    warnings: list[str] = []
    league = src.league()
    teams = {t.key: t for t in src.teams()}
    today, now = src.today(), src.now()
    rosters, players = src.rosters(today)
    try:
        fa_keys, fa_players, fa_own = src.free_agents()
        players.update(fa_players)
    except Exception as e:  # noqa: BLE001
        fa_keys, fa_own = [], {}
        warnings.append(f"自由球員讀取失敗：{e}")
    rostered = [s.player_key for spots in rosters.values() for s in spots]
    all_keys = list(dict.fromkeys(rostered + fa_keys))
    season = src.player_rates(all_keys, "season")
    try:
        recent = src.player_rates(all_keys, "recent")
    except Exception as e:  # noqa: BLE001
        recent = {}
        warnings.append(f"近 30 天數據讀取失敗：{e}")
    if mode == "recent" and not recent:
        warnings.append("Yahoo 沒提供近 30 天平均，改用本季數據。")
    rates = blend_all(season, recent, mode)
    pool = max(len(rostered), league.num_teams * 13)
    values, zcat = zscores(rates, league.categories, pool, pool_keys=rostered or None)
    long_values, _ = zscores(season or rates, league.categories, pool, pool_keys=rostered or None)
    try:
        schedule = src.schedule()
    except Exception as e:  # noqa: BLE001
        schedule = None
        warnings.append(str(e))
    try:
        injuries = src.injuries()
    except Exception as e:  # noqa: BLE001
        injuries = {}
        warnings.append(f"ESPN 傷兵資料讀取失敗：{e}")
    try:
        matchups = src.scoreboard(league.current_week)
    except Exception as e:  # noqa: BLE001
        matchups = []
        warnings.append(f"本週對戰讀取失敗：{e}")
    ctx = None
    if schedule is not None:
        ctx = Ctx(league, schedule, rates, values, players, injuries, now, today, lineup_mode)
    return Bundle(src, league, teams, rosters, players, season, recent, rates, values, long_values,
                  zcat, schedule, injuries, fa_keys, fa_own, matchups, today, now, ctx, warnings)
