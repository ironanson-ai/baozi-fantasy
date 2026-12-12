#!/usr/bin/env python3
"""手機推播：給 GitHub Actions 每 30 分鐘跑一次。

1. 被丟球員雷達：有人丟掉「比你名單最弱的人還好」的球員時推播。
2. 每日早報：台灣時間早上 7 點推播今天要做的事（先發調整、最佳簽人、勝率）。
3. 狀態頻道：把本週比分送到 <主題>-status，給 iPhone 桌面小工具和 Siri 讀（不會跳通知）。
需要的環境變數（放在 GitHub repo 的 Settings → Secrets and variables → Actions）：
  YAHOO_CLIENT_ID、YAHOO_CLIENT_SECRET、YAHOO_REFRESH_TOKEN、REDIRECT_URI、NTFY_TOPIC
可選：LEAGUE_KEY（有好幾個聯盟時指定）、APP_URL（點通知打開 App）、LOOKBACK_MIN（預設 35 分鐘）
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fantasy.data import nba as nba_data  # noqa: E402
from fantasy.data.bundle import load_bundle  # noqa: E402
from fantasy.analysis.radar import drop_radar  # noqa: E402
from fantasy.analysis.service import Analysis  # noqa: E402
from fantasy.data.nba import TW  # noqa: E402
from fantasy.data.yahoo import YahooClient, YahooSource  # noqa: E402
from fantasy.data.yahoo_auth import TokenManager  # noqa: E402


class Ext:
    def schedule(self):
        return nba_data.load_schedule()

    def injuries(self):
        try:
            return nba_data.load_injuries()
        except Exception:  # noqa: BLE001
            return {}

    def news(self):
        return []


def push(topic: str, title: str, message: str, click: str = "", priority: int = 4):
    body = {"topic": topic, "title": title, "message": message, "tags": ["basketball"], "priority": priority}
    if click:
        body["click"] = click
    r = requests.post("https://ntfy.sh/", json=body, timeout=15)
    r.raise_for_status()


def main() -> int:
    env = os.environ
    need = ["YAHOO_CLIENT_ID", "YAHOO_CLIENT_SECRET", "YAHOO_REFRESH_TOKEN", "NTFY_TOPIC"]
    miss = [k for k in need if not env.get(k)]
    if miss:
        print("缺少環境變數：" + "、".join(miss))
        return 1
    tm = TokenManager(env["YAHOO_CLIENT_ID"], env["YAHOO_CLIENT_SECRET"], env.get("REDIRECT_URI", "oob"),
                      {"refresh_token": env["YAHOO_REFRESH_TOKEN"], "expires_at": 0})
    client = YahooClient(tm)
    leagues = YahooSource(client, "", Ext()).list_leagues()
    if not leagues:
        print("沒有 NBA 聯盟")
        return 0
    lk = env.get("LEAGUE_KEY") or leagues[0]["key"]
    src = YahooSource(client, lk, Ext())
    b = load_bundle(src)
    look = float(env.get("LOOKBACK_MIN", "35"))
    res = drop_radar(b, src.transactions(), days=look / 1440)
    weakest = b.players.get(res["weakest"]).name if res.get("weakest") in b.players else "你最弱的人"
    sent = 0
    for r in res["rows"]:
        if not r["hot"]:
            continue
        p = r["player"]
        where = (f"waiver 到 {r['waiver_date'].month}/{r['waiver_date'].day}，可以先送 claim"
                 if r["status"] == "waivers" else "現在就能簽")
        msg = (f"{b.team_name(r['by'])} 剛丟掉 {r['name']}（{p.team if p else ''}），"
               f"整季價值約全聯盟第 {r['rank']} 名，比 {weakest} 好。{where}。")
        if env.get("DRY_RUN"):
            print("[DRY_RUN]", msg)
        else:
            push(env["NTFY_TOPIC"], f"🔥 {r['name']} 被丟了", msg, env.get("APP_URL", ""))
        sent += 1
    an = Analysis(b)
    mp = an.my_proj()
    now_tw = datetime.now(timezone.utc).astimezone(TW)
    status = None
    if mp:
        w, l, t = mp.cur_score
        acts = an.actions(True)
        status = {"me": b.team_name(b.me), "opp": b.team_name(mp.opp), "score": f"{w}-{l}-{t}",
                  "proj": f"{mp.proj_score[0]}:{mp.proj_score[1]}", "p_win": round(mp.p_win, 3),
                  "alert": acts[0]["title"] if acts else "", "time": now_tw.strftime("%m/%d %H:%M"),
                  "speech": f"{b.team_name(b.me)}對{b.team_name(mp.opp)}，目前 {w} 比 {l}，"
                            f"預估 {mp.proj_score[0]} 比 {mp.proj_score[1]}，勝率百分之 {mp.p_win * 100:.0f}。"
                            + (f"提醒：{acts[0]['title']}。" if acts else "")}
        if env.get("DRY_RUN"):
            print("[DRY_RUN status]", json.dumps(status, ensure_ascii=False))
        else:
            push(env["NTFY_TOPIC"] + "-status", "status", json.dumps(status, ensure_ascii=False), priority=1)
        brief_hour = int(env.get("BRIEF_HOUR") or "7")
        if (now_tw.hour == brief_hour and now_tw.minute < 30) or env.get("FORCE_BRIEF"):
            lines = [f"目前 {w}-{l}-{t}，預估 {mp.proj_score[0]}:{mp.proj_score[1]}，勝率 {mp.p_win * 100:.0f}%"]
            lines += [f"{a['icon']} {a['title']}：{a['detail']}" for a in acts[:4]]
            if env.get("DRY_RUN"):
                print("[DRY_RUN brief]", " / ".join(lines))
            else:
                push(env["NTFY_TOPIC"], f"🏀 今日戰報：對 {b.team_name(mp.opp)}", "\n".join(lines), env.get("APP_URL", ""))
            sent += 1
    print(f"檢查完成：最近 {look:.0f} 分鐘被丟 {len(res['rows'])} 人，推播 {sent} 則。Yahoo 呼叫 {client.calls} 次。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
