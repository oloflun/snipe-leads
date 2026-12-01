/**
 * Den anonyma chattens första skyddslinje. Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { Glidfonster, franEgetUrsprung, klientIp } from "./anonymtak.ts";

function huvuden(varden: Record<string, string>) {
  const sma = Object.fromEntries(Object.entries(varden).map(([k, v]) => [k.toLowerCase(), v]));
  return { get: (namn: string) => sma[namn.toLowerCase()] ?? null };
}

// -- Besökarens adress ---------------------------------------------------------

test("x-real-ip går före x-forwarded-for", () => {
  assert.equal(klientIp(huvuden({ "x-real-ip": "203.0.113.7", "x-forwarded-for": "10.0.0.1" })), "203.0.113.7");
});

test("utan x-real-ip gäller det SISTA värdet i x-forwarded-for", () => {
  // Det första värdet kan besökaren själv ha skrivit; det sista lade proxyn dit.
  assert.equal(klientIp(huvuden({ "x-forwarded-for": "1.2.3.4, 198.51.100.9" })), "198.51.100.9");
  assert.equal(klientIp(huvuden({ "x-forwarded-for": "2001:db8::1" })), "2001:db8::1");
});

test("skräp och saknade huvuden ger null, aldrig en gissning", () => {
  assert.equal(klientIp(huvuden({})), null);
  assert.equal(klientIp(huvuden({ "x-real-ip": "unknown" })), null);
  assert.equal(klientIp(huvuden({ "x-real-ip": "<script>" })), null);
  assert.equal(klientIp(huvuden({ "x-forwarded-for": "" })), null);
  assert.equal(klientIp(huvuden({ "x-real-ip": "a".repeat(80) })), null);
});

// -- Ursprunget ----------------------------------------------------------------

test("chattens egna anrop släpps igenom", () => {
  assert.equal(
    franEgetUrsprung(huvuden({ origin: "https://www.snajp.se", host: "www.snajp.se", "sec-fetch-site": "same-origin" })),
    true
  );
  // Bakom kantproxyn kan Host vara den interna värden; x-forwarded-host bär den publika.
  assert.equal(
    franEgetUrsprung(huvuden({ origin: "https://www.snajp.se", host: "web.railway.internal:8080", "x-forwarded-host": "www.snajp.se" })),
    true
  );
});

test("en främmande webbplats nekas, också kundens egen sajt", () => {
  // Widgetens iframe ligger hos oss. Ett anrop direkt från kundens sida är
  // alltså inte widgeten.
  assert.equal(franEgetUrsprung(huvuden({ origin: "https://elak.example", host: "www.snajp.se" })), false);
  assert.equal(franEgetUrsprung(huvuden({ origin: "https://livrustning.vercel.app", host: "www.snajp.se" })), false);
  assert.equal(franEgetUrsprung(huvuden({ "sec-fetch-site": "cross-site", host: "www.snajp.se" })), false);
  assert.equal(franEgetUrsprung(huvuden({ "sec-fetch-site": "same-site", host: "www.snajp.se" })), false);
  assert.equal(franEgetUrsprung(huvuden({ origin: "null", host: "www.snajp.se" })), false);
  // En snarlik värd är en annan värd.
  assert.equal(franEgetUrsprung(huvuden({ origin: "https://www.snajp.se.elak.example", host: "www.snajp.se" })), false);
});

test("utan Origin och Sec-Fetch-Site är det inte en webbläsare, och släpps igenom", () => {
  assert.equal(franEgetUrsprung(huvuden({ host: "www.snajp.se" })), true);
});

// -- Skurspärren ---------------------------------------------------------------

test("skurspärren släpper igenom upp till taket och nekar sedan", () => {
  const tak = new Glidfonster(3, 60_000);
  const svar = [0, 1, 2, 3].map((n) => tak.prova("203.0.113.7", 1_000 + n));
  assert.deepEqual(svar.map((s) => s.tillaten), [true, true, true, false]);
  assert.ok(svar[3].vantaS >= 1 && svar[3].vantaS <= 60);
});

test("fönstret glider: efter en minut är platserna fria igen", () => {
  const tak = new Glidfonster(2, 60_000);
  assert.equal(tak.prova("a", 0).tillaten, true);
  assert.equal(tak.prova("a", 10_000).tillaten, true);
  assert.equal(tak.prova("a", 20_000).tillaten, false);
  // Den första händelsen har passerat ur fönstret, den andra ligger kvar.
  assert.equal(tak.prova("a", 60_001).tillaten, true);
  assert.equal(tak.prova("a", 60_002).tillaten, false);
});

test("ett nekat försök förlänger inte spärren", () => {
  const tak = new Glidfonster(1, 60_000);
  tak.prova("a", 0);
  for (let t = 1_000; t < 60_000; t += 1_000) {
    assert.equal(tak.prova("a", t).tillaten, false);
  }
  assert.equal(tak.prova("a", 60_001).tillaten, true);
});

test("en adress påverkar inte en annan", () => {
  const tak = new Glidfonster(1, 60_000);
  assert.equal(tak.prova("a", 0).tillaten, true);
  assert.equal(tak.prova("b", 0).tillaten, true);
  assert.equal(tak.prova("a", 1).tillaten, false);
});

test("en ström av nya adresser fyller inte minnet", () => {
  const tak = new Glidfonster(5, 60_000, 100);
  for (let n = 0; n < 1_000; n += 1) {
    tak.prova(`adress-${n}`, n);
  }
  const intern = tak as unknown as { handelser: Map<string, number[]> };
  assert.ok(intern.handelser.size <= 101, `kartan växte till ${intern.handelser.size}`);
});
