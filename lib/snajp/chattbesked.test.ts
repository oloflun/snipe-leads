/**
 * Chattens besked till en besökare. Kör: node --test "lib/**\/*.test.ts"
 *
 * Före (2026-12-01): chatten visade serverns text som den var. Det gav
 * "Oväntat svar från servern (status 502)." och "Tidsgräns överskriden
 * (10 min)." i chattbubblan, en rad med svenska och engelska ihop, och
 * svenska besked till den som läste engelska.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { CHATTBESKED, chattbesked, kodUrSvar } from "./chattbesked.ts";

const KODER = [
  "allmant",
  "tidsgrans",
  "kunde_inte_ta_emot",
  "tak_timme",
  "tak_dygn",
  "tak_kund",
  "ko_full",
  "kvot",
  "budget",
  "avtal",
  "kreditslut",
  "offline",
  "for_stor",
  "kunde_inte_starta",
  "vantar_lange"
];

test("varje kod som backenden och proxyn skickar har ett besked", () => {
  assert.deepEqual(Object.keys(CHATTBESKED).sort(), [...KODER].sort());
});

test("varje kod har text på båda språken, utan statuskod och utan två språk i en rad", () => {
  for (const [kod, t] of Object.entries(CHATTBESKED)) {
    for (const text of [t.sv, t.en]) {
      assert.ok(text.trim().length > 0, kod);
      assert.doesNotMatch(text, /\b[1-5]\d\d\b|status| \/ /i, kod);
    }
    assert.notEqual(t.sv, t.en, kod);
  }
});

test("okänd eller saknad kod ger det allmänna beskedet", () => {
  assert.equal(chattbesked("nagot_nytt", "sv"), CHATTBESKED.allmant.sv);
  assert.equal(chattbesked(undefined, "en"), CHATTBESKED.allmant.en);
  assert.equal(chattbesked(502, "sv"), CHATTBESKED.allmant.sv);
  // Ett namn som finns på varje objekt får inte läsas som en kod.
  assert.equal(chattbesked("toString", "sv"), CHATTBESKED.allmant.sv);
});

test("tidsgränsen visas som det allmänna beskedet", () => {
  assert.deepEqual(CHATTBESKED.tidsgrans, CHATTBESKED.allmant);
});

test("engelsk besökare får engelska vid tak och full kö", () => {
  assert.equal(chattbesked("tak_timme", "en"), CHATTBESKED.tak_timme.en);
  assert.equal(chattbesked("ko_full", "en"), CHATTBESKED.ko_full.en);
  assert.match(chattbesked("tak_dygn", "en"), /tomorrow/);
  assert.match(chattbesked("tak_dygn", "sv"), /i morgon/);
});

test("koden läses ur kroppen, annars ur status", () => {
  assert.equal(kodUrSvar(429, { kod: "tak_dygn" }), "tak_dygn");
  assert.equal(kodUrSvar(429, { detail: { kod: "ko_full" } }), "ko_full");
  assert.equal(kodUrSvar(429, { error: "text" }), "tak_timme");
  assert.equal(kodUrSvar(413, null), "for_stor");
  assert.equal(kodUrSvar(403, { error: "Chatten kunde inte starta." }), "kunde_inte_starta");
  assert.equal(kodUrSvar(403, { detail: { message: "Tjänsten är inte öppnad ännu.", kod: "avtal" } }), "avtal");
  assert.equal(kodUrSvar(503, { offline: true, error: "Assistenten har svårt att nå sin motor." }), "offline");
  assert.equal(kodUrSvar(500, "inte ett objekt"), "allmant");
  assert.equal(kodUrSvar(422, { detail: [{ msg: "field required" }] }), "allmant");
});

test("503 från ett fallet Redis, utan kod, ger det allmänna beskedet", () => {
  assert.equal(kodUrSvar(503, { error: "Tjänsten är tillfälligt otillgänglig.", referens: "abc" }), "allmant");
});
