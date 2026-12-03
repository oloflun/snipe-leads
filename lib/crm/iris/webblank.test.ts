/**
 * Tillägget Spårad webbplatslänk i gränssnittet (lib/crm/iris/webblank.ts, docs/crm/SPARAD-LANK.md).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { BESOKSRAD, besoksrad, harAdress, webbfaltAv, webbhandelse, webbkropp } from "./webblank.ts";

test("fälten följer produkterna, och en adress för alla fyller varje fält", () => {
  assert.deepEqual(webbfaltAv([], "https://acme.test"), { "": "https://acme.test" });
  assert.deepEqual(webbfaltAv(["Växel", "Mobil"], { växel: "https://acme.test/vaxel" }), { Växel: "https://acme.test/vaxel", Mobil: "" });
  assert.deepEqual(webbfaltAv(["Växel"], "https://acme.test"), { Växel: "https://acme.test" });
});

test("kroppen tar bort tomma fält, och tomt betyder ingen länk", () => {
  assert.equal(webbkropp([], { "": "  https://acme.test  " }), "https://acme.test");
  assert.deepEqual(webbkropp(["Växel", "Mobil"], { Växel: "https://acme.test", Mobil: " " }), { Växel: "https://acme.test" });
  assert.deepEqual(webbkropp(["Växel"], { Växel: "" }), {});
  assert.equal(harAdress({ Växel: " " }), false);
  assert.equal(harAdress("https://acme.test"), true);
});

test("ett klick visas aldrig som ett besök", () => {
  assert.equal(besoksrad({ besok: 1, klick: 1, skanner_misstankt: false }), "besokt");
  assert.equal(besoksrad({ besok: 0, klick: 3, skanner_misstankt: false }), "oppnad");
  assert.equal(besoksrad({ besok: 0, klick: 0, skanner_misstankt: true }), "skanner");
  assert.notEqual(BESOKSRAD.oppnad.sv, BESOKSRAD.besokt.sv);
  assert.equal(webbhandelse("besok").sv, "Besökte er webbplats");
  assert.equal(webbhandelse("klick").sv, "Öppnade länken till er webbplats");
});
