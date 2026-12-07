/**
 * Inställningar › Mejl och rutan Välj hur ni skickar (P2 och tillägg A).
 * Kör: node --test lib/crm/mejl.test.ts
 *
 * Buddy (2026-12-04) skickade från plattformens adress utan att någon yta sa det.
 * Här prövas det sidan och rutan säger om de tre sätten, vem som får välja, och
 * att sektionen Mejl finns för Leads eller Support och tar över Inkorgar.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { kravHref } from "./beredskap.ts";
import { INSTALLNINGSSEKTIONER, sektionForVag, sektionSynlig, sektionTillaten, sektionsalias, type Installningslage } from "./installningar.ts";
import { nekasIGenerellaProxyn } from "./kvittosparr.ts";
import {
  BARA_AGAREN_ANDRAR,
  BE_AGAREN,
  MEJLVAL,
  SATT,
  adressdelar,
  aktivAvsandare,
  dnsrader,
  domanfel,
  domanlage,
  farValjaMejlvag,
  franrad,
  kontrollutfall,
  skickatFran,
  mejlsparr,
  rensadDoman,
  salange,
  sattlage,
  svarsadressfel,
  svarstext,
  valetArKlart,
  visaMejlrutan,
  type Mejloversikt,
  type Valjarlage
} from "./mejl.ts";

const SNAJP = "exempelbolaget@utskick.test";

function oversikt(mer: Partial<Mejloversikt> = {}): Mejloversikt {
  return {
    mejlval: null,
    idag: { hinder: "mejlval", fran_adress: null, fran_namn: null, svar_till: null, svarsvag: null, svar_syns: false, slag: null, avsandare_id: null },
    avsandare: [{ id: "a-1", namn: "", adress: SNAJP, slag: "snajp", svarslage: "via_snajp", vidare_till: null, standard: false, skickar_fran: SNAJP }],
    satt: {
      egen_doman: { tillganglig: true, klar: false, doman: null, status: null },
      inkorg: { tillganglig: true, klar: false, inkorgar: [], fran_inkorgen: false, microsoft365: "kommer_snart" },
      snajp_adress: { tillganglig: true, skal: null, adress: SNAJP, klar: true }
    },
    behover_svarsadress: true,
    mottagning: false,
    ...mer
  };
}

const agare: Valjarlage = { signedIn: true, arLasare: false, roll: "agare", impersonation: null, isDemo: false, vy: "admin", products: ["leads"] };

test("de tre sätten har ett namn, en mening och en tid, på båda språken", () => {
  assert.deepEqual([...MEJLVAL].sort(), ["egen_doman", "inkorg", "snajp_adress"]);
  for (const v of MEJLVAL) {
    for (const falt of [SATT[v].namn, SATT[v].mening, SATT[v].tid]) {
      assert.ok(falt.sv.length > 3 && falt.en.length > 3, v);
      assert.doesNotMatch(`${falt.sv}${falt.en}`, /[–—]/, `${v}: inga tankstreck`);
    }
  }
});

test("sättets läge säger vad som är klart och vad som återstår", () => {
  const tom = oversikt();
  assert.deepEqual([sattlage(tom, "snajp_adress").ton, sattlage(tom, "inkorg").ton, sattlage(tom, "egen_doman").ton], ["klar", "vantar", "vantar"]);
  assert.ok(sattlage(tom, "snajp_adress").text.sv.includes(SNAJP));

  const medInkorg = oversikt({ satt: { ...tom.satt, inkorg: { ...tom.satt.inkorg, klar: true, inkorgar: ["leads@exempelbolaget.test"] } } });
  assert.equal(sattlage(medInkorg, "inkorg").ton, "klar");
  assert.ok(sattlage(medInkorg, "inkorg").text.sv.includes("leads@exempelbolaget.test"));

  const vantar = oversikt({ satt: { ...tom.satt, egen_doman: { tillganglig: true, klar: false, doman: "exempelbolaget.test", status: "pending" } } });
  assert.equal(sattlage(vantar, "egen_doman").ton, "vantar");
  assert.ok(sattlage(vantar, "egen_doman").text.sv.includes("exempelbolaget.test"));
  const klar = oversikt({ satt: { ...tom.satt, egen_doman: { tillganglig: true, klar: true, doman: "exempelbolaget.test", status: "verified" } } });
  assert.equal(sattlage(klar, "egen_doman").ton, "klar");
});

test("utan avsändardomän går Snajp-adressen inte att välja, och skälet står där", () => {
  const utan = oversikt({ satt: { ...oversikt().satt, snajp_adress: { tillganglig: false, skal: "doman_saknas", adress: null, klar: false } }, avsandare: [] });
  const lage = sattlage(utan, "snajp_adress");
  assert.equal(lage.valbart, false);
  assert.equal(lage.ton, "inte");
  assert.match(lage.text.sv, /inte att välja än/);
  // De andra sätten går att välja, men inget skickas förrän de är klara.
  assert.equal(sattlage(utan, "egen_doman").valbart, true);
  assert.match(salange(utan, "egen_doman")?.sv ?? "", /Inget mejl går ut/);
});

test("tills det valda sättet är klart går mejlen från Snajp-adressen, och det sägs", () => {
  const o = oversikt();
  assert.equal(salange(o, "snajp_adress"), null);
  assert.equal(valetArKlart(o, "egen_doman"), false);
  assert.ok(salange(o, "egen_doman")?.sv.includes(SNAJP));
  assert.ok(salange(o, "inkorg")?.en.includes(SNAJP));
  const klar = oversikt({ satt: { ...o.satt, inkorg: { ...o.satt.inkorg, klar: true, inkorgar: ["leads@exempelbolaget.test"] } } });
  assert.equal(salange(klar, "inkorg"), null);
});

test("vart svaren går sägs som det är, också när de inte syns i Snajp", () => {
  assert.match(svarstext(oversikt()).sv, /när ni valt/);
  const vidare = oversikt({
    mejlval: "snajp_adress",
    idag: { hinder: null, fran_adress: SNAJP, fran_namn: "Exempelbolaget AB", svar_till: "kim@exempelbolaget.test", svarsvag: "vidare", svar_syns: false, slag: "snajp", avsandare_id: "a-1" }
  });
  assert.match(svarstext(vidare).sv, /kim@exempelbolaget\.test.*syns inte i Snajp/);
  const inkorg = oversikt({ idag: { ...vidare.idag, svar_till: "leads@exempelbolaget.test", svarsvag: "inkorg", svar_syns: true } });
  assert.match(svarstext(inkorg).sv, /inkorg leads@exempelbolaget\.test\. De syns i Snajp/);
  const via = oversikt({
    idag: { ...vidare.idag, svar_till: null, svarsvag: "via_snajp", svar_syns: true },
    avsandare: [{ ...oversikt().avsandare[0], vidare_till: "kim@exempelbolaget.test" }]
  });
  assert.match(svarstext(via).sv, /Snajp tar emot dem.*kopia till kim@exempelbolaget\.test/);
  assert.match(svarstext(oversikt({ idag: { ...vidare.idag, hinder: "svarsvag", svar_till: null, svarsvag: null } })).sv, /Ingenstans/);
});

test("avsändarraden och avsändaren som skickar", () => {
  assert.equal(franrad("Exempelbolaget AB", SNAJP), `Exempelbolaget AB <${SNAJP}>`);
  assert.equal(franrad("", SNAJP), SNAJP);
  assert.equal(franrad("Namn", null), "");
  const o = oversikt();
  assert.equal(aktivAvsandare(o)?.id, "a-1");
  const tva = oversikt({
    idag: { ...o.idag, hinder: null, avsandare_id: "a-2" },
    avsandare: [...o.avsandare, { ...o.avsandare[0], id: "a-2", slag: "egen", adress: "hej@exempelbolaget.test", standard: true }]
  });
  assert.equal(aktivAvsandare(tva)?.id, "a-2");
  assert.equal(aktivAvsandare(oversikt({ avsandare: [] })), null);
});

test("svarsadressen: tom bara när den inte krävs, annars en riktig adress", () => {
  assert.equal(svarsadressfel("", false), null);
  assert.ok(svarsadressfel("", true));
  assert.ok(svarsadressfel("kim", true));
  assert.ok(svarsadressfel("kim@exempel", false));
  assert.equal(svarsadressfel(" kim@exempelbolaget.test ", true), null);
});

test("DNS-raderna visas som leverantören gav dem, och skräp tas inte med", () => {
  const rader = dnsrader([
    { record: "SPF", name: "send", type: "MX", value: "feedback.exempel.test", priority: 10, status: "verified" },
    { record: "DKIM", name: "nyckel._domainkey", type: "txt", value: "p=ABC", status: "not_started" },
    { name: "utan-varde", type: "TXT" },
    null,
    "text"
  ]);
  assert.deepEqual(rader, [
    { typ: "MX", namn: "send", varde: "feedback.exempel.test", prioritet: "10", klar: true },
    { typ: "TXT", namn: "nyckel._domainkey", varde: "p=ABC", prioritet: null, klar: false }
  ]);
  assert.equal(dnsrader(JSON.stringify([{ type: "TXT", name: "", value: "v=1" }]))[0]?.namn, "@");
  assert.deepEqual(dnsrader("inte json"), []);
  assert.deepEqual(dnsrader(null), []);
});

test("domänens läge och formulärets fel", () => {
  assert.equal(domanlage("verified").ton, "klar");
  assert.equal(domanlage("pending").ton, "vantar");
  assert.equal(domanlage("failed").ton, "inte");
  assert.equal(domanlage(null).ton, "vantar");
  assert.equal(rensadDoman(" https://www.Exempelbolaget.test/kontakt "), "exempelbolaget.test");
  assert.equal(rensadDoman("@exempelbolaget.test"), "exempelbolaget.test");
  assert.deepEqual(domanfel({ doman: "exempelbolaget.test", lokaldel: "hej", svar: "kim@exempelbolaget.test" }), {});
  const fel = domanfel({ doman: "exempelbolaget", lokaldel: "hej du", svar: "" });
  assert.deepEqual(Object.keys(fel).sort(), ["doman", "lokaldel", "svar"]);
});

test("ägaren och admin får välja: inte läsrollen, säljaren, kundbesöket eller en demo", () => {
  assert.equal(farValjaMejlvag(agare), true);
  // Orkestratörens beslut 2026-12-06: rolltabellens `mejl` är ägarens och adminens.
  assert.equal(farValjaMejlvag({ ...agare, roll: "admin" }), true);
  assert.equal(farValjaMejlvag({ ...agare, roll: "saljare" }), false);
  assert.equal(farValjaMejlvag({ ...agare, roll: "lasare" }), false);
  // Förhandsvisningens läge sätter inte rollen: okänd begränsar inte, som i testläget.
  assert.equal(farValjaMejlvag({ ...agare, roll: undefined }), true);
  assert.equal(farValjaMejlvag({ ...agare, arLasare: true }), false);
  assert.equal(farValjaMejlvag({ ...agare, impersonation: { slug: "x" } }), false);
  assert.equal(farValjaMejlvag({ ...agare, isDemo: true }), false);
  assert.equal(farValjaMejlvag({ ...agare, vy: "demo" }), false);
  assert.equal(farValjaMejlvag({ ...agare, signedIn: false }), false);
});

test("rutan visas bara när valet är tomt, arbetsytan har Leads och den som tittar får välja", () => {
  assert.equal(visaMejlrutan(agare, oversikt()), true);
  assert.equal(visaMejlrutan(agare, null), false);
  assert.equal(visaMejlrutan(agare, oversikt({ mejlval: "snajp_adress" })), false);
  assert.equal(visaMejlrutan({ ...agare, products: ["support"] }, oversikt()), false);
  assert.equal(visaMejlrutan({ ...agare, roll: "saljare" }, oversikt()), false);
  assert.equal(visaMejlrutan({ ...agare, roll: "admin" }, oversikt()), true);
  assert.equal(visaMejlrutan({ ...agare, arLasare: true }, oversikt()), false);
  assert.equal(visaMejlrutan({ ...agare, impersonation: {} }, oversikt()), false);
});

test("proxyns spärr: alla läser, ägare och admin ändrar valet och avsändarna", () => {
  const saljare = { roll: "saljare", impersonerar: false };
  assert.equal(mejlsparr("GET", saljare), null);
  assert.equal(mejlsparr("PUT", { roll: "owner", impersonerar: false }), null);
  // Beslutet 2026-12-06: admin, och `member` som räknas som admin (P11 val 1), får skriva.
  assert.equal(mejlsparr("PUT", { roll: "admin", impersonerar: false }), null);
  assert.equal(mejlsparr("PUT", { roll: "member", impersonerar: false }), null);
  const nej = mejlsparr("PUT", saljare);
  assert.equal(nej?.status, 403);
  assert.equal(nej?.kropp.kod, "bara_agare");
  assert.match(String((nej?.kropp.detail as { meddelande: string }).meddelande), /^Be arbetsytans ägare eller en admin välja hur ni skickar/);
  assert.equal(mejlsparr("put", saljare)?.status, 403);
  assert.equal(mejlsparr("DELETE", { roll: "", impersonerar: false })?.status, 403);
  // Läsrollen och kundbesöket får sina egna besked längre in (kundproxyn och backenden).
  assert.equal(mejlsparr("PUT", { roll: "viewer", impersonerar: false }), null);
  assert.equal(mejlsparr("PUT", { roll: "member", impersonerar: true }), null);
  // En demo väljer ingen riktig avsändare, inte heller som ägare.
  assert.equal(mejlsparr("PUT", { roll: "owner", impersonerar: false, demo: true })?.kropp.kod, "demo");
  assert.equal(mejlsparr("GET", { roll: "owner", impersonerar: false, demo: true }), null);
});

test("mejlvägarna nås bara genom sin egen proxy, också med annan skrivning", () => {
  for (const p of [["Mejl", "val"], ["%6Dejl", "val"], ["MEJL"], ["leads", "..", "mejl", "val"], ["mejl%2Fval"]]) {
    assert.equal(nekasIGenerellaProxyn(p), true, p.join("/"));
  }
  assert.equal(nekasIGenerellaProxyn(["leads", "mejl"]), false);
  const route = readFileSync(new URL("../../app/api/snajp-support/mejl/[[...path]]/route.ts", import.meta.url), "utf8");
  for (const metod of ["PUT", "POST", "PATCH", "DELETE"]) {
    const block = route.split(`export async function ${metod}(`)[1]?.split("export async function")[0] ?? "";
    const sparr = block.indexOf("sparr(");
    const anrop = block.indexOf("proxyAsTenant(");
    assert.ok(sparr > 0 && (anrop < 0 || anrop > sparr), `${metod}: spärren före proxyAsTenant`);
  }
});

// Granskningen av P2 2026-12-05 (fynd 12): adminens demovy går med demokontots nyckel men med
// adminens egen roll (ägare av Snajps arbetsyta) och `isDemo: false`, så mejlsparr släppte den.
// Proxyn läser vyn som de andra vägarna gör (`aktivVy`, lib/actions/team.ts) och stänger den.
test("adminens demovy är stängd i mejlproxyn", () => {
  const route = readFileSync(new URL("../../app/api/snajp-support/mejl/[[...path]]/route.ts", import.meta.url), "utf8");
  const sparr = route.split("async function sparr(")[1]?.split("\n}\n")[0] ?? "";
  assert.ok(sparr.includes("aktivVy()"), "spärren läser vyn");
  assert.match(sparr, /demo:\s*tenant\.isDemo\s*\|\|\s*(\(await aktivVy\(\)\)|lage)\.vy\s*===\s*"demo"/);
});

const kund = (products: Installningslage["products"]): Installningslage => ({ products, addons: [], isPlatformAdmin: false, vy: "admin" });

test("sektionen Mejl finns för Leads eller Support, och inte utan någon av dem", () => {
  const mejl = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "mejl");
  assert.ok(mejl, "sektionen mejl saknas i registret");
  assert.equal(mejl.byggd, true);
  for (const p of [["leads"], ["support"], ["leads", "support"]] as const) {
    assert.equal(sektionSynlig(mejl, kund(p)), true, p.join("+"));
    assert.equal(sektionTillaten(mejl, kund(p)), true, p.join("+"));
  }
  assert.equal(sektionSynlig(mejl, kund([])), false);
  assert.equal(sektionTillaten(mejl, kund(["bookkeeping"])), false);
});

test("Inkorgar är inte längre en egen sektion: adressen leder till Mejl", () => {
  assert.equal(INSTALLNINGSSEKTIONER.some((s) => s.nyckel === "inkorgar"), false);
  assert.equal(sektionForVag(["inkorgar"]), undefined);
  assert.deepEqual(sektionsalias(["inkorgar"]), { nyckel: "mejl", ankare: "mejl-inkorgar" });
  assert.equal(sektionsalias(["mejl"]), null);
  assert.equal(sektionsalias(["foretaget"]), null);
  const sidan = readFileSync(new URL("../../app/(app)/dashboard/installningar/[[...sektion]]/page.tsx", import.meta.url), "utf8");
  assert.ok(sidan.includes("sektionsalias("), "serversidan leder inte den gamla adressen vidare");
});

test("kravens länk till Mejl finns med Leads eller Support", () => {
  const atgard = { etikett: { sv: "Välj", en: "Choose" }, sektion: "mejl", flik: null, ankare: "mejl-satt" };
  assert.equal(kravHref({ atgard, atgardas_av: "agare" }, "/dashboard", ["leads"]), "/dashboard/installningar/mejl#mejl-satt");
  assert.equal(kravHref({ atgard, atgardas_av: "agare" }, "/dashboard", ["support"]), "/dashboard/installningar/mejl#mejl-satt");
  assert.equal(kravHref({ atgard, atgardas_av: "agare" }, "/dashboard", ["bookkeeping"]), null);
});

test("rutan Välj hur ni skickar: i ramen, aldrig i den publika demon, och utan väg att stänga den", () => {
  const ruta = readFileSync(new URL("../../components/crm/app/mejl/ValjMejlvag.tsx", import.meta.url), "utf8");
  // Den visas bara av `visaMejlrutan` (genom `mejlrutansLage`), och den som inte får välja läser inte ens översikten.
  assert.ok(ruta.includes("mejlrutansLage(lage, oversikt)"));
  assert.ok(ruta.includes("useMejloversikt(far)"));
  // Ingen stängning: dialogen är obligatorisk, huvudet har ingen stängknapp och ingen annan knapp stänger.
  assert.ok(ruta.includes('purpose="required"'));
  const huvud = ruta.split("<DialogHeader")[1]?.split("/>")[0] ?? "";
  assert.ok(huvud && !huvud.includes("onOpenChange"), "huvudet har en stängknapp");
  assert.ok(!/setOppen|isOpen=\{/.test(ruta), "rutan har ett eget öppet-läge som går att släcka");
  // Samma val som på sidan, så att texterna aldrig går isär.
  assert.ok(ruta.includes("<Mejlval"));
  const ram = readFileSync(new URL("../../components/crm/app/CrmRam.tsx", import.meta.url), "utf8");
  assert.ok(ram.includes("{publikDemo ? null : <ValjMejlvag bas={bas} onLage={setMejlruta} />}"));
});

test("Skickat från: avsändaren ett mejl gick med, och vart svaret går", () => {
  assert.equal(skickatFran(null), null);
  assert.equal(skickatFran(undefined), null);
  assert.equal(skickatFran({ adress: "", namn: "X", svar_till: null, svar_via_snajp: false }), null);
  assert.deepEqual(skickatFran({ adress: SNAJP, namn: "Exempelbolaget AB", svar_till: null, svar_via_snajp: false }), {
    sv: `Skickat från Exempelbolaget AB <${SNAJP}>.`,
    en: `Sent from Exempelbolaget AB <${SNAJP}>.`
  });
  assert.deepEqual(skickatFran({ adress: SNAJP, namn: null, svar_till: "kim@exempelbolaget.test", svar_via_snajp: false }), {
    sv: `Skickat från ${SNAJP}. Svar till kim@exempelbolaget.test.`,
    en: `Sent from ${SNAJP}. Replies to kim@exempelbolaget.test.`
  });
  // Svarsadressen med kod visas inte: historiken säger att Snajp tar emot svaret.
  assert.deepEqual(skickatFran({ adress: SNAJP, namn: null, svar_till: null, svar_via_snajp: true }), {
    sv: `Skickat från ${SNAJP}. Svaret tas emot av Snajp.`,
    en: `Sent from ${SNAJP}. The reply is received by Snajp.`
  });
  const historik = readFileSync(new URL("../../components/crm/app/iris/LeadHistorik.tsx", import.meta.url), "utf8");
  assert.ok(historik.includes("skickatFran(h.fran)"), "leadets historik visar inte avsändaren");
});

// Granskningen av P2 2026-12-05, fynd 8: Kontrollera visade alltid "Kontrollen är startad"
// oavsett vad leverantören svarade. Utfallet följer nu domänens status efter kontrollen.
test("Kontrollera visar utfallet", () => {
  assert.deepEqual(kontrollutfall("verified"), {
    text: { sv: "Domänen är kontrollerad. Mejlen går från den.", en: "The domain is verified. The emails go from it." },
    fel: false
  });
  for (const status of ["failed", "temporary_failure"]) {
    const u = kontrollutfall(status);
    assert.equal(u.fel, true, status);
    assert.match(u.text.sv, /hittade inte raderna/);
    assert.match(u.text.en, /did not find the records/);
  }
  for (const status of ["pending", "not_started", null]) {
    const u = kontrollutfall(status);
    assert.equal(u.fel, false);
    assert.match(u.text.sv, /Kontrollen är startad/);
  }
  const vy = readFileSync(new URL("../../components/crm/app/mejl/EgenDoman.tsx", import.meta.url), "utf8");
  assert.match(vy, /kontrollutfall\(/, "ytan visar utfallet");
});

// Granskningen av P2 2026-12-05, fynd 14: en GET som startade före en sparning
// kunde komma tillbaka efter den och skriva över det nya läget med det gamla.
test("ett svar som kommer i fel ordning kastas, och en skrivning går före en pågående läsning", async () => {
  const { Svarsordning } = await import("./mejl.ts");
  const o = new Svarsordning();
  const forsta = o.start();
  const andra = o.start();
  assert.equal(o.galler(forsta), false, "den äldre läsningen kastas");
  assert.equal(o.galler(andra), true);
  const lasning = o.start();
  o.skrivet();
  assert.equal(o.galler(lasning), false, "en läsning som startade före sparningen kastas");
  const kalla = readFileSync(new URL("../../components/crm/app/mejl/kalla.tsx", import.meta.url), "utf8");
  assert.match(kalla, /new Svarsordning\(\)/);
  assert.match(kalla, /galler\(nr\)/);
  assert.match(kalla, /\.skrivet\(\)/);
});

// Granskningen av P2 2026-12-05, fynd 16: en ändrad vidare-adress som sedan
// doldes (inkorgen kopplades) räknades som en ändring. Spara skickade ett tomt
// PUT och sa "Sparat" fast inget sparades.
test("bara synliga fält räknas som ändrade, och ett dolt fält ger aldrig ett tomt PUT", async () => {
  const { avsandarandring } = await import("./mejl.ts");
  const start = { namn: "Bolaget", vidare: "svar@bolaget.se", viaSnajp: true };
  const v = { namn: "Bolaget ", vidare: "ny@bolaget.se", viaSnajp: false };
  assert.deepEqual(avsandarandring(v, start, { medInkorg: true, mottagning: true }), {});
  assert.deepEqual(avsandarandring(v, start, { medInkorg: false, mottagning: false }), { vidare_till: "ny@bolaget.se" });
  assert.deepEqual(avsandarandring(v, start, { medInkorg: false, mottagning: true }), { vidare_till: "ny@bolaget.se", svarslage: "direkt" });
  assert.deepEqual(avsandarandring({ ...v, namn: "Nytt" }, start, { medInkorg: true, mottagning: true }), { namn: "Nytt" });
  const sektion = readFileSync(new URL("../../components/crm/app/installningar/MejlSektion.tsx", import.meta.url), "utf8");
  assert.match(sektion, /avsandarandring\(/);
  assert.match(sektion, /const andrad = Object\.keys\(falt\)\.length > 0/);
});

// Granskningen av P2 2026-12-05, fynd 17: ett fel på GET /mejl gjorde att
// rutan aldrig visades den sessionen, och rutan och frågan om autopiloten
// kunde vara öppna samtidigt.
test("rutan prövar igen efter ett fel, och autopilotfrågan väntar tills valet är känt och gjort", async () => {
  const { mejlrutansLage, MEJLRUTAN_OMFORSOK_MS } = await import("./mejl.ts");
  const agare: Parameters<typeof mejlrutansLage>[0] = { signedIn: true, arLasare: false, roll: "agare", isDemo: false, vy: "kund", products: ["leads"] };
  const utanVal = { mejlval: null } as unknown as Parameters<typeof mejlrutansLage>[1];
  const medVal = { mejlval: "snajp_adress" } as unknown as Parameters<typeof mejlrutansLage>[1];
  assert.equal(mejlrutansLage(agare, null), "okand");
  assert.equal(mejlrutansLage(agare, utanVal), "oppen");
  assert.equal(mejlrutansLage(agare, medVal), "stangd");
  const utanLeads = { ...agare, products: ["support"] } as typeof agare;
  assert.equal(mejlrutansLage(utanLeads, null), "stangd", "den som inte får välja läser aldrig och väntar aldrig");
  assert.ok(MEJLRUTAN_OMFORSOK_MS >= 10_000 && MEJLRUTAN_OMFORSOK_MS <= 60_000);

  const ruta = readFileSync(new URL("../../components/crm/app/mejl/ValjMejlvag.tsx", import.meta.url), "utf8");
  assert.match(ruta, /MEJLRUTAN_OMFORSOK_MS/);
  assert.match(ruta, /usePathname\(\)/);
  assert.match(ruta, /onLage/);
  const ram = readFileSync(new URL("../../components/crm/app/CrmRam.tsx", import.meta.url), "utf8");
  assert.match(ram, /mejlruta === "stangd" \? <AutopilotForslag/);
});

// Granskningen av P2 2026-12-05, småsak: aliaset slogs upp i ett vanligt
// objekt, och /installningar/constructor ledde till "undefined#undefined".
test("aliaset läser bara sina egna nycklar, aldrig objektets prototyp", () => {
  for (const nyckel of ["constructor", "toString", "__proto__", "hasOwnProperty", "valueOf"]) {
    assert.equal(sektionsalias([nyckel]), null, nyckel);
  }
  assert.deepEqual(sektionsalias(["inkorgar"]), { nyckel: "mejl", ankare: "mejl-inkorgar" });
});

// Granskningen av P2 2026-12-05, småsak: en domän med å, ä eller ö fick
// beskedet "utan https och utan @", som inte var felet. Domänen skickas nu i
// den form DNS och leverantören läser (punycode), och backendens mönster tar den.
test("en domän med å, ä eller ö går igenom som punycode", () => {
  assert.equal(rensadDoman("Åkeri.se"), "xn--keri-poa.se");
  assert.equal(rensadDoman("https://www.Bolaget.se/om"), "bolaget.se");
  const fel = domanfel({ doman: "åkeri.se", lokaldel: "hej", svar: "svar@åkeri.se" });
  assert.equal(fel.doman, undefined);
  assert.ok(domanfel({ doman: "inte en domän", lokaldel: "hej", svar: "svar@bolaget.se" }).doman);
});

// Bildfynd B2 (granskningen av P2 2026-12-05): rubriken i rutan bar en orange
// fokusram på mobil i en bild men inte i en annan. Bilden med ram togs 10.17,
// före regeln i crm.css (steg 9, 13.07); bilden utan ram efter. Rubriken får
// fokus av koden för skärmläsare och ska aldrig rita ramen. Uppmätt
// 2026-12-06: fokuserad H2, :focus-visible, outline none, i 390 och 1440.
test("rutans rubrik fokuseras utan att rita en ram", () => {
  const css = readFileSync(new URL("../../components/crm/app/crm.css", import.meta.url), "utf8");
  const regel = css.match(/\.crm-mejlvalsruta \[tabindex="-1"\]:focus-visible\s*\{([^}]*)\}/);
  assert.ok(regel, "regeln för rutans rubrik saknas i crm.css");
  assert.match(regel[1], /outline:\s*none/);
  assert.match(regel[1], /box-shadow:\s*none/);
  const ruta = readFileSync(new URL("../../components/crm/app/mejl/ValjMejlvag.tsx", import.meta.url), "utf8");
  assert.match(ruta, /<Dialog isOpen[\s\S]{0,200}?className="crm-mejlvalsruta"/);
});

// Bildfynd B3 (granskningen av P2 2026-12-05): på mobil bröts adresserna mitt i
// ord ("support@exempelbolaget.te / st", "@utskick.exempe / l.test"). Adressen
// får bara brytas före `<` och `@`; domänen hålls ihop.
test("en adress bryts före < och @, aldrig mitt i domänen", () => {
  assert.deepEqual(adressdelar("Exempelbolaget AB <exempelbolaget@utskick.exempel.test>"), [
    "Exempelbolaget AB ",
    "<exempelbolaget",
    "@utskick.exempel.test>"
  ]);
  assert.deepEqual(adressdelar("support@exempelbolaget.test"), ["support", "@exempelbolaget.test"]);
  assert.deepEqual(adressdelar(""), []);
});

test("Era avsändare och Från bryter inte adressen med break-all, och adressen tar en egen rad på smal skärm", () => {
  const sektion = readFileSync(new URL("../../components/crm/app/installningar/MejlSektion.tsx", import.meta.url), "utf8");
  const fran = sektion.match(/<span data-mejl="fran"[^\n]*/);
  assert.ok(fran);
  assert.doesNotMatch(fran[0], /break-all/);
  const lista = sektion.slice(sektion.indexOf('data-mejl="avsandare"'), sektion.indexOf("</ul>", sektion.indexOf('data-mejl="avsandare"')));
  assert.doesNotMatch(lista, /break-all/);
  assert.match(lista, /basis-full/);
  assert.match(sektion, /<Adress text=\{a\.adress\} \/>/);
  assert.match(sektion, /<Adress text=\{fran\} \/>/);
});

// Bildfynd B6 (granskningen av P2 2026-12-05): säljaren fick länken "Välj hur
// ni skickar" i varningen på sidan Mejl fast valen var låsta för den, och raden
// vid valen sa "En admin ... Be arbetsytans ägare." Den som inte får välja får
// ingen länk, en mening om vem som gör det, och en rad vid valen.
test("den som inte får välja får ingen länk i varningen, och vem som ändrar står vid valen", () => {
  assert.equal(BE_AGAREN.mejlval.sv, "Be arbetsytans ägare eller en admin välja hur ni skickar.");
  assert.equal(BE_AGAREN.mejlval.en, "Ask the workspace owner or an admin to choose how you send.");
  for (const n of ["mejlval", "saknas", "svarsvag"] as const) {
    assert.match(BE_AGAREN[n].sv, /^Be arbetsytans ägare /);
    assert.match(BE_AGAREN[n].en, /^Ask the workspace owner /);
  }
  assert.equal(BARA_AGAREN_ANDRAR.sv, "Bara arbetsytans ägare och admin kan ändra hur ni skickar.");
  const sektion = readFileSync(new URL("../../components/crm/app/installningar/MejlSektion.tsx", import.meta.url), "utf8");
  const idag = sektion.slice(sektion.indexOf("function IdagKort("), sektion.indexOf("<MetadataList", sektion.indexOf("function IdagKort(")));
  assert.match(idag, /useFarValjaMejlvag\(\)/);
  assert.match(idag, /endContent=\{far \? <Krocklank/);
  assert.match(idag, /BE_AGAREN\[/);
  const kalla = readFileSync(new URL("../../components/crm/app/mejl/kalla.tsx", import.meta.url), "utf8");
  assert.match(kalla, /skal: text\(BARA_AGAREN_ANDRAR\)/);
});

test("en vidare-adress på Snajps egna domäner får backendens text vid fältet (P2 runda 2)", () => {
  for (const fil of ["../../components/crm/app/installningar/MejlSektion.tsx", "../../components/crm/app/mejl/Mejlval.tsx"]) {
    const kalla = readFileSync(new URL(fil, import.meta.url), "utf8");
    assert.match(kalla, /orsak\.kod === "vidare_reserverad"[^\n]*orsak\.text/, fil);
  }
});

// Antons fynd i development 2026-12-06: en ny kund som valt Testkund i onboardingen bär
// `isDemo` tills provperioden startar (migration 040 och 172), och rutan Välj hur ni skickar
// visades därför aldrig. Valet nekades dessutom i proxyn och i backenden (403 `demo`).
test("en testkund möts av rutan och får välja, demon gör det inte", async () => {
  const { mejlrutansLage, farValjaMejlvag, arTestkundSlug } = await import("./mejl.ts");
  const testkund: Parameters<typeof mejlrutansLage>[0] = { signedIn: true, arLasare: false, roll: "agare", isDemo: true, arTestkund: true, vy: "admin", products: ["leads"] };
  const utanVal = { mejlval: null } as unknown as Parameters<typeof mejlrutansLage>[1];
  assert.equal(farValjaMejlvag(testkund), true);
  assert.equal(mejlrutansLage(testkund, utanVal), "oppen");
  // Demokontot och adminens demovy får fortfarande inte välja.
  assert.equal(mejlrutansLage({ ...testkund, arTestkund: false }, utanVal), "stangd");
  assert.equal(mejlrutansLage({ ...testkund, vy: "demo" }, utanVal), "stangd");
  // Proxyns spärr: testkunden skriver, demon gör det inte.
  assert.equal(mejlsparr("PUT", { roll: "owner", impersonerar: false, demo: true, testkund: true }), null);
  assert.equal(mejlsparr("PUT", { roll: "owner", impersonerar: false, demo: true })?.status, 403);
  assert.equal(arTestkundSlug("testkund-ab12cd34"), true);
  assert.equal(arTestkundSlug("testkund"), true);
  assert.equal(arTestkundSlug("kund-ab12cd34"), false);
  assert.equal(arTestkundSlug(null), false);
  const proxy = readFileSync(new URL("../../app/api/snajp-support/mejl/[[...path]]/route.ts", import.meta.url), "utf8");
  assert.match(proxy, /testkund: arTestkundSlug\(tenant\.slug\)/);
  const kalla = readFileSync(new URL("../../components/crm/app/mejl/kalla.tsx", import.meta.url), "utf8");
  assert.match(kalla, /if \(arMejldemo\(lage\)\)/);
});
