// 城市/國家/機場名稱 -> IATA 對照表。朋友不用背機場名。
export const CITIES = {
  "桃園": ["TPE"], "台北": ["TPE", "TSA"], "松山": ["TSA"], "高雄": ["KHH"],
  "香港": ["HKG"], "澳門": ["MFM"], "馬尼拉": ["MNL"], "宿霧": ["CEB"],
  "東京": ["NRT", "HND"], "成田": ["NRT"], "羽田": ["HND"],
  "大阪": ["KIX", "ITM"], "關西": ["KIX"], "京都": ["KIX"], "神戶": ["UKB"],
  "名古屋": ["NGO"], "福岡": ["FUK"], "沖繩": ["OKA"], "那霸": ["OKA"],
  "北海道": ["CTS"], "札幌": ["CTS"], "新千歲": ["CTS"],
  "首爾": ["ICN", "GMP"], "仁川": ["ICN"], "金浦": ["GMP"], "釜山": ["PUS"], "濟州": ["CJU"],
  "新加坡": ["SIN"], "吉隆坡": ["KUL"], "曼谷": ["BKK", "DMK"], "清邁": ["CNX"], "普吉": ["HKT"],
  "胡志明": ["SGN"], "河內": ["HAN"], "峴港": ["DAD"],
  "雅加達": ["CGK"], "峇里島": ["DPS"], "巴里島": ["DPS"],
  "上海": ["PVG", "SHA"], "北京": ["PEK", "PKX"], "廣州": ["CAN"], "深圳": ["SZX"],
  "廈門": ["XMN"], "成都": ["CTU", "TFU"], "重慶": ["CKG"], "杭州": ["HGH"], "南京": ["NKG"],
  "雪梨": ["SYD"], "墨爾本": ["MEL"], "布里斯本": ["BNE"], "伯斯": ["PER"],
  "奧克蘭": ["AKL"], "洛杉磯": ["LAX"], "舊金山": ["SFO"], "西雅圖": ["SEA"],
  "紐約": ["JFK", "EWR"], "溫哥華": ["YVR"], "多倫多": ["YYZ"],
  "華盛頓": ["IAD", "DCA"], "芝加哥": ["ORD"], "休士頓": ["IAH"], "達拉斯": ["DFW"],
  "拉斯維加斯": ["LAS"], "邁阿密": ["MIA"], "波士頓": ["BOS"], "夏威夷": ["HNL"], "檀香山": ["HNL"],
  "倫敦": ["LHR"], "巴黎": ["CDG"], "法蘭克福": ["FRA"], "阿姆斯特丹": ["AMS"],
  "伊斯坦堡": ["IST"], "杜拜": ["DXB"], "雪梨": ["SYD"], "墨爾本": ["MEL"], "布里斯本": ["BNE"],
  "倫敦": ["LHR", "LGW"], "巴黎": ["CDG", "ORY"], "法蘭克福": ["FRA"], "阿姆斯特丹": ["AMS"],
  "杜拜": ["DXB"], "多哈": ["DOH"], "伊斯坦堡": ["IST"],
};
export const COUNTRIES = {
  "日本": ["東京", "大阪", "沖繩", "福岡", "北海道", "名古屋"],
  "韓國": ["首爾", "釜山", "濟州"],
  "泰國": ["曼谷", "清邁", "普吉"],
  "越南": ["胡志明", "河內", "峴港"],
  "中國": ["上海", "北京", "廣州", "廈門", "成都"],
  "美國": ["洛杉磯", "舊金山", "西雅圖", "紐約"],
  "澳洲": ["雪梨", "墨爾本", "布里斯本"],
};
export const AIRPORT_NAMES = {
  TPE: "桃園", TSA: "松山", RMQ: "台中", TNN: "台南", KHH: "高雄", HKG: "香港", MFM: "澳門", MNL: "馬尼拉",
  NRT: "成田", HND: "羽田", KIX: "關西", ITM: "伊丹", NGO: "名古屋", FUK: "福岡",
  OKA: "那霸", CTS: "新千歲", ICN: "仁川", GMP: "金浦", PUS: "釜山", SIN: "新加坡",
  KUL: "吉隆坡", BKK: "素萬那普", DMK: "廊曼",
  IAD: "華盛頓杜勒斯", DCA: "華盛頓國家", ORD: "芝加哥", IAH: "休士頓", DFW: "達拉斯",
  LAS: "拉斯維加斯", MIA: "邁阿密", BOS: "波士頓", HNL: "檀香山", LHR: "倫敦希斯洛",
  CDG: "巴黎戴高樂", FRA: "法蘭克福", AMS: "阿姆斯特丹", IST: "伊斯坦堡", DXB: "杜拜",
  SYD: "雪梨", MEL: "墨爾本", BNE: "布里斯本", LAX: "洛杉磯", SFO: "舊金山", SEA: "西雅圖",
  JFK: "紐約甘迺迪", EWR: "紐華克", YVR: "溫哥華", YYZ: "多倫多", AKL: "奧克蘭",
};
// 回傳 {type:"airport",code} | {type:"choose",options:[code]} | {type:"country",cities:[]} | null
export function resolvePlace(input) {
  const s = String(input || "").trim();
  if (!s) return null;
  if (/^[A-Za-z]{3}$/.test(s)) return { type: "airport", code: s.toUpperCase() };
  const m = s.match(/\b([A-Za-z]{3})\b/);
  if (m) return { type: "airport", code: m[1].toUpperCase() };
  for (const [code, name] of Object.entries(AIRPORT_NAMES))
    if (s === name) return { type: "airport", code };
  if (COUNTRIES[s]) return { type: "country", cities: COUNTRIES[s] };
  const codes = CITIES[s];
  if (!codes) return null;
  if (codes.length === 1) return { type: "airport", code: codes[0] };
  return { type: "choose", options: codes };
}
