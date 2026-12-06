/**
 * Förhandsvisningens svar för Kunder och kundens sida (steg 5.15), i adminproxyns och
 * server actionernas form:
 *
 * - Kundlistan är Admin-översiktens (`svar/admin.ts`, `GET /api/admin/tenants`); här läggs
 *   registrets datum på (`kund_sedan`, `avtal_signerat`, `trial_slut`, `status`), som
 *   `list_tenants_with_stats` bär dem.
 * - `GET /api/admin/tenants/{id}/profil?agent_type=` → `{ profil }` (admin_profil.py)
 * - `GET /api/admin/tenants/{id}/kunddata` → `{ kunddata }` (admin_kunddata.py)
 * - `GET /api/admin/tenants/{id}/insyn?agent=` → `{ insyn }` (app/agentcore/insyn.py)
 * - `GET /api/admin/runs?tenant_id=&limit=` → `{ runs }`, `GET /api/admin/runs/{id}` → `{ run }`
 * - `GET /api/admin/prospects/{pid}/kedja?tenant_id=` → `{ kedja }`, `GET /api/admin/skills/fil` → `{ fil }`
 * - Skrivningarna och flyttvägen: `FORHANDS_ADMINKUNDKALLA`, samma form som server actionerna
 *   (lib/crm/adminkundkalla.ts), och de ändrar datan här så att flödet går att följa.
 *
 * Lägen i adressen (`?kund=`): `fel` (proxyn svarar 503 på profilen, registret och insynen),
 * `tom` (inga kontakter, inga körningar, tomt register), `main` (flytten svarar som utanför
 * development), `flyttfel` (flyttvägen svarar med fel), `migration` (tilläggens migration
 * saknas), och för testkunden (steg 7) `undantagen` och `provperiod`. Ett fält vars text
 * innehåller `[fel]` får ett fel när det sparas.
 *
 * Exempel: allt är påhittat och märkt som exempel här och bara här. Domänen är `.test`,
 * telefonserien 070-174 06 xx och personerna heter Kim Exempel och liknande.
 */
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { TENANTS } from "./admin";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const dag = (dagar: number) => new Date(nu - dagar * 864e5).toISOString().slice(0, 10);

// ---------------------------------------------------------------------------
// Registrets datum på Admin-översiktens kunder
// ---------------------------------------------------------------------------

const REGISTER: Record<string, Record<string, unknown>> = {
  "00000000-0000-4000-a000-000000000001": { kund_sedan: dag(300), avtal_signerat: dag(280), trial_slut: dag(286), status: "aktiv" },
  "00000000-0000-4000-a000-000000000002": { kund_sedan: dag(200), avtal_signerat: dag(190), trial_slut: dag(186), status: "aktiv" },
  "00000000-0000-4000-a000-000000000003": { kund_sedan: dag(20), avtal_signerat: null, trial_slut: dag(-5), status: "aktiv" },
  "00000000-0000-4000-a000-000000000004": { kund_sedan: dag(40), avtal_signerat: null, trial_slut: dag(6), status: "pausad" },
  "00000000-0000-4000-a000-000000000005": { kund_sedan: dag(10), avtal_signerat: null, trial_slut: dag(-20), status: "aktiv" },
  "00000000-0000-4000-a000-000000000006": { kund_sedan: dag(120), avtal_signerat: dag(25), trial_slut: dag(106), status: "aktiv" },
  "00000000-0000-4000-a000-000000000007": { kund_sedan: dag(3), avtal_signerat: null, trial_slut: dag(-11), status: "aktiv" },
  "00000000-0000-4000-a000-000000000008": { kund_sedan: dag(30), avtal_signerat: null, trial_slut: null, status: "aktiv" },
  "00000000-0000-4000-a000-000000000009": { kund_sedan: dag(400), avtal_signerat: null, trial_slut: dag(100), status: "avstangd" }
};
for (const t of TENANTS) Object.assign(t, REGISTER[t.id] ?? {});

// ---------------------------------------------------------------------------
// Autopiloten per kund (tillägg E, snajp-support/app/leads/autopilot.py:adminlage)
// ---------------------------------------------------------------------------
//
// Utan parameter är miljöns lås på: kunderna med autopiloten på får körningar. `?autopilot=avstangd`
// visar läget före `LEADS_AUTOPILOT=1`: samma kunder har den på men får inga körningar.
// `?autopilot=okant` visar en kund vars inställningar inte gick att läsa, och `?autopilot=spegel`
// listan i development, där svepet inte startar något. En pausad kund med autopiloten på visas som
// pausad, samma lås som svepet (granskningen 2026-12-06).

const AUTOPILOT: Record<string, { pa: boolean; leads_per_dag: number }> = {
  "00000000-0000-4000-a000-000000000001": { pa: true, leads_per_dag: 10 },
  "00000000-0000-4000-a000-000000000003": { pa: true, leads_per_dag: 25 },
  "00000000-0000-4000-a000-000000000004": { pa: false, leads_per_dag: 10 },
  "00000000-0000-4000-a000-000000000008": { pa: true, leads_per_dag: 10 },
  // Avstängd kund (active = false) med autopiloten på: svepet ser den aldrig.
  "00000000-0000-4000-a000-000000000009": { pa: true, leads_per_dag: 10 }
};

function autopilotFor(t: (typeof TENANTS)[number]) {
  const lage = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("autopilot");
  const ap = AUTOPILOT[t.id] ?? { pa: false, leads_per_dag: 10 };
  if (lage === "okant" && t.id === "00000000-0000-4000-a000-000000000006") return { lage: "okant" as const };
  if (!ap.pa) return { lage: "av" as const, leads_per_dag: ap.leads_per_dag };
  if ((t as { active?: boolean }).active === false) return { lage: "pausad" as const, leads_per_dag: ap.leads_per_dag };
  if (lage === "spegel") return { lage: "spegel" as const, leads_per_dag: ap.leads_per_dag };
  if (t.testlage ?? String(t.slug ?? "").startsWith("testkund-")) return { lage: "testlage" as const, leads_per_dag: ap.leads_per_dag };
  return { lage: lage === "avstangd" ? ("avstangd" as const) : ("pa" as const), leads_per_dag: ap.leads_per_dag };
}
// Läses när listan skickas (JSON tar med en uppräknelig getter), så att `?autopilot=` och testläget gäller just då.
for (const t of TENANTS) Object.defineProperty(t, "autopilot", { get: () => autopilotFor(t), enumerable: true, configurable: true });

// ---------------------------------------------------------------------------
// Testläget (steg 7, docs/crm/TESTLAGE.md § 2.3)
// ---------------------------------------------------------------------------
//
// `GET /api/admin/tenants/{id}/testlage` svarar med fälten i § 2.1, och `PUT /api/admin/testlage/{id}`
// (webbens väg till backendens PUT) med samma fält och `andrat`. Testarbetsytan Exempel (…08) är
// testkunden. Dess läge i adressen (`?kund=`): utan värde i testläge med 7 körningar kvar i dag,
// `undantagen` undantagen av en plattformsadmin, `provperiod` med startad provperiod.
// `GET /api/admin/tenants` bär fältet `testlage` per kund (§ 1.6), och följer med när läget ändras.

const TESTKUND = "00000000-0000-4000-a000-000000000008";
const testlagen = new Map<string, { undantag: boolean; provperiod: boolean }>();

function testlageFor(id: string) {
  const t = tenant(id);
  if (!t) return null;
  const testkund = String(t.slug ?? "").startsWith("testkund-");
  if (testkund && !testlagen.has(id)) testlagen.set(id, { undantag: lage() === "undantagen", provperiod: lage() === "provperiod" });
  const s = testlagen.get(id) ?? { undantag: false, provperiod: false };
  const i = testkund && !s.undantag && !s.provperiod;
  t.testlage = i;
  const midnatt = new Date();
  midnatt.setHours(24, 0, 0, 0);
  return {
    testlage: i,
    testkund,
    lyft: !testkund ? null : s.provperiod ? "provperiod" : s.undantag ? "undantag" : null,
    provperiod_start: s.provperiod ? iso(30) : null,
    provperiod_slut: s.provperiod ? dag(-60) : null,
    undantag: s.undantag,
    korningar_per_dygn: 10,
    korningar_kvar_idag: i ? 7 : null,
    arenden_per_dygn: 10,
    arenden_kvar_idag: i ? 8 : null,
    max_meddelanden_per_arende: 5,
    nollstalls: i ? midnatt.toISOString() : null,
    max_leads_per_korning: 5,
    max_rader_per_lista: 25
  };
}
for (const t of TENANTS) t.testlage = t.id === TESTKUND;

function testlagesvar(id: string, init?: RequestInit) {
  const fore = testlageFor(id);
  if (!fore) return json({ detail: "Kunden finns inte." }, 404);
  if ((init?.method ?? "GET").toUpperCase() !== "PUT") return json(fore);
  if (!fore.testkund) {
    return json({ detail: { kod: "inte_testkund", code: "inte_testkund", message: "Kunden är inte en testkund.", message_en: "The customer is not a test customer.", meddelande: "Kunden är inte en testkund." } }, 409);
  }
  const kropp = JSON.parse(String(init?.body ?? "{}")) as { undantag?: unknown };
  if (typeof kropp.undantag !== "boolean") return json({ error: "Kroppen ska vara { undantag: true | false }." }, 422);
  const s = testlagen.get(id) ?? { undantag: false, provperiod: false };
  const andrat = s.undantag !== kropp.undantag;
  testlagen.set(id, { ...s, undantag: kropp.undantag });
  return json({ ...testlageFor(id), andrat });
}

const tenant = (id: string) => TENANTS.find((t) => t.id === id);

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}
const vanta = <T>(svar: () => T, ms = 300) => new Promise<T>((r) => setTimeout(() => r(svar()), ms));
const lage = () => (typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("kund"));
const FEL_503 = "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.";

// ---------------------------------------------------------------------------
// Profilen (AD-041 till AD-048)
// ---------------------------------------------------------------------------

type Profil = { instruktioner_rav: string; instruktioner_md: string; tone: string; soul: string; affarskontext: string; hash: string };
const PROFILER = new Map<string, Profil>();

function profilFor(id: string, agent: string): Profil {
  const nyckel = `${id}:${agent}`;
  let p = PROFILER.get(nyckel);
  if (!p) {
    const tom = id.endsWith("7");
    p = {
      instruktioner_rav: tom ? "" : agent === "support" ? "Svara aldrig på frågor om garantitider, skicka dem vidare till en människa. Håll svaren korta." : "Skriv aldrig om pris i första mejlet. Nämn bolagets ort när den finns.",
      instruktioner_md: tom ? "" : agent === "support" ? "## Regler\n- Garantitider besvaras aldrig: eskalera till en människa.\n- Svaren hålls under fyra meningar." : "## Regler\n- Inget pris i första mejlet.\n- Nämn bolagets ort när underlaget har den.",
      tone: tom ? "" : "rak och vänlig, aldrig säljig",
      soul: tom ? "" : "Vi säger du. Korta meningar. Inga utropstecken.",
      affarskontext: tom ? "" : "Vi säljer exempeltjänster till påhittade bolag i hela landet. Våra kunder är små och medelstora företag som vill ha snabb hjälp utan krångel.",
      hash: `${(id.slice(-4) + agent).padEnd(12, "0").slice(0, 12)}`
    };
    PROFILER.set(nyckel, p);
  }
  return p;
}

function profilsvar(id: string, agent: string) {
  const t = tenant(id);
  if (!t) return json({ detail: "Kunden finns inte." }, 404);
  const p = profilFor(id, agent);
  return json({
    profil: {
      tenant: { id: t.id, slug: t.slug ?? null, name: t.name },
      agent_type: agent,
      instruktioner_rav: p.instruktioner_rav,
      instruktioner_md: p.instruktioner_md,
      tone: p.tone,
      taxonomy: agent === "support" ? ["leverans", "retur", "betalning"] : [],
      language_policy: "sv_default",
      status: "published",
      pinned_pack_version: null,
      soul: p.soul,
      affarskontext: p.affarskontext,
      installningar: {},
      kb_artiklar: agent === "support" ? 24 : 6,
      instruktionshash: p.hash,
      global_fran_fil: id.endsWith("5"),
      position: {
        instruktioner_md: "system",
        tone: "user (ärendekontext)", // inte-copy: backendens positionsnyckel
        soul: "user (opålitligt innehåll)", // inte-copy: backendens positionsnyckel
        affarskontext: "user (opålitligt innehåll)", // inte-copy: backendens positionsnyckel
        kunskapsbas: "user (enda faktakällan för svar)" // inte-copy: backendens positionsnyckel
      }
    }
  });
}

// ---------------------------------------------------------------------------
// Kundregistret och kontaktpersonerna (AD-061 till AD-066)
// ---------------------------------------------------------------------------

type Kontakt = { id: string; namn: string; roll: string | null; mejl: string | null; telefon: string | null };
type Register = { falt: Record<string, { varde: string | null; kalla: string | null }>; kontakter: Kontakt[]; kraver_avtal: boolean; uppdaterad: string | null };
const REGISTRET = new Map<string, Register>();
let kontaktnr = 100;

function registerFor(id: string): Register {
  let r = REGISTRET.get(id);
  if (!r) {
    const t = tenant(id);
    const slug = String(t?.slug ?? "kund");
    const tom = lage() === "tom";
    const manuell = (v: string | null) => ({ varde: v, kalla: v == null ? null : "manuell" });
    r = {
      falt: {
        orgnr: tom ? { varde: null, kalla: null } : id.endsWith("3") ? { varde: "556000-0003", kalla: "onboarding" } : manuell(`556000-000${id.slice(-1)}`),
        telefon: tom ? manuell(null) : manuell("070-174 06 01"),
        faktureringsmejl: tom ? manuell(null) : manuell(`faktura@${slug}.test`),
        kund_sedan: { varde: String((t as Record<string, unknown> | undefined)?.kund_sedan ?? dag(30)), kalla: "system" },
        faktureringsadress: tom ? manuell(null) : manuell("Exempelgatan 1, 123 45 Exempelstad"),
        foretagsadress: tom ? manuell(null) : manuell("Exempelgatan 1, 123 45 Exempelstad"),
        policy_url: tom || id.endsWith("3") ? manuell(null) : manuell(`https://${slug}.test/integritet`),
        avtal_signerat: manuell(((t as Record<string, unknown> | undefined)?.avtal_signerat as string | null) ?? null)
      },
      kontakter: tom
        ? []
        : [
            { id: `${id}-k1`, namn: "Kim Exempel", roll: "VD", mejl: `kim@${slug}.test`, telefon: "070-174 06 02" },
            { id: `${id}-k2`, namn: "Alex Prov", roll: "Ekonomiansvarig", mejl: `alex@${slug}.test`, telefon: null }
          ],
      kraver_avtal: true,
      uppdaterad: iso(48)
    };
    REGISTRET.set(id, r);
  }
  return r;
}

function kunddatasvar(id: string) {
  const t = tenant(id);
  if (!t) return json({ detail: "Kunden finns inte." }, 404);
  const r = registerFor(id);
  return json({ kunddata: { tenant: { id: t.id, slug: t.slug ?? null, name: t.name, kraver_avtal: r.kraver_avtal }, falt: r.falt, kontakter: r.kontakter, uppdaterad: r.uppdaterad } });
}

// ---------------------------------------------------------------------------
// Underlag och flöde (AD-070 till AD-077)
// ---------------------------------------------------------------------------

const hash = (s: string) => {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  return `${h.toString(16).padStart(8, "0")}${(h ^ 0x5bd1e995).toString(16).padStart(8, "0")}`;
};
const lager = (etikett: string, kalla: string, position: "system" | "user", tecken: number, vem?: string, redigera?: string | null) => ({ etikett, kalla, position, tecken, hash: hash(`${etikett}${kalla}${tecken}`), vem, redigera: redigera ?? null });
const skilldelar = (skill: string) => [
  { skill, del: "SKILL.md", fil: "SKILL.md", tecken: 4200, sha256: hash(`${skill}a`) + hash(`${skill}b`), manifest: "manifest.json", orord: true },
  { skill, del: "Exempel", fil: "exempel.md", tecken: 1800, sha256: hash(`${skill}c`) + hash(`${skill}d`), manifest: "manifest.json", orord: skill !== "leads-outreach" }
];

function steg(bana: string, nr: number, agent: string, skill: string, extra: Partial<Record<string, unknown>> = {}) {
  return {
    typ: "steg" as const,
    id: `${bana}:${nr}`,
    bana,
    agent_type: agent,
    playbook: `${bana}.yaml`,
    skill,
    laddning: nr === 0 ? "hel" : "skopa",
    skopa: nr === 0 ? [] : ["Ton", "Struktur"],
    motivering: nr === 0 ? "Exempel: steget läser hela skillen eftersom underlaget varierar mycket mellan bolag." : null,
    extra_skills: nr === 1 ? [{ skill: "rost", skopa: ["Ord vi undviker"] }] : [],
    radandringar: nr === 1 ? [{ gammal: "Avsluta alltid med en fråga.", ny: "", skal: "Exempel: kunden vill inte ha frågor i slutet." }] : [],
    overlays: nr === 1 ? ["kort-mejl"] : [],
    kraver: nr === 0 ? ["affarskontext", "profil"] : ["affarskontext", "rost"],
    villkor: null,
    villkor_text: null,
    modell: "gemini-exempel-pro",
    modell_falt: nr === 0 ? "LEADS_RESEARCH_MODELL" : null,
    temperatur: nr === 0 ? 0.2 : 0.6,
    thinking: nr === 0 ? "hog" : "lag",
    lager: [
      lager("gemensamt", "agent-core/AGENTS.md", "system", 5200, "Snajp", "/admin/installningar/agentinstruktioner"),
      lager("agent", `agent-core/${agent}.md`, "system", 3100, "Snajp"),
      lager("skill", `skills/${skill}`, "system", 6000, "Snajp"),
      ...(nr === 1 ? [lager("overlay", "overlays/kort-mejl.md", "system", 700, "Snajp")] : []),
      lager("kund", "agent_configs.instructions_md", "system", 420, "Plattformsadmin", "/admin/kunder"),
      lager("kontrakt", "kontrakt/utdata.json", "system", 900, "Snajp")
    ],
    skilldelar: skilldelar(skill),
    anvandare:
      lage() === "tom" || agent === "support"
        ? null
        : { run_id: "00000000-0000-4000-e000-000000000001", created_at: iso(5), kapat: nr === 1, lager: [lager("Bolagsfakta", "registret", "user", 1400), lager("Webbplatsens text", "kontaktsidan", "user", 2600)] },
    ...extra
  };
}
const grind = (bana: string, namn: string, kod: string) => ({ typ: "grind" as const, id: `${bana}:g-${namn}`, grind: namn, kod });

function insynFor(agent: "leads" | "support") {
  const banor =
    agent === "leads"
      ? [
          {
            id: "iris",
            noder: [
              grind("iris", "kalla", "app/leads/sources/merinfo.py:fordela"),
              grind("iris", "forfilter", "app/leads/korning.py:forfilter"),
              grind("iris", "jev", "app/leads/korning.py:forbedom"),
              steg("iris", 0, "leads_research", "leads-research"),
              grind("iris", "kontakt", "app/leads/discovery.py:hamta_person_kontakt"),
              steg("iris", 1, "leads_outreach", "leads-outreach"),
              grind("iris", "faktagrind", "app/leads/faktagrind.py:prova"),
              grind("iris", "ko", "app/leads/ko.py:koa")
            ]
          },
          { id: "grundning", villkor: "faktagrind", noder: [steg("grundning", 0, "leads_outreach", "leads-grundning")] }
        ]
      : [{ id: "support", noder: [grind("support", "pahopp", "app/support/pahopp.py:grind"), steg("support", 0, "support", "support-triage"), steg("support", 1, "support", "support-svar")] }];
  const stegnoder = banor.flatMap((b) => b.noder).filter((n) => n.typ === "steg");
  const texter: Record<string, string> = {};
  for (const n of stegnoder) for (const l of (n as ReturnType<typeof steg>).lager) texter[l.hash] = `Exempeltext för lagret ${l.etikett} (${l.kalla}). Det här är påhittat innehåll i förhandsvisningen.`;
  const kolumner = stegnoder.map((n) => ({ id: n.id, skill: (n as ReturnType<typeof steg>).skill, bana: (n as ReturnType<typeof steg>).bana }));
  const cell = (pos: "system" | "user", tecken: number, nyckel: string) => ({ position: pos, tecken, hash: hash(nyckel) });
  const rad = (id: string, position: "system" | "user", tecken: number, celler: Record<string, ReturnType<typeof cell>>, mer: Partial<{ dott: boolean; okant: boolean; saknas_i: string[] }> = {}) => ({
    id,
    position,
    kalla: `exempel/${id}`,
    vem: position === "system" ? "Snajp" : "Kunden",
    tecken,
    celler,
    dott: mer.dott ?? false,
    okant: mer.okant ?? false,
    saknas_i: mer.saknas_i ?? []
  });
  const [a, b, c] = kolumner.map((k) => k.id);
  const rader =
    agent === "leads"
      ? [
          rad("gemensamt", "system", 5200, { [a]: cell("system", 5200, "g"), [b]: cell("system", 5200, "g"), [c]: cell("system", 5200, "g") }),
          rad("kundinstruktion", "system", 420, { [a]: cell("system", 420, "k"), [b]: cell("system", 420, "k") }),
          rad("affarskontext", "user", 180, { [a]: cell("user", 180, "a"), [b]: cell("user", 180, "a"), [c]: cell("user", 180, "a") }),
          rad("rost", "user", 0, {}, { saknas_i: [b] }),
          rad("produkter", "user", 640, {}, { dott: true }),
          rad("kundresearch", "user", 0, {}, { okant: true })
        ]
      : [
          rad("gemensamt", "system", 5200, { [a]: cell("system", 5200, "g"), [b]: cell("system", 5200, "g") }),
          rad("kunskapsbas", "user", 18000, { [b]: cell("user", 18000, "kb") }),
          rad("onskemal", "user", 220, { [a]: cell("user", 220, "o"), [b]: cell("user", 220, "o") })
        ];
  return { agent, kedja: agent === "leads" ? "iris-v4" : "support-v2", kanal: "chat", banor, texter, matris: { kolumner, rader } };
}

const RUNS = [
  { id: "00000000-0000-4000-e000-000000000001", agent_type: "leads_research", created_at: iso(5), prospect_id: "00000000-0000-4000-f000-000000000001", input: null, output: JSON.stringify({ company_summary: "Exempelbolaget AB säljer påhittade tjänster i Exempelstad." }) },
  { id: "00000000-0000-4000-e000-000000000002", agent_type: "leads_outreach", created_at: iso(5), prospect_id: "00000000-0000-4000-f000-000000000001", input: null, output: "Ämne: Hej från oss\n\nHej Kim, jag såg att ni finns i Exempelstad." },
  { id: "00000000-0000-4000-e000-000000000003", agent_type: "leads_svar", created_at: iso(30), prospect_id: null, input: "Tack, vi återkommer.", output: "Svar på prospektsvar, exempel." },
  { id: "00000000-0000-4000-e000-000000000004", agent_type: "support", created_at: iso(2), prospect_id: null, input: "Hej, när kommer min leverans?", output: "Exempelsvar om leveransen." },
  { id: "00000000-0000-4000-e000-000000000005", agent_type: "support", created_at: iso(26), prospect_id: null, input: "Kan jag returnera en vara efter 40 dagar?", output: "Exempelsvar om retur." }
];

function korningssvar(id: string) {
  const run = RUNS.find((r) => r.id === id);
  if (!run) return json({ error: "Körningen finns inte." }, 404);
  const insyn = insynFor(run.agent_type === "support" ? "support" : "leads");
  const stegnod = insyn.banor.flatMap((b) => b.noder).find((n) => n.typ === "steg" && (n as ReturnType<typeof steg>).agent_type === run.agent_type) as ReturnType<typeof steg> | undefined;
  const step_log = stegnod
    ? [{ skill: stegnod.skill, attempts: 1, escalated: false, escalation_reason: null, latency_ms: 2100, tokens_in: 9000, tokens_out: 400, reasoning_tokens: 0, thinking_mode: "lag", overlay: null, sources_used: [], context_refs: [], spar: 2, lager: [...stegnod.lager, lager("Kundens meddelande", "ärendet", "user", (run.input ?? "").length)], user_message: run.input ?? "", raw_output: run.output ?? "" }]
    : [];
  return json({ run: { ...run, step_log, lagertexter: insyn.texter } });
}

function kedjesvar(pid: string) {
  const insyn = insynFor("leads");
  const noder = insyn.banor[0].noder;
  const utfall = ["slappt", "slappt", "slappt", "kord", "slappt", "kord", "falld", "ej_nadd"] as const;
  return json({
    kedja: {
      prospect: { id: pid, company_name: "Exempelbolaget AB", website: "https://exempelbolaget.test", origin: "iris" },
      kedja: insyn.kedja,
      korningar: RUNS.filter((r) => r.prospect_id === pid).map((r) => ({ id: r.id, agent_type: r.agent_type, created_at: r.created_at })),
      texter: insyn.texter,
      noder: noder.map((n, i) => ({
        typ: n.typ,
        id: n.id,
        grind: n.typ === "grind" ? n.grind : undefined,
        skill: n.typ === "steg" ? n.skill : undefined,
        bana: "iris",
        utfall: utfall[i] ?? "okant",
        skal: utfall[i] === "falld" ? { kod: "ostodda_pastaenden", text: "Exempel: ett påstående om bolagets storlek saknade stöd." } : null,
        run_id: n.typ === "steg" ? RUNS[i === 3 ? 0 : 1].id : undefined,
        post:
          n.typ === "steg"
            ? { skill: n.skill, attempts: 1, escalated: false, escalation_reason: null, latency_ms: 1800, tokens_in: 8000, tokens_out: 500, reasoning_tokens: 0, thinking_mode: "lag", overlay: null, sources_used: [], context_refs: [], spar: 2, lager: [...n.lager, ...(n.anvandare?.lager ?? [])], skilldelar: n.skilldelar, user_message: "Bolagsfakta och webbplatsens text, exempel.", raw_output: "{\"exempel\": true}" }
            : null,
        kallor: n.typ === "grind" && n.grind === "kontakt" ? ["https://exempelbolaget.test/kontakt"] : undefined,
        utdata: n.typ === "grind" && n.grind === "kontakt" ? { mottagare: "info@exempelbolaget.test" } : undefined,
        sidoanrop: n.typ === "steg" && i === 3 ? [{ anrop: "sammanfatta_sajt", model: "gemini-exempel-flash", user_message: "Exempel in", raw_output: "Exempel ut" }] : undefined
      })),
      stannade: { nod: "iris:g-faktagrind", skal: { kod: "ostodda_pastaenden", text: "Exempel: ett påstående saknade stöd." } },
      skills: [
        { steg: "iris:0", skill: "leads-research", run_id: RUNS[0].id, delar: skilldelar("leads-research"), lager: [] },
        { steg: "iris:1", skill: "leads-outreach", run_id: RUNS[1].id, delar: skilldelar("leads-outreach"), lager: [] }
      ]
    }
  });
}

// ---------------------------------------------------------------------------
// Vägarna
// ---------------------------------------------------------------------------

/** Svarar på kundsidans läsningar, och `null` för allt annat. Kundlistan svarar `svaraAdmin`. */
export function svaraAdminKunder(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  // Testläget (steg 7): läsningen genom adminproxyn och undantaget genom webbens egen väg.
  const testlagevag = /^\/api\/admin\/(?:tenants\/([^/]+)\/testlage|testlage\/([^/]+))$/.exec(url.pathname);
  if (testlagevag && (typeof window === "undefined" || window.location.pathname.includes("/admin/kunder"))) {
    const id = decodeURIComponent(testlagevag[1] ?? testlagevag[2]);
    if (testlagevag[1] && metod === "GET") return vanta(() => testlagesvar(id));
    if (testlagevag[2] && metod === "PUT") return vanta(() => testlagesvar(id, init), 700);
  }
  if (metod !== "GET") return null;
  // Bara på kundernas sidor: Loggen (steg 5.16) svarar själv på `/runs` på sina.
  if (typeof window !== "undefined" && !window.location.pathname.includes("/admin/kunder")) return null;
  const vag = url.pathname;
  const tenantvag = /^\/api\/admin\/tenants\/([^/]+)\/(profil|kunddata|insyn)$/.exec(vag);
  if (tenantvag) {
    const [, id, del] = tenantvag;
    if (lage() === "fel") return vanta(() => json({ error: FEL_503, configured: false }, 503));
    if (del === "profil") return vanta(() => profilsvar(decodeURIComponent(id), url.searchParams.get("agent_type") ?? "support"));
    if (del === "kunddata") return vanta(() => kunddatasvar(decodeURIComponent(id)));
    const agent = url.searchParams.get("agent") === "support" ? "support" : "leads";
    return vanta(() => (tenant(decodeURIComponent(id)) ? json({ insyn: insynFor(agent) }) : json({ detail: "Kunden finns inte." }, 404)), 450);
  }
  if (vag === "/api/admin/runs") return vanta(() => json({ runs: lage() === "tom" ? [] : RUNS }));
  const run = /^\/api\/admin\/runs\/([^/]+)$/.exec(vag);
  if (run) return vanta(() => korningssvar(decodeURIComponent(run[1])), 500);
  const kedja = /^\/api\/admin\/prospects\/([^/]+)\/kedja$/.exec(vag);
  if (kedja) return vanta(() => kedjesvar(decodeURIComponent(kedja[1])), 500);
  if (vag === "/api/admin/skills/fil") {
    const skill = url.searchParams.get("skill") ?? "";
    const fil = url.searchParams.get("fil") ?? "";
    return vanta(() => json({ fil: { skill, fil, text: `# ${skill}\n\nExempelinnehåll i ${fil}. Påhittat i förhandsvisningen.`, tecken: 4200, sha256: hash(skill) + hash(fil), manifest: "manifest.json", orord: skill !== "leads-outreach" } }));
  }
  return null;
}

// ---------------------------------------------------------------------------
// Skrivningarna (server actionernas form)
// ---------------------------------------------------------------------------

const TILLAGG = new Map<string, string[]>();
const tillaggFor = (id: string) => TILLAGG.get(id) ?? (id.endsWith("1") ? ["leadlists", "crm", "inbox"] : id.endsWith("2") ? ["vision"] : []);
const felIText = (falt: Record<string, unknown>) => Object.values(falt).some((v) => typeof v === "string" && v.includes("[fel]"));

const FLYTTADE: { typ: string; ref_id: string; resultat: string; flyttad_at: string | null }[] = [{ typ: "korning", ref_id: "job-exempel-3", resultat: "ok", flyttad_at: iso(72) }];

/** Inloggningarna i förhandsvisningen: ett konto utan lösenord och med en påhittad adress, som Buddy-fallet. */
const KONTON: Record<string, { id: string; email: string | null; namn: string | null; roll: string | null; harLosenord: boolean; bekraftad: boolean; plattformsadmin: boolean; skapad: string | null }[]> = {};
const kontonFor = (tenantId: string) =>
  (KONTON[tenantId] ??= [
    { id: "00000000-0000-4000-b000-000000000001", email: "demo-3ad4a3e2@demo.snajp.local", namn: "Testkonto", roll: "owner", harLosenord: false, bekraftad: true, plattformsadmin: false, skapad: iso(240) },
    { id: "00000000-0000-4000-b000-000000000002", email: "kim@exempelbolaget.test", namn: "Kim Exempel", roll: "viewer", harLosenord: true, bekraftad: true, plattformsadmin: false, skapad: iso(96) }
  ]);

export const FORHANDS_ADMINKUNDKALLA: Adminkundkalla = {
  async hamtaKonton(tenantId) {
    return vanta(() => ({ konton: kontonFor(tenantId).map((k) => ({ ...k })) }), 400);
  },
  async andraInloggningsmejl(tenantId, userId, epost) {
    return vanta(() => {
      const k = kontonFor(tenantId).find((x) => x.id === userId);
      if (!k) return { success: false, error: "Kontot hör inte till den här kundens arbetsyta." };
      const ny = epost.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(ny)) return { success: false, error: "Det är ingen giltig e-postadress." };
      k.email = ny;
      return { success: true, konto: { ...k } };
    }, 500);
  },
  async skapaLosenordslank(tenantId, userId) {
    return vanta(() => {
      if (!kontonFor(tenantId).some((x) => x.id === userId)) return { success: false, error: "Kontot hör inte till den här kundens arbetsyta." };
      return { success: true, lank: `${window.location.origin}/auth/reset?token=exempeltokenfranforhandsvisningen0000000000`, giltigMinuter: 60 };
    }, 500);
  },
  async sparaProfil(tenantId, falt) {
    await vanta(() => null, 600);
    if (felIText(falt)) return { success: false, error: "Backenden svarade 503." };
    const p = profilFor(tenantId, falt.agent_type ?? "support");
    for (const k of ["instruktioner_rav", "tone", "soul", "affarskontext"] as const) if (falt[k] !== undefined) p[k] = falt[k] as string;
    if (falt.instruktioner_rav !== undefined) {
      p.instruktioner_md = falt.instruktioner_rav ? `## Regler\n${falt.instruktioner_rav.split(/\n+/).map((r) => `- ${r}`).join("\n")}` : "";
      p.hash = hash(falt.instruktioner_rav).slice(0, 12);
      return { success: true, sparat: ["instructions_md"], anmarkning: "Exempel: modellen bakade in texten i kundens instruktioner. Gäller nästa körning." };
    }
    return { success: true, sparat: Object.keys(falt) };
  },
  async hamtaTillagg(tenantId) {
    await vanta(() => null, 250);
    if (lage() === "migration") {
      return {
        addons: tillaggFor(tenantId) as never,
        error: "Tilläggen kan inte läsas eller sparas: databasfunktionerna från migration 063 finns inte i den här miljön. Kör python scripts/railway_migrate.py --env development --apply och ladda om sidan.",
        migrationSaknas: true
      };
    }
    return { addons: tillaggFor(tenantId) as never };
  },
  async sattTillagg(tenantId, addons) {
    await vanta(() => null, 500);
    TILLAGG.set(tenantId, addons);
    return { success: true, addons: addons as never };
  },
  async sattAktiv(tenantId, active, orsak) {
    await vanta(() => null, 700);
    if (orsak.includes("[fel]")) return { error: "Backenden svarade 503." };
    const t = tenant(tenantId);
    if (t) {
      t.active = active;
      t.status = active ? "aktiv" : "avstangd";
    }
    return { active };
  },
  async konvertera(input) {
    await vanta(() => null, 900);
    const till = TENANTS.find((t) => t.slug === input.till);
    return {
      rapport: {
        ok: true,
        apply: input.apply,
        meddelande: input.apply
          ? "Klart. Målets konfiguration är nu identisk med testytans. Ärenden, mail och körningar kopierades inte."
          : "Torrkörning. Inget skrevs. Så här skulle målet ändras:",
        fran: { slug: input.fran, id: "00000000-0000-4000-a000-000000000008" },
        till: { slug: input.till, id: String(till?.id ?? ""), name: till?.name },
        kunskapsbas: { fran: 12, till: 30 },
        rostdokument: { fran: 1, till: 1 },
        fackregler: { fran: 4, till: 6 },
        prospekt: []
      }
    };
  },
  async sparaKunddata(tenantId, falt) {
    await vanta(() => null, 600);
    if (felIText(falt)) return { success: false, error: "Ogiltigt datum i fältet avtal_signerat." };
    const r = registerFor(tenantId);
    for (const [k, v] of Object.entries(falt)) {
      if (k === "kraver_avtal") r.kraver_avtal = Boolean(v);
      else r.falt[k] = { varde: v === "" ? null : String(v), kalla: v === "" ? null : "manuell" };
    }
    r.uppdaterad = new Date().toISOString();
    return { success: true };
  },
  async skapaKontakt(tenantId, kontakt) {
    await vanta(() => null, 500);
    if (felIText(kontakt)) return { success: false, error: "Backenden svarade 503." };
    kontaktnr += 1;
    registerFor(tenantId).kontakter.push({ id: `${tenantId}-k${kontaktnr}`, namn: kontakt.namn, roll: kontakt.roll || null, mejl: kontakt.mejl || null, telefon: kontakt.telefon || null });
    return { success: true };
  },
  async uppdateraKontakt(tenantId, kontaktId, falt) {
    await vanta(() => null, 500);
    if (felIText(falt)) return { success: false, error: "Backenden svarade 503." };
    const k = registerFor(tenantId).kontakter.find((x) => x.id === kontaktId);
    if (!k) return { success: false, error: "Kontaktpersonen finns inte." };
    Object.assign(k, { namn: falt.namn ?? k.namn, roll: falt.roll || null, mejl: falt.mejl || null, telefon: falt.telefon || null });
    return { success: true };
  },
  async taBortKontakt(tenantId, kontaktId) {
    await vanta(() => null, 500);
    const r = registerFor(tenantId);
    r.kontakter = r.kontakter.filter((k) => k.id !== kontaktId);
    return { success: true };
  },
  async provaKb(_tenantId, fraga) {
    await vanta(() => null, 600);
    const ingen = /xyz/i.test(fraga);
    return {
      prov: {
        fraga,
        forsok: [fraga, `${fraga} leverans`],
        utan_omformulering: true,
        artiklar: ingen
          ? []
          : [
              { id: "kb-1", title: "Leveranstider", tecken: 820, utdrag: "Exempel: vi skickar inom två arbetsdagar, och leveransen tar normalt tre till fem dagar." },
              { id: "kb-2", title: "Retur och ångerrätt", tecken: 1140, utdrag: "Exempel: du har 30 dagars öppet köp från att varan levererats." }
            ]
      }
    };
  },
  async flyttbart(slug) {
    await vanta(() => null, 500);
    if (lage() === "main") return null;
    if (lage() === "flyttfel") return { error: "Backenden svarade 502: Kunde inte nå main." };
    const tom = lage() === "tom";
    return {
      status: {
        spegel: { environment: "development", seeded_at: iso(24 * 20), lage: "spegel", synkad_at: iso(0.4), senaste_forsok_at: iso(0.4), senaste_utfall: "hoppade:2", senaste_antal: { prospects: { uppdaterade: 14 }, ss_emails: { nya: 3 } } },
        synk_alder_min: 24,
        synk_forsenad: false,
        mal_konfigurerat: true,
        nyckel_konfigurerad: true
      },
      kandidater: {
        tenant_id: String(TENANTS.find((t) => t.slug === slug)?.id ?? ""),
        mejl: tom
          ? []
          : [
              { id: "mejl-exempel-1", subject: "Fråga om leverans", from_email: "kund@exempel.test", status: "answered", klass: "support", received_at: iso(3), is_test: false },
              { id: "mejl-exempel-2", subject: "Testmejl från Snajp", from_email: "test@snajp.test", status: "answered", klass: "support", received_at: iso(20), is_test: true }
            ],
        korningar: tom
          ? []
          : [
              { job_id: "job-exempel-1", status: "klar", scope: "iris", created_at: iso(6), is_test: false, mal: 10, levererade: 10 },
              { job_id: "job-exempel-2", status: "vilande", scope: "iris", created_at: iso(30), is_test: true, mal: 5, levererade: 3 },
              { job_id: "job-exempel-3", status: "klar", scope: "lista", created_at: iso(80), is_test: false, mal: 20, levererade: 20 }
            ],
        listor: tom ? [] : [{ id: "lista-exempel-1", titel: "Ringlista, Iris exempel", status: "klar", kalla: "iris", is_test: true, rader: 12, created_at: iso(10) }],
        flyttade: FLYTTADE
      }
    };
  },
  async flytta(_slug, _typ, ids) {
    await vanta(() => null, 1200);
    const rader = ids.map((id) => {
      const redan = FLYTTADE.some((f) => f.ref_id === id && f.resultat === "ok");
      if (!redan) FLYTTADE.push({ typ: _typ, ref_id: id, resultat: "ok", flyttad_at: new Date().toISOString() });
      return { ref_id: id, resultat: redan ? "redan_flyttad" : "importerad" };
    });
    return { rader };
  }
};
