// LINE 前門 Worker：秒回、問答、快取、觸發 GitHub Actions 查價。
// Secrets: LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, GITHUB_TOKEN
// Vars: GITHUB_REPO (owner/repo), MONITOR_DATA_URL
// KV binding: STATE (對話狀態 + 快取 + 限流)
import { resolvePlace, AIRPORT_NAMES } from "./airports.js";

const CACHE_TTL_MS = 6 * 3600 * 1000;
const DAILY_QUERY_LIMIT = 20;

async function verifySignature(req, body, secret) {
  const sig = req.headers.get("x-line-signature") || "";
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  const expected = btoa(String.fromCharCode(...new Uint8Array(mac)));
  return sig === expected;
}

async function lineReply(env, replyToken, messages) {
  const r = await fetch("https://api.line.me/v2/bot/message/reply", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.LINE_CHANNEL_ACCESS_TOKEN}`,
               "Content-Type": "application/json" },
    body: JSON.stringify({ replyToken, messages }),
  });
  console.log("line reply", r.status);
  return r.status;
}
async function linePush(env, to, messages) {
  const r = await fetch("https://api.line.me/v2/bot/message/push", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.LINE_CHANNEL_ACCESS_TOKEN}`,
               "Content-Type": "application/json" },
    body: JSON.stringify({ to, messages }),
  });
  console.log("line push", r.status);
}

function quick(text, options) {
  return { type: "text", text,
    quickReply: { items: options.slice(0, 13).map(o => ({
      type: "action", action: { type: "message", label: o.slice(0, 20), text: o } })) } };
}
const textMsg = text => ({ type: "text", text });

export function cacheKey(q) {
  return `cache:${q.origin}-${q.dest}-${q.depart}-${q.ret}-${q.adults}-${q.children || 0}-${q.bags}-${q.package ? "pkg" : "flt"}`;
}

async function dispatchQuery(env, q, targetId) {
  // 觸發 GitHub Actions custom-query workflow，查完由 Actions 推播回 LINE
  const resp = await fetch(
    `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/custom-query.yml/dispatches`,
    { method: "POST",
      headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`,
                 Accept: "application/vnd.github+json",
                 "User-Agent": "flight-line-worker" },
      body: JSON.stringify({ ref: "main", inputs: {
        origin: q.origin, destination: q.dest, depart_date: q.depart,
        return_date: q.ret, adults: String(q.adults), children: String(q.children || 0), bags: String(q.bags), oneway: q.oneway ? "1" : "0",
        package: q.package ? "1" : "0", line_target_id: targetId } }) });
  return resp.status === 204;
}

const POPULAR = ["東京", "大阪", "沖繩", "首爾", "曼谷", "新加坡", "香港", "福岡"];

async function handleEvent(env, ev) {
  if (ev.type !== "message" || ev.message.type !== "text") return;
  const userText = ev.message.text.trim();
  const targetId = ev.source.groupId || ev.source.roomId || ev.source.userId;
  const stateKey = `conv:${targetId}:${ev.source.userId || ""}`;
  const reply = async msgs => {
    const status = await lineReply(env, ev.replyToken, msgs);
    if (status !== 200 && ev.source.userId) await linePush(env, ev.source.userId, msgs);
  };

  if (/^(熱門航線|熱門)$/.test(userText)) {
    return reply([textMsg("熱門航線每小時查價看這裡：\nhttps://yung881006.github.io/flight-monitor/\n想查自己的日期打「查機票」")]);
  }
  if (/^(說明|幫助|help)$/i.test(userText)) {
    return reply([textMsg("打「查機票」開始，照按鈕選出發地、目的地、日期、人數、託運就好。日期打月/日（例 3/10），查明年以後打 2028/3/10。")]);
  }
  if (/^(查機票|機票)$/.test(userText)) {
    await env.STATE.put(stateKey, JSON.stringify({ step: "origin" }), { expirationTtl: 900 });
    return reply([quick("從哪裡出發？", ["桃園", "松山", "台中", "高雄"])]);
  }
  const raw = await env.STATE.get(stateKey);
  if (!raw) return; // 群組閒聊不插話
  const st = JSON.parse(raw);
  console.log("step", st.step, "text", userText);
  const save = s => env.STATE.put(stateKey, JSON.stringify(s), { expirationTtl: 900 });

  if (st.step === "origin") {
    const origins = { "桃園": "TPE", "松山": "TSA", "台中": "RMQ", "高雄": "KHH", "台南": "TNN" };
    const code = origins[userText] || (/^[A-Za-z]{3}$/.test(userText) ? userText.toUpperCase() : null);
    if (!code) return reply([quick("從哪裡出發？點下面或打機場代碼", ["桃園", "松山", "台中", "高雄"])]);
    st.origin = code; st.step = "dest"; await save(st);
    return reply([quick("想去哪裡？點熱門目的地，或直接打城市/國家名稱（例：大阪、日本）", POPULAR)]);
  }
  if (st.step === "dest") {
    const r = resolvePlace(userText);
    if (!r) return reply([quick(`找不到「${userText}」，試試打城市名，例如大阪、東京、曼谷`, POPULAR)]);
    if (r.type === "country")
      return reply([quick(`${userText}想去哪個城市？`, r.cities)]);
    if (r.type === "choose")
      return reply([quick(`${userText}有兩個機場，要哪一個？`,
        r.options.map(c => `${AIRPORT_NAMES[c] || c} ${c}`))]);
    st.dest = r.code; st.step = "triptype"; await save(st);
    return reply([quick(`目的地 ${AIRPORT_NAMES[r.code] || ""} ${r.code}。來回還是單程？`, ["來回", "單程"])]);
  }
  if (st.step === "dest_code") { /* 由 choose 按鈕文字解析 */ }
  const codeMatch = userText.match(/\b([A-Z]{3})\b/);
  if (!st.dest && codeMatch) {
    st.dest = codeMatch[1]; st.step = "triptype"; await save(st);
    return reply([quick(`目的地 ${AIRPORT_NAMES[st.dest] || ""} ${st.dest}。來回還是單程？`, ["來回", "單程"])]);
  }
  if (st.step === "triptype") {
    st.oneway = userText.includes("單程");
    st.step = "depart"; await save(st);
    return reply([textMsg("出發日期？打月/日，例如 3/10；查明年以後打 2028/3/10")]);
  }
  if (st.step === "depart" || st.step === "return") {
    const full = userText.match(/(\d{4})[/-](\d{1,2})[/-](\d{1,2})/);
    const m = full || userText.match(/(\d{1,2})[/-](\d{1,2})/);
    if (!m) return reply([textMsg("日期打月/日就好，例如 3/10；查明年以後打 2028/3/10")]);
    const now = new Date(Date.now() + 8 * 3600 * 1000);
    let d;
    if (full) d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    else {
      d = new Date(Date.UTC(now.getUTCFullYear(), +m[1] - 1, +m[2]));
      if (d < now) d = new Date(Date.UTC(now.getUTCFullYear() + 1, +m[1] - 1, +m[2]));
    }
    if (d.getTime() - now.getTime() > 330 * 86400000)
      return reply([textMsg("這日期太遠了，航空公司還沒開賣（約 11 個月內才有價），換近一點的日期")]);
    if (d < now) return reply([textMsg("這日期已經過了，換一個")]);
    const iso = d.toISOString().slice(0, 10);
    if (st.step === "depart") {
      st.depart = iso;
      if (st.oneway) { st.ret = iso; st.step = "adults"; await save(st);
        return reply([quick(`出發 ${iso}（單程）。幾位成人？`, ["1人", "2人", "3人", "4人"])]); }
      st.step = "return"; await save(st);
      return reply([textMsg(`出發 ${iso}。回程日期？一樣打月/日`)]);
    }
    if (iso <= st.depart) return reply([textMsg("回程要比去程晚喔，再打一次回程日期")]);
    st.ret = iso; st.step = "adults"; await save(st);
    return reply([quick("幾位成人？", ["1人", "2人", "3人", "4人"])]);
  }
  if (st.step === "adults") {
    const n = parseInt(userText);
    if (!(n >= 1 && n <= 9)) return reply([quick("幾位成人？點下面或打數字", ["1人", "2人", "3人", "4人"])]);
    st.adults = n; st.step = "children"; await save(st);
    return reply([quick("有小孩同行嗎？（2–11 歲）", ["沒有小孩", "1位小孩", "2位小孩"])]);
  }
  if (st.step === "children") {
    st.children = userText.includes("沒有") ? 0 : (parseInt(userText) || 0);
    st.step = "bags"; await save(st);
    return reply([quick("每人託運行李幾件？", ["不含託運", "託運1件", "託運2件"])]);
  }
  if (st.step === "bags") {
    st.bags = userText.includes("不含") ? 0 : userText.includes("2") ? 2 : 1;
    st.step = "package"; await save(st);
    return reply([quick("查哪一種？", ["機票", "機+酒"])]);
  }
  if (st.step === "package") {
   try {
    st.package = userText.includes("機+酒") || userText.includes("機加酒");
    st.origin = st.origin || "TPE";
    await env.STATE.delete(stateKey);
    // 每人每日上限
    const day = new Date().toISOString().slice(0, 10);
    const rlKey = `rl:${ev.source.userId}:${day}`;
    const used = parseInt(await env.STATE.get(rlKey) || "0");
    if (used >= DAILY_QUERY_LIMIT)
      return reply([textMsg("今天查太多次了，明天再查喔（保護免費額度）")]);
    await env.STATE.put(rlKey, String(used + 1), { expirationTtl: 90000 });
    // 快取命中秒回
    const cached = await env.STATE.get(cacheKey(st));
    if (cached) {
      const c = JSON.parse(cached);
      if (Date.now() - c.at < CACHE_TTL_MS)
        return reply([textMsg(`${c.text}\n（${Math.max(1, Math.round((Date.now() - c.at) / 3600000))} 小時前查的價）`)]);
    }
    // 重複查詢合併
    const pendingKey = `pending:${cacheKey(st)}`;
    if (await env.STATE.get(pendingKey))
      return reply([textMsg("這個條件剛才有人查過，查詢中，查好會通知你")]);
    await env.STATE.put(pendingKey, "1", { expirationTtl: 600 });
    const summary = `${AIRPORT_NAMES[st.origin] || st.origin}→${AIRPORT_NAMES[st.dest] || st.dest} ${st.depart} 去${st.oneway ? "（單程）" : ` ${st.ret} 回`}，${st.adults} 大${st.children ? ` ${st.children} 小` : ""}，${st.bags ? `每人託運 ${st.bags} 件` : "不含託運"}${st.package ? "，機+酒" : ""}`;
    await reply([textMsg(`收到：${summary}\n查詢中，約 2–3 分鐘，查好會通知你。`)]);
    const ok = await dispatchQuery(env, st, ev.source.userId || targetId);
    console.log("dispatch", ok);
    return;
   } catch (e) {
    console.log("package error", String(e));
    return reply([textMsg("查詢啟動失敗，請再打一次「查機票」")]);
   }
  }
}

export default {
  async fetch(req, env) {
    if (req.method !== "POST") return new Response("ok");
    if (new URL(req.url).pathname === "/cache") {
      if (req.headers.get("x-cache-token") !== env.CACHE_TOKEN)
        return new Response("unauthorized", { status: 401 });
      const { key, text } = await req.json();
      await env.STATE.put(key, JSON.stringify({ text, at: Date.now() }),
        { expirationTtl: 86400 });
      return new Response("ok");
    }
    const body = await req.text();
    if (!await verifySignature(req, body, env.LINE_CHANNEL_SECRET))
      return new Response("bad signature", { status: 401 });
    const { events = [] } = JSON.parse(body);
    await Promise.all(events.map(ev => handleEvent(env, ev).catch(e => console.log("handle error", String(e)))));
    return new Response("ok");
  },
};
