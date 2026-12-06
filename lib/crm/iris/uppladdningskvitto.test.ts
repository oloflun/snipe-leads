/**
 * Kvittot för en sats till den skyddade listan (granskningen 2026-12-06, småsakerna):
 * dubbletter och rader med bara en allmän domän räknas var för sig. Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { uppladdningensHopp } from "./uppladdningskvitto.ts";

test("dubbletter, allmänna domäner och rader utan något att räkna på hålls isär", () => {
  assert.deepEqual(uppladdningensHopp({ hoppade_over: 3, dubbletter: 1, allman_doman: 2 }, 4), { dubbletter: 1, allman_doman: 2, utan_bolag: 4 });
});

test("ett svar utan fälten räknas som förut: allt som dubbletter", () => {
  assert.deepEqual(uppladdningensHopp({ hoppade_over: 5 }, 0), { dubbletter: 5, allman_doman: 0, utan_bolag: 0 });
});
