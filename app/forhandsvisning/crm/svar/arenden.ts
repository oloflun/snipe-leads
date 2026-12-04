/**
 * Förhandsvisningens svar för Kundtjänstens ärenden (steg 5.7), i backendens form
 * (snajp-support/app/api/inbox.py och drafts.py, storage._email_summary):
 *
 * - `GET /inbox?limit&q&status&category&is_test&klass` → `{ emails, category_counts, status_counts, visar_test_i_arenden }`.
 *   Utan statusfilter syns inte larm, leads eller dolda; utan `is_test` döljs testmailen hos en riktig kund.
 * - `GET /inbox/{id}` → mejlet med `classification`, `draft`, `attachments`, `decisions`; 404 "Mejlet finns inte.".
 * - `POST /inbox/{id}/takeover` → `{ status }`; `/hanterad` `{ hanterad }` → `{ email_id, hanterad_at }`;
 *   `/befordra` → `{ email, andrad }`; `/klassa` `{ klass }` → `{ email }` (startar ingen bearbetning);
 *   `/processa-om` → `{ email_id, action, ... }` för Fel och Ny, annars 409 (kedjan körs medan anropet väntar).
 * - `POST /inbox/sortera` `{ email_ids, tillampa }` → `{ jev, tillampat, forslag }`. Bulkläget `{ status, tillampa }`
 *   (Sortera bort utskick, SU-032): alla mejl i statusen, högst 200, bara reglerna (`jev: "off"`).
 *
 * Bland de eskalerade står två utskick som reglerna flyttar till Dolda (en avisering och ett
 * nyhetsbrev), och i Att hantera Snajps larm, tre med samma ämne (SU-042).
 * - `POST /inbox/mock` `{ category?, antal? }` → `{ ingested, removed, kb_seeded, kb_tom, category, processing, email_ids }`.
 * - `POST /inbox/sync`: svaras av svar/support.ts (inkorgarna); de hämtade mejlen läggs in här, nya.
 * - `POST /drafts/{id}/approve` `{ edited_content? }` → `{ status, edited, content }`, 409 "Utkastet är redan …";
 *   `/reject` → `{ status }`; `/omformulera` `{ lage, content }` → `{ content, lage }`, 429 när dygnsbudgeten är slut.
 *
 * Nya mejl (testmail, synk) står som Ny tills "agenten" läst dem några sekunder senare, då de får
 * klassning och utkast, så att förloppet i vyn går att följa.
 *
 * Lägen i adressen, för bilderna: `?arenden=tom` (inga ärenden), `?arenden=fel` (listan går inte att hämta),
 * `?arenden=nere` (proxyn: tjänsten nås inte), `?arenden=ej_aktiverad` (arbetsytan aktiveras),
 * `?testkonto=1` (testmailen står bland Ärenden), `?sandning=fel` (Godkänn: sändningen faller, 502),
 * `?budget=slut` (Skriv om: 429), `?omkorning=fel` (Försök igen: bearbetningen faller igen). `?inkorgar=tom` (ingen inkorg kopplad) läser svar/support.ts.
 *
 * Allt är påhittat (Exempelbolaget AB:s kunder, domänen .test), märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { svaraSupport } from "./support";

type Klassning = {
  category: string;
  priority: string;
  sentiment: number | null;
  confidence: number;
  escalate: boolean;
  escalation_reason: string | null;
  reasoning: string;
  kb_sources: { title: string; similarity: number }[];
  offertforfragan?: boolean;
  utbildningsintresse?: boolean;
};
type Utkast = { id: string; content: string; status: string; auto: boolean; confidence: number };
type Beslut = { event: string; detail: Record<string, unknown>; created_at: string };
type Rad = {
  id: string;
  from_email: string;
  from_name: string | null;
  subject: string;
  body_text: string;
  received_at: string;
  status: string;
  classification: Klassning | null;
  draft: Utkast | null;
  is_test: boolean;
  hanterad_at: string | null;
  klass: string | null;
  klass_kalla: string | null;
  last_i_brevladan?: boolean;
  besvarat_i_brevladan?: boolean;
  attachments: { id: string; filename: string; content_type: string; data_url: string | null; is_image: boolean }[];
  decisions: Beslut[];
  /** Påhittat: när agenten är klar med ett nytt mejl, och vad det blir. */
  klar?: { at: number; status: string; classification: Klassning; draft: Utkast | null };
  mock?: boolean;
};

const nu = Date.now();
const iso = (minuter: number) => new Date(nu - minuter * 6e4).toISOString();
const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 240) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
const detalj = (text: string, status: number) => json({ detail: text }, status);
/** Testlägena i adressen. Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

// En liten bild (en ritad laddare) som bildbilaga, som backendens data-URL.
const BILD =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' width='160' height='120' viewBox='0 0 160 120'><rect width='160' height='120' fill='silver'/><rect x='52' y='30' width='56' height='60' rx='8' fill='white'/><rect x='70' y='14' width='6' height='18' fill='gray'/><rect x='84' y='14' width='6' height='18' fill='gray'/></svg>"
  );

const klass = (category: string, confidence: number, extra: Partial<Klassning> = {}): Klassning => ({
  category,
  priority: "normal",
  sentiment: 0.55,
  confidence,
  escalate: false,
  escalation_reason: null,
  reasoning: "",
  kb_sources: [],
  ...extra
});
const beslut = (event: string, minuter: number, detail: Record<string, unknown> = {}): Beslut => ({ event, detail, created_at: iso(minuter) });

let utkastnr = 100;
const nyttUtkast = (content: string, confidence: number, status = "pending"): Utkast => ({ id: `u${++utkastnr}`, content, status, auto: status === "auto_sent", confidence });

const RADER: Rad[] = [
  {
    id: "a1",
    from_email: "alva.exempel@kund.test",
    from_name: "Alva Exempel",
    subject: "Var är min beställning?",
    body_text: "Hej!\n\nJag beställde en vattenkokare för en vecka sedan (order 4471) men har inte fått något spårningsnummer. Kan ni kolla var den är?\n\nTack,\nAlva",
    received_at: iso(18),
    status: "awaiting_approval",
    classification: klass("orderstatus", 0.91, {
      sentiment: 0.48,
      reasoning: "Kunden frågar efter en orders läge och saknar spårningsnummer. Orderstatus enligt kunskapsbasen.",
      kb_sources: [{ title: "Leveranstider", similarity: 0.82 }, { title: "Spåra din order", similarity: 0.77 }]
    }),
    draft: {
      id: "u1",
      content:
        "Hej Alva!\n\nTack för att du hör av dig. Order 4471 skickades i går och spårningsnumret kommer i ett separat mejl inom ett dygn. Leveransen tar normalt 2 till 4 vardagar.\n\nHör av dig om den inte kommit fram på måndag, så tittar vi på det direkt.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "pending",
      auto: false,
      confidence: 0.86
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 18), beslut("classified", 17, { reasoning: "Orderstatus, säkerhet 0,91." }), beslut("draft_created", 17, { why_not_auto: "Orderstatus står på Utkast i reglerna." })]
  },
  {
    id: "a2",
    from_email: "nils.prov@kund.test",
    from_name: "Nils Prov",
    subject: "Fel storlek, vill byta",
    body_text: "Hej, skorna jag fick är en storlek för små. Jag har använt dem en gång inomhus. Går det att byta mot 43?\n\nMvh Nils",
    received_at: iso(52),
    status: "escalated",
    classification: klass("retur_reklamation", 0.78, {
      sentiment: 0.24,
      escalate: true,
      escalation_reason: "Varan är använd. Reklamationer och byten av använda varor går alltid till en människa.",
      reasoning: "Byte av vara, kunden har använt den.",
      kb_sources: [{ title: "Byten och returer", similarity: 0.74 }]
    }),
    draft: {
      id: "u2",
      content:
        "Hej Nils!\n\nTack för ditt mejl. Ett byte av en använd vara behöver en kollega titta på, så jag har lämnat ärendet vidare. Du får svar inom en vardag.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "pending",
      auto: false,
      confidence: 0.46
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "jev",
    attachments: [],
    decisions: [beslut("received", 52), beslut("classified", 51), beslut("escalated", 51, { reason: "Varan är använd." }), beslut("draft_created", 51)]
  },
  {
    id: "a3",
    from_email: "kim.exempel@kund.test",
    from_name: "Kim Exempel",
    subject: "Garantin på laddaren",
    body_text: "Hej!\n\nLaddaren slutade fungera efter fyra månader. Bild bifogad. Gäller garantin?\n\nKim",
    received_at: iso(95),
    status: "awaiting_approval",
    classification: klass("garanti", 0.88, { reasoning: "Fel på produkt inom garantitiden.", kb_sources: [{ title: "Garanti och reklamation", similarity: 0.8 }] }),
    draft: {
      id: "u3",
      content:
        "Hej Kim!\n\nTråkigt att laddaren slutat fungera. Den har två års garanti, så du får en ny. Svara gärna med ditt ordernummer, så skickar vi en ersättare redan i dag.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "pending",
      auto: false,
      confidence: 0.81
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    last_i_brevladan: true,
    attachments: [{ id: "b1", filename: "laddare.jpg", content_type: "image/jpeg", data_url: BILD, is_image: true }],
    decisions: [beslut("received", 95), beslut("last_i_brevladan", 95), beslut("classified", 94), beslut("draft_created", 94, { why_not_auto: "Mejlet var öppnat i brevlådan." })]
  },
  {
    id: "a4",
    from_email: "inkop@larmbolaget.test",
    from_name: "Larmbolaget i Exempelstad",
    subject: "Offert på utbildning för 12 personer",
    body_text: "Hej,\n\nVi vill utbilda tolv tekniker i ert system under våren. Kan ni skicka en offert på en heldag på plats hos oss?\n\nHälsningar\nInköp, Larmbolaget",
    received_at: iso(160),
    status: "awaiting_approval",
    classification: klass("utbildning", 0.84, {
      sentiment: 0.7,
      offertforfragan: true,
      utbildningsintresse: true,
      reasoning: "Förfrågan om en utbildning på plats, med begäran om pris.",
      kb_sources: [{ title: "Utbildningar", similarity: 0.71 }]
    }),
    draft: {
      id: "u4",
      content:
        "Hej!\n\nTack för förfrågan. En heldag på plats för upp till femton deltagare går bra under våren. Vi återkommer med en offert i morgon, och föreslår gärna två datum i den.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "pending",
      auto: false,
      confidence: 0.77
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 160), beslut("classified", 159), beslut("draft_created", 159)]
  },
  {
    id: "a5",
    from_email: "eva.prov@kund.test",
    from_name: "Eva Prov",
    subject: "Faktura saknas",
    body_text: "Hej, jag har inte fått någon faktura på min senaste beställning. Kan ni skicka den igen?",
    received_at: iso(300),
    status: "sent",
    classification: klass("betalning", 0.93, { reasoning: "Kunden saknar en faktura.", kb_sources: [{ title: "Fakturor och betalning", similarity: 0.86 }] }),
    draft: {
      id: "u5",
      content: "Hej Eva!\n\nJag har skickat fakturan igen till din mejladress. Den ska ha kommit inom några minuter.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "approved",
      auto: false,
      confidence: 0.9
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 300), beslut("classified", 299), beslut("draft_created", 299), beslut("approved_and_sent", 280, { edited: false, note: "Skickat via SMTP." })]
  },
  {
    id: "a6",
    from_email: "johan.exempel@kund.test",
    from_name: "Johan Exempel",
    subject: "Leveranstid till Kiruna",
    body_text: "Hur lång tid tar en leverans till Kiruna?",
    received_at: iso(420),
    status: "auto_sent",
    classification: klass("leverans", 0.95, { sentiment: 0.62, reasoning: "Fråga om leveranstid.", kb_sources: [{ title: "Leveranstider", similarity: 0.9 }] }),
    draft: {
      id: "u6",
      content: "Hej Johan!\n\nTill Kiruna tar leveransen normalt 3 till 5 vardagar.\n\nVänliga hälsningar\nExempelbolagets kundtjänst",
      status: "auto_sent",
      auto: true,
      confidence: 0.94
    },
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 420), beslut("classified", 419), beslut("auto_sent", 419, { note: "Leverans står på Auto i reglerna." })]
  },
  {
    id: "a7",
    from_email: "sara.prov@kund.test",
    from_name: "Sara Prov",
    subject: "Kan inte logga in i appen",
    body_text: "Appen säger fel lösenord fast jag har bytt det två gånger.",
    received_at: iso(640),
    status: "failed",
    classification: null,
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: null,
    klass_kalla: null,
    attachments: [],
    decisions: [beslut("received", 640), beslut("failed", 639, { reason: "Modellen svarade inte i tid." })]
  },
  {
    id: "a8",
    from_email: "ola.exempel@kund.test",
    from_name: "Ola Exempel",
    subject: "Tack för hjälpen!",
    body_text: "Allt löste sig, tack för snabbt svar i telefon.",
    received_at: iso(1500),
    status: "taken_over",
    classification: klass("ovrigt", 0.7, { sentiment: 0.9, reasoning: "Tack, inget att besvara." }),
    draft: null,
    is_test: false,
    hanterad_at: iso(1440),
    klass: "support",
    klass_kalla: "standard",
    attachments: [],
    decisions: [beslut("received", 1500), beslut("classified", 1499), beslut("taken_over", 1450, { by: "human", note: "Manuellt övertaget i dashboarden." }), beslut("hanterad", 1440, { by: "human" })]
  },
  // Testmail: hos en riktig kund i fliken Testmail, hos ett testkonto bland Ärenden.
  {
    id: "t1",
    from_email: "testkund1@exempel.test",
    from_name: "Testkund Ett",
    subject: "Hur returnerar jag en vara?",
    body_text: "Hej! Jag vill returnera en tröja jag köpte förra veckan. Hur gör jag?",
    received_at: iso(30),
    status: "awaiting_approval",
    classification: klass("retur_reklamation", 0.89, { reasoning: "Fråga om returrätt.", kb_sources: [{ title: "Byten och returer", similarity: 0.83 }] }),
    draft: nyttUtkast("Hej!\n\nDu har 30 dagars öppet köp. Fyll i returlappen i paketet och lämna det hos ett ombud.\n\nVänliga hälsningar\nExempelbolagets kundtjänst", 0.84),
    is_test: true,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 30), beslut("classified", 29), beslut("draft_created", 29)],
    mock: true
  },
  {
    id: "t2",
    from_email: "testkund2@exempel.test",
    from_name: "Testkund Två",
    subject: "Betalade två gånger",
    body_text: "Det har dragits pengar två gånger för samma order.",
    received_at: iso(34),
    status: "escalated",
    classification: klass("betalning", 0.81, { sentiment: 0.2, escalate: true, escalation_reason: "Betalning står på Eskalera i reglerna.", reasoning: "Dubbeldragning." }),
    draft: null,
    is_test: true,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 34), beslut("classified", 33), beslut("escalated", 33, { reason: "Betalning står på Eskalera i reglerna." })],
    mock: true
  },
  // Utskick som hamnat bland de eskalerade: Sortera bort utskick flyttar dem till Dolda (SU-032).
  {
    id: "e1",
    from_email: "noreply@fraktbolaget.test",
    from_name: "Fraktbolaget",
    subject: "Avisering: ditt paket är på väg",
    body_text: "Ditt paket med sändningsnummer 00012345 lämnas hos ombudet i morgon. Svara inte på det här mejlet.",
    received_at: iso(70),
    status: "escalated",
    classification: klass("leverans", 0.42, { sentiment: 0.5, escalate: true, escalation_reason: "Inget i kunskapsbasen svarar på mejlet.", reasoning: "Låg säkerhet." }),
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "standard",
    attachments: [],
    decisions: [beslut("received", 70), beslut("classified", 69), beslut("escalated", 69, { reason: "Inget i kunskapsbasen svarar på mejlet." })]
  },
  {
    id: "e2",
    from_email: "nyhetsbrev@grossisten.test",
    from_name: "Grossisten",
    subject: "Nyhetsbrev: decemberkampanjen",
    body_text: "Se decembers erbjudanden för återförsäljare. Avregistrera dig längst ned.",
    received_at: iso(130),
    status: "escalated",
    classification: klass("ovrigt", 0.38, { sentiment: 0.6, escalate: true, escalation_reason: "Inget i kunskapsbasen svarar på mejlet.", reasoning: "Låg säkerhet." }),
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "support",
    klass_kalla: "standard",
    attachments: [],
    decisions: [beslut("received", 130), beslut("classified", 129), beslut("escalated", 129, { reason: "Inget i kunskapsbasen svarar på mejlet." })]
  },
  // Att hantera: Snajps egna larm, tre med samma ämne (SU-042). Ingen klassning, inget utkast.
  ...[12, 95, 260].map(
    (minuter, i): Rad => ({
      id: `h${i + 1}`,
      from_email: "larm@snajp.test",
      from_name: "Snajp",
      subject: "[PRIORITERAT] Ett ärende väntar på en människa",
      body_text: `Det här mejlet kommer från Snajp.\n\nSupportagenten lämnade över ett ärende för en stund sedan. Öppna Ärenden i Snajp för att svara kunden.`,
      received_at: iso(minuter),
      status: "att_hantera",
      classification: null,
      draft: null,
      is_test: false,
      hanterad_at: i === 2 ? iso(200) : null,
      klass: null,
      klass_kalla: null,
      attachments: [],
      decisions: [beslut("received", minuter), beslut("notis", minuter, { note: "Eskaleringslarm från Snajp, till Att hantera, inget utkast." })]
    })
  ),
  {
    id: "h4",
    from_email: "larm@snajp.test",
    from_name: "Snajp",
    subject: "[PRIORITERAT] Inkorgen kunde inte synkas",
    body_text: "Det här mejlet kommer från Snajp.\n\nInkorgen kunde inte läsas vid senaste synken. Kontrollera lösenordet under Inställningar, Inkorgar.",
    received_at: iso(40),
    status: "att_hantera",
    classification: null,
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: null,
    klass_kalla: null,
    attachments: [],
    decisions: [beslut("received", 40), beslut("notis", 40, { note: "Eskaleringslarm från Snajp, till Att hantera, inget utkast." })]
  },
  // Att hantera: ett kontomejl (planen 2026-12-04, del C). En leverantör skriver om
  // kundens eget konto: hög prioritet, inget utkast, skälet på raden.
  {
    id: "h5",
    from_email: "noreply@molnleverantor.test",
    from_name: "Molnleverantören",
    subject: "Er provperiod går ut imorgon",
    body_text:
      "Hej!\n\nEr provperiod hos Molnleverantören går ut imorgon. Välj ett paket för att behålla era data.\n\nVänliga hälsningar\nMolnleverantören (exempel)",
    received_at: iso(25),
    status: "att_hantera",
    classification: klass("betalning", 1, {
      priority: "high",
      sentiment: null,
      escalate: true,
      escalation_reason: "Rör ert konto hos en leverantör.",
      reasoning: "Rör ert konto hos en leverantör."
    }),
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "kontomejl",
    klass_kalla: "regel",
    attachments: [],
    decisions: [
      beslut("received", 25),
      beslut("klassning", 25, { klass: "kontomejl", kalla: "regel" }),
      beslut("kontomejl", 25, { reason: "Rör ert konto hos en leverantör.", note: "Till Att hantera med hög prioritet, inget utkast." })
    ]
  },
  // Dolda: det klassningen sorterade bort.
  {
    id: "d1",
    from_email: "nyhetsbrev@leverantor.test",
    from_name: "Leverantören",
    subject: "Nyhetsbrev: höstens nyheter",
    body_text: "Läs om höstens nyheter i vårt sortiment.",
    received_at: iso(200),
    status: "ej_relaterat",
    classification: null,
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "ej_relaterat",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 200), beslut("klassning", 200, { klass: "ej_relaterat", kalla: "regel" })]
  },
  {
    id: "d2",
    from_email: "noreply@molntjanst.test",
    from_name: "Molntjänsten",
    subject: "Din faktura för november",
    body_text: "Din faktura finns nu i kontrollpanelen.",
    received_at: iso(900),
    status: "ej_relaterat",
    classification: null,
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "ej_relaterat",
    klass_kalla: "regel",
    attachments: [],
    decisions: [beslut("received", 900), beslut("klassning", 900, { klass: "ej_relaterat", kalla: "regel" })]
  },
  {
    id: "d3",
    from_email: "maria.exempel@kund.test",
    from_name: "Maria Exempel",
    subject: "Fråga om reservdel",
    body_text: "Hej, säljer ni locket till vattenkokaren separat?",
    received_at: iso(1100),
    status: "ej_relaterat",
    classification: null,
    draft: null,
    is_test: false,
    hanterad_at: null,
    klass: "ej_relaterat",
    klass_kalla: "jev",
    attachments: [],
    decisions: [beslut("received", 1100), beslut("klassning", 1100, { klass: "ej_relaterat", kalla: "jev" })]
  }
];

// ---------------------------------------------------------------------------
// Nya mejl som agenten läser några sekunder senare
// ---------------------------------------------------------------------------

const MALLAR: { subject: string; body: string; category: string; svar: string; eskalera?: string }[] = [
  { subject: "När kommer mitt paket?", body: "Hej! Jag har väntat i fem dagar på mitt paket. Var är det?", category: "orderstatus", svar: "Hej!\n\nDitt paket är på väg och levereras inom två vardagar.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" },
  { subject: "Trasig vara vid leverans", body: "Lådan var krossad och glaset trasigt.", category: "retur_reklamation", svar: "", eskalera: "Skadad vara går alltid till en människa." },
  { subject: "Kan jag ändra min adress?", body: "Jag har flyttat. Kan ni ändra leveransadressen på order 5120?", category: "leverans", svar: "Hej!\n\nVi har ändrat leveransadressen på order 5120.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" },
  { subject: "Faktura till fel företag", body: "Fakturan har fel företagsnamn. Kan ni skicka en ny?", category: "betalning", svar: "", eskalera: "Betalning står på Eskalera i reglerna." },
  { subject: "Hur länge gäller garantin?", body: "Hur många års garanti har mixern?", category: "garanti", svar: "Hej!\n\nMixern har två års garanti från köpdagen.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" },
  { subject: "Appen kraschar", body: "Appen stängs när jag öppnar kvittona.", category: "teknisk_support", svar: "Hej!\n\nUppdatera appen till senaste versionen, så ska det fungera igen.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" },
  { subject: "Kurs för nyanställda", body: "Har ni någon introduktionskurs för nya användare?", category: "utbildning", svar: "Hej!\n\nVi har en introduktion på en timme varje tisdag. Anmälan sker på vår webbplats.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" },
  { subject: "Öppettider i jul", body: "Har ni öppet mellan jul och nyår?", category: "ovrigt", svar: "Hej!\n\nKundtjänsten har öppet vardagar mellan jul och nyår, 9 till 15.\n\nVänliga hälsningar\nExempelbolagets kundtjänst" }
];
let nyttnr = 0;

function nyttMejl(mall: (typeof MALLAR)[number], test: boolean, fordrojning: number): Rad {
  const n = ++nyttnr;
  const klar = Date.now() + fordrojning;
  const c = klass(mall.category, mall.eskalera ? 0.79 : 0.87, {
    escalate: Boolean(mall.eskalera),
    escalation_reason: mall.eskalera ?? null,
    reasoning: mall.eskalera ? "Ärendet kräver en människa." : "Svar finns i kunskapsbasen.",
    kb_sources: mall.eskalera ? [] : [{ title: "Vanliga frågor", similarity: 0.78 }]
  });
  return {
    id: `n${n}`,
    from_email: `kund${n + 10}@exempel.test`,
    from_name: `Exempelkund ${n}`,
    subject: mall.subject,
    body_text: mall.body,
    received_at: new Date().toISOString(),
    status: "new",
    classification: null,
    draft: null,
    is_test: test,
    hanterad_at: null,
    klass: null,
    klass_kalla: null,
    attachments: [],
    decisions: [{ event: "received", detail: {}, created_at: new Date().toISOString() }],
    klar: { at: klar, status: mall.eskalera ? "escalated" : "awaiting_approval", classification: c, draft: mall.eskalera ? null : nyttUtkast(mall.svar, 0.83) },
    mock: test
  };
}

/** Agenten blir klar med mejl vars tid har kommit: klassning, utkast och beslutslogg. */
function mogna() {
  const t = Date.now();
  for (const r of RADER) {
    if (!r.klar) continue;
    if (t >= r.klar.at - 1500 && r.status === "new") r.status = "processing";
    if (t < r.klar.at) continue;
    const k = r.klar;
    r.klar = undefined;
    r.status = k.status;
    r.classification = k.classification;
    r.draft = k.draft;
    r.klass = "support";
    r.klass_kalla = "regel";
    const nar = new Date().toISOString();
    r.decisions.push({ event: "classified", detail: {}, created_at: nar });
    if (k.status === "escalated") r.decisions.push({ event: "escalated", detail: { reason: k.classification.escalation_reason }, created_at: nar });
    if (k.draft) r.decisions.push({ event: "draft_created", detail: {}, created_at: nar });
  }
}

// ---------------------------------------------------------------------------
// Listan och detaljen
// ---------------------------------------------------------------------------

const sammanfattning = (r: Rad) => {
  const { attachments, decisions, klar, mock, ...rest } = r;
  void decisions;
  void klar;
  void mock;
  return { ...rest, attachment_count: attachments.length, has_image: attachments.some((a) => a.is_image) };
};

function lista(url: URL): Response {
  if (lage("arenden") === "fel") return detalj("Inkorgen gick inte att hämta just nu.", 503);
  if (lage("arenden") === "nere") return json({ offline: true, error: "Assistenten har svårt att nå sin motor just nu." }, 503);
  if (lage("arenden") === "ej_aktiverad") return json({ error: "Arbetsytan är inte aktiverad ännu.", kod: "ej_aktiverad" }, 409);
  mogna();
  const visar = lage("testkonto") === "1";
  const p = url.searchParams;
  const status = p.get("status");
  const category = p.get("category");
  const q = (p.get("q") ?? "").trim().toLowerCase();
  const klassParam = p.get("klass");
  const isTestParam = p.get("is_test");
  const isTest = isTestParam == null ? (visar ? null : false) : isTestParam === "true";
  const limit = Math.min(200, Math.max(1, Number(p.get("limit") ?? 50)));
  const rader = (lage("arenden") === "tom" ? [] : RADER)
    .filter((r) => isTest == null || r.is_test === isTest)
    .filter((r) => (status ? r.status === status : !["att_hantera"].includes(r.status)))
    .filter((r) => (klassParam != null ? r.klass === klassParam : status ? true : !["lead", "ej_relaterat"].includes(r.status)))
    .filter((r) => !category || r.classification?.category === category)
    .filter((r) => !q || `${r.subject} ${r.body_text} ${r.from_email} ${r.from_name ?? ""}`.toLowerCase().includes(q))
    .sort((a, b) => b.received_at.localeCompare(a.received_at))
    .slice(0, limit);
  const counts: Record<string, number> = {};
  const statusar: Record<string, number> = {};
  for (const r of rader) {
    if (r.classification) counts[r.classification.category] = (counts[r.classification.category] ?? 0) + 1;
    statusar[r.status] = (statusar[r.status] ?? 0) + 1;
  }
  return json({ emails: rader.map(sammanfattning), category_counts: counts, status_counts: statusar, visar_test_i_arenden: visar });
}

const hitta = (id: string) => RADER.find((r) => r.id === decodeURIComponent(id));
const STATUS_SVENSKA: Record<string, string> = { approved: "godkänt", rejected: "avvisat", sent: "skickat", auto_sent: "autoskickat", pending: "väntande" };
const logga = (r: Rad, event: string, detail: Record<string, unknown> = {}) => r.decisions.push({ event, detail, created_at: new Date().toISOString() });

/** Omskrivningen i en riktning, som backenden skulle svara (påhittad, ingen modell körs). */
function omformulera(lage: string, text: string): string {
  const stycken = text.split(/\n\s*\n/).filter(Boolean);
  if (lage === "kortare") return [stycken[0], stycken[1], stycken[stycken.length - 1]].filter((s, i, a) => s && a.indexOf(s) === i).join("\n\n");
  if (lage === "personligare") return text.replace(/^Hej[^\n]*/, (m) => `${m}\n\nVad roligt att du hör av dig, och tack för att du tog dig tid att skriva.`);
  return text.replace(/Tack för att du hör av dig\.|Tack för ditt mejl\./, "Tack för ditt mejl, och för att du var så tydlig med vad som hänt.");
}

/** Svarar på ärendenas vägar, och `null` för allt annat (leadsinkorgen och inkorgarna svarar på sina egna). */
export function svaraArenden(url: URL, init?: RequestInit): Promise<Response> | null {
  if (!url.pathname.startsWith("/api/snajp-support/")) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();

  if (v === "/inbox" && metod === "GET") {
    if (url.searchParams.get("klass") === "lead") return null;
    // Också översikternas korta listor (`?limit=6`, `?status=awaiting_approval`): samma ärenden, så att raderna där öppnar rätt ärende här.
    return vanta(() => lista(url));
  }
  if (v === "/inbox/sync" && metod === "POST") {
    // Inkorgarna svarar svar/support.ts; de hämtade mejlen läggs här, nya, och agenten läser dem strax.
    const svar = svaraSupport(url, init);
    if (!svar) return null;
    return svar.then(async (r) => {
      const s = (await r.clone().json().catch(() => null)) as { fetched?: number } | null;
      for (let i = 0; i < (s?.fetched ?? 0); i++) RADER.push(nyttMejl(MALLAR[(nyttnr + i) % MALLAR.length], false, 3500 + i * 1800));
      return r;
    });
  }
  if (v === "/inbox/mock" && metod === "POST") {
    return vanta(() => {
      const kategori = typeof kropp.category === "string" && kropp.category ? kropp.category : null;
      const antal = Math.max(1, Math.min(Number(kropp.antal ?? 8) || 8, 10));
      const fore = RADER.length;
      for (let i = RADER.length - 1; i >= 0; i--) {
        const r = RADER[i];
        if (r.mock && (!kategori || r.classification?.category === kategori || r.klar?.classification.category === kategori)) RADER.splice(i, 1);
      }
      const borttagna = fore - RADER.length;
      const mallar = kategori ? MALLAR.filter((m) => m.category === kategori) : MALLAR;
      const nya = Array.from({ length: kategori ? Math.min(antal, Math.max(1, mallar.length)) : antal }, (_, i) => nyttMejl(mallar[i % mallar.length] ?? MALLAR[0], true, 3000 + i * 1200));
      RADER.push(...nya);
      return json({ ingested: nya.length, removed: borttagna, kb_seeded: 0, kb_tom: false, category: kategori, processing: true, email_ids: nya.map((r) => r.id) }, 201);
    }, 700);
  }
  if (v === "/inbox/sortera" && metod === "POST") {
    return vanta(() => {
      const valda = Array.isArray(kropp.email_ids) ? (kropp.email_ids as string[]) : [];
      if (valda.length > 25) return json({ detail: [{ loc: ["body", "email_ids"], type: "too_long", msg: "List should have at most 25 items" }] }, 422);
      // Bulkläget (SorteraRequest.status): alla mejl i statusen, högst 200, och bara reglerna.
      const bulk = kropp.status === "escalated" || kropp.status === "awaiting_approval" ? (kropp.status as string) : null;
      if (kropp.status != null && !bulk) return json({ detail: [{ loc: ["body", "status"], type: "literal_error", msg: "Input should be 'escalated' or 'awaiting_approval'" }] }, 422);
      if (!valda.length && !bulk) return json({ detail: [{ loc: ["body"], type: "value_error", msg: "Value error, Ange email_ids eller status." }] }, 422);
      const ids = [...new Set([...valda, ...(bulk ? RADER.filter((r) => r.status === bulk).slice(0, 200).map((r) => r.id) : [])])];
      const tillampa = kropp.tillampa === true;
      const forslag = ids
        .map((id) => hitta(id))
        .filter((r): r is Rad => Boolean(r))
        .map((r) => {
          const nuvarande = r.klass;
          // Påhittade regler: utskick från maskinadresser är ej relaterat, en offertförfrågan är ett lead.
          const maskin = /nyhetsbrev|noreply|no-reply|avisering/i.test(r.from_email);
          const offert = !bulk && /offert/i.test(r.subject);
          const utfall = maskin
            ? { klass: "ej_relaterat", kalla: "regel", jev: null }
            : offert
              ? { klass: "lead", kalla: "jev", jev: { klass: "lead", konfidens: 0.93 } }
              : { klass: "support", kalla: r.klass_kalla === "jev" ? "jev" : "standard", jev: r.klass_kalla === "jev" ? { klass: "support", konfidens: 0.91 } : null };
          const hoppad = ["new", "processing"].includes(r.status);
          if (tillampa && !hoppad) {
            if (utfall.klass !== "support") {
              if (r.draft?.status === "pending") r.draft.status = "rejected";
              r.status = utfall.klass;
            }
            r.klass = utfall.klass;
            r.klass_kalla = utfall.kalla;
            logga(r, "klassning", { klass: utfall.klass, kalla: utfall.kalla, av: "provsortera" });
          }
          return { email_id: r.id, nuvarande, klass: utfall.klass, kalla: utfall.kalla, jev: bulk ? null : utfall.jev, hoppad: tillampa && hoppad };
        });
      return json({ jev: bulk ? "off" : "pa", tillampat: tillampa, forslag });
    }, 1300);
  }

  const mejl = v.match(/^\/inbox\/([^/]+)(\/[a-z-]+)?$/);
  if (mejl && mejl[1] !== "mailboxes") {
    const r = hitta(mejl[1]);
    const rest = mejl[2] ?? "";
    // Okända mejl i hanterad-vägen kan höra till leadsinkorgen (svar/konversationer.ts).
    if (!r && rest === "/hanterad") return null;
    if (rest === "" && metod === "GET") {
      return vanta(() => {
        mogna();
        if (!r) return detalj("Mejlet finns inte.", 404);
        const { klar, mock, ...detaljen } = r;
        void klar;
        void mock;
        return json({ ...detaljen, attachment_count: r.attachments.length, has_image: r.attachments.some((a) => a.is_image) });
      }, 200);
    }
    if (metod !== "POST") return null;
    if (!r) return vanta(() => detalj("Mejlet finns inte.", 404));
    if (rest === "/takeover") {
      return vanta(() => {
        if (r.draft?.status === "pending") r.draft.status = "rejected";
        r.status = "taken_over";
        logga(r, "taken_over", { by: "human", note: "Manuellt övertaget i dashboarden." });
        return json({ status: "taken_over" });
      }, 600);
    }
    if (rest === "/hanterad") {
      return vanta(() => {
        const hanterad = kropp.hanterad !== false;
        r.hanterad_at = hanterad ? (r.hanterad_at ?? new Date().toISOString()) : null;
        logga(r, hanterad ? "hanterad" : "ohanterad", { by: "human" });
        return json({ email_id: r.id, hanterad_at: r.hanterad_at });
      }, 400);
    }
    if (rest === "/befordra") {
      return vanta(() => {
        r.is_test = false;
        r.mock = false;
        logga(r, "befordrad", { from: "test", to: "skarpt" });
        return json({ email: sammanfattning(r), andrad: true });
      }, 500);
    }
    if (rest === "/klassa") {
      return vanta(() => {
        const k = String(kropp.klass ?? "");
        if (!["support", "lead", "ej_relaterat"].includes(k)) return json({ detail: [{ loc: ["body", "klass"], type: "literal_error", msg: "Input should be 'support', 'lead' or 'ej_relaterat'" }] }, 422);
        const fran = r.klass;
        if (k !== "support" && r.draft?.status === "pending") r.draft.status = "rejected";
        r.klass = k;
        r.klass_kalla = "manuell";
        r.status = { lead: "lead", ej_relaterat: "ej_relaterat", support: "new" }[k] as string;
        logga(r, "omklassning", { fran, till: k, av: "manuell" });
        // Som backenden: ett mejl som går tillbaka till support står som Ny, och INGET kör det
        // (inbox.klassa_om startar ingen bearbetning). Förhandsvisningen lovar inte mer än backenden.
        return json({ email: sammanfattning(r) });
      }, 600);
    }
    if (rest === "/processa-om") {
      // Som inbox.processa_om_mail: bara Fel och Ny, annars 409; kedjan körs medan anropet väntar.
      if (!["failed", "new"].includes(r.status)) return vanta(() => detalj(`Mejlet har status '${r.status}': bara misslyckade eller nya mejl kan köras om.`, 409));
      return vanta(() => {
        logga(r, "reprocessed", { note: "Manuell omkörning efter fel." });
        if (lage("omkorning") === "fel") {
          r.status = "failed";
          logga(r, "failed", { reason: "Modellen svarade inte i tid." });
          return json({ email_id: r.id, action: "failed", error: "Modellen svarade inte i tid." });
        }
        const d = nyttUtkast("Hej!\n\nProva att logga ut helt, starta om appen och logga in med det nya lösenordet. Hjälper det inte, svara på det här mejlet så nollställer vi kontot åt dig.\n\nVänliga hälsningar\nExempelbolagets kundtjänst", 0.78);
        r.classification = klass("teknisk_support", 0.82, { reasoning: "Inloggningsproblem i appen.", kb_sources: [{ title: "Logga in i appen", similarity: 0.79 }] });
        r.draft = d;
        r.status = "awaiting_approval";
        r.klass = r.klass ?? "support";
        r.klass_kalla = r.klass_kalla ?? "standard";
        logga(r, "classified", {});
        logga(r, "draft_created", {});
        return json({ email_id: r.id, action: "draft_created", draft_id: d.id, ticket_id: `k-${r.id}` });
      }, 2200);
    }
    return null;
  }

  const utkast = v.match(/^\/drafts\/([^/]+)\/(approve|reject|omformulera)$/);
  if (utkast && metod === "POST") {
    const r = RADER.find((x) => x.draft?.id === decodeURIComponent(utkast[1]));
    const d = r?.draft;
    const handling = utkast[2];
    return vanta(
      () => {
        if (!r || !d) return detalj("Utkastet finns inte.", 404);
        if (d.status !== "pending") return detalj(`Utkastet är redan ${STATUS_SVENSKA[d.status] ?? d.status}.`, 409);
        if (handling === "omformulera") {
          if (lage("budget") === "slut") return detalj("Dygnsbudgeten för supportagenten är slut. Den fylls på vid midnatt.", 429);
          const lageNamn = String(kropp.lage ?? "");
          if (!["forbattra", "kortare", "personligare"].includes(lageNamn)) return json({ detail: [{ loc: ["body", "lage"], type: "literal_error", msg: "Input should be 'forbattra', 'kortare' or 'personligare'" }] }, 422);
          const text = typeof kropp.content === "string" && kropp.content.trim() ? kropp.content : d.content;
          logga(r, "draft_omformulerad", { lage: lageNamn });
          return json({ content: omformulera(lageNamn, text), lage: lageNamn });
        }
        if (handling === "reject") {
          d.status = "rejected";
          r.status = "rejected";
          logga(r, "draft_rejected", { note: "" });
          return json({ status: "rejected" });
        }
        if (lage("sandning") === "fel") return detalj("Mejlet kunde inte skickas: brevlådans server svarade inte. Utkastet står kvar och går att godkänna igen.", 502);
        const edited = typeof kropp.edited_content === "string" && kropp.edited_content !== d.content;
        const content = edited ? (kropp.edited_content as string) : d.content;
        d.status = "approved";
        d.content = content;
        r.status = "sent";
        logga(r, "approved_and_sent", { edited, note: r.is_test ? "Testmejl: inget skickades till en kund." : "Skickat via SMTP." });
        return json({ status: "sent", edited, content });
      },
      handling === "omformulera" ? 1500 : 900
    );
  }
  return null;
}
