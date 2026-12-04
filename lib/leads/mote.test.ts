/**
 * Mötet som post i vyerna (planen 2026-12-04, del E). Kör: node --test "lib/leads/mote.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { arBokat, moteTid, motenRad, MOTES_LAGE, TID_FORHANDLAS, type Mote } from "./mote.ts";

const MOTE: Mote = {
  id: "m1",
  lage: "bekraftad",
  start: "2026-12-08T08:30:00+00:00",
  slut: "2026-12-08T09:00:00+00:00",
  tidszon: "Europe/Stockholm",
  form: "teams",
  deltagare_namn: "Sara Prov",
  bekraftat_genom: "fonster",
  tid_forhandlas: false
};

test("tiden står i mötets zon, svensk tid också efter sommartidsbytet", () => {
  assert.equal(moteTid(MOTE, "sv"), "tis 8 dec 09:30–10:00");
  assert.equal(moteTid(MOTE, "en"), "Tue 8 Dec 09:30–10:00");
  // 1 april 2027: sommartid, +2.
  assert.equal(
    moteTid({ start: "2027-04-01T09:00:00+00:00", slut: null, tidszon: "Europe/Stockholm" }, "sv"),
    "tors 1 apr 11:00"
  );
});

test("ett möte utan tid har ingen tid att visa", () => {
  assert.equal(moteTid({ ...MOTE, start: null }, "sv"), null);
  assert.equal(moteTid(null, "sv"), null);
});

test("bara bekräftade lägen räknas som bokade", () => {
  assert.equal(arBokat(MOTE), true);
  assert.equal(arBokat({ ...MOTE, lage: "forhandlas" }), false);
  assert.equal(arBokat({ ...MOTE, lage: "utan_tid" }), false);
  assert.deepEqual(MOTES_LAGE.forhandlas, TID_FORHANDLAS);
});

test("delsiffran för möten utan tid står först på raden, och raden är oförändrad utan dem", () => {
  const annars = { sv: "ur konversationerna", en: "from the conversations" };
  assert.deepEqual(motenRad(0, annars), annars);
  assert.deepEqual(motenRad(2, annars), {
    sv: "varav 2 utan tid · ur konversationerna",
    en: "2 without a time · from the conversations"
  });
});
