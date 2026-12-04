/**
 * Pågår nu i Leads-översikten (OV-027): bara körningar i läget Pågår räknas
 * som pågående, de väntande (köad, pausad, letar vidare, avbryts) står för sig,
 * så att foten och ringen Hur körningarna slutade säger samma sak.
 * Kör: node --test lib/crm/iris/pagarnu.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { lage, pagarNu, type Korning, type KorningsRad } from "./korning.ts";

const motor = (k: Partial<Korning> = {}): Korning => ({ mal: 10, levererade: 2, undersokta: 5, pagaende: 1, klar: false, ...k });
const rad = (status: KorningsRad["status"], korning: Korning | null): KorningsRad => ({
  job_id: Math.random().toString(36).slice(2),
  status,
  scope: "batch",
  is_test: false,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: null,
  completed_at: null,
  error: null,
  korning
});

test("bara läget Pågår räknas som pågående", () => {
  const rader = [
    rad("processing", motor()),
    rad("completed", motor({ klar: true, levererade: 10 })),
    rad("failed", motor())
  ];
  assert.deepEqual(pagarNu(rader), { pagar: 1, vantar: [] });
});

test("köade, pausade, vilande och de som avbryts står för sig", () => {
  const rader = [
    rad("processing", motor()),
    rad("processing", motor({ vilande: { sedan: "2026-11-30T08:00:00Z", skal: "slut" } })),
    rad("processing", motor({ vilande: { sedan: "2026-11-29T08:00:00Z", skal: "slut" } })),
    rad("queued", null),
    rad("processing", motor({ styrning: "paus" })),
    rad("processing", motor({ styrning: "avbruten" }))
  ];
  assert.deepEqual(pagarNu(rader), {
    pagar: 1,
    vantar: [
      { lage: "vilar", antal: 2 },
      { lage: "koad", antal: 1 },
      { lage: "pausad", antal: 1 },
      { lage: "avbryts", antal: 1 }
    ]
  });
});

test("talet är samma som läget Pågår som ringen räknar", () => {
  const rader = [rad("processing", motor()), rad("queued", motor()), rad("processing", motor({ vilande: { sedan: "x", skal: "y" } }))];
  assert.equal(pagarNu(rader).pagar, rader.filter((r) => lage(r) === "pagar").length);
});

test("ingen körning igång", () => {
  assert.deepEqual(pagarNu([]), { pagar: 0, vantar: [] });
});
