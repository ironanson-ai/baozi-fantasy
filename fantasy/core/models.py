"""程式內部共用的資料格式（Yahoo 真資料和示範資料都轉成這些）。"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

from fantasy.core.cats import Category

STARTING_EXCLUDE = {"BN", "IL", "IL+", "IR", "NA"}
IL_SLOTS = {"IL", "IL+", "IR", "NA"}
OUT_STATUS = {"O", "INJ", "OUT", "SUSP", "NA", "IL"}
DOUBT_STATUS = {"GTD", "DTD", "Q", "D"}

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
_TEAM_ALIAS = {
    "GS": "GSW", "GOS": "GSW", "NO": "NOP", "NOR": "NOP", "NOH": "NOP", "NY": "NYK",
    "SA": "SAS", "PHO": "PHX", "UTAH": "UTA", "UTH": "UTA", "WSH": "WAS", "BRK": "BKN",
    "BK": "BKN", "NJ": "BKN", "CHO": "CHA", "CHH": "CHA", "OK": "OKC", "LA": "LAL",
}


def norm_team(abbr: str | None) -> str:
    if not abbr:
        return ""
    a = str(abbr).strip().upper()
    return _TEAM_ALIAS.get(a, a)


def norm_name(name: str | None) -> str:
    if not name:
        return ""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", s)
    return re.sub(r"\s+", "", s)


@dataclass
class Player:
    key: str
    name: str
    team: str = ""
    positions: list[str] = field(default_factory=list)  # 可放的位置（含 G/F/Util）
    display_pos: str = ""
    status: str = ""
    injury_note: str = ""
    percent_owned: float | None = None
    undroppable: bool = False
    image: str = ""
    owned_delta: float | None = None  # 持有率最近的變化（Yahoo）

    @property
    def is_out(self) -> bool:
        return self.status.upper() in OUT_STATUS

    @property
    def is_doubtful(self) -> bool:
        return self.status.upper() in DOUBT_STATUS


@dataclass
class RosterSpot:
    player_key: str
    slot: str  # 目前位置：PG/SG/.../BN/IL

    @property
    def on_il(self) -> bool:
        return self.slot in IL_SLOTS

    @property
    def starting(self) -> bool:
        return self.slot not in STARTING_EXCLUDE


@dataclass
class TeamInfo:
    key: str
    name: str
    manager: str = ""
    is_mine: bool = False
    logo: str = ""
    moves: int | None = None
    adds_this_week: int | None = None


@dataclass
class League:
    key: str
    name: str
    season: str
    num_teams: int
    current_week: int
    start_week: int
    end_week: int
    my_team_key: str
    categories: list[Category]
    slots: list[str]  # 先發位置（展開），例如 PG,SG,G,SF,PF,F,C,C,Util,Util
    bench_count: int = 3
    il_count: int = 2
    max_weekly_adds: int | None = None
    waiver_days: int = 2
    playoff_start_week: int | None = None
    num_playoff_teams: int | None = None
    weeks: dict[int, tuple[date, date]] = field(default_factory=dict)
    scoring_type: str = "head"  # head=每類別算勝負；headone=一週只算一勝
    lineup_mode: str = "daily"

    def week_of(self, d: date) -> int | None:
        for w, (s, e) in self.weeks.items():
            if s <= d <= e:
                return w
        return None


@dataclass
class Matchup:
    week: int
    team_keys: tuple[str, str]
    totals: dict[str, dict]  # team_key -> {base: total, "_raw": {stat_id: v}}
    status: str = "midevent"  # preevent / midevent / postevent
    start: date | None = None
    end: date | None = None
    is_playoffs: bool = False
    is_consolation: bool = False
    cat_winners: dict[int, str] = field(default_factory=dict)  # stat_id -> team_key / "tie"
    points: dict[str, float] = field(default_factory=dict)

    def opponent(self, team_key: str) -> str | None:
        a, b = self.team_keys
        if team_key == a:
            return b
        if team_key == b:
            return a
        return None


@dataclass
class Move:
    player_key: str
    player_name: str
    action: str  # add / drop / trade
    nba_team: str = ""
    from_team: str = ""  # fantasy team key
    to_team: str = ""
    source_type: str = ""  # freeagents / waivers / team
    dest_type: str = ""


@dataclass
class Transaction:
    key: str
    type: str
    timestamp: datetime
    status: str = "successful"
    moves: list[Move] = field(default_factory=list)


@dataclass
class Ownership:
    type: str  # team / waivers / freeagents
    owner: str = ""
    waiver_date: date | None = None


@dataclass
class Game:
    date: date  # 美東日期
    home: str
    away: str
    start_utc: datetime | None = None
    status: str = "pre"  # pre / in / post


@dataclass
class Injury:
    status: str
    return_date: date | None = None
    return_source: str = ""  # ESPN 預估 / 報導推估 / 一般估計
    detail: str = ""
    comment: str = ""
    updated: datetime | None = None
