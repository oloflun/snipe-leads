/**
 * Den anonyma chattens första skyddslinje. Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { Glidfonster, SKURTAK, franEgetUrsprung, klientIp, jobbnyckel, loggaStopp } from "./anonymtak.ts";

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

// -- Talen (2026-12-01): ett kontor eller ett klassrum bakom samma adress ------

test("trettio besökare bakom samma adress stör inte varandras pollning", () => {
  // Förut räknades pollningen per adress (300 i minuten), och tre till fyra
  // besökare som väntade samtidigt nådde spärren.
  for (let jobb = 0; jobb < 30; jobb += 1) {
    for (let i = 0; i < 60; i += 1) {
      assert.ok(SKURTAK.jobb.prova(jobbnyckel("198.51.100.1", `jobb-${jobb}`), 0).tillaten, `jobb ${jobb}, hämtning ${i}`);
      assert.ok(SKURTAK.jobbAdress.prova("198.51.100.1", 0).tillaten, `adressen, jobb ${jobb}`);
    }
  }
});

test("ett och samma jobb får högst 120 hämtningar per minut", () => {
  const nyckel = jobbnyckel("198.51.100.2", "ett-jobb");
  for (let i = 0; i < 120; i += 1) assert.ok(SKURTAK.jobb.prova(nyckel, 0).tillaten, `hämtning ${i}`);
  assert.equal(SKURTAK.jobb.prova(nyckel, 0).tillaten, false);
  // Samma jobb-id från en annan adress är en annan räknare.
  assert.ok(SKURTAK.jobb.prova(jobbnyckel("198.51.100.3", "ett-jobb"), 0).tillaten);
});

test("en adress får högst 6 000 hämtningar per minut, hur många jobb den än frågar om", () => {
  for (let i = 0; i < 6000; i += 1) assert.ok(SKURTAK.jobbAdress.prova("198.51.100.4", 0).tillaten, `hämtning ${i}`);
  assert.equal(SKURTAK.jobbAdress.prova("198.51.100.4", 0).tillaten, false);
});

test("en adress får ställa 120 frågor i minuten", () => {
  // Trettio besökare bakom samma adress med tre frågor var ska rymmas (det var 20).
  for (let i = 0; i < 120; i += 1) assert.ok(SKURTAK.chatt.prova("198.51.100.5", 0).tillaten, `fråga ${i}`);
  assert.equal(SKURTAK.chatt.prova("198.51.100.5", 0).tillaten, false);
});

test("ett stopp i proxyn lämnar en loggrad med slag och kund, aldrig adressen", (t) => {
  // Chatten visar inte längre serverns text, och proxyns stopp når aldrig
  // backendens larm. Utan raden syntes de ingenstans.
  const rader: string[] = [];
  t.mock.method(console, "warn", (rad: string) => rader.push(rad));
  loggaStopp("tak_timme", "livrustning");
  loggaStopp("kunde_inte_starta");
  assert.deepEqual(rader.map((r) => JSON.parse(r)), [
    { handelse: "chattstopp_proxy", slag: "tak_timme", kund: "livrustning" },
    { handelse: "chattstopp_proxy", slag: "kunde_inte_starta", kund: null }
  ]);
});

test("loggraden bär högst 64 tecken av besökarens text", (t) => {
  // Kunden i raden kommer ur besökarens kropp: utan tak kan en enda fråga fylla loggen.
  const rader: string[] = [];
  t.mock.method(console, "warn", (rad: string) => rader.push(rad));
  loggaStopp("inte_en_chattsession", "a".repeat(5000));
  loggaStopp("inte_en_chattsession", "å".repeat(63) + "😀😀");
  loggaStopp("inte_en_chattsession", "b".repeat(64));
  const kunder = rader.map((r) => JSON.parse(r).kund as string);
  assert.equal(kunder[0], "a".repeat(64));
  assert.equal(kunder[1], "å".repeat(63) + "😀"); // tecken, inte halva tecken
  assert.equal(kunder[2], "b".repeat(64));
  assert.ok(rader.every((r) => r.length < 200));
});
