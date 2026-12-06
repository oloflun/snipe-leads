/**
 * Förhandsvisningens svar för Iris samtal (steg 4.8), i leads-API:ts form:
 *
 * - `GET  /leads/samtal?lista=aterkoppling|ring` → `{ rader, ring_idag }` (leads_suite.py, samtal.samtalslista)
 * - `GET  /leads/samtal/antal` → `{ aterkoppling, ring }`
 * - `POST /leads/prospects/{id}/samtal` `{ utfall, aterkom_datum, anteckning }` → 201 `{ samtal }`.
 *   Okända fält avvisas med 422 (SamtalRequest, `extra: forbid`), som i backenden.
 * - `GET  /leads/prospects/{id}`, `.../utkast` och `.../tidslinje` för listornas egna bolag,
 *   så att leadets panel öppnas med samtalen i historiken.
 *
 * Listornas bolag är egna (ringlistans bolag har aldrig fått mejl och står inte bland Iris
 * leads), så att de andra vyernas förhandsvisning är som förut. Regeln för nästa samtal är
 * backendens (samtal.nasta_samtal): Ej svar två arbetsdagar fram, Återkom på datumet,
 * avslutande lämnar listan. Helgdagar hoppas inte över här.
 *
 * Efterkontrollen (P8, docs/plan-buddy/p8.md "Till gränssnittets byggare"): ringlistans rader
 * bär `kontaktspar`, `kan_bli_lead` och `lead_hinder`, och
 * `POST /leads/prospects/{id}/gor-till-lead` svarar 202 med ett researchjobb som
 * `GET /leads/jobb/{id}` stegar (köat, research, klart). Lägen i adressen:
 * `?gortilllead=budget` (429), `?gortilllead=modell` (503) och `?gortilllead=besok` (403 `kundbesok`).
 *
 * Påhittade bolag och personer (numren 070-174 06 xx, domänen .test), märkta som exempel
 * här och bara här. Skrivningar ändrar datan tills sidan laddas om.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { sparForKund, type Kontaktspar } from "@/lib/crm/iris/kontaktspar";
import { nyttId } from "./iris";

type Utfall = "ej_svar" | "aterkom" | "ej_intresserad" | "kontakta_inte" | "mote";
const UTFALL: Utfall[] = ["ej_svar", "aterkom", "ej_intresserad", "kontakta_inte", "mote"];
const AVSLUTANDE = new Set<Utfall>(["ej_intresserad", "kontakta_inte", "mote"]);
const KLARA = new Set(["lost", "suppressed", "meeting", "won"]);

type Bolag = {
  id: string;
  company_name: string;
  ort: string;
  contact_name: string | null;
  contact_role: string | null;
  contact_phone: string;
  contact_email: string | null;
  anstallda: number;
  origin: "manual" | "ring" | "iris";
  status: string;
  /** Ringbolagets sajt, när efterkontrollen hittat en. */
  website?: string | null;
  /** Efterkontrollens spår (P8). */
  spar?: Kontaktspar | null;
  /** Första mejlet (återkopplingen), i dagar sedan. */
  kontaktad: number | null;
  skapad: number;
};
type Samtal = { id: string; prospect_id: string; utfall: Utfall; aterkom_datum: string | null; anteckning: string | null; created_at: string };

const DAG = 864e5;
const sedan = (dagar: number) => new Date(Date.now() - dagar * DAG);
const datum = (d: Date) => d.toLocaleDateString("sv-SE", { timeZone: "Europe/Stockholm" });
let lopnr = 0;
const id = () => `00000000-0000-4000-8100-${String(100000000000 + lopnr++).slice(-12)}`;

/**
 * Får den som tittar se webbplatsbedömningen? Exempelbolaget AB är ingen webbyrå: bara plattformsadmin
 * (förhandsvisningens standard). `?vy=kund`, läsrollen och den publika demon ser spåret som kunden,
 * med `avvecklat` och `inte_bolagets` som `ej_vald` (efterkontroll.spar_for_kund).
 */
export function farSeWebb(): boolean {
  const q = typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search);
  return q != null && q.get("vy") !== "kund" && q.get("roll") !== "lasare" && q.get("demo") !== "yta";
}

// Exempel: inga riktiga bolag.
const BOLAG: Bolag[] = [
  { id: id(), company_name: "Hittepå Ventilation AB", ort: "Borås", contact_name: "Robin Exempel", contact_role: "VD", contact_phone: "070-174 06 31", contact_email: "robin@hittepaventilation.test", anstallda: 6, origin: "manual", status: "contacted", kontaktad: 12, skapad: 15 },
  { id: id(), company_name: "Låtsas Måleri AB", ort: "Halmstad", contact_name: "Kim Prov", contact_role: "Ägare", contact_phone: "070-174 06 32", contact_email: "kim@latsasmaleri.test", anstallda: 1, origin: "manual", status: "contacted", kontaktad: 9, skapad: 11 },
  { id: id(), company_name: "Skissad Städ AB", ort: "Umeå", contact_name: "Alex Exempelsson", contact_role: "Driftchef", contact_phone: "070-174 06 33", contact_email: "alex@skissadstad.test", anstallda: 14, origin: "manual", status: "contacted", kontaktad: 7, skapad: 10 },
  { id: id(), company_name: "Attrapp Revision AB", ort: "Luleå", contact_name: null, contact_role: null, contact_phone: "070-174 06 34", contact_email: "info@attrapprevision.test", anstallda: 3, origin: "manual", status: "contacted", kontaktad: 5, skapad: 8 },
  { id: id(), company_name: "Modellbygget AB", ort: "Örebro", contact_name: "Sam Testsson", contact_role: "VD", contact_phone: "070-174 06 35", contact_email: "sam@modellbygget.test", anstallda: 22, origin: "manual", status: "contacted", kontaktad: 3, skapad: 6 },
  {
    id: id(), company_name: "Exempel Bygg Norr AB", ort: "Skellefteå", contact_name: "Eva Exempel", contact_role: "VD", contact_phone: "070-174 06 41",
    contact_email: "info@exempelbyggnorr.test", anstallda: 4, origin: "ring", status: "new", kontaktad: null, skapad: 4, website: "https://exempelbyggnorr.test",
    spar: {
      v: 1, tid: sedan(0.2).toISOString(), nar: "efter_korning", utfall: "mejl", webbplats: "https://exempelbyggnorr.test",
      kontakt: { contact_email: "info@exempelbyggnorr.test", contact_phone: null, kalla: "webbplats" },
      steg: [
        { steg: "register", kallor: ["register", "allabolag", "hitta"], provat: [], traff: null },
        { steg: "gissning", provat: [{ url: "https://exempelbyggnorr.test", utfall: "godkand" }], tysta: 4, traff: "https://exempelbyggnorr.test" },
        { steg: "sajt", provat: [{ url: "https://exempelbyggnorr.test/kontakt", via: "direkt" }], traff: "info@exempelbyggnorr.test" }
      ],
      kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [], ofullstandig: false, omprova: false
    }
  },
  {
    id: id(), company_name: "Prov Plåt AB", ort: "Kalix", contact_name: "Per Påhitt", contact_role: "VD", contact_phone: "070-174 06 42", contact_email: null, anstallda: 1, origin: "ring", status: "new", kontaktad: null, skapad: 4,
    spar: { v: 1, tid: sedan(4).toISOString(), nar: "fore_placering", utfall: "ingen_sajt", webbplats: null, kontakt: null, steg: [], kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [{ steg: "kontroll", skal: "tid" }], ofullstandig: true, omprova: true }
  },
  {
    id: id(), company_name: "Fiktiv Frisör AB", ort: "Piteå", contact_name: "Noor Exempel", contact_role: "VD", contact_phone: "070-174 06 43", contact_email: null, anstallda: 2, origin: "ring", status: "contacted", kontaktad: null, skapad: 9, website: "https://fiktivfrisor.test",
    spar: {
      v: 1, tid: sedan(1).toISOString(), nar: "dagligt", utfall: "sajt_utan_kontakt", webbplats: "https://fiktivfrisor.test", kontakt: null,
      steg: [
        { steg: "register", kallor: ["register", "allabolag"], provat: [], traff: null },
        { steg: "gissning", provat: [{ url: "https://fiktiv-frisor.test", utfall: "ej_vald" }, { url: "https://fiktivfrisor.com", utfall: "inte_bolagets" }], tysta: 9, traff: null },
        { steg: "sokning", provat: [{ url: "https://fiktivfrisor.test", utfall: "godkand" }], traff: "https://fiktivfrisor.test" },
        { steg: "sajt", provat: [{ url: "https://fiktivfrisor.test", via: "js" }], traff: null }
      ],
      kostnad: { sokningar: 1, js_sidor: 1 }, stangt: [], ofullstandig: false, omprova: false
    }
  },
  {
    id: id(), company_name: "Exempel Bygg & Anläggning i Norrbotten AB", ort: "Boden", contact_name: "Anna-Karin Exempelsson", contact_role: "VD", contact_phone: "070-174 06 44",
    contact_email: "anna-karin.exempelsson@exempelbyggochanlaggning-norrbotten.test", anstallda: 9, origin: "ring", status: "new", kontaktad: null, skapad: 3,
    website: "https://exempelbyggochanlaggning-norrbotten.test",
    spar: {
      v: 1, tid: sedan(3).toISOString(), nar: "fore_placering", utfall: "mejl", webbplats: "https://exempelbyggochanlaggning-norrbotten.test",
      kontakt: { contact_email: "anna-karin.exempelsson@exempelbyggochanlaggning-norrbotten.test", contact_phone: null, kalla: "webbplats" },
      steg: [
        { steg: "register", kallor: ["register", "allabolag", "hitta"], provat: [], traff: null },
        { steg: "gissning", provat: [], tysta: 12, traff: null },
        { steg: "sokning", redan_sokt: true },
        { steg: "sajt", provat: [{ url: "https://exempelbyggochanlaggning-norrbotten.test/om-oss", via: "direkt" }], traff: "anna-karin.exempelsson@exempelbyggochanlaggning-norrbotten.test" }
      ],
      kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [{ steg: "sokning", skal: "kredit_slut" }], ofullstandig: false, omprova: false
    }
  },
  {
    id: id(), company_name: "Låtsas Lås och Larm AB", ort: "Gällivare", contact_name: "Jo Exempel", contact_role: "VD", contact_phone: "070-174 06 45",
    contact_email: "faktura@latsaslas.test", anstallda: 3, origin: "ring", status: "new", kontaktad: null, skapad: 5, website: "https://latsaslas.test",
    spar: {
      v: 1, tid: sedan(5).toISOString(), nar: "efter_korning", utfall: "mejl", webbplats: "https://latsaslas.test",
      kontakt: { contact_email: "faktura@latsaslas.test", contact_phone: null, kalla: "register" },
      steg: [{ steg: "register", kallor: ["register", "allabolag"], provat: [], traff: "https://latsaslas.test" }],
      kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [], ofullstandig: false, omprova: false
    }
  }
];

/** Researchjobben Gör till lead köar, som `GET /leads/jobb/{id}` stegar: köat, research, klart. */
const LEADJOBB = new Map<string, { startad: number; prospect_id: string }>();
const leadjobbStatus = (j: { startad: number }) => {
  const s = (Date.now() - j.startad) / 1000;
  return s < 3 ? "queued" : s < 14 ? "processing" : "completed";
};

/** `efterkontroll.lead_hinder`: null när bolaget kan bli lead. Ringlistan kräver webbplats (kundens standard). */
function leadHinder(b: Bolag): string | null {
  if (KLARA.has(b.status)) return "avslutat";
  if (!b.contact_email) return "saknar_mejl";
  if (/^(faktura|ekonomi|hr|jobb|noreply|no-reply)@/.test(b.contact_email)) return "ogiltig_adress";
  if (!b.website) return "saknar_webbplats";
  return null;
}

/** Testlägena i adressen. Aldrig i den publika demon (/demo). */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const SAMTAL: Samtal[] = [
  { id: nyttId("d100"), prospect_id: BOLAG[1].id, utfall: "ej_svar", aterkom_datum: null, anteckning: null, created_at: sedan(3).toISOString() },
  { id: nyttId("d100"), prospect_id: BOLAG[2].id, utfall: "aterkom", aterkom_datum: datum(new Date(Date.now() + 4 * DAG)), anteckning: "Vill att vi ringer efter deras styrelsemöte.", created_at: sedan(2).toISOString() },
  { id: nyttId("d100"), prospect_id: BOLAG[4].id, utfall: "ej_svar", aterkom_datum: null, anteckning: null, created_at: sedan(0.5).toISOString() },
  { id: nyttId("d100"), prospect_id: BOLAG[7].id, utfall: "ej_svar", aterkom_datum: null, anteckning: "Telefonsvarare.", created_at: sedan(4).toISOString() }
];

/** Två arbetsdagar fram (lördag och söndag hoppas över). */
function plusArbetsdagar(fran: Date, n: number): Date {
  const d = new Date(fran);
  let kvar = n;
  while (kvar > 0) {
    d.setDate(d.getDate() + 1);
    if (d.getDay() !== 0 && d.getDay() !== 6) kvar -= 1;
  }
  return d;
}

/** samtal.nasta_samtal: när bolaget ska ringas nästa gång, eller null när det lämnat listan. */
function nasta(senaste: Samtal | undefined): string | null {
  if (!senaste) return "0001-01-01";
  if (AVSLUTANDE.has(senaste.utfall)) return null;
  if (senaste.utfall === "aterkom" && senaste.aterkom_datum) return senaste.aterkom_datum;
  return datum(plusArbetsdagar(new Date(senaste.created_at), 2));
}

function rader(lista: "aterkoppling" | "ring") {
  const idag = datum(new Date());
  const ut = [];
  for (const b of BOLAG) {
    if (lista === "ring" ? b.origin !== "ring" || KLARA.has(b.status) : b.origin === "ring" || b.status !== "contacted") continue;
    const historik = SAMTAL.filter((s) => s.prospect_id === b.id);
    const senaste = historik.at(-1);
    const n = nasta(senaste);
    if (n == null) continue;
    const kontaktad = b.kontaktad != null ? datum(sedan(b.kontaktad)) : null;
    ut.push({
      prospect_id: b.id,
      company_name: b.company_name,
      ort: b.ort,
      website: b.origin === "ring" ? (b.website ?? null) : `https://${b.contact_email?.split("@")[1] ?? "exempel.test"}`,
      contact_name: b.contact_name,
      contact_role: b.contact_role,
      contact_phone: b.contact_phone,
      contact_email: b.contact_email,
      anstallda: b.anstallda,
      status: b.status,
      kontaktad,
      antal_samtal: historik.length,
      senaste_utfall: senaste?.utfall ?? null,
      senaste_samtal: senaste?.created_at ?? null,
      aterkom_datum: senaste?.aterkom_datum ?? null,
      nasta: n === "0001-01-01" ? null : n,
      ring_idag: n <= idag,
      ...(lista === "ring" ? { kontaktspar: sparForKund(b.spar, farSeWebb()), kan_bli_lead: leadHinder(b) == null, lead_hinder: leadHinder(b) } : {}),
      _ordning: kontaktad ?? datum(sedan(b.skapad)),
      _nasta: n
    });
  }
  ut.sort((a, b) => Number(!a.ring_idag) - Number(!b.ring_idag) || (a.ring_idag ? 0 : a._nasta.localeCompare(b._nasta)) || a._ordning.localeCompare(b._ordning));
  return ut.map(({ _ordning: _o, _nasta: _n, ...r }) => r);
}

function prospekt(b: Bolag) {
  return {
    id: b.id,
    company_name: b.company_name,
    contact_name: b.contact_name,
    contact_role: b.contact_role,
    contact_email: b.contact_email,
    contact_phone: b.contact_phone,
    status: b.status,
    origin: b.origin,
    niva: b.origin === "ring" ? null : "A",
    qualified: b.origin === "ring" ? null : true,
    score_total: b.origin === "ring" ? null : 74,
    created_at: sedan(b.skapad).toISOString(),
    senaste_handelse_at: (SAMTAL.filter((s) => s.prospect_id === b.id).at(-1)?.created_at ?? sedan(b.kontaktad ?? b.skapad).toISOString()),
    website: b.origin === "ring" ? (b.website ?? null) : `https://${b.contact_email?.split("@")[1] ?? "exempel.test"}`,
    ort: b.ort,
    orgnr: `5599${String(100000 + BOLAG.indexOf(b) * 137).slice(-6)}`,
    anstallda: b.anstallda,
    motivering: b.origin === "ring" ? null : "Växande bolag i rätt bransch och storlek.",
    utkast_status: b.kontaktad != null ? "skickat" : "saknas",
    utkast_skal: null,
    queue_item_id: null,
    skickas_tidigast: null,
    skickat_at: b.kontaktad != null ? sedan(b.kontaktad).toISOString() : null,
    score_breakdown: [],
    jev: null
  };
}

function tidslinje(b: Bolag) {
  const handelser = [
    ...SAMTAL.filter((s) => s.prospect_id === b.id).map((s) => ({ typ: "samtal", nar: s.created_at, rubrik: s.utfall, text: s.anteckning, id: s.id, klar: null })),
    ...(b.kontaktad != null ? [{ typ: "mejl_ut", nar: sedan(b.kontaktad).toISOString(), rubrik: "Samtalen efter kontorstid", text: "Hej, vart går samtalen till er när kontoret har stängt för dagen?", id: `m-${b.id}`, klar: null }] : []),
    { typ: "skapad", nar: sedan(b.skapad).toISOString(), rubrik: b.company_name, text: null, id: null, klar: null }
  ];
  return handelser.sort((a, b2) => (a.nar < b2.nar ? 1 : -1));
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Svarar på samtalens vägar och listornas bolag, och `null` för allt annat. */
export function svaraSamtal(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const vanta = (svar: () => Response, ms = 260) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  if (v === "/samtal" && metod === "GET") {
    const lista = url.searchParams.get("lista") === "ring" ? "ring" : "aterkoppling";
    return vanta(() => {
      const r = rader(lista);
      return json({ rader: r, ring_idag: r.filter((x) => x.ring_idag).length });
    });
  }
  if (v === "/samtal/antal" && metod === "GET") {
    return vanta(() => json({ aterkoppling: rader("aterkoppling").filter((r) => r.ring_idag).length, ring: rader("ring").filter((r) => r.ring_idag).length }));
  }

  const jobb = v.match(/^\/jobb\/([^/]+)$/);
  if (jobb && metod === "GET") {
    const j = LEADJOBB.get(decodeURIComponent(jobb[1]));
    if (!j) return null;
    return vanta(() => json({ status: leadjobbStatus(j), result: null, error: null }), 180);
  }

  const post = v.match(/^\/prospects\/([^/]+)(?:\/(utkast|tidslinje|samtal|gor-till-lead))?$/);
  const b = post ? BOLAG.find((x) => x.id === post[1]) : undefined;
  if (!post || !b) return null;
  const del = post[2];
  if (!del && metod === "GET") return vanta(() => json({ prospect: prospekt(b), sources: [] }));
  if (del === "utkast" && metod === "GET") {
    const p = prospekt(b);
    return vanta(() => json({ utkast: null, thread_id: null, utkast_status: p.utkast_status, utkast_skal: null, queue_item_id: null, skickas_tidigast: null, skickat_at: p.skickat_at, utkast_regel: null }));
  }
  if (del === "tidslinje" && metod === "GET") return vanta(() => json({ handelser: tidslinje(b) }));
  if (del === "gor-till-lead" && metod === "POST") {
    return vanta(() => {
      const fel = (status: number, code: string, meddelande: string, message: string) => json({ detail: { code, meddelande, message } }, status);
      if (lage("gortilllead") === "besok") return fel(403, "kundbesok", "Under ett kundbesök blir inget bolag lead.", "During a customer visit no company becomes a lead.");
      if (b.origin === "iris") return json({ andrad: false, prospect: prospekt(b), jobs: [], fase: "research" });
      if (b.origin !== "ring") return fel(409, "inte_ringbolag", "Bolaget står inte på ringlistan.", "The company is not on the call list.");
      const hinder = leadHinder(b);
      if (hinder) return fel(hinder === "avslutat" ? 409 : 422, hinder, "Bolaget kan inte bli lead.", "The company cannot become a lead.");
      // Budgeten och modellen prövas efter bytet; faller köningen byts ursprunget tillbaka och bolaget står kvar.
      if (lage("gortilllead") === "budget") return json({ detail: "Dagens budget för språkmodellen är slut. Försök igen i morgon." }, 429);
      if (lage("gortilllead") === "modell") return json({ detail: "Ingen språkmodell är konfigurerad." }, 503);
      b.origin = "iris";
      const jobbId = nyttId("j800");
      LEADJOBB.set(jobbId, { startad: Date.now(), prospect_id: b.id });
      return json({ andrad: true, prospect: prospekt(b), jobs: [{ job_id: jobbId, prospect_id: b.id }], fase: "research" }, 202);
    }, 700);
  }
  if (del === "samtal" && metod === "POST") {
    const kropp = (() => {
      try {
        return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      } catch {
        return {};
      }
    })();
    return vanta(() => {
      const okanda = Object.keys(kropp).filter((k) => !["utfall", "aterkom_datum", "anteckning"].includes(k));
      if (okanda.length) return json({ detail: okanda.map((k) => ({ type: "extra_forbidden", loc: ["body", k], msg: "Extra inputs are not permitted" })) }, 422);
      const utfall = kropp.utfall as Utfall;
      if (!UTFALL.includes(utfall)) return json({ detail: [{ type: "literal_error", loc: ["body", "utfall"], msg: "Input should be 'ej_svar', 'aterkom', 'ej_intresserad', 'kontakta_inte' or 'mote'" }] }, 422);
      const dag = typeof kropp.aterkom_datum === "string" ? kropp.aterkom_datum : null;
      if (utfall === "aterkom" && !dag) return json({ detail: "Återkom kräver ett datum." }, 422);
      const anteckning = typeof kropp.anteckning === "string" ? kropp.anteckning.trim() || null : null;
      const rad: Samtal = { id: nyttId("d100"), prospect_id: b.id, utfall, aterkom_datum: utfall === "aterkom" ? dag : null, anteckning, created_at: new Date().toISOString() };
      SAMTAL.push(rad);
      if (utfall === "ej_intresserad") b.status = "lost";
      else if (utfall === "kontakta_inte") b.status = "suppressed";
      else if (utfall === "mote") b.status = "meeting";
      else if (b.status === "new" || b.status === "ready") b.status = "contacted";
      return json({ samtal: rad }, 201);
    }, 500);
  }
  return null;
}
