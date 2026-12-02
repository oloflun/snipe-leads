/**
 * Integrationerna i inställningarna (steg 5.4, SU-107, SU-213, IN-160 till IN-166).
 * Kör: node --test lib/crm/integrationer.test.ts
 *
 * Beteendet är portalens support-webb/components/integrationer/System.tsx; reglerna
 * backendens (snajp-support/app/api/integrationer.py, app/integrationer/modell.py).
 * Hemligheternas värden i testerna är korta ord med flit (hemlighetsskannern i CI).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  argumentUrFalt,
  arSkrivande,
  exempelvarden,
  forfragningarUrKonfig,
  integrationsfel,
  kontextFor,
  konfigUrForfragningar,
  konfigUrMcp,
  listaUrText,
  mcpUrKonfig,
  platshallareI,
  provaForfragningar,
  provaHemlighetsnamn,
  provaMcp,
  provaSystemet,
  provutfall,
  ratt,
  saknadeHemligheter,
  slag,
  skrivvagran,
  tomForfragan,
  verktygsnamn,
  type Forfraganutkast
} from "./integrationer.ts";

const forfragan = (extra: Partial<Forfraganutkast> = {}): Forfraganutkast => ({
  ...tomForfragan(),
  name: "Orderstatus",
  url: "https://api.exempel.test/v1/orders/{{ordernummer}}?email={{kund.email}}",
  headers: [{ namn: "Authorization", varde: "Bearer {{hemlighet.token}}" }],
  placeholders: [{ key: "ordernummer", type: "string", description: "Kundens ordernummer", standard: "" }],
  ...extra
});

const HANDELSER = { arende_eskalerat: ["handelse.orsak", "handelse.samtal", "handelse.tidpunkt"] };

test("platshållarna i en sträng eller struktur, som backendens PLATSHALLARE", () => {
  assert.deepEqual(platshallareI("https://x.test/{{ a }}/{{kund.email}}?q={{hemlighet.token}}{{ej giltig}}"), ["a", "hemlighet.token", "kund.email"]);
  assert.deepEqual(platshallareI({ "{{nyckel}}": ["{{b}}", { c: "{{handelse.orsak}}" }] }), ["b", "handelse.orsak", "nyckel"]);
  assert.deepEqual(platshallareI(null), []);
});

test("platshållarens slag avgör vem som fyller i den (modell.py, tre namnrymder)", () => {
  assert.equal(slag("hemlighet.token"), "hemlighet");
  assert.equal(slag("kund.email"), "kontext");
  assert.equal(slag("kanal"), "kontext");
  assert.equal(slag("handelse.samtal"), "handelse");
  assert.equal(slag("ordernummer"), "argument");
  // En bar platshållare med samma namn som en sparad hemlighet är hemligheten (Ebbot-formen).
  assert.equal(slag("token", ["token"]), "hemlighet");
});

test("verktygsnamnet och om förfrågan skriver, som backenden räknar dem", () => {
  assert.equal(verktygsnamn("Sök order (v2)"), "request_sok_order_v2");
  assert.equal(verktygsnamn("Ärende"), "request_arende");
  assert.equal(verktygsnamn("!!!"), "request_verktyg");
  assert.equal(arSkrivande("GET"), false);
  assert.equal(arSkrivande("POST"), true);
  assert.equal(arSkrivande("POST", false), false);
  assert.equal(arSkrivande("GET", true), true);
});

test("konfig till formulär och tillbaka utan att något tappas (requests, handelser, enum)", () => {
  const konfig = {
    requests: [
      {
        name: "Skapa ärende",
        description: "Skapar ärendet",
        method: "POST",
        url: "https://{{hemlighet.instans}}.exempel.test/api/tickets",
        headers: { Authorization: "Basic {{hemlighet.token}}" },
        body: { ticket: { subject: "{{handelse.orsak}}" } },
        placeholders: [{ key: "prio", type: "string", default: "normal", enum: ["låg", "normal"] }],
        responsePath: "ticket.id",
        skrivande: true
      },
      { name: "Sök", method: "POST", url: "https://api.exempel.test/sok", body: "q={{fraga}}", skrivande: false }
    ],
    handelser: { arende_eskalerat: "Skapa ärende" }
  };
  const fs = forfragningarUrKonfig(konfig);
  assert.equal(fs.length, 2);
  assert.equal(fs[0].handelse, "arende_eskalerat");
  assert.equal(fs[0].skrivande, "ja");
  assert.equal(fs[1].skrivande, "nej");
  assert.equal(fs[1].body, "q={{fraga}}");
  assert.deepEqual(fs[0].headers, [{ namn: "Authorization", varde: "Basic {{hemlighet.token}}" }]);
  assert.equal(fs[0].placeholders[0].standard, "normal");
  const ut = konfigUrForfragningar(fs);
  assert.ok(ut.konfig);
  assert.deepEqual(ut.konfig, {
    requests: [
      {
        name: "Skapa ärende",
        description: "Skapar ärendet",
        method: "POST",
        url: "https://{{hemlighet.instans}}.exempel.test/api/tickets",
        headers: { Authorization: "Basic {{hemlighet.token}}" },
        body: { ticket: { subject: "{{handelse.orsak}}" } },
        placeholders: [{ key: "prio", type: "string", description: "", default: "normal", enum: ["låg", "normal"] }],
        responsePath: "ticket.id",
        skrivande: true
      },
      { name: "Sök", description: "", method: "POST", url: "https://api.exempel.test/sok", headers: {}, body: "q={{fraga}}", placeholders: [], skrivande: false }
    ],
    handelser: { arende_eskalerat: "Skapa ärende" }
  });
});

test("standardvärdet tolkas efter typen; tomt betyder att agenten måste fylla i det", () => {
  const ut = konfigUrForfragningar([
    forfragan({
      placeholders: [
        { key: "antal", type: "integer", description: "", standard: "3" },
        { key: "aktiv", type: "boolean", description: "", standard: "true" },
        { key: "ordernummer", type: "string", description: "", standard: "" }
      ]
    })
  ]);
  const p = (ut.konfig as { requests: { placeholders: { key: string; default?: unknown }[] }[] }).requests[0].placeholders;
  assert.deepEqual(p.map((x) => x.default), [3, true, undefined]);
});

test("systemets namn: 1 till 80, unikt oavsett skiftläge (409), beskrivning högst 500", () => {
  assert.deepEqual(provaSystemet({ namn: "Webbutiken", beskrivning: "" }, ["CRM"]), {});
  assert.ok(provaSystemet({ namn: " ", beskrivning: "" }, []).namn);
  assert.ok(provaSystemet({ namn: "webbutiken", beskrivning: "" }, ["Webbutiken"]).namn);
  assert.ok(provaSystemet({ namn: "n".repeat(81), beskrivning: "" }, []).namn);
  assert.ok(provaSystemet({ namn: "ok", beskrivning: "b".repeat(501) }, []).beskrivning);
});

test("förfrågningarna prövas som HttpForfragan och HttpKonfig (422 innan anropet)", () => {
  const ok = provaForfragningar([forfragan()], ["token"], HANDELSER);
  assert.deepEqual(ok.per, [{}]);
  assert.equal(ok.allmant, null);

  const fel = provaForfragningar(
    [
      forfragan({
        name: "",
        url: "http://api.exempel.test/x",
        method: "GET",
        body: '{"a":1}',
        headers: [{ namn: "Dåligt namn", varde: "x" }],
        placeholders: [
          { key: "1fel", type: "string", description: "", standard: "" },
          { key: "dubbel", type: "string", description: "", standard: "" },
          { key: "dubbel", type: "string", description: "", standard: "" }
        ]
      })
    ],
    ["token"],
    HANDELSER
  );
  const f = fel.per[0];
  assert.ok(f.name && f.url && f.body && f["headers.0.namn"] && f["placeholders.0.key"] && f["placeholders.2.key"]);

  // Ett argument från modellen i värdnamnet: bara hemligheter och kontext får stå där.
  assert.ok(provaForfragningar([forfragan({ url: "https://{{kundens}}.exempel.test/x" })], [], HANDELSER).per[0].url);
  assert.deepEqual(provaForfragningar([forfragan({ url: "https://{{hemlighet.instans}}.exempel.test/x", headers: [], placeholders: [] })], ["instans"], HANDELSER).per[0], {});

  // Minst en förfrågan, högst 25, och två förfrågningar får inte ge samma verktygsnamn.
  assert.ok(provaForfragningar([], [], HANDELSER).allmant);
  const dubbel = provaForfragningar([forfragan(), forfragan({ name: "orderstatus" })], ["token"], HANDELSER);
  assert.ok(dubbel.per[1].name);
});

test("en händelsebunden förfrågan får bara platshållare koden kan fylla i", () => {
  const bunden = forfragan({ handelse: "arende_eskalerat", url: "https://api.exempel.test/t?o={{handelse.orsak}}&k={{kund.email}}", placeholders: [], headers: [] });
  assert.deepEqual(provaForfragningar([bunden], [], HANDELSER).per[0], {});
  const medArgument = forfragan({ handelse: "arende_eskalerat", headers: [] });
  assert.match(provaForfragningar([medArgument], [], HANDELSER).per[0].handelse?.sv ?? "", /\{\{ordernummer\}\}/);
  // Med ett standardvärde går argumentet att fylla i även vid händelsen.
  const medStandard = forfragan({ handelse: "arende_eskalerat", headers: [], placeholders: [{ key: "ordernummer", type: "string", description: "", standard: "0" }] });
  assert.deepEqual(provaForfragningar([medStandard], [], HANDELSER).per[0], {});
  // En händelse binds till en förfrågan i taget.
  const tva = provaForfragningar([bunden, { ...bunden, name: "Annan" }], [], HANDELSER);
  assert.ok(tva.per[1].handelse);
});

test("hemligheter konfigurationen använder men som inte är sparade (422 med listan)", () => {
  const ut = konfigUrForfragningar([forfragan()]).konfig!;
  assert.deepEqual(saknadeHemligheter("http", ut, []), ["token"]);
  assert.deepEqual(saknadeHemligheter("http", ut, ["token"]), []);
  // MCP: `auth` är valfri, rubrikernas hemligheter krävs.
  assert.deepEqual(saknadeHemligheter("mcp", { url: "https://mcp.exempel.test/mcp", headers: { "X-Org": "{{hemlighet.org}}" } }, []), ["org"]);
});

test("hemlighetens namn: bokstäver, siffror och _, inte en siffra först, och inte två gånger", () => {
  assert.equal(provaHemlighetsnamn("token", []), null);
  assert.ok(provaHemlighetsnamn("1token", []));
  assert.ok(provaHemlighetsnamn("har mellanslag", []));
  assert.ok(provaHemlighetsnamn("token", ["token"]));
  assert.ok(provaHemlighetsnamn("t".repeat(41), []));
});

test("MCP-servern: adressen https utan platshållare, rubriken giltig, listorna ur text", () => {
  const u = mcpUrKonfig({ url: "https://mcp.exempel.test/mcp", transport: "sse", tillatna_verktyg: ["a", "b"] });
  assert.equal(u.transport, "sse");
  assert.equal(u.tillatna, "a, b");
  assert.equal(u.authRubrik, "Authorization");
  assert.deepEqual(provaMcp(u), {});
  assert.ok(provaMcp({ ...u, url: "https://{{x}}.test/mcp" }).url);
  assert.ok(provaMcp({ ...u, url: "ftp://mcp.exempel.test" }).url);
  assert.ok(provaMcp({ ...u, authRubrik: "Har mellanslag" }).authRubrik);
  assert.deepEqual(listaUrText(" a,\nb ,, c"), ["a", "b", "c"]);
  assert.deepEqual(konfigUrMcp({ ...u, authRubrik: " ", skrivande: "avboka" }), {
    url: "https://mcp.exempel.test/mcp",
    transport: "sse",
    auth_header_name: "Authorization",
    headers: {},
    tillatna_verktyg: ["a", "b"],
    skrivande_verktyg: ["avboka"]
  });
});

test("provets fält: exempelvärden ur schemat och argument tolkade efter typen", () => {
  const schema = {
    type: "object",
    properties: { ordernummer: { type: "string" }, antal: { type: "integer", default: 2 }, med: { type: "boolean" } },
    required: ["ordernummer"]
  };
  assert.deepEqual(exempelvarden(schema), { ordernummer: "", antal: "2", med: "" });
  assert.deepEqual(argumentUrFalt(schema, { ordernummer: "1042", antal: "3", med: "true" }), { argument: { ordernummer: "1042", antal: 3, med: true }, fel: {} });
  const fel = argumentUrFalt(schema, { ordernummer: "", antal: "tre", med: "" });
  assert.ok(fel.fel.ordernummer && fel.fel.antal);
  // Ett valfritt tomt fält skickas inte.
  assert.deepEqual(argumentUrFalt(schema, { ordernummer: "1", antal: "", med: "" }).argument, { ordernummer: "1" });
});

test("kontextvärdena provet behöver exempel för: de förfrågan använder, utom tenant.namn och handelse.*", () => {
  const konfig = konfigUrForfragningar([forfragan({ body: "", url: "https://api.exempel.test/o?e={{kund.email}}&t={{tenant.namn}}&h={{handelse.orsak}}&k={{kanal}}" })]).konfig!;
  assert.deepEqual(kontextFor({ typ: "http", konfig }, "Orderstatus"), ["kanal", "kund.email"]);
  assert.deepEqual(kontextFor({ typ: "mcp", konfig: {} }, "x"), []);
});

test("provets utfall: svar med status, fel, simulerat och MCP-anslutningen", () => {
  assert.deepEqual(provutfall({ resultat: { verktyg: "request_x", data: "{}", status: 200 } }), { ton: "ok", text: { sv: "Svar 200: så här ser agenten uppgifterna.", en: "Response 200: this is how the agent sees the data." }, data: "{}" });
  assert.equal(provutfall({ resultat: { verktyg: "request_x", fel: "Servern svarade 404." } }).ton, "fel");
  assert.equal(provutfall({ ansluten: true, verktyg: ["a", "b"] }).text.en, "Connected. The server offers 2 tools.");
  assert.equal(provutfall({ ansluten: true, verktyg: ["a"] }).text.sv, "Ansluten. Servern erbjuder 1 verktyg.");
});

test("skrivvägran känns igen på 409 och backendens mening (SU-213)", () => {
  assert.equal(skrivvagran(409, "Förfrågan ändrar data i ert system. Skicka tillat_skrivning: true om provet verkligen ska genomföras."), true);
  assert.equal(skrivvagran(409, "Verktyget ändrar data. Skicka tillat_skrivning: true om provet ska genomföras."), true);
  assert.equal(skrivvagran(409, "Det finns redan en integration som heter 'x'."), false);
  assert.equal(skrivvagran(422, "Förfrågan ändrar data i ert system."), false);
});

test("backendens fel på båda språken, utan interna variabelnamn", () => {
  assert.equal(integrationsfel("Integrationen finns inte.").en, "The integration does not exist.");
  assert.deepEqual(integrationsfel("Det finns redan en integration som heter 'Webbutiken'.", 409), {
    sv: "Det finns redan en integration som heter Webbutiken.",
    en: "There is already an integration called Webbutiken."
  });
  assert.equal(
    integrationsfel("Konfigurationen använder hemligheter som inte är sparade: {{hemlighet.token}}. Lägg till dem under hemligheter.", 422).en,
    "The configuration uses secrets that are not saved: {{hemlighet.token}}. Add them under the keys."
  );
  assert.ok(!integrationsfel("INTEGRATION_NYCKEL saknas i den här miljön.", 503).en.includes("INTEGRATION_NYCKEL"));
  assert.match(integrationsfel("Hemligheterna gick inte att läsa med nuvarande INTEGRATION_NYCKEL.", 409).sv, /Ta bort integrationen/);
  assert.equal(integrationsfel("Servern har inget verktyg som heter 'x'.", 404).en, "The server has no tool called 'x'.");
  // En konfigurationsförklaring från backenden står kvar ordagrant: den säger vad som är fel.
  assert.match(integrationsfel("requests.0.url: Orderstatus: bara https-adresser är tillåtna.", 422).en, /^The configuration was not accepted: requests\.0\.url/);
});

test("vem får göra vad: kundbesöket läser men varken ändrar, provar eller frågar en MCP-server", () => {
  assert.deepEqual(ratt({ lasare: false, besok: false, demo: false }), { skriva: true, prova: true, fragaServern: true, skal: null });
  assert.deepEqual(ratt({ lasare: true, besok: false, demo: false }), { skriva: false, prova: false, fragaServern: true, skal: "lasare" });
  // integrationer.py läser inte is_test; provet och MCP-serverns verktygslista anropar kundens riktiga system.
  assert.deepEqual(ratt({ lasare: false, besok: true, demo: false }), { skriva: false, prova: false, fragaServern: false, skal: "besok" });
  assert.deepEqual(ratt({ lasare: false, besok: false, demo: true }), { skriva: false, prova: false, fragaServern: true, skal: "demo" });
});
