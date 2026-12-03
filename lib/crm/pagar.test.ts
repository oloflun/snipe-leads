/**
 * Det som pågår (lib/crm/pagar.ts): ordningen när flera pågår, utfallet som står
 * kvar en stund, den stängda rutan som öppnas igen när något nytt börjar, och
 * samtalen som slutar vänta.
 * Kör: node --test lib/crm/pagar.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  KLART_FONSTER_MS,
  andel,
  arStangd,
  avslutade,
  lasAvslutade,
  lasStangd,
  ordna,
  procent,
  pollasKorningar,
  nastaPuls,
  efterFel,
  vantaTill,
  lagringsnyckel,
  EGEN_VY_MS,
  STANGD_NYCKEL,
  AVSLUTADE_NYCKEL,
  rymsRutan,
  RUTANS_LUFT,
  senast,
  stangda,
  type Pagande
} from "./pagar.ts";

const NU = Date.parse("2026-12-03T10:00:00Z");
const post = (id: string, slag: Pagande["slag"], lage: Pagande["lage"], minuterSedan: number | null, forlopp: Pagande["forlopp"] = null): Pagande => ({
  id,
  slag,
  lage,
  tid: minuterSedan == null ? null : NU - minuterSedan * 60_000,
  forlopp
});

test("samtalet går före körningen, som går före synken", () => {
  const { aktuell, ovriga, pagar } = ordna([post("synk:1", "synk", "pagar", 1), post("korning:1", "korning", "pagar", 30), post("samtal:1", "samtal", "pagar", 5)], NU);
  assert.equal(aktuell?.id, "samtal:1");
  assert.deepEqual(
    ovriga.map((p) => p.id),
    ["korning:1", "synk:1"]
  );
  assert.equal(pagar, 3);
});

test("bland två av samma slag står det senast startade först", () => {
  const { aktuell } = ordna([post("korning:a", "korning", "pagar", 40), post("korning:b", "korning", "pagar", 2)], NU);
  assert.equal(aktuell?.id, "korning:b");
});

test("det som pågår går före det som just blev klart", () => {
  const { aktuell, ovriga, pagar } = ordna([post("korning:1", "korning", "klart", 1), post("synk:1", "synk", "pagar", 20)], NU);
  assert.equal(aktuell?.id, "synk:1");
  assert.equal(ovriga[0].id, "korning:1");
  assert.equal(pagar, 1);
});

test("ett utfall står kvar en stund och försvinner sedan", () => {
  assert.equal(ordna([post("korning:1", "korning", "klart", 2)], NU).aktuell?.id, "korning:1");
  const gammal = post("korning:1", "korning", "klart", KLART_FONSTER_MS / 60_000 + 1);
  assert.equal(ordna([gammal], NU).aktuell, null);
  // Men tomläget kan säga vad som hände senast.
  assert.equal(senast([gammal, post("synk:1", "synk", "klart", 300)])?.id, "korning:1");
});

test("senast räknar aldrig något som pågår", () => {
  assert.equal(senast([post("synk:1", "synk", "pagar", 1)]), null);
});

test("förloppet som andel och procent", () => {
  assert.equal(andel({ klara: 574, totalt: 900 }), 574 / 900);
  assert.equal(procent({ klara: 574, totalt: 900 }), 64);
  assert.equal(procent({ klara: 12, totalt: 10 }), 100);
  assert.equal(andel({ klara: 0, totalt: 0 }), null);
  assert.equal(andel(null), null);
});

test("en stängd ruta öppnas igen när något nytt börjar pågå", () => {
  const nu = [post("synk:1", "synk", "pagar", 1), post("korning:1", "korning", "klart", 1)];
  const sparat = stangda(nu);
  assert.deepEqual(sparat, ["synk:1"]);
  assert.equal(arStangd(sparat, nu), true);
  // Synken blir klar: rutan förblir stängd.
  assert.equal(arStangd(sparat, [post("synk:1", "synk", "klart", 0)]), true);
  // En ny körning börjar: rutan visas igen.
  assert.equal(arStangd(sparat, [...nu, post("korning:2", "korning", "pagar", 0)]), false);
  // Aldrig stängd.
  assert.equal(arStangd(null, nu), false);
});

test("stängd när inget pågick: första nya saken öppnar den", () => {
  assert.equal(arStangd([], [post("synk:1", "synk", "klart", 3)]), true);
  assert.equal(arStangd([], [post("samtal:9", "samtal", "pagar", 0)]), false);
});

test("lagringens innehåll läses försiktigt", () => {
  assert.deepEqual(lasStangd('["a","b"]'), ["a", "b"]);
  assert.equal(lasStangd(null), null);
  assert.equal(lasStangd("inte json"), null);
  assert.equal(lasStangd('{"a":1}'), null);
  assert.deepEqual(lasAvslutade('[{"id":"k-1","tid":5},{"id":2}]'), [{ id: "k-1", tid: 5 }]);
  assert.deepEqual(lasAvslutade("x"), []);
});

test("ett samtal som slutar vänta står kvar en stund", () => {
  const minne = avslutade(["k-1", "k-2"], ["k-2"], [], NU);
  assert.deepEqual(minne, [{ id: "k-1", tid: NU }]);
  // Nästa läsning: samma läge, inget dubbleras.
  assert.deepEqual(avslutade(["k-2"], ["k-2"], minne, NU + 1000), minne);
  // Börjar vänta igen: ur minnet.
  assert.deepEqual(avslutade(["k-2"], ["k-2", "k-1"], minne, NU + 2000), []);
  // För gammalt: ur minnet.
  assert.deepEqual(avslutade([], [], minne, NU + KLART_FONSTER_MS + 1), []);
});

test("rutan står under menyn bara när den ryms, annars som rad i foten", () => {
  // 1440x900: menyn med Leads öppen och rutan ryms.
  assert.equal(rymsRutan(440, 104, 600), true);
  // 1280x720: menyn tar nästan allt.
  assert.equal(rymsRutan(440, 104, 520), false);
  // Exakt på gränsen ryms den.
  assert.equal(rymsRutan(400, 100, 400 + 100 + RUTANS_LUFT), true);
  // Ingen uppmätt yta än (första ritningen): rutan visas.
  assert.equal(rymsRutan(440, 104, 0), true);
});

test("bara en körning rutan visar väcker pollningen, inte en pausad eller vilande", () => {
  assert.equal(pollasKorningar(["pagar"]), true);
  assert.equal(pollasKorningar(["klar", "koad"]), true);
  assert.equal(pollasKorningar(["pausad"]), false);
  assert.equal(pollasKorningar(["vilar", "avbryts", "klar", "fel"]), false);
  assert.equal(pollasKorningar([]), false);
});

test("fel i rad ger allt längre väntan, med tak, och nollställs vid svar", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5, 9].map(nastaPuls), [3000, 6000, 12000, 24000, 48000, 60000, 60000]);
  assert.equal(efterFel(500), "vanta");
  assert.equal(efterFel(undefined), "vanta");
  assert.equal(efterFel(401), "stopp");
  assert.equal(efterFel(403), "stopp");
  assert.equal(efterFel(404), "stopp");
});

test("på Körningar läser rutan om högst var femtonde sekund", () => {
  assert.equal(vantaTill(null, NU), 0);
  assert.equal(vantaTill(NU - 5000, NU), EGEN_VY_MS - 5000);
  assert.equal(vantaTill(NU - 20_000, NU), 0);
});

test("lagringen skiljs per arbetsyta, med cookiesidans namn som prefix", () => {
  assert.equal(lagringsnyckel(STANGD_NYCKEL, "abc"), "snajp.crm.pagar-stangd:abc");
  assert.equal(lagringsnyckel(AVSLUTADE_NYCKEL, null), "snajp.crm.pagar-samtal:demo");
  assert.notEqual(lagringsnyckel(AVSLUTADE_NYCKEL, "a"), lagringsnyckel(AVSLUTADE_NYCKEL, "b"));
});

test("ett misslyckande går före ett lyckat utfall", () => {
  const { aktuell } = ordna([post("synk:1", "synk", "klart", 1), post("korning:1", "korning", "fel", 10)], NU);
  assert.equal(aktuell?.id, "korning:1");
});

test("en tid i framtiden visas som nyss klar", () => {
  assert.equal(ordna([post("korning:1", "korning", "klart", -120)], NU).aktuell?.id, "korning:1");
});
