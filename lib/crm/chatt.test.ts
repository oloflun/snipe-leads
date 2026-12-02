/**
 * Testchatten i Kundtjänst (steg 5.8, SU-070 till SU-088). Kör: node --test lib/crm/chatt.test.ts
 *
 * Beteendet är dagens components/snajp/SupportChat.tsx i läget testMode, och
 * svarens form backendens (snajp-support/app/api/chat.py) och proxyns
 * (app/api/snajp-support/_auth.ts, _lib.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  FELTEXTER,
  JOBBPOLL_OMFORSOK_MS,
  MAX_FRAGA,
  POLL_FORSOK,
  SAND_OMFORSOK_MS,
  TIMEOUT_TEXTER,
  backendtext,
  chattkropp,
  chattverktyg,
  fastext,
  forslagsinnehall,
  historik,
  identitet,
  kanSkicka,
  kbFilslag,
  nastaSamtalspaus,
  nedskalning,
  nyaForslag,
  nyaMedarbetarsvar,
  omforsokbar,
  pollpaus,
  pdfForStor,
  sammanfoga,
  slumpad,
  titelUrFilnamn,
  tolkaJobb,
  tolkaSandsvar
} from "./chatt.ts";

const LASBARA = [".txt", ".md", ".markdown", ".csv", ".json", ".html", ".htm"];

// ---- Sändningen ---------------------------------------------------------------------------

test("frågan skickas med testchattens kropp: is_test och kanal web, aldrig en tenant (SU-070, SU-084)", () => {
  const k = chattkropp({ fraga: "  Vad kostar det?  ", klientId: "k1", sessionId: "s1", bild: null });
  assert.equal(k.message, "Vad kostar det?");
  assert.equal(k.channel, "web");
  assert.equal(k.customer_name, "Testchatt");
  assert.equal(k.customer_email, identitet("s1"));
  assert.equal(k.session_key, "s1");
  assert.equal(k.klient_id, "k1");
  assert.equal(k.is_test, true);
  assert.deepEqual(k.attachments, []);
  // Tenanten och arbetsytans nyckeltal sätts av den inloggade rutten, aldrig av klienten (SU-084, SU-087).
  assert.equal("tenant" in k, false);
  assert.equal("arbetsyta" in k, false);
});

test("en bifogad bild går med som data_url (SU-074)", () => {
  const k = chattkropp({ fraga: "Trasig", klientId: "k1", sessionId: "s1", bild: "data:image/jpeg;base64,AAA" });
  assert.deepEqual(k.attachments, [{ data_url: "data:image/jpeg;base64,AAA" }]);
});

test("identiteten är sessionsadressen, som aldrig visas (SU-070)", () => {
  assert.equal(identitet("s1"), "s1@session.snajp.se");
});

test("tom text och en fråga medan svaret väntar skickas inte; högst 2000 tecken (SU-070)", () => {
  assert.equal(kanSkicka("   ", false), false);
  assert.equal(kanSkicka("Hej", true), false);
  assert.equal(kanSkicka("Hej", false), true);
  assert.equal(MAX_FRAGA, 2000);
});

test("sändsvaret: 202 med jobb-id ger jobbet", () => {
  assert.deepEqual(tolkaSandsvar(202, { job_id: "jobb-1", status: "processing" }), { slag: "jobb", jobId: "jobb-1" });
});

test("sändsvaret: proxyns offline är kallstart, med proxyns egen text (SU-072)", () => {
  const u = tolkaSandsvar(503, { offline: true, error: "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen." });
  assert.equal(u.slag, "offline");
  if (u.slag !== "offline") return;
  assert.match(u.text.sv, /svårt att nå sin motor/);
  // Engelskan får en egen mening, aldrig den svenska texten.
  assert.match(u.text.en, /engine/);
});

test("sändsvaret: offline utan text får reservmeningen på båda språken (SU-072)", () => {
  const u = tolkaSandsvar(503, { offline: true });
  assert.equal(u.slag, "offline");
  if (u.slag !== "offline") return;
  assert.match(u.text.sv, /inte tillgänglig just nu/);
  assert.match(u.text.en, /not available right now/);
});

test("sändsvaret: läsrollens 403 är ett läge, inte ett fel (SU-200)", () => {
  assert.deepEqual(tolkaSandsvar(403, { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" }), { slag: "lasroll" });
});

test("sändsvaret: arbetsytan som inte är aktiverad är ett läge (SU-008)", () => {
  assert.deepEqual(tolkaSandsvar(409, { error: "x", kod: "ej_aktiverad" }), { slag: "ej_aktiverad" });
});

test("sändsvaret: 429 och avtalsgrindens 403 visar backendens mening, med engelska (SU-073, SU-085)", () => {
  const kvot = tolkaSandsvar(429, { detail: "Agenten har nått sitt tak för den här timmen. Försök igen om en stund." });
  assert.equal(kvot.slag, "fel");
  if (kvot.slag !== "fel" || !kvot.text) throw new Error("väntade text");
  assert.equal(kvot.text.sv, "Agenten har nått sitt tak för den här timmen. Försök igen om en stund.");
  assert.match(kvot.text.en, /limit for this hour/);
  // LLM-kvotens 429 kommer som `error`, inte `detail`.
  const llm = tolkaSandsvar(429, { error: "Något annat om kvoten." });
  assert.equal(llm.slag === "fel" && llm.text?.sv, "Något annat om kvoten.");
  const avtal = tolkaSandsvar(403, { detail: "Tjänsten är inte öppnad ännu. Vi aktiverar den så snart allt är på plats med företaget — försök gärna igen senare." });
  assert.equal(avtal.slag, "fel");
  if (avtal.slag !== "fel" || !avtal.text) throw new Error("väntade text");
  assert.match(avtal.text.en, /not open yet/);
});

test("sändsvaret: annat fel får ingen backendtext, vyn slumpar en mening (SU-073)", () => {
  assert.deepEqual(tolkaSandsvar(500, { detail: "Traceback ..." }), { slag: "fel", text: null });
  assert.deepEqual(tolkaSandsvar(422, { detail: [{ msg: "x" }] }), { slag: "fel", text: null });
  assert.deepEqual(tolkaSandsvar(202, {}), { slag: "fel", text: null });
});

test("kallstarten görs om en gång efter 5 s, inga fler försök (SU-072)", () => {
  assert.deepEqual(SAND_OMFORSOK_MS, [5000]);
});

// ---- Jobbet ----------------------------------------------------------------------------

test("pollningens schema: 0,7 s × 20, 1,5 s till försök 50, sedan 2,5 s, 110 försök (SU-071)", () => {
  assert.equal(POLL_FORSOK, 110);
  assert.equal(pollpaus(0), 700);
  assert.equal(pollpaus(19), 700);
  assert.equal(pollpaus(20), 1500);
  assert.equal(pollpaus(49), 1500);
  assert.equal(pollpaus(50), 2500);
  let summa = 0;
  for (let i = 0; i < POLL_FORSOK; i++) summa += pollpaus(i);
  // Omkring tre och en halv minut (14 s + 45 s + 150 s) innan tidsgränstexten.
  assert.equal(summa, 209_000);
});

test("skedena: fyra texter och en allmän, aldrig stegens interna namn (SU-071)", () => {
  assert.equal(fastext("laser").sv, "Läser din fråga");
  assert.equal(fastext("soker").sv, "Söker efter svaret");
  assert.equal(fastext("skriver").sv, "Skriver svaret");
  assert.equal(fastext("kontrollerar").sv, "Kontrollerar svaret");
  assert.equal(fastext("arbetar").sv, "Agenten arbetar");
  assert.equal(fastext(null).en, "The agent is working");
});

test("ett tillfälligt fel per hämtning prövas om efter 1, 2 och 4 s (SU-071)", () => {
  assert.deepEqual(JOBBPOLL_OMFORSOK_MS, [1000, 2000, 4000]);
  assert.equal(omforsokbar(502, { detail: "x" }), true);
  assert.equal(omforsokbar(null, null), true); // nätfel eller vår tidsgräns
  assert.equal(omforsokbar(503, { offline: true }), false); // offline är ett läge
  assert.equal(omforsokbar(404, null), false);
  assert.equal(omforsokbar(200, { status: "processing" }), false);
});

test("jobbet: pågår med skede", () => {
  assert.deepEqual(tolkaJobb(200, { status: "processing", result: null, error: null, fas: "soker" }), { slag: "vantar", fas: "soker" });
  assert.deepEqual(tolkaJobb(200, { status: "processing", result: null, error: null }), { slag: "vantar", fas: null });
});

test("jobbet: klart bär bara svaret, run_id och överlämningen, aldrig bedömningen (SU-077)", () => {
  const u = tolkaJobb(200, {
    status: "completed",
    error: null,
    result: { reply: "Hej!", run_id: "kor-1", overlamnad: false, category_label: "Faktura", sentiment: -0.4, escalated: true, kb_sources: [{ title: "Priser", similarity: 0.9 }] }
  });
  assert.deepEqual(u, { slag: "klart", svar: "Hej!", runId: "kor-1", overlamnad: false });
});

test("jobbet: ett tomt svar när en människa äger samtalet ger ingen bubbla men överlämningen (SU-078)", () => {
  assert.deepEqual(tolkaJobb(200, { status: "completed", result: { reply: "", overlamnad: true } }), { slag: "klart", svar: "", runId: null, overlamnad: true });
});

test("jobbet: misslyckat bär backendens kuraterade text och koden (SU-073, SU-086)", () => {
  assert.deepEqual(tolkaJobb(200, { status: "failed", result: null, error: "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund." }), {
    slag: "misslyckat",
    text: "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund.",
    kod: null
  });
  assert.deepEqual(tolkaJobb(200, { status: "failed", error: "AI-kapaciteten …", error_kod: "kreditslut" }), { slag: "misslyckat", text: "AI-kapaciteten …", kod: "kreditslut" });
  assert.deepEqual(tolkaJobb(200, { status: "failed", error: "   " }), { slag: "misslyckat", text: null, kod: null });
});

test("jobbet: 404 är borta, 429 är proxyns skurspärr, offline är offline", () => {
  assert.deepEqual(tolkaJobb(404, { detail: "Jobbet finns inte eller har städats bort." }), { slag: "borta" });
  assert.deepEqual(tolkaJobb(429, { error: "x" }), { slag: "skur" });
  const off = tolkaJobb(503, { offline: true });
  assert.equal(off.slag, "offline");
  if (off.slag === "offline") assert.match(off.text.sv, /Supporten är inte tillgänglig/);
});

test("feltexterna: tre försök-igen och två tidsgränser, var och en på båda språken (SU-073, SU-071)", () => {
  assert.equal(FELTEXTER.length, 3);
  assert.equal(TIMEOUT_TEXTER.length, 2);
  for (const t of [...FELTEXTER, ...TIMEOUT_TEXTER]) {
    assert.ok(t.sv && t.en);
    assert.doesNotMatch(t.sv, /—/);
  }
  assert.equal(slumpad(FELTEXTER, 0), FELTEXTER[0]);
  assert.equal(slumpad(FELTEXTER, 0.99), FELTEXTER[2]);
  assert.match(TIMEOUT_TEXTER[0].sv, /tog längre tid än det borde/);
});

test("backendens svenska meningar får sin engelska; en okänd får reserven (SU-073)", () => {
  assert.match(backendtext("Det har kommit många frågor på kort tid. Vänta en stund och försök igen.", { sv: "-", en: "reserv" }).en, /many questions/);
  assert.deepEqual(backendtext("Något helt nytt.", { sv: "-", en: "reserv" }), { sv: "Något helt nytt.", en: "reserv" });
});

test("backendens tankstreck blir kommatecken i bubblan (INV-UI-001)", () => {
  const t = backendtext("Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen.", { sv: "-", en: "reserv" });
  assert.equal(t.sv, "Assistenten har svårt att nå sin motor just nu, den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen.");
  assert.match(t.en, /engine/);
});

// ---- Överlämningen och samtalet efter omladdning ----------------------------------------

test("medarbetarens svar hämtas var 4:e s i två minuter, sedan var 10:e, slut efter 30 min (SU-078)", () => {
  assert.equal(nastaSamtalspaus(0), 4000);
  assert.equal(nastaSamtalspaus(119_000), 4000);
  assert.equal(nastaSamtalspaus(121_000), 10_000);
  assert.equal(nastaSamtalspaus(30 * 60_000 + 1), null);
});

test("historiken: kunden blir egen bubbla, medarbetaren sin, agenten sin (SU-079)", () => {
  const h = historik([
    { id: "m1", author: "customer", content: "Hej" },
    { id: "m2", author: "agent", content: "Hej, hur kan jag hjälpa?" },
    { id: "m3", author: "human", content: "Jag tar över." }
  ]);
  assert.deepEqual(
    h.map((x) => [x.id, x.slag, x.text]),
    [
      ["m1", "egen", "Hej"],
      ["m2", "agent", "Hej, hur kan jag hjälpa?"],
      ["m3", "medarbetare", "Jag tar över."]
    ]
  );
});

test("bara nya medarbetarsvar läggs till, inga dubbletter mellan hämtningar (SU-078)", () => {
  const visade = new Set(["m3"]);
  const nya = nyaMedarbetarsvar(
    [
      { id: "m2", author: "agent", content: "x" },
      { id: "m3", author: "human", content: "gammalt" },
      { id: "m4", author: "human", content: "nytt" }
    ],
    visade
  );
  assert.deepEqual(nya.map((x) => x.id), ["m4"]);
});

test("sammanfogningen: historiken ersätter bara ett tomt flöde, aldrig det som redan skrivits (SU-079)", () => {
  const historiken = [{ id: "m1" }];
  assert.deepEqual(sammanfoga([], historiken), historiken);
  const nu = [{ id: "ny" }];
  assert.equal(sammanfoga(nu, historiken), nu);
});

// ---- Bilden -------------------------------------------------------------------------------

test("bilden skalas ned till högst 1024 px, eller när den är större än 1,5 MB (SU-074)", () => {
  assert.deepEqual(nedskalning(800, 600, 400_000), { behovs: false, skala: 1 });
  assert.deepEqual(nedskalning(2048, 1024, 400_000), { behovs: true, skala: 0.5 });
  assert.deepEqual(nedskalning(800, 600, 1_600_000), { behovs: true, skala: 1 });
  assert.equal(nedskalning(1024, 1024, 1_499_999).behovs, false);
});

// ---- Dokument till kunskapsbasen ----------------------------------------------------------

test("dokumentknappen tar läsbara textfiler och PDF, inget annat (SU-082)", () => {
  assert.equal(kbFilslag("Priser.PDF", LASBARA), "pdf");
  assert.equal(kbFilslag("faq.md", LASBARA), "text");
  assert.equal(kbFilslag("bild.png", LASBARA), "stods_inte");
  assert.equal(kbFilslag("utan_andelse", LASBARA), "stods_inte");
  assert.equal(pdfForStor(8 * 1024 * 1024), false);
  assert.equal(pdfForStor(8 * 1024 * 1024 + 1), true);
  assert.equal(titelUrFilnamn("Prislista 2026.pdf"), "Prislista 2026");
  assert.equal(titelUrFilnamn("faq"), "faq");
});

// ---- Agentens förslag ---------------------------------------------------------------------

test("förslagen: bara nya sedan fliken öppnades och inte redan visade (SU-083)", () => {
  const oppnad = Date.parse("2026-12-01T10:00:00Z");
  const nya = nyaForslag(
    [
      { id: "f1", kind: "kb_article", title: "Priser", content: {}, status: "ny", created_at: "2026-12-01T09:59:00Z" },
      { id: "f2", kind: "kb_article", title: "Leverans", content: {}, status: "ny", created_at: "2026-12-01T10:01:00Z" },
      { id: "f3", kind: "kb_article", title: "Retur", content: {}, status: "ny", created_at: "2026-12-01T10:02:00Z" },
      { id: "f4", kind: "kb_article", title: "Trasig", content: {}, status: "ny", created_at: "inte ett datum" }
    ],
    new Set(["f3"]),
    oppnad
  );
  assert.deepEqual(nya.map((f) => f.id), ["f2"]);
});

test("förslagets innehåll: kunskapsartikelns rubrik och text, annars luckan (SU-083)", () => {
  assert.deepEqual(forslagsinnehall({ id: "f1", kind: "kb_article", title: "Lucka", content: { title: "Priser", content: "Från 990 kr." }, status: "ny", created_at: "" }), {
    rubrik: "Priser",
    brodtext: "Från 990 kr."
  });
  assert.deepEqual(forslagsinnehall({ id: "f2", kind: "icp", title: "Målgrupp", content: JSON.stringify({ gap: "A", icp_adjustment: "B" }), status: "ny", created_at: "" }), {
    rubrik: "Målgrupp",
    brodtext: "A\n\nB"
  });
  assert.deepEqual(forslagsinnehall({ id: "f3", kind: "kb_article", title: "Lucka", content: "inte json", status: "ny", created_at: "" }), { rubrik: "Lucka", brodtext: "" });
});

// ---- Verktygen per läge -------------------------------------------------------------------

test("läsrollen skriver ingenting, inte ens en fråga (SU-007, SU-200)", () => {
  assert.deepEqual(chattverktyg({ lasare: true, besok: false }), { fraga: false, bild: false, dokument: false, tummar: false, forslagsval: false });
});

test("under kundbesök går frågan som test, men kundens kunskapsbas och lärloop ändras inte", () => {
  assert.deepEqual(chattverktyg({ lasare: false, besok: true }), { fraga: true, bild: true, dokument: false, tummar: false, forslagsval: false });
});

test("kunden har alla verktyg i testchatten (SU-081 till SU-083)", () => {
  assert.deepEqual(chattverktyg({ lasare: false, besok: false }), { fraga: true, bild: true, dokument: true, tummar: true, forslagsval: true });
});
