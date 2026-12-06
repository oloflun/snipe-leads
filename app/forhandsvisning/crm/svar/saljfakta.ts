/**
 * Förhandsvisningens säljfakta (P7), i backendens form (snajp-support/app/api/kb.py,
 * docs/plan-buddy/p7.md "Till gränssnittets byggare"):
 *
 * - Exempelartiklar och förslag med slag, produkt, belägg och ursprung, som
 *   svar/foretaget.ts lägger i sin kunskapsbas och sina förslag.
 * - `GET /kb/salj/luckor` räknat ur samma artiklar och förslag, `GET /kb/kallor`
 *   och `POST /kb/salj/produkt` (flytten, med krockar).
 * - Utfallet av en klar hämtning (`skanning.utfall`).
 *
 * Exempelbolaget AB:s produkter är Mobil växel och Mobilabonnemang. Upphandling
 * står på webbplatsen men är ingen produkt, och Mobilväxel är det gamla namnet
 * på en omdöpt produkt: båda syns som fakta utan produkt.
 *
 * Allt är påhittat (domänen .test), märkt som exempel här och bara här.
 */
import type { Artikel, Forslag, Hamtutfall, Kallor, Luckor, Lucka } from "@/lib/crm/foretaget";
import { SLAGEN, SLAGNAMN, type Belagg } from "@/lib/crm/saljfakta";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const SAJT = "https://exempelbolaget.test";

/** Kundens produkter i deras ordning (Iris inställningar, Vad ni säljer). */
export const PRODUKTER = ["Mobil växel", "Mobilabonnemang"];

const b = (text: string, citat: string, sida: string): Belagg => ({ text, citat, source_url: `${SAJT}${sida}` });

function saljartikel(id: number, produkt: string | null, slag: string, belagg: Belagg[], ursprung: Artikel["ursprung"], timmar: number): Artikel {
  const namn = (SLAGNAMN as Record<string, { sv: string }>)[slag]?.sv ?? slag;
  return {
    id: `a4000000-0000-4000-8000-${String(id).padStart(12, "0")}`,
    title: `${produkt ?? "Företaget"}: ${namn}`,
    content: belagg.map((x) => `- ${x.text}`).join("\n"),
    category: "salj",
    source_url: belagg[0]?.source_url ?? null,
    giltig_till: null,
    is_placeholder: false,
    created_at: iso(timmar),
    slag,
    produkt,
    belagg,
    ursprung,
    uppdaterad_at: null
  };
}

const BEVIS_VAXEL = [
  b("Exempel: Norrbyggs telefonikostnad sjönk med 30 procent första året.", "Telefonikostnaden sjönk med 30 procent första året", "/kundcase/norrbygg"),
  b("Exempel: Norrbyggs kontorschef säger att de slapp tre växlar och fick en.", "Vi slapp tre växlar och fick en. Nu svarar den som är ledig", "/kundcase/norrbygg")
];

/** Säljfakta som onboardingens första hämtning lade till direkt (märket "från webbplatsen"), och en granskad. */
export function saljartiklar(): Artikel[] {
  return [
    saljartikel(1, "Mobil växel", "erbjudande", [b("Exempel: En molnväxel där samtalen går till den som är ledig, i mobilen eller datorn.", "Samtalen går till den som är ledig, i mobilen eller datorn", "/tjanster/vaxel")], "webbplats", 50),
    saljartikel(2, "Mobil växel", "bevis", BEVIS_VAXEL, "webbplats", 50),
    saljartikel(3, "Mobil växel", "pris", [b("Exempel: Växeln kostar 149 kronor per användare och månad.", "Växeln kostar 149 kronor per användare och månad", "/priser")], "webbplats", 50),
    saljartikel(4, null, "malgrupp", [b("Exempel: Bolag med 5 till 50 anställda som vill slippa en egen växel.", "För bolag med 5 till 50 anställda som vill slippa en egen växel", "/om-oss")], "forslag", 30),
    saljartikel(5, "Upphandling", "erbjudande", [b("Exempel: Vid en upphandling jämför Exempelbolaget de tre stora operatörerna.", "Vid en upphandling jämför vi de tre stora operatörerna", "/tjanster")], "webbplats", 50),
    saljartikel(6, "Mobilväxel", "skillnad", [b("Exempel: Svensk support som svarar inom en minut, utan bindningstid.", "Svensk support som svarar inom en minut, utan bindningstid", "/varfor-oss")], null, 24 * 20)
  ];
}

/**
 * Säljförslag ur en senare hämtning: ett nytt, och ett som ändrar artikeln Mobil växel: Bevis. Ändringen
 * har ett nytt citat (30 blev 35 procent), ett som är borta, och en omskriven mening med samma citat
 * (granskningen S7: den visas som ändrad, med den gamla meningen).
 */
export function saljforslag(artiklar: Artikel[]): Forslag[] {
  const gammal = artiklar.find((a) => a.slag === "bevis" && a.produkt === "Mobil växel") ?? null;
  const nyttBevis = [
    { ...BEVIS_VAXEL[1], text: "Exempel: Norrbygg gick från tre växlar till en, och den som är ledig svarar." },
    b("Exempel: Norrbyggs telefonikostnad sjönk med 35 procent första året.", "Telefonikostnaden sjönk med 35 procent första året", "/kundcase/norrbygg")
  ];
  return [
    {
      id: "f4000000-0000-4000-8000-000000000001",
      title: "Mobilabonnemang: Problemet det löser",
      content: "- Exempel: Bolag som har abonnemang hos flera operatörer får en faktura och en kontakt.",
      category: "salj",
      source_url: `${SAJT}/tjanster/mobil`,
      confidence: null,
      varningar: [],
      kalla: "skanning",
      slag: "problem",
      produkt: "Mobilabonnemang",
      belagg: [b("Exempel: Bolag som har abonnemang hos flera operatörer får en faktura och en kontakt.", "En faktura och en kontakt, i stället för abonnemang hos flera operatörer", "/tjanster/mobil")],
      ersatter_artikel_id: null,
      ersatter: null
    },
    ...(gammal
      ? [
          {
            id: "f4000000-0000-4000-8000-000000000002",
            title: gammal.title,
            content: nyttBevis.map((x) => `- ${x.text}`).join("\n"),
            category: "salj",
            source_url: `${SAJT}/kundcase/norrbygg`,
            confidence: null,
            varningar: [],
            kalla: "skanning" as const,
            slag: "bevis",
            produkt: "Mobil växel",
            belagg: nyttBevis,
            ersatter_artikel_id: gammal.id,
            ersatter: {
              id: gammal.id,
              title: gammal.title,
              content: gammal.content,
              source_url: gammal.source_url,
              slag: gammal.slag,
              produkt: gammal.produkt,
              belagg: gammal.belagg,
              ursprung: gammal.ursprung,
              created_at: gammal.created_at,
              uppdaterad_at: null
            }
          }
        ]
      : [])
  ];
}

/** Utfallet av onboardingens hämtning: säljfakta lades till direkt, och två sidor behövde JavaScript utan att få det. */
export function utfallKlar(js: "oppet" | "kredit_slut" = "kredit_slut"): Hamtutfall {
  return {
    profiler: ["support", "salj"],
    adresser: [],
    sidor: {
      lasta: [
        { url: SAJT, via: "direkt", lasbar: true },
        { url: `${SAJT}/tjanster`, via: "direkt", lasbar: true },
        { url: `${SAJT}/tjanster/vaxel`, via: "direkt", lasbar: true },
        { url: `${SAJT}/priser`, via: "direkt", lasbar: true },
        { url: `${SAJT}/kundcase/norrbygg`, via: js === "oppet" ? "js" : "direkt", lasbar: true },
        { url: `${SAJT}/om-oss`, via: "direkt", lasbar: true },
        { url: `${SAJT}/kundcase`, via: "direkt", lasbar: false }
      ],
      blockerade: [`${SAJT}/kundportal`],
      fel: [{ url: `${SAJT}/integritetspolicy`, orsak: "HTTP 404", orsak_kod: "http", http_status: 404 }],
      over_sidtaket: [],
      tiden_ute: [],
      over_anropstaket: []
    },
    js:
      js === "oppet"
        ? { lage: "oppet", behovde: [`${SAJT}/kundcase/norrbygg`], hamtade: [`${SAJT}/kundcase/norrbygg`], ej_hamtade: [], anrop: 1, misslyckade: 0 }
        : { lage: "kredit_slut", behovde: [`${SAJT}/kundcase`, `${SAJT}/referenser`], hamtade: [], ej_hamtade: [`${SAJT}/kundcase`, `${SAJT}/referenser`], anrop: 0, misslyckade: 0 },
    support: { forslag: 3, redan_fanns: 1 },
    salj: {
      fakta: 9,
      per_slag: { erbjudande: 3, malgrupp: 1, bevis: 2, pris: 1, skillnad: 1, problem: 1 },
      kasserade_antal: 3,
      kasserade: [
        { slag: "bevis", text: "Exempel: Norrbyggs telefonikostnad sjönk med 45 procent första året.", source_url: `${SAJT}/kundcase/norrbygg`, skal: "siffror som inte står i citatet", kod: "siffror_utan_citat" },
        { slag: "pris", text: "Exempel: Mobilabonnemangen kostar från 99 kronor.", source_url: `${SAJT}/tjanster/mobil`, skal: "prisfaktum när sidan saknar pris", kod: "pris_utan_pris" },
        { slag: "malgrupp", text: "Exempel: Passar alla branscher.", source_url: `${SAJT}/om-oss`, skal: "citatet står inte på sidan", kod: "citat_saknas" }
      ],
      oforandrade: 0,
      foraldrade: [],
      foreslagna_produkter: [{ namn: "Upphandling", fakta: 1, kallor: [`${SAJT}/tjanster`], beskrivning: "Exempel: Vid en upphandling jämför Exempelbolaget de tre stora operatörerna." }],
      tillagda: 5,
      forslag: 0,
      andrade: 0,
      redan_fanns: 0,
      direkt: true
    }
  };
}

/** Utfallet av en senare hämtning: förslag, och ett faktum som inte står kvar på sidan. */
export function utfallSenare(adresser: string[]): Hamtutfall {
  return {
    profiler: ["support", "salj"],
    adresser,
    sidor: { lasta: (adresser.length ? adresser : [SAJT, `${SAJT}/kundcase/norrbygg`]).map((url) => ({ url, via: "direkt", lasbar: true })), blockerade: [], fel: [], over_sidtaket: [], tiden_ute: [], over_anropstaket: [] },
    js: { lage: "oppet", behovde: [], hamtade: [], ej_hamtade: [], anrop: 0, misslyckade: 0 },
    support: { forslag: 0, redan_fanns: 0 },
    salj: {
      fakta: 3,
      per_slag: { bevis: 2, problem: 1 },
      kasserade_antal: 0,
      kasserade: [],
      oforandrade: 1,
      foraldrade: [{ artikel_id: "a4000000-0000-4000-8000-000000000003", title: "Mobil växel: Pris och villkor", text: "Exempel: Växeln kostar 149 kronor per användare och månad.", citat: "Växeln kostar 149 kronor per användare och månad", source_url: `${SAJT}/priser` }],
      foreslagna_produkter: [],
      tillagda: 0,
      forslag: 1,
      andrade: 1,
      redan_fanns: 0,
      direkt: false
    }
  };
}

const tom = (): Record<string, number> => ({});

/** Luckorna ur artiklarna och förslagen, som `kb.salj_luckor`: kundens produkter först, sedan okända namn. */
export function luckor(artiklar: Artikel[], forslag: Forslag[]): Luckor {
  const rad = (produkt: string | null, kand: boolean): Lucka => {
    const finns = tom();
    const vantar = tom();
    for (const a of artiklar) if (a.category === "salj" && a.slag && (a.produkt ?? null) === produkt) finns[a.slag] = (finns[a.slag] ?? 0) + 1;
    for (const f of forslag) if (f.slag && (f.produkt ?? null) === produkt && !f.ersatter) vantar[f.slag] = (vantar[f.slag] ?? 0) + 1;
    return { produkt, kand, finns, vantar, saknas: SLAGEN.filter((s) => !finns[s] && !vantar[s]) };
  };
  const okanda = [...new Set([...artiklar.map((a) => a.produkt), ...forslag.map((f) => f.produkt)].filter((p): p is string => !!p && !PRODUKTER.includes(p)))];
  return {
    slag: SLAGEN.map((s) => ({ slag: s, rubrik: SLAGNAMN[s].sv })),
    foretaget: rad(null, true),
    produkter: [...PRODUKTER.map((p) => rad(p, true)), ...okanda.map((p) => rad(p, false))],
    fakta_utan_produkt: okanda.map((p) => ({ produkt: p, artiklar: artiklar.filter((a) => a.produkt === p).length, forslag: forslag.filter((f) => f.produkt === p).length })),
    utan_slag: artiklar.filter((a) => a.category === "salj" && !a.slag).length
  };
}

/** Källorna: sidor med artiklar eller förslag, och sidor kunden lagt till (först). */
export function kallor(artiklar: Artikel[], forslag: Forslag[], tillagda: string[], hamtade: Record<string, string>): Kallor {
  const urls = new Set<string>([...tillagda]);
  for (const a of artiklar) for (const x of a.belagg ?? []) if (x.source_url) urls.add(x.source_url);
  for (const f of forslag) for (const x of f.belagg ?? []) if (x.source_url) urls.add(x.source_url);
  const lista = [...urls].map((url) => ({
    url,
    artiklar: artiklar.filter((a) => (a.belagg ?? []).some((x) => x.source_url === url) || a.source_url === url).length,
    forslag: forslag.filter((f) => (f.belagg ?? []).some((x) => x.source_url === url)).length,
    tillagd_av_kund: tillagda.includes(url),
    senast_hamtad: hamtade[url] ?? (tillagda.includes(url) ? null : iso(50)),
    via: hamtade[url] || !tillagda.includes(url) ? (url.endsWith("/kundcase/norrbygg") ? "javascript" : "direkt") : null,
    lasbar: hamtade[url] || !tillagda.includes(url) ? true : null
  }));
  lista.sort((x, y) => Number(y.tillagd_av_kund) - Number(x.tillagd_av_kund));
  return { webbplats: SAJT, kallor: lista, tillagda: tillagda.length, tillagda_tak: 10 };
}
