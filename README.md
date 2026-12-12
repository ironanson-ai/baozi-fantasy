# 包子 Fantasy 分析 v6.4

Yahoo Fantasy NBA（H2H 類別制）即時分析，手機打開就能看。部署在 Streamlit Community Cloud。

## 畫面

深色運動風・計分板設計：比分往下滑時固定在上方、類別用計分板（左我右對手，領先的一邊亮起來）、
卡片整張可點、聯盟對戰左右滑。底部 5 個按鈕切換畫面，每個畫面最多一排子分頁；設定在「更多 → 設定」。
數字字型是 Barlow Condensed（SIL Open Font License 1.1，見 `fantasy/ui/FONT_LICENSE_OFL.txt`），已內嵌，不需要網路。
分享圖卡用 Pillow 畫，中文字是思源黑體（Noto Sans CJK）：Streamlit Cloud 會照 `packages.txt` 自動安裝 `fonts-noto-cjk`。

| 畫面 | 子分頁 | 內容 |
|---|---|---|
| 本週 | – | 大比分＋勝率儀表、今天要做的事（點卡片直接去處理；週末會出現下週對手）、類別戰況、本週戰況圖卡、勝率走勢、今天出賽 |
| 對戰 | 兩隊對戰、下週預告、交易評估 | 任選兩隊誰會贏；下週預告（下週對手、用下週真實賽程預估勝率和各類別、兩隊每天能上場幾人、下週可以補誰、對手下週回來的傷兵、對手重點、圖卡和 LINE 分享）；交易對你有利還是不利、各類別名次怎麼變、提案訊息和提案圖卡 |
| 球員 | 簽誰、搶人、傷兵、新聞、手感 | 串流規劃和推薦簽下；剛被丟和持有率暴漲；傷兵；ESPN 新聞；賣高買低 |
| 聯盟 | 排名、數據、球探、週報、紀錄 | 戰力排名和季後賽機率；聯盟數據（本季實際／現在陣容切換：各隊雷達比較、類別排行、各類別名次、實力 vs 戰績、本季走勢、誰剋誰、每隊強弱、交易配對）；球探報告（任選一隊：自動寫好的球探總評（現況、定位、弱點原因、傷兵展望、交易切入點、跟你對上、動態）、跟你對打的勝率和關鍵類別、強弱項和撐起的人、類別趨勢、手感、傷兵和健康戰力、陣容總覽、賽程、最近換人、他能補你的、他想要你的、建議交易，可分享 LINE、可做成圖卡、可用 AI 寫成文章；選單會標出下週對手）；週報（可做成圖卡）；紀錄和徽章；戰力排名也能做成圖卡 |
| 更多 | 賽程、選秀、AI 教練、小工具、設定、檢查 | 每週對手、上週複盤、季後賽賽程；選秀助手；AI 教練；分享圖卡中心（本週戰況、戰力排名、上週戰報、下週預告、對手球探）和手機小工具；連線檢查 |

舊網址（`v=雷達`、`傷兵`、`整季`、`週報`、`檢查`）會自動導到新的畫面。

手機推播（`tools/notify.py`，GitHub Actions 每 30 分鐘）：被丟球員通知、每天早上 7 點戰報（`BRIEF_HOUR`）、週日晚上 9 點下週預告（`PREVIEW_HOUR`）、週一下午 3 點上週戰報（`REPORT_HOUR`）、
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
    news.py  draft.py  review.py  records.py  managers.py  trend.py  scout.py  ai.py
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
python -m pytest -q          # 39 項測試，包含每個畫面和子分頁在背景跑一次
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
