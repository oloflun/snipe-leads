/**
 * Den skyddade uteslutningslistans räkning i webbläsaren. Kör: node --test "lib/**\/*.test.ts"
 *
 * Vektorerna är gemensamma med servern (snajp-support/tests/leads/test_skyddad_lista.py):
 * ger de två sidorna olika summor känner Iris inte igen kundens kunder.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fragerad, namnnyckel, orgnrNyckel, saltnyckel, summanycklar, summor, vardnamn, type Uteslutningsrad } from "./uteslutning.ts";

type Fall = { in: Uteslutningsrad; nycklar: string[]; summor: string[] };
const vektorer = JSON.parse(readFileSync(path.join(import.meta.dirname, "../../tests/fixtures/uteslutning_vektorer.json"), "utf8")) as { salt: string; fall: Fall[] };

test("vektorerna: webbläsaren räknar serverns nycklar", () => {
  assert.ok(vektorer.fall.length >= 10);
  for (const fall of vektorer.fall) assert.deepEqual(summanycklar(fall.in), fall.nycklar, JSON.stringify(fall.in));
});

test("vektorerna: webbläsaren räknar serverns summor", async () => {
  const nyckel = await saltnyckel(vektorer.salt);
  for (const fall of vektorer.fall) assert.deepEqual(await summor(nyckel, fall.in), fall.summor, JSON.stringify(fall.in));
});

test("summorna är 64 hextecken och bär aldrig klartexten", async () => {
  const nyckel = await saltnyckel(vektorer.salt);
  const ut = await summor(nyckel, { namn: "Byggarna Berggren AB", orgnr: "556036-0793", webbplats: "byggarna-berggren.se" });
  assert.equal(ut.length, 3);
  for (const s of ut) {
    assert.match(s, /^[0-9a-f]{64}$/);
    assert.ok(!s.includes("5560360793"));
  }
});

test("ett annat salt ger andra summor", async () => {
  const rad = { namn: "Byggarna Berggren AB", orgnr: "556036-0793" };
  const a = await summor(await saltnyckel(vektorer.salt), rad);
  const b = await summor(await saltnyckel("6b".repeat(32)), rad);
  assert.notDeepEqual(a, b);
});

test("ett ogiltigt salt räknar ingenting", async () => {
  await assert.rejects(saltnyckel("abc"));
  await assert.rejects(saltnyckel("Z".repeat(64)));
});

test("namnet: bolagsform, skiljetecken och versaler skiljer inte två bolag åt", () => {
  assert.equal(namnnyckel("Volvo AB (publ)"), "volvo");
  assert.equal(namnnyckel("AB Volvo"), "volvo");
  assert.equal(namnnyckel("VOLVO  aktiebolag"), "volvo");
  assert.equal(namnnyckel("Åkesson & Söner HB"), "åkesson och söner");
  assert.equal(namnnyckel("AB"), "ab");
});

test("numret: streck, sekel, momsnummer och kalkylbladets tal ger samma nyckel", () => {
  for (const v of ["556036-0793", "5560360793", "165560360793", "SE556036079301", "5560360793.0", 5560360793]) assert.equal(orgnrNyckel(v), "orgnr:5560360793", String(v));
  for (const v of ["", null, undefined, "12345", "55603607931"]) assert.equal(orgnrNyckel(v), null, String(v));
});

test("värdnamnet: schema, www, sökväg, port och inloggning räknas inte", () => {
  assert.equal(vardnamn("https://www.Exempel.se/om-oss?x=1"), "exempel.se");
  assert.equal(vardnamn("exempel.se:8080"), "exempel.se");
  assert.equal(vardnamn("Kim@Exempel.SE"), "exempel.se");
  assert.equal(vardnamn("inte en adress"), null);
  assert.equal(vardnamn("exempel"), null);
  assert.equal(vardnamn(""), null);
});

test("frågan prövas som nummer, namn och adress", () => {
  assert.deepEqual(summanycklar(fragerad(" 556036-0793 ")), ["orgnr:5560360793", "namn:556036 0793"]);
  assert.deepEqual(summanycklar(fragerad("byggarna-berggren.se")), ["namn:byggarna berggren se", "doman:byggarna-berggren.se"]);
  assert.deepEqual(summanycklar(fragerad("Byggarna Berggren AB")), ["namn:byggarna berggren"]);
  assert.deepEqual(summanycklar(fragerad("info@byggarna-berggren.se")), ["namn:info byggarna berggren se", "doman:byggarna-berggren.se"]);
});
