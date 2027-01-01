"use strict";

/* ===== 分頁切換：最先獨立綁定，其他功能錯誤不影響分頁 ===== */
(function bindTabs(){
  function activate(tab, btn){
    document.querySelectorAll("#tabs button").forEach(b => b.classList.toggle("active", b === btn));
    ["radar","hotels","planner","watch"].forEach(t => {
      const page = document.getElementById("tab-" + t);
      if (page) page.hidden = t !== tab;
    });
    try { if (tab === "hotels" && typeof renderHotels === "function") renderHotels(); } catch(e){ console.error(e); }
    try { if (tab === "watch" && typeof renderWatch === "function") renderWatch(); } catch(e){ console.error(e); }
  }
  function bind(){
    const nav = document.getElementById("tabs");
    if (!nav || nav.dataset.bound) return;
    nav.dataset.bound = "1";
    nav.addEventListener("click", e => {
      const btn = e.target.closest ? e.target.closest("[data-tab]") : null;
      if (btn) activate(btn.dataset.tab, btn);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
})();

let DATA = null, category = "all", selectedKey = null, rangeDays = 30, chart = null, CAL = null;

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

// === TFS encoder start ===
// 依自訂目的地/日期/人數即時產生 Google Flights tfs（protobuf + base64url），
// 結構與查價程式 flight_search.py（fast-flights）產生的完全相同：
// 每航段 {2:日期, 5:0(直飛), 13:{2:出發機場}, 14:{2:抵達機場}}，
// 8:乘客 packed（每位成人一個 1）、9:1(經濟艙)、13:{2:0,3:1}(託運需求)、19:1(來回)。
// 自訂監控/行程規劃必須用這個，不能用固定監控日期的 TFS_FALLBACK，
// 否則使用者選 02-01/02-10 點開會跳到監控日期 02-08/02-12。
function tfsVarint(n) {
  const out = [];
  do { let b = n & 0x7f; n >>>= 7; if (n) b |= 0x80; out.push(b); } while (n);
  return out;
}
const tfsTag = (field, wire) => tfsVarint((field << 3) | wire);
const tfsBytes = (field, bytes) => [...tfsTag(field, 2), ...tfsVarint(bytes.length), ...bytes];
const tfsString = (field, s) => tfsBytes(field, [...new TextEncoder().encode(s)]);
const tfsInt = (field, n) => [...tfsTag(field, 0), ...tfsVarint(n)];
function tfsLeg(date, from, to) {
  const leg = [
    ...tfsString(2, date),
    ...tfsInt(5, 0),
    ...tfsBytes(13, tfsString(2, from)),
    ...tfsBytes(14, tfsString(2, to)),
  ];
  return tfsBytes(3, leg);
}
function googleFlightsTfs(code, depart, ret, people, bags) {
  const adults = Math.max(1, Math.min(9, Number(people) || 1));
  const bytes = [
    ...tfsLeg(depart, "TPE", code),
    ...tfsLeg(ret, code, "TPE"),
    ...tfsBytes(8, Array(adults).fill(1)),
    ...tfsInt(9, 1),
    ...tfsBytes(13, [...tfsInt(2, 0),
                     ...tfsInt(3, Math.max(0, Math.min(2, Number(bags ?? 1))))]),
    ...tfsInt(19, 1),
  ];
  let bin = "";
  bytes.forEach(b => { bin += String.fromCharCode(b); });
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function googleFlightsCustomUrl(code, depart, ret, people, bags) {
  if (!/^[A-Z]{3}$/.test(code || "")) return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(depart || "") || !/^\d{4}-\d{2}-\d{2}$/.test(ret || "")) return null;
  return "https://www.google.com/travel/flights?tfs=" +
    googleFlightsTfs(code, depart, ret, people, bags) + "&hl=zh-TW&curr=TWD";
}
// === TFS encoder end ===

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
      <div class="badges">${r.key === cheapestKey ? '<span class="badge best">目前最低</span>' : ""}${st.last_success_at && (Date.now() - new Date(st.last_success_at).getTime() > 86400000) ? '<span class="badge stale-badge">⚠️ 超過 24 小時未查到新價</span>' : ""}</div>
      <div class="price ${st.latest_price == null ? "none" : ""}">${st.latest_price == null ? "查價中／尚無紀錄" : fmt(st.latest_price)}</div>
      <div class="price-sub">${r.adults ?? 2} 人來回總價・桃園 TPE 直飛・${Number(r.checked_bags_per_person ?? 1) === 0 ? "不含託運" : "每人託運 " + (r.checked_bags_per_person ?? 1) + " 件"}</div>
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
    const select = () => { selectedKey = el.dataset.key; renderCards(); renderChart(); renderCalendar(); };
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
  if (typeof Chart === "undefined") { note.innerHTML += "（走勢圖元件載入失敗，價格卡片不受影響）"; return; }
  chart = new Chart(document.getElementById("chart"), {
    type: "line",
    data: {
      labels: rows.map(r => fmtTime(r.checked_at)),
      datasets: [
        { label: route.city + " 價格", data: prices, borderColor: "#38bdf8", backgroundColor: "rgba(56,189,248,.18)", fill: true, tension: .25, pointRadius: 2, pointBackgroundColor: "#7dd3fc" },
        { label: "平均價", data: prices.map(() => avg), borderColor: "#fbbf24", borderDash: [6, 4], pointRadius: 0 },
        { label: "最低價", data: prices.map(() => low), borderColor: "#4ade80", borderDash: [2, 3], pointRadius: 0 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { labels: { color: "#dbeafe" } },
        tooltip: { callbacks: { label: c => ` ${c.dataset.label}：${fmt(c.parsed.y)}` } },
      },
      scales: {
        x: { ticks: { color: "#b9c6e4" }, grid: { color: "rgba(255,255,255,.07)" } },
        y: { ticks: { color: "#b9c6e4", callback: v => "NT$" + Number(v).toLocaleString() }, grid: { color: "rgba(255,255,255,.09)" } },
      },
    },
  });
}


/* ===== 日期掃描（每日掃出發日 ±7 天，不含託運基本價） ===== */
function renderCalendar() {
  const grid = document.getElementById("calendar-grid");
  const bars = document.getElementById("calendar-bars");
  const note = document.getElementById("calendar-note");
  const title = document.getElementById("calendar-title");
  if (!grid || !note) return;
  if (!CAL || !(CAL.routes || []).length) {
    grid.innerHTML = ""; bars.innerHTML = "";
    note.textContent = "日期掃描資料尚未產生（每日早上自動掃描一次），上方機票雷達不受影響。";
    return;
  }
  const route = CAL.routes.find(r => r.key === selectedKey) || CAL.routes[0];
  title.textContent = `📅 日期掃描：${route.city} ${route.airport}（${route.nights} 晚，出發日 ±7 天）`;
  const cells = route.cells || [];
  const prices = cells.map(c => c.price).filter(v => v != null);
  const cheapest = prices.length ? Math.min(...prices) : null;
  const priciest = prices.length ? Math.max(...prices) : null;
  const wd = d => "日一二三四五六"[new Date(d + "T00:00:00").getDay()];
  const md = d => { const [, m, day] = d.split("-"); return `${Number(m)}/${Number(day)}`; };
  grid.innerHTML = cells.map(c => {
    const cls = ["cal-cell",
      c.price != null && c.price === cheapest ? "cheapest" : "",
      c.depart_date === route.base_depart ? "base" : "",
      c.price == null ? "none" : ""].join(" ");
    const heat = c.price == null || priciest === cheapest ? ""
      : ` style="background:rgba(56,189,248,${(0.08 + 0.3 * (1 - (c.price - cheapest) / (priciest - cheapest))).toFixed(2)})"`;
    return `<div class="${cls}"${heat} title="${esc(c.depart_date)} 去／${esc(c.return_date)} 回">
      <span class="cal-date">${md(c.depart_date)} 週${wd(c.depart_date)}</span>
      <span class="cal-price">${c.price == null ? "—" : fmt(c.price)}</span>
      ${c.depart_date === route.base_depart ? '<span class="cal-tag">監控日期</span>' : ""}
      ${c.price != null && c.price === cheapest ? '<span class="cal-tag green">最便宜</span>' : ""}
    </div>`;
  }).join("");
  bars.innerHTML = cells.map(c => {
    const h = c.price == null || priciest === cheapest ? 4
      : Math.round(18 + 82 * (c.price - cheapest) / (priciest - cheapest));
    const cls = ["cal-bar",
      c.price != null && c.price === cheapest ? "cheapest" : "",
      c.depart_date === route.base_depart ? "base" : ""].join(" ");
    return `<div class="cal-bar-wrap" title="${esc(c.depart_date)} ${c.price == null ? "查不到" : fmt(c.price)}">
      <div class="${cls}" style="height:${h}%"></div><span>${md(c.depart_date)}</span></div>`;
  }).join("");
  const baseCell = cells.find(c => c.depart_date === route.base_depart);
  const bestCell = cells.find(c => c.price === cheapest);
  let summary = "";
  if (baseCell?.price != null && bestCell && bestCell.depart_date !== route.base_depart)
    summary = `改 ${md(bestCell.depart_date)} 出發比監控日期省 ${fmt(baseCell.price - cheapest)}。`;
  else if (bestCell && bestCell.depart_date === route.base_depart)
    summary = "監控日期就是這 15 天裡最便宜的。";
  note.textContent = `${summary}不含託運基本價、每日更新，資料時間（台北）：${fmtTime(CAL.generated_at)}。查不到的日期顯示 —，價格以訂票網站為準。`;
}
fetch("data/calendar.json?t=" + Date.now())
  .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
  .then(data => { CAL = data; renderCalendar(); })
  .catch(() => { CAL = null; renderCalendar(); });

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
    renderStats(); renderCards(); renderChart(); renderCalendar();
  })
  .catch(err => {
    document.getElementById("cards").innerHTML =
      `<p>讀不到價格資料（${esc(err.message)}）。請確認 GitHub Pages 已設定為 main 分支 /docs 目錄。</p>`;
  });


/* ===== 飯店推薦＋行程規劃（純前端，不影響上方機票雷達） =====
價格原則：只有 known 欄位是過去實際查價紀錄並註明日期，其餘一律標「價格待深查」，不編造。 */
const CITIES = {
HKG: { name: "香港", en: "Hong Kong", area: "旺角／尖沙咀（近港鐵荃灣線）", transit: "港鐵旺角站、尖沙咀站步行圈，機場快綫轉乘方便",
hotels: [["香港旺角帝盛飯店", "旺角", "4 星、評分約 8.5，近旺角東站", "舊紀錄：3 晚 2 人 NT$9,472（不可退款），待重查"],
["帝京酒店", "旺角東", "商場共構、近旺角東站，房間較寬敞"],
["香港九龍維景酒店", "旺角／太子", "近港鐵站，性價比取向"]],
spots: { food: ["旺角金魚街周邊小吃", "尖沙咀海港城餐廳", "深水埗地道茶餐廳"], shop: ["旺角女人街／波鞋街", "尖沙咀海港城", "銅鑼灣時代廣場"],
sight: ["維多利亞港星光大道", "太平山頂纜車夜景", "天星小輪"], kids: ["香港迪士尼樂園", "海洋公園", "香港科學館"], relax: ["西九文化區海濱", "南丫島半日遊", "飯店周邊按摩"]},
airport: "機場快綫到九龍站／香港站轉港鐵，或機場巴士 A21 直達旺角尖沙咀", currency: "港幣 HKD，八達通卡通用", plug: "英式三腳插座（G 型），需轉接頭",
weather: "2 月約 14–20°C，偶有涼意，帶薄外套", tip: "春節期間熱門餐廳與山頂纜車人多，提早訂位／購票"},
MFM: { name: "澳門", en: "Macau", area: "澳門半島大三巴周邊／氹仔輕軌沿線", transit: "輕軌排角站、運動場站周邊，或半島舊城區步行圈",
hotels: [["澳門羅斯福酒店", "氹仔", "近輕軌運動場站，房間新", "舊紀錄：4 晚約 NT$35,106（2026-12-12 查價），待重查"],
["澳門十六浦索菲特大酒店", "半島內港", "近大三巴，法式風格"],
["澳門勵庭海景酒店", "半島漁人碼頭", "近金沙、漁人碼頭，CP 值取向"]],
spots: { food: ["官也街小吃", "大三巴周邊葡式蛋撻", "路環安德魯餅店"], shop: ["威尼斯人／倫敦人購物中心", "新馬路手信街", "銀河時尚匯"],
sight: ["大三巴牌坊", "媽閣廟", "澳門旅遊塔"], kids: ["澳門科學館", "teamLab 超自然空間", "大熊貓館"], relax: ["路環黑沙海灘", "龍環葡韻", "酒店泳池 SPA"]},
airport: "機場輕軌或酒店免費穿梭巴士，半島與氹仔都有接駁", currency: "澳門幣 MOP，港幣多可通用（找零多為澳門幣）", plug: "英式三腳插座（G 型），需轉接頭",
weather: "2 月約 13–19°C，海風涼，帶外套", tip: "春節酒店房價漲幅大，提早訂；賭場需滿 21 歲"},
MNL: { name: "馬尼拉", en: "Manila", area: "馬尼拉灣／Ermita（近 LRT 輕軌）", transit: "LRT-1 Carriedo、United Nations 站周邊，避開塞車熱區",
hotels: [["Swiss-Belhotel Blulane", "Sta. Cruz", "近 Carriedo 站，正式排名採用過", "舊紀錄飯店，價格待重查"],
["Bayview Park Hotel Manila", "Ermita", "面馬尼拉灣，近黎剎公園"],
["Manila Prince Hotel", "Ermita", "近聯合國大道，經典飯店"]],
spots: { food: ["Binondo 中國城美食", "SM Mall of Asia 餐廳", "Poblacion 夜生活餐酒"], shop: ["SM Mall of Asia", "Greenbelt 馬卡蒂", "Divisoria 平價市場"],
sight: ["Intramuros 王城區", "聖地牙哥堡", "黎剎公園"], kids: ["馬尼拉海洋公園", "Mind Museum", "Star City"], relax: ["馬尼拉灣夕陽", "飯店泳池", "按摩 SPA"]},
airport: "機場計程車／Grab 叫車為主，尖峰塞車嚴重，預留充足時間", currency: "菲律賓披索 PHP，現金與信用卡並用", plug: "美式雙扁腳（A 型），電壓 220V",
weather: "2 月約 24–31°C，乾季炎熱，防曬補水", tip: "注意財物安全，夜間避免偏僻地區；交通塞車預留緩衝"},
NRT: { name: "東京成田", en: "Tokyo", area: "上野／淺草（成田機場進市區首站圈）", transit: "京成電鐵 Skyliner 直達上野，轉 JR／地鐵方便",
hotels: [["三井花園飯店上野", "上野", "近上野站，質感穩定"],
["APA Hotel 京成上野站前", "上野", "Skyliner 出站即達，價格取向"],
["成田東武機場酒店", "成田機場", "紅眼班機／轉機首選，有接駁車"]],
spots: { food: ["上野阿美橫町小吃", "淺草天婦羅老店", "築地場外市場"], shop: ["上野阿美橫町", "銀座", "秋葉原電器街"],
sight: ["淺草寺雷門", "上野公園與博物館", "東京晴空塔"], kids: ["上野動物園", "國立科學博物館", "東京迪士尼（另排一天）"], relax: ["上野公園散步", "淺草隅田川遊船", "錢湯體驗"]},
airport: "Skyliner 約 41 分到上野，或成田特快 N'EX、利木津巴士", currency: "日圓 JPY，Suica／ICOCA 交通卡通用", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 2–10°C，乾冷，羽絨外套＋圍巾", tip: "成田離市區遠，班機時間與進市區交通一起規劃"},
HND: { name: "東京羽田", en: "Tokyo", area: "品川／新宿／蒲田", transit: "京急線、東京單軌電車直達市區，品川轉山手線最順",
hotels: [["品川王子大飯店", "品川", "站前大型飯店，設施齊全"],
["APA Hotel 蒲田站前", "蒲田", "離羽田近，價格取向"],
["羽田機場花園維拉芳泉", "羽田機場", "機場共構，紅眼班機方便"]],
spots: { food: ["新宿思い出橫丁", "澀谷美食街", "豐洲市場"], shop: ["新宿伊勢丹／LUMINE", "澀谷 PARCO", "銀座"],
sight: ["明治神宮", "澀谷十字路口", "東京鐵塔"], kids: ["teamLab Planets", "池袋太陽城水族館", "東京迪士尼（另排一天）"], relax: ["代代木公園", "台場海濱", "溫泉大江戶物語"]},
airport: "京急線約 15 分到品川，單軌電車到濱松町轉山手線", currency: "日圓 JPY，交通卡通用", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 2–10°C，乾冷保暖", tip: "羽田進市區快，適合短天數；熱門景點提早預約"},
KIX: { name: "大阪關西", en: "Osaka", area: "難波／心齋橋／梅田", transit: "南海電鐵直達難波，御堂筋線串連梅田心齋橋",
hotels: [["難波東方飯店", "難波", "道頓堀旁，逛街吃飯最方便"],
["大阪日航酒店", "心齋橋", "站直結，購物核心"],
["阪急龍仕柏酒店", "梅田", "JR 大阪站旁，交通樞紐"]],
spots: { food: ["道頓堀章魚燒／拉麵", "黑門市場", "新世界串炸"], shop: ["心齋橋筋商店街", "梅田百貨群", "美國村"],
sight: ["大阪城公園", "通天閣新世界", "道頓堀固力果招牌"], kids: ["日本環球影城（另排一天）", "海遊館", "樂高樂園探索中心"], relax: ["中之島公園", "空庭溫泉", "天王寺動物園周邊"]},
airport: "南海電鐵 Rapi:t／空港急行到難波，或 JR 關空快速到大阪站", currency: "日圓 JPY，ICOCA 通用", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 2–10°C，乾冷", tip: "環球影城與熱門餐廳春節人潮多，門票快速通關提早買"},
FUK: { name: "福岡", en: "Fukuoka", area: "博多站／天神", transit: "地鐵空港線機場直達博多、天神，市區移動快",
hotels: [["博多都酒店", "博多站", "站前地標，質感好"],
["西鐵Grand飯店", "天神", "天神核心，購物方便"],
["APA Hotel 博多站前", "博多", "價格取向，近車站"]],
spots: { food: ["中洲屋台", "博多拉麵一蘭本店", "柳橋連合市場"], shop: ["天神地下街", "博多運河城", "博多站 AMU PLAZA"],
sight: ["櫛田神社", "大濠公園", "福岡塔"], kids: ["海之中道海濱公園", "福岡市科學館", "麵包超人兒童博物館"], relax: ["大濠公園散步", "太宰府天滿宮半日", "溫泉湯布院（另排）"]},
airport: "地鐵空港線約 5 分到博多、11 分到天神，全日本最方便機場之一", currency: "日圓 JPY", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 3–11°C，偶有寒流", tip: "屋台與熱門拉麵排隊久，避開用餐尖峰"},
CTS: { name: "札幌新千歲", en: "Sapporo", area: "札幌站／大通／薄野", transit: "JR 機場快速到札幌站，地下步道連通大通薄野，冬天不怕雪",
hotels: [["JR Tower 日航酒店札幌", "札幌站", "站直結，景觀與早餐佳"],
["三井花園飯店札幌大通", "大通", "近大通公園，質感穩定"],
["薄野格蘭貝爾酒店", "薄野", "夜生活與美食核心"]],
spots: { food: ["二條市場海鮮丼", "薄野拉麵橫丁", "成吉思汗烤羊肉"], shop: ["狸小路商店街", "札幌站 Stellar Place", "大通地下街"],
sight: ["大通公園電視塔", "北海道神宮", "白色戀人公園"], kids: ["圓山動物園", "白色戀人公園 DIY", "札幌市青少年科學館"], relax: ["定山溪溫泉半日", "藻岩山夜景", "小樽運河一日遊"]},
airport: "JR 機場快速約 37 分到札幌站，雪季預留延誤緩衝", currency: "日圓 JPY", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 -7–0°C，積雪冰滑，雪靴＋保暖三層穿搭", tip: "2 月有雪祭人潮，飯店與餐廳提早訂；路面結冰小心滑倒"},
NGO: { name: "名古屋", en: "Nagoya", area: "名古屋站／榮", transit: "名鐵 μ-SKY 直達名古屋站，東山線到榮購物區",
hotels: [["三井花園飯店名古屋站前", "名古屋站", "近車站，質感穩定"],
["名古屋東急REI酒店", "榮", "榮商圈核心，價格取向"],
["名古屋萬豪酒店", "名古屋站", "站上方地標，景觀佳"]],
spots: { food: ["味噌豬排矢場丼", "蓬萊軒鰻魚飯", "大須商店街小吃"], shop: ["榮商圈百貨", "大須商店街", "名古屋站地下街"],
sight: ["名古屋城", "熱田神宮", "綠洲21"], kids: ["樂高樂園日本（另排一天）", "名古屋港水族館", "豐田產業技術紀念館"], relax: ["德川園", "長島溫泉樂園", "犬山城半日遊"]},
airport: "名鐵 μ-SKY 約 28 分到名古屋站", currency: "日圓 JPY", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 1–10°C，乾冷", tip: "鰻魚飯名店排隊久，提早抽號碼牌"},
OKA: { name: "沖繩", en: "Okinawa", area: "國際通／美榮橋／縣廳前", transit: "單軌電車（Yui Rail）串連機場、國際通、首里",
hotels: [["沖繩那霸凱悅酒店", "國際通", "國際通核心，質感佳"],
["大和ROYNET酒店國際通", "國際通", "逛街吃飯方便，CP 值取向"],
["東橫INN那霸美榮橋站前", "美榮橋", "單軌站旁，價格取向"]],
spots: { food: ["國際通沖繩麵", "第一牧志公設市場", "美國村餐廳"], shop: ["國際通", "DFS 免稅店", "永旺夢樂城沖繩來客夢"],
sight: ["首里城公園", "波上宮", "萬座毛"], kids: ["美麗海水族館（另排一天）", "DMM 水族館", "沖繩兒童王國"], relax: ["瀨長島夕陽", "古宇利島一日遊", "飯店泳池"]},
airport: "單軌電車約 15 分到縣廳前／美榮橋，自駕取車也方便", currency: "日圓 JPY", plug: "美式雙扁腳（A 型），電壓 100V",
weather: "2 月約 15–20°C，海風涼，薄外套；下水偏冷", tip: "北部景點距離遠，租車或一日遊巴士提早訂；國際駕照先辦"},
ICN: { name: "首爾仁川", en: "Seoul", area: "明洞／弘大／東大門", transit: "機場鐵路 AREX 直達首爾站，轉地鐵到明洞弘大",
hotels: [["首爾明洞樂天城市酒店", "明洞", "近明洞站，購物核心"],
["L7 弘大酒店", "弘大", "年輕商圈，夜生活豐富"],
["索拉利亞西鐵酒店明洞", "明洞", "日系服務，房間整潔"]],
spots: { food: ["明洞小吃街", "廣藏市場", "弘大烤肉"], shop: ["明洞商圈", "弘大商圈", "東大門批發商場"],
sight: ["景福宮韓服體驗", "北村韓屋村", "N 首爾塔"], kids: ["樂天世界（另排一天）", "COEX 水族館", "首爾兒童大公園"], relax: ["漢江公園", "汗蒸幕體驗", "清溪川散步"]},
airport: "AREX 直達車約 43 分到首爾站，或機場巴士直達明洞弘大", currency: "韓元 KRW，T-money 卡通用", plug: "歐式雙圓腳（C/F 型），需轉接頭，電壓 220V",
weather: "2 月約 -6–4°C，寒冷乾燥，羽絨＋暖暖包", tip: "春節（農曆新年）部分店家休息，熱門餐廳提早確認"},
PUS: { name: "釜山", en: "Busan", area: "西面／南浦洞／海雲台", transit: "地鐵 1、2 號線串連西面南浦海雲台",
hotels: [["釜山西面樂天酒店", "西面", "交通樞紐，百貨共構"],
["海雲台格蘭朝鮮酒店", "海雲台", "海景房，度假感"],
["斯坦福酒店釜山", "南浦洞", "近札嘎其市場與 BIFF 廣場"]],
spots: { food: ["札嘎其市場海鮮", "西面豬肉湯飯", "BIFF 廣場小吃"], shop: ["西面商圈", "南浦洞光復路", "新世界百貨 Centum City"],
sight: ["甘川洞文化村", "海東龍宮寺", "廣安大橋夜景"], kids: ["釜山水族館", "樂天世界釜山（另排）", "松島海上纜車"], relax: ["海雲台海灘散步", "SPA LAND 汗蒸幕", "青沙浦天空步道"]},
airport: "機場輕軌轉地鐵到西面，或機場巴士到海雲台", currency: "韓元 KRW，T-money 通用", plug: "歐式雙圓腳（C/F 型），需轉接頭，電壓 220V",
weather: "2 月約 0–10°C，海風冷", tip: "海雲台離機場較遠，班機早晚班建議住西面"},
SIN: { name: "新加坡", en: "Singapore", area: "烏節路／牛車水／濱海灣", transit: "地鐵 MRT 覆蓋完整，牛車水與烏節轉乘方便",
hotels: [["Hotel Boss", "勞明達", "近地鐵，房型多，CP 值取向"],
["牛車水豪亞酒店", "牛車水", "近地鐵與美食街"],
["烏節 YOTEL", "烏節路", "設計感，購物核心"]],
spots: { food: ["老巴剎沙嗲", "牛車水熟食中心", "天天海南雞飯（麥士威）"], shop: ["烏節路百貨", "濱海灣金沙購物中心", "哈芝巷"],
sight: ["濱海灣花園超級樹", "魚尾獅公園", "聖淘沙"], kids: ["新加坡環球影城（另排一天）", "新加坡動物園", "S.E.A. 海洋館"], relax: ["濱海灣夜景", "植物園", "克拉碼頭河畔"]},
airport: "地鐵 MRT 約 30–40 分到市區，或計程車／Grab", currency: "新加坡幣 SGD，刷卡普及", plug: "英式三腳插座（G 型），需轉接頭",
weather: "2 月約 25–32°C，濕熱午後陣雨，帶傘", tip: "入境需填 SG Arrival Card；口香糖與電子菸規定嚴格"},
KUL: { name: "吉隆坡", en: "Kuala Lumpur", area: "武吉免登／KLCC 雙子塔", transit: "MRT、單軌電車串連武吉免登與 KLCC",
hotels: [["武吉免登千禧大酒店", "武吉免登", "柏威年對面，購物核心"],
["Pavilion Hotel Kuala Lumpur", "武吉免登", "商場共構，質感佳"],
["吉隆坡文華東方酒店", "KLCC", "雙子塔旁，景觀佳"]],
spots: { food: ["亞羅街夜市", "茨廠街美食", "肉骨茶名店"], shop: ["柏威年廣場", "KLCC 陽光廣場", "茨廠街"],
sight: ["雙子塔 KLCC", "黑風洞", "獨立廣場"], kids: ["雙威水上樂園（另排一天）", "吉隆坡飛禽公園", "國油科學探索中心"], relax: ["KLCC 公園", "按摩 SPA", "雲頂高原一日遊"]},
airport: "KLIA Ekspres 約 28 分到 KL Sentral 再轉乘，或 Grab 叫車", currency: "馬來西亞令吉 MYR", plug: "英式三腳插座（G 型），需轉接頭",
weather: "2 月約 24–33°C，濕熱陣雨", tip: "機場離市區遠，預留交通時間；夜市注意財物"},
};
const AIRPORTS = Object.keys(CITIES);

const ROUTE_DATES = {
HKG: ["2027-02-08", "2027-02-12"], MFM: ["2027-02-09", "2027-02-13"],
MNL: ["2027-02-09", "2027-02-12"], OKA: ["2027-02-10", "2027-02-14"],
};
const routeDates = code => ROUTE_DATES[code] || ["2027-02-08", "2027-02-12"];
const parseDate = s => { const [y, m, d] = String(s || "").split("-").map(Number); return (y && m && d)? new Date(y, m - 1, d): null;};
const nightsBetween = (a, b) => { const x = parseDate(a), y = parseDate(b); return (x && y)? Math.round((y - x) / 86400000): NaN;};
const weekdayZh = s => { const d = parseDate(s); return d? "週" + "日一二三四五六"[d.getDay()]: "";};
const yymmdd = s => String(s || "").replaceAll("-", "").slice(2);

function hotelLinks(cityName, checkin, checkout, guests, rooms) {
const q = encodeURIComponent(cityName);
return [
["Agoda 查價", `https://www.agoda.com/zh-tw/search?textToSearch=${q}&checkIn=${checkin}&checkOut=${checkout}&rooms=${rooms}&adults=${guests}`],
["Booking.com 查價", `https://www.booking.com/searchresults.zh-tw.html?ss=${q}&checkin=${checkin}&checkout=${checkout}&group_adults=${guests}&no_rooms=${rooms}`],
["Trip.com 查價", `https://tw.trip.com/hotels/list?searchWord=${q}&checkin=${checkin}&checkout=${checkout}&adult=${guests}&crn=${rooms}`],
];
}

function flightLinks(code, cityName, depart, ret, people, bags) {
const links = [];
// 一律依使用者選的日期/人數即時產生 tfs；無機場代碼時不給 Google Flights
// 連結（給了也會跳錯日期），呼叫端會標示需補機場代碼。
const gf = googleFlightsCustomUrl(code, depart, ret, people, bags);
if (gf) links.push(["Google Flights 查價", gf]);
if (/^[A-Z]{3}$/.test(code)) {
links.push(["Skyscanner 查價", `https://www.skyscanner.com.tw/transport/flights/tpe/${code.toLowerCase()}/${yymmdd(depart)}/${yymmdd(ret)}/?adults=${people}&adultsv2=${people}&cabinclass=economy&currency=TWD&locale=zh-TW`]);
links.push(["Trip.com 機票", `https://tw.trip.com/flights/showfarefirst?dcity=tpe&acity=${code.toLowerCase()}&ddate=${depart}&rdate=${ret}&triptype=rt&class=y&quantity=${people}&searchboxarg=t&locale=zh-TW&curr=TWD`]);
}
return links;
}

const linkRow = links => `<div class="link-row">${links.map(([t, u]) => `<a class="source-link" href="${u}" target="_blank" rel="noopener">${t} ↗</a>`).join("")}</div>`;

function renderHotels() {
const code = document.getElementById("hotel-city").value;
const custom = document.getElementById("hotel-custom-city").value.trim();
const city = CITIES[code] || CITIES.HKG;
const checkin = document.getElementById("hotel-checkin").value;
const checkout = document.getElementById("hotel-checkout").value;
const guests = document.getElementById("hotel-guests").value;
const rooms = document.getElementById("hotel-rooms").value;
const nights = nightsBetween(checkin, checkout);
document.getElementById("hotel-nights").textContent =
nights > 0? `${nights} 晚・${guests} 人・${rooms} 間`: "⚠️ 退房日期要晚於入住日期";
const links = hotelLinks(custom || city.en, checkin, checkout, guests, rooms);
if (custom) {
document.getElementById("hotel-cards").innerHTML = `
<article class="card hotel-area">
<div class="city">🏨 ${esc(custom)}</div>
<p class="hotel-note">自填城市：建議住市區近地鐵／主要車站步行圈，評分 8 分以上、含稅含費比價。</p>
<div class="price none">價格即時查</div>
<div class="price-sub">${esc(checkin)}（${weekdayZh(checkin)}）入住／${esc(checkout)}（${weekdayZh(checkout)}）退房・${nights > 0? nights + " 晚": ""}・${guests} 人・${rooms} 間</div>
${linkRow(links)}
</article>`;
return;
}
document.getElementById("hotel-cards").innerHTML =
`<article class="card hotel-area">
<div class="city">📍 建議住宿區域</div>
<p class="hotel-note"><b>${esc(city.area)}</b></p>
<p class="hotel-note">${esc(city.transit)}</p>
<p class="hotel-note">挑選原則：近地鐵／輕軌步行圈、評分 8 分以上、含稅含費比價。飯店價格不自動更新，點連結即時查。</p>
${linkRow(links)}
</article>` +
city.hotels.map(([name, area, note, known]) => `
<article class="card">
<div class="card-top"><div class="city">${esc(name)}</div><span class="code">${esc(area)}</span></div>
<p class="hotel-note">${esc(note)}</p>
<div class="price ${known? "": "none"}">${known? esc(known): "價格待深查"}</div>
<div class="price-sub">${esc(checkin)}（${weekdayZh(checkin)}）入住／${esc(checkout)}（${weekdayZh(checkout)}）退房・${nights > 0? nights + " 晚": ""}・${guests} 人・${rooms} 間，請點下方連結即時查價</div>
${linkRow(links)}
</article>`).join("");
}

function latestFlightPrice(code) {
if (!DATA) return null;
const route = (DATA.routes || []).find(r => r.airport === code);
if (!route) return null;
const st = (DATA.route_state || {})[route.key] || {};
return st.latest_price!= null? { route, price: st.latest_price}: { route, price: null};
}

const BUDGET_TEXT = {
save: "省錢優先：住近地鐵的商務旅館、早餐在地小吃、景點以免費／步行圈為主，購物先列清單比價",
mid: "舒適均衡：4 星左右飯店、一餐代表性名店、熱門景點門票先買好，留半天彈性逛街",
lux: "享受升級：景觀房／高樓層、名店訂位、包車或一日遊、SPA 與下午茶排進行程",
};

const GENERIC_CITY = {
area: "市區近地鐵／主要車站步行圈", transit: "以大眾運輸可達、步行圈生活機能完整為優先",
spots: { food: ["在地市場美食", "人氣餐廳街", "夜市小吃"], shop: ["市中心百貨商圈", "在地市集", "伴手禮名店"],
sight: ["城市地標", "歷史街區", "觀景台夜景"], kids: ["水族館／動物園", "親子博物館", "主題樂園（另排一天）"],
relax: ["河濱／海濱散步", "城市公園", "按摩 SPA"]},
airport: "機場快線／巴士／叫車進市區，出發前確認班次與時間", currency: "當地貨幣，出發前確認匯率與刷卡普及度",
plug: "出發前確認插座型式與電壓，帶萬用轉接頭", weather: "出發前一週查當地天氣再決定衣物",
tip: "熱門餐廳與景點提早訂位購票",
};

function buildPlanText() {
const code = document.getElementById("plan-city").value;
const custom = document.getElementById("plan-custom-city").value.trim();
const city = custom? {...GENERIC_CITY, name: custom, en: custom}: (CITIES[code] || CITIES.HKG);
const depart = document.getElementById("plan-depart").value;
const ret = document.getElementById("plan-return").value;
const nights = nightsBetween(depart, ret);
const days = nights > 0? nights + 1: 0;
const people = Number(document.getElementById("plan-people").value);
const rooms = document.getElementById("plan-rooms").value;
const budget = document.getElementById("plan-budget").value;
const interests = [...document.querySelectorAll(".interests input:checked")].map(i => i.value);
const use = interests.length? interests: ["sight", "food"];
if (!days) return "⚠️ 回程日期要晚於出發日期，請調整日期再產生行程。";
const pool = [];
use.forEach(k => (city.spots[k] || []).forEach(s => pool.push(s)));
const rotate = (arr, i) => arr.length? arr[((i % arr.length) + arr.length) % arr.length]: "自由活動";
const lines = [];
lines.push(`🗺️ ${city.name} ${days} 天 ${nights} 夜行程（${people} 位大人・${rooms} 間房）`);
lines.push(`日期：${depart}（${weekdayZh(depart)}）出發／${ret}（${weekdayZh(ret)}）回程`);
lines.push(`預算風格：${BUDGET_TEXT[budget]}`);
const inPeak = depart <= "2027-02-14" && ret >= "2027-02-03";
if (inPeak) lines.push("旺季提醒：這段日期落在 2027 春節窗口（02-05 除夕、02-06 春節），機票飯店價格偏高，熱門餐廳景點提早訂。");
if (!custom) {
const flight = latestFlightPrice(code);
const monitored = routeDates(code);
const sameDates = depart === monitored[0] && ret === monitored[1];
if (flight && flight.price!= null) {
const est = Math.round(flight.price / 2 * people);
lines.push(`機票${sameDates? "": "參考價"}：雷達最新價桃園直飛${city.name}（監控日期 ${flight.route.depart_date} 去／${flight.route.return_date} 回）2 人來回 ${fmt(flight.price)}` +
(people!== 2? `；${people} 人約 ${fmt(est)}（依 2 人價換算估算，實際需另行查價確認）`: "") +
(sameDates? "": "。你選的日期不同，實際票價請點下方連結即時查") + "。訂票前確認託運行李額度。");
} else {
lines.push(`機票參考：雷達尚無${city.name}最新價格，請看機票雷達分頁或點連結即時查價。`);
}
} else {
lines.push("機票：自填城市不在雷達監控內，請點下方連結即時查價。");
}
lines.push(`住宿：${city.area}（${city.transit}），${people} 人 ${rooms} 間、${nights} 晚，飯店價格點連結即時查（不自動更新）。`);
lines.push(`機場交通：${city.airport}`);
lines.push("");
for (let d = 1; d <= days; d++) {
lines.push(``);
if (d === 1) {
lines.push(` 上午／抵達：桃園出發前往${city.name}，${city.airport}，先到飯店寄放行李`);
lines.push(` 下午：${rotate(pool, 0)}，熟悉飯店周邊與交通卡`);
lines.push(` 晚上：${rotate(city.spots.food, 1)}，早點休息`);
} else if (d === days) {
lines.push(` 上午：${rotate(pool, d)}，飯店早餐後退房寄行李`);
lines.push(` 下午：${rotate(city.spots.shop, d)}，伴手禮最後採買`);
lines.push(` 晚上：前往機場返台，國際線建議起飛前 2.5–3 小時抵達`);
} else {
lines.push(` 上午：${rotate(pool, d)}`);
lines.push(` 下午：${rotate(pool, d + 1)}`);
lines.push(` 晚上：${rotate(city.spots.food, d)}${use.includes("shop")? "＋" + rotate(city.spots.shop, d): ""}`);
}
}
lines.push("");
lines.push("⚠️ 注意事項");
lines.push("・入境／簽證：出發前自行確認護照效期（建議 6 個月以上）與該國入境規定");
lines.push(`・貨幣：${city.currency}`);
lines.push(`・插座：${city.plug}`);
lines.push(`・天氣：${city.weather}`);
lines.push(`・在地提醒：${city.tip}`);
lines.push("・春節旺季：熱門餐廳、景點門票、機場接送提早預訂；機票確認託運與退改規則");
lines.push("・保險與網路：旅遊平安險＋不便險、eSIM 或漫遊先開通，重要文件拍照備份");
lines.push("");
lines.push("🎒 打包清單");
lines.push("護照、錢包與信用卡、手機充電線與轉接頭、行動電源（隨身）、換洗衣物、盥洗用品、常備藥、雨傘、購物袋、伴手禮空間（行李箱留空位）");
lines.push("");
lines.push("🔗 查價連結（帶入你的日期／人數／房間數）");
const planCode = custom? ((custom.toUpperCase().match(/\b([A-Z]{3})\b/) || [])[1] || ""): code;
flightLinks(planCode, city.en, depart, ret, people).forEach(([t, u]) => lines.push(`・${t}：${u}`));
if (!/^[A-Z]{3}$/.test(planCode)) lines.push("・機票連結：自填城市未附機場代碼（例如「曼谷 BKK」），補上代碼才能產生 Google Flights／Skyscanner／Trip.com 連結");
hotelLinks(city.en, depart, ret, people, rooms).forEach(([t, u]) => lines.push(`・飯店 ${t}：${u}`));
lines.push("（行程為模板產生、非即時查價；價格以訂票／訂房網站即時顯示為準）");
return lines.join("\n");
}

function planLinkGroups() {
const code = document.getElementById("plan-city").value;
const custom = document.getElementById("plan-custom-city").value.trim();
const city = custom? {...GENERIC_CITY, name: custom, en: custom}: (CITIES[code] || CITIES.HKG);
const depart = document.getElementById("plan-depart").value;
const ret = document.getElementById("plan-return").value;
const people = Number(document.getElementById("plan-people").value);
const rooms = document.getElementById("plan-rooms").value;
const planCode = custom? ((custom.toUpperCase().match(/\b([A-Z]{3})\b/) || [])[1] || ""): code;
return [
["✈️ 機票查價", flightLinks(planCode, city.en, depart, ret, people)],
["🏨 飯店查價", hotelLinks(city.en, depart, ret, people, rooms)],
];
}

function renderPlan() {
const depart = document.getElementById("plan-depart").value;
const ret = document.getElementById("plan-return").value;
const nights = nightsBetween(depart, ret);
document.getElementById("plan-nights").textContent =
nights > 0? `${nights + 1} 天 ${nights} 夜`: "⚠️ 回程要晚於出發";
const text = buildPlanText();
const box = document.getElementById("plan-result");
box.hidden = false;
/* 畫面版：拿掉純文字長 URL，改渲染可點擊按鈕；複製版保留完整 URL（box.dataset.text） */
const displayText = text.split("\n").filter(line =>
!line.startsWith("🔗 查價連結") && !/：https?:\/\//.test(line)).join("\n").trimEnd();
const linksHtml = nights > 0? `<div class="plan-links">
<h3>🔗 查價連結（帶入你的日期／人數／房間數，點按鈕直接查）</h3>` +
planLinkGroups().map(([title, links]) =>
`<p class="hotel-note"><b>${title}</b></p><div class="check-links">` +
(links.length? links.map(([t, u]) =>
`<a class="check-link" href="${esc(u)}" target="_blank" rel="noopener">${esc(t)} ↗</a>`).join("")
: `<span class="hint">⚠️ 自填城市未附機場代碼（例如「曼谷 BKK」），補上代碼才能產生機票連結</span>`) +
`</div>`).join("") + `</div>`: "";
box.innerHTML = `<h2>你的行程</h2><pre class="plan-text">${esc(displayText)}</pre>${linksHtml}
<p class="hint">想調整日期、人數、房間、興趣或預算，改上方選項再按一次「產生行程」即可。景點票價與營業時間請出發前確認。按「複製行程文字」複製的版本會附完整查價網址，方便分享。</p>`;
box.dataset.text = text;
}

/* ===== 我的監控清單（localStorage，每位訪客各自保存） ===== */
const WATCH_KEY = "flightRadarWatchlistV1";
const loadWatch = () => { try { return JSON.parse(localStorage.getItem(WATCH_KEY)) || [];} catch { return [];}};
const saveWatch = list => { try { localStorage.setItem(WATCH_KEY, JSON.stringify(list));} catch {}};

function renderWatch() {
const list = loadWatch();
const depart = document.getElementById("watch-depart").value;
const ret = document.getElementById("watch-return").value;
const nights = nightsBetween(depart, ret);
document.getElementById("watch-nights").textContent =
nights > 0? `${nights + 1} 天 ${nights} 夜`: "⚠️ 回程要晚於出發";
document.getElementById("watch-cards").innerHTML = list.length? list.map((w, i) => {
const n = nightsBetween(w.depart, w.ret);
const fl = flightLinks(w.code, w.en, w.depart, w.ret, w.people, w.bags);
const hl = hotelLinks(w.en, w.depart, w.ret, w.people, w.rooms);
return `<article class="card">
<div class="card-top"><div class="city">⭐ ${esc(w.name)}</div><span class="code">${esc(w.code || "自訂")}</span></div>
<p class="hotel-note">${esc(w.depart)}（${weekdayZh(w.depart)}）去／${esc(w.ret)}（${weekdayZh(w.ret)}）回・${n > 0? (n + 1) + " 天 " + n + " 夜": ""}・${w.people} 人・${w.rooms} 間房・${Number(w.bags ?? 1) === 0 ? "不含託運" : "每人託運 " + (w.bags ?? 1) + " 件"}</p>
${w.note? `<p class="hotel-note">備註：${esc(w.note)}</p>`: ""}
<p class="hotel-note">✈️ 機票（即時查價）</p>${fl.length? linkRow(fl): `<p class="hotel-note">⚠️ 未附機場代碼，無法產生機票連結；刪除後以「城市＋代碼」（例如「曼谷 BKK」）重新新增即可。</p>`}
<p class="hotel-note">🏨 飯店（即時查價）</p>${linkRow(hl)}
<div class="link-row"><button class="primary checknow" data-watch-check="${i}">🔍 立即查價</button><button data-watch-copy="${i}">📋 複製深查請求</button><button class="danger" data-watch-del="${i}">刪除這筆</button></div>
<div id="watch-check-panel-${i}" class="check-panel" hidden></div>
</article>`;
}).join(""): `<p class="hint">清單是空的。用上方表單新增你的第一筆自訂監控（存在這台裝置的瀏覽器，朋友各自保存）。</p>`;
}

function addWatch() {
const code = document.getElementById("watch-city").value;
const custom = document.getElementById("watch-custom-city").value.trim();
const depart = document.getElementById("watch-depart").value;
const ret = document.getElementById("watch-return").value;
const msg = document.getElementById("watch-msg");
if (!(nightsBetween(depart, ret) > 0)) { msg.textContent = "⚠️ 回程日期要晚於出發日期"; return;}
const codeMatch = custom.toUpperCase().match(/\b([A-Z]{3})\b/);
const item = custom
? { code: codeMatch? codeMatch[1]: "", name: custom, en: custom.replace(/\b[A-Z]{3}\b/i, "").trim() || custom,
depart, ret, people: document.getElementById("watch-people").value,
rooms: document.getElementById("watch-rooms").value, bags: document.getElementById("watch-bags").value, note: document.getElementById("watch-note").value.trim()}
: { code: CITIES[code]? code: "HKG", name: (CITIES[code]||CITIES.HKG).name, en: (CITIES[code]||CITIES.HKG).en,
depart, ret, people: document.getElementById("watch-people").value,
rooms: document.getElementById("watch-rooms").value, bags: document.getElementById("watch-bags").value, note: document.getElementById("watch-note").value.trim()};
const list = loadWatch();
list.unshift(item);
saveWatch(list);
renderWatch();
msg.textContent = `已新增：${item.name} ${depart} 去／${ret} 回（存在這台裝置的瀏覽器）`;
}


/* ===== 立即查價＋複製深查請求（公開頁：一鍵開查價連結，無法叫 Muse） ===== */
function bundleLink(nameZh) {
return ["Trip.com 機加酒（進站選日期）",
`https://tw.trip.com/hot/package/${encodeURIComponent(nameZh + "機加酒")}.html`];
}
function collectCheckLinks(c) {
const groups = [];
const fl = flightLinks(c.code, c.en, c.depart, c.ret, c.people, c.bags);
groups.push(["✈️ 機票", fl.length? fl:
[["⚠️ 未附機場代碼，補上如「曼谷 BKK」才能產生機票連結", ""]]]);
groups.push(["🏨 飯店", hotelLinks(c.en, c.depart, c.ret, c.people, c.rooms)]);
groups.push(["🎒 機加酒套裝", [bundleLink(c.name)]]);
return groups;
}
function renderCheckPanel(panel, c) {
if (!panel) return;
const groups = collectCheckLinks(c);
const n = nightsBetween(c.depart, c.ret);
panel.hidden = false;
panel.innerHTML = `<h3>🔍 立即查價：${esc(c.name)}${c.code? " " + esc(c.code): ""}</h3>
<p class="hint">${esc(c.depart)}（${weekdayZh(c.depart)}）去／${esc(c.ret)}（${weekdayZh(c.ret)}）回・${n > 0? (n + 1) + " 天 " + n + " 夜": ""}・${c.people} 人・${c.rooms} 間房。點下方連結到各網站看即時價格（新分頁開啟）；瀏覽器可能擋一次多開，逐一點最穩。</p>` +
groups.map(([title, links]) => `<p class="hotel-note"><b>${title}</b></p><div class="check-links">${
links.map(([t, u]) => u? `<a class="check-link" href="${u}" target="_blank" rel="noopener">${t} ↗</a>`
: `<span class="hint">${t}</span>`).join("")}</div>`).join("") +
`<div class="form-row"><button class="primary" data-check-openall>全部開啟（可能被瀏覽器擋）</button><span class="hint" data-check-openmsg></span></div>`;
const btn = panel.querySelector("[data-check-openall]");
if (btn) btn.addEventListener("click", () => {
let opened = 0, total = 0;
groups.forEach(([, links]) => links.forEach(([, u]) => {
if (!u) return; total++;
if (window.open(u, "_blank", "noopener")) opened++;
}));
const msg = panel.querySelector("[data-check-openmsg]");
if (msg) msg.textContent = opened === total? `已開啟 ${opened} 個查價分頁`
: `開啟了 ${opened}/${total} 個，其餘被瀏覽器擋下，請逐一點上方連結`;
});
panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function deepCheckRequestText(c) {
const n = nightsBetween(c.depart, c.ret);
return `請幫我深查比價（只查價、不下單）：
目的地：桃園 TPE 直飛 ${c.name}${c.code? "（" + c.code + "）": ""}
日期：${c.depart}（${weekdayZh(c.depart)}）去、${c.ret}（${weekdayZh(c.ret)}）回${n > 0? "，" + (n + 1) + " 天 " + n + " 夜": ""}
人數／房間：${c.people} 位大人、${c.rooms} 間房
請查三種並比較：(1) 單獨機票（標航空公司、航班時間、含不含託運）；(2) 單獨飯店（市區近地鐵／輕軌、評分 8 分以上、含稅含費總價、取消政策、剩餘房數）；(3) 機加酒套裝（與同日期同飯店同房型的分開訂比較哪個便宜）。
回報請附每個價格的來源網站、查價時間與可點擊查價連結，查不到的老實標，不要編價格。`;
}
async function copyDeepCheckRequest(c, msgEl) {
const text = deepCheckRequestText(c);
try { await navigator.clipboard.writeText(text);
if (msgEl) msgEl.textContent = "已複製深查請求，貼給 Muse 或傳給站主即可";}
catch { if (msgEl) msgEl.textContent = "複製失敗，請手動複製：" + text; }
}
function condFromForm(cityId, customId, fromId, toId, peopleId, roomsId, bagsId) {
const code0 = document.getElementById(cityId).value;
const custom = document.getElementById(customId).value.trim();
const city = CITIES[code0] || CITIES.HKG;
const m = custom.toUpperCase().match(/\b([A-Z]{3})\b/);
return custom
? { code: m? m[1]: "", name: custom.replace(/\b[A-Z]{3}\b/i, "").trim() || custom,
en: custom.replace(/\b[A-Z]{3}\b/i, "").trim() || custom,
depart: document.getElementById(fromId).value, ret: document.getElementById(toId).value,
people: document.getElementById(peopleId).value, rooms: document.getElementById(roomsId).value,
bags: bagsId ? document.getElementById(bagsId).value : 1 }
: { code: CITIES[code0]? code0: "HKG", name: city.name, en: city.en,
depart: document.getElementById(fromId).value, ret: document.getElementById(toId).value,
people: document.getElementById(peopleId).value, rooms: document.getElementById(roomsId).value,
bags: bagsId ? document.getElementById(bagsId).value : 1 };
}
function bindCheckNow(btnId, copyId, panelId, msgId, args) {
const btn = document.getElementById(btnId), copy = document.getElementById(copyId);
if (btn) btn.addEventListener("click", () => {
const c = condFromForm(...args);
const msg = document.getElementById(msgId);
if (!(nightsBetween(c.depart, c.ret) > 0)) { if (msg) msg.textContent = "⚠️ 回程／退房日期要晚於出發／入住日期"; return; }
if (msg) msg.textContent = "";
renderCheckPanel(document.getElementById(panelId), c);
});
if (copy) copy.addEventListener("click", () =>
copyDeepCheckRequest(condFromForm(...args), document.getElementById(msgId)));
}

function fillSelect(id, from, to, def, suffix) {
const el = document.getElementById(id);
el.innerHTML = Array.from({ length: to - from + 1}, (_, i) => from + i)
.map(n => `<option value="${n}"${n === def? " selected": ""}>${n} ${suffix}</option>`).join("");
}

function initTravel() {
const options = AIRPORTS.map(c => `<option value="${c}">${CITIES[c].name} ${c}</option>`).join("");
["hotel-city", "plan-city", "watch-city"].forEach(id => document.getElementById(id).innerHTML = options);
fillSelect("hotel-guests", 1, 8, 2, "人"); fillSelect("hotel-rooms", 1, 4, 1, "間");
fillSelect("plan-people", 1, 8, 2, "位大人"); fillSelect("plan-rooms", 1, 4, 1, "間");
fillSelect("watch-people", 1, 8, 2, "人"); fillSelect("watch-rooms", 1, 4, 1, "間");
// 分頁綁定已移到檔案最前面獨立執行
// 選目的地時帶入監控日期當預設，之後可自由改
const syncDates = (cityId, fromId, toId, after) => {
document.getElementById(cityId).addEventListener("change", () => {
const [d1, d2] = routeDates(document.getElementById(cityId).value);
document.getElementById(fromId).value = d1;
document.getElementById(toId).value = d2;
if (after) after();
});
};
syncDates("hotel-city", "hotel-checkin", "hotel-checkout", renderHotels);
syncDates("plan-city", "plan-depart", "plan-return", () => {
const n = nightsBetween(document.getElementById("plan-depart").value, document.getElementById("plan-return").value);
document.getElementById("plan-nights").textContent = n > 0? `${n + 1} 天 ${n} 夜`: "";
});
syncDates("watch-city", "watch-depart", "watch-return", renderWatch);
["hotel-checkin", "hotel-checkout", "hotel-guests", "hotel-rooms", "hotel-custom-city"].forEach(id =>
document.getElementById(id).addEventListener("change", renderHotels));
document.getElementById("hotel-custom-city").addEventListener("input", renderHotels);
["plan-depart", "plan-return"].forEach(id =>
document.getElementById(id).addEventListener("change", () => {
const n = nightsBetween(document.getElementById("plan-depart").value, document.getElementById("plan-return").value);
document.getElementById("plan-nights").textContent = n > 0? `${n + 1} 天 ${n} 夜`: "⚠️ 回程要晚於出發";
}));
document.getElementById("plan-generate").addEventListener("click", renderPlan);
document.getElementById("plan-copy").addEventListener("click", async () => {
if (document.getElementById("plan-result").hidden) renderPlan();
const text = document.getElementById("plan-result").dataset.text || "";
const msg = document.getElementById("plan-copy-msg");
try { await navigator.clipboard.writeText(text); msg.textContent = "已複製，可貼到 LINE／記事本分享";}
catch { msg.textContent = "複製失敗，請長按行程文字手動複製";}
});
["watch-depart", "watch-return"].forEach(id =>
document.getElementById(id).addEventListener("change", renderWatch));
document.getElementById("watch-add").addEventListener("click", addWatch);
document.getElementById("watch-cards").addEventListener("click", e => {
const ds = e.target.dataset || {};
if (ds.watchCheck != null || ds.watchCopy != null) {
const w = loadWatch()[Number(ds.watchCheck != null? ds.watchCheck: ds.watchCopy)];
if (!w) return;
const c = { code: w.code, name: w.name, en: w.en, depart: w.depart, ret: w.ret, people: w.people, rooms: w.rooms };
if (ds.watchCheck != null)
renderCheckPanel(document.getElementById("watch-check-panel-" + ds.watchCheck), c);
else copyDeepCheckRequest(c, document.getElementById("watch-check-msg"));
return;
}
const idx = ds.watchDel;
if (idx == null) return;
const list = loadWatch();
list.splice(Number(idx), 1);
saveWatch(list);
renderWatch();
});
try { bindCheckNow("hotel-checknow", "hotel-copy-request", "hotel-check-panel", "hotel-check-msg",
["hotel-city", "hotel-custom-city", "hotel-checkin", "hotel-checkout", "hotel-guests", "hotel-rooms"]); } catch(e){ console.error(e); }
try { bindCheckNow("plan-checknow", "plan-copy-request", "plan-check-panel", "plan-check-msg",
["plan-city", "plan-custom-city", "plan-depart", "plan-return", "plan-people", "plan-rooms"]); } catch(e){ console.error(e); }
try { bindCheckNow("watch-checknow", "watch-copy-request", "watch-check-panel", "watch-check-msg",
["watch-city", "watch-custom-city", "watch-depart", "watch-return", "watch-people", "watch-rooms", "watch-bags"]); } catch(e){ console.error(e); }
try { renderHotels(); } catch(e){ console.error(e); }
try { renderWatch(); } catch(e){ console.error(e); }
}
try { initTravel(); } catch(e){ console.error('initTravel', e); }

// 表單預設日期：永遠是約 5 週後，不再寫死過期日期
(function initDefaultDates() {
  const fmtD = d => d.toISOString().slice(0, 10);
  const dep = new Date(Date.now() + 35 * 86400000);
  const ret = new Date(Date.now() + 39 * 86400000);
  document.querySelectorAll('input[type="date"]').forEach(el => {
    if (/depart|checkin/.test(el.id)) el.value = fmtD(dep);
    if (/return|checkout/.test(el.id)) el.value = fmtD(ret);
  });
})();
