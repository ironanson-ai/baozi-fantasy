"""所有可調整的參數集中在這裡：快取時間、預估假設、門檻。改數字不用翻程式。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CacheTTL:
    """各種資料的快取秒數。"""
    scoreboard_live: int = 60
    scoreboard_past: int = 24 * 3600
    scoreboard_future: int = 6 * 3600
    roster_today: int = 300
    roster_past: int = 24 * 3600
    player_stats: int = 1800
    free_agents: int = 900
    transactions: int = 120
    ownership: int = 120
    percent_owned: int = 900
    settings: int = 6 * 3600
    game_weeks: int = 24 * 3600
    leagues: int = 3600
    standings: int = 1800
    baseline: int = 24 * 3600
    schedule: int = 6 * 3600
    injuries: int = 600


@dataclass(frozen=True)
class Model:
    """預估引擎的假設。"""
    recent_weight: float = 0.4          # 混合模式：近 30 天佔的比重
    min_recent_gp: int = 4              # 近況少於幾場就不採用
    gtd_next_game: float = 0.5          # 出賽成疑：下一場的出賽機率
    gtd_later_games: float = 0.85       # 出賽成疑：之後幾場
    return_rust: float = 0.8            # 傷癒回歸第一段時間的折扣
    back_to_back: float = 0.9           # 背靠背第二場
    typical_games: float = 3.5          # 「一般週」每人場次
    typical_doubtful: float = 0.85
    pct_variance_factor: float = 1.15   # 命中率類別的變異放大（出手數本身也會起伏）
    bench_overflow: int = 2             # 一般週：先發格數之外多算幾人


@dataclass(frozen=True)
class Search:
    fa_candidates: int = 45
    drop_candidates: int = 3
    season_sims: int = 3000
    yahoo_workers: int = 4              # 同時送出的 Yahoo 請求數（太多會被限制）


@dataclass(frozen=True)
class Thresholds:
    win_good: float = 0.6
    win_tight_low: float = 0.4
    win_tight_high: float = 0.6
    fa_min_gain: float = 0.05           # 推薦簽人：本週至少多拿幾個類別
    action_fa_gain: float = 0.15        # 首頁「今日行動」列出簽人建議的門檻
    luck_sell: float = 0.5
    luck_buy: float = -0.5
    role_rise: float = 0.7
    drop_better_margin: float = 0.2


@dataclass(frozen=True)
class AIConfig:
    model: str = "claude-sonnet-5-5"   # 可在 Secrets 用 AI_MODEL 覆蓋


@dataclass(frozen=True)
class Settings:
    ttl: CacheTTL = field(default_factory=CacheTTL)
    model: Model = field(default_factory=Model)
    search: Search = field(default_factory=Search)
    thresholds: Thresholds = field(default_factory=Thresholds)
    ai: AIConfig = field(default_factory=AIConfig)


SETTINGS = Settings()
TTL = SETTINGS.ttl
MODEL = SETTINGS.model
SEARCH = SETTINGS.search
TH = SETTINGS.thresholds
AI = SETTINGS.ai
