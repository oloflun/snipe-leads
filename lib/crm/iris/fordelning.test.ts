/**
 * Översiktens räkning Att bearbeta. Kör: node --test lib/crm/iris/fordelning.test.ts
 *
 * Sett hos testkunden i main 2026-12-01: översikten sa "Att bearbeta 2" och listan visade 0,
 * eftersom listan lägger provkörda leads i en egen vy och översikten räknade med dem.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { arBearbetat, attBearbetaAv } from "./fordelning.ts";

const VAG = { bada: 0, telefon: 0, mejl: 0, saknas: 0 };

test("provkörda leads räknas inte som att bearbeta", () => {
  const f = { antal: 2, status: { new: 2 }, kontaktvag: VAG, provkorda: 2, status_provkorda: { new: 2 } };
  assert.deepEqual(attBearbetaAv(f), { attBearbeta: 0, iListan: 0 });
});

test("skarpa leads före utskick räknas, kontaktade gör det inte", () => {
  const f = {
    antal: 9,
    status: { researching: 1, new: 4, ready: 2, contacted: 2 },
    kontaktvag: VAG,
    provkorda: 3,
    status_provkorda: { new: 2, contacted: 1 }
  };
  assert.deepEqual(attBearbetaAv(f), { attBearbeta: 5, iListan: 6 });
});

test("en äldre backend utan de nya fälten räknas som förut", () => {
  const f = { antal: 3, status: { new: 2, ready: 1 }, kontaktvag: VAG };
  assert.deepEqual(attBearbetaAv(f), { attBearbeta: 3, iListan: 3 });
});

test("talen blir aldrig negativa om fälten inte stämmer med varandra", () => {
  const f = { antal: 1, status: { new: 1 }, kontaktvag: VAG, provkorda: 4, status_provkorda: { new: 4 } };
  assert.deepEqual(attBearbetaAv(f), { attBearbeta: 0, iListan: 0 });
});

test("leads med godkänt utkast räknas inte som att bearbeta", () => {
  const f = {
    antal: 6,
    status: { new: 4, ready: 2 },
    kontaktvag: VAG,
    provkorda: 1,
    status_provkorda: { new: 1 },
    status_godkanda: { new: 1, ready: 1 }
  };
  assert.deepEqual(attBearbetaAv(f), { attBearbeta: 3, iListan: 5 });
});

// Vyn Bearbetade i leadslistan (Sebbes beslut 2026-12-04): samma gräns som räkningen ovan.
test("ett lead är bearbetat när statusen lämnat research, ny och redo", () => {
  for (const status of ["researching", "new", "ready"]) assert.equal(arBearbetat({ status }), false, status);
  for (const status of ["contacted", "replied", "meeting", "won", "lost"]) assert.equal(arBearbetat({ status }), true, status);
});

test("ett godkänt utkast gör leadet bearbetat innan det är skickat", () => {
  assert.equal(arBearbetat({ status: "ready", utkast_status: "godkant" }), true);
  assert.equal(arBearbetat({ status: "new", utkast_status: "vantar" }), false);
  assert.equal(arBearbetat({ status: "new", utkast_status: null }), false);
});
