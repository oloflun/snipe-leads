import assert from "node:assert/strict";
import { test } from "node:test";
import {
  FELBESKED,
  RAPPORTFONSTER_MS,
  RAPPORTTAK,
  SPARRADER,
  farSkickas,
  granskarePa,
  rapportkropp,
  renSpar,
  renVag,
  skaRapporteras,
  sparUrFel
} from "./felrapport.ts";

/** Ett fel som det ser ut i Chromium: rubrikraden bär meddelandet, raderna under spåret. */
function chromiumfel(meddelande: string): { name: string; message: string; stack: string } {
  return {
    name: "TypeError",
    message: meddelande,
    stack: [
      `TypeError: ${meddelande}`,
      "    at hamtaLista (https://kund.example.se/_next/static/chunks/app/leads/page-abc123.js?v=1:1:4521)",
      "    at async Object.ladda [as load] (webpack-internal:///(app-pages-browser)/./components/crm/Lista.tsx:88:17)",
      "    at new Vy (https://kund.example.se/_next/static/chunks/vy.js:3:9)",
      "    at https://kund.example.se/_next/static/chunks/main.js#x:2:10"
    ].join("\n")
  };
}

test("spåret bär filnamn, funktionsnamn och rader, aldrig värden eller meddelandet", () => {
  const spar = sparUrFel(chromiumfel("Kunde inte spara anna@example.com"));
  assert.equal(spar, ["page-abc123.js:1:4521 hamtaLista", "Lista.tsx:88:17 Object.ladda", "vy.js:3:9 Vy", "main.js:2:10 ?"].join("\n"));
  // Ingen värd (en kunds egen domän), ingen frågesträng, ingen mejladress.
  assert.doesNotMatch(spar ?? "", /example|@|\?v=|https?:/);
});

test("ett felmeddelande med en mejladress i når aldrig rapporten", () => {
  // Meddelandet kan försöka se ut som spårrader: det tas bort innan raderna läses.
  const fel = chromiumfel("Kontakten anna@example.com saknas\n    at anna@example.com (lista.js:1:1)\nanna.svensson@kund.js:4:2");
  const kropp = rapportkropp({ kod: null, vag: "/dashboard/leads", feltyp: "felgrans", felnamn: fel.name, spar: sparUrFel(fel) });
  assert.ok(kropp?.spar);
  assert.doesNotMatch(JSON.stringify(kropp), /anna|example|@/);
  // Också när meddelandet inte går att skilja ut faller raden som inte är ett funktionsnamn.
  assert.equal(sparUrFel({ stack: "Error\n    at anna@example.com (lista.js:1:1)" }), "lista.js:1:1 ?");
  assert.equal(sparUrFel({ stack: "Error\nskicka till anna@example.com:12:3" }), null);
});

test("Firefox och Safari skriver spåret som funktion@adress", () => {
  const stack = "hamtaLista@https://kund.example.se/_next/static/chunks/page-abc123.js:1:4521\n@https://kund.example.se/main.js:2:10\n";
  assert.equal(sparUrFel({ message: "x", stack }), "page-abc123.js:1:4521 hamtaLista\nmain.js:2:10 ?");
});

test("spåret är kort och tål vad som helst", () => {
  const djup = Array.from({ length: 30 }, (_, i) => `    at f${i} (https://snajp.se/a.js:${i + 1}:1)`).join("\n");
  assert.equal(sparUrFel({ stack: `Error: x\n${djup}` })?.split("\n").length, SPARRADER);
  for (const fel of [null, undefined, "text", 5, {}, { stack: 5 }, { stack: "" }, { stack: "Error: bara text" }]) assert.equal(sparUrFel(fel), null, String(fel));
});

test("rapporten släpper bara igenom spårrader i fast form", () => {
  assert.equal(renSpar("page.js:1:4521 hamtaLista\napp/leads/korning.py:88 kor\nmain.js:2 ?"), "page.js:1:4521 hamtaLista\napp/leads/korning.py:88 kor\nmain.js:2 ?");
  for (const rad of ["anna@example.com:1 x", "example.com:1 x", "../hemlig.py:1 x", "/etc/x.py:1 x", "a//b.js:1 x", "page.js x", "page.js:1 anna@example.com", "page.js:1 med blank", `${"a".repeat(90)}.js:1 x`])
    assert.equal(renSpar(rad), null, rad);
  assert.equal(renSpar(Array.from({ length: 20 }, (_, i) => `a.js:${i + 1} f`).join("\n"))?.split("\n").length, SPARRADER);
  assert.equal(renSpar(null), null);
  assert.equal(rapportkropp({ kod: null, vag: "/dashboard", feltyp: "felgrans", spar: "anna@example.com:1 x" })?.spar, undefined);
});

test("spåret går vidare till backenden bara när GRANSKARE_PA är på", () => {
  assert.equal(granskarePa({}), false);
  assert.equal(granskarePa({ GRANSKARE_PA: "0" }), false);
  assert.equal(granskarePa({ GRANSKARE_PA: "nej" }), false);
  for (const varde of ["1", "true", "ja", "on", " TRUE "]) assert.equal(granskarePa({ GRANSKARE_PA: varde }), true, varde);
});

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
