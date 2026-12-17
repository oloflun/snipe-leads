/**
 * Dirigentens interna händelse på valt språk. Kör: node --test "lib/**\/*.test.ts"
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { handelsetext } from "./dirigentenshandelse.ts";

test("eskaleringen får adminytans ord på engelska", () => {
  assert.equal(
    handelsetext("Den kodande agenten eskalerade (main_vantade_for_lange).", "en"),
    "The coding agent escalated: Nobody merged the pull request to main in seven days"
  );
});

test("sorteringens överlämning får adminytans ord på svenska", () => {
  assert.equal(
    handelsetext("Sorteringen lämnade över (main_stangd).", "sv"),
    "Sorteringen lämnade över: Ändringsbegäran mot main stängdes utan att slås ihop"
  );
});

test("en okänd kod visas som den kom", () => {
  assert.equal(handelsetext("Den kodande agenten eskalerade (ny_kod).", "en"), "The coding agent escalated: ny_kod");
});

test("annan text visas som den skrevs", () => {
  const egen = "Kunden ringde, vi tittar i morgon (se F-058).";
  assert.equal(handelsetext(egen, "en"), egen);
  assert.equal(handelsetext("Den kodande agenten eskalerade (kod). Mer text", "en"), "Den kodande agenten eskalerade (kod). Mer text");
});
