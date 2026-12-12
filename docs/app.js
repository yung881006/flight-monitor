"use strict";
const FLAG = { "日本": "🇯🇵", "韓國": "🇰🇷", "香港": "🇭🇰", "澳門": "🇲🇴", "菲律賓": "🇵🇭", "新加坡": "🇸🇬", "馬來西亞": "🇲🇾" };
let DATA = null, category = "all", selectedKey = null, rangeDays = 30, chart = null;

const fmt = n => n == null ? "—" : "NT$" + Number(n).toLocaleString("zh-TW");
const fmtTime = t => t ? new Date(t).toLocaleString("zh-TW", { timeZone: "Asia/Taipei", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function recordsFor(key) {
  return (DATA.records || []).filter(r => r.route_key === key)
    .sort((a, b) => new Date(a.checked_at) - new Date(b.checked_at));
}

function renderStats() {
  const s = DATA.summary || {}, states = Object.values(DATA.route_state || {});
  const priced = states.filter(x => x.latest_price != null);
  const cheapest = priced.sort((a, b) => a.latest_price - b.latest_price)[0];
  const dropped = states.filter(x => (x.drop_percent_vs_notified || 0) > 0)
    .sort((a, b) => b.drop_percent_vs_notified - a.drop_percent_vs_notified)[0];
  const items = [
    ["最新更新", fmtTime(s.updated_at || DATA.generated_at)],
    ["監控目的地", (DATA.routes || []).length + " 個機場"],
    ["今日成功查價", (s.today_success_count ?? "—") + " 筆"],
    ["上次查價失敗", (s.last_run_failure_count ?? "—") + " 條"],
    ["最近降價通知", fmtTime(s.last_notification_at)],
    ["目前最低票價", cheapest ? `${cheapest.city} ${fmt(cheapest.latest_price)}` : "尚無資料"],
    ["最近降價航線", dropped ? `${dropped.city} ▼${dropped.drop_percent_vs_notified}%` : "尚無"],
  ];
  document.getElementById("stats").innerHTML =
    items.map(([k, v]) => `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("");
  document.getElementById("updated").textContent =
    "資料更新時間（台北）：" + fmtTime(s.updated_at || DATA.generated_at);
}

function changeHtml(st) {
  if (st.latest_price == null) return `<span class="change flat">尚無價格紀錄</span>`;
  const pct = st.drop_percent_vs_notified;
  if (pct == null) return `<span class="change flat">首次價格，待通知基準</span>`;
  if (pct > 0) return `<span class="change down">▼ 比上次通知跌 ${pct}%</span>`;
  if (pct < 0) return `<span class="change up">▲ 比上次通知漲 ${Math.abs(pct)}%</span>`;
  return `<span class="change flat">與上次通知價相同</span>`;
}

function renderCards() {
  const routes = (DATA.routes || []).filter(r => category === "all" || r.category === category);
  document.getElementById("cards").innerHTML = routes.map(r => {
    const st = (DATA.route_state || {})[r.key] || {};
    return `<button class="card ${r.key === selectedKey ? "selected" : ""}" data-key="${esc(r.key)}">
      <div class="city">${FLAG[r.country] || "✈️"} ${esc(r.country)}・${esc(r.city)} <span class="code">${esc(r.airport)}</span>${r.date_is_default ? '<span class="badge">預設日期可改</span>' : ""}</div>
      <div class="price ${st.latest_price == null ? "none" : ""}">${st.latest_price == null ? "查價中／尚無紀錄" : fmt(st.latest_price)}</div>
      ${changeHtml(st)}
      <div class="meta">
        桃園 TPE 出發<br>去程 ${esc(r.depart_date)}・回程 ${esc(r.return_date)}<br>
        歷史最低 ${fmt(st.lowest_price)}・平均 ${fmt(st.average_price)}<br>
        上次通知 ${fmt(st.last_notified_price)}<br>
        最後查價 ${fmtTime(st.last_success_at)}${st.last_error ? "<br>最近失敗：" + esc(st.last_error) : ""}
      </div></button>`;
  }).join("") || "<p>此分類尚無航線。</p>";
  document.querySelectorAll(".card").forEach(el =>
    el.addEventListener("click", () => { selectedKey = el.dataset.key; renderCards(); renderChart(); }));
}

function renderChart() {
  const route = (DATA.routes || []).find(r => r.key === selectedKey) || (DATA.routes || [])[0];
  if (!route) return;
  selectedKey = route.key;
  document.getElementById("chart-title").textContent =
    `價格走勢：${route.city} ${route.airport}（${route.depart_date} 去／${route.return_date} 回）`;
  let rows = recordsFor(route.key);
  if (rangeDays > 0) {
    const cutoff = Date.now() - rangeDays * 86400000;
    rows = rows.filter(r => new Date(r.checked_at).getTime() >= cutoff);
  }
  const note = document.getElementById("chart-note");
  if (chart) { chart.destroy(); chart = null; }
  if (rows.length < 2) {
    note.textContent = rows.length === 1
      ? `目前只有 1 筆紀錄（${fmt(rows[0].price)}），尚無足夠歷史紀錄畫走勢，累積後自動顯示。`
      : "尚無足夠歷史紀錄，查到價格後自動累積顯示。";
    return;
  }
  const prices = rows.map(r => r.price);
  const avg = Math.round(prices.reduce((a, b) => a + b, 0) / prices.length);
  const low = Math.min(...prices);
  note.textContent = `最新 ${fmt(prices[prices.length - 1])}・歷史最低 ${fmt(low)}・平均 ${fmt(avg)}・共 ${rows.length} 筆`;
  chart = new Chart(document.getElementById("chart"), {
    type: "line",
    data: {
      labels: rows.map(r => fmtTime(r.checked_at)),
      datasets: [
        { label: route.city + " 價格", data: prices, borderColor: "#123f7b", backgroundColor: "rgba(37,99,235,.15)", fill: true, tension: .25, pointRadius: 2 },
        { label: "平均價", data: prices.map(() => avg), borderColor: "#f59e0b", borderDash: [6, 4], pointRadius: 0 },
        { label: "最低價", data: prices.map(() => low), borderColor: "#16a34a", borderDash: [2, 3], pointRadius: 0 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}：${fmt(c.parsed.y)}` } } },
      scales: { y: { ticks: { callback: v => "NT$" + Number(v).toLocaleString() } } },
    },
  });
}

document.getElementById("filters").addEventListener("click", e => {
  if (!e.target.dataset.cat) return;
  category = e.target.dataset.cat;
  document.querySelectorAll("#filters button").forEach(b => b.classList.toggle("active", b === e.target));
  renderCards();
});
document.getElementById("ranges").addEventListener("click", e => {
  if (!e.target.dataset.days) return;
  rangeDays = Number(e.target.dataset.days);
  document.querySelectorAll("#ranges button").forEach(b => b.classList.toggle("active", b === e.target));
  renderChart();
});

fetch("data/asia_history.json?t=" + Date.now())
  .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
  .then(data => {
    DATA = data;
    const priced = (data.routes || []).find(r => (data.route_state || {})[r.key]?.latest_price != null);
    selectedKey = (priced || (data.routes || [])[0] || {}).key;
    renderStats(); renderCards(); renderChart();
  })
  .catch(err => {
    document.getElementById("cards").innerHTML =
      `<p>讀不到價格資料（${esc(err.message)}）。請確認 GitHub Pages 已設定為 main 分支 /docs 目錄。</p>`;
  });
