/**
 * Kontot i inställningarna (steg 5.5): Team, Plan och fakturering, Tillägg och
 * Notiser. Kör: node --test lib/crm/konto.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  NOTIS_STANDARD,
  ROLLER,
  STANDARDINSYN,
  insynstext,
  kanAndras,
  provaInsyn,
  arEpostfel,
  crmbesked,
  hamtaNotisval,
  kontobesked,
  normaliseraEpost,
  notisratt,
  notiserAndrade,
  planlage,
  produktnamn,
  provaInbjudan,
  rollAv,
  teamlage,
  teamrakning,
  teamratt,
  tillaggsrader,
  vaxlaEpost,
  vaxlaHandelse
} from "./konto.ts";

const vanlig = { lasare: false, besok: false, demovy: false, publikDemo: false };

// ---- Team ------------------------------------------------------------------

test("inbjudan: samma regler som servern, med felet vid rätt fält", () => {
  assert.deepEqual(provaInbjudan("kim@exempelbolaget.test", "saljare"), {});
  assert.equal(provaInbjudan("", "saljare").epost?.sv, "Skriv personens e-postadress.");
  assert.equal(provaInbjudan("   ", "saljare").epost?.sv, "Skriv personens e-postadress.");
  // Servern kräver bara ett @ (lib/actions/team.ts); vyn kräver inte mer än servern.
  assert.equal(provaInbjudan("kim.exempelbolaget.test", "saljare").epost?.sv, "Skriv en giltig e-postadress.");
  // Ingen bjuds in som ägare (migration 196), och det äldre medlemsvärdet bjuds inte in längre.
  assert.equal(provaInbjudan("kim@exempelbolaget.test", "owner").roll?.sv, "Okänd roll.");
  assert.equal(provaInbjudan("kim@exempelbolaget.test", "member").roll?.sv, "Okänd roll.");
  for (const roll of ROLLER) assert.deepEqual(provaInbjudan("a@b.test", roll), {}, roll);
  for (const fel of [provaInbjudan("", "x"), provaInbjudan("x", "saljare")]) {
    for (const t of Object.values(fel)) assert.ok(t.en && t.en !== t.sv, "varje fel har sitt engelska par");
  }
});

test("adressen skickas som servern sparar den", () => {
  assert.equal(normaliseraEpost("  Kim@Exempelbolaget.TEST "), "kim@exempelbolaget.test");
});

test("rollerna: säljare först (standard), medlem är admin och en saknad roll eller ett okänt värde läsare (rolltabellen)", () => {
  assert.deepEqual([...ROLLER], ["saljare", "admin", "viewer"]);
  assert.equal(rollAv("owner"), "owner");
  assert.equal(rollAv("viewer"), "viewer");
  assert.equal(rollAv("saljare"), "saljare");
  assert.equal(rollAv("admin"), "admin");
  assert.equal(rollAv("member"), "admin");
  // En saknad roll är läsare, som i rolltabellen och backenden (andra granskningen av P11).
  assert.equal(rollAv(null), "viewer");
  assert.equal(rollAv(undefined), "viewer");
  assert.equal(rollAv(""), "viewer");
  assert.equal(rollAv("något annat"), "viewer");
});

test("insynen: valda produkter kräver minst en, och raden säger vad som gäller", () => {
  assert.equal(provaInsyn(STANDARDINSYN), null);
  assert.equal(provaInsyn({ ...STANDARDINSYN, produkter: ["p1"] }), null);
  const fel = provaInsyn({ ...STANDARDINSYN, produkter: [] });
  assert.ok(fel && fel.sv && fel.en && fel.en !== fel.sv);
  const produkter = [
    { id: "p1", namn: "Växeln" },
    { id: "p2", namn: "Kassan" },
    { id: "p3", namn: "Appen" }
  ];
  assert.deepEqual(insynstext("admin", null, produkter), { sv: "Allt", en: "Everything" });
  // Utan rad: ingen insyn, aldrig alla produkter (granskningen S1).
  assert.deepEqual(insynstext("saljare", null, produkter), { sv: "Ingen insyn ännu", en: "No access yet" });
  assert.deepEqual(insynstext("viewer", { produkter: [], tilldelade: false, korIris: false }, produkter), { sv: "Ingen insyn ännu", en: "No access yet" });
  assert.deepEqual(insynstext("saljare", { produkter: null, tilldelade: false, korIris: false }, produkter), { sv: "Alla produkter", en: "All products" });
  assert.deepEqual(insynstext("saljare", { produkter: ["p1"], tilldelade: true, korIris: true }, produkter), {
    sv: "Växeln, bara tilldelade, kör Iris",
    en: "Växeln, assigned only, runs Iris"
  });
  // Läsaren kör aldrig Iris, vad raden än säger.
  assert.deepEqual(insynstext("viewer", { produkter: ["p1", "p2", "p3"], tilldelade: false, korIris: true }, produkter), {
    sv: "3 produkter",
    en: "3 products"
  });
  // En produkt som inte längre finns räknas, men namnges inte.
  assert.deepEqual(insynstext("saljare", { produkter: ["borta"], tilldelade: false, korIris: false }, produkter), {
    sv: "1 produkt",
    en: "1 product"
  });
});

test("vilka rader som går att ändra", () => {
  assert.equal(kanAndras({ id: "m", label: "Kim", role: "owner", status: "member" }), false);
  assert.equal(kanAndras({ id: "m", label: "Kim", role: "admin", status: "member", sjalv: true }), false);
  assert.equal(kanAndras({ id: "m", label: "Robin", role: "member", status: "member" }), true);
  assert.equal(kanAndras({ id: "m", label: "Sam", role: "viewer", status: "member" }), true);
  // En inbjudans roll byts inte (ta bort och bjud in igen), men en säljares och läsares insyn gör det.
  assert.equal(kanAndras({ id: "i", label: "ny@exempelbolaget.test", role: "saljare", status: "invited" }), true);
  assert.equal(kanAndras({ id: "i", label: "ny@exempelbolaget.test", role: "admin", status: "invited" }), false);
});

test("räkningen skiljer medlemmar och väntande inbjudningar", () => {
  const lista = [
    { id: "m-1", label: "Kim Exempel", role: "owner", status: "member" as const },
    { id: "m-2", label: "Namnlös medlem", role: "member", status: "member" as const },
    { id: "i-1", label: "ny@exempelbolaget.test", role: "viewer", status: "invited" as const }
  ];
  assert.deepEqual(teamrakning(lista), { medlemmar: 2, inbjudna: 1 });
  assert.deepEqual(teamrakning([]), { medlemmar: 0, inbjudna: 0 });
});

test("läget: en utgången inbjudan och en utan länkens token skickas igen (andra granskningen)", () => {
  const rad = (status: "member" | "invited", inbjudan: "utgangen" | "utan_token" | null = null) => ({ id: "x", label: "x", role: "viewer", status, inbjudan });
  assert.deepEqual(teamlage(rad("member")), { text: { sv: "Aktiv", en: "Active" }, ton: "mossa", skickaIgen: false });
  assert.deepEqual(teamlage(rad("invited")), { text: { sv: "Inbjuden, väntar", en: "Invited, waiting" }, ton: "ockra", skickaIgen: false });
  assert.deepEqual(teamlage(rad("invited", "utgangen")), { text: { sv: "Utgången, bjud in igen", en: "Expired, invite again" }, ton: "fara", skickaIgen: true });
  assert.deepEqual(teamlage(rad("invited", "utan_token")), { text: { sv: "Behöver skickas igen", en: "Needs to be sent again" }, ton: "fara", skickaIgen: true });
  assert.equal(teamlage(rad("member", "utgangen")).skickaIgen, false, "en medlem skickas aldrig igen");
  assert.deepEqual(kontobesked("Inbjudan finns inte."), { sv: "Inbjudan finns inte.", en: "The invite does not exist." });
});

test("vem som får göra vad i Team", () => {
  assert.deepEqual(teamratt(vanlig), { far: true, skal: null, lasa: true });
  // Läsrollen ser listan men bjuder inte in (servern säger nej: en läsare är aldrig ägare).
  assert.deepEqual(teamratt({ ...vanlig, lasare: true }), { far: false, skal: "lasare", lasa: true });
  // Kundbesöket: servern läser och skriver adminens EGET team (aktivVy), så inget hämtas och inget skrivs.
  assert.deepEqual(teamratt({ ...vanlig, besok: true }), { far: false, skal: "besok", lasa: false });
  assert.deepEqual(teamratt({ ...vanlig, demovy: true }), { far: false, skal: "besok", lasa: false });
  // Kundbesöket går före läsrollen: där läses inget alls.
  assert.deepEqual(teamratt({ ...vanlig, besok: true, lasare: true }), { far: false, skal: "besok", lasa: false });
  // Den publika demon visar exempeldatan men lovar ingen ändring.
  assert.deepEqual(teamratt({ ...vanlig, publikDemo: true }), { far: false, skal: "demo", lasa: true });
  // Ägare och admin hanterar teamet; en säljare ser listan men ändrar inget (planen P11).
  assert.deepEqual(teamratt({ ...vanlig, hanterarTeam: true }), { far: true, skal: null, lasa: true });
  assert.deepEqual(teamratt({ ...vanlig, hanterarTeam: false }), { far: false, skal: "roll", lasa: true });
});

test("serverns meningar får sitt engelska par, och inget tankstreck når vyn", () => {
  const lyckad = kontobesked("ny@exempelbolaget.test läggs till i arbetsytan nästa gång de loggar in. Skicka länken till dem — vi mejlar inte inbjudan automatiskt än.");
  assert.ok(lyckad.sv.startsWith("Inbjudan till ny@exempelbolaget.test är skapad."));
  assert.ok(!lyckad.sv.includes("—"), "tankstrecket ur serverns mening står inte i vyn");
  assert.ok(lyckad.en.startsWith("The invite to ny@exempelbolaget.test is created."));
  // Triggern on_auth_user_created körs bara när ett konto SKAPAS (db/migrations/006): kvittot
  // säger det, säger att ett befintligt konto inte läggs till, och lovar ingen länk som inte finns.
  assert.match(lyckad.sv, /skapar sitt konto/);
  assert.match(lyckad.sv, /redan har ett Snajp-konto/);
  assert.match(lyckad.sv, /kontakt@snajp\.se/);
  assert.match(lyckad.en, /create their account/);
  assert.match(lyckad.en, /already have a Snajp account/);
  assert.match(lyckad.en, /kontakt@snajp\.se/);
  for (const t of [lyckad.sv, lyckad.en]) {
    assert.ok(!/länk|link/i.test(t), "ingen länk finns att skicka");
    assert.ok(!/loggar in|sign in/i.test(t), "inloggningen lägger inte till ett befintligt konto");
  }
  assert.equal(kontobesked("ny@exempelbolaget.test har redan en inbjudan som väntar.").en, "ny@exempelbolaget.test already has an invite waiting.");
  // Inbjudan mejlas sedan P11, och kvittot säger om mejlet gick.
  const mejlad = kontobesked("ny@exempelbolaget.test är inbjuden och har fått ett mejl med länken.");
  assert.match(mejlad.sv, /skapar sitt konto/);
  assert.match(mejlad.en, /^ny@exempelbolaget\.test is invited and has been emailed the link\./);
  // Inbjudan löses bara in med länkens token (granskningen S3): kvittot lovar inte att adressen räcker.
  assert.match(mejlad.sv, /genom länken i mejlet/);
  assert.match(mejlad.en, /through the link in the email/);
  assert.ok(!/med adressen|with the address/.test(mejlad.sv + mejlad.en), "adressen ensam löser inte in inbjudan");
  const omejlad = kontobesked("ny@exempelbolaget.test är inbjuden, men mejlet gick inte iväg. Ta bort inbjudan och bjud in igen.");
  assert.match(omejlad.sv, /mejlet gick inte iväg/);
  assert.match(omejlad.en, /the email was not sent/);
  for (const sv of [
    "Skriv en giltig e-postadress.",
    "Okänd roll.",
    "Du måste vara inloggad.",
    "Går inte att bjuda in i demo- eller kundvy.",
    "Går inte att ändra i demo- eller kundvy.",
    "Bara arbetsytans ägare kan bjuda in nya medlemmar.",
    "Bara arbetsytans ägare kan ta bort inbjudningar.",
    "Bara arbetsytans ägare och admin kan bjuda in nya medlemmar.",
    "Bara arbetsytans ägare och admin kan ta bort inbjudningar.",
    "Bara arbetsytans ägare och admin kan ändra roller och insyn.",
    "Ägarens roll går inte att byta.",
    "Du kan inte byta din egen roll.",
    "Medlemmen finns inte i arbetsytan.",
    "Välj minst en produkt, eller alla produkter.",
    "Ägare och admin ser alltid allt.",
    "Rollen och insynen är sparade.",
    "En inbjudans roll går inte att byta. Ta bort inbjudan och bjud in igen.",
    "Inbjudan borttagen.",
    "Kunde inte hämta teamet.",
    "Kunde inte spara."
  ]) {
    const t = kontobesked(sv);
    assert.equal(t.sv, sv);
    assert.ok(t.en && t.en !== sv, sv);
  }
  // En okänd mening (databasens) visas som den står, på båda språken.
  assert.deepEqual(kontobesked("connection refused"), { sv: "connection refused", en: "connection refused" });
});

test("felen som hör till adressfältet", () => {
  assert.equal(arEpostfel("Skriv en giltig e-postadress."), true);
  assert.equal(arEpostfel("ny@exempelbolaget.test har redan en inbjudan som väntar."), true);
  assert.equal(arEpostfel("Bara arbetsytans ägare kan bjuda in nya medlemmar."), false);
});

// ---- Plan ------------------------------------------------------------------

test("paketet ur produkterna, som dagens sida: bara de tre paketen, annars manuellt", () => {
  assert.deepEqual(planlage(["leads"]), { slag: "paket", id: "leads" });
  assert.deepEqual(planlage(["support"]), { slag: "paket", id: "support" });
  assert.deepEqual(planlage(["support", "leads"]), { slag: "paket", id: "duo" });
  assert.deepEqual(planlage(["leads", "support"]), { slag: "paket", id: "duo" });
  assert.deepEqual(planlage(["support", "bookkeeping"]), { slag: "manuell" });
  assert.deepEqual(planlage([]), { slag: "ingen" });
});

// ---- Tillägg ---------------------------------------------------------------

const KATALOG = [{ key: "inbox" }, { key: "vision" }, { key: "leadlists" }, { key: "crm", dold: true }];
const lagen = (rader: { spec: { key: string }; lage: string }[]) => Object.fromEntries(rader.map((r) => [r.spec.key, r.lage]));

test("tilläggen i en lista: dagens katalog och CRM-tillägget med backendens besked", () => {
  // CRM-tillägget i arbetsytans `addons`: ingår.
  assert.deepEqual(lagen(tillaggsrader(KATALOG, ["leadlists", "crm"], "ja", false)), { inbox: "tillval", vision: "tillval", leadlists: "ingar", crm: "ingar" });
  // Inte i `addons` men backenden släpper fram det: provperioden.
  assert.deepEqual(lagen(tillaggsrader(KATALOG, [], "ja", false)).crm, "provperiod");
  // Ordningen är katalogens.
  assert.deepEqual(tillaggsrader(KATALOG, [], "ja", false).map((r) => r.spec.key), ["inbox", "vision", "leadlists", "crm"]);
});

test("CRM-tillägget är dolt för en kund som inte har det, som i dagens katalog", () => {
  assert.equal(lagen(tillaggsrader(KATALOG, [], "nej", false)).crm, undefined);
  assert.equal(lagen(tillaggsrader(KATALOG, [], "okant", false)).crm, undefined, "okänt läge gissar inte");
  // Plattformsadmin ser det ändå, med läget.
  assert.equal(lagen(tillaggsrader(KATALOG, [], "nej", true)).crm, "tillval");
  assert.equal(lagen(tillaggsrader(KATALOG, [], "okant", true)).crm, "kontrolleras");
});

test("bara ett riktigt ja ur backenden blir provperiod; inget besked blir aldrig det", () => {
  // Backendens ja: provperioden (eller tillägget) räknas där.
  assert.equal(crmbesked("ja", []), "ja");
  assert.equal(crmbesked("saknas", []), "nej");
  // Inget besked (5xx, nätfel): skalet håller CRM:et öppet, men tillägget kontrolleras.
  assert.equal(crmbesked("utanbesked", []), "okant");
  assert.equal(lagen(tillaggsrader(KATALOG, [], crmbesked("utanbesked", []), true)).crm, "kontrolleras");
  assert.equal(lagen(tillaggsrader(KATALOG, [], crmbesked("utanbesked", []), false)).crm, undefined);
  // Står tillägget i arbetsytans addons ingår det, besked eller inte.
  assert.equal(lagen(tillaggsrader(KATALOG, ["crm"], crmbesked("utanbesked", ["crm"]), false)).crm, "ingar");
  assert.equal(crmbesked("okand", ["crm"]), "ja");
  assert.equal(crmbesked("okand", []), "okant");
  // Arbetsytan är inte kopplad till agenterna än (proxyns 409 ej_aktiverad): ett eget läge, inte Kontrolleras.
  assert.equal(crmbesked("aktiveras", []), "aktiveras");
  assert.equal(lagen(tillaggsrader(KATALOG, [], "aktiveras", true)).crm, "aktiveras");
  assert.equal(lagen(tillaggsrader(KATALOG, [], "aktiveras", false)).crm, undefined);
});

// ---- Notiser ---------------------------------------------------------------

test("notiserna: sista händelsen av slår av mejlen, mejlen på utan händelse ger alla", () => {
  // Fyra händelser sedan migration 176 (planen 2026-12-04, del B och C).
  assert.deepEqual(NOTIS_STANDARD, { epost: true, handelser: ["lead", "escalation", "meeting", "account_mail"] });
  const enBara = vaxlaHandelse({ epost: true, handelser: ["lead", "escalation"] }, "lead", false);
  assert.deepEqual(enBara, { epost: true, handelser: ["escalation"] });
  assert.deepEqual(vaxlaHandelse(enBara, "escalation", false), { epost: false, handelser: [] });
  assert.deepEqual(vaxlaEpost({ epost: false, handelser: [] }, true), { epost: true, handelser: ["lead", "escalation", "meeting", "account_mail"] });
  assert.deepEqual(vaxlaHandelse(NOTIS_STANDARD, "account_mail", false).handelser, ["lead", "escalation", "meeting"]);
  // Av behåller valen, så att den som slår på igen får tillbaka dem.
  assert.deepEqual(vaxlaEpost({ epost: true, handelser: ["escalation"] }, false), { epost: false, handelser: ["escalation"] });
  // Ordningen följer listan, inte klickordningen.
  assert.deepEqual(vaxlaHandelse({ epost: true, handelser: ["escalation"] }, "lead", true).handelser, ["lead", "escalation"]);
});

test("hämtningen av notiserna: personens val, ingen session, eller fel utan något val", async () => {
  const val = { epost: false, handelser: ["lead" as const] };
  assert.deepEqual(await hamtaNotisval({ hamta: async () => val, spara: async () => ({ success: true }) }), { slag: "val", val });
  // null är ingen session: standarden visas, men sparningen står stängd.
  assert.deepEqual(await hamtaNotisval({ hamta: async () => null, spara: async () => ({ success: true }) }), { slag: "utanSession", val: NOTIS_STANDARD });
  // Ett kastat fel bär inget val: inga växlar som ser ut att vara personens, och inget att spara över dem.
  const fel = await hamtaNotisval({ hamta: async () => { throw new Error("Kunde inte spara."); }, spara: async () => ({ success: true }) });
  assert.equal(fel.slag, "fel");
  assert.ok(!("val" in fel));
  assert.deepEqual(fel.slag === "fel" ? fel.besked : null, { sv: "Kunde inte spara.", en: "Could not save." });
  const okand = await hamtaNotisval({ hamta: async () => { throw new Error("connection refused"); }, spara: async () => ({ success: true }) });
  assert.deepEqual(okand.slag === "fel" ? okand.besked : null, { sv: "Notiserna gick inte att hämta.", en: "The notifications could not be loaded." });
  const utanText = await hamtaNotisval({ hamta: async () => { throw "nej"; }, spara: async () => ({ success: true }) });
  assert.deepEqual(utanText.slag === "fel" ? utanText.besked : null, { sv: "Notiserna gick inte att hämta.", en: "The notifications could not be loaded." });
});

test("ändrat jämförs på värdet, inte på ordningen", () => {
  assert.equal(notiserAndrade(NOTIS_STANDARD, { epost: true, handelser: ["account_mail", "meeting", "escalation", "lead"] }), false);
  assert.equal(notiserAndrade(NOTIS_STANDARD, { epost: false, handelser: ["lead", "escalation", "meeting", "account_mail"] }), true);
  assert.equal(notiserAndrade(NOTIS_STANDARD, { epost: true, handelser: ["lead", "escalation", "meeting"] }), true);
});

test("vem som får ändra notiserna: personligt, så läsrollen får; kundbesöket inte", () => {
  // IN-121: ingen läsrollsspärr, valet gäller bara den inloggade personen.
  assert.deepEqual(notisratt({ ...vanlig, lasare: true }), { far: true, skal: null, lasa: true });
  // Kundbesöket: servern läser och sparar adminens EGNA notiser, inte kundens. Inget hämtas.
  assert.deepEqual(notisratt({ ...vanlig, besok: true }), { far: false, skal: "besok", lasa: false });
  assert.deepEqual(notisratt({ ...vanlig, publikDemo: true }), { far: false, skal: "demo", lasa: true });
  assert.deepEqual(notisratt(vanlig), { far: true, skal: null, lasa: true });
});
