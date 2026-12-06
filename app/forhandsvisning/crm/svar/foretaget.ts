/**
 * Förhandsvisningens svar för Företagets sektioner (steg 5.2), i backendens form:
 *
 * - `GET /kb` → `{ tenant_name, articles }`; `POST /kb` → `{ created, embeddings, utan_vektor }`
 *   med pydantics 422 för rubrik 3–200 och text 10–8000 tecken; `DELETE /kb/{id}` → `{ deleted }`
 *   eller 404 "Artikeln finns inte." (snajp-support/app/api/kb.py).
 * - `GET /kb/forslag` → `{ skanning, forslag }`; `POST /kb/skanna` → 202, eller 422 som också
 *   sparas som en skanning med skälet; `POST /kb/forslag/beslut` → `{ tillagda, avvisade, fanns_redan }`.
 * - `GET`/`PUT /leads/soul` och `GET /leads/context-docs?kind=soul` (leads.py).
 *
 * Vad ni säljer går genom server actions i appen; här svarar `FORHANDS_AFFARSKALLA` ur minnet.
 *
 * Lägen i adressen, för bilderna: `?kb=tom` (tom kunskapsbas), `?kb=exempel` (testarbetsytans
 * exempelartiklar), `?skanning=ingen|pagar|fel` (webbplatsens läge; standard är en klar skanning
 * med förslag).
 *
 * Säljfakta (P7, svar/saljfakta.ts): standardbasen bär säljartiklar med slag, produkt och belägg,
 * fem av dem tillagda direkt ur onboardingens hämtning (märket "från webbplatsen"), och förslagen
 * ett säljförslag och en ändring. Fler lägen:
 * - `?skanning=startfel` (onboardingens start föll, `fel_kod: start_fel`), `?skanning=senare`
 *   (en senare hämtning med förslag och ett faktum som inte står kvar), `?skanning=fel` bär
 *   `fel_kod: tiden_ute`, `?skanning=sidfel` är en hämtning av en tillagd sida som föll (utfallet i
 *   källkortet på Säljfakta), och `?skanning=pagar` visar förloppet steg för steg.
 * - `?js=oppet` (JavaScript-läsningen kördes; standard är `kredit_slut`).
 * - `?skanna=pagar` (starten svarar 202 med `kod: pagar`) och `?skanna=demo` (demonyckelns 403).
 * - `/kb/salj/luckor`, `/kb/kallor` och `POST /kb/salj/produkt` räknas ur samma data.
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test), märkt som exempel här och bara här.
 * Skrivningar ändrar datan tills sidan laddas om, så att flödet går att följa.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Affarskalla, Affarskontextfalt, Artikel, Flyttsvar, Forslag, Skanning } from "@/lib/crm/foretaget";
import { ADRESSER_TAK, kodtext, type Kodfalt } from "@/lib/crm/saljfakta";
import { kallor, luckor, saljartiklar, saljforslag, utfallKlar, utfallSenare } from "./saljfakta";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const vanta = (svar: () => Response, ms = 260) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

/** Testlägena i adressen (tomma listor, fel som går att se). Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

let lopnr = 100;
const nyttId = (prefix: string) => `${prefix}-0000-4000-8000-${String(lopnr++).padStart(12, "0")}`;

// Exempel: Exempelbolaget AB säljer telefoni och växel till mindre bolag.
const ARTIKLAR_EXEMPEL: Artikel[] = [
  {
    id: "a1000000-0000-4000-8000-000000000001",
    title: "Priser och abonnemang",
    content:
      "Exempel: Växeln kostar 149 kronor per användare och månad, och mobilabonnemangen från 199 kronor. Alla priser är utan moms. Startavgiften är 0 kronor för bolag med högst tio användare.",
    category: "salj",
    source_url: "https://exempelbolaget.test/priser",
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(24 * 12)
  },
  {
    id: "a1000000-0000-4000-8000-000000000002",
    title: "Uppsägning och bindningstid",
    content:
      "Exempel: Abonnemangen har ingen bindningstid. Uppsägningstiden är en kalendermånad, och uppsägningen görs skriftligt till support@exempelbolaget.test. Hårdvara som köpts på avbetalning faktureras till slutet av avbetalningen.",
    category: "betalning",
    source_url: null,
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(24 * 9)
  },
  {
    id: "a1000000-0000-4000-8000-000000000003",
    title: "Felanmälan av växeln",
    content:
      "Exempel: Fungerar inte växeln, kontrollera först att telefonen har ström och nät. Ring sedan felanmälan på 070-174 06 10, vardagar 07 till 18. Akuta fel utanför kontorstid anmäls via kundportalen och åtgärdas inom fyra timmar.",
    category: "teknisk_support",
    source_url: "https://exempelbolaget.test/support/felanmalan",
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(24 * 6)
  },
  {
    id: "a1000000-0000-4000-8000-000000000004",
    title: "Leveranstid för nya telefoner",
    content: "Exempel: Telefoner i lager skickas samma dag om beställningen kommer före klockan 14. Övriga levereras inom tre till fem arbetsdagar.",
    category: "leverans",
    source_url: null,
    giltig_till: "2026-12-31",
    is_placeholder: false,
    created_at: iso(24 * 4)
  },
  {
    id: "a1000000-0000-4000-8000-000000000005",
    title: "Kampanj hösten 2026",
    content: "Exempel: Under hösten ingår två månader utan månadsavgift för nya kunder som tecknar växel och minst fem mobilabonnemang.",
    category: "salj",
    source_url: null,
    giltig_till: "2026-10-31",
    is_placeholder: false,
    created_at: iso(24 * 40)
  },
  {
    id: "a1000000-0000-4000-8000-000000000006",
    title: "Returer och reklamationer",
    content:
      "Exempel: Hårdvara kan returneras inom 14 dagar i obruten förpackning. En reklamation görs i kundportalen med ordernumret och en beskrivning av felet. Vi står för frakten när felet är vårt.",
    category: "retur_reklamation",
    source_url: "https://exempelbolaget.test/villkor/retur",
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(30)
  },
  {
    id: "a1000000-0000-4000-8000-000000000007",
    title: "Faktura och betalningsvillkor",
    content: "Exempel: Fakturan skickas den första vardagen varje månad och betalas inom 30 dagar. E-faktura och autogiro går att välja i kundportalen.",
    category: "betalning",
    source_url: null,
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(3)
  }
];

const PLATSHALLARE: Artikel[] = [
  {
    id: "a2000000-0000-4000-8000-000000000001",
    title: "Öppettider i butiken",
    content: "Exempel: Butiken har öppet vardagar 10 till 18 och lördagar 10 till 14. Söndagar är det stängt.",
    category: "ovrigt",
    source_url: null,
    giltig_till: null,
    is_placeholder: true,
    created_at: iso(24 * 2)
  },
  {
    id: "a2000000-0000-4000-8000-000000000002",
    title: "Frakt och leveranstid",
    content: "Exempel: Frakten är fri över 500 kronor. Paketen kommer fram inom två till fyra arbetsdagar.",
    category: "leverans",
    source_url: null,
    giltig_till: null,
    is_placeholder: true,
    created_at: iso(24 * 2)
  },
  {
    id: "a2000000-0000-4000-8000-000000000003",
    title: "Öppet köp i 30 dagar",
    content: "Exempel: Varor kan lämnas tillbaka inom 30 dagar mot kvitto, oanvända och i originalförpackning.",
    category: "retur_reklamation",
    source_url: null,
    giltig_till: null,
    is_placeholder: true,
    created_at: iso(24 * 2)
  }
];

const FORSLAG_EXEMPEL: Forslag[] = [
  {
    id: "f1000000-0000-4000-8000-000000000001",
    title: "Flytta nummer till växeln",
    content:
      "## Nummerflytt\n\n**Exempel:** Befintliga nummer flyttas till växeln utan avbrott. Flytten tar **fem till tio arbetsdagar** och beställs av oss när avtalet är signerat.\n\n* Fasta nummer\n* Mobilnummer",
    category: "teknisk_support",
    source_url: "https://exempelbolaget.test/vaxel/nummerflytt",
    confidence: 0.82,
    varningar: [],
    kalla: "skanning"
  },
  {
    id: "f1000000-0000-4000-8000-000000000002",
    title: "Support dygnet runt för företag",
    content: "Exempel: Företagskunder med avtalet Plus får support dygnet runt, alla dagar, med svar inom 30 minuter.",
    category: "teknisk_support",
    source_url: "https://exempelbolaget.test/foretag/plus",
    confidence: 0.41,
    varningar: ["Siffrorna 30 står inte på webbplatsen. Kontrollera eller stryk dem."],
    kalla: "skanning"
  },
  {
    id: "f1000000-0000-4000-8000-000000000003",
    title: "Säkerhet och personuppgifter",
    content: "Exempel: Samtalsloggar sparas i 90 dagar och lagras inom EU. Inspelade samtal raderas efter 30 dagar om inget annat avtalats.",
    category: "ovrigt",
    source_url: "https://exempelbolaget.test/integritet",
    confidence: 0.77,
    varningar: [],
    kalla: "skanning"
  },
  {
    id: "f1000000-0000-4000-8000-000000000004",
    title: "Byta till eSIM",
    content: "Exempel: Ett vanligt SIM-kort går att byta mot eSIM i kundportalen. Bytet är kostnadsfritt och klart inom en timme.",
    category: "teknisk_support",
    source_url: null,
    confidence: null,
    varningar: [],
    kalla: "chatt"
  }
];

let artiklar: Artikel[] | null = null;
let forslag: Forslag[] = [];
let skanning: Skanning | null = null;
/** När den pågående skanningen startade och blir klar (förhandsvisningens klocka). */
let startVid = 0;
let klarVid = 0;
/** Sidor kunden lagt till (Lägg till sida), och när varje sida senast hämtades. */
let tillagda: string[] = [];
const hamtade: Record<string, string> = {};

function artikellista(): Artikel[] {
  if (artiklar == null) {
    artiklar =
      lage("kb") === "tom"
        ? []
        : lage("kb") === "exempel"
          ? PLATSHALLARE.map((a) => ({ ...a }))
          : [...saljartiklar(), ...ARTIKLAR_EXEMPEL.filter((a) => a.category !== "salj")].map((a) => ({ ...a }));
  }
  return artiklar;
}

/** Ett nej i backendens form (p7.md "Formen på ett nej"): koden, meningen på svenska och engelska, och värdena. */
function nej(status: number, kod: string, falt: Kodfalt = {}) {
  const t = kodtext(kod, falt);
  return json({ detail: { kod, code: kod, message: t.sv, meddelande: t.sv, message_en: t.en, ...falt } }, status);
}

/** Förloppet under en pågående hämtning, ur förhandsvisningens klocka: läser sidorna, sedan JavaScript och sist uttaget. */
function stegaForlopp() {
  if (skanning?.status !== "pagar") return;
  const del = Math.min(1, (Date.now() - startVid) / Math.max(1, klarVid - startVid));
  const sidtak = skanning.adresser?.length || 25;
  if (del < 0.12) skanning = { ...skanning, forlopp: null };
  else if (del < 0.55) skanning = { ...skanning, forlopp: { steg: "hamtar", sidtak, sidor: Math.max(1, Math.round(((del - 0.12) / 0.43) * Math.min(sidtak, 9))) } };
  else if (del < 0.7 && !skanning.adresser?.length) skanning = { ...skanning, forlopp: { steg: "javascript", sidtak, sidor: Math.min(sidtak, 9) } };
  else skanning = { ...skanning, forlopp: { steg: "tar_ut", sidtak, sidor: Math.min(sidtak, 9) } };
}

function forsta() {
  if (skanning != null || forslag.length || lage("skanning") === "ingen") return;
  const l = lage("skanning");
  const profiler = ["support", "salj"];
  if (l === "pagar") {
    skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "pagar", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: null, startad_at: iso(0.02), klar_at: null, profiler, adresser: [], forlopp: { steg: "hamtar", sidtak: 25, sidor: 4 } };
    startVid = Date.now() - 4_000;
    klarVid = Date.now() + 40_000;
    return;
  }
  if (l === "fel") {
    skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "fel", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: "Hämtningen tog för lång tid och avbröts. Försök igen om en stund.", startad_at: iso(2), klar_at: iso(1.8), profiler, adresser: [], fel_kod: "tiden_ute" };
    return;
  }
  if (l === "sidfel") {
    // En hämtning av en tillagd sida som föll (granskningen M3: utfallet står i källkortet på Säljfakta).
    const adresser = ["https://exempelbolaget.test/kundcase/norrbygg"];
    tillagda = [...adresser];
    skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "fel", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: "Hämtningen tog för lång tid och avbröts. Försök igen om en stund.", startad_at: iso(0.3), klar_at: iso(0.25), profiler, adresser, fel_kod: "tiden_ute" };
    forslag = [...FORSLAG_EXEMPEL.map((f) => ({ ...f }))];
    return;
  }
  if (l === "startfel") {
    skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "fel", startad_av: "onboarding", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: "Hämtningen av er webbplats kunde inte startas. Försök igen.", startad_at: iso(26), klar_at: iso(26), profiler, adresser: [], fel_kod: "start_fel" };
    return;
  }
  const lista = artikellista();
  if (l === "senare") {
    const adresser = ["https://exempelbolaget.test/kundcase/norrbygg"];
    tillagda = [...adresser];
    hamtade[adresser[0]] = iso(0.4);
    skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "klar", startad_av: "kund", sidor: 1, lasbara_sidor: 1, forslag: 2, redan_fanns: 0, fel: null, startad_at: iso(0.45), klar_at: iso(0.4), profiler, adresser, utfall: utfallSenare(adresser) };
    forslag = [...FORSLAG_EXEMPEL.map((f) => ({ ...f })), ...saljforslag(lista)];
    return;
  }
  const utfall = utfallKlar(lage("js") === "oppet" ? "oppet" : "kredit_slut");
  skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "klar", startad_av: "onboarding", sidor: 9, lasbara_sidor: 6, forslag: 3, redan_fanns: 1, fel: null, startad_at: iso(26), klar_at: iso(25.9), profiler, adresser: [], utfall };
  forslag = [...FORSLAG_EXEMPEL.map((f) => ({ ...f })), ...saljforslag(lista)];
}

/** Rubriken som jämförelsenyckel, förenklad ur kb.titelnyckel: skiftläge och ordföljd räknas inte. */
const nyckel = (t: string) => (t.toLocaleLowerCase("sv-SE").match(/[0-9a-zåäöéü]+/g) ?? []).sort().join(" ");

function laggTillArtikel(a: Omit<Artikel, "id" | "created_at" | "is_placeholder">): Artikel {
  const lista = artikellista();
  // Eget innehåll tar bort exempelraderna, som i backenden (storage.add_kb_article).
  artiklar = lista.filter((x) => !x.is_placeholder);
  const ny: Artikel = { ...a, id: nyttId("a3000000"), is_placeholder: false, created_at: new Date().toISOString() };
  artiklar.push(ny);
  return ny;
}

const pydantisk = (fel: { loc: (string | number)[]; type: string; msg: string }[]) => json({ detail: fel.map((f) => ({ loc: ["body", ...f.loc], type: f.type, msg: f.msg })) }, 422);

// Röstdokumentet: versionerna nyast först, som kontextdokumenten (kind soul).
let rostversioner = [
  {
    id: "d1000000-0000-4000-8000-000000000002",
    version: 2,
    content:
      "Exempel: Vi säger du, aldrig ni. Korta meningar och inga utropstecken.\nVi skriver som en kollega, inte som en reklambyrå: konkret, vänligt och utan överord.\nVi säger hör av dig, inte tveka inte att kontakta oss.\nVi skriver växel och mobil, aldrig telekomlösning.",
    source: "tenant-edit",
    created_at: iso(24 * 3)
  },
  {
    id: "d1000000-0000-4000-8000-000000000001",
    version: 1,
    content: "Exempel: Vi säger du, aldrig ni. Korta meningar.",
    source: "onboarding",
    created_at: iso(24 * 20)
  }
];

/** Vad ni säljer ur minnet, i server actionens form (lib/actions/affarskontext.ts). */
let affarskontext: Affarskontextfalt = {
  product: "Exempel: Telefoni och molnväxel för mindre bolag, med svensk support och utan bindningstid.",
  target_audience: "Exempel: Bolag med 5 till 50 anställda i Norrland, framför allt VD och kontorschef.",
  offer: "Exempel: Två månader utan månadsavgift och hjälp med nummerflytten.",
  cta: "Exempel: Ett kort samtal om nuvarande lösning."
};

export const FORHANDS_AFFARSKALLA: Affarskalla = {
  async hamta() {
    await new Promise((r) => setTimeout(r, 300));
    return { ...affarskontext };
  },
  async spara(falt) {
    await new Promise((r) => setTimeout(r, 500));
    const produkt = falt.product.trim();
    if (!produkt) return { success: false, error: "Skriv en rad om vad ni säljer. Det är det agenterna ska sälja." };
    affarskontext = { product: produkt, target_audience: falt.target_audience.trim(), offer: falt.offer.trim() || produkt, cta: falt.cta.trim() };
    // `?agenter=nere`: raden sparas men agenterna nås inte (IN-023), som när backenden kallstartar.
    if (lage("agenter") === "nere") {
      return { success: true, varning: "Sparat i arbetsytan. Agenterna kunde inte nås just nu och läser texten vid nästa försök." };
    }
    return { success: true };
  }
};

/** Svarar på Företagets vägar, och `null` för allt annat. */
export function svaraForetaget(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  if (!v.startsWith("/kb") && v !== "/leads/soul" && v !== "/leads/context-docs") return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();

  if (v === "/kb" && metod === "GET") return vanta(() => json({ tenant_name: "Exempelbolaget AB", articles: artikellista() }));
  if (v === "/kb" && metod === "POST") {
    return vanta(() => {
      const nya = Array.isArray(kropp.articles) ? (kropp.articles as Record<string, unknown>[]) : [];
      const fel: { loc: (string | number)[]; type: string; msg: string }[] = [];
      if (nya.length < 1 || nya.length > 50) fel.push({ loc: ["articles"], type: nya.length ? "too_long" : "too_short", msg: "List should have 1 to 50 items" });
      nya.forEach((a, i) => {
        const t = String(a.title ?? "");
        const c = String(a.content ?? "");
        if (t.length < 3) fel.push({ loc: ["articles", i, "title"], type: "string_too_short", msg: "String should have at least 3 characters" });
        if (t.length > 200) fel.push({ loc: ["articles", i, "title"], type: "string_too_long", msg: "String should have at most 200 characters" });
        if (c.length < 10) fel.push({ loc: ["articles", i, "content"], type: "string_too_short", msg: "String should have at least 10 characters" });
        if (c.length > 8000) fel.push({ loc: ["articles", i, "content"], type: "string_too_long", msg: "String should have at most 8000 characters" });
      });
      if (fel.length) return pydantisk(fel);
      const created = nya.map((a) =>
        laggTillArtikel({
          title: String(a.title),
          content: String(a.content),
          category: String(a.category ?? "ovrigt"),
          source_url: null,
          giltig_till: null,
          ...(a.slag ? { slag: String(a.slag), produkt: a.produkt ? String(a.produkt) : null, belagg: [], ursprung: null } : {})
        })
      );
      return json({ created, embeddings: created.length, utan_vektor: 0 }, 201);
    }, 600);
  }
  const borttag = v.match(/^\/kb\/([^/]+)$/);
  if (borttag && metod === "DELETE" && borttag[1] !== "forslag" && borttag[1] !== "skanna" && borttag[1] !== "kallor") {
    return vanta(() => {
      const id = decodeURIComponent(borttag[1]);
      const lista = artikellista();
      if (!lista.some((a) => a.id === id)) return json({ detail: "Artikeln finns inte." }, 404);
      artiklar = lista.filter((a) => a.id !== id);
      return json({ deleted: id });
    }, 400);
  }

  if (v === "/kb/forslag" && metod === "GET") {
    forsta();
    return vanta(() => {
      stegaForlopp();
      if (skanning?.status === "pagar" && Date.now() >= klarVid && skanning.adresser?.length) {
        // Lägg till sida eller Hämta om: bara de sidorna, och säljfakta som förslag.
        const adresser = skanning.adresser;
        for (const a of adresser) hamtade[a] = new Date().toISOString();
        const nya = saljforslag(artikellista()).filter((f) => !forslag.some((x) => x.title === f.title && x.slag === f.slag));
        forslag = [...forslag, ...nya];
        skanning = { ...skanning, status: "klar", forlopp: null, sidor: adresser.length, lasbara_sidor: adresser.length, forslag: nya.length, redan_fanns: 0, klar_at: new Date().toISOString(), utfall: utfallSenare(adresser) };
      }
      if (skanning?.status === "pagar" && Date.now() >= klarVid) {
        const nya: Forslag[] = [
          {
            id: nyttId("f2000000"),
            title: "Öppettider för kundtjänst",
            content: "Exempel: Kundtjänsten svarar vardagar 08 till 17. Kundportalen är öppen dygnet runt.",
            category: "ovrigt",
            source_url: `${skanning.webbplats}/kontakt`,
            confidence: 0.74,
            varningar: [],
            kalla: "skanning"
          },
          {
            id: nyttId("f2000000"),
            title: "Mobilt bredband till kontoret",
            content: "Exempel: Mobilt bredband går att lägga till på avtalet, med router som ingår.",
            category: "salj",
            source_url: `${skanning.webbplats}/bredband`,
            confidence: 0.68,
            varningar: [],
            kalla: "skanning"
          }
        ];
        const befintliga = new Set([...artikellista().filter((a) => !a.is_placeholder).map((a) => nyckel(a.title)), ...forslag.map((f) => nyckel(f.title))]);
        const kvar = nya.filter((f) => !befintliga.has(nyckel(f.title)));
        forslag = [...forslag, ...kvar];
        const utfall = utfallKlar(lage("js") === "oppet" ? "oppet" : "kredit_slut");
        skanning = { ...skanning, status: "klar", forlopp: null, sidor: 9, lasbara_sidor: 8, forslag: kvar.length, redan_fanns: nya.length - kvar.length, klar_at: new Date().toISOString(), utfall: { ...utfall, salj: utfall.salj ? { ...utfall.salj, direkt: false, tillagda: 0, forslag: 0 } : null } };
      }
      return json({ skanning, forslag });
    });
  }
  if (v === "/kb/skanna" && metod === "POST") {
    return vanta(() => {
      const ra = String(kropp.webbplats ?? "").trim();
      const profiler = Array.isArray(kropp.profiler) ? (kropp.profiler as string[]) : ["support"];
      const adresserIn = Array.isArray(kropp.adresser) ? (kropp.adresser as unknown[]).map((a) => String(a).trim()).filter(Boolean) : [];
      const neka = (kod: string, adress: string, falt: Kodfalt = {}) => {
        const t = kodtext(kod, falt);
        skanning = { id: nyttId("s1000000"), webbplats: adress, status: "fel", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: t.sv, startad_at: new Date().toISOString(), klar_at: new Date().toISOString(), profiler, adresser: [], fel_kod: kod };
        return nej(422, kod, falt);
      };
      // Demonyckeln får inte säljprofilen, enskilda sidor eller Hämta om (p7.md, 403 `demo`).
      if (lage("skanna") === "demo" && (profiler.includes("salj") || adresserIn.length || kropp.hamta_om)) return nej(403, "demo");
      if (lage("skanna") === "pagar" || skanning?.status === "pagar") {
        forsta();
        return json({ job_id: null, status: "pagar", kod: "pagar", webbplats: skanning?.webbplats ?? "https://exempelbolaget.test", skanning }, 202);
      }
      if (adresserIn.length) {
        // Lägg till sida och Hämta om: bara sidorna, på kundens egen webbplats.
        if (adresserIn.length > ADRESSER_TAK) return pydantisk([{ loc: ["adresser"], type: "too_long", msg: `List should have at most ${ADRESSER_TAK} items` }]);
        const egen = "exempelbolaget.test";
        const godkanda: string[] = [];
        for (const a of adresserIn) {
          const full = /^https?:\/\//.test(a) ? a : `https://${a}`;
          let vard = "";
          try {
            vard = new URL(full).hostname;
          } catch {
            return nej(422, "sida_olaslig", { adress: a });
          }
          if (!vard.includes(".")) return nej(422, "sida_olaslig", { adress: a });
          if (vard.replace(/^www\./, "") !== egen) return nej(422, "sida_annan_webbplats", { adress: a, vard: egen });
          if (/\/finns-inte|404/.test(full)) return nej(422, "sida_hittades_inte", { adress: a });
          godkanda.push(full.replace(/\/$/, ""));
        }
        if (!kropp.hamta_om) tillagda = [...new Set([...godkanda, ...tillagda])].slice(0, 10);
        skanning = { id: nyttId("s1000000"), webbplats: "https://exempelbolaget.test", status: "pagar", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: null, startad_at: new Date().toISOString(), klar_at: null, profiler, adresser: godkanda, forlopp: null };
        startVid = Date.now();
        klarVid = Date.now() + 9_000;
        return json({ job_id: nyttId("j1000000"), status: "queued", webbplats: skanning.webbplats, skanning, profiler, adresser: godkanda, direkt: false }, 202);
      }
      if (ra.length < 4) return nej(422, "webbplats_saknas");
      const adress = /^https?:\/\//.test(ra) ? ra : `https://${ra}`;
      let vard = "";
      try {
        vard = new URL(adress).hostname;
      } catch {
        return neka("adress_olaslig", ra);
      }
      if (!vard.includes(".")) return neka("adress_olaslig", ra);
      if (/(^|\.)(exempel|example)\.(se|com)$|allabolag|merinfo|blocket|hitta\.se/.test(vard)) return neka("inte_egen_webbplats", `https://${vard}`, { vard });
      skanning = { id: nyttId("s1000000"), webbplats: `https://${vard}`, status: "pagar", startad_av: "kund", sidor: null, lasbara_sidor: null, forslag: 0, redan_fanns: 0, fel: null, startad_at: new Date().toISOString(), klar_at: null, profiler, adresser: [], forlopp: null };
      startVid = Date.now();
      klarVid = Date.now() + 20_000;
      return json({ job_id: nyttId("j1000000"), status: "queued", webbplats: skanning.webbplats, skanning, profiler, adresser: [], direkt: false }, 202);
    }, 500);
  }
  if (v === "/kb/salj/luckor" && metod === "GET") {
    forsta();
    return vanta(() => json(luckor(artikellista(), forslag)));
  }
  if (v === "/kb/kallor" && metod === "GET") {
    forsta();
    return vanta(() => json(kallor(artikellista(), forslag, tillagda, hamtade)));
  }
  if (v === "/kb/salj/produkt" && metod === "POST") {
    return vanta(() => {
      const fran = String(kropp.fran ?? "").trim();
      const till = kropp.till == null || String(kropp.till).trim() === "" ? null : String(kropp.till).trim();
      if (!fran) return pydantisk([{ loc: ["fran"], type: "string_too_short", msg: "String should have at least 1 character" }]);
      const lista = artikellista();
      const svar: Flyttsvar = { fran, till, flyttade: 0, forslag: 0, krockar: [] };
      for (const a of lista) {
        if (a.category !== "salj" || a.produkt !== fran) continue;
        const krock = a.ursprung === "webbplats" ? lista.find((x) => x !== a && x.category === "salj" && (x.produkt ?? null) === till && x.slag === a.slag && x.ursprung === "webbplats") : null;
        if (krock) {
          svar.krockar.push({ artikel_id: a.id, title: a.title, slag: a.slag ?? undefined, kod: "slag_finns" });
          continue;
        }
        a.produkt = till;
        svar.flyttade++;
      }
      for (const f of forslag) {
        if (f.produkt !== fran) continue;
        f.produkt = till;
        svar.forslag++;
      }
      artiklar = [...lista];
      return json(svar);
    }, 500);
  }
  if (v === "/kb/forslag/beslut" && metod === "POST") {
    return vanta(() => {
      const ids = Array.isArray(kropp.ids) ? (kropp.ids as string[]) : [];
      const beslut = kropp.beslut;
      const tillagda: string[] = [];
      const avvisade: string[] = [];
      const fannsRedan: string[] = [];
      for (const id of ids) {
        const f = forslag.find((x) => x.id === id);
        if (!f) continue;
        forslag = forslag.filter((x) => x.id !== id);
        if (beslut === "avvisa") {
          avvisade.push(id);
          continue;
        }
        if (f.ersatter_artikel_id) {
          artiklar = artikellista().map((a) =>
            a.id === f.ersatter_artikel_id ? { ...a, content: f.content, belagg: f.belagg ?? a.belagg, ursprung: "forslag" as const, uppdaterad_at: new Date().toISOString() } : a
          );
          tillagda.push(id);
          continue;
        }
        if (artikellista().some((a) => !a.is_placeholder && nyckel(a.title) === nyckel(f.title))) {
          fannsRedan.push(id);
          continue;
        }
        laggTillArtikel({
          title: f.title,
          content: f.content,
          category: f.category,
          source_url: f.source_url,
          giltig_till: null,
          ...(f.slag ? { slag: f.slag, produkt: f.produkt ?? null, belagg: f.belagg ?? [], ursprung: "forslag" as const } : {})
        });
        tillagda.push(id);
      }
      return json({ tillagda, avvisade, fanns_redan: fannsRedan });
    }, 700);
  }

  if (v === "/leads/soul" && metod === "GET") return vanta(() => json({ content: rostversioner[0]?.content ?? "", version: rostversioner[0]?.version ?? null, max_chars: 4000 }));
  if (v === "/leads/soul" && metod === "PUT") {
    return vanta(() => {
      const content = String(kropp.content ?? "");
      if (content.length > 4000) return pydantisk([{ loc: ["content"], type: "string_too_long", msg: "String should have at most 4000 characters" }]);
      const version = (rostversioner[0]?.version ?? 0) + 1;
      rostversioner = [{ id: nyttId("d1000000"), version, content, source: "tenant-edit", created_at: new Date().toISOString() }, ...rostversioner];
      return json({ saved: true, version, chars: content.length });
    }, 500);
  }
  if (v === "/leads/context-docs" && metod === "GET") {
    const kind = url.searchParams.get("kind");
    return vanta(() => json({ docs: kind === "soul" ? rostversioner.map((d) => ({ ...d, kind: "soul", tenant_id: "exempelbolaget" })) : [] }));
  }
  return null;
}
