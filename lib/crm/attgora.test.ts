/**
 * Att göra som en kö (steg 5.10, OV-060 till OV-079, KV-170). Kör: node --test lib/crm/attgora.test.ts
 *
 * Beteendet är dagens components/leads/AttGora.tsx och köläget i
 * components/snajp/Dashboard.tsx; svarens form backendens (inbox.py:list_inbox,
 * leads.py:list_review_queue, leads_suite.py:samtalsantal, kvitton.py).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  HINKAR,
  KOER,
  SKRIVLAGE,
  aldsta,
  arUtskick,
  detaljvag,
  far,
  handlingsvagar,
  hinkar,
  inkorgsrader,
  kandSumma,
  kolage,
  kolank,
  koerFor,
  kovag,
  kvittorader,
  ordna,
  radhandlingar,
  samtalsantal,
  total,
  utkastrader,
  irisutfall,
  svarsutfall,
  godkannFel,
  godkannSparr,
  jamforUtkast,
  svarsamne,
  halvGrupp,
  nadde,
  antalText,
  totalFler,
  LASTAK,
  type Inkorgsrad,
  type Ko
} from "./attgora.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const mejl = (id: string, extra: Partial<Inkorgsrad> = {}): Inkorgsrad => ({
  id,
  from_email: `${id}@exempel.test`,
  from_name: null,
  subject: `Ämne ${id}`,
  received_at: "2026-12-01T10:00:00Z",
  status: "escalated",
  hanterad_at: null,
  ...extra
});

test("köerna följer produkterna, i viktordning, och kvitton bara med bookkeeping", () => {
  assert.deepEqual(koerFor(["leads", "support"]), ["eskalerade", "vantar", "larm", "leadsvar", "utkast", "samtal"]);
  assert.deepEqual(koerFor(["support"]), ["eskalerade", "vantar", "larm"]);
  assert.deepEqual(koerFor(["leads"]), ["leadsvar", "utkast", "samtal"]);
  assert.deepEqual(koerFor(["leads", "support", "bookkeeping"]).at(-1), "kvitton");
  assert.deepEqual(koerFor([]), []);
  // Ordningen i registret är viktordningen: det eskalerade först, kvittona sist.
  assert.deepEqual(KOER.map((k) => k.id), ["eskalerade", "vantar", "larm", "leadsvar", "utkast", "samtal", "kvitton"]);
});

test("varje kö läses genom samma ändpunkt som dagens Att göra", () => {
  const idag = new Date(2026, 11, 2, 9, 0);
  assert.equal(kovag("eskalerade"), "/inbox?status=escalated");
  assert.equal(kovag("vantar"), "/inbox?status=awaiting_approval");
  assert.equal(kovag("larm"), "/inbox?status=att_hantera");
  assert.equal(kovag("leadsvar"), "/inbox?klass=lead&limit=200");
  assert.equal(kovag("utkast"), "/leads/queue");
  assert.equal(kovag("samtal"), "/leads/samtal/antal");
  assert.equal(kovag("kvitton", idag), "/kvitton?fran=2025-12-02&till=2026-12-02");
});

test("larm med samma ämne blir en rad med alla larmen, och tomt ämne är ett ämne", () => {
  const rader = inkorgsrader("larm", [
    mejl("a", { subject: "Studsat", received_at: "2026-12-01T08:00:00Z", status: "att_hantera" }),
    mejl("b", { subject: "Studsat", received_at: "2026-12-01T09:00:00Z", status: "att_hantera" }),
    mejl("c", { subject: "", status: "att_hantera" }),
    mejl("d", { subject: null, status: "att_hantera" })
  ]);
  assert.equal(rader.length, 2);
  const studsat = rader.find((r) => r.rubrik === "Studsat");
  assert.equal(studsat?.id, "b", "raden är det senaste larmet");
  assert.deepEqual(studsat?.ids.sort(), ["a", "b"]);
  assert.equal(studsat?.antal, 2);
  assert.equal(rader.find((r) => r.rubrik === "")?.antal, 2);
  // Räknaren räknar larmen, inte grupperna (OV-068).
  assert.equal(kolage("larm", rader)?.antal, 4);
});

test("en larmgrupp är avbockad först när alla larmen i den är det", () => {
  const halv = inkorgsrader("larm", [mejl("a", { subject: "X", hanterad_at: "2026-12-01T11:00:00Z" }), mejl("b", { subject: "X" })]);
  assert.equal(halv[0].hanterad, false);
  const hel = inkorgsrader("larm", [mejl("a", { subject: "X", hanterad_at: "t" }), mejl("b", { subject: "X", hanterad_at: "t" })]);
  assert.equal(hel[0].hanterad, true);
});

test("ett avbockat mejl väntar inte: raden står kvar men räknas inte (OV-069), leadsvar bara ohanterade (OV-071)", () => {
  const esk = inkorgsrader("eskalerade", [mejl("a"), mejl("b", { hanterad_at: "2026-12-01T11:00:00Z" })]);
  assert.equal(esk.length, 2, "den avbockade raden står kvar");
  assert.equal(kolage("eskalerade", esk)?.antal, 1);
  const svar = inkorgsrader("leadsvar", [mejl("a", { status: "lead" }), mejl("b", { status: "lead", hanterad_at: "t" })]);
  assert.deepEqual(svar.map((r) => r.id), ["a"]);
  assert.equal(kolage("leadsvar", svar)?.antal, 1);
});

test("bara ett väntande svarsutkast går att godkänna i raden", () => {
  const [med, utan, hanterat] = inkorgsrader("vantar", [
    mejl("a", { status: "awaiting_approval", draft: { id: "d1", content: "Hej!", status: "pending" } }),
    mejl("b", { status: "awaiting_approval", draft: null }),
    mejl("c", { status: "awaiting_approval", draft: { id: "d3", content: "Hej!", status: "approved" } })
  ]);
  assert.deepEqual(med.utkast, { id: "d1", text: "Hej!", mottagare: "a@exempel.test", amne: "Ämne a", svans: null });
  assert.deepEqual(radhandlingar(med), ["godkann", "taover"]);
  assert.deepEqual(radhandlingar(utan), []);
  assert.deepEqual(radhandlingar(hanterat), []);
});

test("åtgärderna per kö: bocka av, ångra, godkänn, och inget för samtal och kvitton", () => {
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.deepEqual(radhandlingar(esk), ["hanterad"]);
  const [avbockad] = inkorgsrader("eskalerade", [mejl("a", { hanterad_at: "t" })]);
  assert.deepEqual(radhandlingar(avbockad), ["ohanterad"]);
  const [svar] = inkorgsrader("leadsvar", [mejl("a", { status: "lead" })]);
  assert.deepEqual(radhandlingar(svar), ["hanterad"]);
  const [utk] = utkastrader([{ id: "q1", company_name: "Exempelbolaget AB", prospect_email: "kim@exempelbolaget.test", subject: "Hej", brodtext: " Text " }]);
  assert.deepEqual(radhandlingar(utk), ["godkann"]);
  assert.equal(utk.utkast?.text, "Text");
  const [kv] = kvittorader([{ id: "k1", motpart: "Exempelbolaget AB", status: "granska", brutto: "125.5" }]);
  assert.deepEqual(radhandlingar(kv), []);
});

test("vad som får göras i vilket läge: läsrollen ingenting, kundbesöket ingenting", () => {
  for (const h of ["godkann", "taover", "hanterad", "ohanterad"] as const) {
    assert.deepEqual(far(h, { lasare: false, besok: false }), { far: true, skal: null });
    assert.deepEqual(far(h, { lasare: true, besok: false }), { far: false, skal: "lasroll" });
    assert.deepEqual(far(h, { lasare: false, besok: true }), { far: false, skal: "besok" });
    // Läsrollen går före kundbesöket, som i useSkrivratt.
    assert.equal(far(h, { lasare: true, besok: true }).skal, "lasroll");
  }
  assert.equal(SKRIVLAGE.godkann, "skicka");
  assert.equal(SKRIVLAGE.taover, "stangt");
  assert.equal(arUtskick("godkann"), true);
  assert.equal(arUtskick("hanterad"), false);
});

test("varje skickande väg står i proxyns spärr för kundbesök (UTSKICK_VAGAR)", () => {
  const auth = readFileSync(join(ROT, "app/api/snajp-support/_auth.ts"), "utf8");
  const m = auth.match(/export const UTSKICK_VAGAR =\s*\/(.+)\/;/);
  assert.ok(m, "UTSKICK_VAGAR finns inte i _auth.ts");
  const spärr = new RegExp(m[1]);
  const [svar] = inkorgsrader("vantar", [mejl("a b", { status: "awaiting_approval", draft: { id: "d 1", content: "Hej", status: "pending" } })]);
  const [utk] = utkastrader([{ id: "q-1", prospect_email: "kim@exempelbolaget.test" }]);
  for (const r of [svar, utk]) {
    const vagar = handlingsvagar(r, "godkann");
    assert.equal(vagar.length, 1);
    assert.ok(spärr.test(`/api${vagar[0].vag}`), `${vagar[0].vag} stoppas inte under kundbesök`);
  }
  // Bocka av och ta över skickar inget, och står inte där.
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.equal(spärr.test(`/api${handlingsvagar(esk, "hanterad")[0].vag}`), false);
  assert.equal(spärr.test(`/api${handlingsvagar(svar, "taover")[0].vag}`), false);
});

test("åtgärdens vägar: kundtjänstens svar utan ändrad text, en larmgrupp ett mejl i taget", () => {
  const [svar] = inkorgsrader("vantar", [mejl("a", { status: "awaiting_approval", draft: { id: "d1", content: "Hej", status: "pending" } })]);
  assert.deepEqual(handlingsvagar(svar, "godkann"), [{ vag: "/drafts/d1/approve", kropp: "{}" }]);
  assert.deepEqual(handlingsvagar(svar, "taover"), [{ vag: "/inbox/a/takeover", kropp: "" }]);
  const [grupp] = inkorgsrader("larm", [mejl("a", { subject: "X" }), mejl("b", { subject: "X" })]);
  assert.deepEqual(
    handlingsvagar(grupp, "hanterad").map((v) => v.vag).sort(),
    ["/inbox/a/hanterad", "/inbox/b/hanterad"]
  );
  assert.equal(handlingsvagar(grupp, "ohanterad")[0].kropp, JSON.stringify({ hanterad: false }));
  const [utk] = utkastrader([{ id: "q1" }]);
  assert.deepEqual(handlingsvagar(utk, "godkann"), [{ vag: "/leads/queue/q1/approve", kropp: "" }]);
});

test("ordningen: ohanterat före avbockat, och det som väntat längst först", () => {
  const rader = inkorgsrader("eskalerade", [
    mejl("ny", { received_at: "2026-12-02T08:00:00Z" }),
    mejl("gammal", { received_at: "2026-11-28T08:00:00Z" }),
    mejl("klar", { received_at: "2026-11-20T08:00:00Z", hanterad_at: "t" }),
    mejl("mitten", { received_at: "2026-12-01T08:00:00Z" })
  ]);
  assert.deepEqual(ordna(rader).map((r) => r.id), ["gammal", "mitten", "ny", "klar"]);
  // Utan tid: backendens ordning står kvar.
  const kv = kvittorader([{ id: "k2", status: "ny" }, { id: "k1", status: "ny" }, { id: "k0", status: "klar" }]);
  assert.deepEqual(ordna(kv).map((r) => r.id), ["k2", "k1"]);
});

test("totalen är okänd tills varje kö svarat, och ett fel räknas aldrig som noll", () => {
  const koer: Ko[] = ["eskalerade", "vantar", "leadsvar"];
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] } }, koer), null);
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] }, leadsvar: null }, koer), null);
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] }, leadsvar: { antal: 0, tider: [] } }, koer), 3);
  assert.equal(total({ eskalerade: { antal: 0, tider: [] }, vantar: { antal: 0, tider: [] }, leadsvar: { antal: 0, tider: [] } }, koer), 0);
  // Menypostens tal: det kända, så att talet inte försvinner när en kö faller.
  assert.equal(kandSumma({ eskalerade: { antal: 2, tider: [] }, leadsvar: null }, koer), 2);
});

test("samtalen räknar båda listorna, och kvittona har ingen ankomsttid", () => {
  assert.equal(samtalsantal({ aterkoppling: 2, ring: 3 }), 5);
  assert.equal(samtalsantal(null), 0);
  assert.deepEqual(kolage("samtal", [], 4), { antal: 4, tider: [], fler: false });
  const kv = kvittorader([{ id: "k1", status: "granska", datum: "2026-11-30", brutto: "99.5", valuta: null }]);
  assert.deepEqual(kolage("kvitton", kv), { antal: 1, tider: [], fler: false });
  assert.deepEqual(kv[0].kvitto, { datum: "2026-11-30", kategori: null, brutto: 99.5, valuta: "SEK" });
  assert.equal(kvittorader([{ id: "k1", status: "ny", brutto: "" }])[0].kvitto?.brutto, null);
});

test("åldershinkarna: fyra i fast ordning, gränserna vid en timme, ett dygn och tre dygn", () => {
  const nu = Date.parse("2026-12-02T12:00:00Z");
  const h = 3_600_000;
  const tider = [nu - 10 * 60_000, nu - h, nu - 23 * h, nu - 24 * h, nu - 71 * h, nu - 72 * h, nu - 400 * h, nu + 5 * 60_000];
  const ut = hinkar(tider, nu);
  assert.deepEqual(ut.map((x) => x.id), HINKAR.map((x) => x.id));
  assert.deepEqual(ut.map((x) => x.antal), [2, 2, 2, 2]);
  assert.deepEqual(ut.map((x) => x.andel), [25, 25, 25, 25]);
  assert.deepEqual(hinkar([], nu).map((x) => x.antal), [0, 0, 0, 0]);
  assert.equal(aldsta({ eskalerade: { antal: 2, tider: [5, 3] }, vantar: null }, ["eskalerade", "vantar"]), 3);
  assert.equal(aldsta({}, ["eskalerade"]), null);
});

test("raden leder till den befintliga vyn under samma rot", () => {
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.equal(detaljvag(esk, "/dashboard"), "/dashboard/support/arenden?status=escalated&arende=a");
  const [larm] = inkorgsrader("larm", [mejl("b", { status: "att_hantera" })]);
  assert.equal(detaljvag(larm, "/demo"), "/demo/support/arenden?status=att_hantera&arende=b");
  const [svar] = inkorgsrader("leadsvar", [mejl("c", { status: "lead" })]);
  assert.equal(detaljvag(svar, "/dashboard"), "/dashboard/leads/konversationer?mejl=c");
  const [utk] = utkastrader([{ id: "q1" }]);
  assert.equal(detaljvag(utk, "/forhandsvisning/crm"), "/forhandsvisning/crm/leads/utkast?utkast=q1");
  const [kv] = kvittorader([{ id: "k1", status: "ny" }]);
  assert.equal(detaljvag(kv, "/dashboard"), null);
  // Kvittona leder till CRM:ets kvittolista (steg 5.13), urvalet Att granska och samma år som kön läser; demon har inga kvitton.
  assert.equal(kolank("kvitton", "/dashboard", new Date(2026, 11, 2)), "/dashboard/kvitton/underlag?urval=granska&fran=2025-12-02&till=2026-12-02");
  assert.equal(kolank("kvitton", "/forhandsvisning/crm", new Date(2026, 11, 2)), "/forhandsvisning/crm/kvitton/underlag?urval=granska&fran=2025-12-02&till=2026-12-02");
  assert.equal(kolank("kvitton", "/demo"), null);
  assert.equal(kolank("vantar", "/dashboard"), "/dashboard/support/arenden?status=awaiting_approval");
});

// ---------------------------------------------------------------------------
// Utskicket i raden (granskningen 2026-12-02, punkt 1 till 5)
// ---------------------------------------------------------------------------

const svarsrad = (draft: { id: string; content: string; status: string } | null, extra: Partial<Inkorgsrad> = {}) =>
  inkorgsrader("vantar", [mejl("a", { status: "awaiting_approval", draft, ...extra })])[0];

test("ett tomt utkast har ingen Godkänn i raden, bara skälet (samma krav som utkastredigeraren)", () => {
  const tomt = svarsrad({ id: "d1", content: "  \n ", status: "pending" });
  assert.ok(godkannSparr(tomt), "ett svar utan text får inte gå ut");
  assert.deepEqual(radhandlingar(tomt), ["taover"]);
  const fullt = svarsrad({ id: "d1", content: "Hej!", status: "pending" });
  assert.equal(godkannSparr(fullt), null);
  // Kundtjänstens svar har ingen ämnesrad att pröva: ett ärende utan ämne går att godkänna.
  assert.equal(godkannSparr(svarsrad({ id: "d1", content: "Hej!", status: "pending" }, { subject: null })), null);

  const [utanText] = utkastrader([{ id: "q1", subject: "Hej", brodtext: "   " }]);
  assert.match(godkannSparr(utanText)!.sv, /ingen text/);
  assert.deepEqual(radhandlingar(utanText), []);
  const [utanAmne] = utkastrader([{ id: "q2", subject: " ", brodtext: "Text" }]);
  assert.match(godkannSparr(utanAmne)!.sv, /ingen ämnesrad/);
  assert.deepEqual(radhandlingar(utanAmne), []);
  const [langtAmne] = utkastrader([{ id: "q3", subject: "x".repeat(201), brodtext: "Text" }]);
  assert.match(godkannSparr(langtAmne)!.sv, /200 tecken/);
  const [precis] = utkastrader([{ id: "q4", subject: "x".repeat(200), brodtext: "Text" }]);
  assert.equal(godkannSparr(precis), null);
  assert.deepEqual(radhandlingar(precis), ["godkann"]);
  // Skälet finns på båda språken.
  assert.ok(godkannSparr(utanText)!.en && godkannSparr(utanAmne)!.en);
});

test("öppnat i brevlådan, obesvarat märks på raden; besvarat i brevlådan likaså", () => {
  assert.equal(svarsrad({ id: "d1", content: "Hej", status: "pending" }, { last_i_brevladan: true }).brevlada, "oppnat");
  assert.equal(svarsrad({ id: "d1", content: "Hej", status: "pending" }, { last_i_brevladan: true, besvarat_i_brevladan: true }).brevlada, "besvarat");
  assert.equal(svarsrad({ id: "d1", content: "Hej", status: "pending" }).brevlada, null);
});

test("Iris-utkastet bär svansen (signatur och fot), och kundtjänstens svar får backendens ämnesrad", () => {
  const [u] = utkastrader([{ id: "q1", subject: "Hej", brodtext: "Text", svans: "Kim Exempel\n\n--\nFot" }]);
  assert.equal(u.utkast?.svans, "Kim Exempel\n\n--\nFot");
  assert.equal(svarsamne("Garantin"), "Re: Garantin");
  assert.equal(svarsamne("RE: Garantin"), "RE: Garantin");
  assert.equal(svarsamne(""), "Re: ert ärende");
  assert.equal(svarsamne(null), "Re: ert ärende");
});

test("posten läses om före sändningen: ändrad text, borta eller okänd skickar inget", () => {
  const visad = svarsrad({ id: "d1", content: "Hej Kim!", status: "pending" });
  assert.equal(jamforUtkast(visad, svarsrad({ id: "d1", content: "Hej Kim!", status: "pending" })), "samma");
  assert.equal(jamforUtkast(visad, svarsrad({ id: "d1", content: "Hej Kim! Ändrat.", status: "pending" })), "andrad");
  // Godkänt, avvisat eller övertaget någon annanstans: inget väntande utkast.
  assert.equal(jamforUtkast(visad, svarsrad({ id: "d1", content: "Hej Kim!", status: "approved" })), "borta");
  // Ett nytt utkast på samma mejl är inte det som visades.
  assert.equal(jamforUtkast(visad, svarsrad({ id: "d2", content: "Hej Kim!", status: "pending" })), "borta");
  assert.equal(jamforUtkast(visad, null), "borta");
  // Syns inte i en lista som nådde sitt tak: okänt, och inget skickas.
  assert.equal(jamforUtkast(visad, null, true), "okand");

  const [iris] = utkastrader([{ id: "q1", subject: "Hej", brodtext: "Text", svans: "Sig", prospect_email: "kim@exempelbolaget.test" }]);
  const ny = (p: Record<string, string>) => utkastrader([{ id: "q1", subject: "Hej", brodtext: "Text", svans: "Sig", prospect_email: "kim@exempelbolaget.test", ...p }])[0];
  assert.equal(jamforUtkast(iris, ny({})), "samma");
  assert.equal(jamforUtkast(iris, ny({ subject: "Hej igen" })), "andrad");
  assert.equal(jamforUtkast(iris, ny({ svans: "Ny signatur" })), "andrad");
  assert.equal(jamforUtkast(iris, ny({ prospect_email: "annan@exempelbolaget.test" })), "andrad");
});

test("varje utfall av Godkänn och skicka på Iris väg sägs som Utkast säger det, aldrig skickat när det köats eller stoppats", () => {
  const sent = irisutfall({ utfall: "sent" }, "kim@exempelbolaget.test");
  assert.deepEqual([sent.lage, sent.text.sv, sent.klar], ["skickat", "Skickat till kim@exempelbolaget.test.", true]);
  const koat = irisutfall({ utfall: "requeued" }, "kim@exempelbolaget.test");
  assert.equal(koat.lage, "koat");
  assert.match(koat.text.sv, /^Godkänt\. Mejlet till kim@exempelbolaget\.test skickas i tur och ordning/);
  assert.doesNotMatch(koat.text.sv, /skickat/i);
  for (const u of ["blocked", "awaiting_review", "sandfel"]) {
    const s = irisutfall({ utfall: u, besked: "Stoppat av en sändspärr: Adressen är spärrad.", skal: "Adressen är spärrad." }, "x");
    assert.equal(s.lage, "stoppat");
    assert.equal(s.text.sv, "Inte skickat: Adressen är spärrad.");
    assert.equal(s.klar, false, "utkastet står kvar");
  }
  // Skälet ur beskedet när `skal` saknas, som skalUr.
  assert.equal(irisutfall({ utfall: "blocked", besked: "Stoppat av en sändspärr: Karens." }, "x").text.sv, "Inte skickat: Karens.");
  assert.equal(irisutfall({ utfall: "blocked" }, "x").text.sv, "Inte skickat.");
  // 200 med redan_hanterad: redan hanterat någon annanstans, inget skickades härifrån.
  const redan = irisutfall({ utfall: "redan_hanterad", besked: "Utkastet är redan hanterat." }, "x");
  assert.equal(redan.lage, "redan");
  assert.match(redan.text.sv, /redan hanterat.*annan flik eller av en kollega.*Ingenting skickades härifrån nu/);
  assert.match(redan.text.en, /already been handled.*Nothing was sent from here now/);
  assert.equal(svarsutfall("kim@kund.test").lage, "skickat");
});

test("ett godkännande som föll: redan hanterat, borta, stoppat, inte skickat eller okänt", () => {
  const t = (sv: string) => ({ sv, en: sv });
  // drafts.py: 409 "Utkastet är redan godkänt." betyder att någon annan redan skickat det.
  const redan = godkannFel("vantar", { status: 409, text: t("Utkastet är redan godkänt.") });
  assert.equal(redan.lage, "redan");
  assert.match(redan.text.sv, /Ingenting skickades härifrån nu/);
  assert.equal(godkannFel("vantar", { status: 404, text: t("Utkastet finns inte.") }).lage, "borta");
  // En begränsad mottagare är ett beslut: inte skickat, och samma svar igen.
  const stopp = godkannFel("vantar", { status: 409, text: t("Mottagaren är begränsad.") });
  assert.deepEqual([stopp.lage, stopp.igen], ["stoppat", false]);
  // Backendens 502 (SandningsFel) kommer före varje statusskrivning: inget gick ut, och ett nytt försök är säkert.
  const sandfel = godkannFel("vantar", { status: 502, text: t("Svaret kunde inte skickas.") });
  assert.deepEqual([sandfel.lage, sandfel.igen], ["ejskickat", true]);
  // Utan backendens mening, eller utan svar alls: okänt, och posten läses om innan ett nytt försök.
  for (const f of [null, { status: 502, text: t("Anropet gick inte igenom (HTTP 502).") }, { status: 504, text: t("Anropet gick inte igenom (HTTP 504).") }, { status: 500, text: t("Internt fel.") }]) {
    const u = godkannFel("vantar", f);
    assert.deepEqual([u.lage, u.igen], ["okant", false]);
  }
  // Iris väg svarar sina stopp med 200: varje 5xx där är okänt.
  assert.equal(godkannFel("utkast", { status: 502, text: t("Något") }).lage, "okant");
  const las = godkannFel("utkast", { status: 403, text: t("Du har läsbehörighet.") });
  assert.deepEqual([las.lage, las.igen], ["ejskickat", true]);
});

// ---------------------------------------------------------------------------
// Räkningen (punkt 6 till 9)
// ---------------------------------------------------------------------------

test("avbockat räknas som klart i alla kundtjänstens köer, också mejl backenden själv bockat av", () => {
  // processor.py: ett mejl som redan besvarats från brevlådan läggs i Att hantera med hanterad=True.
  const larm = inkorgsrader("larm", [
    mejl("a", { subject: "Besvarat", status: "att_hantera", besvarat_i_brevladan: true, hanterad_at: "2026-12-01T10:05:00Z" }),
    mejl("b", { subject: "Studsat", status: "att_hantera" })
  ]);
  assert.equal(larm.length, 2, "raderna står kvar");
  assert.deepEqual(kolage("larm", larm), { antal: 1, tider: [Date.parse("2026-12-01T10:00:00Z")], fler: false });
  // Allt avbockat: kön väntar inte på någon (tomläget och totalen räknar noll).
  const klart = inkorgsrader("eskalerade", [mejl("a", { hanterad_at: "t" }), mejl("b", { hanterad_at: "t" })]);
  assert.equal(kolage("eskalerade", klart)?.antal, 0);
  assert.equal(total({ eskalerade: kolage("eskalerade", klart) }, ["eskalerade"]), 0);
  const vantar = inkorgsrader("vantar", [mejl("a", { status: "awaiting_approval", hanterad_at: "t" })]);
  assert.equal(kolage("vantar", vantar)?.antal, 0);
});

test("en halvt avbockad larmgrupp räknar bara de larm som väntar", () => {
  const [g] = inkorgsrader("larm", [
    mejl("a", { subject: "X", hanterad_at: "t", received_at: "2026-12-01T08:00:00Z" }),
    mejl("b", { subject: "X", received_at: "2026-12-01T09:00:00Z" }),
    mejl("c", { subject: "X", received_at: "2026-12-01T10:00:00Z" })
  ]);
  assert.equal(g.hanterad, false);
  assert.equal(kolage("larm", [g])?.antal, 2);
  assert.deepEqual(kolage("larm", [g])?.tider, [Date.parse("2026-12-01T09:00:00Z"), Date.parse("2026-12-01T10:00:00Z")]);
});

test("hinkarna och ringen räknar per mejl: hinkarnas summa är totalen minus köerna utan tid", () => {
  const nu = Date.parse("2026-12-02T12:00:00Z");
  const t = (timmar: number) => new Date(nu - timmar * 3_600_000).toISOString();
  const lage = {
    eskalerade: kolage("eskalerade", inkorgsrader("eskalerade", [mejl("e1", { received_at: t(2) }), mejl("e2", { received_at: t(50), hanterad_at: "t" })])),
    larm: kolage(
      "larm",
      inkorgsrader("larm", [
        mejl("l1", { subject: "Studsat", received_at: t(0.5) }),
        mejl("l2", { subject: "Studsat", received_at: t(30) }),
        mejl("l3", { subject: "Studsat", received_at: t(100) }),
        mejl("l4", { subject: "Annat", received_at: t(5) })
      ])
    ),
    leadsvar: kolage("leadsvar", inkorgsrader("leadsvar", [mejl("s1", { received_at: t(1.5) })])),
    utkast: kolage("utkast", utkastrader([{ id: "q1", created_at: t(80) }, { id: "q2", created_at: t(3) }])),
    samtal: kolage("samtal", [], 3),
    kvitton: kolage("kvitton", kvittorader([{ id: "k1", status: "ny", datum: "2026-11-30" }]))
  };
  const koer: Ko[] = ["eskalerade", "larm", "leadsvar", "utkast", "samtal", "kvitton"];
  const summa = total(lage, koer)!;
  assert.equal(summa, 1 + 4 + 1 + 2 + 3 + 1);
  const tider = koer.flatMap((k) => lage[k as keyof typeof lage]?.tider ?? []);
  const iHinkar = hinkar(tider, nu).reduce((s, h) => s + h.antal, 0);
  const utanTid = (lage.samtal?.antal ?? 0) + (lage.kvitton?.antal ?? 0);
  assert.equal(iHinkar, summa - utanTid);
  // Larmgruppen med tre larm står i tre hinkar, inte en.
  assert.equal(lage.larm?.tider.length, 4);
});

test("taket: ett svar som når sitt tak bär plustecknet, i kön och i totalen", () => {
  assert.equal(LASTAK.eskalerade, 50);
  assert.equal(LASTAK.leadsvar, 200);
  assert.equal(LASTAK.utkast, 200);
  assert.equal(nadde("vantar", 50), true);
  assert.equal(nadde("vantar", 49), false);
  assert.equal(nadde("leadsvar", 200), true);
  assert.equal(nadde("utkast", 199), false);
  assert.equal(nadde("samtal", 9999), false);
  assert.equal(nadde("kvitton", 9999), false);
  const fullt = kolage("eskalerade", inkorgsrader("eskalerade", Array.from({ length: 50 }, (_, i) => mejl(`m${i}`))), undefined, nadde("eskalerade", 50));
  assert.deepEqual([fullt?.antal, fullt?.fler], [50, true]);
  assert.equal(antalText(fullt!.antal, fullt!.fler), "50+");
  assert.equal(antalText(12, false), "12");
  assert.equal(antalText(1200, true, (n) => n.toLocaleString("sv-SE")), "1 200+");
  assert.equal(totalFler({ eskalerade: fullt, vantar: { antal: 2, tider: [] } }, ["eskalerade", "vantar"]), true);
  assert.equal(totalFler({ vantar: { antal: 2, tider: [] }, larm: null }, ["vantar", "larm"]), false);
});

test("en larmgrupp som föll halvvägs säger hur långt den kom, på båda språken", () => {
  const fel = { sv: "Inkorgen svarade inte.", en: "The inbox did not answer." };
  assert.equal(halvGrupp("hanterad", 2, 5, fel).sv, "2 av 5 larm bockades av, sedan föll det: Inkorgen svarade inte.");
  assert.equal(halvGrupp("hanterad", 2, 5, fel).en, "2 of 5 alerts were ticked off, then it failed: The inbox did not answer.");
  assert.equal(halvGrupp("ohanterad", 0, 3, fel).sv, "0 av 3 larm ångrades, sedan föll det: Inkorgen svarade inte.");
});
