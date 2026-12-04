/**
 * Kalendern (planen 2026-12-04, del H): rutnätet, intervallen, dagarna i
 * arbetsytans zon, länkarna till panelerna och menyposten.
 *
 * navigering.ts importerar ikoner och går inte att ladda i node, så menyposten
 * och `narbar` prövas i källan, som i produktgrind.test.ts.
 *
 * Kör: node --test lib/crm/kalender.test.ts
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  dagForPost,
  flytta,
  intervall,
  intervallnamn,
  klockslag,
  lageUr,
  manadsrutnat,
  perDag,
  plusDagar,
  postHref,
  veckodag,
  type Kalenderpost
} from "./kalender.ts";

const post = (p: Partial<Kalenderpost>): Kalenderpost => ({
  id: "x",
  typ: "mote",
  start: "2026-12-08T09:00:00+00:00",
  slut: null,
  heldag: false,
  rubrik: "Bolaget AB",
  under: null,
  lank: null,
  detalj: {},
  ...p
});

test("månadens rutnät börjar på en måndag och slutar på en söndag", () => {
  const dec = manadsrutnat("2026-12-17");
  assert.equal(dec[0][0], "2026-11-30");
  assert.equal(dec[dec.length - 1][6], "2027-01-03");
  assert.ok(dec.every((v) => v.length === 7));
  for (const v of dec) assert.equal(veckodag(v[0]), 0);
  // Februari 2027 börjar på en måndag och slutar på en söndag: exakt fyra veckor.
  assert.equal(manadsrutnat("2027-02-10").length, 4);
});

test("intervallen ryms i backendens tak på 62 dagar", () => {
  for (const dag of ["2026-12-04", "2027-03-01", "2026-08-31"]) {
    const { fran, till } = intervall("manad", dag);
    const dagar = (Date.parse(till) - Date.parse(fran)) / 864e5 + 1;
    assert.ok(dagar <= 62 && dagar >= 28, `${dag}: ${dagar}`);
  }
  assert.deepEqual(intervall("lista", "2026-12-04"), { fran: "2026-12-04", till: "2026-12-17" });
});

test("förflyttningen: en månad till dess första dag, eller fjorton dagar", () => {
  assert.equal(flytta("manad", "2026-12-17", 1), "2027-01-01");
  assert.equal(flytta("manad", "2026-01-31", -1), "2025-12-01");
  assert.equal(flytta("lista", "2026-12-04", 1), "2026-12-18");
  assert.equal(plusDagar("2026-03-28", 2), "2026-03-30");
});

test("en post med tid står på dagen i Stockholm, också över midnatt i UTC", () => {
  // 23.30 UTC den 7 december är 00.30 den 8 december i Stockholm.
  assert.equal(dagForPost(post({ start: "2026-12-07T23:30:00+00:00" })), "2026-12-08");
  assert.equal(dagForPost(post({ start: "2026-12-10", heldag: true })), "2026-12-10");
  // Sommartid: 22.30 UTC den 1 juli är 00.30 den 2 juli.
  assert.equal(dagForPost(post({ start: "2026-07-01T22:30:00+00:00" })), "2026-07-02");
  const grupper = perDag([post({ id: "a", start: "2026-12-08T08:00:00+00:00" }), post({ id: "b", start: "2026-12-08", heldag: true })]);
  assert.deepEqual([...grupper.keys()], ["2026-12-08"]);
});

test("klockslaget i arbetsytans zon, och inget för en heldagspost", () => {
  assert.equal(klockslag(post({ start: "2026-12-08T09:30:00+00:00", slut: "2026-12-08T10:00:00+00:00" })), "10:30–11:00");
  assert.equal(klockslag(post({ heldag: true, start: "2026-12-08" })), null);
});

test("varje post leder till panelen där den bor", () => {
  assert.equal(postHref(post({ lank: { slag: "konversation", id: "t1" } }), "/dashboard"), "/dashboard/leads/konversationer?trad=t1");
  assert.equal(postHref(post({ lank: { slag: "lead", id: "p1" } }), "/dashboard"), "/dashboard/leads/alla?lead=p1");
  assert.equal(postHref(post({ lank: { slag: "uppgift", id: "u1" } }), "/forhandsvisning/crm"), "/forhandsvisning/crm/uppgifter?uppgift=u1");
  assert.equal(postHref(post({ lank: { slag: "samtal", id: "p2" } }), "/dashboard"), "/dashboard/leads/samtal?lead=p2");
  assert.equal(postHref(post({ lank: null }), "/dashboard"), null);
});

test("Lista är förval på telefon, Månad annars, och adressen går före", () => {
  assert.equal(lageUr(null, true), "lista");
  assert.equal(lageUr(null, false), "manad");
  assert.equal(lageUr("lista", false), "lista");
  assert.equal(lageUr("vecka", true), "lista");
});

test("listans intervall som rubrik", () => {
  assert.equal(intervallnamn("2026-12-04", "2026-12-17", "sv"), "4 dec–17 dec 2026");
  assert.equal(intervallnamn("2026-12-28", "2027-01-10", "en"), "28 Dec 2026–10 Jan 2027");
});

test("Kalender står under Kunder och syns med Leads eller tillägget", () => {
  const nav = readFileSync(new URL("./navigering.ts", import.meta.url), "utf8");
  // Postens uppgifter står i registret utan ikoner (lib/crm/vyregister.ts, planen 2026-12-04 del J2).
  const register = readFileSync(new URL("./vyregister.ts", import.meta.url), "utf8");
  assert.match(register, /fran\("kalender", "kunder", \{ produktEllerTillagg: \{ produkt: "leads", tillagg: "crm" \} \}\)/);
  // `narbar` lär sig "produkt eller tillägg" utan att ändra regeln för de andra posterna.
  assert.match(nav, /if \(post\.produktEllerTillagg && !lage\.products\.includes\(post\.produktEllerTillagg\.produkt\) && !harTillagg\(post\.produktEllerTillagg\.tillagg, lage\)\) return false;/);
  const sida = readFileSync(new URL("../../app/(app)/dashboard/kalender/page.tsx", import.meta.url), "utf8");
  assert.match(sida, /<KraverLeadsEllerTillagg>/);
});
