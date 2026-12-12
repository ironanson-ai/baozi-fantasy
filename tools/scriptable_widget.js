// 包子 Fantasy 桌面小工具（iPhone 的 Scriptable App）
// 把 TOPIC 換成你的 ntfy 主題名稱，後面加上 -status，例如 "baozi-radar-7f3k9-status"
const TOPIC = "你的主題名稱-status";

async function load() {
  const req = new Request(`https://ntfy.sh/${encodeURIComponent(TOPIC)}/json?poll=1&since=12h`);
  const text = await req.loadString();
  const lines = text.trim().split("\n").filter((l) => l).reverse();
  for (const l of lines) {
    try {
      const m = JSON.parse(l);
      if (m.event === "message") return JSON.parse(m.message);
    } catch (e) {}
  }
  return null;
}

const data = await load();
const w = new ListWidget();
w.backgroundColor = new Color("#FFF7F0");
w.setPadding(12, 12, 12, 12);
if (!data) {
  const t = w.addText("🏀 還沒有資料");
  t.font = Font.mediumSystemFont(13);
} else {
  const title = w.addText(`${data.me} vs ${data.opp}`);
  title.font = Font.boldSystemFont(12);
  title.lineLimit = 1;
  w.addSpacer(4);
  const score = w.addText(data.score);
  score.font = Font.heavySystemFont(30);
  const p = w.addText(`勝率 ${Math.round(data.p_win * 100)}%・預估 ${data.proj}`);
  p.font = Font.semiboldSystemFont(12);
  p.textColor = data.p_win >= 0.6 ? new Color("#1F9D55") : data.p_win >= 0.4 ? new Color("#B7791F") : new Color("#D64545");
  if (data.alert) {
    w.addSpacer(4);
    const a = w.addText(data.alert);
    a.font = Font.systemFont(11);
    a.lineLimit = 2;
  }
  w.addSpacer();
  const u = w.addText(`更新 ${data.time}`);
  u.font = Font.systemFont(9);
  u.textColor = Color.gray();
}
if (config.runsInWidget) Script.setWidget(w);
else await w.presentSmall();
Script.complete();
