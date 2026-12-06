/**
 * Förhandsvisningens svar för Iris leads (steg 4.2), i leads-API:ts form:
 *
 * - `GET    /leads/prospects?lista=1[&bortvalda=1|&arkiverade=1]` → `{ prospects, fler, nasta }` (leads.py:list_prospects, listvy.listrad)
 * - `GET    /leads/prospects/{id}` → `{ prospect, sources }`, `.../utkast`, `.../tidslinje`
 * - `PATCH  /leads/prospects/{id}` → `{ prospect }`
 * - `POST   /leads/prospects/arkivera` `{ ids, arkivera }`, `/radera` `{ ids }`, `/processa-om`
 * - `POST   /leads/prospects/{id}/befordra`, `/degradera`, `/samtal`, `/anteckningar`, `/uppgifter`
 * - `PUT    /leads/prospects/{id}/ansvarig` `{ ansvarig_anvandare }` → `{ prospect }` (planen P11)
 * - `GET    /leads/medlemmar` → `{ medlemmar }` (webbens väg app/api/snajp-support/leads/medlemmar)
 * - `PATCH  /leads/uppgifter/{id}`, `GET /leads/uppgifter?oppna=1`, `GET|POST|DELETE /leads/vyer`
 * - `PUT    /leads/queue/{id}`, `POST /leads/queue/{id}/approve`, `/reject`
 * - `POST   /leads/uppfoljningar/skapa`, `PUT /leads/config`
 *
 * Den hemliga bedömningen finns inte här: fälten läggs till av svar/webbforhand.ts
 * genom registret i svar/forhandstillagg.ts, som bara förhandsvisningen hämtar och
 * aldrig den publika demon (/demo). I demon finns varken datan eller fälten.
 *
 * Påhittade bolag, personer och adresser (domänen .test, numren 070-174 06 xx),
 * märkta som exempel här och bara här. Skrivningar ändrar datan tills sidan
 * laddas om, så att flödet går att följa.
 */

import type { Mote } from "@/lib/leads/mote";
import { FORHANDSTILLAGG } from "./forhandstillagg";
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { BOLAG, exempelutkast, type Exempelutkast } from "./iris-utkast";
import { webbesokFor } from "./webblank";

export type Rad = {
  id: string;
  company_name: string;
  contact_name: string | null;
  contact_role: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  status: string;
  origin: string;
  niva: "A" | "B" | "C" | null;
  qualified: boolean | null;
  score_total: number | null;
  icp_fit: number | null;
  created_at: string;
  senaste_handelse_at: string;
  website: string | null;
  ort: string | null;
  orgnr: string | null;
  sni: string | null;
  anstallda: number | null;
  motivering: string | null;
  disqualifiers: string[] | null;
  arkiverad_at: string | null;
  pafylld: boolean;
  pafylld_skal: string | null;
  // Utkastets härledda läge (utkaststatus.harled) och det förhandsvisningen behöver för texten.
  utkast_status: string;
  utkast_skal: string | null;
  queue_item_id: string | null;
  skickas_tidigast: string | null;
  skickat_at: string | null;
  amne: string | null;
  brodtext: string | null;
  /** Leadets ansvariga (planen P11): en av MEDLEMMAR nedan, eller ingen. */
  ansvarig_anvandare?: string | null;
  /** När ett pågående jobb (research eller utkast) blir klart, i ms sedan epoken. */
  klart_vid: number | null;
  jobb: "research" | "utkast" | null;
  /** Den som svarade senast när det inte är kontakten (fel 4, migration 175): trådens svarsadress. */
  svarade_senast?: { namn: string | null; epost: string } | null;
  /** Leadets möte (planen 2026-12-04, del E): under status i panelen, kortet i tråden. */
  mote?: Mote | null;
};

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();


const ascii = (s: string) => s.toLowerCase().replace(/[åä]/g, "a").replace(/ö/g, "o").replace(/é/g, "e").replace(/[^a-z]+/g, "");

function rad(i: number): Rad {
  const [namn, ort, kontakt, roll] = BOLAG[i];
  const doman = `${ascii(namn.replace(/ AB$/, ""))}.test`;
  const utanSajt = i % 11 === 6;
  const status = i === 0 ? "researching" : i % 3 === 0 ? "ready" : "new";
  const niva = i % 4 === 1 ? "B" : "A";
  const bedomd = status !== "researching";
  const harMejl = kontakt !== null || i % 2 === 0;
  const utkast = !bedomd ? "saknas" : i % 7 === 3 ? "stoppat" : i % 5 === 2 ? "saknas" : i % 9 === 4 ? "avvisat" : "vantar";
  // Handskrivet per bolag (svar/iris-utkast.ts): signalen bär bedömningen och utkastets ingång.
  const eget = exempelutkast(namn);
  return {
    id: `00000000-0000-4000-8000-${String(100000000000 + i).slice(-12)}`,
    company_name: namn,
    contact_name: kontakt,
    contact_role: roll,
    contact_email: harMejl ? (kontakt ? `${ascii(kontakt.split(" ")[0])}@${doman}` : `info@${doman}`) : null,
    contact_phone: i % 3 === 1 ? `+467017406${String(10 + i).slice(-2)}` : null,
    status,
    origin: i >= 29 ? "test" : i % 6 === 5 ? "lista" : i % 8 === 7 ? "import" : "manual",
    niva: bedomd ? niva : null,
    qualified: bedomd ? true : null,
    score_total: bedomd ? 92 - ((i * 7) % 40) : null,
    icp_fit: null,
    created_at: iso(2 + i * 9),
    senaste_handelse_at: iso(i === 0 ? 0.05 : 1 + i * 7),
    website: utanSajt ? null : `https://${doman}`,
    ort,
    orgnr: `55990${String(10000 + i * 137).slice(-5)}`,
    sni: i % 2 ? "43341" : "62010",
    anstallda: 3 + ((i * 11) % 60),
    motivering: bedomd ? eget.signal : null,
    disqualifiers: null,
    arkiverad_at: null,
    pafylld: i === 14,
    pafylld_skal: i === 14 ? "c" : null,
    utkast_status: utkast,
    utkast_skal: utkast === "stoppat" ? "Mottagarens domän saknar MX-post." : utkast === "avvisat" ? null : null,
    queue_item_id: utkast === "vantar" || utkast === "stoppat" ? `00000000-0000-4000-9000-${String(100000000000 + i).slice(-12)}` : null,
    skickas_tidigast: null,
    skickat_at: null,
    amne: utkast === "saknas" ? null : eget.amne,
    brodtext: utkast === "saknas" ? null : eget.brodtext,
    klart_vid: i === 0 ? nu + 15_000 : null,
    jobb: i === 0 ? "research" : null
  };
}

export const RADER: Rad[] = Array.from({ length: BOLAG.length }, (_, i) => rad(i));
// Kontaktade: står inte i Att bearbeta (de bor under Skickat), men syns i bolagets panel och sök.
for (const i of [8, 16]) Object.assign(RADER[i], { status: "contacted", utkast_status: "skickat", skickat_at: iso(30 + i), queue_item_id: null });
// Två personer i en tråd (fel 4): kontakten är bolagets info-adress, och en kollega har svarat.
// Konversationen (svar/konversationer.ts) visar hennes namn, och leadets panel raden Svarade senast.
Object.assign(RADER[2], { svarade_senast: { namn: "Sara Prov", epost: `sara.prov@${(RADER[2].contact_email ?? "@latsaslogistik.test").split("@")[1]}` } });
// Ett godkänt utkast väntar på sändfönstret: det räknas som skickat för kunden och står inte i listan.
Object.assign(RADER[10], { utkast_status: "godkant", skickas_tidigast: new Date(nu + 15 * 36e5).toISOString() });
// Bortvalda (nivå C, LR-050).
for (const i of [19, 22, 25]) {
  Object.assign(RADER[i], { niva: "C", qualified: false, score_total: 22 + i, disqualifiers: ["Enskild firma utan anställda.", "Ingen webbplats som bär en kontaktväg."], motivering: "Uppfyller inte kravet på storlek." });
}
// Arkiverade (LR-051).
for (const i of [12, 27]) Object.assign(RADER[i], { arkiverad_at: iso(20 + i) });

// Mötet som post (planen 2026-12-04, del E). Tiden ligger dagar framåt, i svensk vintertid (+1), och
// alltid på en vardag inom mötestiderna (9 till 16): en lördag eller söndag flyttas till måndagen.
const framtid = (dagar: number, timme: number, minut = 0) => {
  const d = new Date(nu + dagar * 864e5);
  while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setTime(d.getTime() + 864e5);
  d.setUTCHours(timme - 1, minut, 0, 0);
  return d.toISOString();
};
const motesbas = { tidszon: "Europe/Stockholm", bekraftat_genom: null, tid_forhandlas: false } as const;
// Bekräftat: prospektets fönster, och vår tid inom det gick ut med kalenderfilen.
Object.assign(RADER[13], {
  mote: { ...motesbas, id: "00000000-0000-4000-b100-000000000013", lage: "bekraftad", start: framtid(2, 10), slut: framtid(2, 10, 30), form: "teams", deltagare_namn: RADER[13].contact_name, bekraftat_genom: "fonster" }
});
// Tid förhandlas: ett ja utan tid, Iris har föreslagit tider som väntar på ditt ja.
Object.assign(RADER[8], {
  status: "replied",
  mote: { ...motesbas, id: "00000000-0000-4000-b100-000000000008", lage: "forhandlas", start: null, slut: null, form: "oklar", deltagare_namn: RADER[8].contact_name, tid_forhandlas: true }
});
// Ett äldre lead i Möte bokat utan tid (beslut 5): delsiffran i talet Möten bokade.
Object.assign(RADER[11], {
  status: "meeting",
  mote: { ...motesbas, id: "00000000-0000-4000-b100-000000000011", lage: "utan_tid", start: null, slut: null, form: "oklar", deltagare_namn: RADER[11].contact_name, bekraftat_genom: "manuell" }
});

const TIDSLINJE: Record<string, { typ: string; nar: string; rubrik: string; text: string | null; id: string | null; klar: boolean | null }[]> = {};
const UPPGIFTER: { id: string; prospect_id: string; titel: string; forfaller: string | null; klar: boolean }[] = [
  { id: "00000000-0000-4000-a000-000000000001", prospect_id: RADER[3].id, titel: "Ring och fråga om växeln", forfaller: new Date(nu + 2 * 864e5).toISOString().slice(0, 10), klar: false },
  { id: "00000000-0000-4000-a000-000000000002", prospect_id: RADER[5].id, titel: "Skicka referenskunder", forfaller: new Date(nu - 864e5).toISOString().slice(0, 10), klar: false }
];
let VYER: { id: string; namn: string; filter: Record<string, string>; created_at: string }[] = [
  { id: "00000000-0000-4000-b000-000000000001", namn: "Starka i Umeå", filter: { niva: "A", sok: "" }, created_at: iso(200) }
];
let lopnr = 1000;
export const nyttId = (serie: string) => `00000000-0000-4000-${serie}-${String(100000000000 + lopnr++).slice(-12)}`;

/**
 * Mejl som gick före P2 bär ingen sparad avsändare (`fran` null, och raden Skickat från
 * visas inte): det andra skickade bolaget visar det läget (granskningen av P2, småsak).
 */
const UTAN_SPARAD_AVSANDARE = new Set([RADER[16]?.id]);

/** Den förvalda tidslinjen för ett lead, nyast först. */
function tidslinje(r: Rad) {
  const egna = TIDSLINJE[r.id] ?? [];
  const bas = [
    // Skickat från (P2): avsändaren mejlet gick med. Exempeladressen är förhandsvisningens Snajp-adress (svar/mejl.ts).
    ...(r.skickat_at
      ? [
          {
            typ: "mejl_ut",
            nar: r.skickat_at,
            rubrik: r.amne ?? "",
            text: (r.brodtext ?? "").slice(0, 200),
            id: `m-${r.id}`,
            klar: null,
            fran: UTAN_SPARAD_AVSANDARE.has(r.id)
              ? null
              : { adress: "exempelbolaget@utskick.exempel.test", namn: "Exempelbolaget AB", svar_till: "kim@exempelbolaget.test", svar_via_snajp: false }
          }
        ]
      : []),
    ...(r.status !== "new" && r.status !== "researching" ? [{ typ: "status", nar: r.senaste_handelse_at, rubrik: `new → ${r.status}`, text: null, id: `s-${r.id}`, klar: null }] : []),
    ...UPPGIFTER.filter((u) => u.prospect_id === r.id).map((u) => ({ typ: "uppgift", nar: iso(5), rubrik: u.titel, text: u.forfaller, id: u.id, klar: u.klar })),
    { typ: "skapad", nar: r.created_at, rubrik: r.company_name, text: null, id: null, klar: null }
  ];
  // Besöken på kundens webbplats (tillägget Spårad webbplatslänk, svar/webblank.ts); tomt utan tillägget och i demon.
  return [...egna, ...webbesokFor(r.id), ...bas].sort((a, b) => (a.nar < b.nar ? 1 : -1));
}

/**
 * Utkasten för bolag utanför BOLAG: de som en körning startad i förhandsvisningen
 * eller demon hittar (svar/korningsbolag.ts lägger dem här när de skapas).
 */
export const EGNA_UTKAST = new Map<string, Exempelutkast>();
const utkastFor = (namn: string): Exempelutkast => exempelutkast(namn) ?? EGNA_UTKAST.get(namn)!;

/** Gör färdigt ett jobb som hunnit bli klart (research eller utkast), som jobbkön hade gjort. */
export function framat() {
  for (const r of RADER) {
    if (!r.klart_vid || r.klart_vid > Date.now()) continue;
    if (r.jobb === "research") {
      Object.assign(r, { status: "new", niva: "A", qualified: true, score_total: 81, motivering: utkastFor(r.company_name).signal, senaste_handelse_at: new Date().toISOString() });
    }
    if (r.jobb === "research" || r.jobb === "utkast") {
      const eget = utkastFor(r.company_name);
      Object.assign(r, {
        utkast_status: "vantar",
        utkast_skal: null,
        queue_item_id: nyttId("9000"),
        amne: eget.amne,
        brodtext: eget.brodtext
      });
    }
    r.klart_vid = null;
    r.jobb = null;
  }
}

/** Det listläget bär per rad (listvy.listrad): tomma fält utelämnas; förhandsvisningens extra fält bara via registret. */
function listrad(r: Rad): Record<string, unknown> {
  const ut: Record<string, unknown> = {};
  const status = r.jobb === "research" ? "researching" : r.status;
  const fullt: Record<string, unknown> = {
    id: r.id,
    company_name: r.company_name,
    contact_name: r.contact_name,
    contact_email: r.contact_email,
    contact_phone: r.contact_phone,
    status,
    origin: r.origin,
    niva: r.niva,
    score_total: r.score_total,
    icp_fit: r.icp_fit,
    created_at: r.created_at,
    website: r.website,
    ort: r.ort,
    arkiverad_at: r.arkiverad_at,
    pafylld: r.pafylld || null,
    pafylld_skal: r.pafylld_skal,
    utkast_status: r.jobb === "utkast" ? "skrivs" : r.utkast_status,
    utkast_skal: r.utkast_skal,
    queue_item_id: r.queue_item_id,
    skickas_tidigast: r.skickas_tidigast,
    skickat_at: r.skickat_at,
    senaste_handelse_at: r.senaste_handelse_at
  };
  for (const [k, v] of Object.entries(fullt)) if (v != null) ut[k] = v;
  if (r.motivering) ut.motivering = r.motivering.split(/(?<=[.!?])\s/)[0];
  if (r.disqualifiers?.length) ut.disqualifiers = [r.disqualifiers[0]];
  Object.assign(ut, FORHANDSTILLAGG.listrad?.(r.id) ?? {});
  return ut;
}

/** Hela prospektet (get_prospect): förhandsvisningens extra fält bara via registret. */
function heltProspekt(r: Rad): Record<string, unknown> {
  const { amne: _a, brodtext: _b, klart_vid: _k, jobb, ...resten } = r;
  return {
    ...resten,
    status: jobb === "research" ? "researching" : r.status,
    utkast_status: jobb === "utkast" ? "skrivs" : r.utkast_status,
    score_breakdown: r.niva
      ? [
          { etikett: "Storlek", utfall: "träff", motivering: `${r.anstallda} anställda, inom er gräns.`, hart: true, belagg: [{ url: r.website ?? "https://exempel.test", citat: `Vi är ${r.anstallda} medarbetare` }] }, // inte-copy: fixturens utfallsnyckel
          { etikett: "Bransch", utfall: r.niva === "C" ? "miss" : "träff", motivering: "Branschen passar det ni säljer.", hart: true }, // inte-copy: fixturens utfallsnyckel
          { etikett: "Behov", utfall: r.niva === "B" ? "delvis" : "träff", motivering: "Nämner kundkontakt som ett fokusområde.", hart: false } // inte-copy: fixturens utfallsnyckel
        ]
      : [],
    jev: r.niva ? { triage: { fit: r.niva === "A" ? 2.6 : 1.8, skulle_falla: r.niva === "C", fall_skal: r.niva === "C" ? ["för litet"] : [], stodrad: "Vi växer och söker fler kollegor." }, klassning: { sannolikhet: r.niva === "A" ? 0.71 : 0.44, trafikniva: r.niva === "A" ? "hog" : "medel" } } : null,
    ...(FORHANDSTILLAGG.prospekt?.(r.id) ?? {}),
    ...kaspr(r),
    handelser: handelserFor(r),
    handelser_utfall: utfallFor(r, jobb === "research" ? "researching" : r.status)
  };
}

/**
 * Bolagets händelser (P9, migration 204): de två första A-leadsen bär några, med påhittade
 * adresser på .test-domäner, så att panelens avsnitt Händelser går att se. Övriga har inga,
 * som de flesta bolag.
 */
function handelserFor(r: Rad): Record<string, string>[] | null {
  const a = RADER.filter((x) => x.niva === "A" && x.website);
  const dag = (n: number) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
  const slug = ascii(String(r.company_name)).slice(0, 16) || "bolaget";
  if (r.id === a[0]?.id) {
    return [
      { typ: "platsannons", rubrik: "Projektledare till kontoret i Umeå", datum: dag(4), adress: `https://platsbanken.exempel.test/annonser/${slug}-1`, kalla: "jobtech" }, // inte-copy: exempeldata
      { typ: "pressmeddelande", rubrik: `${r.company_name} öppnar ett andra kontor`, datum: dag(19), adress: `https://press.exempel.test/${slug}/andra-kontoret`, kalla: "mynewsdesk" }, // inte-copy: exempeldata
      { typ: "platsannons", rubrik: "Servicetekniker, heltid", datum: dag(37), adress: `https://platsbanken.exempel.test/annonser/${slug}-2`, kalla: "jobtech" } // inte-copy: exempeldata
    ];
  }
  if (r.id === a[1]?.id) {
    // Ett långt värdnamn: panelen visar den registrerbara domänen (granskningen S6).
    return [{ typ: "nyhet", rubrik: `${r.company_name} växer och anställer tio till`, datum: dag(11), adress: `https://nyheter.lokaltidningen-i-vasterbotten.exempel.test/${slug}`, kalla: "nyhetssokning" }]; // inte-copy: exempeldata
  }
  return null;
}

/**
 * Hämtningens utfall (granskningen S5): varje researchat lead har hämtats, ett lead i research
 * inte ännu. Det tredje A-leadet har en källa som föll, så att plattformsadmin ser skälet och
 * kunden den neutrala meningen.
 */
function utfallFor(r: Rad, status: unknown): Record<string, unknown> | null {
  if (status === "researching") return null;
  const a = RADER.filter((x) => x.niva === "A" && x.website);
  const kallor =
    r.id === a[0]?.id
      ? [{ kalla: "jobtech", utfall: "traff", antal: 2 }, { kalla: "mynewsdesk", utfall: "traff", antal: 1 }, { kalla: "nyhetssokning", utfall: "hoppad" }, { kalla: "apify", utfall: "hoppad" }]
      : r.id === a[1]?.id
        ? [{ kalla: "jobtech", utfall: "inga" }, { kalla: "mynewsdesk", utfall: "inga" }, { kalla: "nyhetssokning", utfall: "traff", antal: 1 }, { kalla: "apify", utfall: "hoppad" }]
        : r.id === a[2]?.id
          ? [{ kalla: "jobtech", utfall: "inga", cache: true }, { kalla: "mynewsdesk", utfall: "fel" }, { kalla: "nyhetssokning", utfall: "avstangt" }, { kalla: "apify", utfall: "ingen_sida" }]
          : [{ kalla: "jobtech", utfall: "inga" }, { kalla: "mynewsdesk", utfall: "inga" }, { kalla: "nyhetssokning", utfall: "avstangt" }, { kalla: "apify", utfall: "ingen_sida" }];
  return { hamtad_at: iso(30), kallor };
}

/**
 * Kontaktens källa (P12, migration 203). Kaspr är byggt men avstängt, så ingen exempelrad
 * bär källan som standard: `?kontaktkalla=kaspr` visar den på första bolaget med en
 * namngiven kontakt, så att panelens rader går att se.
 */
function kaspr(r: Rad): Record<string, unknown> {
  // Aldrig i den publika demon (lib/crm/publikdemo.test.ts): adressens testlägen gäller bara förhandsvisningen.
  const pa =
    typeof window !== "undefined" && !arPublikDemo(window.location.pathname) && new URLSearchParams(window.location.search).get("kontaktkalla") === "kaspr";
  const forsta = RADER.find((x) => x.contact_name && x.contact_email && x.website && x.status !== "researching");
  if (!pa || !forsta || r.id !== forsta.id) return {};
  return {
    kontakt_kalla: "kaspr",
    kontakt_hamtad_at: iso(26),
    kontakt_profil_url: `https://www.linkedin.com/in/${ascii(String(r.contact_name)).slice(0, 12)}-exempel`
  };
}

function json(kropp: unknown, status = 200) {
  return new Response(status === 204 ? null : JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const synlig = (r: Rad, bortvalda: boolean, arkiverade: boolean) => {
  if (Boolean(r.arkiverad_at) !== arkiverade) return false;
  if (arkiverade) return true;
  const bortvald = (r.niva === "C" || r.qualified === false) && !r.pafylld;
  return bortvald === bortvalda;
};

/** Raderna listan visar (inte bortvalda, inte arkiverade). Översiktens fördelning räknar på samma
 *  rader (svar/oversikt.ts), som backenden gör (listvy.synliga). */
export const aktivaRader = (): Rad[] => RADER.filter((r) => synlig(r, false, false));

/** Svarar på Iris-vägarna, och `null` för allt annat. */
/** Arbetsytans medlemmar, samma personer som teamet i inställningarna (svar/konto.ts). */
const MEDLEMMAR = [
  { id: "m-4", label: "Alex Exempel", role: "saljare" },
  { id: "m-1", label: "Kim Exempel", role: "owner", sjalv: true },
  { id: "m-2", label: "Robin Exempel", role: "admin" },
  { id: "m-3", label: "Sam Exempel", role: "viewer" }
];

export function svaraIris(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();
  const vanta = (svar: () => Response) => new Promise<Response>((r) => setTimeout(() => r(svar()), 160));
  framat();
  const hitta = (id: string) => RADER.find((r) => r.id === id);
  const saknas = () => json({ detail: "Prospektet finns inte." }, 404);

  if (v === "/prospects" && metod === "GET") {
    return vanta(() => {
      const bort = url.searchParams.get("bortvalda") === "1";
      const ark = url.searchParams.get("arkiverade") === "1";
      return json({ prospects: RADER.filter((r) => synlig(r, bort, ark)).map(listrad), fler: false, nasta: RADER.length });
    });
  }
  if (v === "/uppgifter" && metod === "GET") return vanta(() => json({ uppgifter: UPPGIFTER.filter((u) => !u.klar) }));
  if (v === "/vyer" && metod === "GET") return vanta(() => json({ vyer: VYER }));
  if (v === "/vyer" && metod === "POST") {
    return vanta(() => {
      const namn = String(kropp.namn ?? "").trim();
      if (!namn) return json({ detail: "Vyn saknar namn." }, 422);
      const ny = { id: nyttId("b000"), namn, filter: (kropp.filter ?? {}) as Record<string, string>, created_at: new Date().toISOString() };
      VYER = [...VYER, ny];
      return json({ vy: ny }, 201);
    });
  }
  const vy = v.match(/^\/vyer\/([^/]+)$/);
  if (vy && metod === "DELETE") {
    return vanta(() => {
      VYER = VYER.filter((x) => x.id !== vy[1]);
      return json(null, 204);
    });
  }
  if (v === "/prospects/arkivera" && metod === "POST") {
    return vanta(() => {
      const ids = (kropp.ids as string[]) ?? [];
      const arkivera = kropp.arkivera !== false;
      let installda = 0;
      const traffar = RADER.filter((r) => ids.includes(r.id));
      for (const r of traffar) {
        r.arkiverad_at = arkivera ? new Date().toISOString() : null;
        if (arkivera && (r.utkast_status === "vantar" || r.utkast_status === "godkant")) {
          r.utkast_status = "avvisat";
          r.queue_item_id = null;
          installda++;
        }
      }
      return json({ ids: traffar.map((r) => r.id), arkiverad: arkivera, installda_utskick: installda });
    });
  }
  if (v === "/prospects/radera" && metod === "POST") {
    return vanta(() => {
      const ids = (kropp.ids as string[]) ?? [];
      const raderade: string[] = [];
      const vagrade: { id: string; skal: string }[] = [];
      for (const id of ids) {
        const r = hitta(id);
        if (!r) vagrade.push({ id, skal: "finns_inte" });
        else if (r.skickat_at) vagrade.push({ id, skal: "kontaktad" });
        else {
          RADER.splice(RADER.indexOf(r), 1);
          raderade.push(id);
        }
      }
      return json({ raderade, vagrade });
    });
  }
  if (v === "/prospects/processa-om" && metod === "POST") {
    return vanta(() => {
      const ids = [...new Set((kropp.prospect_ids as string[]) ?? [])];
      const scope = String(kropp.scope ?? "research_and_draft");
      const hittade = ids.map(hitta).filter((r): r is Rad => Boolean(r));
      if (!hittade.length) return json({ detail: "Inga av de valda prospekten finns." }, 404);
      const pagar = hittade.filter((r) => r.jobb).map((r) => r.id);
      const hoppade = scope === "utkast" || kropp.ersatt ? hittade.filter((r) => r.skickat_at && !r.jobb).map((r) => r.id) : [];
      const koa = hittade.filter((r) => !pagar.includes(r.id) && !hoppade.includes(r.id));
      for (const [n, r] of koa.entries()) {
        r.jobb = scope === "utkast" ? "utkast" : "research";
        r.klart_vid = Date.now() + 6000 + n * 1500;
        if (r.jobb === "utkast") r.queue_item_id = null;
      }
      return json({ jobs: koa.map((r) => ({ job_id: nyttId("c000"), prospect_id: r.id })), scope, count: koa.length, fase: scope === "utkast" ? "skriver" : "research", hoppade_over: hoppade, pagar_redan: pagar }, 202);
    });
  }
  if (v === "/uppfoljningar/skapa" && metod === "POST") {
    return vanta(() => {
      const ids = (kropp.prospect_ids as string[]) ?? [];
      const skickade = ids.filter((id) => hitta(id)?.skickat_at);
      // Uppföljningen skrivs som ett jobb (backenden: `_lagg_prospektjobb`), klart efter några sekunder.
      skickade.forEach((id, n) => Object.assign(hitta(id) as Rad, { jobb: "utkast", klart_vid: Date.now() + 8000 + n * 2500 }));
      return json({ count: skickade.length, jobs: skickade.map((id) => ({ prospect_id: id })), hoppade: { inget_skickat: ids.filter((id) => !skickade.includes(id)) } }, 202);
    });
  }
  if (v === "/config" && metod === "PUT") return vanta(() => json({ ok: true, autonomy: kropp.autonomy }));

  const uppgift = v.match(/^\/uppgifter\/([^/]+)$/);
  if (uppgift && metod === "PATCH") {
    return vanta(() => {
      const u = UPPGIFTER.find((x) => x.id === uppgift[1]);
      if (!u) return json({ detail: { code: "finns_inte", message: "Not found.", meddelande: "Finns inte." } }, 404);
      u.klar = kropp.klar === true;
      return json({ uppgift: u });
    });
  }

  const ko = v.match(/^\/queue\/([^/]+)(\/approve|\/reject)?$/);
  if (ko) {
    const r = RADER.find((x) => x.queue_item_id === ko[1]);
    if (!r) return vanta(() => json({ detail: { kod: "finns_inte", code: "finns_inte", message: "Utkastet finns inte.", meddelande: "Utkastet finns inte.", message_en: "The draft does not exist." } }, 404));
    if (metod === "PUT" && !ko[2]) {
      return vanta(() => {
        const amne = String(kropp.subject ?? "").trim();
        const text = String(kropp.brodtext ?? "").trim();
        if (!amne || !text) return json({ detail: "Ämnesrad och text får inte vara tomma." }, 422);
        Object.assign(r, { amne, brodtext: text });
        return json({ id: ko[1], subject: amne });
      });
    }
    if (ko[2] === "/approve" && metod === "POST") {
      return vanta(() => {
        if (r.utkast_status === "stoppat") return json({ id: ko[1], status: "blocked", utfall: "blocked", besked: `Stoppat av en sändspärr: ${r.utkast_skal}`, skal: r.utkast_skal });
        Object.assign(r, { utkast_status: "godkant", skickas_tidigast: new Date(nu + 15 * 36e5).toISOString() });
        return json({ id: ko[1], status: "queued", utfall: "requeued", besked: "Godkänt. Mejlet skickas i tur och ordning från kön, vardagar från 08:00.", skal: null });
      });
    }
    if (ko[2] === "/reject" && metod === "POST") {
      return vanta(() => {
        if (!["vantar", "godkant", "koad"].includes(r.utkast_status)) return json({ detail: "Utkastet är redan hanterat." }, 409);
        Object.assign(r, { utkast_status: "avvisat", queue_item_id: null });
        return json({ id: ko[1], status: "cancelled" });
      });
    }
  }

  if (v === "/medlemmar" && metod === "GET") return vanta(() => json({ medlemmar: MEDLEMMAR }));

  const ansvarig = v.match(/^\/prospects\/([^/]+)\/ansvarig$/);
  if (ansvarig && metod === "PUT") {
    const r = hitta(ansvarig[1]);
    if (!r) return vanta(saknas);
    return vanta(() => {
      const ny = typeof kropp.ansvarig_anvandare === "string" ? kropp.ansvarig_anvandare : null;
      if (ny && !MEDLEMMAR.some((m) => m.id === ny)) {
        return json({ detail: { code: "okand_medlem", message: "The member is not in the workspace.", meddelande: "Medlemmen finns inte i arbetsytan." } }, 422);
      }
      r.ansvarig_anvandare = ny;
      return json({ prospect: heltProspekt(r) });
    });
  }

  const post = v.match(/^\/prospects\/([^/]+)(?:\/(utkast|tidslinje|befordra|degradera|samtal|anteckningar|uppgifter))?$/);
  if (post) {
    const r = hitta(post[1]);
    const del = post[2];
    if (!r) return vanta(saknas);
    if (!del && metod === "GET") return vanta(() => json({ prospect: heltProspekt(r), sources: r.website ? [r.website, `${r.website}/om-oss`] : [] }));
    if (!del && metod === "PATCH") {
      return vanta(() => {
        if ("status" in kropp) {
          const forra = r.status;
          r.status = String(kropp.status);
          r.senaste_handelse_at = new Date().toISOString();
          (TIDSLINJE[r.id] ??= []).unshift({ typ: "status", nar: r.senaste_handelse_at, rubrik: `${forra} → ${r.status}`, text: null, id: nyttId("d000"), klar: null });
        }
        if ("qualified" in kropp) r.qualified = kropp.qualified as boolean;
        return json({ prospect: heltProspekt(r) });
      });
    }
    if (del === "utkast") {
      return vanta(() => {
        const status = r.jobb === "utkast" ? "skrivs" : r.utkast_status;
        const bas = { utkast_status: status, utkast_skal: r.utkast_skal, queue_item_id: r.queue_item_id, skickas_tidigast: r.skickas_tidigast, skickat_at: r.skickat_at, utkast_regel: null };
        if (!r.brodtext || r.jobb === "utkast") return json({ utkast: null, thread_id: null, ...bas });
        const svans = "Med vänliga hälsningar\nKim Exempel\nExempelbolaget AB\n\nExempelbolaget AB, 559900-0000, Exempelgatan 1, 901 00 Umeå. Vill du inte få fler mejl? Svara Avregistrera.";
        return json({ utkast: { id: nyttId("e000"), subject: r.amne, body: `${r.brodtext}\n\n${svans}`, brodtext: r.brodtext, svans }, thread_id: nyttId("f000"), signatur: { text: "Kim Exempel\nExempelbolaget AB" }, ...bas });
      });
    }
    if (del === "tidslinje") return vanta(() => json({ handelser: tidslinje(r) }));
    if (del === "anteckningar" && metod === "POST") {
      return vanta(() => {
        const text = String(kropp.text ?? "").trim();
        if (!text) return json({ detail: "Anteckningen är tom." }, 422);
        const h = { typ: "anteckning", nar: new Date().toISOString(), rubrik: "", text, id: nyttId("d000"), klar: null };
        (TIDSLINJE[r.id] ??= []).unshift(h);
        return json({ anteckning: { id: h.id, text } }, 201);
      });
    }
    if (del === "uppgifter" && metod === "POST") {
      return vanta(() => {
        const titel = String(kropp.titel ?? "").trim();
        if (!titel) return json({ detail: "Uppgiften saknar titel." }, 422);
        const u = { id: nyttId("a000"), prospect_id: r.id, titel, forfaller: (kropp.forfaller as string | null) ?? null, klar: false };
        UPPGIFTER.push(u);
        return json({ uppgift: u }, 201);
      });
    }
    if (del === "samtal" && metod === "POST") {
      return vanta(() => {
        const utfall = String(kropp.utfall ?? "");
        if (utfall === "kontakta_inte") Object.assign(r, { status: "suppressed", utkast_status: r.utkast_status === "vantar" ? "avvisat" : r.utkast_status, queue_item_id: null });
        (TIDSLINJE[r.id] ??= []).unshift({ typ: "samtal", nar: new Date().toISOString(), rubrik: utfall, text: (kropp.anteckning as string) ?? null, id: nyttId("d000"), klar: null });
        return json({ samtal: { id: nyttId("d000"), utfall } }, 201);
      });
    }
    if (del === "degradera" && metod === "POST") {
      return vanta(() => {
        const andrad = r.origin !== "test" && r.origin !== "example";
        if (andrad) r.origin = "test";
        return json({ prospect: heltProspekt(r), andrad });
      });
    }
    if (del === "befordra" && metod === "POST") {
      return vanta(() => {
        if (r.origin !== "test" && r.origin !== "example") return json({ prospect: heltProspekt(r), andrad: false });
        Object.assign(r, Object.fromEntries(Object.entries({ orgnr: kropp.orgnr, website: kropp.website, contact_email: kropp.contact_email }).filter(([, x]) => x)));
        // Samma meningar som befordran.py:saknade_falt: hela meningar skrivna för kunden, inte fältnamn.
        const brister = [
          !/^\d{6}-?\d{4}$/.test((r.orgnr ?? "").trim()) ? "Organisationsnummer saknas eller är ogiltigt. Ange ett riktigt org.nr, till exempel 556824-9022." : null,
          !r.website || /\.(example|invalid)(\/|$)/.test(r.website) ? "Webbplatsen saknas eller är en exempeladress (t.ex. .example). Ange bolagets riktiga webbplats." : null,
          !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test((r.contact_email ?? "").trim()) ? "E-postadress saknas eller ser inte ut som en giltig adress." : null
        ].filter(Boolean);
        if (brister.length) return json({ detail: { message: "Prospektet saknar det som krävs för att flyttas över.", saknas: brister } }, 422);
        r.origin = "manual";
        return json({ prospect: heltProspekt(r), andrad: true, orgnr_hamtat: false });
      });
    }
  }
  return null;
}
