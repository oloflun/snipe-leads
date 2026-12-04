/**
 * Förhandsvisningens svar för Loggen (steg 5.16), i adminproxyns form
 * (`/api/admin/[...path]` → backendens `snajp-support/app/api/admin.py`):
 *
 * - `GET /api/admin/runs?tenant_id=&agent_type=&limit=&sammandrag=` → `{ runs }`, senast först,
 *   utan step_log i sammandraget (storage.list_agent_runs_all, kvittona med `bokforingschatt`)
 * - `GET /api/admin/runs/{id}` → `{ run }` med `lagertexter`, eller 404 `Körningen finns inte.`
 * - `GET /api/admin/events?level=&limit=` → `{ events }`, senast först (list_platform_events)
 * - Källan `FORHANDS_LOGGKALLA`: skillfilen ur `hamtaSkillfil`.
 *
 * Svarar bara på sidorna under `/admin/logg`, så att Admin-översiktens svar (svar/admin.ts)
 * står orörda. Lägen i adressen: `?logg=tom` (inga körningar, inga händelser) och
 * `?logg=fel` (proxyn svarar 503, som när master-nyckeln saknas).
 *
 * Spåren att titta på, i backendens form: `…b000-000000000001` (support, spår 2 med lager,
 * eskalerade i steg 3, faktagrinden sist och släppt), `…02` (research, äldre kapat spår,
 * grindarna släppte), `…03` (utkast, kön fällde), `…04` (inget spår, onboardingens Fas A),
 * `…05` (step_log som sträng), `…06` (research fälld av källmaterialet) och `…99` (finns inte).
 *
 * Exempel: alla bolag och texter är påhittade, märkta som exempel här och bara här.
 */
import type { Loggkalla } from "@/lib/crm/adminloggkalla";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const runId = (n: number) => `00000000-0000-4000-b000-${String(n).padStart(12, "0")}`;

const KUNDER = [
  { slug: "exempelbolaget", name: "Exempelbolaget AB" },
  { slug: "provhandeln", name: "Provhandeln i Norr AB" },
  { slug: "latsasbygg", name: "Låtsasbygg AB" },
  { slug: "fiktiva-fastigheter", name: "Fiktiva Fastigheter AB" },
  { slug: "skissforetaget", name: "Skissföretaget AB" },
  { slug: "mockupmedia", name: "Mockupmedia AB" },
  { slug: "exempelverkstaden", name: "Exempelverkstaden AB" }
];
const TYPER = ["support", "support", "support", "leads_research", "leads_outreach", "leads_svar", "leads_followup", "leads", "bookkeeping", "demo"];

type Run = {
  id: string;
  tenant_id: string;
  tenant_slug: string | null;
  tenant_name: string | null;
  agent_type: string;
  pack_version: string;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number | null;
  created_at: string;
  bokforingschatt?: boolean;
};

/** Ett bestämt slumptal, så att samma körningar står varje gång. */
const slump = (n: number) => {
  const x = Math.sin(n * 9301 + 49297) * 233280;
  return x - Math.floor(x);
};

const RUNS: Run[] = Array.from({ length: 96 }, (_, i) => {
  const kund = KUNDER[Math.floor(slump(i + 1) * KUNDER.length)];
  const typ = TYPER[Math.floor(slump(i + 7) * TYPER.length)];
  const tunga = typ.startsWith("leads") ? 6 : typ === "bookkeeping" ? 2 : 1;
  return {
    id: runId(100 + i),
    tenant_id: `00000000-0000-4000-a000-0000000000${String(KUNDER.indexOf(kund) + 1).padStart(2, "0")}`,
    tenant_slug: kund.slug,
    tenant_name: kund.name,
    agent_type: typ,
    pack_version: typ.startsWith("leads") ? "iris-2026.11.28-7f3c9a1e" : typ === "bookkeeping" ? "kvitto-2026.10.17-2b8d" : "support-2026.11.30-c41d0e9b",
    tokens_in: Math.round((3_000 + slump(i + 3) * 18_000) * tunga),
    tokens_out: Math.round((400 + slump(i + 5) * 2_400) * tunga),
    latency_ms: i % 23 === 0 ? null : Math.round(300 + slump(i + 11) ** 2 * (typ.startsWith("leads") ? 90_000 : 14_000)),
    created_at: iso(1 + i * 3.4 + slump(i) * 2),
    ...(typ === "bookkeeping" ? { bokforingschatt: slump(i + 13) > 0.5 } : {})
  };
});

/** De fem körningarna med ett eget spår, överst i listan. */
const SARSKILDA: Run[] = [
  { id: runId(1), tenant_id: "00000000-0000-4000-a000-000000000002", tenant_slug: "provhandeln", tenant_name: "Provhandeln i Norr AB", agent_type: "support", pack_version: "support-2026.11.30-c41d0e9b", tokens_in: 18_420, tokens_out: 1_212, latency_ms: 8_400, created_at: iso(3) },
  { id: runId(2), tenant_id: "00000000-0000-4000-a000-000000000001", tenant_slug: "exempelbolaget", tenant_name: "Exempelbolaget AB", agent_type: "leads_research", pack_version: "iris-2026.09.30-1a2b3c4d", tokens_in: 42_100, tokens_out: 3_870, latency_ms: 46_200, created_at: iso(5) },
  { id: runId(3), tenant_id: "00000000-0000-4000-a000-000000000003", tenant_slug: "latsasbygg", tenant_name: "Låtsasbygg AB", agent_type: "leads_outreach", pack_version: "iris-2026.11.28-7f3c9a1e", tokens_in: 9_300, tokens_out: 610, latency_ms: 3_100, created_at: iso(8) },
  { id: runId(4), tenant_id: "00000000-0000-4000-a000-000000000007", tenant_slug: "exempelverkstaden", tenant_name: "Exempelverkstaden AB", agent_type: "onboarding", pack_version: "onboarding-2026.11.02", tokens_in: 12_000, tokens_out: 4_000, latency_ms: 21_000, created_at: iso(12) },
  { id: runId(6), tenant_id: "00000000-0000-4000-a000-000000000004", tenant_slug: "fiktiva-fastigheter", tenant_name: "Fiktiva Fastigheter AB", agent_type: "leads_research", pack_version: "iris-2026.11.28-7f3c9a1e", tokens_in: 7_800, tokens_out: 420, latency_ms: 9_400, created_at: iso(18) },
  { id: runId(5), tenant_id: "00000000-0000-4000-a000-000000000001", tenant_slug: "exempelbolaget", tenant_name: "Exempelbolaget AB", agent_type: "support", pack_version: "support-2026.11.30-c41d0e9b", tokens_in: 6_100, tokens_out: 540, latency_ms: 1_900, created_at: iso(15) }
];

const ALLA = [...SARSKILDA, ...RUNS].sort((x, y) => y.created_at.localeCompare(x.created_at));

const steg = (skill: string, extra: Record<string, unknown> = {}) => ({
  skill,
  attempts: 1,
  escalated: false,
  escalation_reason: null,
  latency_ms: 1_800,
  tokens_in: 4_200,
  tokens_out: 380,
  reasoning_tokens: 120,
  thinking_mode: "låg",
  overlay: null,
  sources_used: [],
  context_refs: [],
  model: "gemini-2.5-flash",
  ...extra
});

const ANVANDARE_1 =
  "## Kundens fråga\nHej! Jag beställde ett exempelpaket förra veckan och har inte fått något besked om leveransen. Ordernummer EX-1042.\n\n## Tidigare i samtalet\nInget.\n\n## Kunskapsbasen\nLeveranstid: 3 till 5 arbetsdagar. Spårning skickas per mejl när paketet lämnar lagret.";
const LAGER_1 = [
  { etikett: "gemensamt", kalla: "plattform/gemensamt.md", position: "system", tecken: 1_840, hash: "a1b2c3d4e5f6a7b8", vem: "Plattformsadmin", redigera: "/admin/installningar/agentinstruktioner" },
  { etikett: "agent", kalla: "agenter/support/SOUL.md", position: "system", tecken: 2_600, hash: "b2c3d4e5f6a7b8c9", vem: "Kunden" },
  { etikett: "skill", kalla: "skills/svara-pa-arende", position: "system", tecken: 5_200, hash: "c3d4e5f6a7b8c9d0", vem: "Snajp" },
  { etikett: "kund", kalla: "kund/provhandeln/regler", position: "system", tecken: 980, hash: "d4e5f6a7b8c9d0e1", vem: "Kunden" },
  { etikett: "kontrakt", kalla: "kontrakt/svar.json", position: "system", tecken: 420, hash: "e5f6a7b8c9d0e1f2", vem: "Snajp" },
  { etikett: "Kundens fråga", kalla: "inkorgen", position: "user", tecken: 136, hash: "f6a7b8c9d0e1f2a3" },
  { etikett: "Tidigare i samtalet", kalla: "trådens historik", position: "user", tecken: 33, hash: "a7b8c9d0e1f2a3b4" },
  { etikett: "Kunskapsbasen", kalla: "kb: leveranser", position: "user", tecken: ANVANDARE_1.length - 169, hash: "b8c9d0e1f2a3b4c5" }
];
const LAGERTEXTER: Record<string, string> = {
  a1b2c3d4e5f6a7b8: "Exempel: Du är en agent hos Snajp. Svara på svenska om kunden skriver svenska. Hitta aldrig på fakta.",
  b2c3d4e5f6a7b8c9: "Exempel: Vi är ett påhittat bolag. Tonen är varm och kort. Vi lovar aldrig leveransdatum.",
  c3d4e5f6a7b8c9d0: "Exempel: Läs frågan, slå upp kunskapsbasen, skriv ett svar. Eskalera när ordern inte går att hitta.",
  d4e5f6a7b8c9d0e1: "Exempel: Frågor om fakturor går alltid till en människa.",
  e5f6a7b8c9d0e1f2: "Exempel: Svara med JSON: { svar, eskalera, skal }."
};

const DETALJER: Record<string, unknown> = {
  [runId(1)]: {
    step_log: [
      steg("klassa-arende", { tokens_in: 2_100, tokens_out: 60, latency_ms: 900, sources_used: ["inkorgen"] }),
      { step: "anrop:hamta_order", order: "EX-1042", svar: "hittades inte", ms: 220 },
      steg("slå-upp-kunskapsbasen", { sources_used: ["kb: leveranser", "kb: spårning"], latency_ms: 1_400 }),
      steg("svara-pa-arende", {
        attempts: 2,
        escalated: true,
        escalation_reason: "Exempel: ordern EX-1042 finns inte i orderhistoriken, och agenten får inte lova något om en order den inte hittar.",
        spar: 2,
        lager: LAGER_1,
        skilldelar: [
          { skill: "svara-pa-arende", del: "SKILL.md", fil: "SKILL.md", tecken: 3_100, sha256: "9f8e7d6c5b4a", orord: true },
          { skill: "svara-pa-arende", del: "eskalering", fil: "eskalering.md", tecken: 2_100, sha256: "8e7d6c5b4a39", orord: false }
        ],
        user_message: ANVANDARE_1,
        raw_output: '{ "svar": null, "eskalera": true, "skal": "Ordern finns inte" }',
        reasoning_content: "Exempel: ordernumret matchar ingen order. Kunskapsbasen säger leveranstid, men utan ordern går det inte att säga var paketet är."
      }),
      // support_agent.py lägger alltid faktagrinden sist: niva, ok, reparerad och detalj.
      { step: "grind:faktagrind", niva: "strikt", ok: true, reparerad: false, detalj: { ostodda: [] } }
    ]
  },
  [runId(2)]: {
    step_log: [
      steg("research-bolag", {
        spar: 1,
        system_prompt: "Exempel (kapat): Du är Iris. Researcha bolaget på dess egen webbplats …",
        user_message: "Exempel: Bolag: Exempelbolaget AB, exempelbolaget.test. Hitta kontaktvägar och en nyhet.",
        raw_output: '{ "kontakt": "info@exempelbolaget.test", "nyhet": "Exempel: ny lokal i Umeå" }',
        latency_ms: 22_100
      }),
      // leads_research_v2.py: kallmaterial, bedömning och kontakt, sedan underlaget till utkastet sist.
      { step: "grind:kallmaterial", tecken: 4_210, utslag: "slappt", kallor: ["https://exempelbolaget.test", "https://exempelbolaget.test/om-oss"] },
      { step: "grind:bedomning", qualified: true, niva: "a", score_total: 78, disqualifiers: [], rader: [] },
      { step: "grind:kontakt", kontaktniva: "bolag", saknas: false, skal: null },
      { step: "underlag:utkast", company_summary: "Exempel: ett påhittat bolag med ny lokal.", qualified: true }
    ]
  },
  [runId(3)]: {
    // leads_research_v2.py (utkastet): faktagrinden, kön och strukturen sist.
    step_log: [
      steg("skriv-utkast", { latency_ms: 1_200 }),
      { step: "grind:faktagrind", ok: true, fired: false, repaired: false, unsupported_before: [], unsupported_after: [] },
      { step: "grind:ko", koad: false, skal: "Exempel: adressen står i spärrlistan, så utkastet köades inte." },
      { step: "struktur", struktur: "a" }
    ]
  },
  [runId(4)]: { step_log: [] },
  [runId(5)]: { step_log: JSON.stringify([steg("svara-pa-arende", { latency_ms: 1_700, sources_used: ["kb: öppettider"] }), { step: "grind:faktagrind", niva: "normal", ok: true, reparerad: false, detalj: {} }]) },
  // Researchen fälld av källmaterialet: underlagsposten står ändå sist.
  [runId(6)]: {
    step_log: [
      steg("research-bolag", { latency_ms: 9_400 }),
      { step: "grind:kallmaterial", tecken: 0, utslag: "falld", kallor: [] },
      { step: "grind:bedomning", qualified: false, niva: null, score_total: 0, disqualifiers: ["Exempel: inget underlag"], rader: [] },
      { step: "grind:kontakt", kontaktniva: null, saknas: true, skal: "Exempel: ingen adress hittades" },
      { step: "underlag:utkast", company_summary: null, qualified: false }
    ]
  }
};

/** Ett spår för de körningar som inte har ett eget: två steg som gick igenom, med grindarna i backendens form. */
function genereratSpar(r: Run) {
  const grindar: Record<string, unknown>[] =
    r.agent_type === "support"
      ? [{ step: "grind:faktagrind", niva: "normal", ok: true, reparerad: false, detalj: {} }]
      : r.agent_type === "leads_research"
        ? [
            { step: "grind:kallmaterial", tecken: 3_100, utslag: "slappt", kallor: [] },
            { step: "grind:bedomning", qualified: true },
            { step: "grind:kontakt", saknas: false, skal: null },
            { step: "underlag:utkast", qualified: true }
          ]
        : [];
  const forsta = r.agent_type.startsWith("leads") ? "research-bolag" : r.agent_type === "bookkeeping" ? "lasa-kvitto" : "klassa-arende";
  const andra = r.agent_type.startsWith("leads") ? "skriv-utkast" : r.agent_type === "bookkeeping" ? "kontera" : "svara-pa-arende";
  return [steg(forsta, { tokens_in: Math.round((r.tokens_in ?? 0) * 0.4), tokens_out: Math.round((r.tokens_out ?? 0) * 0.3) }), steg(andra, { tokens_in: Math.round((r.tokens_in ?? 0) * 0.6), tokens_out: Math.round((r.tokens_out ?? 0) * 0.7) }), ...grindar];
}

const EVENT = (id: string, timmar: number, level: "error" | "warning" | "info", source: string, message: string, slug: string | null, run_id: string | null = null) => ({
  id,
  tenant_slug: slug,
  level,
  source,
  message,
  detail: {},
  run_id,
  created_at: iso(timmar)
});

const EVENTS = [
  EVENT("l1", 2, "info", "admin.impersonation", "Plattformsadmin öppnade arbetsytan för Exempelbolaget AB.", "exempelbolaget"),
  EVENT("l2", 3, "warning", "support.eskalering", "Ärendet eskalerades: ordern finns inte.", "provhandeln", runId(1)),
  EVENT("l3", 4, "error", "leads.research", "RateLimitError: Error code: 429 - [{'error': {'code': 429, 'message': 'Resource has been exhausted (e.g. check quota).', 'status': 'RESOURCE_EXHAUSTED', 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '38s'}]}}]", "exempelbolaget"),
  EVENT("l4", 9, "error", "leads.research", "RateLimitError: Error code: 429 - [{'error': {'code': 429, 'message': 'Resource has been exhausted (e.g. check quota).', 'status': 'RESOURCE_EXHAUSTED', 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '38s'}]}}]", "latsasbygg"),
  EVENT("l5", 30, "error", "leads.research", "RateLimitError: Error code: 429 - [{'error': {'code': 429, 'message': 'Resource has been exhausted (e.g. check quota).', 'status': 'RESOURCE_EXHAUSTED', 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '38s'}]}}]", "latsasbygg"),
  EVENT("l6", 6, "info", "admin.kundstatus", "Kontoläget ändrat till pausad. Orsak: Exempel: kunden pausar över jul.", "fiktiva-fastigheter"),
  EVENT("l7", 8, "warning", "leads.utskick", "Utskicket stoppades av spärrlistan.", "latsasbygg", runId(3)),
  EVENT("l8", 14, "error", "support.smtp", "SMTPAuthenticationError: (535, b'5.7.8 Username and Password not accepted.')", "exempelbolaget"),
  EVENT("l9", 20, "info", "admin.profil", "Agentprofilen ändrad: tonläge, instruktioner.", "provhandeln"),
  EVENT("l10", 26, "info", "admin.kunddata", "Kunduppgifter ändrade: orgnr, adress.", "skissforetaget"),
  EVENT("l11", 40, "warning", "support.kb", "Kunskapsbasen saknar svar på en återkommande fråga.", "skissforetaget"),
  EVENT("l12", 52, "error", "scheduler", "asyncpg.exceptions.UndefinedColumnError: column \"senast_kontaktad\" does not exist", null),
  EVENT("l13", 70, "info", "admin.lista_till_kund", "Listan Exempel kopierad till kunden.", "exempelverkstaden"),
  EVENT("l14", 96, "info", "admin.impersonation", "Plattformsadmin öppnade arbetsytan för Låtsasbygg AB.", "latsasbygg"),
  EVENT("l15", 120, "warning", "leads.kontakt", "Ingen kontaktmejl hittades på sajten.", "exempelbolaget"),
  EVENT("l16", 150, "error", "support.smtp", "SMTPAuthenticationError: (535, b'5.7.8 Username and Password not accepted.')", "exempelbolaget"),
  EVENT("l17", 190, "info", "admin.avstangning", "Kontot avstängt. Orsak: Exempel: avtalet uppsagt.", "mockupmedia"),
  EVENT("l18", 230, "error", "leads.research", "TimeoutError: Sajten svarade inte inom 30 sekunder.", "fiktiva-fastigheter"),
  EVENT("l19", 280, "info", "admin.instruktioner", "Agentinstruktionerna ändrade: 4 210 tecken före, 4 388 efter.", null),
  EVENT("l20", 320, "warning", "leads.kontakt", "Ingen kontaktmejl hittades på sajten.", "latsasbygg")
];

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Svarar på loggens vägar på sidorna under `/admin/logg`, och `null` för allt annat. */
export function svaraAdminLogg(url: URL, init?: RequestInit): Promise<Response> | null {
  if (typeof window === "undefined" || !window.location.pathname.includes("/admin/logg")) return null;
  if ((init?.method ?? "GET").toUpperCase() !== "GET") return null;
  const vag = url.pathname;
  if (vag !== "/api/admin/runs" && vag !== "/api/admin/events" && !vag.startsWith("/api/admin/runs/")) return null;
  const lage = new URLSearchParams(window.location.search).get("logg");
  const vanta = (svar: () => Response, ms = 350) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
  if (lage === "fel") {
    return vanta(() => json({ error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false }, 503));
  }
  const tom = lage === "tom";
  const grans = (standard: number, tak: number) => Math.max(1, Math.min(Number(url.searchParams.get("limit") ?? standard) || standard, tak));

  if (vag === "/api/admin/runs") {
    const typ = url.searchParams.get("agent_type");
    const kund = url.searchParams.get("tenant_id");
    const ut = tom ? [] : ALLA.filter((r) => (!typ || r.agent_type === typ) && (!kund || r.tenant_id === kund)).slice(0, grans(50, 200));
    return vanta(() => json({ runs: ut }));
  }
  if (vag.startsWith("/api/admin/runs/")) {
    const id = decodeURIComponent(vag.slice("/api/admin/runs/".length));
    const run = tom ? null : ALLA.find((r) => r.id === id);
    if (!run) return vanta(() => json({ detail: "Körningen finns inte." }, 404));
    const detalj = (DETALJER[id] as { step_log: unknown } | undefined) ?? { step_log: genereratSpar(run) };
    return vanta(() => json({ run: { ...run, ...detalj, input: null, output: null, lagertexter: id === runId(1) ? LAGERTEXTER : {} } }));
  }
  const niva = url.searchParams.get("level");
  const ut = tom ? [] : EVENTS.filter((e) => !niva || e.level === niva).slice(0, grans(100, 500));
  return vanta(() => json({ events: ut }));
}

/** Skillfilen ur minnet, i `hamtaSkillfil`s form. */
export const FORHANDS_LOGGKALLA: Loggkalla = {
  async skillfil(skill, fil) {
    await new Promise((r) => setTimeout(r, 400));
    if (fil === "eskalering.md") return { error: "Exempel: filen gick inte att läsa i förhandsvisningen." };
    return {
      fil: {
        skill,
        fil,
        text: `# ${skill}\n\nExempel: så här svarar agenten på ett ärende.\n\n1. Läs frågan.\n2. Slå upp kunskapsbasen.\n3. Skriv svaret, eller eskalera.`,
        tecken: 3_100,
        sha256: "9f8e7d6c5b4a",
        manifest: "manifest.json",
        orord: true
      }
    };
  }
};
