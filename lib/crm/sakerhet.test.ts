/**
 * Inställningar › Säkerhet (planen P10, steg 7). Kör: node --test lib/crm/sakerhet.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  aktorText,
  atgardText,
  atkomstlage,
  kanalText,
  betydelse,
  lageText,
  omradeText,
  vadText,
  sakerhetsratt,
  tidText,
  type Atkomstrad,
  type Supportatkomst
} from "./sakerhet.ts";

const NU = new Date("2026-12-06T10:00:00Z");
const PA: Supportatkomst = { kravs: true, aktiv: true, tillaten_till: "2026-12-13T10:00:00Z", satt_at: "2026-12-06T10:00:00Z" };
const UTGANGEN: Supportatkomst = { kravs: true, aktiv: false, tillaten_till: "2026-12-01T08:30:00Z", satt_at: "2026-11-30T08:30:00Z" };
const ALDRIG: Supportatkomst = { kravs: true, aktiv: false, tillaten_till: null, satt_at: null };

test("läget: öppen, gick ut eller stängd", () => {
  assert.equal(atkomstlage(PA), "oppen");
  assert.equal(atkomstlage(UTGANGEN), "utgangen");
  assert.equal(atkomstlage(ALDRIG), "stangd");
  assert.equal(lageText(PA, "sv", NU).sv, "Öppen till 13 dec. 11:00");
  assert.equal(lageText(PA, "en", NU).en, "Open until 13 Dec, 11:00");
  assert.equal(lageText(UTGANGEN, "sv", NU).sv, "Stängd, gick ut 1 dec. 09:30");
  assert.equal(lageText(ALDRIG, "sv", NU).sv, "Stängd");
});

test("tiden bär årtalet bara när det inte är i år", () => {
  assert.doesNotMatch(tidText("2026-12-13T10:00:00Z", "sv", NU), /2026/);
  assert.match(tidText("2027-01-05T10:00:00Z", "sv", NU), /2027/);
  assert.equal(tidText(null, "sv", NU), "");
  assert.equal(tidText("inte en tid", "sv", NU), "");
});

test("med flaggan av säger texten rakt ut att tillståndet inte krävs", () => {
  for (const s of [PA, UTGANGEN, ALDRIG]) {
    const t = betydelse({ ...s, kravs: false });
    assert.match(t.sv, /krävs inte ännu/);
    assert.match(t.en, /not required yet/);
  }
  assert.match(betydelse(PA).sv, /kan öppna arbetsytan/);
  assert.match(betydelse(ALDRIG).sv, /kan inte öppna arbetsytan/);
});

test("bara kunden själv ändrar, och skälet följer med", () => {
  const kund = { lasare: false, besok: false, demovy: false, publikDemo: false };
  assert.deepEqual(sakerhetsratt(kund), { far: true, skal: null });
  assert.deepEqual(sakerhetsratt({ ...kund, besok: true }), { far: false, skal: "besok" });
  // Kundbesöket går före läsrollen: det är adminen som tittar.
  assert.deepEqual(sakerhetsratt({ ...kund, besok: true, lasare: true }), { far: false, skal: "besok" });
  assert.deepEqual(sakerhetsratt({ ...kund, lasare: true }), { far: false, skal: "lasare" });
  assert.deepEqual(sakerhetsratt({ ...kund, demovy: true }), { far: false, skal: "demo" });
  assert.deepEqual(sakerhetsratt({ ...kund, publikDemo: true }), { far: false, skal: "demo" });
});

test("loggens rader i ord, aldrig vem hos Snajp", () => {
  const rad = (r: Partial<Atkomstrad>): Atkomstrad => ({ nar: null, kanal: "kundbesok", atgard: "las", resurs: "/api/leads/prospects/{id}", aktor: "support", ...r });
  assert.equal(atgardText(rad({ atgard: "oppna" })).sv, "Öppnade arbetsytan");
  assert.equal(atgardText(rad({ atgard: "las" })).sv, "Läste");
  assert.equal(atgardText(rad({ atgard: "andra" })).en, "Changed");
  assert.equal(aktorText(rad({})).sv, "Snajp support");
  assert.equal(aktorText(rad({ aktor: "system" })).sv, "Snajps system");
  assert.equal(omradeText(rad({})).sv, "Leads");
  assert.equal(omradeText(rad({ resurs: "/api/leads/listor/{id}" })).sv, "Listor");
  assert.equal(omradeText(rad({ resurs: "/api/inbox" })).sv, "Inkorgen");
  assert.equal(omradeText(rad({ resurs: "/api/crm/v1/companies" })).en, "Snajp CRM");
  assert.equal(omradeText(rad({ resurs: "/api/kvitton/{id}" })).sv, "Bokföring och kvitton");
  assert.equal(omradeText(rad({ resurs: "/agentsajt/bokforing" })).sv, "Agentsajten");
  assert.equal(omradeText(rad({ resurs: "/okand/{id}" })).sv, "Arbetsytan");
  // Adminytans vägar till kundens innehåll, med backendens mall (app/api/adminlogg.py).
  assert.equal(omradeText(rad({ kanal: "master", resurs: "/api/admin/tenants/{tenant_id}/inbox" })).sv, "Inkorgen");
  assert.equal(omradeText(rad({ kanal: "master", resurs: "/api/admin/prospects/{prospect_id}/kedja" })).sv, "Leads");
  assert.equal(omradeText(rad({ kanal: "master", resurs: "/api/admin/tenants/{tenant_id}/kb-prov" })).sv, "Kunskapsbasen");
  assert.equal(vadText(rad({ atgard: "oppna", resurs: "arbetsyta:acme" })).sv, "Öppnade arbetsytan");
  assert.equal(vadText(rad({})).sv, "Läste: Leads");
});

test("kundens egen fråga mot den skyddade listan, och adminytans körningar och insyn", () => {
  // Granskningen av P10 2026-12-06 (2b): varje fråga mot den skyddade listan står i
  // loggen, med kundens egen inloggning som aktör, aldrig värdet.
  const fraga: Atkomstrad = { nar: null, kanal: "kund", atgard: "fraga", resurs: "/api/leads/uteslutning/finns", aktor: "kund" };
  assert.deepEqual(aktorText(fraga), { sv: "Ert konto", en: "Your account" });
  assert.deepEqual(vadText(fraga), {
    sv: "Frågade om ett bolag står på den skyddade listan",
    en: "Asked whether a company is on the protected list"
  });
  assert.equal(kanalText(fraga).sv, "Med er inloggning");
  // 1d: körningarna och insynen har egna områden.
  const rad = (resurs: string): Atkomstrad => ({ nar: null, kanal: "master", atgard: "las", resurs, aktor: "support" });
  assert.equal(omradeText(rad("/api/admin/runs/{run_id}")).sv, "Agentens körningar");
  assert.equal(omradeText(rad("/api/admin/runs")).sv, "Agentens körningar");
  assert.equal(omradeText(rad("/api/admin/tenants/{tenant_id}/runs")).en, "Agent runs");
  assert.equal(omradeText(rad("/api/admin/tenants/{tenant_id}/insyn")).sv, "Agentens inställningar och kunskap");
});

test("ett öppnande utan styrkt person står som Snajp, inte som systemet", () => {
  // Småsak ur granskningen: ett kundbesök öppnas alltid av en person, men loggen kan
  // sakna personen (en admin som inte längre står i platform_admins).
  const oppna: Atkomstrad = { nar: null, kanal: "kundbesok", atgard: "oppna", resurs: "arbetsyta:acme", aktor: "system" };
  assert.deepEqual(aktorText(oppna), { sv: "Snajp", en: "Snajp" });
  assert.equal(aktorText({ ...oppna, atgard: "las", kanal: "master" }).sv, "Snajps system");
});

// Bildfynden B1 och B2 (granskningen 2026-12-06): kunden ser vad som lästes, inte
// backendens sökväg, och kortet Supportåtkomst säger tiden en gång.
test("kundens åtkomstlogg visar ingen sökväg, och kortet upprepar inte tiden", async () => {
  const { readFileSync } = await import("node:fs");
  const kalla = readFileSync(new URL("../../components/crm/app/installningar/SakerhetSektion.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(kalla, /key: "resurs"/);
  assert.doesNotMatch(kalla, /r\.resurs/);
  assert.doesNotMatch(kalla, /sparatText/);
});

// Den autonoma supportagenten (planen 2026-12-13, uppgift 2.6): granskarens besök står som
// en rad per ärende, med ärendets nummer och vad besöket fick göra, aldrig vem hos Snajp.
test("granskarens besök: supportagenten tittade på sidan för ärendet, bara läsning", () => {
  const besok: Atkomstrad = { nar: null, kanal: "granskare", atgard: "granska", resurs: "arende:F-7KMN", aktor: "agent" };
  assert.deepEqual(aktorText(besok), { sv: "Snajps supportagent", en: "Snajp's support agent" });
  assert.deepEqual(vadText(besok), {
    sv: "Tittade på er sida för ärende F-7KMN",
    en: "Looked at your page for ticket F-7KMN"
  });
  assert.deepEqual(kanalText(besok), { sv: "Bara läsning", en: "Read only" });
  // Ett nummer i annan form skrivs aldrig ut: raden säger då bara ert ärende.
  assert.deepEqual(vadText({ ...besok, resurs: "arende" }), { sv: "Tittade på er sida för ert ärende", en: "Looked at your page for your ticket" });
  assert.deepEqual(vadText({ ...besok, resurs: "arende:<b>x</b>" }), { sv: "Tittade på er sida för ert ärende", en: "Looked at your page for your ticket" });
});

test("adminens blick på granskarens bilder står som ert supportärende", () => {
  const rad: Atkomstrad = {
    nar: null,
    kanal: "master",
    atgard: "las",
    resurs: "/api/admin/plattformsarenden/{arende_id}/granskningar/{granskning_id}/bilder/{vy}",
    aktor: "support"
  };
  assert.deepEqual(vadText(rad), { sv: "Läste: Ert supportärende", en: "Read: Your support ticket" });
});
