/**
 * Kundtjänstens ärenden (steg 5.7). Kör: node --test lib/crm/arenden.test.ts
 *
 * Beteendet är dagens inkorg (components/snajp/Dashboard.tsx, SU-010 till SU-041),
 * prövat här i den beroendefria logiken som ArendenVy bygger på.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  FACK,
  STATUSAR,
  beslutsdetalj,
  byterKlass,
  fackNamn,
  fackval,
  beskedAttSpara,
  forslagAttTillampa,
  godkannKropp,
  handelse,
  handlingar,
  klassrad,
  inkorgsfraga,
  konfidensTon,
  lasesNu,
  omkorningsutfall,
  pollschema,
  sentimentTon,
  statusFor,
  summering,
  synkutfall,
  synligaRader,
  testmailutfall,
  urvalUrAdress,
  utkastrubrik,
  verktyg,
  vyer,
  SORTERA_BORT_TAK,
  grupperaLarm,
  gruppstorlek,
  larmgrupp,
  sorteraBortKropp,
  sorteraBortSyns,
  sorteraBortUtfall
} from "./arenden.ts";

test("statusarna står i dagens ordning med sina toner, och en okänd status är Ny", () => {
  assert.deepEqual(
    STATUSAR.map((s) => s.v),
    ["new", "processing", "awaiting_approval", "auto_sent", "sent", "escalated", "failed", "rejected", "taken_over", "att_hantera"]
  );
  assert.equal(statusFor("awaiting_approval").ton, "ockra");
  assert.equal(statusFor("sent").ton, "mossa");
  assert.equal(statusFor("auto_sent").ton, "mossa");
  assert.equal(statusFor("escalated").ton, "fara");
  assert.equal(statusFor("failed").ton, "fara");
  assert.equal(statusFor("taken_over").ton, "neutral");
  assert.equal(statusFor("att_hantera").ton, "ockra");
  assert.equal(statusFor("nagot_nytt").v, "new");
  assert.equal(statusFor("nagot_nytt").namn.sv, "Ny");
  // Klassningens statusar är kända: ett dolt mejl står som Dold, inte som Ny.
  assert.equal(statusFor("ej_relaterat").namn.sv, "Dold");
  assert.equal(statusFor("lead").namn.en, "Lead");
});

test("facken är backendens åtta, och ett eget fack står som det heter med versal", () => {
  assert.equal(FACK.length, 8);
  assert.equal(fackNamn("leverans").sv, "Leverans och frakt");
  assert.deepEqual(fackNamn("reservdelar_bil"), { sv: "Reservdelar bil", en: "Reservdelar bil" });
});

test("frågan till inkorgen följer vyn: testmail, dolda och filtren", () => {
  assert.equal(inkorgsfraga("arenden", {}), "/inbox?limit=50");
  assert.equal(inkorgsfraga("arenden", { q: "paket", status: "escalated", fack: "leverans" }), "/inbox?limit=50&q=paket&status=escalated&category=leverans");
  assert.equal(inkorgsfraga("testmail", { status: "sent" }), "/inbox?limit=50&status=sent&is_test=true");
  // Dolda har inget statusfilter (SU-006), men facket och sökningen gäller.
  assert.equal(inkorgsfraga("dolda", { q: "nyhetsbrev", status: "sent", fack: "ovrigt" }), "/inbox?limit=50&q=nyhetsbrev&category=ovrigt&klass=ej_relaterat");
  assert.equal(inkorgsfraga("arenden", { q: "  " }), "/inbox?limit=50");
});

test("vyerna: Testmail bara när backenden sagt att testmailen inte står bland Ärenden", () => {
  assert.deepEqual(vyer(null), ["arenden", "dolda"]);
  assert.deepEqual(vyer(true), ["arenden", "dolda"]);
  assert.deepEqual(vyer(false), ["arenden", "testmail", "dolda"]);
});

test("facken med antal: Alla först, bara fack som har ärenden, och det valda även när det är tomt", () => {
  const val = fackval({ leverans: 3, betalning: 1, eget_fack: 2 }, 9, "garanti");
  assert.deepEqual(
    val.map((f) => [f.v, f.antal]),
    [
      [null, 9],
      ["garanti", 0],
      ["leverans", 3],
      ["betalning", 1],
      ["eget_fack", 2]
    ]
  );
  assert.deepEqual(fackval({}, 0, null).map((f) => f.v), [null]);
});

const rad = (id: string, status: string, extra: Record<string, unknown> = {}) => ({ id, status, hanterad_at: null as string | null, classification: null as unknown, ...extra });

test("summeringen räknar väntande och eskalerade i den hämtade listan", () => {
  const rader = [rad("a1", "awaiting_approval"), rad("a2", "awaiting_approval"), rad("a3", "escalated"), rad("a4", "sent")];
  assert.deepEqual(summering(rader), { vantar: 2, eskalerade: 1 });
  assert.deepEqual(summering([]), { vantar: 0, eskalerade: 0 });
});

test("Bara ohanterade filtrerar bort avbockade på klienten", () => {
  const rader = [rad("a1", "sent", { hanterad_at: "2026-11-30T10:00:00Z" }), rad("a2", "escalated")];
  assert.deepEqual(synligaRader(rader, true).map((r) => r.id), ["a2"]);
  assert.equal(synligaRader(rader, false).length, 2);
});

test("agenten läser bara inom pollningsfönstret efter testmail eller synk, aldrig av sig självt", () => {
  // I fönstret: ett nytt mejl utan klassning läses.
  assert.equal(lasesNu(rad("a1", "new"), true), true);
  assert.equal(lasesNu(rad("a1", "processing"), true), true);
  assert.equal(lasesNu(rad("a1", "processing", { classification: { category: "ovrigt" } }), true), false);
  assert.equal(lasesNu(rad("a1", "escalated"), true), false);
  // Utanför fönstret är ett nytt mejl Ny: avtalsgrinden eller budgeten har stoppat det, och inget kör det igen (SU-168).
  assert.equal(lasesNu(rad("a1", "new"), false), false);
  assert.equal(lasesNu(rad("a1", "processing"), false), false);
});

test("pollningen är åtta varv med växande mellanrum", () => {
  assert.deepEqual(pollschema(), [1500, 2500, 3500, 4500, 5500, 6500, 7500, 8500]);
});

test("provsorteringen: bara mejl som byter klass och som pipelinen släppt tillämpas", () => {
  const forslag = [
    { email_id: "a1", nuvarande: null, klass: "support", kalla: "standard", jev: null },
    { email_id: "a2", nuvarande: "support", klass: "ej_relaterat", kalla: "regel", jev: null },
    { email_id: "a3", nuvarande: "support", klass: "lead", kalla: "jev", jev: { klass: "lead", konfidens: 0.93 } },
    { email_id: "a4", nuvarande: null, klass: "lead", kalla: "regel", jev: null }
  ];
  // Ett oklassat mejl går redan supportvägen: support är inget byte för det.
  assert.equal(byterKlass(forslag[0]), false);
  assert.equal(byterKlass(forslag[3]), true);
  const rader = [rad("a1", "sent"), rad("a2", "sent"), rad("a3", "processing"), rad("a4", "escalated")];
  assert.deepEqual(forslagAttTillampa(forslag, rader).map((f) => f.email_id), ["a2", "a4"]);
});

test("verktygen i sandlådan: Hämta testmail, Uppdatera hämtar, ingen synk", () => {
  const v = verktyg({ vy: "arenden", inkorgKopplad: false, visarTest: true, demo: false, antal: 4 });
  assert.equal(v.hamtaTestmail, true);
  assert.equal(v.uppdateraHamtar, true);
  assert.equal(v.synka, false);
  assert.equal(v.koppla, true);
  assert.equal(v.provsortera, true);
  assert.equal(v.regler, true);
});

test("verktygen med en kopplad inkorg: Synka, Uppdatera läser bara om, inga testmail", () => {
  const v = verktyg({ vy: "arenden", inkorgKopplad: true, visarTest: false, demo: false, antal: 4 });
  assert.equal(v.hamtaTestmail, false);
  assert.equal(v.uppdateraHamtar, false);
  assert.equal(v.synka, true);
  assert.equal(v.koppla, false);
});

test("en riktig kund utan inkorg ser inga testmail bland Ärenden, men i fliken Testmail", () => {
  const arenden = verktyg({ vy: "arenden", inkorgKopplad: false, visarTest: false, demo: false, antal: 0 });
  assert.equal(arenden.hamtaTestmail, false);
  assert.equal(arenden.uppdateraHamtar, false);
  const testmail = verktyg({ vy: "testmail", inkorgKopplad: false, visarTest: false, demo: false, antal: 0 });
  assert.equal(testmail.hamtaTestmail, true);
  assert.equal(testmail.uppdateraHamtar, true);
  // Utan rader finns inget att provsortera.
  assert.equal(testmail.provsortera, false);
});

test("medan vi inte vet om en inkorg är kopplad lovas varken testmail, synk eller koppling", () => {
  const v = verktyg({ vy: "arenden", inkorgKopplad: null, visarTest: true, demo: false, antal: 3 });
  assert.equal(v.hamtaTestmail, false);
  assert.equal(v.synka, false);
  assert.equal(v.koppla, false);
  assert.equal(v.uppdateraHamtar, false);
});

test("Dolda är en läsvy och demon döljer synk, koppla, regler och provsortering", () => {
  const dolda = verktyg({ vy: "dolda", inkorgKopplad: false, visarTest: true, demo: false, antal: 3 });
  assert.equal(dolda.hamtaTestmail, false);
  assert.equal(dolda.provsortera, false);
  assert.equal(dolda.regler, false);
  assert.equal(dolda.uppdateraHamtar, false);
  const demo = verktyg({ vy: "arenden", inkorgKopplad: false, visarTest: true, demo: true, antal: 3 });
  assert.equal(demo.synka, false);
  assert.equal(demo.koppla, false);
  assert.equal(demo.regler, false);
  assert.equal(demo.provsortera, false);
  assert.equal(demo.hamtaTestmail, true);
});

test("ärendets handlingar följer mejlet, aldrig vald vy", () => {
  const pending = { status: "awaiting_approval", is_test: false, klass: "support", draft: { status: "pending" } };
  assert.deepEqual(handlingar(pending), { granska: true, taOver: true, hanterad: true, befordra: false, tillbaka: false, dolj: true, forsokIgen: false });
  const test = { status: "sent", is_test: true, klass: "support", draft: { status: "approved" } };
  assert.deepEqual(handlingar(test), { granska: false, taOver: false, hanterad: true, befordra: true, tillbaka: false, dolj: true, forsokIgen: false });
  const dold = { status: "ej_relaterat", is_test: false, klass: "ej_relaterat", draft: null };
  assert.deepEqual(handlingar(dold), { granska: false, taOver: false, hanterad: true, befordra: false, tillbaka: true, dolj: false, forsokIgen: false });
  // Klassen räcker: ett dolt mejl är dolt även om statusen är en annan.
  assert.equal(handlingar({ status: "rejected", klass: "ej_relaterat", draft: null }).tillbaka, true);
  // Ett ärende med väntande utkast får aldrig Flytta till kundtjänst, vilken vy som än är vald.
  assert.equal(handlingar(pending).tillbaka, false);
  // Ett mejl i pipelinen kan inte döljas (pipelinen skriver strax över klassen), och ett fel kan köras om.
  assert.equal(handlingar({ status: "processing", klass: null, draft: null }).dolj, false);
  assert.equal(handlingar({ status: "new", klass: null, draft: null }).dolj, false);
  assert.equal(handlingar({ status: "failed", klass: null, draft: null }).forsokIgen, true);
  assert.equal(handlingar({ status: "failed", klass: null, draft: null }).dolj, true);
  assert.equal(handlingar({ status: "lead", klass: "lead", draft: null }).dolj, false);
});

test("godkännandet skickar bara en redigerad text, och jämför trimmat mot trimmat", () => {
  assert.deepEqual(godkannKropp("Hej!\n\nTack.", "Hej!\n\nTack.\n"), {});
  assert.deepEqual(godkannKropp("Hej!", "  Hej!  "), {});
  assert.deepEqual(godkannKropp("Hej igen!", "Hej!"), { edited_content: "Hej igen!" });
  assert.deepEqual(godkannKropp("  Hej igen!\n", "Hej!"), { edited_content: "Hej igen!" });
});

test("omkörningens utfall (processa-om) i egna ord, och om mejlet lämnar Ärenden", () => {
  assert.deepEqual(omkorningsutfall({ action: "draft_created" }).ton, "ok");
  assert.equal(omkorningsutfall({ action: "draft_created" }).lamnar, false);
  assert.equal(omkorningsutfall({ action: "auto_sent" }).ton, "ok");
  assert.equal(omkorningsutfall({ action: "escalated" }).ton, "varning");
  assert.equal(omkorningsutfall({ action: "failed", error: "Kvoten är slut." }).ton, "fel");
  assert.equal(omkorningsutfall({ action: "vantar_avtal" }).ton, "varning");
  assert.equal(omkorningsutfall({ action: "budget" }).ton, "varning");
  assert.equal(omkorningsutfall({ action: "ej_relaterat" }).lamnar, true);
  assert.equal(omkorningsutfall({ action: "lead" }).lamnar, true);
  assert.equal(omkorningsutfall({ action: "att_hantera" }).lamnar, true);
  // Texten är alltid vår egen, på båda språken: backendens fel är bara svenska.
  const fel = omkorningsutfall({ action: "failed", error: "Kvoten är slut." });
  assert.doesNotMatch(fel.text.en, /Kvoten/);
  assert.equal(omkorningsutfall(null).ton, "ok");
});

test("bara utfall sparas till en omladdning, aldrig ett besked om något som pågår", () => {
  assert.equal(beskedAttSpara({ text: { sv: "Hämtar testmail …", en: "Fetching test email …" }, ton: "ok", pagar: true }), null);
  const utfall = { text: { sv: "8 nya mail.", en: "8 new emails." }, ton: "ok" as const };
  assert.deepEqual(beskedAttSpara(utfall), utfall);
  assert.equal(beskedAttSpara(null), null);
});

test("adressen bär vyn, statusen och facket", () => {
  const q = (s: string) => new URLSearchParams(s);
  assert.deepEqual(urvalUrAdress(q("")), { vy: "arenden", status: "alla", fack: null });
  assert.deepEqual(urvalUrAdress(q("vy=testmail&status=sent&fack=leverans")), { vy: "testmail", status: "sent", fack: "leverans" });
  // Okänd status och okänd vy faller tillbaka; Dolda har inget statusfilter.
  assert.deepEqual(urvalUrAdress(q("vy=okand&status=pa_hittat")), { vy: "arenden", status: "alla", fack: null });
  assert.deepEqual(urvalUrAdress(q("vy=dolda&status=sent")), { vy: "dolda", status: "alla", fack: null });
  assert.deepEqual(urvalUrAdress(null), { vy: "arenden", status: "alla", fack: null });
});

test("utkastets rubrik följer dess status", () => {
  assert.equal(utkastrubrik("pending").sv, "Utkast som väntar på godkännande");
  assert.equal(utkastrubrik("auto_sent").sv, "Autosvar, skickat");
  assert.equal(utkastrubrik("approved").sv, "Skickat svar");
  assert.equal(utkastrubrik("rejected").sv, "Avvisat utkast");
});

test("konfidensens och sentimentets toner", () => {
  assert.equal(konfidensTon(0.82), "mossa");
  assert.equal(konfidensTon(0.75), "mossa");
  assert.equal(konfidensTon(0.6), "ockra");
  assert.equal(konfidensTon(0.49), "fara");
  assert.equal(sentimentTon(0.2), "fara");
  assert.equal(sentimentTon(0.7), "mossa");
  assert.equal(sentimentTon(0.45), "ockra");
});

test("beslutsloggen: kända händelser på två språk, okända med sitt rånamn, detaljerna efter", () => {
  assert.equal(handelse("approved_and_sent").sv, "Godkänt och skickat");
  assert.equal(handelse("befordrad").en, "Moved to cases");
  assert.deepEqual(handelse("omklassning"), { sv: "omklassning", en: "omklassning" });
  // Omkörningen har en knapp nu (SU-043), och händelsen ett namn.
  assert.equal(handelse("reprocessed").en, "Run again by hand");
  assert.deepEqual(beslutsdetalj({ reasoning: "Leveransfråga.", note: "SMTP", annat: 3, reason: "" }), ["Leveransfråga.", "SMTP"]);
  assert.deepEqual(beslutsdetalj(null), []);
});

test("synkens besked: antal, inget nytt, ingen inkorg och fel", () => {
  assert.deepEqual(synkutfall({ fetched: 3, connected: true, processing: true, error: null }), {
    text: { sv: "3 nya mail hämtade. Agenten sorterar och skriver utkast nu.", en: "3 new emails fetched. The agent is sorting them and writing drafts now." },
    fel: false,
    kopplad: true,
    bearbetar: true
  });
  assert.equal(synkutfall({ fetched: 1, connected: true }).text.sv, "1 nytt mail hämtat. Agenten sorterar och skriver utkast nu.");
  assert.equal(synkutfall({ fetched: 0, connected: true }).text.sv, "Synk klar: inga nya olästa mail i inkorgen.");
  // Ingen inkorg: vår egen text på båda språken, inte backendens svenska.
  const ingen = synkutfall({ fetched: 0, connected: false, error: "Ingen inkorg är kopplad ännu. Koppla er Gmail under Inställningar → Inkorgar." });
  assert.equal(ingen.kopplad, false);
  assert.equal(ingen.fel, false);
  assert.match(ingen.text.sv, /^Ingen inkorg är kopplad ännu\./);
  assert.match(ingen.text.en, /^No mailbox is connected yet\./);
  const fel = synkutfall({ fetched: 0, connected: true, error: "Inloggningen nekades." });
  assert.equal(fel.fel, true);
  assert.equal(fel.text.sv, "Inloggningen nekades.");
});

test("testmailens besked: antal, eller att kunskapsbasen är tom", () => {
  assert.deepEqual(testmailutfall({ ingested: 8, kb_tom: false, processing: true }), {
    text: { sv: "8 nya mail i inkorgen. Agenten sorterar och skriver utkast nu.", en: "8 new emails in the inbox. The agent is sorting them and writing drafts now." },
    varning: false,
    bearbetar: true
  });
  const tom = testmailutfall({ ingested: 8, kb_tom: true, processing: true });
  assert.equal(tom.varning, true);
  assert.match(tom.text.sv, /Kunskapsbasen är tom/);
});

// ---------------------------------------------------------------------------
// Kölägena (SU-032 och SU-042): Sortera bort utskick och grupperade larm
// ---------------------------------------------------------------------------

test("Sortera bort utskick syns bara bland Ärenden med statusen Eskalerat, med rader, och aldrig i demon", () => {
  assert.equal(sorteraBortSyns({ vy: "arenden", status: "escalated", demo: false, antal: 3 }), true);
  assert.equal(sorteraBortSyns({ vy: "arenden", status: "escalated", demo: false, antal: 0 }), false);
  assert.equal(sorteraBortSyns({ vy: "arenden", status: "alla", demo: false, antal: 3 }), false);
  assert.equal(sorteraBortSyns({ vy: "arenden", status: "att_hantera", demo: false, antal: 3 }), false);
  assert.equal(sorteraBortSyns({ vy: "arenden", status: "escalated", demo: true, antal: 3 }), false);
  // Testmail och Dolda: bulkläget går över alla eskalerade mejl, inte bara de som står i fliken.
  assert.equal(sorteraBortSyns({ vy: "testmail", status: "escalated", demo: false, antal: 3 }), false);
  assert.equal(sorteraBortSyns({ vy: "dolda", status: "escalated", demo: false, antal: 3 }), false);
});

test("Sortera bort utskick syns inte med fack, sökning eller Bara ohanterade: den går över alla eskalerade", () => {
  const bas = { vy: "arenden" as const, status: "escalated", demo: false, antal: 3 };
  assert.equal(sorteraBortSyns({ ...bas, fack: null, sok: "", baraOhanterade: false }), true);
  assert.equal(sorteraBortSyns({ ...bas, fack: "leverans" }), false);
  assert.equal(sorteraBortSyns({ ...bas, sok: "faktura" }), false);
  assert.equal(sorteraBortSyns({ ...bas, sok: "   " }), true, "en sökning av blanksteg är ingen sökning");
  assert.equal(sorteraBortSyns({ ...bas, baraOhanterade: true }), false);
});

test("nåddes taket kan fler eskalerade finnas kvar, och utfallet säger det", () => {
  const f = (klass: string) => ({ email_id: "x", nuvarande: "support", klass, kalla: "regel", jev: null, hoppad: false });
  const fullt = [...Array.from({ length: 150 }, () => f("ej_relaterat")), ...Array.from({ length: SORTERA_BORT_TAK - 150 }, () => f("support"))];
  const u = sorteraBortUtfall(fullt);
  assert.equal(u.taket, true);
  assert.deepEqual(u.text, {
    sv: "150 mejl flyttade till Dolda. Fler eskalerade kan finnas kvar. Kör igen.",
    en: "150 emails moved to Hidden. More escalated emails may remain. Run it again."
  });
  assert.equal(sorteraBortUtfall(fullt.slice(1)).taket, false);
});

test("kroppen är bulkläget: statusen och tillämpa, inga id:n (SorteraRequest)", () => {
  assert.deepEqual(sorteraBortKropp(), { status: "escalated", tillampa: true });
  assert.equal(SORTERA_BORT_TAK, 200);
});

test("utfallet räknar det som flyttades, inte det som hoppades över eller stod kvar som support", () => {
  const f = (klass: string, hoppad = false) => ({ email_id: "x", nuvarande: "support", klass, kalla: "regel", jev: null, hoppad });
  assert.deepEqual(sorteraBortUtfall([f("ej_relaterat"), f("ej_relaterat"), f("support"), f("ej_relaterat", true)]), {
    text: { sv: "2 mejl flyttade till Dolda.", en: "2 emails moved to Hidden." },
    flyttade: 2,
    taket: false
  });
  assert.deepEqual(sorteraBortUtfall([f("ej_relaterat")]), { text: { sv: "1 mejl flyttat till Dolda.", en: "1 email moved to Hidden." }, flyttade: 1, taket: false });
  assert.deepEqual(sorteraBortUtfall([f("support"), f("lead", true)]), {
    text: { sv: "Inget mejl flyttades. De eskalerade ser ut som riktiga ärenden.", en: "No email was moved. The escalated ones look like real cases." },
    flyttade: 0,
    taket: false
  });
  // En regel kan säga lead: det mejlet går till leadsinkorgen, inte till Dolda, och sägs för sig.
  assert.deepEqual(sorteraBortUtfall([f("ej_relaterat"), f("lead")]), {
    text: { sv: "1 mejl flyttat till Dolda, och 1 till leadsinkorgen.", en: "1 email moved to Hidden, and 1 to the leads inbox." },
    flyttade: 2,
    taket: false
  });
  assert.deepEqual(sorteraBortUtfall([f("lead"), f("lead")]).text, { sv: "2 mejl flyttade till leadsinkorgen.", en: "2 emails moved to the leads inbox." });
});

test("larm med samma ämne blir en rad: den senaste, med antalet i gruppen", () => {
  const larm = (id: string, subject: string | null, minuter: number, hanterad = false) => ({
    id,
    subject,
    received_at: new Date(Date.UTC(2026, 11, 1, 12, 0) - minuter * 60_000).toISOString(),
    hanterad_at: hanterad ? "2026-12-01T12:00:00Z" : null
  });
  const alla = [larm("l1", "[PRIORITERAT] Ett ärende väntar", 5), larm("l2", "[PRIORITERAT] Synken föll", 8), larm("l3", "[PRIORITERAT] Ett ärende väntar", 20), larm("l4", null, 30), larm("l5", "[PRIORITERAT] Ett ärende väntar", 40), larm("l6", null, 50)];
  const g = grupperaLarm(alla, alla);
  assert.deepEqual(
    g.map((x) => [x.rad.id, x.antal]),
    [
      ["l1", 3],
      ["l2", 1],
      ["l4", 2]
    ]
  );
  // Ordningen i listan avgör inte: den senaste i gruppen är raden.
  const omvand = [...alla].reverse();
  assert.deepEqual(
    grupperaLarm(omvand, omvand).map((x) => [x.rad.id, x.antal]),
    [
      ["l1", 3],
      ["l2", 1],
      ["l4", 2]
    ]
  );
  // Bara ohanterade: raden är den senaste som syns, antalet räknar hela gruppen (som dagens Att göra).
  const synliga = alla.filter((r) => r.id !== "l1");
  assert.deepEqual(
    grupperaLarm(synliga, alla).map((x) => [x.rad.id, x.antal]),
    [
      ["l2", 1],
      ["l3", 3],
      ["l4", 2]
    ]
  );
});

test("gruppens storlek för ett öppnat larm, också när det öppnas med adressen", () => {
  const alla = [
    { id: "l1", subject: "[PRIORITERAT] A" },
    { id: "l2", subject: "[PRIORITERAT] A" },
    { id: "l3", subject: "[PRIORITERAT] B" }
  ];
  assert.equal(gruppstorlek("l2", alla), 2);
  assert.equal(gruppstorlek("l3", alla), 1);
  assert.equal(gruppstorlek("okand", alla), 1);
});

test("gruppen för ett öppnat larm: storleken, det senaste, om det öppna är det, och gruppens rad", () => {
  const alla = [
    { id: "l1", subject: "[PRIORITERAT] A", received_at: "2026-12-01T12:00:00Z" },
    { id: "l2", subject: "[PRIORITERAT] A", received_at: "2026-12-01T11:00:00Z" },
    { id: "l3", subject: "[PRIORITERAT] A", received_at: "2026-12-01T10:00:00Z" },
    { id: "l4", subject: "[PRIORITERAT] B", received_at: "2026-12-01T09:00:00Z" }
  ];
  // Det mellersta larmet öppnat (?arende=l2): ett av tre, inte det senaste, och gruppens rad är l1.
  assert.deepEqual(larmgrupp("l2", alla, alla), { antal: 3, senaste: "l1", arSenaste: false, rad: "l1" });
  assert.deepEqual(larmgrupp("l1", alla, alla), { antal: 3, senaste: "l1", arSenaste: true, rad: "l1" });
  assert.deepEqual(larmgrupp("l4", alla, alla), { antal: 1, senaste: "l4", arSenaste: true, rad: "l4" });
  // Bara ohanterade döljer l1: raden är den senaste som syns, det senaste är fortfarande l1.
  assert.deepEqual(larmgrupp("l3", alla.slice(1), alla), { antal: 3, senaste: "l1", arSenaste: false, rad: "l2" });
  // Ett larm som inte står i listan är sin egen grupp, utan rad.
  assert.deepEqual(larmgrupp("okand", alla, alla), { antal: 1, senaste: "okand", arSenaste: true, rad: null });
});

test("kontomejlet visar skälet på raden och i beslutsloggen (planen 2026-12-04, del C)", () => {
  assert.deepEqual(klassrad({ klass: "kontomejl", klass_kalla: "regel" }), {
    klass: { sv: "Rör ert konto hos en leverantör", en: "About your account with a supplier" },
    kalla: { sv: "regel", en: "rule" }
  });
  assert.equal(handelse("kontomejl").sv, "Rör ert konto hos en leverantör: till Att hantera med hög prioritet, inget utkast");
  assert.equal(statusFor("att_hantera").namn.sv, "Att hantera");
});
