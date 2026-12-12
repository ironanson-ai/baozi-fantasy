"""檢查：連線自我檢查，出問題時把報告複製給 Claude。"""
from __future__ import annotations

import platform
import time
import traceback

import streamlit as st

from fantasy import __version__
from fantasy.core.models import norm_name
from fantasy.data import cache
from fantasy.ui import components as C


def _run(name, fn, results):
    t = time.time()
    try:
        ok, msg = fn()
    except Exception as e:  # noqa: BLE001
        ok, msg = False, f"{type(e).__name__}: {e} | " + traceback.format_exc(limit=2).replace("\n", " ")[-300:]
    results.append((name, ok, msg, time.time() - t))


def render(an, secrets_info: dict):
    b, src, lg = an.b, an.b.src, an.league
    C.note("逐項測試連線和資料格式。全部 ✅ 代表正常；有 ❌ 或 ⚠️ 就把最下面的報告整段複製給 Claude。")
    if not st.button("開始檢查", type="primary", use_container_width=True):
        return
    res: list = []

    def secrets():
        miss = [k[4:] for k, v in secrets_info.items() if k.startswith("has_") and k != "has_refresh" and not v]
        ru = secrets_info.get("redirect_uri", "")
        warn = "REDIRECT_URI 要 https 開頭、結尾不加 /" if ru and (not ru.startswith("https://") or ru.endswith("/")) else ""
        if miss:
            return None, "缺少：" + "、".join(miss)
        return (not warn) or None, warn or ("金鑰都有設定" + ("，也有 refresh token" if secrets_info.get("has_refresh") else ""))

    if not getattr(src, "demo", False):
        _run("Secrets 設定", secrets, res)
    _run("聯盟清單", lambda: (True, "、".join(f"{x['name']}（{x['key']}）" for x in src.list_leagues())), res)
    _run("聯盟設定", lambda: (bool(lg.categories) and bool(lg.slots),
                          f"{len(lg.categories)} 類別：{'、'.join(c.abbr for c in lg.categories)}｜先發 {len(lg.slots)} 格："
                          f"{','.join(lg.slots)}｜板凳 {lg.bench_count}、IL {lg.il_count}｜第 {lg.current_week}/{lg.end_week} 週｜"
                          f"週次日期 {len(lg.weeks)} 筆｜每週簽人上限 {lg.max_weekly_adds}｜計分 {lg.scoring_type}"), res)
    _run("我的隊伍", lambda: (lg.my_team_key in b.teams, f"{b.team_name(lg.my_team_key)}（{lg.my_team_key}）｜共 {len(b.teams)} 隊"), res)
    _run("陣容", lambda: (all(b.rosters.values()) and len(b.rosters) == len(b.teams),
                        "｜".join(f"{b.team_name(t)[:4]} {len(s)}" for t, s in b.rosters.items())), res)

    def stats():
        ro = b.rostered_keys()
        have = sum(1 for k in ro if k in b.season)
        sample = next((b.season[k] for k in ro if k in b.season), {})
        keys = ",".join(f"{k}={v:.1f}" for k, v in sample.items() if isinstance(v, (int, float)))[:160]
        return have >= len(ro) * 0.8, (f"本季：{src.diag.get('rates:season', '?')}｜近況：{src.diag.get('rates:recent', '?')}｜"
                                       f"已簽球員有數據 {have}/{len(ro)}｜範例 {keys}")

    _run("球員數據", stats, res)
    _run("自由球員", lambda: (len(b.fa_keys) > 10, f"{len(b.fa_keys)} 人｜{src.diag.get('fa', '')}"), res)

    def score():
        m = b.my_matchup
        if not m:
            return None, f"本週 {len(b.matchups)} 組對戰，找不到我的"
        tot = m.totals.get(lg.my_team_key, {})
        return bool(tot) or None, f"本週 {len(b.matchups)} 組｜狀態 {m.status}｜數據欄位 {','.join(k for k in tot if k != '_raw')}"

    _run("本週對戰", score, res)

    def sched():
        if b.schedule is None:
            return False, "讀不到"
        today = [g for g in b.schedule.games if g.date == b.today]
        return len(b.schedule.games) > 900 or None, f"{b.schedule.source}｜{len(b.schedule.games)} 場｜今天 {len(today)} 場"

    _run("NBA 賽程", sched, res)

    def inj():
        names = {norm_name(b.players[k].name) for k in b.rostered_keys() if k in b.players}
        hit = sum(1 for n in b.injuries if n in names)
        return (len(b.injuries) > 0) or None, f"ESPN {len(b.injuries)} 筆｜對到已簽球員 {hit} 人"

    _run("傷兵資料", inj, res)
    _run("聯盟異動", lambda: (True, f"{len(an.transactions())} 筆"), res)
    _run("分析", lambda: (not an.errors or None, "全部正常" if not an.errors else "；".join(f"{k}: {v[:120]}" for k, v in an.errors.items())), res)
    if b.warnings:
        res.append(("載入警告", None, "；".join(b.warnings), 0))
    errs = cache.recent_errors()
    if errs:
        res.append(("最近錯誤", None, "；".join(f"{k[:60]} → {v[:120]}" for k, v in list(errs.items())[:5]), 0))
    items = []
    for name, ok, msg, dt in res:
        icon = "✅" if ok else ("⚠️" if ok is None else "❌")
        items.append({"title": f"{icon} {name}", "p": None, "no_avatar": True, "sub": C.esc(msg[:400]), "right": f"{dt:.1f}s", "right_sub": ""})
    C.player_rows(items)
    lines = [f"包子 Fantasy 檢查報告 v{__version__}｜Python {platform.python_version()}｜"
             f"{'示範' if getattr(src, 'demo', False) else 'Yahoo'}｜{b.now:%Y-%m-%d %H:%M} UTC"]
    for name, ok, msg, dt in res:
        lines.append(f"[{'OK' if ok else ('WARN' if ok is None else 'FAIL')}] {name} ({dt:.1f}s): {msg}")
    lines += [f"diag {k}: {v}" for k, v in src.diag.items()]
    C.section("檢查報告", "按右上角的複製鈕")
    st.code("\n".join(lines), language=None, wrap_lines=True)
