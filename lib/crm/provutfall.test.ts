/**
 * Senaste provet i webbläsaren för Kanaler och Integrationer (steg 5.4).
 * Kör: node --test lib/crm/provutfall.test.ts
 *
 * Bara det fasta sparas: lyckat eller inte, tiden och statusklassen. Aldrig
 * provets besked, som kan bära kunddata ur kundens system (en MCP-servers
 * feltext, en kanals sid- eller arbetsytenamn och telefonnummer).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { behallProv, fastText, glomProv, lasProv, skrivProv, sparbart, statusklass, type Lagring } from "./provutfall.ts";

function minne(start: Record<string, string> = {}): Lagring & { data: Record<string, string> } {
  const data = { ...start };
  return {
    data,
    getItem: (k: string) => (k in data ? data[k] : null),
    setItem: (k: string, v: string) => {
      data[k] = v;
    }
  };
}

const NYCKEL = "snajp.crm.integrationer.prov:abc";
const TID = "2026-12-02T09:00:00.000Z";

test("ett MCP-prov som föll sparar aldrig verktygets feltext, bara det fasta", () => {
  const lagring = minne();
  const fel = "Verktyget svarade med ett fel: Kim Exempel, kim@exempelbolaget.test, order 1042";
  skrivProv(lagring, NYCKEL, "i-1", { ok: false, tid: TID, text: { sv: fel, en: `The call failed: ${fel}` } });
  const ra = lagring.data[NYCKEL];
  assert.ok(!ra.includes("Kim") && !ra.includes("exempelbolaget") && !ra.includes("1042"), ra);
  assert.deepEqual(JSON.parse(ra), { "i-1": { ok: false, tid: TID } });
});

test("ett kanalprov sparar inte sidans namn eller numret ur kanalens besked", () => {
  const lagring = minne();
  const besked = "Ansluten till Exempelbolaget AB (+46 70 174 06 00).";
  skrivProv(lagring, "snajp.crm.kanaler.prov:abc", "a-1", { ok: true, tid: TID, text: { sv: besked, en: besked } });
  const ra = lagring.data["snajp.crm.kanaler.prov:abc"];
  assert.ok(!ra.includes("Exempelbolaget") && !ra.includes("174"), ra);
  assert.deepEqual(lasProv(lagring, "snajp.crm.kanaler.prov:abc"), { "a-1": { ok: true, tid: TID } });
});

test("statusklassen sparas, inte statuskoden eller svaret", () => {
  assert.equal(statusklass(200), "2xx");
  assert.equal(statusklass(404), "4xx");
  assert.equal(statusklass(503), "5xx");
  assert.equal(statusklass(null), undefined);
  assert.equal(statusklass(99), undefined);
  const lagring = minne();
  skrivProv(lagring, NYCKEL, "i-1", { ok: true, tid: TID, klass: statusklass(201) });
  assert.deepEqual(lasProv(lagring, NYCKEL), { "i-1": { ok: true, tid: TID, klass: "2xx" } });
  // Ett okänt fält eller en okänd klass följer aldrig med.
  assert.deepEqual(sparbart({ ok: true, tid: TID, klass: "ok, data: x" } as never), { ok: true, tid: TID });
  assert.equal(sparbart({ ok: "ja", tid: TID }), null);
  assert.equal(sparbart({ ok: true, tid: "igår" }), null);
});

test("den fasta meningen på båda språken", () => {
  assert.deepEqual(fastText({ ok: true, tid: TID }), { sv: "Provet lyckades.", en: "The test worked." });
  assert.deepEqual(fastText({ ok: true, tid: TID, klass: "2xx" }), { sv: "Provet lyckades, svar 2xx.", en: "The test worked, response 2xx." });
  assert.deepEqual(fastText({ ok: false, tid: TID }), { sv: "Provet föll.", en: "The test failed." });
  assert.deepEqual(fastText({ ok: false, tid: TID, klass: "5xx" }), { sv: "Provet föll, svar 5xx.", en: "The test failed, response 5xx." });
});

test("en äldre post med besked läses utan beskedet och skrivs om utan det", () => {
  const gammal = JSON.stringify({
    "i-1": { ok: false, text: { sv: "Verktyget svarade med ett fel: kunddata", en: "x" }, tid: TID },
    "i-2": { ok: true, text: { sv: "Svar 200", en: "Response 200" }, tid: TID },
    "i-3": "skräp"
  });
  const lagring = minne({ [NYCKEL]: gammal });
  assert.deepEqual(lasProv(lagring, NYCKEL), { "i-1": { ok: false, tid: TID }, "i-2": { ok: true, tid: TID } });
  // Listan läst: i-2 finns inte längre och glöms, och det som står kvar skrivs om utan besked.
  assert.deepEqual(behallProv(lagring, NYCKEL, ["i-1"]), { "i-1": { ok: false, tid: TID } });
  assert.equal(lagring.data[NYCKEL], JSON.stringify({ "i-1": { ok: false, tid: TID } }));
});

test("glöm en rad, och tål en lagring som saknas eller kastar", () => {
  const lagring = minne();
  skrivProv(lagring, NYCKEL, "i-1", { ok: true, tid: TID });
  skrivProv(lagring, NYCKEL, "i-2", { ok: false, tid: TID });
  glomProv(lagring, NYCKEL, "i-1");
  assert.deepEqual(Object.keys(lasProv(lagring, NYCKEL)), ["i-2"]);
  const kastar: Lagring = {
    getItem: () => {
      throw new Error("blockerad");
    },
    setItem: () => {
      throw new Error("blockerad");
    }
  };
  assert.deepEqual(lasProv(kastar, NYCKEL), {});
  assert.doesNotThrow(() => skrivProv(kastar, NYCKEL, "i-1", { ok: true, tid: TID }));
  assert.deepEqual(behallProv(kastar, NYCKEL, []), {});
  assert.deepEqual(lasProv(null, NYCKEL), {});
});
