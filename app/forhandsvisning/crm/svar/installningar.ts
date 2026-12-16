/**
 * Förhandsvisningens svar för Iris inställningar (steg 4.5), i backendens form
 * (snajp-support/app/api/leads.py, integrationer.py):
 *
 * - `GET  /leads/config` → hela konfigen med `options`; `PUT /leads/config` slår ihop
 *   fältvis och svarar med autonomin, målgruppen, överlämningen, automationen, synken
 *   och signaturen. Målgruppens fel och auto_send-grinden svarar 422 med backendens
 *   meningar; signaturens och produkternas gränser som pydantic-422 med `loc`.
 * - `GET  /leads/profil`, `POST /leads/profil/tolka-om` → `{ profil }`
 * - `GET  /leads/jev/statistik` → förbedömningens träffsäkerhet
 * - `GET  /integrationer` → `{ integrationer }` med hemligheternas NAMN, aldrig värden
 * - `GET  /agent/onskemal/leads`, `POST .../forhandsgranska`, `PUT`, `POST .../aterstall/{id}`
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test), märkt som exempel här och
 * bara här. Skrivningar ändrar datan tills sidan laddas om, så att flödet går att följa.
 */
import { forhandsMejl } from "./mejl";

import { arPublikDemo } from "@/lib/crm/forhandsvisning";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();

function json(kropp: unknown, status = 200) {
  return new Response(status === 204 ? null : JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const pydantisk = (loc: (string | number)[], type: string, msg: string) => json({ detail: [{ loc: ["body", ...loc], type, msg }] }, 422);

type Autonomi = "draft" | "first_contact" | "meeting" | "auto_send";

const BESKRIVNING: Record<Autonomi, string> = {
  draft: "Agenten researchar och skriver. Ingenting skickas förrän du tryckt skicka.",
  first_contact: "Agenten skickar första mejlet självt. Uppföljningar väntar på dig.",
  meeting: "Agenten får driva samtalet till ett bokat möte och skickar uppföljningar självt. Svar i ett samtal väntar fortfarande på dig.",
  auto_send: "Agenten skickar självt, även uppföljningar. Kräver ifylld målgrupp, produktbeskrivning och egen avsändardomän, och de tre första utskicken granskas ändå manuellt."
};

const REGIONER = [
  { value: "umea", label: "Umeåregionen (Umeå, Vännäs, Nordmaling)" },
  { value: "skelleftea", label: "Skellefteåregionen (Skellefteå, Norsjö)" },
  { value: "lulea", label: "Luleåregionen (Luleå, Boden, Piteå)" },
  { value: "goteborg", label: "Göteborgsregionen (Göteborg, Mölndal, Partille)" },
  { value: "stockholm", label: "Stockholmsregionen (Stockholm, Solna, Sundbyberg)" },
  { value: "malmo", label: "Malmöregionen (Malmö, Lund, Burlöv)" }
];
const SNI = [
  { value: "41.200", label: "41.200 Byggande av hus" },
  { value: "43.210", label: "43.210 Elinstallationer" },
  { value: "43.220", label: "43.220 VVS-arbeten" },
  { value: "45.200", label: "45.200 Underhåll och reparation av motorfordon" },
  { value: "49.410", label: "49.410 Vägtransport, godstrafik" },
  { value: "62.010", label: "62.010 Dataprogrammering" },
  { value: "69.201", label: "69.201 Redovisning och bokföring" },
  { value: "71.121", label: "71.121 Teknisk konsultverksamhet" }
];

// Exempel: Exempelbolaget AB säljer telefoni och växel till mindre bolag i Norrland.
const KONFIG = {
  autonomy: "draft" as Autonomi,
  icp: {
    industries: ["Bygg", "Fastighetsservice", "Transport"],
    exclude_industries: ["Bemanning"],
    geography: ["Umeå", "Skellefteå"],
    roles: ["VD", "Ekonomichef"],
    must_have: ["Egen kundtjänst"],
    deal_breakers: ["Under 5 anställda"],
    company_size: { min: 5 as number | null, max: 50 as number | null },
    geo: ["umea", "skelleftea"],
    sni_codes: ["41.200", "43.220"],
    exclude_sni: [] as string[],
    exclude_domains: [] as string[],
    size: { anstallda_min: 5 as number | null, anstallda_max: 50 as number | null, omsattning_min: null, omsattning_max: null },
    max_prospects_per_run: 25
  },
  eskalering: { osaker_kvalificering: true, kvalificeringstroskel: 60, prisfragor: true, negativt_svar: true, juridik: false },
  svarston: { ton: "avslappnad", tilltal: "spegla", avslutning: "halsningar" } as Record<string, string>,
  automation: {
    per_typ: {
      iris: { utkast_auto: true, uppfoljning_dagar: 4 },
      lista: { utkast_auto: true, uppfoljning_dagar: 4 },
      import: { utkast_auto: true, uppfoljning_dagar: 5 },
      inkorg: { utkast_auto: false, uppfoljning_dagar: 4 }
    } as Record<string, { utkast_auto: boolean; uppfoljning_dagar: number }>,
    jev_bortval: true,
    autopilot: { pa: false, leads_per_dag: 10 },
    struktur: "produkt" as "produkt" | "a" | "b",
    max_uppfoljningar: 2
  },
  crm_synk: { leverantor: "hubspot" as "hubspot" | "pipedrive" | null, integration_id: "00000000-0000-4000-9000-000000000001" as string | null },
  signatur: {
    aktiv: true,
    namn: "Kim Exempel",
    titel: "Säljchef",
    verksamhet: "Exempelbolaget | Telefoni för företag",
    telefon: "070-174 06 12",
    epost: "kim@exempelbolaget.test",
    ort: "Umeå",
    webb: "exempelbolaget.test",
    bolag: "Exempelbolaget AB",
    logotyp_url: ""
  } as Record<string, string | boolean>,
  produkter: [
    { namn: "Företagsväxel", nytta: "Alla samtal når rätt person, även när ni är ute på jobb." },
    { namn: "Mobilabonnemang", nytta: "Ett pris per anställd och ingen bindningstid." }
  ],
  segment: [
    { bransch: "Bygg", varfor: "Många samtal från kunder medan hantverkarna är ute." },
    { bransch: "Fastighetsservice", varfor: "Felanmälningar dygnet runt." }
  ],
  offentlig_sektor: false,
  webbplats_kravs: true,
  behov: "",
  // Mötesinställningarna (planen 2026-12-04, del E och F), i moten.normalisera:s form. Ingen vald värd: ägaren.
  moten: {
    tidszon: "Europe/Stockholm",
    langd_minuter: 30,
    dagar: [0, 1, 2, 3, 4],
    fran: "09:00",
    till: "16:00",
    form: "teams",
    vard_user_id: null as string | null
  }
};

/** Signaturen som backenden lämnar ut den: `null` när den är avstängd eller saknar namn (signatur.normalisera). */
function signatur() {
  const s = KONFIG.signatur;
  if (s.aktiv === false || !String(s.namn ?? "").trim()) return null;
  return Object.fromEntries(Object.entries(s).filter(([k, v]) => k !== "aktiv" && typeof v === "string" && v.trim() && !(k === "logotyp_url" && !v.startsWith("https://"))));
}

/** `?automationsval=a|b` i förhandsvisningen: automationen har ett sparat A eller B (testvyns rad, granskningen av P6, T1). */
function automation() {
  const val = typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get("automationsval");
  return val === "a" || val === "b" ? { ...KONFIG.automation, struktur: val } : KONFIG.automation;
}

function svarskonfig() {
  return {
    autonomy: KONFIG.autonomy,
    autonomy_description: BESKRIVNING[KONFIG.autonomy],
    icp: KONFIG.icp,
    eskalering: KONFIG.eskalering,
    svarston: KONFIG.svarston,
    automation: automation(),
    crm_synk: KONFIG.crm_synk,
    signatur: signatur(),
    moten: KONFIG.moten
  };
}

function helkonfig() {
  return {
    ...svarskonfig(),
    autonomy_levels: (Object.keys(BESKRIVNING) as Autonomi[]).map((value) => ({ value, description: BESKRIVNING[value] })),
    produkter: KONFIG.produkter,
    segment: KONFIG.segment,
    offentlig_sektor: KONFIG.offentlig_sektor,
    webbplats_kravs: KONFIG.webbplats_kravs,
    behov: KONFIG.behov,
    options: { geo: REGIONER, sni: SNI, max_prospects_per_run_tak: 100, smaforetag_anstallda: [1, 49] }
  };
}

/** PUT /leads/config: samma prövningar som backenden (icp.validate_icp, schemas.py, kan_aktivera_auto_send). */
function sparaKonfig(k: Record<string, unknown>): Response {
  if (typeof k.autonomy === "string") {
    // Backendens grind (autonomy.kan_aktivera_auto_send): utan en avsändare som är klar går automatiskt utskick inte att slå på.
    if (k.autonomy === "auto_send" && forhandsMejl().idag.hinder) {
      return json({ detail: "Automatiskt utskick går inte att aktivera än. Ingen avsändare är klar. Välj hur ni skickar under Inställningar › Mejl." }, 422);
    }
    KONFIG.autonomy = k.autonomy as Autonomi;
  }
  if (k.icp && typeof k.icp === "object") {
    const icp = k.icp as typeof KONFIG.icp;
    for (const g of icp.geo ?? []) {
      if (!REGIONER.some((r) => r.value === g)) return json({ detail: `Okänd region '${g}'. Kända regioner: ${REGIONER.map((r) => r.value).join(", ")}.` }, 422);
    }
    const lo = icp.size?.anstallda_min ?? icp.company_size?.min ?? null;
    const hi = icp.size?.anstallda_max ?? icp.company_size?.max ?? null;
    if (lo != null && hi != null && lo > hi) {
      return json({ detail: `Antal anställda: undre gränsen (${lo} anställda) är högre än den övre (${hi} anställda).` }, 422);
    }
    KONFIG.icp = { ...KONFIG.icp, ...icp, company_size: { min: lo, max: hi }, size: { ...KONFIG.icp.size, anstallda_min: lo, anstallda_max: hi } };
  }
  if (k.eskalering && typeof k.eskalering === "object") KONFIG.eskalering = { ...KONFIG.eskalering, ...(k.eskalering as object) };
  if (k.svarston && typeof k.svarston === "object") KONFIG.svarston = { ...KONFIG.svarston, ...(k.svarston as Record<string, string>) };
  if (k.automation && typeof k.automation === "object") {
    const a = k.automation as { per_typ?: Record<string, object>; jev_bortval?: boolean; autopilot?: object; struktur?: "produkt" | "a" | "b"; max_uppfoljningar?: number };
    for (const [typ, falt] of Object.entries(a.per_typ ?? {})) KONFIG.automation.per_typ[typ] = { ...KONFIG.automation.per_typ[typ], ...falt };
    if (typeof a.jev_bortval === "boolean") KONFIG.automation.jev_bortval = a.jev_bortval;
    if (a.struktur) KONFIG.automation.struktur = a.struktur;
    if (typeof a.max_uppfoljningar === "number") KONFIG.automation.max_uppfoljningar = a.max_uppfoljningar;
    if (a.autopilot) KONFIG.automation.autopilot = { ...KONFIG.automation.autopilot, ...a.autopilot };
  }
  if (k.crm_synk && typeof k.crm_synk === "object") KONFIG.crm_synk = k.crm_synk as typeof KONFIG.crm_synk;
  if (k.signatur && typeof k.signatur === "object") {
    const s = k.signatur as Record<string, string | boolean>;
    if (!String(s.namn ?? "").trim()) return pydantisk(["signatur", "namn"], "string_too_short", "String should have at least 1 character");
    const lang = Object.entries(s).find(([f, v]) => typeof v === "string" && v.length > (f === "logotyp_url" ? 500 : 200));
    if (lang) return pydantisk(["signatur", lang[0]], "string_too_long", "String should have at most 200 characters");
    KONFIG.signatur = s;
  }
  if (Array.isArray(k.produkter)) {
    if (k.produkter.length > 8) return pydantisk(["produkter"], "too_long", "List should have at most 8 items");
    KONFIG.produkter = k.produkter as typeof KONFIG.produkter;
  }
  if (Array.isArray(k.segment)) {
    if (k.segment.length > 6) return pydantisk(["segment"], "too_long", "List should have at most 6 items");
    KONFIG.segment = k.segment as typeof KONFIG.segment;
  }
  if (typeof k.offentlig_sektor === "boolean") KONFIG.offentlig_sektor = k.offentlig_sektor;
  if (typeof k.webbplats_kravs === "boolean") KONFIG.webbplats_kravs = k.webbplats_kravs;
  if (typeof k.behov === "string") KONFIG.behov = k.behov.trim();
  if (k.moten && typeof k.moten === "object") {
    const m = k.moten as Partial<typeof KONFIG.moten> & { vard_user_id?: string | null };
    KONFIG.moten = { ...KONFIG.moten, ...m, vard_user_id: m.vard_user_id === undefined ? KONFIG.moten.vard_user_id : m.vard_user_id || null };
  }
  return json(svarskonfig());
}

// Iris-profilen för exemplet, i profil.py:s form.
function profil(tolkad: boolean) {
  return {
    kalla: "ai",
    egen_bransch: "Telekom",
    erbjudande: "Företagsväxel och mobilabonnemang för mindre bolag",
    malgrupp: "Bolag med 5 till 50 anställda som tar emot många kundsamtal",
    branscher: ["Bygg", "Fastighetsservice", "Transport"],
    undvik_branscher: ["Bemanning"],
    kommuner: ["Umeå", "Skellefteå"],
    omraden: [],
    geo_prioritet: [
      { etikett: "Umeå", postnr_prefix: ["90"] },
      { etikett: "Skellefteå", postnr_prefix: ["93"] }
    ],
    anstallda_min: KONFIG.icp.size.anstallda_min,
    anstallda_max: KONFIG.icp.size.anstallda_max,
    utan_webbplats: !KONFIG.webbplats_kravs,
    kriterier: [
      { id: "k1", text: "Tar emot kundsamtal under arbetstid", krav: "maste", kallmening: "Vi hjälper bolag där samtalen kommer medan alla är ute på jobb." },
      { id: "k2", text: "Har egen kundtjänst", krav: "maste", kallmening: "Kundens filter: Egen kundtjänst" },
      { id: "k3", text: "Växer eller anställer", krav: "bor", kallmening: tolkad ? "Bolag som växer behöver en växel som växer med dem." : "Vi passar bäst för bolag som växer." }
    ],
    uteslut: [{ text: "Bemanning", kallmening: "Kundens filter: Bemanning" }, { text: "Offentlig sektor och skolor", kallmening: "" }],
    roller: ["VD", "Ekonomichef"],
    otolkat: tolkad ? [] : ["Helst bolag som inte redan har bytt operatör det senaste året."]
  };
}
let tolkad = false;

const STATISTIK = {
  lage: "skugga",
  triagerade: 184,
  bedomda_efter_triage: 151,
  jev_skulle_falla: 46,
  falska_bortval: 3,
  falska_bortval_andel: 0.065,
  klassade: 120,
  klassning_overens_med_niva: 0.82
};

const INTEGRATIONER = [
  { id: "00000000-0000-4000-9000-000000000001", typ: "http", namn: "HubSpot, exempel", beskrivning: "", konfig: {}, hemligheter: { api_key: "" }, aktiv: true, created_at: iso(900), updated_at: iso(200) },
  { id: "00000000-0000-4000-9000-000000000002", typ: "http", namn: "Orderuppslag, exempel", beskrivning: "", konfig: {}, hemligheter: {}, aktiv: true, created_at: iso(700), updated_at: iso(300) }
];

// Önskemålen till Iris: dokumentet och versionerna, nyast först.
let lopnr = 3;
const VERSIONER: { id: string; created_at: string; content: string; feedback: string }[] = [
  {
    id: "v2",
    created_at: iso(30),
    content: "Skriv kort och sakligt. Nämn aldrig priser i första mejlet.\nTilltala mottagaren med förnamn när det finns.",
    feedback: "Använd förnamn när vi har det, det känns mer personligt."
  },
  { id: "v1", created_at: iso(240), content: "Skriv kort och sakligt. Nämn aldrig priser i första mejlet.", feedback: "Mejlen är för långa, och priset ska inte stå i det första." }
];

function bakaIn(dokument: string, feedback: string) {
  const ny = feedback.trim().replace(/\s+/g, " ");
  const rader = dokument.split("\n").filter(Boolean);
  const andringar = [{ typ: "lagg_till", ny, skal: "Önskemålet saknades i dokumentet." }] as { typ: string; befintlig?: string; ny?: string; skal?: string }[];
  if (rader.length > 1) {
    andringar.push({
      typ: "ersatt",
      befintlig: rader[0],
      ny: `${rader[0].replace(/\.$/, "")}, högst fem meningar.`,
      skal: "Önskemålet om korta mejl blir tydligare med ett tak."
    });
    rader[0] = andringar[1].ny ?? rader[0];
  }
  return {
    dokument: [...rader, ny].join("\n"),
    andringar,
    sammanfattning: "Önskemålet läggs till sist, och det första stycket skärps.",
    varning: /pris/i.test(ny) ? "Iris nämner aldrig ett pris som inte står i era erbjudanden, oavsett önskemålen." : undefined
  };
}

/** Svarar på inställningarnas vägar, och `null` för allt annat. */
/** Foten som backenden lämnar (leads_tools.provfot): textdelen, med provlänken. */
const PROVFOT = {
  sv: [
    "--",
    "Exempelbolaget AB, org.nr 556000-0000",
    "Storgatan 1, 903 26 Umeå",
    "Du får mejlet därför att din adress är hämtad ur offentliga företagsuppgifter och vi vill ta en första affärskontakt. Exempelbolaget AB är personuppgiftsansvarig, och du kan invända mot behandlingen eller få dina uppgifter raderade.",
    "Så behandlar Exempelbolaget AB personuppgifter: https://exempelbolaget.se/integritetspolicy",
    "Vill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/prov"
  ].join("\n"),
  en: [
    "--",
    "Exempelbolaget AB, org.nr 556000-0000",
    "Storgatan 1, 903 26 Umeå",
    "Du får mejlet därför att din adress är hämtad ur offentliga företagsuppgifter och vi vill ta en första affärskontakt. Exempelbolaget AB är personuppgiftsansvarig, och du kan invända mot behandlingen eller få dina uppgifter raderade.",
    "Så behandlar Exempelbolaget AB personuppgifter: https://exempelbolaget.se/integritetspolicy",
    "Don't want more emails from us? Click here: https://snajp.se/a/prov?l=en"
  ].join("\n")
};

/** Den minimala foten: bolaget med org.nr, policylänken och avregistreringen (raderna 1, 4 och 5). */
function minimalFot(fot: string): string {
  const rader = fot.split("\n");
  return [rader[0], rader[1], rader[4], rader[5]].join("\n");
}

/** Kundens egen fot i förhandsvisningen, eller null när standardfoten gäller. */
let egenFot: { text: string; policytext: string; avregistreringstext: string } | null = null;
/** Länken så som den står i PROVFOT. `policyUrl` är den som gäller: fotkortet kan ändra den. */
const POLICY_URL = "https://exempelbolaget.se/integritetspolicy";
let policyUrl = POLICY_URL;
const PROVLANK = "https://snajp.se/a/prov";

/** Foten som backendens `_fotvy` lämnar den: texten som går ut, standardfoten och det editorn behöver. */
function fotvy() {
  // `?fot=minimal` i sidans adress visar kundvalet med den minimala foten (utskicksfot.minimalfot).
  const minimal = (typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get("fot")) === "minimal";
  // Utan policylänk bär Snajps fot ingen policyrad; annars länken som gäller nu.
  const medLank = (fot: string) =>
    policyUrl ? fot.split(POLICY_URL).join(policyUrl) : fot.split(String.fromCharCode(10)).filter((rad) => !rad.includes(POLICY_URL)).join(String.fromCharCode(10));
  const person = { sv: medLank(minimal ? minimalFot(PROVFOT.sv) : PROVFOT.sv), en: medLank(minimal ? minimalFot(PROVFOT.en) : PROVFOT.en) };
  const funktion = minimal ? person : { sv: medLank(utanStycket(PROVFOT.sv)), en: medLank(utanStycket(PROVFOT.en)) };
  const egen = (sprak: "sv" | "en") =>
    ["--", ...egenFot!.text.split(String.fromCharCode(10)).filter((r) => r.trim()), `${egenFot!.policytext}: ${policyUrl}`, `${egenFot!.avregistreringstext}: ${PROVLANK}${sprak === "en" ? "?l=en" : ""}`].join(String.fromCharCode(10));
  return {
    fot: egenFot ? { sv: egen("sv"), en: egen("en") } : person,
    fot_standard: person,
    // Till en funktionsadress: utan stycket om personuppgifter (rad 3).
    fot_standard_funktion: funktion,
    // Snajps hela fot, också när kundvalet är den minimala.
    fot_fullstandig: { sv: medLank(PROVFOT.sv), en: medLank(PROVFOT.en) },
    fot_minimal: minimal || Boolean(egenFot),
    fotredigering: {
      egen: egenFot,
      egen_ur_bruk: null,
      standard: { text: "Exempelbolaget AB, org.nr 556000-0000", policytext: "Så behandlar Exempelbolaget AB personuppgifter", avregistreringstext: "Vill du inte få fler mejl från oss" },
      foretagsnamn: "Exempelbolaget AB",
      policy_url: policyUrl,
      provlank: PROVLANK
    }
  };
}

/** Adressen så som backenden sparar den: https:// läggs till när det saknas. */
const somLank = (skrivet: string) => (/^https?:\/\//i.test(skrivet.trim()) ? skrivet.trim() : `https://${skrivet.trim()}`);

/** Standardfoten till en funktionsadress: allt utom stycket om personuppgifter. */
function utanStycket(fot: string): string {
  return fot.split(String.fromCharCode(10)).filter((_, i) => i !== 3).join(String.fromCharCode(10));
}

/** Signaturerna i förhandsvisningen (Inställningar › Mejl › Signatur). Robin har en egen. */
const SIGNATURER: {
  standard: { aktiv: boolean; html: string; galler: string; fran_falt: boolean };
  egna: Record<string, { aktiv: boolean; html: string; galler: string; fran_falt: boolean }>;
} = {
  standard: {
    aktiv: true,
    html:
      '<p><b>Kim Exempel</b><br>Försäljningschef</p><p><span style="color: #1f6f5c"><b>Exempelbolaget AB</b></span><br>Storgatan 1, 903 26 Umeå<br><a href="tel:+46701740653">070-174 06 53</a> · <a href="https://exempelbolaget.se">exempelbolaget.se</a></p><p><img src="https://www.snajp.se/epost/snajp-logga.png" alt="Snajp" width="180"></p>',
    galler: "alla",
    fran_falt: false
  },
  egna: {
    "m-2": {
      aktiv: true,
      html: "<p>Vänliga hälsningar<br><b>Robin Exempel</b><br>Kundansvarig, Exempelbolaget AB<br>070-174 06 54</p>",
      galler: "uppfoljningar",
      fran_falt: false
    }
  }
};

/**
 * Uppladdningen i förhandsvisningen. Filen lämnas till `/epost/signatur/<id>`, som i
 * utvecklingsläget håller den i minnet (app/epost/signatur/[id]/route.ts), så att bilden syns
 * i editorn under samma adressform som i drift. I den publika demon finns inget minne:
 * uppladdningen säger då ifrån i stället för att visa en trasig bild.
 */
async function laddaUppSignaturfil(kropp: Record<string, unknown>): Promise<Response> {
  const data = typeof kropp.data === "string" ? kropp.data : "";
  const mime = typeof kropp.mime === "string" ? kropp.mime : "application/octet-stream";
  const filnamn = typeof kropp.filnamn === "string" ? kropp.filnamn : "fil";
  const id = crypto.randomUUID();
  const svar = await fetch(`/epost/signatur/${id}`, { method: "POST", body: JSON.stringify({ mime, filnamn, data }) }).catch(() => null);
  if (!svar?.ok) {
    return json(
      {
        detail: {
          meddelande: "Bilder och filer går inte att ladda upp i demon. Skapa ett testkonto för att prova.",
          message: "Images and files can't be uploaded in the demo. Create a test account to try it."
        }
      },
      503
    );
  }
  return json({ id, url: `/epost/signatur/${id}`, filnamn, mime, storlek: Math.floor((data.length * 3) / 4), bild: mime.startsWith("image/") });
}

export function svaraInstallningar(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();
  const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  // Inställningar › Mejl › Signatur (Sebbe 2026-12-10): signaturerna, uppladdningen och testmejlet.
  if (v.startsWith("/leads/signaturer")) {
    if (v === "/leads/signaturer" && metod === "GET") {
      return vanta(() => json({ standard: SIGNATURER.standard, egna: SIGNATURER.egna, jag: "m-1", far_andra: true, ...fotvy() }));
    }
    // Kundens egen fot (snajp-support/app/api/leads_signatur.py: spara_fot, aterstall_fot).
    if (v === "/leads/signaturer/fot" && (metod === "PUT" || metod === "DELETE")) {
      return vanta(() => {
        const fel = (code: string, meddelande: string, message: string) => json({ detail: { code, message, meddelande } }, 422);
        const fore = policyUrl;
        if (metod === "DELETE" || kropp.egen === false) {
          if (typeof kropp.policy_url === "string") policyUrl = kropp.policy_url.trim() ? somLank(kropp.policy_url) : "";
          egenFot = null;
          return json({ ...fotvy(), utkast_uppdaterade: fore !== policyUrl ? 14 : 0, policy_url_andrad: fore !== policyUrl });
        }
        const lank = typeof kropp.policy_url === "string" ? (kropp.policy_url.trim() ? somLank(kropp.policy_url) : "") : policyUrl;
        if (!lank) return fel("fot_policylank_saknas", "Fyll först i länken till er integritetspolicy. En egen fot behöver den.", "First fill in the link to your privacy policy. A footer of your own needs it.");
        if (/\s|^https?:\/\/[^.]+$/.test(lank)) return fel("fot_policy_url", "Länken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.", "The link must be a web address, for example https://company.se/privacy.");
        const delar = { text: String(kropp.text ?? "").trim(), policytext: String(kropp.policytext ?? "").trim(), avregistreringstext: String(kropp.avregistreringstext ?? "").trim() };
        if (!`${delar.text} ${delar.policytext} ${delar.avregistreringstext}`.toLowerCase().includes("exempelbolaget ab")) {
          return fel("fot_foretagsnamn_saknas", "Foten behöver säga företagsnamnet, Exempelbolaget AB. Lagen kräver att mottagaren ser vem som skriver.", "The footer needs to state the company name, Exempelbolaget AB. The law requires that the recipient can see who is writing.");
        }
        policyUrl = lank;
        egenFot = delar;
        return json({ ...fotvy(), utkast_uppdaterade: 14, policy_url_andrad: fore !== policyUrl });
      }, 420);
    }
    const vem = v === "/leads/signaturer/standard" ? "standard" : v.match(/^\/leads\/signaturer\/anvandare\/([^/]+)$/)?.[1];
    if (vem && metod === "PUT") {
      return vanta(() => {
        const html = typeof kropp.html === "string" ? kropp.html : "";
        const galler = kropp.galler === "nya" || kropp.galler === "uppfoljningar" ? kropp.galler : "alla";
        const vy = { aktiv: Boolean(kropp.aktiv) && html.trim() !== "", html, galler, fran_falt: false };
        if (vem === "standard") SIGNATURER.standard = vy;
        else SIGNATURER.egna[decodeURIComponent(vem)] = vy;
        return json(vy);
      }, 380);
    }
    if (v === "/leads/signaturer/filer" && metod === "POST") return laddaUppSignaturfil(kropp);
    if (v === "/leads/signaturer/prov" && metod === "POST") {
      return vanta(() => json({ till: "kim@exempelbolaget.se", avsandare: "Kim Exempel <kim@exempelbolaget.se>" }), 1100);
    }
  }

  if (v === "/leads/config" && metod === "GET") return vanta(() => json(helkonfig()));
  if (v === "/leads/config" && metod === "PUT") return vanta(() => sparaKonfig(kropp), 420);
  if (v === "/leads/profil" && metod === "GET") return vanta(() => json({ profil: profil(tolkad) }), 300);
  if (v === "/leads/profil/tolka-om" && metod === "POST") {
    return vanta(() => {
      tolkad = true;
      return json({ profil: profil(true) });
    }, 1200);
  }
  if (v === "/leads/jev/statistik" && metod === "GET") return vanta(() => json(STATISTIK));
  if (v === "/integrationer" && metod === "GET") return vanta(() => json({ integrationer: INTEGRATIONER, kontextvarden: [], handelser: {} }));

  const onskemal = v.match(/^\/agent\/onskemal\/(leads|support)(\/.*)?$/);
  if (onskemal) {
    const rest = onskemal[2] ?? "";
    if (rest === "" && metod === "GET") {
      return vanta(() => json({ dokument: VERSIONER[0]?.content ?? "", max_tecken: 4000, historik: VERSIONER }));
    }
    if (rest === "/forhandsgranska" && metod === "POST") {
      return vanta(() => {
        const feedback = String(kropp.feedback ?? "");
        if (!feedback.trim()) return pydantisk(["feedback"], "string_too_short", "String should have at least 1 character");
        return json(bakaIn(VERSIONER[0]?.content ?? "", feedback));
      }, 1100);
    }
    if (rest === "" && metod === "PUT") {
      return vanta(() => {
        const rad = { id: `v${lopnr++}`, created_at: new Date().toISOString(), content: String(kropp.dokument ?? ""), feedback: String(kropp.feedback ?? "") };
        VERSIONER.unshift(rad);
        return json({ id: rad.id, dokument: rad.content });
      }, 500);
    }
    const aterstall = rest.match(/^\/aterstall\/([^/]+)$/);
    if (aterstall && metod === "POST") {
      return vanta(() => {
        const gammal = VERSIONER.find((x) => x.id === decodeURIComponent(aterstall[1]));
        if (!gammal) return json({ detail: "Versionen finns inte." }, 404);
        const rad = { id: `v${lopnr++}`, created_at: new Date().toISOString(), content: gammal.content, feedback: `Återställd version från ${gammal.created_at}` };
        VERSIONER.unshift(rad);
        return json({ id: rad.id, dokument: rad.content });
      }, 500);
    }
  }
  return null;
}
