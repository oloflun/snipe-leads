/**
 * Förhandsvisningens svar för agenternas förslag (steg 5.11, Lärande; samma förslag
 * som testchatten visar i sitt flöde, steg 5.8), i backendens form
 * (snajp-support/app/api/leads.py och migration 051):
 *
 * - `GET /agent/forslag?status=&limit=` → `{ suggestions: [{ id, tenant_id, agent_type, kind,
 *   title, content, dedupe_key, status, created_at }] }`, nyast först, högst `limit` (1 till 200,
 *   standard 50). Utan `status`: alla.
 * - `POST /agent/forslag/{id}/godkann` → `{ suggestion, created_article }` (artikeln bara för
 *   `kb_article`, annars `null`), med medarbetarens text i `{ content }`. Bara ett väntande förslag
 *   godkänns, och aldrig med `[fyll i` kvar (422). `/avfard` → `{ suggestion }`; `/arende` → 201
 *   `{ ticket, suggestion }`. 404 `{ detail: "Förslaget finns inte." }`.
 * - `GET /agent/feedback` → `{ feedback: [{ id, tenant_id, run_id, verdict, comment,
 *   corrected_output, created_at }] }`, högst 50.
 *
 * Testchatten lägger sina nya förslag hit (`nyttForslag`), så att de två vyerna visar samma
 * förslag och inte krockar i `fangaAnrop`. Besluten sparas i sessionStorage, så att ett
 * godkänt förslag står i historiken också efter en omladdning, som hos backenden.
 *
 * Lägen i adressen, för bilderna: `?larande=tom` (inga förslag och inga domar), `fel` (backenden
 * svarar 502), `ej_aktiverad` (arbetsytan är inte kopplad, proxyns 409) och `domfel` (domarna går
 * inte att hämta: listan blir tom, som i dag). `?roll=lasare` ger proxyns 403 på varje skrivning.
 *
 * Kunskapsartiklarna är supportöversiktens luckor (lib/demo/support-oversikt.ts), med samma id,
 * så att länken därifrån (`?forslag=kb-1`) öppnar samma förslag. Allt är påhittat (Exempelbolaget
 * AB, domänen .test), märkt som exempel här och bara här. Inget förslag bär något ur
 * webbplatsbedömningen.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { demoSupportOversikt } from "@/lib/demo/support-oversikt";

type Innehall = { title?: string; content?: string; category?: string; antal?: number; gap?: string; icp_adjustment?: string; evidence?: string[] };
type Forslag = {
  id: string;
  tenant_id: string;
  agent_type: "support" | "leads";
  kind: "kb_article" | "marknadsinsikt";
  title: string;
  content: Innehall;
  dedupe_key: string;
  status: "ny" | "godkand" | "avfard";
  created_at: string;
};
type Dom = { id: string; tenant_id: string; run_id: string; verdict: string; comment: string | null; corrected_output: string | null; created_at: string };

const TENANT = "exempel";
const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
/** Testlägena i adressen. Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const LASROLL = { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" };
const EJ_AKTIVERAD = { error: "Arbetsytan håller på att läggas upp. Det brukar ta någon minut. Ladda om sidan om en stund.", kod: "ej_aktiverad" };

const dagarSedan = (d: number, timmar = 0) => new Date(Date.now() - d * 86_400_000 - timmar * 3_600_000).toISOString();

function startdata(): Forslag[] {
  const luckor = demoSupportOversikt().kb_luckor.rader;
  const fack = ["leverans", "leverans", "ovrigt"];
  const ur = luckor.map<Forslag>((r, i) => ({
    id: r.id,
    tenant_id: TENANT,
    agent_type: "support",
    kind: "kb_article",
    title: r.titel,
    content: { title: r.titel, content: (r as { forslag?: string }).forslag ?? "", category: fack[i] ?? "ovrigt", antal: [2, 7, 1][i] ?? 1 },
    dedupe_key: `d-${r.id}`,
    status: "ny",
    created_at: r.created_at
  }));
  const egna: Forslag[] = [
    {
      id: "ins-1",
      tenant_id: TENANT,
      agent_type: "leads",
      kind: "marknadsinsikt",
      title: "Redovisningsbyråer med 5 till 20 anställda svarar oftare än de minsta",
      content: {
        gap: "Målgruppen säger 1 till 50 anställda, men byråer med färre än 5 anställda har inte svarat på något av de senaste utskicken. De har sällan någon som ansvarar för inköp.",
        icp_adjustment: "Höj den nedre gränsen till 5 anställda för redovisningsbyråer, och låt de minsta gå till ringlistan i stället.",
        evidence: ["Tre bolag med en anställd svarade att de sköter allt själva.", "Byråerna som bokade möte hade mellan 6 och 18 anställda."]
      },
      dedupe_key: "d-ins-1",
      status: "ny",
      created_at: dagarSedan(0, 5)
    },
    {
      id: "ins-2",
      tenant_id: TENANT,
      agent_type: "leads",
      kind: "marknadsinsikt",
      title: "Bolag som nyss bytt VD är mer öppna för att byta leverantör",
      content: {
        gap: "Kontextpaketet nämner inte ledningsbyten som skäl att höra av sig, fast två av veckans svar kom från bolag med ny VD.",
        icp_adjustment: "Lägg till VD-byte de senaste sex månaderna som en signal i målgruppen.",
        evidence: ["Ny VD sedan i våras, vill se över avtalen.", "Vi har ny ledning och går igenom alla leverantörer."]
      },
      dedupe_key: "d-ins-2",
      status: "ny",
      created_at: dagarSedan(2)
    },
    {
      id: "kb-4",
      tenant_id: TENANT,
      agent_type: "support",
      kind: "kb_article",
      title: "Faktura med fel organisationsnummer",
      content: {
        title: "Faktura med fel organisationsnummer",
        content: "Står fel organisationsnummer på fakturan skickar vi en kreditfaktura och en ny faktura samma dag. Svara på fakturamejlet med rätt nummer, så rättar vi det. Förfallodagen flyttas fram lika många dagar som rättelsen tog.",
        category: "betalning"
      },
      dedupe_key: "d-kb-4",
      status: "ny",
      created_at: dagarSedan(6)
    },
    // Historiken: avgjorda förslag.
    {
      id: "kb-5",
      tenant_id: TENANT,
      agent_type: "support",
      kind: "kb_article",
      title: "Öppettider i mellandagarna",
      content: { title: "Öppettider i mellandagarna", content: "Mellan jul och nyår svarar vi på mejl vardagar 9 till 15. Telefonen är stängd.", category: "ovrigt" },
      dedupe_key: "d-kb-5",
      status: "godkand",
      created_at: dagarSedan(9)
    },
    {
      id: "ins-3",
      tenant_id: TENANT,
      agent_type: "leads",
      kind: "marknadsinsikt",
      title: "Byggbolag svarar sällan i december",
      content: { gap: "Svaren från byggbolag föll till nästan noll i december förra året.", icp_adjustment: "Pausa utskick till byggbolag mellan 15 december och 7 januari.", evidence: ["Inga svar från byggbolag på tre veckor."] },
      dedupe_key: "d-ins-3",
      status: "godkand",
      created_at: dagarSedan(12)
    },
    {
      id: "kb-6",
      tenant_id: TENANT,
      agent_type: "support",
      kind: "kb_article",
      title: "Retur av öppnad vara",
      content: { title: "Retur av öppnad vara", content: "En öppnad vara går att returnera inom 14 dagar om den är oskadad.", category: "retur_reklamation" },
      dedupe_key: "d-kb-6",
      status: "avfard",
      created_at: dagarSedan(15)
    },
    {
      id: "ins-4",
      tenant_id: TENANT,
      agent_type: "leads",
      kind: "marknadsinsikt",
      title: "Frisörer föredrar telefon framför mejl",
      content: { gap: "Frisörsalonger svarar sällan på mejl men ofta i telefon.", icp_adjustment: "Låt frisörer gå till ringlistan.", evidence: [] },
      dedupe_key: "d-ins-4",
      status: "avfard",
      created_at: dagarSedan(20)
    }
  ];
  return [...ur, ...egna];
}

const DOMAR: Dom[] = [
  { id: "dom-1", tenant_id: TENANT, run_id: "kor-11", verdict: "good", comment: "Rätt pris och vänlig ton.", corrected_output: null, created_at: dagarSedan(1) },
  {
    id: "dom-2",
    tenant_id: TENANT,
    run_id: "kor-12",
    verdict: "bad",
    comment: "Lovade leverans i morgon, men vi skickar bara på vardagar.",
    corrected_output: "Beställer du före klockan 14 en vardag skickar vi samma dag. Paket som beställs på helgen skickas på måndagen.",
    created_at: dagarSedan(3)
  },
  { id: "dom-3", tenant_id: TENANT, run_id: "kor-13", verdict: "needs_review", comment: "Osäker på om garantin gäller begagnade varor.", corrected_output: null, created_at: dagarSedan(5) }
];

// ---- Förslagen, med besluten kvar efter en omladdning --------------------------------------

const NYCKEL = "forhandsvisning.crm.larande";
type Sparat = { status: Record<string, Forslag["status"]>; nya: Forslag[] };

function lasSparat(): Sparat {
  try {
    const s = JSON.parse(window.sessionStorage.getItem(NYCKEL) ?? "null") as Sparat | null;
    if (s && s.status && Array.isArray(s.nya)) return s;
  } catch {
    // Ingen lagring: besluten gäller tills sidan laddas om.
  }
  return { status: {}, nya: [] };
}
let sparat: Sparat | null = null;
let forslag: Forslag[] | null = null;
function alla(): Forslag[] {
  if (!forslag) {
    sparat = lasSparat();
    const s = sparat;
    forslag = [...s.nya, ...startdata()].map((f) => (s.status[f.id] ? { ...f, status: s.status[f.id] } : f));
  }
  return forslag;
}
function spara() {
  try {
    if (sparat) window.sessionStorage.setItem(NYCKEL, JSON.stringify(sparat));
  } catch {
    // Se ovan.
  }
}
function sattStatus(f: Forslag, status: Forslag["status"]) {
  f.status = status;
  sparat ??= lasSparat();
  sparat.status[f.id] = status;
  spara();
}

let nr = 0;
/** Testchattens nya förslag (svar/testchatt.ts): en kunskapsartikel ur en fråga agenten inte kunde svara på. */
export function nyttForslag(innehall: { title: string; content: string }) {
  const f: Forslag = {
    id: `forslag-${Date.now().toString(36)}-${++nr}`,
    tenant_id: TENANT,
    agent_type: "support",
    kind: "kb_article",
    title: innehall.title,
    content: { title: innehall.title, content: innehall.content, category: "ovrigt" },
    dedupe_key: `d-chatt-${nr}`,
    status: "ny",
    created_at: new Date().toISOString()
  };
  alla().unshift(f);
  sparat ??= lasSparat();
  sparat.nya.unshift(f);
  spara();
}

/** Svarar på förslagens och domarnas vägar, och `null` för allt annat. */
export function svaraLarande(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const forslagsvag = v === "/agent/forslag" || v.startsWith("/agent/forslag/");
  const domvag = v === "/agent/feedback" && metod === "GET";
  if (!forslagsvag && !domvag) return null;
  // Proxyn tar ingen skrivning från läsrollen (app/api/snajp-support/_auth.ts).
  if (metod !== "GET" && lage("roll") === "lasare") return vanta(() => json(LASROLL, 403), 120);
  const l = lage("larande");
  if (l === "ej_aktiverad") return vanta(() => json(EJ_AKTIVERAD, 409));
  if (l === "fel" && metod === "GET") return vanta(() => json({ error: "Svaret gick inte att tolka. Vänta en liten stund och prova igen.", upstreamStatus: 502 }, 502), 300);

  if (domvag) {
    if (l === "domfel") return vanta(() => json({ detail: "Domarna gick inte att läsa." }, 500));
    return vanta(() => json({ feedback: l === "tom" ? [] : DOMAR.slice(0, 50) }));
  }

  if (v === "/agent/forslag" && metod === "GET") {
    const status = url.searchParams.get("status");
    const limit = Math.max(1, Math.min(200, Number(url.searchParams.get("limit") ?? 50) || 50));
    return vanta(() =>
      json({
        suggestions: l === "tom" ? [] : alla().filter((f) => !status || f.status === status).sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, limit)
      })
    );
  }

  const beslut = v.match(/^\/agent\/forslag\/([^/]+)\/(godkann|avfard|arende)$/);
  if (beslut && metod === "POST") {
    return vanta(() => {
      const f = alla().find((x) => x.id === decodeURIComponent(beslut[1]));
      if (!f) return json({ detail: "Förslaget finns inte." }, 404);
      if (beslut[2] === "godkann") {
        if (f.status !== "ny") return json({ detail: "Förslaget finns inte eller är redan avgjort." }, 404);
        const egen = typeof init?.body === "string" ? (JSON.parse(init.body) as { content?: string }).content : undefined;
        const artikeltext = egen || f.content.content || "";
        if (f.kind === "kb_article" && artikeltext.toLowerCase().includes("[fyll i")) {
          return json({ detail: "Förslaget har uppgifter kvar att fylla i. Öppna det i Lärande och skriv in dem först." }, 422);
        }
        sattStatus(f, "godkand");
        const artikel =
          f.kind === "kb_article"
            ? { id: `artikel-${f.id}`, title: f.content.title ?? f.title, content: artikeltext, category: f.content.category ?? "ovrigt" }
            : null;
        return json({ suggestion: f, created_article: artikel });
      }
      if (beslut[2] === "avfard") {
        sattStatus(f, "avfard");
        return json({ suggestion: f });
      }
      return json({ ticket: { id: `arende-${f.id}`, status: "open", subject: `Undersökning: ${f.title}` }, suggestion: f }, 201);
    }, 700);
  }
  return null;
}
