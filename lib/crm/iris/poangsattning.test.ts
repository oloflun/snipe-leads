/**
 * Poängsättningen under huven syns aldrig för kunden (Antons fynd i development 2026-12-06):
 * leadpanelen visade "Förbedömning: förbedömning 0.0 av 3 · bra lead 15 % · prioritet låg".
 * API:t lämnar `jev` bara med adminbeviset (snajp-support/app/leads/webbpool.py: POANGFALT,
 * tests/api/test_poangsattning_dold.py). Rutan i panelen togs bort i fda705c6.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("leadpanelen ritar ingen förbedömning, och API:t lämnar den bara till plattformsadmin", () => {
  const panel = readFileSync(new URL("../../../components/crm/app/iris/LeadPanel.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(panel, /post\.jev/);
  const backend = readFileSync(new URL("../../../snajp-support/app/leads/webbpool.py", import.meta.url), "utf8");
  assert.match(backend, /POANGFALT = \("jev",\)/);
});
