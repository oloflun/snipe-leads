/** Kör: node --test lib/crm/kopiera.test.ts */
import { test } from "node:test";
import assert from "node:assert/strict";
import { kopiera } from "./kopiera.ts";

test("utan urklipp (osäkert sammanhang) kastar kopieringen inte, den säger att det inte gick", async () => {
  assert.equal(await kopiera("info@exempel.test", {}), false);
  assert.equal(await kopiera("info@exempel.test", undefined), false);
  assert.equal(await kopiera("info@exempel.test", { clipboard: {} }), false);
});

test("ett urklipp som vägrar ger false, ett som tar emot ger true", async () => {
  assert.equal(await kopiera("x", { clipboard: { writeText: () => Promise.reject(new Error("nekad")) } }), false);
  let fick = "";
  assert.equal(await kopiera("info@exempel.test", { clipboard: { writeText: async (t) => void (fick = t) } }), true);
  assert.equal(fick, "info@exempel.test");
});
