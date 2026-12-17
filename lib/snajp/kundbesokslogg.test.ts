/**
 * Kundbesökets rad i åtkomstloggen. Kör: node --test "lib/**\/*.test.ts"
 *
 * Raden får aldrig bära ett id, en adress eller en frågesträng, bara ett
 * riktigt kundbesök loggas, och ett fel i loggen fäller aldrig anropet.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { kundbesokSkaLoggas, loggaKundbesok, type Besokare } from "./kundbesokslogg.ts";

const BESOK: Besokare = { impersonerar: true, isDemo: false, userId: "admin-1", slug: "acme" };

function inspelare() {
  const anrop: { userId: string; sql: string; parametrar: unknown[] }[] = [];
  return {
    anrop,
    kor: async (userId: string, sql: string, parametrar: unknown[]) => {
      anrop.push({ userId, sql, parametrar });
      return [];
    }
  };
}

test("bara ett riktigt kundbesök loggas", () => {
  assert.equal(kundbesokSkaLoggas(BESOK), true);
  assert.equal(kundbesokSkaLoggas({ ...BESOK, impersonerar: false }), false);
  assert.equal(kundbesokSkaLoggas({ ...BESOK, isDemo: true }), false);
});

test("raden bär metoden och ruttens mall, aldrig id eller frågesträng", async () => {
  const { anrop, kor } = inspelare();
  await loggaKundbesok(
    kor,
    BESOK,
    "get",
    "/api/leads/prospects/6f1c2a34-9b7e-4c1d-8a55-0d2e3f4a5b6c?sok=anna%40exempel.se&is_test=true"
  );
  assert.equal(anrop.length, 1);
  assert.equal(anrop[0].userId, "admin-1");
  assert.match(anrop[0].sql, /logga_kundbesok\(\$1, \$2, \$3\)/);
  assert.deepEqual(anrop[0].parametrar, ["acme", "GET", "/api/leads/prospects/{id}"]);
  const text = JSON.stringify(anrop[0].parametrar);
  for (const forbjudet of ["6f1c2a34", "anna", "exempel", "sok=", "is_test", "?"]) {
    assert.ok(!text.includes(forbjudet), `raden bär ${forbjudet}`);
  }
});

test("en adress eller ett organisationsnummer i vägen blir {id}", async () => {
  const { anrop, kor } = inspelare();
  await loggaKundbesok(kor, BESOK, "POST", "/api/crm/v1/companies/5560001234/people/anna@exempel.se");
  assert.deepEqual(anrop[0].parametrar, ["acme", "POST", "/api/crm/v1/companies/{id}/people/{id}"]);
});

test("granskarens session ger aldrig en rad per anrop", async () => {
  // Granskarens besök står som en rad per ärende, skriven av backenden när biljetten löses in
  // (planen 2026-12-13, uppgift 2.6). Också om ett framtida uppslag skulle märka sessionen som
  // ett kundbesök skriver proxyn ingen rad för den.
  const granskare = { ...BESOK, granskare: { arendeId: "a", giltigTill: "2026-12-14T10:00:00Z" } };
  assert.equal(kundbesokSkaLoggas(granskare), false);
  const { anrop, kor } = inspelare();
  await loggaKundbesok(kor, granskare, "GET", "/api/inbox");
  assert.equal(anrop.length, 0);
});

test("kundens egna anrop och demokontot ger ingen rad", async () => {
  const { anrop, kor } = inspelare();
  await loggaKundbesok(kor, { ...BESOK, impersonerar: false }, "GET", "/api/inbox");
  await loggaKundbesok(kor, { ...BESOK, isDemo: true }, "GET", "/api/inbox");
  assert.equal(anrop.length, 0);
});

test("ett fel i loggen fäller aldrig anropet", async () => {
  const fel = console.error;
  const utskrivet: string[] = [];
  console.error = (...delar: unknown[]) => void utskrivet.push(delar.map(String).join(" "));
  try {
    await loggaKundbesok(
      async () => {
        throw new Error("databasen svarar inte");
      },
      BESOK,
      "GET",
      "/api/leads/prospects/6f1c2a34-9b7e-4c1d-8a55-0d2e3f4a5b6c"
    );
  } finally {
    console.error = fel;
  }
  assert.equal(utskrivet.length, 1);
  assert.ok(!utskrivet[0].includes("6f1c2a34"), "serverloggen bär inte vägen");
});
