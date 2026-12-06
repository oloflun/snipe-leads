import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ettKlickStatus } from "./avregistreringsutfall.ts";

const las = (vag: string) => readFileSync(new URL(vag, import.meta.url), "utf8");

test("ett klick svarar 200 också för en okänd kod, så att adressen inte går att pröva", () => {
  assert.equal(ettKlickStatus("avregistrerad"), 200);
  assert.equal(ettKlickStatus("redan_avregistrerad"), 200);
  assert.equal(ettKlickStatus("okand_token"), 200);
  assert.equal(ettKlickStatus("fel"), 503);
});

test("ett klick utan bekräftelse finns bara som POST: GET avregistrerar ingen", () => {
  const route = las("../app/api/avregistrera/[kod]/route.ts");
  assert.match(route, /export async function POST/);
  assert.match(route, /losIn\(/);
  assert.doesNotMatch(route.split("export async function GET")[1] ?? route.split("export function GET")[1] ?? "", /losIn/);
});

test("GET på List-Unsubscribe-adressen leder människan till sidan med knappen (303 till /a/<kod>)", () => {
  // Granskningen 2026-12-06, S4: klienter utan one-click öppnar adressen i webbläsaren
  // (RFC 2369). Förut fick mottagaren en tom 405. 303 har ingen sidoeffekt, så en
  // länkskanner avregistrerar fortfarande ingen.
  const get = las("../app/api/avregistrera/[kod]/route.ts").split(/export (?:async )?function GET/)[1] ?? "";
  assert.match(get, /status: 303/);
  assert.match(get, /Location: `\/a\/\$\{encodeURIComponent\(kod\)\}`/);
  assert.doesNotMatch(get, /405/);
});

test("provlänken /a/prov avregistrerar aldrig och säger att det är ett prov, på båda språken", () => {
  // Granskningen 2026-12-06, M1: provmejlet och kopian av leadets svar går till kunden, och
  // fotens länk byts där mot /a/prov (snajp-support/app/leads/utskicksfot.py: med_provlank).
  const sida = las("../app/a/prov/page.tsx");
  assert.doesNotMatch(sida, /losIn|avregistrera_via_token|"use server"|<form/);
  assert.match(sida, /sv: "Det här är ett prov, ingen avregistreras\."/);
  assert.match(sida, /en: "This is a test, no one is unsubscribed\."/);
  assert.match(sida, /robots: \{ index: false, follow: false \}/);
});
