"use strict";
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
  const updatedAt = s.updated_at || DATA.generated_at;
  const ageHours = updatedAt ? (Date.now() - new Date(updatedAt).getTime()) / 3600000 : Infinity;
  const stale = ageHours > 2;
  const items = [
    ["最新更新", fmtTime(updatedAt) + (stale ? `（${Math.floor(ageHours)} 小時前，排程可能延遲）` : "")],
    ["監控目的地", (DATA.routes || []).length + " 個機場"],
    ["今日成功查價", (s.today_success_count ?? "—") + " 筆"],
    ["上次查價失敗", (s.last_run_failure_count ?? "—") + " 條"],
    ["最近降價通知", fmtTime(s.last_notification_at)],
    ["目前最低票價", cheapest ? `${cheapest.city} ${fmt(cheapest.latest_price)}` : "尚無資料"],
    ["最近降價航線", dropped ? `${dropped.city} ▼${dropped.drop_percent_vs_notified}%` : "尚無"],
  ];
  document.getElementById("stats").innerHTML =
    items.map(([k, v], i) => `<div class="stat${i === 0 && stale ? " stale" : ""}"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("");
  document.getElementById("updated").textContent =
    "資料更新時間（台北）：" + fmtTime(updatedAt) +
    (stale ? "。已超過 2 小時未更新，GitHub 排程可能延遲或被跳過，價格僅供參考。" : "");
}

function changeHtml(st) {
  if (st.latest_price == null) return `<span class="change flat">尚無價格紀錄</span>`;
  const pct = st.drop_percent_vs_notified;
  if (pct == null) return `<span class="change flat">首次價格，待通知基準</span>`;
  if (pct > 0) return `<span class="change down">▼ 比上次通知跌 ${pct}%</span>`;
  if (pct < 0) return `<span class="change up">▲ 比上次通知漲 ${Math.abs(pct)}%</span>`;
  return `<span class="change flat">與上次通知價相同</span>`;
}

// 備援查詢參數（與查價程式相同條件）；正常情況用資料裡的 search_url，
// 改日期後下一輪查價會自動更新 search_url，這裡只是讓連結立刻能用。
const TFS_FALLBACK = {
  "TPE-HKG-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDSEtHGhwSCjIwMjctMDItMTIoAGoFEgNIS0dyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-MFM-2027-02-09_2027-02-13": "GhwSCjIwMjctMDItMDkoAGoFEgNUUEVyBRIDTUZNGhwSCjIwMjctMDItMTMoAGoFEgNNRk1yBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-MNL-2027-02-09_2027-02-12": "GhwSCjIwMjctMDItMDkoAGoFEgNUUEVyBRIDTU5MGhwSCjIwMjctMDItMTIoAGoFEgNNTkxyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-NRT-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDTlJUGhwSCjIwMjctMDItMTIoAGoFEgNOUlRyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-HND-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDSE5EGhwSCjIwMjctMDItMTIoAGoFEgNITkRyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-KIX-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDS0lYGhwSCjIwMjctMDItMTIoAGoFEgNLSVhyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-FUK-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDRlVLGhwSCjIwMjctMDItMTIoAGoFEgNGVUtyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-CTS-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDQ1RTGhwSCjIwMjctMDItMTIoAGoFEgNDVFNyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-NGO-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDTkdPGhwSCjIwMjctMDItMTIoAGoFEgNOR09yBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-OKA-2027-02-10_2027-02-14": "GhwSCjIwMjctMDItMTAoAGoFEgNUUEVyBRIDT0tBGhwSCjIwMjctMDItMTQoAGoFEgNPS0FyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-ICN-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDSUNOGhwSCjIwMjctMDItMTIoAGoFEgNJQ05yBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-PUS-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDUFVTGhwSCjIwMjctMDItMTIoAGoFEgNQVVNyBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-SIN-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDU0lOGhwSCjIwMjctMDItMTIoAGoFEgNTSU5yBRIDVFBFQgIBAUgBagQQABgBmAEB",
  "TPE-KUL-2027-02-08_2027-02-12": "GhwSCjIwMjctMDItMDgoAGoFEgNUUEVyBRIDS1VMGhwSCjIwMjctMDItMTIoAGoFEgNLVUxyBRIDVFBFQgIBAUgBagQQABgBmAEB",
};

function googleFlightsUrl(r) {
  if (r.search_url) return r.search_url;
  const tfs = TFS_FALLBACK[r.key];
  if (tfs) return "https://www.google.com/travel/flights?tfs=" + tfs + "&hl=zh-TW&curr=TWD";
  return "https://www.google.com/travel/flights?hl=zh-TW&curr=TWD";
}

function renderCards() {
  const stateOf = r => (DATA.route_state || {})[r.key] || {};
  const routes = (DATA.routes || [])
    .filter(r => category === "all" || r.category === category)
    .sort((a, b) => (stateOf(a).latest_price ?? Infinity) - (stateOf(b).latest_price ?? Infinity));
  const cheapestKey = routes.find(r => stateOf(r).latest_price != null)?.key;
  document.getElementById("cards").innerHTML = routes.map(r => {
    const st = stateOf(r);
    return `<article class="card ${r.key === selectedKey ? "selected" : ""}" data-key="${esc(r.key)}" tabindex="0" title="點卡片看走勢圖">
      <div class="card-top">
        <div class="city">${esc(r.city)}<span class="country">${esc(r.country)}</span></div>
        <span class="code">${esc(r.airport)}</span>
      </div>
      <div class="badges">${r.key === cheapestKey ? '<span class="badge best">目前最低</span>' : ""}${r.date_is_default ? '<span class="badge">預設日期可改</span>' : ""}</div>
      <div class="price ${st.latest_price == null ? "none" : ""}">${st.latest_price == null ? "查價中／尚無紀錄" : fmt(st.latest_price)}</div>
      <div class="price-sub">2 人來回總價・桃園 TPE 直飛</div>
      ${changeHtml(st)}
      <dl class="meta">
        <div><dt>去程</dt><dd>${esc(r.depart_date)}</dd></div>
        <div><dt>回程</dt><dd>${esc(r.return_date)}</dd></div>
        <div><dt>歷史最低</dt><dd>${fmt(st.lowest_price)}</dd></div>
        <div><dt>歷史平均</dt><dd>${fmt(st.average_price)}</dd></div>
        <div><dt>上次通知</dt><dd>${fmt(st.last_notified_price)}</dd></div>
        <div><dt>最後查價</dt><dd>${fmtTime(st.last_success_at)}</dd></div>
      </dl>
      ${st.last_error ? '<p class="warn">最近查價失敗，下一輪自動重試</p>' : ""}
      <a class="source-link" href="${googleFlightsUrl(r)}" target="_blank" rel="noopener">在 Google Flights 查看這條航線 ↗</a>
    </article>`;
  }).join("") || "<p>此分類尚無航線。</p>";
  document.querySelectorAll(".card").forEach(el => {
    const select = () => { selectedKey = el.dataset.key; renderCards(); renderChart(); };
    el.addEventListener("click", e => { if (!e.target.closest("a")) select(); });
    el.addEventListener("keydown", e => { if (e.key === "Enter") select(); });
  });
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
  const sourceLink = ` <a href="${googleFlightsUrl(route)}" target="_blank" rel="noopener">在 Google Flights 查看 ↗</a>`;
  if (rows.length < 2) {
    note.innerHTML = (rows.length === 1
      ? `目前只有 1 筆紀錄（${fmt(rows[0].price)}），尚無足夠歷史紀錄畫走勢，累積後自動顯示。`
      : "尚無足夠歷史紀錄，查到價格後自動累積顯示。") + sourceLink;
    return;
  }
  const prices = rows.map(r => r.price);
  const avg = Math.round(prices.reduce((a, b) => a + b, 0) / prices.length);
  const low = Math.min(...prices);
  note.innerHTML = `最新 ${fmt(prices[prices.length - 1])}・歷史最低 ${fmt(low)}・平均 ${fmt(avg)}・共 ${rows.length} 筆` + sourceLink;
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
