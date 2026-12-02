/**
 * Integrationerna i inställningarna (steg 5.4, SU-107, SU-213, IN-160 till IN-165; IN-166 är backend och prövas inte här).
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
  arKlartextnyckel,
  arSkrivande,
  exempelvarden,
  flyttaKlartextnycklar,
  forfragningarUrKonfig,
  integrationsfel,
  klartextnycklar,
  klartextvarning,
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
  provaVard,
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

// ---------------------------------------------------------------------------
// Rättelserna efter granskningen av steg 5.4
// ---------------------------------------------------------------------------

test("en konfig med alla fälttyper läses in och skrivs ut utan ändring till exakt samma konfig", () => {
  // Backendens form: model_dump(exclude_none=True), alltså description, headers och placeholders alltid med.
  const konfig = {
    requests: [
      {
        name: "Skapa ärende",
        description: "Skapar ärendet",
        method: "POST",
        url: "https://{{hemlighet.instans}}.exempel.test/api/tickets/{{kategori}}",
        headers: { Authorization: "Bearer {{hemlighet.token}}", "X-Kanal": "{{kanal}}" },
        body: { ticket: { subject: "{{handelse.orsak}}", tags: ["a", "b"] } },
        placeholders: [
          { key: "text", type: "string", description: "Fri text", default: "hej" },
          { key: "tom", type: "string", description: "", default: "" },
          { key: "blank", type: "string", description: "", default: "  " },
          { key: "kravs", type: "string", description: "Krävs" },
          { key: "tal", type: "number", description: "", default: 1.5 },
          { key: "heltal", type: "integer", description: "", default: 3 },
          { key: "flagga", type: "boolean", description: "", default: false },
          { key: "objekt", type: "object", description: "", default: { a: 1 } },
          { key: "lista", type: "array", description: "", default: ["x", 2] },
          { key: "kategori", type: "string", description: "", default: "normal", enum: ["låg", "normal"] }
        ],
        responsePath: "ticket.id",
        skrivande: true
      },
      { name: "Sök", description: "", method: "POST", url: "https://api.exempel.test/sok", headers: {}, body: "q={{fraga}}", placeholders: [], skrivande: false },
      { name: "Hämta", description: "", method: "GET", url: "https://api.exempel.test/h", headers: {}, placeholders: [] }
    ],
    handelser: { arende_eskalerat: "Skapa ärende" }
  };
  assert.deepEqual(konfigUrForfragningar(forfragningarUrKonfig(structuredClone(konfig))).konfig, konfig);
});

test("ett tomt standardvärde förblir ett standardvärde: parametern blir inte krävd efter en ändring", () => {
  const fs = forfragningarUrKonfig({
    requests: [{ name: "x", method: "GET", url: "https://api.exempel.test/x", placeholders: [{ key: "tom", type: "string", default: "" }, { key: "kravs", type: "string" }] }]
  });
  // En ändring någon annanstans i förfrågan.
  const andrad = [{ ...fs[0], description: "Ny beskrivning" }];
  const p = (konfigUrForfragningar(andrad).konfig as { requests: { placeholders: Record<string, unknown>[] }[] }).requests[0].placeholders;
  assert.equal(p[0].default, "");
  assert.ok(!("default" in p[1]));
  // Skriver man i fältet och tömmer det igen betyder tomt "inget standardvärde", som förut.
  const tomd = [{ ...fs[0], placeholders: [{ ...fs[0].placeholders[0], standard: "", tomStandard: false }] }];
  assert.ok(!("default" in (konfigUrForfragningar(tomd).konfig as { requests: { placeholders: Record<string, unknown>[] }[] }).requests[0].placeholders[0]));
  // En händelsebunden förfrågan kan fylla i en parameter vars standardvärde är tom text.
  const bunden = forfragan({ handelse: "arende_eskalerat", headers: [], placeholders: [{ key: "ordernummer", type: "string", description: "", standard: "", tomStandard: true }] });
  assert.deepEqual(provaForfragningar([bunden], [], HANDELSER).per[0], {});
});

test("en sparad GET med body {} går att spara om: {} räknas som ingen kropp", () => {
  const fs = forfragningarUrKonfig({ requests: [{ name: "x", method: "GET", url: "https://api.exempel.test/x", headers: {}, body: {}, placeholders: [] }] });
  assert.equal(fs[0].body, "");
  assert.deepEqual(provaForfragningar(fs, [], HANDELSER).per[0], {});
  // Också {} skrivet i fältet för en GET.
  assert.deepEqual(provaForfragningar([forfragan({ headers: [], body: " { } " })], [], HANDELSER).per[0], {});
  assert.ok(provaForfragningar([forfragan({ headers: [], body: '{"a":1}' })], [], HANDELSER).per[0].body);
  // En POST behåller sin tomma kropp: den kan betyda något för mottagaren.
  assert.equal(forfragningarUrKonfig({ requests: [{ name: "x", method: "POST", url: "https://api.exempel.test/x", body: {} }] })[0].body, "{}");
});

test("en platshållare i värddelen: formuläret hoppar över värdkontrollen, som backenden", () => {
  assert.deepEqual(provaForfragningar([forfragan({ url: "https://{{hemlighet.bas}}/v1/x", headers: [], placeholders: [] })], ["bas"], HANDELSER).per[0], {});
  assert.deepEqual(provaForfragningar([forfragan({ url: "https://{{hemlighet.bas}}:8443/v1/x", headers: [], placeholders: [] })], ["bas"], HANDELSER).per[0], {});
  // Utan platshållare prövas värden som förut.
  assert.match(provaForfragningar([forfragan({ url: "https://intern/v1/x", headers: [], placeholders: [] })], [], HANDELSER).per[0].url?.sv ?? "", /fullständigt domännamn/);
});

test("nätvaktens regler som går att avgöra utan namnuppslag står vid adressfältet", () => {
  for (const vard of ["localhost", "metadata", "metadata.google.internal", "api.local", "x.internal", "router.lan", "nas.home.arpa", "a.intranet", "b.corp", "app.localhost", "API.LOCAL."]) {
    assert.match(provaVard(vard)?.sv ?? "", /intern adress/, vard);
  }
  for (const ip of ["127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "255.255.255.255", "[::1]", "[fe80::1]", "[fd00::1]", "[::ffff:10.0.0.1]", "198.51.100.7"]) {
    assert.match(provaVard(ip)?.sv ?? "", /internt eller reserverat nät/, ip);
  }
  assert.equal(provaVard("8.8.8.8"), null);
  assert.equal(provaVard("[2606:4700::1111]"), null);
  assert.equal(provaVard("api.exempel.test:8443"), null);
  assert.match(provaVard("enkelnamn")?.sv ?? "", /fullständigt domännamn/);
  // I formuläret: felet hamnar på adressen, för HTTP-förfrågningar och MCP-servrar.
  assert.ok(provaForfragningar([forfragan({ url: "https://192.168.0.10/api", headers: [], placeholders: [] })], [], HANDELSER).per[0].url);
  assert.ok(provaMcp({ url: "https://mcp.internal/mcp", transport: "streamable_http", authRubrik: "Authorization", headers: [], tillatna: "", skrivande: "" }).url);
});

test("en nyckel i klartext i en rubrik känns igen, och flyttas till nycklarna", () => {
  // Korta ord som värden: hemlighetsskannern ska inte se något som liknar en nyckel.
  assert.equal(arKlartextnyckel({ namn: "Authorization", varde: "Bearer abc" }), true);
  assert.equal(arKlartextnyckel({ namn: "X-Api-Key", varde: "abc" }), true);
  assert.equal(arKlartextnyckel({ namn: "x-access-token", varde: "abc" }), true);
  assert.equal(arKlartextnyckel({ namn: "Client-Secret", varde: "abc" }), true);
  assert.equal(arKlartextnyckel({ namn: "Proxy-Authorization", varde: "Basic abc" }), true);
  assert.equal(arKlartextnyckel({ namn: "Authorization", varde: "Bearer {{hemlighet.token}}" }), false);
  assert.equal(arKlartextnyckel({ namn: "Authorization", varde: "Bearer {{ hemlighet.token }}" }), false);
  assert.equal(arKlartextnyckel({ namn: "Authorization", varde: " " }), false);
  assert.equal(arKlartextnyckel({ namn: "Accept", varde: "application/json" }), false);
  assert.equal(arKlartextnyckel({ namn: "X-Kanal", varde: "{{kanal}}" }), false);

  // En inklistrad konfiguration med klartextrubriker i två förfrågningar.
  const fs = forfragningarUrKonfig({
    requests: [
      { name: "a", method: "GET", url: "https://api.exempel.test/a", headers: { Authorization: "Bearer abc", Accept: "application/json" } },
      { name: "b", method: "GET", url: "https://api.exempel.test/b", headers: { Authorization: "Bearer abc", "X-Api-Key": "def" } }
    ]
  });
  assert.deepEqual(klartextnycklar(fs), [
    { forfragan: 0, rubrik: 0, namn: "Authorization" },
    { forfragan: 1, rubrik: 0, namn: "Authorization" },
    { forfragan: 1, rubrik: 1, namn: "X-Api-Key" }
  ]);
  // `token` är upptaget: nyckeln får nästa lediga namn. Samma värde ger samma nyckel; schemat (Bearer) står kvar.
  const ut = flyttaKlartextnycklar(fs, ["token"]);
  assert.deepEqual(ut.nycklar, { token_2: "abc", x_api_key: "def" });
  assert.deepEqual(ut.forfragningar[0].headers, [
    { namn: "Authorization", varde: "Bearer {{hemlighet.token_2}}" },
    { namn: "Accept", varde: "application/json" }
  ]);
  assert.deepEqual(ut.forfragningar[1].headers, [
    { namn: "Authorization", varde: "Bearer {{hemlighet.token_2}}" },
    { namn: "X-Api-Key", varde: "{{hemlighet.x_api_key}}" }
  ]);
  assert.deepEqual(klartextnycklar(ut.forfragningar), []);
  // Konfigen bär inte längre värdena, och de nya nycklarna täcker det den använder.
  const konfig = konfigUrForfragningar(ut.forfragningar).konfig;
  assert.ok(!JSON.stringify(konfig).includes("abc") && !JSON.stringify(konfig).includes("def"));
  assert.deepEqual(saknadeHemligheter("http", konfig, ["token", ...Object.keys(ut.nycklar)]), []);
});

test("dubblettnamnet känns igen också när backenden citerar med dubbla citattecken (namn med apostrof)", () => {
  assert.deepEqual(integrationsfel(`Det finns redan en integration som heter "Kim's butik".`, 409), {
    sv: "Det finns redan en integration som heter Kim's butik.",
    en: "There is already an integration called Kim's butik."
  });
});

test("varningen om nycklar i klartext: ental för en rubrik, flertal för flera, på båda språken", () => {
  const en = klartextvarning(["Authorization"]);
  assert.match(en.sv, /^Rubriken Authorization bär ett värde utan/);
  assert.match(en.en, /^The header Authorization has a value without/);
  const tva = klartextvarning(["Authorization", "X-Api-Key"]);
  assert.match(tva.sv, /^Rubrikerna Authorization och X-Api-Key bär värden utan/);
  assert.match(tva.sv, /Flytta dem till nycklarna/);
  assert.match(tva.en, /^The headers Authorization and X-Api-Key have values without/);
  assert.match(tva.en, /Move them to the keys/);
  const tre = klartextvarning(["Authorization", "X-Api-Key", "X-Token", "X-Api-Key"]);
  assert.match(tre.sv, /^Rubrikerna Authorization, X-Api-Key och X-Token bär/);
  assert.match(tre.en, /^The headers Authorization, X-Api-Key and X-Token have/);
  // Samma namn två gånger är en rubrik.
  assert.match(klartextvarning(["Authorization", "Authorization"]).sv, /^Rubriken Authorization bär/);
});
