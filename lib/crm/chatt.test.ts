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
  KB_MAX_ARTIKLAR,
  KB_RUBRIK_MAX,
  KB_TEXT_MAX,
  KLIENT_ID_MONSTER,
  delaText,
  hamtaJobb,
  jobbesked,
  kandText,
  kbArtiklar,
  kbFilslag,
  nastaSamtalspaus,
  nastaSandning,
  nyttKlientId,
  samtalspollning,
  skickaOchVanta,
  tenantbesked,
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
  const k = chattkropp({ fraga: "  Vad kostar det?  ", klientId: "klient-0001", sessionId: "s1", bild: null });
  assert.equal(k.message, "Vad kostar det?");
  assert.equal(k.channel, "web");
  assert.equal(k.customer_name, "Testchatt");
  assert.equal(k.customer_email, identitet("s1"));
  assert.equal(k.session_key, "s1");
  assert.equal(k.klient_id, "klient-0001");
  assert.equal(k.is_test, true);
  assert.deepEqual(k.attachments, []);
  // Tenanten och arbetsytans nyckeltal sätts av den inloggade rutten, aldrig av klienten (SU-084, SU-087).
  assert.equal("tenant" in k, false);
  assert.equal("arbetsyta" in k, false);
});

test("en bifogad bild går med som data_url (SU-074)", () => {
  const k = chattkropp({ fraga: "Trasig", klientId: "klient-0001", sessionId: "s1", bild: "data:image/jpeg;base64,AAA" });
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

test("pollningens schema: 1 s × 20, 1,5 s till försök 50, sedan 2,5 s, 110 försök (SU-071)", () => {
  assert.equal(POLL_FORSOK, 110);
  // 1 s sedan 2026-12-01 (0,7 förut): se lib/snajp/chattfas.ts, skurspärren.
  assert.equal(pollpaus(0), 1000);
  assert.equal(pollpaus(19), 1000);
  assert.equal(pollpaus(20), 1500);
  assert.equal(pollpaus(49), 1500);
  assert.equal(pollpaus(50), 2500);
  let summa = 0;
  for (let i = 0; i < POLL_FORSOK; i++) summa += pollpaus(i);
  // Omkring tre och en halv minut (20 s + 45 s + 150 s) innan tidsgränstexten.
  assert.equal(summa, 215_000);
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

test("sammanfogningen: historiken läggs före det som redan står, utan dubbletter (SU-079)", () => {
  const historiken = [{ id: "m1" }, { id: "m2" }];
  assert.deepEqual(sammanfoga([], historiken), historiken);
  // En fråga skickad medan återhämtningen pågick: det tidigare samtalet försvinner inte.
  assert.deepEqual(sammanfoga([{ id: "ny" }], historiken), [{ id: "m1" }, { id: "m2" }, { id: "ny" }]);
  // Ett inlägg som redan står läggs inte dit igen.
  assert.deepEqual(sammanfoga([{ id: "m2" }, { id: "ny" }], historiken), [{ id: "m1" }, { id: "m2" }, { id: "ny" }]);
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
      { id: "f4", kind: "kb_article", title: "Trasig", content: {}, status: "ny", created_at: "inte ett datum" },
      // Iris marknadsinsikt kommer ur samma ändpunkt men hör inte till supportens testchatt.
      { id: "f5", kind: "marknadsinsikt", title: "Målgrupp", content: {}, status: "ny", created_at: "2026-12-01T10:03:00Z" }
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
  assert.deepEqual(chattverktyg({ lasare: true, besok: false }), { fraga: false, dokument: false, tummar: false, forslagsval: false });
});

test("under kundbesök går frågan som test, men kundens kunskapsbas och lärloop ändras inte", () => {
  assert.deepEqual(chattverktyg({ lasare: false, besok: true }), { fraga: true, dokument: false, tummar: false, forslagsval: false });
});

test("kunden har alla verktyg i testchatten (SU-081 till SU-083)", () => {
  assert.deepEqual(chattverktyg({ lasare: false, besok: false }), { fraga: true, dokument: true, tummar: true, forslagsval: true });
});

// ---- Granskningens fynd (steg 5.8): klient-id, tenantfel, kedjan, pollningen, omförsöket, dokumentkortet ----

test("klient-id:t som klienten skapar passar backendens mönster (schemas.ChatRequest)", () => {
  for (let i = 0; i < 20; i++) assert.match(nyttKlientId(), KLIENT_ID_MONSTER);
  assert.doesNotMatch("k1", KLIENT_ID_MONSTER);
  assert.match(chattkropp({ fraga: "Hej", klientId: nyttKlientId(), sessionId: "s1", bild: null }).klient_id, KLIENT_ID_MONSTER);
});

test("sändsvaret: 401 är en utgången session med kundens mening, aldrig en slumpad (SU-073)", () => {
  const u = tolkaSandsvar(401, { error: "Du måste vara inloggad.", kod: "ej_inloggad" });
  assert.equal(u.slag, "fel");
  if (u.slag !== "fel" || !u.text) throw new Error("väntade text");
  assert.match(u.text.sv, /inte inloggad/);
  assert.match(u.text.en, /no longer signed in/);
  // Utan kod räcker statusen.
  assert.deepEqual(tolkaSandsvar(401, null), u);
});

test("sändsvaret: 503 och 409 med kod nyckel_saknas ger proxyns kundmening på båda språken (SU-073)", () => {
  for (const status of [503, 409]) {
    const u = tolkaSandsvar(status, { error: "Arbetsytan gick inte att öppna just nu. Felet ligger hos oss och är loggat. Försök igen om en stund.", kod: "nyckel_saknas" });
    assert.equal(u.slag, "fel");
    if (u.slag !== "fel" || !u.text) throw new Error("väntade text");
    assert.match(u.text.sv, /gick inte att öppna/);
    assert.match(u.text.en, /could not be opened/);
  }
  // Ett tenantfel görs inte om som ett tillfälligt 5xx.
  assert.equal(omforsokbar(503, { kod: "nyckel_saknas" }), false);
  assert.equal(tenantbesked("okand"), null);
});

test("jobbet: 401, 409 och klart utan resultat är misslyckanden, aldrig väntan (SU-073)", () => {
  assert.deepEqual(tolkaJobb(401, { error: "Du måste vara inloggad.", kod: "ej_inloggad" }), { slag: "misslyckat", text: null, kod: "ej_inloggad" });
  assert.deepEqual(tolkaJobb(401, null), { slag: "misslyckat", text: null, kod: "ej_inloggad" });
  assert.deepEqual(tolkaJobb(409, { error: "x", kod: "nyckel_saknas" }), { slag: "misslyckat", text: null, kod: "nyckel_saknas" });
  assert.deepEqual(tolkaJobb(400, { detail: "x" }), { slag: "misslyckat", text: null, kod: null });
  assert.deepEqual(tolkaJobb(200, { status: "completed", result: null, error: null }), { slag: "misslyckat", text: null, kod: null });
  assert.deepEqual(tolkaJobb(200, { status: "completed" }), { slag: "misslyckat", text: null, kod: null });
  // Meningen: tenantkoden har sin, en okänd utan text slumpas av vyn.
  assert.match(jobbesked({ text: null, kod: "ej_inloggad" })?.sv ?? "", /inte inloggad/);
  assert.equal(jobbesked({ text: null, kod: null }), null);
});

/** En påhittad omvärld: svaren i tur och ordning per väg, pauserna räknas och tar ingen tid. */
function miljo(svar: Record<string, (() => Response)[]>) {
  const anrop: { url: string; init: RequestInit }[] = [];
  const pauser: number[] = [];
  let levande = true;
  return {
    anrop,
    pauser,
    dod: () => {
      levande = false;
    },
    m: {
      hamta: async (url: string, init: RequestInit) => {
        anrop.push({ url, init });
        const ko = svar[url.startsWith("/api/snajp-support/testchatt/jobb/") ? "jobb" : url] ?? [];
        const nasta = ko.length > 1 ? ko.shift() : ko[0];
        if (!nasta) throw new Error(`inget svar för ${url}`);
        return nasta();
      },
      vila: async (ms: number) => {
        pauser.push(ms);
      },
      levande: () => levande
    }
  };
}
const svara = (status: number, kropp: unknown) => () => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const SAND = "/api/snajp-support/testchatt";
const kroppen = { message: "Hej", klient_id: "klient-0001" };

test("kedjan: frågan, skedena och svaret (SU-070, SU-071)", async () => {
  const v = miljo({
    [SAND]: [svara(202, { job_id: "jobb-1", status: "processing" })],
    jobb: [svara(200, { status: "processing", fas: "soker" }), svara(200, { status: "completed", result: { reply: "Hej!", run_id: "kor-1", overlamnad: false } })]
  });
  const faser: (string | null)[] = [];
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m, fas: (f) => faser.push(f) });
  assert.deepEqual(u, { slag: "svar", svar: "Hej!", runId: "kor-1", overlamnad: false });
  assert.deepEqual(faser, ["soker"]);
  assert.equal(v.anrop[0].init.method, "POST");
  assert.equal(JSON.parse(String(v.anrop[0].init.body)).klient_id, "klient-0001");
  assert.equal(v.anrop[1].url, "/api/snajp-support/testchatt/jobb/jobb-1");
});

test("kedjan: kallstarten görs om en gång efter 5 s med väntbubblans text, sedan går frågan fram (SU-072)", async () => {
  const v = miljo({
    [SAND]: [svara(503, { offline: true }), svara(202, { job_id: "jobb-2" })],
    jobb: [svara(200, { status: "completed", result: { reply: "Vaken.", overlamnad: false } })]
  });
  const vaknar: boolean[] = [];
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m, vaknar: (j) => vaknar.push(j) });
  assert.equal(u.slag, "svar");
  assert.equal(v.anrop.filter((a) => a.url === SAND).length, 2);
  assert.equal(v.pauser[0], 5000);
  assert.deepEqual(vaknar, [true, false]);
  // Samma kropp, samma klient-id, båda gångerna.
  assert.equal(v.anrop[0].init.body, v.anrop[1].init.body);
});

test("kedjan: offline två gånger ger proxyns text, och frågan räknas som inte framme (SU-072)", async () => {
  const v = miljo({ [SAND]: [svara(503, { offline: true })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "offline");
  if (u.slag === "offline") assert.equal(u.mottaget, false);
  assert.equal(v.anrop.length, 2);
});

test("kedjan: ett tillfälligt 5xx per hämtning prövas om, samma jobb (SU-071)", async () => {
  const v = miljo({
    [SAND]: [svara(202, { job_id: "jobb-3" })],
    jobb: [svara(502, { detail: "x" }), svara(502, { detail: "x" }), svara(200, { status: "completed", result: { reply: "Ok.", overlamnad: false } })]
  });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "svar");
  assert.deepEqual(v.pauser.slice(1, 3), [1000, 2000]);
});

test("hamtaJobb: fyra fel i rad ger upp med ett tekniskt fel, som aldrig når bubblan (SU-071)", async () => {
  const v = miljo({ jobb: [svara(500, { detail: "Traceback" })] });
  await assert.rejects(hamtaJobb("/api/snajp-support/testchatt/jobb/x", v.m));
  assert.equal(v.anrop.length, 4);
  const w = miljo({ [SAND]: [svara(202, { job_id: "jobb-4" })], jobb: [svara(500, { detail: "Traceback" })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: w.m });
  assert.equal(u.slag, "fel");
  if (u.slag === "fel") {
    assert.equal(u.text, null);
    assert.equal(u.mottaget, true);
  }
});

test("kedjan: en utgången session mitt i pollningen slutar direkt med kundens mening, inte tre och en halv minuts väntan (SU-073)", async () => {
  const v = miljo({ [SAND]: [svara(202, { job_id: "jobb-5" })], jobb: [svara(401, { error: "Du måste vara inloggad.", kod: "ej_inloggad" })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "fel");
  if (u.slag === "fel") assert.match(u.text?.en ?? "", /no longer signed in/);
  // En hämtning av jobbet, inte 110.
  assert.equal(v.anrop.filter((a) => a.url !== SAND).length, 1);
});

test("kedjan: klart utan resultat slutar som fel, inte som väntan (SU-073)", async () => {
  const v = miljo({ [SAND]: [svara(202, { job_id: "jobb-6" })], jobb: [svara(200, { status: "completed", result: null })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "fel");
  assert.equal(v.anrop.length, 2);
});

test("kedjan: 503 nyckel_saknas vid sändningen ger kundens mening utan omförsök (SU-073)", async () => {
  const v = miljo({ [SAND]: [svara(503, { error: "Arbetsytan gick inte att öppna just nu.", kod: "nyckel_saknas" })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "fel");
  if (u.slag === "fel") {
    assert.match(u.text?.en ?? "", /could not be opened/);
    assert.equal(u.mottaget, false);
  }
  assert.equal(v.anrop.length, 1);
});

test("kedjan: tidsgränsen efter 110 hämtningar (SU-071)", async () => {
  const v = miljo({ [SAND]: [svara(202, { job_id: "jobb-7" })], jobb: [svara(200, { status: "processing" })] });
  const u = await skickaOchVanta({ kropp: kroppen, miljo: v.m });
  assert.equal(u.slag, "tidsgrans");
  assert.equal(v.anrop.length, 1 + POLL_FORSOK);
});

test("kedjan: en lämnad vy gör ingenting mer", async () => {
  const v = miljo({ [SAND]: [svara(202, { job_id: "jobb-8" })], jobb: [svara(200, { status: "processing" })] });
  v.dod();
  assert.deepEqual(await skickaOchVanta({ kropp: kroppen, miljo: v.m }), { slag: "avbruten" });
  assert.equal(v.anrop.length, 1);
});

test("omförsöket: samma klient-id bara när texten och bilden är oförändrade (SU-074)", () => {
  const nytt = () => "klient-ny-0001";
  const forra = { text: "Är den trasig?", bild: "data:image/jpeg;base64,AAA", klientId: "klient-0001" };
  assert.deepEqual(nastaSandning(forra, " Är den trasig? ", "data:image/jpeg;base64,AAA", nytt), { klientId: "klient-0001", omforsok: true });
  // Bytt bild: en ny fråga, och bild B skickas, aldrig A.
  assert.deepEqual(nastaSandning(forra, "Är den trasig?", "data:image/jpeg;base64,BBB", nytt), { klientId: "klient-ny-0001", omforsok: false });
  // Borttagen bild: en ny fråga utan bild.
  assert.deepEqual(nastaSandning(forra, "Är den trasig?", null, nytt), { klientId: "klient-ny-0001", omforsok: false });
  assert.deepEqual(nastaSandning(forra, "Annan fråga", "data:image/jpeg;base64,AAA", nytt), { klientId: "klient-ny-0001", omforsok: false });
  assert.deepEqual(nastaSandning(null, "Hej", null, nytt), { klientId: "klient-ny-0001", omforsok: false });
});

/** En klocka som testet driver: timrar körs när testet säger till. */
function testklocka() {
  let nu = 0;
  let nr = 0;
  const timrar = new Map<number, { gor: () => void; ms: number }>();
  return {
    timrar,
    korNasta: () => {
      const [id, t] = [...timrar.entries()][0];
      timrar.delete(id);
      nu += t.ms;
      t.gor();
    },
    klocka: {
      nu: () => nu,
      satt: (gor: () => void, ms: number) => {
        timrar.set(++nr, { gor, ms });
        return nr;
      },
      rensa: (id: unknown) => {
        timrar.delete(id as number);
      }
    }
  };
}
function uppskjutet<T>() {
  let losa: (v: T) => void = () => {};
  const lofte = new Promise<T>((r) => {
    losa = r;
  });
  return { lofte, losa: (v: T) => losa(v) };
}
const nastaVarv = () => new Promise((r) => setImmediate(r));

test("pollningen: en andra överlämning medan ett varv väntar startar ingen andra kedja (SU-078)", async () => {
  const k = testklocka();
  const vantande: { losa: (v: { overlamnad: boolean }) => void }[] = [];
  const p = samtalspollning({
    hamta: () => {
      const u = uppskjutet<{ overlamnad: boolean }>();
      vantande.push(u);
      return u.lofte;
    },
    paSvar: () => {},
    klocka: k.klocka
  });
  p.starta();
  assert.equal(k.timrar.size, 1);
  k.korNasta(); // varvet väntar nu på svaret, och ingen timer står
  assert.equal(k.timrar.size, 0);
  assert.equal(p.igang, true);
  p.starta(); // ett nytt svar säger överlämnad igen
  assert.equal(k.timrar.size, 0, "en andra kedja startades medan varvet väntade");
  vantande[0].losa({ overlamnad: true });
  await nastaVarv();
  assert.equal(k.timrar.size, 1);
  assert.equal(vantande.length, 1);
});

test("pollningen: slutar när samtalet lämnats tillbaka, och kan starta igen efteråt (SU-078)", async () => {
  const k = testklocka();
  const sedda: unknown[] = [];
  const p = samtalspollning({ hamta: async () => ({ overlamnad: false }), paSvar: (s) => sedda.push(s), klocka: k.klocka });
  p.starta();
  k.korNasta();
  await nastaVarv();
  assert.equal(p.igang, false);
  assert.equal(k.timrar.size, 0);
  assert.equal(sedda.length, 1);
  p.starta();
  assert.equal(k.timrar.size, 1);
});

test("pollningen: avmonteringen rensar timern, och ett väntande varv schemalägger ingenting (SU-078)", async () => {
  const k = testklocka();
  const u = uppskjutet<{ overlamnad: boolean }>();
  let svar = 0;
  const p = samtalspollning({ hamta: () => u.lofte, paSvar: () => (svar += 1), klocka: k.klocka });
  p.starta();
  k.korNasta();
  p.stoppa();
  u.losa({ overlamnad: true });
  await nastaVarv();
  assert.equal(k.timrar.size, 0);
  assert.equal(svar, 0);
  p.starta();
  assert.equal(k.timrar.size, 0);
  // Och en timer som står när vyn lämnas rensas.
  const k2 = testklocka();
  const p2 = samtalspollning({ hamta: async () => null, paSvar: () => {}, klocka: k2.klocka });
  p2.starta();
  p2.stoppa();
  assert.equal(k2.timrar.size, 0);
});

test("pollningen: var 4:e s i två minuter, sedan var 10:e, slut efter 30 min (SU-078)", async () => {
  const k = testklocka();
  const p = samtalspollning({ hamta: async () => ({ overlamnad: true }), paSvar: () => {}, klocka: k.klocka });
  p.starta();
  const pauser: number[] = [];
  for (let i = 0; i < 400 && k.timrar.size; i++) {
    pauser.push([...k.timrar.values()][0].ms);
    k.korNasta();
    await nastaVarv();
  }
  assert.equal(pauser[0], 4000);
  assert.ok(pauser.includes(10_000));
  assert.equal(p.igang, false);
});

test("dokumentkortet: backendens gränser prövas före sparandet (SU-082)", () => {
  assert.deepEqual(kbArtiklar("ab", "Tillräckligt med text här."), { artiklar: [], delar: 1, hinder: "rubrik_kort" });
  assert.equal(kbArtiklar("x".repeat(KB_RUBRIK_MAX + 1), "Tillräckligt med text här.").hinder, "rubrik_lang");
  assert.deepEqual(kbArtiklar("Prislista", "   "), { artiklar: [], delar: 0, hinder: "text_tom" });
  assert.equal(kbArtiklar("Prislista", "kort").hinder, "text_kort");
  assert.deepEqual(kbArtiklar(" Prislista ", " Löpande bokföring från 1 490 kr. "), {
    artiklar: [{ title: "Prislista", content: "Löpande bokföring från 1 490 kr." }],
    delar: 1,
    hinder: null
  });
});

test("dokumentkortet: lång text delas i artiklar om högst 8000 tecken, med del i av n i rubriken (SU-082)", () => {
  const stycke = "Löpande bokföring för aktiebolag och handelsbolag. ".repeat(40).trim(); // omkring 2000 tecken
  const text = Array.from({ length: 10 }, () => stycke).join("\n\n"); // omkring 20 000 tecken
  const plan = kbArtiklar("Prislista", text, (i, n) => `del ${i} av ${n}`);
  assert.equal(plan.hinder, null);
  assert.equal(plan.delar, 3);
  assert.deepEqual(plan.artiklar.map((a) => a.title), ["Prislista (del 1 av 3)", "Prislista (del 2 av 3)", "Prislista (del 3 av 3)"]);
  for (const a of plan.artiklar) {
    assert.ok(a.content.length <= KB_TEXT_MAX && a.content.length >= 10);
    // Bruten vid ett stycke eller en mening, inte mitt i ett ord.
    assert.ok(a.content.endsWith("handelsbolag."));
  }
  // Ingenting tappas.
  assert.equal(plan.artiklar.map((a) => a.content).join("").replace(/\s/g, ""), text.replace(/\s/g, ""));
  // Rubriken med delordet ryms i 200 tecken.
  const lang = kbArtiklar("R".repeat(KB_RUBRIK_MAX), text);
  for (const a of lang.artiklar) assert.ok(a.title.length <= KB_RUBRIK_MAX);
});

test("dokumentkortet: strax över gränsen ger ingen pytteliten sista del, och över 50 delar stoppas (SU-082)", () => {
  const delar = delaText("ord ".repeat(2002)); // 8007 tecken
  assert.equal(delar.length, 2);
  for (const d of delar) assert.ok(d.length > 1000 && d.length <= KB_TEXT_MAX);
  assert.equal(delaText("x".repeat(16_001)).every((d) => d.length <= KB_TEXT_MAX), true);
  const forMycket = kbArtiklar("Handbok", "a ".repeat((KB_TEXT_MAX * KB_MAX_ARTIKLAR) / 2 + 5000));
  assert.equal(forMycket.hinder, "for_manga");
  assert.ok(forMycket.delar > KB_MAX_ARTIKLAR);
});

test("extraheringens varningar och fel har var sin engelska, och tekniska led visas inte (SU-082)", () => {
  const tom = kandText("Textlagret är tomt. Det här är troligen en skannad PDF utan maskinläsbar text. Klistra in texten för hand i stället.");
  const gles = kandText(
    "Textlagret är mycket glest i förhållande till sidantalet. Läs igenom förhandsvisningen noga innan du lägger till den, det kan vara en delvis skannad eller bildbaserad PDF."
  );
  assert.ok(tom && gles);
  assert.notEqual(tom.en, gles.en);
  assert.match(tom.en, /scanned PDF/);
  const mime = kandText("Bara PDF stöds här, filen är application/octet-stream.");
  assert.ok(mime);
  assert.doesNotMatch(mime.sv + mime.en, /octet-stream/);
  assert.doesNotMatch(kandText("Ogiltig fil: data-URL:en saknar base64-kodning")?.sv ?? "", /base64/);
  assert.equal(kandText("Filen är 9 MB, taket är 8 MB.")?.en, "The file is 9 MB, the limit is 8 MB.");
  assert.match(kandText("PDF:en har inga sidor.")?.en ?? "", /no pages/);
  assert.equal(kandText("Något helt okänt"), null);
});

test("pollningen: inga varv medan fliken är dold, och de tas upp när den syns igen (steg 5.9)", async () => {
  const k = testklocka();
  let synlig = false;
  let hamtningar = 0;
  const p = samtalspollning({
    hamta: async () => {
      hamtningar += 1;
      return { overlamnad: true };
    },
    paSvar: () => {},
    klocka: k.klocka,
    synlig: () => synlig
  });
  p.starta();
  for (let i = 0; i < 3; i++) {
    k.korNasta();
    await nastaVarv();
  }
  assert.equal(hamtningar, 0, "hämtade medan fliken var dold");
  assert.equal(p.igang, true);
  assert.equal(k.timrar.size, 1, "kedjan står kvar och väntar på att fliken syns");
  synlig = true;
  k.korNasta();
  await nastaVarv();
  assert.equal(hamtningar, 1);
  // Utan kontrollen (testchatten) hämtar varje varv som förut.
  const k2 = testklocka();
  let h2 = 0;
  const p2 = samtalspollning({ hamta: async () => ((h2 += 1), { overlamnad: true }), paSvar: () => {}, klocka: k2.klocka });
  p2.starta();
  k2.korNasta();
  await nastaVarv();
  assert.equal(h2, 1);
});

test("testlägets spärrar i testchatten ger felkoder.ts egna texter", () => {
  const m = tolkaSandsvar(429, { detail: { kod: "testlage_meddelanden", code: "testlage_meddelanden", max_meddelanden: 5, message: "I testläge …" } });
  assert.equal(m.slag, "fel");
  assert.match((m as { text: { sv: string } }).text.sv, /högst 5 meddelanden/);
  const d = tolkaSandsvar(429, { detail: { kod: "testlage_dagstak", tak: "arenden", per_dygn: 10, kvar: 0 } });
  assert.match((d as { text: { sv: string } }).text.sv, /10 supportärenden per dygn/);
});
