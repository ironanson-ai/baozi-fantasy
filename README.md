# 包子 Fantasy 分析 v4

Yahoo Fantasy NBA（H2H 類別制）即時分析，手機打開就能看。部署在 Streamlit Community Cloud。

## 畫面

| 畫面 | 內容 |
|---|---|
| 本週 | 對戰主卡、今日行動、類別拔河、勝率走勢、對手比較（含對手本週異動）、自由球員（串流規劃、推薦、下週賽程、長期、換人模擬）、球員、全聯盟 |
| 對戰 | 兩隊對戰（任選兩隊，一般週／本週／指定週次）、交易評估（各類別、戰力、剩下賽季、季後賽場次、對方接受機率、提案訊息） |
| 雷達 | 被丟球員、熱門搶人（持有率暴漲）、賣高買低、新聞（ESPN，標出受影響和受惠的球員） |
| 聯盟 | 週報（分享 LINE）、上週複盤、紀錄榜與成就、經理側寫 |
| 傷兵 | 傷兵與預估回歸日、快回來的自由球員 |
| 整季 | 每週對手、戰力排名＋運氣＋季後賽機率、各隊優劣勢＋交易配對、季後賽賽程 |
| 更多 | 選秀助手（排名、punt、ADP、選秀現場／模擬）、AI 教練（選用）、手機小工具、檢查 |

手機推播（`tools/notify.py`，GitHub Actions 每 30 分鐘）：被丟球員通知、每天早上 7 點戰報、
給 iPhone 桌面小工具（`tools/scriptable_widget.js`）和 Siri 捷徑讀的狀態頻道。

## 架構

```
app.py                     入口
fantasy/
  config.py                所有可調整的參數（快取時間、預估假設、門檻）
  core/                    純計算，不碰網路也不碰畫面
    models.py              資料格式
    cats.py                計分類別、Yahoo 數據換算
    values.py              球員價值（z 值、Valuer）
    projection.py          預估引擎：剩餘賽程 × 先發位置 × 出賽機率 → 勝率
  data/                    資料來源
    base.py                DataSource 介面（Yahoo 與示範資料都照這個實作）
    yahoo.py / yahoo_auth.py   Yahoo API（平行讀取、自動換 token、快取）
    nba.py                 NBA 賽程（NBA.com → ESPN 備援）、ESPN 傷兵
    demo.py                示範聯盟（虛構球員）
    bundle.py              一次讀好一個聯盟需要的資料
    cache.py               全 App 共用的快取（抓不到時先用舊資料）
  analysis/                分析
    service.py             Analysis：同一份資料上的所有分析，算過就記住；單一區塊失敗不影響其他區
    recommend.py  stream.py  league.py  radar.py  report.py  versus.py  trade.py
    news.py  draft.py  review.py  records.py  managers.py  trend.py  ai.py
  ui/                      畫面
    theme.py               設計系統（顏色、字體、元件樣式）
    components.py          主卡、機率條、類別拔河、球員列、標籤、表格、圖表
    app.py                 登入、設定、頁首、切換畫面
    views/                 各畫面
tools/notify.py            被丟球員推播（GitHub Actions + ntfy，選用）
tests/                     單元測試、仿 Yahoo 格式測試、每個畫面的自動測試
```

資料流：`DataSource` → `load_bundle()` → `Analysis` → 畫面。畫面只跟 `Analysis` 拿結果。

## 開發

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 27 項測試，包含每個畫面在背景跑一次
streamlit run app.py         # 網址加 ?demo=1 看示範
```

推到 GitHub 後，`.github/workflows/tests.yml` 會自動跑測試。

## Secrets（Streamlit）

```toml
YAHOO_CLIENT_ID = "..."
YAHOO_CLIENT_SECRET = "..."
REDIRECT_URI = "https://你的名字.streamlit.app"
YAHOO_REFRESH_TOKEN = "..."   # 第一次登入後畫面會給你
APP_PASSWORD = "..."          # 選用
ANTHROPIC_API_KEY = "..."     # 選用：AI 教練、新聞翻譯
NTFY_TOPIC = "..."            # 選用：手機小工具頁面自動帶入主題名稱
```

Fantasy data provided by Yahoo Fantasy.
