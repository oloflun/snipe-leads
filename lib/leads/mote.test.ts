/**
 * Mötet som post i vyerna (planen 2026-12-04, del E). Kör: node --test "lib/leads/mote.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { arBokat, moteTid, motenRad, vantandeMoten, MOTES_LAGE, TID_FORHANDLAS, type Mote, type Motesrad } from "./mote.ts";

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

test("delsiffran för möten utan tid står ensam, så att raden inte klipps på telefon, och raden är oförändrad utan dem", () => {
  const annars = { sv: "1 att återkomma till i dag", en: "1 to get back to today" };
  assert.deepEqual(motenRad(0, annars), annars);
  assert.deepEqual(motenRad(2, annars), { sv: "varav 2 utan tid", en: "2 without a time" });
});

test("Väntar på dig: de närmaste bokade mötena inom en vecka, och de utan tid", () => {
  const nu = Date.parse("2026-12-07T08:00:00+00:00");
  const rad = (id: string, steg: string, mote: Partial<Mote> | null): Motesrad => ({
    thread_id: id,
    company_name: `Bolag ${id}`,
    contact_name: null,
    steg,
    mote: mote ? { ...MOTE, id, ...mote } : null
  });
  const rader = [
    rad("senare", "mote", { start: "2026-12-10T09:00:00+00:00", slut: "2026-12-10T09:30:00+00:00" }),
    rad("forst", "mote", MOTE),
    rad("pagar", "mote", { start: "2026-12-07T07:45:00+00:00", slut: "2026-12-07T08:15:00+00:00" }),
    rad("over", "mote", { start: "2026-12-06T09:00:00+00:00", slut: "2026-12-06T09:30:00+00:00" }),
    rad("langt", "mote", { start: "2026-12-20T09:00:00+00:00", slut: "2026-12-20T09:30:00+00:00" }),
    rad("forhandlas", "svarat", { lage: "forhandlas", start: null, slut: null }),
    rad("utan", "mote", { lage: "utan_tid", start: null, slut: null }),
    rad("aldre", "mote", null)
  ];
  const { moten, utanTid } = vantandeMoten(rader, nu);
  assert.deepEqual(moten.map((r) => r.thread_id), ["pagar", "forst", "senare"]);
  assert.deepEqual(utanTid.map((r) => r.thread_id), ["utan", "aldre"]);
  assert.equal(vantandeMoten(rader, nu, 7, { moten: 1, utanTid: 1 }).moten.length, 1);
});
