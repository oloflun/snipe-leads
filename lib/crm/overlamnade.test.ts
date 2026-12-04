/**
 * Överlämnade samtal i Kundtjänst (steg 5.9, SU-101 till SU-104 och SU-211).
 * Kör: node --test lib/crm/overlamnade.test.ts
 *
 * Beteendet är portalens support-webb/components/vyer/ChattarVy.tsx, och
 * svarens form backendens (snajp-support/app/api/chattar.py,
 * app/agent/overlamning.py).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  MAX_SVAR,
  UPPDATERA_MS,
  antalVantar,
  avsandare,
  flode,
  kanalnamn,
  kundnamn,
  leveransbesked,
  leveransfelText,
  leveransvag,
  orsakstext,
  ratt,
  sammanfogaRader,
  samtalssvar,
  sorterade,
  svarHinder,
  svarsfel,
  vantar,
  type Chatt,
  type Chattrad
} from "./overlamnade.ts";

const chatt = (id: string, extra: Partial<Chatt> = {}): Chatt => ({
  customer_id: id,
  customer_name: "Kim Exempel",
  subject: "Leveransen",
  channel: "web",
  is_test: false,
  overlamnad_orsak: "kund_bad_om_manniska",
  orsak_text: "Kunden bad om att få prata med en människa.",
  overlamnad_at: "2026-12-02T09:00:00+00:00",
  updated_at: "2026-12-02T09:00:00+00:00",
  lage: "overlamnad",
  aktiv: true,
  ...extra
});

const rad = (id: string, author: Chattrad["author"], tid: string, content = "Hej"): Chattrad => ({ id, author, content, created_at: tid });

test("listan läses om var 10:e sekund, som portalen (SU-101); samtalet har pollningen i chatt.ts", () => {
  assert.equal(UPPDATERA_MS, 10_000);
});

test("kanalen: webbchatten har ingen etikett, de andra sitt namn (SU-101)", () => {
  assert.equal(kanalnamn("web"), null);
  assert.equal(kanalnamn(null), null);
  assert.equal(kanalnamn(undefined), null);
  assert.deepEqual(kanalnamn("whatsapp"), { sv: "WhatsApp", en: "WhatsApp" });
  assert.deepEqual(kanalnamn("messenger"), { sv: "Messenger", en: "Messenger" });
  assert.deepEqual(kanalnamn("slack"), { sv: "Slack", en: "Slack" });
  assert.deepEqual(kanalnamn("teams"), { sv: "Teams", en: "Teams" });
  assert.deepEqual(kanalnamn("email"), { sv: "E-post", en: "Email" });
  // En okänd kanal har ingen etikett: hellre ingen än ett internt kodord.
  assert.equal(kanalnamn("fax"), null);
});

test("kundens namn: utan namn, widgetens platshållare eller en sessionsadress är en besökare (SU-101)", () => {
  const besokare = { sv: "Webbesökare", en: "Web visitor" };
  assert.deepEqual(kundnamn(null), besokare);
  assert.deepEqual(kundnamn(""), besokare);
  assert.deepEqual(kundnamn("  "), besokare);
  assert.deepEqual(kundnamn("Webbesökare"), besokare);
  // Sessionsadressen är en hemlighet: den som känner den kan läsa samtalet.
  assert.deepEqual(kundnamn("ab12cd34@session.snajp.se"), besokare);
  assert.deepEqual(kundnamn("AB12@SESSION.SNAJP.SE"), besokare);
  assert.deepEqual(kundnamn("Testchatt"), { sv: "Testchatt", en: "Test chat" });
  assert.deepEqual(kundnamn("Kim Exempel"), { sv: "Kim Exempel", en: "Kim Exempel" });
});

test("orsaken: koden ger texten på båda språken, en okänd kod backendens text (SU-101, SU-102)", () => {
  assert.deepEqual(orsakstext("kund_bad_om_manniska", "x"), {
    sv: "Kunden bad om att få prata med en människa.",
    en: "The customer asked to talk to a person."
  });
  assert.equal(orsakstext("medarbetare_tog_over", null)?.en, "A team member took over the conversation.");
  // En kod vyn inte känner: backendens svenska text, och en engelsk reserv.
  const okand = orsakstext("ny_kod", "Något nytt hände.");
  assert.equal(okand?.sv, "Något nytt hände.");
  assert.equal(okand?.en, "Handed over to a person.");
  assert.equal(orsakstext(null, null), null);
  // Inga tankstreck i gränssnittets text (INV-UI-001).
  assert.equal(orsakstext("ny_kod", "Ett led — ett annat.")?.sv, "Ett led, ett annat.");
});

test("väntar eller vilande: backendens `aktiv` avgör (SU-101)", () => {
  assert.equal(vantar(chatt("a")), true);
  assert.equal(vantar(chatt("a", { aktiv: false })), false);
  // Utan fältet: väntar, som backenden räknar ett läge utan tidsstämpel.
  assert.equal(vantar(chatt("a", { aktiv: undefined })), true);
  assert.equal(antalVantar([chatt("a"), chatt("b", { aktiv: false }), chatt("c")]), 2);
  assert.equal(antalVantar([]), 0);
});

test("sorteringen: de som väntar först, sedan senast uppdaterade (SU-101)", () => {
  const lista = [
    chatt("vilande-ny", { aktiv: false, updated_at: "2026-12-02T12:00:00+00:00" }),
    chatt("vantar-gammal", { updated_at: "2026-12-01T08:00:00+00:00" }),
    chatt("vantar-ny", { updated_at: "2026-12-02T10:00:00+00:00" }),
    chatt("utan-tid", { updated_at: null })
  ];
  assert.deepEqual(
    sorterade(lista).map((c) => c.customer_id),
    ["vantar-ny", "vantar-gammal", "utan-tid", "vilande-ny"]
  );
  // Listan som kom in ändras inte.
  assert.equal(lista[0].customer_id, "vilande-ny");
});

test("avsändaren: kunden, supportagenten eller en medarbetare; en okänd är ingen (SU-102)", () => {
  assert.deepEqual(avsandare("customer"), { sv: "Kunden", en: "The customer" });
  assert.deepEqual(avsandare("agent"), { sv: "Supportagenten", en: "The support agent" });
  assert.deepEqual(avsandare("human"), { sv: "Medarbetare", en: "Team member" });
  // En avsändare vyn inte känner ritas som ett systeminlägg, aldrig som kunden.
  assert.equal(avsandare("system"), null);
  assert.equal(avsandare(""), null);
  assert.equal(avsandare(null), null);
  assert.equal(avsandare("constructor"), null);
});

test("svarets gränser: inte tomt, högst 4000 tecken (SU-103)", () => {
  assert.equal(MAX_SVAR, 4000);
  assert.equal(svarHinder(""), "tom");
  assert.equal(svarHinder("   \n "), "tom");
  assert.equal(svarHinder("Hej!"), null);
  assert.equal(svarHinder("a".repeat(4000)), null);
  // Mellanslagen runt texten räknas inte: backenden får den trimmad.
  assert.equal(svarHinder(`  ${"a".repeat(4000)}  `), null);
  assert.equal(svarHinder("a".repeat(4001)), "for_lang");
});

test("vad som får göras: läsrollen och kundbesöket svarar inte och lämnar inte tillbaka (SU-103, SU-104, SU-200)", () => {
  assert.deepEqual(ratt({ lasare: false, besok: false, lage: "overlamnad" }), { svara: true, aterlamna: true });
  // Ett samtal agenten äger: svaret tar över (SU-211), men det finns inget att lämna tillbaka.
  assert.deepEqual(ratt({ lasare: false, besok: false, lage: "agent" }), { svara: true, aterlamna: false });
  assert.deepEqual(ratt({ lasare: true, besok: false, lage: "overlamnad" }), { svara: false, aterlamna: false });
  // Ett medarbetarsvar under kundbesök hade nått kundens riktiga slutkund: backenden läser inte is_test här.
  assert.deepEqual(ratt({ lasare: false, besok: true, lage: "overlamnad" }), { svara: false, aterlamna: false });
});

test("sammanfogningen: nya meddelanden läggs till utan dubbletter, i tidsordning", () => {
  const nu = [rad("1", "customer", "2026-12-02T09:00:00Z"), rad("2", "agent", "2026-12-02T09:01:00Z")];
  // Medarbetarens eget svar ur POST-svaret står redan; pollningen bär det en gång till.
  const egen = rad("3", "human", "2026-12-02T09:05:00Z", "Vi kollar");
  const efterSvar = sammanfogaRader(nu, [egen]);
  assert.deepEqual(efterSvar.map((r) => r.id), ["1", "2", "3"]);
  const hamtat = [...nu, egen, rad("4", "customer", "2026-12-02T09:06:00Z")];
  const efterPoll = sammanfogaRader(efterSvar, hamtat);
  assert.deepEqual(efterPoll.map((r) => r.id), ["1", "2", "3", "4"]);
  // Samma hämtning en gång till ändrar ingenting.
  assert.deepEqual(sammanfogaRader(efterPoll, hamtat).map((r) => r.id), ["1", "2", "3", "4"]);
  // Ett meddelande som kom in i fel ordning hamnar på sin tid.
  const sent = sammanfogaRader(efterPoll, [rad("0", "customer", "2026-12-02T08:59:00Z")]);
  assert.equal(sent[0].id, "0");
  // Ett meddelande utan tid hamnar sist, och ordningen är stabil.
  const utanTid = sammanfogaRader([rad("a", "customer", "2026-12-02T09:00:00Z")], [{ id: "b", author: "agent", content: "x", created_at: null }]);
  assert.deepEqual(utanTid.map((r) => r.id), ["a", "b"]);
  // Den senare versionen av samma rad vinner (en rad som rättats hos backenden).
  const rattad = sammanfogaRader([rad("1", "customer", "2026-12-02T09:00:00Z", "gammal")], [rad("1", "customer", "2026-12-02T09:00:00Z", "ny")]);
  assert.equal(rattad[0].content, "ny");
});

test("flödet: överlämningen står där den hände, och bara i ett överlämnat samtal (SU-102)", () => {
  const rader = [
    rad("1", "customer", "2026-12-02T08:58:00Z"),
    rad("2", "agent", "2026-12-02T08:59:00Z"),
    rad("3", "customer", "2026-12-02T09:02:00Z")
  ];
  const f = flode(rader, { lage: "overlamnad", overlamnad_at: "2026-12-02T09:00:00Z" });
  assert.deepEqual(
    f.map((i) => (i.slag === "overlamning" ? "*" : i.rad.id)),
    ["1", "2", "*", "3"]
  );
  // Agentens samtal (SU-211, innan någon tagit över): ingen markering.
  assert.equal(flode(rader, { lage: "agent", overlamnad_at: null }).some((i) => i.slag === "overlamning"), false);
  // Utan tidpunkt: ingen markering, i stället för en på fel ställe.
  assert.equal(flode(rader, { lage: "overlamnad", overlamnad_at: null }).some((i) => i.slag === "overlamning"), false);
  // Överlämnat efter sista meddelandet: markeringen sist.
  const sist = flode(rader, { lage: "overlamnad", overlamnad_at: "2026-12-02T10:00:00Z" });
  assert.equal(sist[sist.length - 1].slag, "overlamning");
});

test("samtalet för pollningen: överlämnat så länge läget är det (SU-102)", () => {
  const meddelanden = [rad("1", "customer", "2026-12-02T09:00:00Z")];
  assert.deepEqual(samtalssvar({ samtal: { ...chatt("a"), lage: "overlamnad" }, meddelanden }), { overlamnad: true, meddelanden });
  // Lämnat tillbaka någon annanstans: pollningen slutar.
  assert.deepEqual(samtalssvar({ samtal: { ...chatt("a"), lage: "agent" }, meddelanden }), { overlamnad: false, meddelanden });
  assert.equal(samtalssvar(null), null);
  // En kropp utan listan är ingen lista.
  assert.deepEqual(samtalssvar({ samtal: chatt("a") } as never), { overlamnad: true, meddelanden: [] });
});

test("leveransvägen: webbchatten hämtar, fyra kanaler skickas, e-post och okända kanaler inte (SU-103)", () => {
  // leverans.leverera: ADAPTRAR har whatsapp, messenger, slack och teams; allt annat ger levererat null.
  assert.equal(leveransvag("web"), "chattfonster");
  assert.equal(leveransvag(null), "chattfonster");
  assert.equal(leveransvag(undefined), "chattfonster");
  for (const k of ["whatsapp", "messenger", "slack", "teams"]) assert.equal(leveransvag(k), "kanal");
  assert.equal(leveransvag("email"), "ingen");
  assert.equal(leveransvag("fax"), "ingen");
  // Ett samtal vars rad aldrig synts (agenten äger det): kanalen är okänd.
  assert.equal(leveransvag("web", false), "okand");
});

test("leveransen: beskedet säger sanningen för varje väg (SU-103)", () => {
  assert.deepEqual(leveransbesked({ levererat: null }, "web"), {
    ton: "ok",
    text: { sv: "Svaret står i kundens chattfönster.", en: "The reply shows in the customer's chat window." }
  });
  assert.equal(leveransbesked({}, null)?.ton, "ok");
  assert.deepEqual(leveransbesked({ levererat: true }, "whatsapp"), {
    ton: "ok",
    text: { sv: "Skickat till kunden i WhatsApp.", en: "Sent to the customer in WhatsApp." }
  });
  // E-post: backenden sparar svaret men skickar det inte (levererat null).
  const epost = leveransbesked({ levererat: null }, "email");
  assert.equal(epost.ton, "info");
  assert.equal(epost.text.sv, "Svaret är sparat i samtalet men skickades inte till kunden. Svara kunden från er e-post.");
  assert.equal(epost.text.en, "The reply is saved in the conversation but was not sent to the customer. Reply to the customer from your email.");
  assert.equal(leveransbesked({ levererat: null }, "fax").ton, "info");
  // Okänd kanal: ingen gissning om chattfönstret.
  const okand = leveransbesked({ levererat: null }, null, false);
  assert.equal(okand.ton, "info");
  assert.match(okand.text.sv, /^Svaret är sparat i samtalet\./);
  // Leveransfelet: den svenska meningen som den står, den kända på engelska.
  const fel = leveransbesked(
    {
      levererat: false,
      leveransfel: "Det har gått mer än 24 timmar sedan kundens senaste meddelande. WhatsApp tillåter då bara godkända mallmeddelanden, inte fritt svar."
    },
    "whatsapp"
  );
  assert.equal(fel.ton, "fel");
  assert.equal(
    fel.text.sv,
    "Svaret är sparat men nådde inte kunden i WhatsApp. Det har gått mer än 24 timmar sedan kundens senaste meddelande. WhatsApp tillåter då bara godkända mallmeddelanden, inte fritt svar."
  );
  assert.equal(
    fel.text.en,
    "The reply is saved but did not reach the customer in WhatsApp. More than 24 hours have passed since the customer's latest message. WhatsApp then only allows approved template messages, not a free reply."
  );
  // Ett okänt fel: kanalen avvisade svaret, på engelska.
  const okantFel = leveransbesked({ levererat: false, leveransfel: "Något helt nytt." }, "teams");
  assert.equal(okantFel.text.en, "The reply is saved but did not reach the customer in Teams. The channel turned the reply down.");
  assert.equal(leveransbesked({ levererat: false }, "slack").text.en, "The reply is saved but did not reach the customer in Slack.");
  assert.equal(leveransbesked({ levererat: true }, "fax").text.sv, "Skickat till kunden i kundens kanal.");
});

test("kanaladaptrarnas felmeningar får engelska (kanaler/meta.py, slack.py, teams.py, leverans.py)", () => {
  assert.equal(leveransfelText("Messenger tillåter inte svar så långt efter kundens senaste meddelande.").en, "Messenger does not allow a reply this long after the customer's latest message.");
  assert.equal(leveransfelText("Boten är inte medlem i kanalen.").en, "The bot is not a member of the channel.");
  assert.equal(leveransfelText("Teams nekade boten att skriva i konversationen.").en, "Teams refused to let the bot write in the conversation.");
  assert.equal(
    leveransfelText("Kunden har ingen aktiv whatsapp-anslutning att svara i. Är kanalen avstängd eller borttagen?").en,
    "The customer has no active whatsapp connection to reply in. Is the channel turned off or removed?"
  );
  assert.equal(leveransfelText("Slack avvisade anropet (fatal_error).").en, "Slack rejected the call (fatal_error).");
  assert.equal(leveransfelText("Meta svarade 500: Internal").en, "Meta answered 500: Internal");
  assert.equal(leveransfelText("Teams gick inte att nå (ConnectError).").en, "Teams could not be reached (ConnectError).");
  assert.equal(leveransfelText("Okänt.").en, "The channel turned the reply down.");
  // Inga tankstreck (INV-UI-001).
  assert.equal(leveransfelText("Ett — två").sv, "Ett, två");
});

test("backendens kända fel får engelska, ett okänt står som det kom (SU-211)", () => {
  assert.deepEqual(svarsfel("Svaret är tomt."), { sv: "Svaret är tomt.", en: "The reply is empty." });
  assert.equal(svarsfel("Kunden har inget samtal att svara i.").en, "The customer has no conversation to reply in.");
  assert.equal(svarsfel("Det överlämnade ärendet finns inte längre.").en, "The handed-over case no longer exists.");
  assert.equal(svarsfel("Samtalet finns inte.").en, "The conversation does not exist.");
  // Ett id som inte är ett id (kraev_uuid i deps.py): 404 med den meningen.
  assert.equal(svarsfel("Kunden finns inte.").en, "The customer does not exist.");
  assert.deepEqual(svarsfel("Något annat."), { sv: "Något annat.", en: "Something went wrong. Try again in a moment." });
});
