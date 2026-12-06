/**
 * Förhandsvisningens svar för Iris listor (steg 4.9), i leads-API:ts form:
 *
 * - `GET    /leads/listor` → `{ lists }` (leads.py:lista_leadslistor)
 * - `GET    /leads/listor/{id}` → `{ list, items }` (hamta_leadslista)
 * - `POST   /leads/listor` `{ titel, antal, overrides, mal? }` → 202 `{ list_id, job_id }`
 * - `POST   /leads/listor/kombinera` → 201 `{ list, items, dubbletter_bort }`
 * - `DELETE /leads/listor/{id}` → `{ id, raderad }`, 409 medan den byggs
 * - `POST   /leads/listor/{id}/utkast` och `/omprova` `{ item_ids }` → 202 med `processering`
 * - `POST   /leads/listor/{id}/items/{item}/prospekt` → `{ prospect, skapad }`
 * - `GET    /leads/uteslutning` → `{ salt, listor }`, `POST /leads/uteslutning` → 201 `{ list, antal, hoppade_over }`,
 *   `POST /leads/uteslutning/finns` → `{ finns }` (den skyddade kundlistan, snajp-support/app/api/uteslutning.py)
 * - `POST   /leads/import/granska` → `{ flaggor }`, `POST /leads/import` → 201 `{ list, antal, hoppade_over, hoppade }`
 *
 * Den hemliga bedömningen och dess veckolista finns inte här: de läggs till av
 * svar/webbforhand.ts genom registret i svar/forhandstillagg.ts, som bara
 * förhandsvisningen hämtar och aldrig den publika demon (/demo).
 *
 * Påhittade bolag och personer (domänen .test, numren 070-174 06 xx), märkta som
 * exempel här och bara här. Skrivningar ändrar datan tills sidan laddas om.
 */
import type { Lista, Listrad, Processering } from "@/lib/crm/iris/listor";
import { SALJ_EXEMPEL, minneskalla } from "@/lib/crm/iris/saljlista";
import { FORHANDSTILLAGG } from "./forhandstillagg";
import { sparForKund } from "@/lib/crm/iris/kontaktspar";
import { RADER, nyttId } from "./iris";
import { farSeWebb } from "./samtal";
import { saltnyckel, summor as raknaSummor } from "@/lib/leads/uteslutning";

const nu = Date.now();
const iso = (timmarSedan: number) => new Date(nu - timmarSedan * 36e5).toISOString();
const json = (kropp: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });

const NAMN = [
  "Exempelbolaget AB", "Låtsas Bygg AB", "Påhittat Måleri AB", "Fiktiv Ventilation AB", "Skissad Städ AB", "Attrapp Rör AB",
  "Testgränd El AB", "Kuliss Snickeri AB", "Mockup Tak AB", "Prototyp Plåt AB", "Dummy Mark AB", "Modellverket AB",
  "Hittepå Glas AB", "Skenbar Fasad AB", "Nordisk Påhitt AB", "Låtsas Golv AB", "Fiktiv Kakel AB", "Attrapp Lås AB"
];
const ORTER = ["Kungsbacka", "Halmstad", "Varberg", "Borås", "Umeå", "Luleå", "Alingsås", "Falkenberg"];
const PERSONER = [["Kim Exempel", "VD"], ["Alex Prov", "Ägare"], ["Sam Testsson", "VD"], ["Robin Exempel", "Platschef"], [null, null], ["Eli Låtsas", "VD"]];
const NIVAER = ["named_role_match", "named_other", "role_address", "contact_form"];

let nr = 0;
export function forhandsrad(i: number, extra: Partial<Listrad> = {}): Listrad {
  nr += 1;
  const namn = NAMN[i % NAMN.length];
  const [person, roll] = PERSONER[i % PERSONER.length];
  const doman = `${namn.toLowerCase().replace(/ ab$/, "").replace(/[åä]/g, "a").replace(/ö/g, "o").replace(/[^a-z]+/g, "")}.test`;
  return {
    id: `00000000-0000-4000-d000-${String(nr).padStart(12, "0")}`,
    company_name: namn,
    website: i % 5 === 4 ? null : `https://www.${doman}`,
    ort: ORTER[i % ORTER.length],
    contact_name: person,
    contact_role: roll,
    contact_email: i % 3 === 2 ? null : person ? `${person.split(" ")[0].toLowerCase()}@${doman}` : `info@${doman}`,
    contact_phone: i % 4 === 1 ? null : `070-174 06 ${String(10 + (i % 80)).padStart(2, "0")}`,
    orgnr: `55600${String(1000 + i).slice(-4)}-${String(1000 + i * 7).slice(-4)}`,
    contact_level: NIVAER[i % NIVAER.length],
    source_name: i % 2 ? "allabolag" : "jobtech",
    source_url: `https://kalla.test/bolag/${i}`,
    signal: i % 2 ? "Växer" : "Nyanställer",
    signal_detalj: i % 2 ? "Omsättningen ökade 18 procent förra året." : "Söker två montörer till hösten.",
    prospect_id: null,
    utkast_status: null,
    ...extra
  };
}

const ITEMS: Record<string, Listrad[]> = {};
const LISTOR: Lista[] = [];
const BYGGS_KLAR_VID: Record<string, number> = {};
const KORNINGAR: Record<string, number> = {};

/** Lägger en lista med rader i förhandsdatan (också svar/webbforhand.ts). */
export function laggForhandslista(l: Lista, items: Listrad[]) {
  LISTOR.push({ ...l, item_count: items.length });
  ITEMS[l.id] = items;
}

export const lid = (n: number) => `00000000-0000-4000-c000-${String(n).padStart(12, "0")}`;

laggForhandslista({ id: lid(1), titel: "Bygg i Halland", antal: 25, status: "klar", kalla: "sok", created_at: iso(70), completed_at: iso(69) }, Array.from({ length: 12 }, (_, i) => forhandsrad(i)));
laggForhandslista(
  {
    id: lid(2),
    titel: "Gamla prospekt 2025",
    antal: 0,
    status: "klar",
    kalla: "import",
    created_at: iso(30),
    completed_at: iso(30),
    importinfo: { fil: "prospekt-2025.xlsx", format: "xlsx", rader_i_fil: 14, importerade: 10, hoppade: { utan_bolag: 1, dubbletter: 2, redan_kund: 1, redan_lead: 0, sparrade: 0 }, anmarkningar: 2, kolumner: {}, importerad_at: iso(30) }
  },
  Array.from({ length: 10 }, (_, i) =>
    forhandsrad(i + 3, { source_name: "import", source_url: null, signal: null, signal_detalj: null, avtalsslut: ["2026-10-31", "2027-01-15", "2027-04-30", "2027-09-01", null, "2028-02-01"][i % 6], extra: { Bransch: i % 2 ? "Bygg" : "Fastighet", Leverantör: "Konkurrenten AB" } })
  )
);
laggForhandslista(
  { id: lid(3), titel: "Ej kvalificerade, Iris 2026-11-25", antal: 6, status: "klar", kalla: "sok", created_at: iso(96), completed_at: iso(96) },
  // Efterkontrollens spår (P8) på listspårets rader: tre kontrollerade, en som prövas igen och två utan spår.
  Array.from({ length: 6 }, (_, i) =>
    forhandsrad(i + 6, {
      website: null,
      contact_email: null,
      signal: "ring",
      signal_detalj: "VD namngiven i registret",
      extra: { anstallda: i % 3 === 0 ? 1 : 4 + i, omsattning: 2_400_000 + i * 300_000 },
      kontaktspar: [
        { v: 1, tid: iso(95), nar: "efter_korning", utfall: "ingen_sajt", webbplats: null, kontakt: null, steg: [{ steg: "register", kallor: ["register", "allabolag", "hitta"], provat: [], traff: null }, { steg: "gissning", provat: [], tysta: 15, traff: null }, { steg: "sokning", provat: [{ url: "https://foretagskatalog.test/bolag/123", utfall: "inte_bolagets" }], traff: null }], kostnad: { sokningar: 1, js_sidor: 0 }, stangt: [], ofullstandig: false, omprova: false },
        { v: 1, tid: iso(95.5), nar: "fore_placering", utfall: "ingen_sajt", webbplats: null, kontakt: null, steg: [], kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [{ steg: "kontroll", skal: "tid" }], ofullstandig: true, omprova: true },
        { v: 1, tid: iso(20), nar: "dagligt", utfall: "ingen_sajt", webbplats: null, kontakt: null, steg: [{ steg: "gissning", provat: [{ url: "https://exempelsajt.test", utfall: "svarar_inte" }, { url: "https://exempelsajt.test/om", utfall: "inte_startsida" }], tysta: 3, traff: null }], kostnad: { sokningar: 0, js_sidor: 0 }, stangt: [], ofullstandig: false, omprova: false },
        null,
        { v: 1, tid: iso(94), nar: "efter_korning", utfall: "ingen_sajt", webbplats: null, kontakt: null, steg: [{ steg: "gissning", provat: [{ url: "https://namne-exempel.test", utfall: "fel_bolag" }, { url: "https://namne-exempel.com", utfall: "annan_ort" }], tysta: 8, traff: null }, { steg: "sokning", provat: [], traff: null }], kostnad: { sokningar: 1, js_sidor: 0 }, stangt: [{ steg: "sokning", skal: "kredit_slut" }], ofullstandig: false, omprova: false },
        null
      ][i]
    })
  )
);
laggForhandslista({ id: lid(5), titel: "Restaurang i Göteborg", antal: 40, status: "byggs", kalla: "sok", created_at: iso(0.05) }, []);
BYGGS_KLAR_VID[lid(5)] = nu + 25_000;
laggForhandslista({ id: lid(6), titel: "Städ i Umeå", antal: 30, status: "fel", kalla: "sok", created_at: iso(120), felorsak: "Listan behöver något att söka efter. Ange en titel, en bransch eller en region och beställ igen." }, []);
laggForhandslista({ id: lid(7), titel: "Provlista Kungsbacka", antal: 10, status: "klar", kalla: "sok", is_test: true, created_at: iso(140), completed_at: iso(140) }, Array.from({ length: 4 }, (_, i) => forhandsrad(i + 1)));
laggForhandslista(
  { id: lid(8), titel: "Befintliga kunder (CRM)", antal: 0, status: "klar", kalla: "crm", created_at: iso(300), completed_at: iso(300), importinfo: { fil: "kunder-hubspot.csv", format: "csv", rader_i_fil: 5, importerade: 5, hoppade: { utan_bolag: 0, dubbletter: 0, redan_kund: 0, redan_lead: 0, sparrade: 0 }, anmarkningar: 0, kolumner: {}, importerad_at: iso(300) } },
  Array.from({ length: 5 }, (_, i) => forhandsrad(i + 12, { source_name: "import", source_url: null, signal: null, signal_detalj: null }))
);
// En skyddad kundlista (migration 200): inga rader, bara kontrollsummor. Tre påhittade bolag går att fråga efter
// (Exempelbolaget AB, 556036-0793 och modellverket.test); resten av antalet är bara ett tal.
laggForhandslista({ id: lid(10), titel: "Kundlistan 2026", antal: 0, status: "klar", kalla: "crm", skyddad: true, created_at: iso(52), completed_at: iso(52) }, []);
const FORHANDSSALT = "5a".repeat(32);
const SKYDDADE_SUMMOR: Record<string, Set<string>[]> = { [lid(10)]: [] };
const SKYDDAT_ANTAL: Record<string, number> = { [lid(10)]: 132 };
let forladdat: Promise<void> | null = null;
const forladda = () =>
  (forladdat ??= (async () => {
    const nyckel = await saltnyckel(FORHANDSSALT);
    for (const rad of [{ namn: "Exempelbolaget AB", orgnr: "556036-0793", webbplats: "exempelbolaget.test" }, { namn: "Modellverket AB", webbplats: "modellverket.test" }, { namn: "Låtsas Bygg AB" }]) {
      SKYDDADE_SUMMOR[lid(10)].push(new Set(await raknaSummor(nyckel, rad)));
    }
  })());
const HEX64 = /^[0-9a-f]{64}$/;
laggForhandslista({ id: lid(9), titel: "Byggbolag i Kungsbacka", antal: 10, status: "klar", kalla: "saljlista", created_at: iso(48), completed_at: iso(47) }, []);// Ett pågående Skapa utkast på den första listan, så att förloppet syns.
const forsta = ITEMS[lid(1)];
for (const r of forsta.slice(0, 3)) {
  const p = nyttProspekt(r);
  r.prospect_id = p;
}
forsta[0].utkast_status = { utkast_status: "vantar" };
forsta[1].utkast_status = { utkast_status: "skickat" };

/** Ett bakgrundsprospekt i Iris förhandsdata, så att leadets panel kan öppnas (LR-126). */
function nyttProspekt(r: Listrad): string {
  const id = nyttId("e000");
  RADER.push({
    ...RADER[0],
    id,
    company_name: r.company_name,
    contact_name: r.contact_name ?? null,
    contact_role: r.contact_role ?? null,
    contact_email: r.contact_email ?? null,
    contact_phone: r.contact_phone ?? null,
    website: r.website ?? null,
    ort: r.ort ?? null,
    orgnr: r.orgnr ?? null,
    status: "new",
    origin: "lista",
    utkast_status: "saknas",
    arkiverad_at: null,
    klart_vid: null,
    jobb: null
  });
  return id;
}

/** Låtsasförloppet: en rad varannan sekund, sedan klart med utfall. */
function framat(l: Lista) {
  const klar = BYGGS_KLAR_VID[l.id];
  if (klar && (l.status === "bestalld" || l.status === "byggs")) {
    if (Date.now() > klar) {
      l.status = "klar";
      l.completed_at = new Date().toISOString();
      if (l.kalla !== "saljlista" && !ITEMS[l.id]?.length) ITEMS[l.id] = Array.from({ length: 9 }, (_, i) => forhandsrad(i + 2));
      l.item_count = ITEMS[l.id]?.length ?? 0;
    } else if (Date.now() > klar - 20_000) l.status = "byggs";
  }
  const p = l.processering;
  if (p && p.status === "pagar") {
    const start = Date.parse(p.startad);
    const klara = Math.min(p.totalt, Math.floor((Date.now() - start) / 2000));
    p.klara = klara;
    p.senast = new Date().toISOString();
    const rader = (ITEMS[l.id] ?? []).filter((r) => p.rader?.includes(r.id));
    rader.slice(0, klara).forEach((r, i) => {
      if (p.typ === "processa") {
        r.processad_at = new Date().toISOString();
        if (!r.contact_email && i % 2 === 0) r.contact_email = `info@${(r.website ?? "bolag.test").replace(/^https?:\/\/(www\.)?/, "")}`;
      } else {
        if (!r.prospect_id) r.prospect_id = nyttProspekt(r);
        r.utkast_status = { utkast_status: "vantar" };
      }
    });
    if (p.typ === "processa") {
      p.utfall = { mejl: Math.ceil(klara / 2), telefon: Math.floor(klara / 3), utan: Math.max(0, klara - Math.ceil(klara / 2) - Math.floor(klara / 3)), avvecklade: 0 };
    } else p.levererade = klara;
    if (klara >= p.totalt) {
      p.status = "klar";
      p.klar_at = new Date().toISOString();
      if (p.typ === "utkast") p.sammanfattning = `${p.totalt} bolag researchade, ${p.totalt} utkast väntar på granskning.`;
    }
  }
}

/** Listorna den som tittar får se: förhandsvisningens extra listor bara där registret släpper dem. */
const synliga = () => LISTOR.filter((l) => FORHANDSTILLAGG.listaSyns?.(l) ?? true);
/** Listraden utan förhandsvisningens extra fält, när registret har några. */
const rensa = (r: Listrad): Listrad => (FORHANDSTILLAGG.rensa ? FORHANDSTILLAGG.rensa(r) : r);
const bolagsnyckel = (n: string) => n.toLowerCase().replace(/\b(ab|aktiebolag)\b/g, "").replace(/[^a-zåäö0-9]+/g, "");

/** Säljlistans källa i förhandsvisningen: samma regler som server actions, i minnet. */
export const FORHANDS_SALJKALLA = minneskalla(
  // Beställningens rader bär anteckningen backenden skriver (leads.py:saljlista_kvalificerade), så att
  // utfallet av beställningen "Byggbolag i Kungsbacka" (lid 9) går att läsa ur datan efter en omladdning.
  SALJ_EXEMPEL.map((r) =>
    r.id.endsWith("02") || r.id.endsWith("05") ? { ...r, anteckningar: `Ur beställningen ”Byggbolag i Kungsbacka”.${r.anteckningar ? ` ${r.anteckningar}` : ""}` } : r
  )
);

/** Kopiera eller flytta till kund i förhandsvisningen (serveraktionen kräver en inloggad plattformsadmin). */
export async function forhandsTillKund(listId: string, tillSlug: string, flytta: boolean) {
  await new Promise((r) => setTimeout(r, 500));
  const l = LISTOR.find((x) => x.id === listId);
  if (!l || !tillSlug) return { error: "Ogiltig lista eller kund.", felkod: "indata" as const };
  const n = ITEMS[listId]?.length ?? 0;
  if (flytta) LISTOR.splice(LISTOR.indexOf(l), 1);
  return { kopierade: Math.max(0, n - 1), upptagna: n > 0 ? 1 : 0, flyttad: flytta };
}

export function svaraListor(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/listor") && !vag.startsWith("/api/snajp-support/leads/import") && !vag.startsWith("/api/snajp-support/leads/uteslutning")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();
  const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
  LISTOR.forEach(framat);

  if (v === "/listor" && metod === "GET") return vanta(() => json({ lists: synliga().map((l) => ({ ...l, item_count: l.skyddad ? (SKYDDAT_ANTAL[l.id] ?? 0) : l.kalla === "saljlista" ? 0 : (ITEMS[l.id]?.length ?? 0) })) }));

  // ---- Den skyddade kundlistan: samma former och samma gränser som backenden ----------------------
  if (v === "/uteslutning" && metod === "GET") {
    return vanta(() =>
      json({ salt: FORHANDSSALT, listor: synliga().filter((l) => l.skyddad).map((l) => ({ id: l.id, titel: l.titel, antal: SKYDDAT_ANTAL[l.id] ?? 0, created_at: l.created_at ?? null })) })
    );
  }
  if (v === "/uteslutning" && metod === "POST") {
    return vanta(() => {
      const tillatna = new Set(["titel", "list_id", "rader", "is_test"]);
      const rader = Array.isArray(kropp.rader) ? (kropp.rader as { summor?: unknown }[]) : [];
      const giltig = (r: { summor?: unknown }) => r && Object.keys(r).every((k) => k === "summor") && Array.isArray(r.summor) && r.summor.length >= 1 && r.summor.length <= 4 && r.summor.every((x) => typeof x === "string" && HEX64.test(x));
      if (Object.keys(kropp).some((k) => !tillatna.has(k)) || rader.length < 1 || rader.length > 500 || !rader.every(giltig)) return json({ detail: "Anropet får bara bära kontrollsummor." }, 422);
      if (kropp.is_test) return json({ detail: { code: "kundbesok", meddelande: "Du tittar som kunden. En kundlista laddas bara upp av kunden själv.", message: "You are viewing as the customer. Only the customer uploads a customer list." } }, 403);
      let lista = kropp.list_id ? synliga().find((l) => l.id === kropp.list_id) : undefined;
      if (kropp.list_id && !lista) return json({ detail: "Listan finns inte." }, 404);
      if (lista && !lista.skyddad) return json({ detail: "Listan är ingen skyddad lista och kan inte fyllas på med summor." }, 409);
      const titel = String(kropp.titel ?? "").trim();
      if (!lista && !titel) return json({ detail: "Listan saknar titel." }, 422);
      const redan = lista ? (SKYDDAT_ANTAL[lista.id] ?? 0) : 0;
      if (redan + rader.length > 5000) return json({ detail: "Högst 5 000 bolag per lista." }, 422);
      if (!lista) {
        lista = { id: nyttId("c300"), titel, antal: 0, status: "klar", kalla: "crm", skyddad: true, created_at: new Date().toISOString(), completed_at: new Date().toISOString() };
        LISTOR.unshift(lista);
        ITEMS[lista.id] = [];
        SKYDDADE_SUMMOR[lista.id] = [];
      }
      const lagrade = (SKYDDADE_SUMMOR[lista.id] ??= []);
      let lagda = 0;
      for (const r of rader as { summor: string[] }[]) {
        if (lagrade.some((m) => m.size === r.summor.length && r.summor.every((x) => m.has(x)))) continue;
        lagrade.push(new Set(r.summor));
        lagda += 1;
      }
      SKYDDAT_ANTAL[lista.id] = redan + lagda;
      return json({ list: { ...lista, item_count: redan + lagda }, antal: lagda, hoppade_over: rader.length - lagda }, 201);
    }, 450);
  }
  if (v === "/uteslutning/finns" && metod === "POST") {
    const fragade = Array.isArray(kropp.summor) ? (kropp.summor as unknown[]) : [];
    if (fragade.length < 1 || fragade.length > 6 || !fragade.every((x) => typeof x === "string" && HEX64.test(x))) return vanta(() => json({ detail: "Frågan får bära högst sex kontrollsummor." }, 422));
    if (kropp.is_test) return vanta(() => json({ detail: { code: "kundbesok", meddelande: "Du tittar som kunden. Bara kunden själv kan fråga om ett bolag står på en skyddad lista.", message: "You are viewing as the customer. Only the customer can ask whether a company is on a protected list." } }, 403));
    return forladda().then(() => {
      const levande = new Set(synliga().filter((l) => l.skyddad).map((l) => l.id));
      const finns = Object.entries(SKYDDADE_SUMMOR).some(([id, rader]) => levande.has(id) && rader.some((m) => (fragade as string[]).some((x) => m.has(x))));
      return vanta(() => json({ finns }), 300);
    });
  }
  if (v === "/listor" && metod === "POST") {
    return vanta(() => {
      const titel = String(kropp.titel ?? "").trim();
      if (!titel) return json({ detail: "Listan behöver något att söka efter." }, 422);
      const id = nyttId("c100");
      const ny: Lista = { id, titel, antal: Number(kropp.antal ?? 25), status: "bestalld", kalla: kropp.mal === "saljlista" ? "saljlista" : "sok", created_at: new Date().toISOString(), is_test: Boolean(kropp.is_test) };
      LISTOR.unshift(ny);
      ITEMS[id] = [];
      BYGGS_KLAR_VID[id] = Date.now() + 22_000;
      return json({ list_id: id, job_id: nyttId("f000"), status: "bestalld" }, 202);
    }, 500);
  }
  if (v === "/listor/kombinera" && metod === "POST") {
    return vanta(() => {
      const ids = ((kropp.list_ids as string[]) ?? []).filter((id) => synliga().some((l) => l.id === id));
      const filter = String(kropp.kontaktfilter ?? "alla");
      const sedda = new Set<string>();
      let dubbletter = 0;
      const rader: Listrad[] = [];
      for (const id of ids) {
        for (const r of ITEMS[id] ?? []) {
          const ok = filter === "alla" || (filter === "telefon" && r.contact_phone) || (filter === "mejl" && r.contact_email) || (filter === "bada" && r.contact_phone && r.contact_email);
          if (!ok) continue;
          const k = r.orgnr?.replace(/\D/g, "") || bolagsnyckel(r.company_name);
          if (sedda.has(k)) {
            dubbletter += 1;
            continue;
          }
          sedda.add(k);
          const { lan: _c, ...kopia } = rensa(r);
          void _c;
          rader.push({ ...kopia, id: nyttId("d100"), prospect_id: null, utkast_status: null });
        }
      }
      if (!rader.length) return json({ detail: "Inga rader matchade filtret i de valda listorna." }, 422);
      const ny: Lista = { id: nyttId("c200"), titel: String(kropp.titel), antal: rader.length, status: "klar", kalla: "kombinerad", kallistor: ids, kontaktfilter: filter, created_at: new Date().toISOString(), completed_at: new Date().toISOString() };
      laggForhandslista(ny, rader);
      LISTOR.unshift(LISTOR.pop()!);
      return json({ list: ny, items: rader, dubbletter_bort: dubbletter }, 201);
    }, 600);
  }
  if (v === "/import/granska" && metod === "POST") {
    return vanta(() => {
      const kanda = new Set(Object.values(ITEMS).flat().map((r) => bolagsnyckel(r.company_name)));
      const rader = (kropp.rader as { company_name?: string; contact_email?: string }[]) ?? [];
      return json({
        flaggor: rader.map((r) => (/kund/i.test(r.company_name ?? "") ? "kund" : /avbojt|avböjt/i.test(r.contact_email ?? "") ? "sparrad" : kanda.has(bolagsnyckel(r.company_name ?? "")) ? "lead" : null)),
        antal: rader.length
      });
    }, 900);
  }
  if (v === "/import" && metod === "POST") {
    return vanta(() => {
      const rader = (kropp.rader as Listrad[]) ?? [];
      const listId = kropp.list_id as string | undefined;
      let l = listId ? synliga().find((x) => x.id === listId) : undefined;
      if (!l) {
        const titel = String(kropp.titel ?? "").trim();
        if (!titel) return json({ detail: "Listan saknar titel." }, 422);
        const ny: Lista = { id: nyttId("c300"), titel, antal: 0, status: "klar", kalla: String(kropp.kalla ?? "import"), created_at: new Date().toISOString(), completed_at: new Date().toISOString(), importinfo: (kropp.importinfo as Lista["importinfo"]) ?? null };
        laggForhandslista(ny, []);
        LISTOR.unshift(LISTOR.pop()!);
        l = LISTOR[0];
      } else if (kropp.importinfo) {
        // Som leads_suite.importera: med list_id ersätter kvittot det sparade.
        l.importinfo = kropp.importinfo as Lista["importinfo"];
      }
      const nya = rader.map((r) => ({ ...forhandsrad(0), ...r, id: nyttId("d200"), source_name: "import", source_url: null, signal: null, signal_detalj: null, prospect_id: null, utkast_status: null }));
      ITEMS[l.id] = [...(ITEMS[l.id] ?? []), ...nya];
      l.item_count = ITEMS[l.id].length;
      return json({ list: l, antal: nya.length, hoppade_over: 0, hoppade: {} }, 201);
    }, 700);
  }

  const m = v.match(/^\/listor\/([^/]+)(\/.*)?$/);
  if (!m) return null;
  const l = synliga().find((x) => x.id === m[1]);
  if (!l) return vanta(() => json({ detail: "Listan finns inte." }, 404));
  const rest = m[2] ?? "";

  if (!rest && metod === "GET") {
    return vanta(() => {
      const items = ITEMS[l.id] ?? [];
      // Spåret som kundens API skickar det (efterkontroll.spar_for_kund): aldrig kostnaden, och de härledda koderna som `ej_vald`.
      const synliga = items.map((r) => (r.kontaktspar ? { ...r, kontaktspar: sparForKund(r.kontaktspar, farSeWebb()) } : r));
      return json({ list: { ...l, item_count: items.length }, items: FORHANDSTILLAGG.dold?.() ? synliga.map(rensa) : synliga });
    });
  }
  if (!rest && metod === "DELETE") {
    return vanta(() => {
      if (l.status === "bestalld" || l.status === "byggs") return json({ detail: "Listan byggs fortfarande. Ta bort den när den är klar." }, 409);
      LISTOR.splice(LISTOR.indexOf(l), 1);
      delete ITEMS[l.id];
      return json({ id: l.id, raderad: true });
    });
  }
  if ((rest === "/utkast" || rest === "/omprova") && metod === "POST") {
    return vanta(() => {
      if (l.processering?.status === "pagar") return json({ detail: "Listan processas redan. Vänta tills det är klart." }, 409);
      const ids = ((kropp.item_ids as string[]) ?? []).filter((id) => (ITEMS[l.id] ?? []).some((r) => r.id === id));
      const valda = rest === "/utkast" ? ids.filter((id) => !["vantar", "godkant", "koad", "skickat"].includes(ITEMS[l.id].find((r) => r.id === id)?.utkast_status?.utkast_status ?? "")) : ids;
      if (!valda.length) return json({ detail: rest === "/utkast" ? "Alla valda bolag har redan ett utkast." : "Listan har inga bolag att processa." }, 422);
      const job = nyttId("f100");
      KORNINGAR[job] = Date.now();
      const p: Processering = { typ: rest === "/utkast" ? "utkast" : "processa", status: "pagar", startad: new Date().toISOString(), totalt: valda.length, klara: 0, rader: valda, job_id: rest === "/utkast" ? job : null };
      l.processering = p;
      return json(rest === "/utkast" ? { count: valda.length, batch_id: job, processering: p } : { rader: valda.length, processering: p }, 202);
    }, 400);
  }
  const prospekt = rest.match(/^\/items\/([^/]+)\/prospekt$/);
  if (prospekt && metod === "POST") {
    return vanta(() => {
      if (l.kalla === "crm" || l.kalla === "saljlista") return json({ detail: "En CRM-kundlista är kundens befintliga kunder och prospekteras inte." }, 409);
      const r = (ITEMS[l.id] ?? []).find((x) => x.id === prospekt[1]);
      if (!r) return json({ detail: "Raden finns inte." }, 404);
      const skapad = !r.prospect_id;
      if (!r.prospect_id) r.prospect_id = nyttProspekt(r);
      return json({ prospect: RADER.find((x) => x.id === r.prospect_id), skapad });
    }, 400);
  }
  return null;
}
