/**
 * Kanalerna i inställningarna (steg 5.4, SU-105, SU-212; SU-106 är backend och prövas inte här).
 * Kör: node --test lib/crm/kanaler.test.ts
 *
 * Beteendet är portalens support-webb/components/integrationer/Kanaler.tsx och
 * Hemligheter.tsx; reglerna och svarens form backendens
 * (snajp-support/app/api/kanaler.py, app/kanaler/*.py). Hemligheternas värden i
 * testerna är korta ord med flit (hemlighetsskannern i CI).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  KANALER,
  andringsKropp,
  externId,
  hemlighet,
  instruktion,
  kanalfel,
  kanalnamn,
  kravFor,
  lage,
  nyKropp,
  provaAndring,
  provaUtkast,
  provbesked,
  ratt,
  type Anslutning,
  type Kanalutkast
} from "./kanaler.ts";

const anslutning = (extra: Partial<Anslutning> = {}): Anslutning => ({
  id: "a-1",
  kanal: "whatsapp",
  namn: "Kundtjänst",
  extern_id: "1098765",
  konfig: {},
  hemligheter: { access_token: "[hemlighet]", app_secret: "[hemlighet]", verify_token: "[hemlighet]" },
  aktiv: true,
  webhook_url: "https://api.exempel.test/api/kanaler/whatsapp/t-1/a-1/webhook",
  saknade_hemligheter: [],
  ...extra
});

const utkast = (extra: Partial<Kanalutkast> = {}): Kanalutkast => ({
  kanal: "whatsapp",
  namn: "",
  externId: "1098765",
  entraTenant: "",
  hemligheter: { access_token: "x", app_secret: "x", verify_token: "x" },
  ...extra
});

test("fyra kanaler i portalens ordning, med namn på båda språken", () => {
  assert.deepEqual([...KANALER], ["whatsapp", "messenger", "slack", "teams"]);
  assert.deepEqual(kanalnamn("teams"), { sv: "Microsoft Teams", en: "Microsoft Teams" });
  // En kanal vyn inte känner visas som den står.
  assert.deepEqual(kanalnamn("signal"), { sv: "signal", en: "signal" });
});

test("hemligheterna per kanal: svarets krav går före, adaptrarnas krav som reserv", () => {
  assert.deepEqual(kravFor("slack", {}), ["bot_token", "signing_secret"]);
  assert.deepEqual(kravFor("teams", undefined), ["app_password"]);
  assert.deepEqual(kravFor("whatsapp", { whatsapp: { hemligheter: ["access_token"], extern_id: "x" } }), ["access_token"]);
});

test("hemlighetens etikett och hjälp, med kanalens egen hjälp för åtkomsttoken", () => {
  assert.equal(hemlighet("slack", "bot_token").etikett.en, "Bot token");
  assert.match(hemlighet("whatsapp", "access_token").hjalp?.sv ?? "", /whatsapp_business_messaging/);
  assert.match(hemlighet("messenger", "access_token").hjalp?.sv ?? "", /pages_messaging/);
  // Ett okänt namn får namnet som etikett och ingen hjälp.
  assert.deepEqual(hemlighet("slack", "okand"), { etikett: { sv: "okand", en: "okand" }, hjalp: null });
});

test("anslutningens id och instruktionen per kanal finns på båda språken", () => {
  for (const k of KANALER) {
    assert.ok(externId(k).etikett.sv && externId(k).etikett.en);
    const steg = instruktion(k);
    assert.ok(steg.length >= 3);
    for (const s of steg) assert.ok(s.sv && s.en && !s.sv.includes("—") && !s.en.includes("—"));
  }
  assert.match(externId("slack").etikett.sv, /team_id/);
  assert.match(instruktion("teams").map((s) => s.sv).join(" "), /Messaging endpoint/);
});

test("ny anslutning: id krävs, namnet högst 80, varje krävd nyckel ifylld (SU-105)", () => {
  assert.deepEqual(provaUtkast(utkast(), kravFor("whatsapp")), {});
  const fel = provaUtkast(utkast({ externId: "  ", namn: "n".repeat(81), hemligheter: { access_token: "x" } }), kravFor("whatsapp"));
  assert.ok(fel.externId && fel.namn);
  assert.ok(fel["hemlighet.app_secret"] && fel["hemlighet.verify_token"]);
  assert.equal(fel["hemlighet.access_token"], undefined);
  // Backendens gräns för id:t är 200 tecken.
  assert.ok(provaUtkast(utkast({ externId: "1".repeat(201) }), kravFor("whatsapp")).externId);
});

test("bara stegets fält prövas när steget anges", () => {
  const u = utkast({ externId: "", hemligheter: {} });
  assert.deepEqual(Object.keys(provaUtkast(u, kravFor("whatsapp"), "uppgifter")), ["externId"]);
  assert.deepEqual(Object.keys(provaUtkast(u, kravFor("whatsapp"), "nycklar")).sort(), ["hemlighet.access_token", "hemlighet.app_secret", "hemlighet.verify_token"]);
});

test("Teams: Entra-tenantens id följer backendens tecken och längd (_kontrollera_konfig)", () => {
  const t = (entraTenant: string) => provaUtkast(utkast({ kanal: "teams", entraTenant, hemligheter: { app_password: "x" } }), ["app_password"]);
  assert.deepEqual(t(""), {});
  assert.deepEqual(t("c0ffee00-1111-2222-3333-444455556666"), {});
  assert.ok(t("har mellanslag").entraTenant);
  assert.ok(t("a".repeat(101)).entraTenant);
});

test("kroppen till POST /kanaler: trimmat, konfig bara för Teams, tomma nycklar utelämnade", () => {
  assert.deepEqual(nyKropp(utkast({ namn: "  Butiken ", externId: " 1098765 ", hemligheter: { access_token: "x", app_secret: "", verify_token: "y" } })), {
    kanal: "whatsapp",
    namn: "Butiken",
    extern_id: "1098765",
    konfig: {},
    hemligheter: { access_token: "x", verify_token: "y" }
  });
  const teams = nyKropp(utkast({ kanal: "teams", entraTenant: " t-1 ", hemligheter: { app_password: "x" } }));
  assert.deepEqual(teams.konfig, { app_tenant_id: "t-1" });
  // Ett Entra-id i ett WhatsApp-utkast (kvar efter ett kanalbyte) skickas inte: backenden svarar 422 på okända inställningar.
  assert.deepEqual(nyKropp(utkast({ entraTenant: "t-1" })).konfig, {});
});

test("ändring: bara det som ändrats skickas, och en nyckel bara när ett nytt värde skrivits (SU-212)", () => {
  const a = anslutning();
  assert.equal(andringsKropp(a, { namn: "Kundtjänst", entraTenant: "", hemligheter: {} }), null);
  assert.deepEqual(andringsKropp(a, { namn: " Ny ", entraTenant: "", hemligheter: { app_secret: "", access_token: "z" } }), {
    namn: "Ny",
    hemligheter: { access_token: "z" }
  });
  const teams = anslutning({ kanal: "teams", konfig: { app_tenant_id: "t-1" }, hemligheter: { app_password: "[hemlighet]" } });
  assert.deepEqual(andringsKropp(teams, { namn: "Kundtjänst", entraTenant: "", hemligheter: {} }), { konfig: {} });
  assert.deepEqual(andringsKropp(teams, { namn: "Kundtjänst", entraTenant: "t-2", hemligheter: {} }), { konfig: { app_tenant_id: "t-2" } });
  // Ingen konfig för en kanal som inte har någon.
  assert.equal(andringsKropp(a, { namn: "Kundtjänst", entraTenant: "t-9", hemligheter: {} }), null);
});

test("ändringens fält prövas som de nya: namnet och Teams-id:t", () => {
  assert.deepEqual(provaAndring(anslutning(), { namn: "ok", entraTenant: "", hemligheter: {} }), {});
  assert.ok(provaAndring(anslutning(), { namn: "n".repeat(81), entraTenant: "", hemligheter: {} }).namn);
  assert.ok(provaAndring(anslutning({ kanal: "teams" }), { namn: "", entraTenant: "å", hemligheter: {} }).entraTenant);
});

test("läget: avstängd före saknade nycklar, annars aktiv", () => {
  assert.equal(lage(anslutning()), "aktiv");
  assert.equal(lage(anslutning({ saknade_hemligheter: ["verify_token"] })), "saknar_nycklar");
  assert.equal(lage(anslutning({ aktiv: false, saknade_hemligheter: ["verify_token"] })), "avstangd");
});

test("provets besked på båda språken: kanalernas kända meningar och värden (POST /{id}/prova)", () => {
  assert.deepEqual(provbesked({ ok: true, besked: "Ansluten till Exempelbolaget AB (+46 70 174 06 00)." }), {
    ok: true,
    text: { sv: "Ansluten till Exempelbolaget AB (+46 70 174 06 00).", en: "Connected to Exempelbolaget AB (+46 70 174 06 00)." }
  });
  assert.equal(provbesked({ ok: true, besked: "Ansluten till Exempel som snajp." }).text.en, "Connected to Exempel as snajp.");
  assert.equal(provbesked({ ok: true, besked: "Ansluten till sidan Exempel." }).text.en, "Connected to the page Exempel.");
  assert.equal(provbesked({ ok: true, besked: "Botens app-ID och klienthemlighet godkändes av Microsoft Entra." }).text.en, "Microsoft Entra accepted the bot's app ID and client secret.");
  assert.equal(provbesked({ ok: false, besked: "Saknar hemligheter: verify_token, app_secret." }).text.en, "Missing secrets: verify_token, app_secret.");
  assert.equal(provbesked({ ok: false, besked: "Bot-token är ogiltig." }).text.en, "The bot token is invalid.");
  assert.equal(provbesked({ ok: false, besked: "Meta svarade 400: Invalid OAuth access token." }).text.en, "Meta answered 400: Invalid OAuth access token.");
  // Slack och Messenger svarar ok men med fel arbetsyta eller sida: beskedet säger det.
  assert.equal(provbesked({ ok: true, besked: "Token hör till arbetsytan Annan (T999), inte T123." }).text.en, "The token belongs to the workspace Annan (T999), not T123.");
  // En okänd mening står kvar på svenska; engelskan säger utfallet.
  assert.deepEqual(provbesked({ ok: false, besked: "Något nytt — fel." }), { ok: false, text: { sv: "Något nytt, fel.", en: "The channel did not accept the test." } });
});

test("backendens fel på båda språken, utan interna variabelnamn (SU-212)", () => {
  assert.equal(kanalfel("Anslutningen finns inte.").en, "The connection does not exist.");
  assert.deepEqual(kanalfel("whatsapp med id 1098765 är redan ansluten (här eller hos en annan kund).", 409), {
    sv: "WhatsApp med id 1098765 är redan ansluten, här eller hos en annan kund.",
    en: "WhatsApp with id 1098765 is already connected, here or for another customer."
  });
  assert.equal(kanalfel("Okända inställningar för teams: foo.", 422).en, "Unknown settings for teams: foo.");
  assert.equal(kanalfel("Okänd kanal. Tillåtna: whatsapp, messenger, slack, teams.", 422).en, "Unknown channel. Allowed: whatsapp, messenger, slack, teams.");
  // 503 utan krypteringsnyckel och 409 med oläsbara nycklar: aldrig miljövariabelns namn.
  const utanNyckel = kanalfel("INTEGRATION_NYCKEL saknas i den här miljön. Kundens API-nycklar kan inte sparas utan den.", 503);
  assert.ok(!utanNyckel.sv.includes("INTEGRATION_NYCKEL") && !utanNyckel.en.includes("INTEGRATION_NYCKEL"));
  const olasbar = kanalfel("Hemligheterna gick inte att läsa med nuvarande INTEGRATION_NYCKEL. Har nyckeln bytts?", 409);
  assert.match(olasbar.sv, /Ta bort anslutningen/);
  assert.ok(!olasbar.en.includes("INTEGRATION_NYCKEL"));
  assert.match(kanalfel("Hemlighetsnamnet 'a b' är ogiltigt.", 422).en, /secret name/);
});

test("vem får göra vad: läsrollen och demon ingenting, kundbesöket varken ändra eller prova", () => {
  assert.deepEqual(ratt({ lasare: false, besok: false, demo: false }), { skriva: true, prova: true, skal: null });
  assert.deepEqual(ratt({ lasare: true, besok: false, demo: false }), { skriva: false, prova: false, skal: "lasare" });
  // Kundbesök: anslutningarna är kundens riktiga konfiguration (kanaler.py läser inte is_test),
  // och provet anropar Meta, Slack eller Microsoft med kundens nycklar.
  assert.deepEqual(ratt({ lasare: false, besok: true, demo: false }), { skriva: false, prova: false, skal: "besok" });
  assert.deepEqual(ratt({ lasare: false, besok: false, demo: true }), { skriva: false, prova: false, skal: "demo" });
});
