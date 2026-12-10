import assert from "node:assert/strict";
import { test } from "node:test";
import { FELBESKED, RAPPORTFONSTER_MS, RAPPORTTAK, farSkickas, rapportkropp, renVag, skaRapporteras } from "./felrapport.ts";

test("alla 5xx rapporteras, och varje 4xx som inte hör till det vanliga flödet", () => {
  for (const status of [500, 502, 503, 504, 599, 400, 405, 413, 415, 418]) assert.equal(skaRapporteras(status), true, String(status));
  for (const status of [200, 204, 302, 401, 403, 404, 409, 422, 429, 0, 600, Number.NaN]) assert.equal(skaRapporteras(status), false, String(status));
});

test("vägen tvättas: ingen värd, ingen frågesträng, id:n blir :id", () => {
  assert.equal(renVag("https://snajp.se/api/snajp-support/leads/prospects/3f0a1b2c-4d5e-6f70-8a9b-c0d1e2f30456?q=anna@example.com"), "/api/snajp-support/leads/prospects/:id");
  assert.equal(renVag("/dashboard/leads/korningar/1234567/steg#topp"), "/dashboard/leads/korningar/:id/steg");
  assert.equal(renVag("/dashboard/leads/alla?lead=3f0a1b2c"), "/dashboard/leads/alla");
  assert.equal(renVag("/dashboard/oversikt"), "/dashboard/oversikt");
  for (const ogiltig of ["", "dashboard/oversikt", "//ond.example/x", "/dashboard/med blank", null, undefined]) assert.equal(renVag(ogiltig), "/", String(ogiltig));
});

test("rapportens kropp bär bara felets yttre form", () => {
  assert.deepEqual(
    rapportkropp({ kod: 502, vag: "/api/snajp-support/leads/korningar?antal=5", metod: "post", referens: "a1b2c3d4e5f60718", feltyp: "fetch" }),
    { vag: "/api/snajp-support/leads/korningar", feltyp: "fetch", kod: 502, metod: "POST", referens: "a1b2c3d4e5f60718" }
  );
  // En felgräns har ingen kod och ingen metod, och en referens med annat än id-tecken tvättas.
  assert.deepEqual(rapportkropp({ kod: null, vag: "/dashboard/leads/alla", referens: "anna@example.com <script>", feltyp: "felgrans" }), {
    vag: "/dashboard/leads/alla",
    feltyp: "felgrans",
    referens: "annaexample.comscript"
  });
  assert.deepEqual(rapportkropp({ kod: 200, vag: "/dashboard/oversikt", metod: "TRACE", feltyp: "fetch" }), { vag: "/dashboard/oversikt", feltyp: "fetch" });
});

test("felgränsens felklass följer med, men aldrig text som inte är ett klassnamn", () => {
  assert.deepEqual(rapportkropp({ kod: null, vag: "/admin", feltyp: "felgrans", felnamn: "ChunkLoadError" }), {
    vag: "/admin",
    feltyp: "felgrans",
    felnamn: "ChunkLoadError"
  });
  for (const felnamn of ["Error", "anna@example.com", "Type Error", "x".repeat(41), "", null])
    assert.equal(rapportkropp({ kod: null, vag: "/admin", feltyp: "felgrans", felnamn })?.felnamn, undefined, String(felnamn));
  // Ett fetch-fel bär sin kod; klassen hör bara till felgränsen.
  assert.equal(rapportkropp({ kod: 500, vag: "/api/x", feltyp: "fetch", felnamn: "TypeError" })?.felnamn, undefined);
});

test("rapportvägens egna fel rapporteras aldrig", () => {
  assert.equal(rapportkropp({ kod: 500, vag: "/api/felrapport", metod: "POST", feltyp: "fetch" }), null);
  assert.equal(rapportkropp({ kod: 500, vag: "https://snajp.se/api/felrapport?x=1", feltyp: "fetch" }), null);
});

test("samma fel skickas en gång per fönster, och högst ett tak av olika fel", () => {
  const minne = new Map<string, number>();
  assert.equal(farSkickas("a", 0, minne), true);
  assert.equal(farSkickas("a", 1000, minne), false);
  assert.equal(farSkickas("a", RAPPORTFONSTER_MS, minne), true);
  const fullt = new Map<string, number>();
  for (let i = 0; i < RAPPORTTAK; i++) assert.equal(farSkickas(`fel-${i}`, 0, fullt), true);
  assert.equal(farSkickas("ett-till", 1, fullt), false);
  // När fönstret gått släpps nya fel fram igen.
  assert.equal(farSkickas("ett-till", RAPPORTFONSTER_MS + 1, fullt), true);
});

test("beskedet finns på båda språken och bär inga koder", () => {
  for (const text of [FELBESKED.sv, FELBESKED.en]) {
    assert.ok(text.length > 40);
    assert.doesNotMatch(text, /\d{3}|HTTP|digest|kod|code/i);
  }
  assert.match(FELBESKED.sv, /support/);
  assert.match(FELBESKED.en, /support/);
});
