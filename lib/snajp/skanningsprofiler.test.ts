/**
 * Vilka profiler onboardingen startar hämtningen av webbplatsen med (P7).
 * Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { PAKET, PRODUKTER_FOR_PAKET } from "../pricing.ts";
import { sidkropp, skanningskropp, skanningsprofiler, startforsoketSparas } from "./skanningsprofiler.ts";

test("en kund med bara Leads får säljfakta ur sin webbplats", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.leads), ["salj"]);
});

test("en kund med bara Support får hämtningen som den var före P7", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.support), ["support"]);
});

test("en kund med båda får båda profilerna i samma hämtning", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.duo), ["support", "salj"]);
});

test("utan paketval gäller det standardrätten ger: Leads och Support", () => {
  // Granskningen 2026-12-05: null gav bara supporthämtningen, så en kund utan
  // paketval fick aldrig säljfakta till Iris.
  assert.deepEqual(skanningsprofiler(null), ["support", "salj"]);
});

test("knapparna skickar kundens profiler, inte supporthämtningen till alla", () => {
  // Före rättningen (2.9) skickade knapparna ingen profil, och en kund med bara
  // Leads fick supportutkast och inga säljfakta.
  assert.deepEqual(skanningskropp(" exempel.se ", ["leads"]), {
    webbplats: "exempel.se", spara: true, startad_av: "kund", profiler: ["salj"]
  });
  assert.deepEqual(skanningskropp("exempel.se", ["leads", "support"]).profiler, ["support", "salj"]);
  assert.deepEqual(skanningskropp("exempel.se", ["support"]).profiler, ["support"]);
  // Inga produkter som läser webbplatsen: fältet utelämnas, och backenden avgör.
  assert.equal("profiler" in skanningskropp("exempel.se", []), false);
  assert.equal("profiler" in skanningskropp("exempel.se", ["bookkeeping"]), false);
});

test("ett startförsök som inte nådde fram sparas, ett nej från backenden gör det inte", () => {
  // 422 har backenden redan sparat med skälet, och 2xx är en hämtning som startade.
  assert.equal(startforsoketSparas(202), false);
  assert.equal(startforsoketSparas(200), false);
  assert.equal(startforsoketSparas(422), false);
  // Allt annat nådde aldrig fram till en hämtning: taket, ett fel i tjänsten, ingen kontakt.
  assert.equal(startforsoketSparas(429), true);
  assert.equal(startforsoketSparas(500), true);
  assert.equal(startforsoketSparas(503), true);
  assert.equal(startforsoketSparas(null), true);
});

test("varje paket i prislistan startar en hämtning", () => {
  for (const paket of PAKET) {
    assert.ok(skanningsprofiler(PRODUKTER_FOR_PAKET[paket.id]).length >= 1, `${paket.id} startar ingen hämtning`);
  }
});

test("produkter som inte läser webbplatsen ger ingen profil", () => {
  assert.deepEqual(skanningsprofiler(["bookkeeping"]), []);
  assert.deepEqual(skanningsprofiler([]), []);
});

test("Lägg till sida skickar bara adresserna, med kundens profiler och utan webbplats", () => {
  assert.deepEqual(sidkropp([" https://exempel.test/om ", ""], PRODUKTER_FOR_PAKET.leads), {
    spara: true,
    startad_av: "kund",
    adresser: ["https://exempel.test/om"],
    profiler: ["salj"]
  });
});

test("Hämta om märker anropet, så att källan inte räknas som tillagd av kunden", () => {
  const k = sidkropp(["https://exempel.test/priser"], null, true);
  assert.equal(k.hamta_om, true);
  assert.deepEqual(k.profiler, ["support", "salj"]);
  assert.equal("webbplats" in k, false);
});
