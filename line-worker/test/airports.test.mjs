import assert from "node:assert";
import { resolvePlace } from "../src/airports.js";

assert.deepStrictEqual(resolvePlace("大阪"), { type: "choose", options: ["KIX", "ITM"] });
assert.deepStrictEqual(resolvePlace("關西"), { type: "airport", code: "KIX" });
assert.deepStrictEqual(resolvePlace("東京"), { type: "choose", options: ["NRT", "HND"] });
assert.deepStrictEqual(resolvePlace("日本"), { type: "country", cities: ["東京", "大阪", "沖繩", "福岡", "北海道", "名古屋"] });
assert.deepStrictEqual(resolvePlace("kix"), { type: "airport", code: "KIX" });
assert.strictEqual(resolvePlace("火星"), null);
console.log("airports tests OK");
