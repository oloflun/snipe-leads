/**
 * Foten som mottagaren ser den (lib/crm/iris/mejl.ts: fotrader), samma regel som
 * backendens signatur._fot_html (tests/leads/test_fot_som_mottagaren_ser_den.py).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { fotrader } from "./mejl.ts";

const FOT = [
  "--",
  "Exempelbolaget AB, org.nr 556000-0000",
  "Storgatan 1, 111 22 Stockholm",
  "Du får mejlet därför att din adress är hämtad ur offentliga företagsuppgifter.",
  "Så behandlar Exempelbolaget AB personuppgifter: https://exempelbolaget.se/integritet",
  "Vill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/abcdefghijklmnop"
].join("\n");

test("avgränsaren syns inte, och ingen adress står naken", () => {
  const rader = fotrader(FOT);
  assert.equal(rader.length, 5);
  assert.deepEqual(rader[0], { text: "Exempelbolaget AB, org.nr 556000-0000" });
  assert.ok(rader.every((r) => !r.text.includes("http") && r.text !== "--"));
});

test("policyraden är en länk på sin egen text", () => {
  assert.deepEqual(fotrader(FOT)[3], { text: "Så behandlar Exempelbolaget AB personuppgifter", href: "https://exempelbolaget.se/integritet" });
});

test("hela avregistreringsfrågan är länken, utan frågetecken och Klicka här", () => {
  assert.deepEqual(fotrader(FOT)[4], {
    text: "Vill du inte få fler mejl från mig",
    href: "https://snajp.se/a/abcdefghijklmnop",
    avregistrering: true
  });
  assert.deepEqual(fotrader("Don't want more emails from us? Click here: https://snajp.se/a/prov?l=en"), [
    { text: "Don't want more emails from us", href: "https://snajp.se/a/prov?l=en", avregistrering: true }
  ]);
});

test("en äldre fot med avregistreringslänk går inte heller att följa", () => {
  assert.equal(fotrader("Avregistrera dig: https://bolaget.test/avregistrera?t=abc")[0].avregistrering, true);
});

test("ingen fot ger inga rader", () => {
  assert.deepEqual(fotrader(""), []);
  assert.deepEqual(fotrader(null), []);
  assert.deepEqual(fotrader("--\n\n"), []);
});

test("en länktext kunden själv skrivit står ordagrant, också med Klicka här", () => {
  assert.deepEqual(fotrader("Vill du inte ha fler mejl? Klicka här: https://snajp.se/a/abcdefghijklmnop"), [
    { text: "Vill du inte ha fler mejl? Klicka här", href: "https://snajp.se/a/abcdefghijklmnop", avregistrering: true }
  ]);
});
