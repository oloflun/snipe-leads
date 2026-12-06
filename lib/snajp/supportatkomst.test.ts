/**
 * Supportåtkomstens grind på webben. Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { SUPPORTATKOMST_SAKNAS, kundbesokTillatet, supportatkomstKravs } from "./supportatkomst.ts";

const ja = async () => true;
const nej = async () => false;

test("flaggan är av som standard, och bara 1 eller true slår på den", () => {
  assert.equal(supportatkomstKravs({}), false);
  assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: "" }), false);
  assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: "0" }), false);
  assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: "nej" }), false);
  assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: "1" }), true);
  assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: " TRUE " }), true);
});

test("flaggan av: kundbesöket går som förut och frågan ställs aldrig", async () => {
  let fragad = 0;
  const galler = async () => {
    fragad += 1;
    return false;
  };
  assert.equal(await kundbesokTillatet("kunden", "demo", galler, {}), true);
  assert.equal(fragad, 0);
});

test("flaggan på: kundens val avgör", async () => {
  const env = { SUPPORTATKOMST_KRAVS: "1" };
  assert.equal(await kundbesokTillatet("kunden", "demo", ja, env), true);
  assert.equal(await kundbesokTillatet("kunden", "demo", nej, env), false);
});

test("flaggan på: demokontot berörs inte", async () => {
  assert.equal(await kundbesokTillatet("demo", "demo", nej, { SUPPORTATKOMST_KRAVS: "1" }), true);
});

test("flaggan på: en fråga som inte går att ställa nekar", async () => {
  const trasig = async (): Promise<boolean> => {
    throw new Error("databasen svarar inte");
  };
  assert.equal(await kundbesokTillatet("kunden", "demo", trasig, { SUPPORTATKOMST_KRAVS: "1" }), false);
  // Ett svar som inte är exakt sant räknas inte som ja.
  const konstigt = (async () => "ja") as unknown as () => Promise<boolean>;
  assert.equal(await kundbesokTillatet("kunden", "demo", konstigt, { SUPPORTATKOMST_KRAVS: "1" }), false);
});

// Granskningen 2026-12-06 (småsakerna): ett nätfel när frågan ställs är inte ett nej från kunden.
test("besöksbeskedet skiljer ett nej från en fråga som inte gick fram", async () => {
  const { besoksbesked, SUPPORTATKOMST_OKAND } = await import("./supportatkomst.ts");
  assert.equal(besoksbesked(true), null);
  assert.deepEqual(besoksbesked(false), SUPPORTATKOMST_SAKNAS);
  assert.deepEqual(besoksbesked(null), SUPPORTATKOMST_OKAND);
  assert.notEqual(SUPPORTATKOMST_OKAND.sv, SUPPORTATKOMST_SAKNAS.sv);
  assert.match(SUPPORTATKOMST_OKAND.en, /try again/i);
});

// Granskningen 2026-12-06 (2g): samma tolkning som api (snajp-support/tests/api/test_supportatkomst_flagga.py).
test("flaggan: bara 1 och true är på, som i api; yes, on och t är av", () => {
  for (const v of ["1", "true", "TRUE", "True", " true "]) assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: v }), true, v);
  for (const v of ["yes", "on", "t", "y", "2", "false", "0", "ja", ""]) assert.equal(supportatkomstKravs({ SUPPORTATKOMST_KRAVS: v }), false, v);
});
