import "server-only";

import { headers } from "next/headers";
import { getPlatformAdmin } from "@/lib/auth/admin";
import { proxyWithApiKey } from "@/app/api/snajp-support/_lib";
import { readJsonBody } from "@/lib/http/json";

/**
 * Adminvyns datahämtning, server-side.
 *
 * Går direkt mot backenden i stället för via den egna /api/admin-routen:
 * en server component som fetchar sin egen HTTP-endpoint betyder en extra
 * rundtur och en cookie som måste vidarebefordras för hand. Grinden är
 * densamma — `getPlatformAdmin()` anropas här också, inte bara i layouten,
 * eftersom en funktion som läser över alla kunder inte ska gå att anropa
 * från fel ställe utan att märka det.
 */

export class AdminUnavailableError extends Error {}

async function adminFetch<T>(path: string, fallback: T): Promise<T | AdminUnavailableError> {
  if (!(await getPlatformAdmin())) {
    return new AdminUnavailableError("Inte plattformsadmin.");
  }

  const masterKey = process.env.SNAJP_MASTER_API_KEY;
  if (!masterKey) {
    return new AdminUnavailableError(
      "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns."
    );
  }

  const response = await proxyWithApiKey(`/api/admin${path}`, { method: "GET" }, masterKey);
  if (!response.ok) {
    const body = await readJsonBody<{ error?: string }>(response).catch(() => null);
    return new AdminUnavailableError(
      body?.error ?? `Backenden svarade ${response.status} på ${path}.`
    );
  }

  // Adminvyn är ett driftverktyg: en tom kropp ska bli ett synligt fel, inte
  // en nolla som ser ut som ett mätvärde.
  let body: Record<string, unknown> | null;
  try {
    body = await readJsonBody<Record<string, unknown>>(response);
  } catch (cause) {
    return new AdminUnavailableError(
      cause instanceof Error ? cause.message : `Kunde inte läsa svaret från ${path}.`
    );
  }
  if (!body) {
    return new AdminUnavailableError(`Backenden svarade utan innehåll på ${path}.`);
  }

  const key = Object.keys(body)[0];
  return (body[key] as T) ?? fallback;
}

export type Autopilotrad = { lage: "pa" | "avstangd" | "testlage" | "pausad" | "spegel" | "av" | "okant"; leads_per_dag?: number };

export type TenantRow = {
  id: string;
  slug: string | null;
  name: string;
  /** `ss_tenants.active`. Saknas i äldre backendsvar — tolka frånvaro som aktiv. */
  active?: boolean;
  /**
   * `ss_tenants.status` (migration 080): aktiv, pausad eller avstangd.
   * Saknas i äldre backendsvar — härled då ur `active` (false = avstangd).
   */
  status?: "aktiv" | "pausad" | "avstangd" | null;
  /**
   * `workspaces.products` för arbetsytan som pekar på tenanten (ss_tenant_id).
   * Null = ingen kopplad arbetsyta, eller att backenden inte fick läsa den —
   * då härleds paketet ur aktivitet som förut. Se list_tenants_with_stats.
   */
  products?: string[] | null;
  tickets: number;
  /** Ärenden med status 'escalated' — samma villkor som veckoanalysen. */
  escalated?: number;
  /** KUNDVOLYM. Räknar inte rader med `is_test` — se list_tenants_with_stats. */
  runs: number;
  /** Våra egna provkörningar. Redovisas separat, göms inte. */
  test_runs?: number;
  tokens_in: number;
  tokens_out: number;
  errors: number;
  last_activity: string | null;
  /** Registrets datum om ett finns, annars tenantens skapelsedatum (053). */
  kund_sedan?: string | null;
  /** Null = inget avtal registrerat. Ett datum = avtal finns, signerat då. */
  avtal_signerat?: string | null;
  /**
   * Sista dagen i den fria provperioden (workspaces.trial_slut, migration
   * 074). Null = ingen kopplad arbetsyta. Ett signerat avtal gör datumet
   * ointressant — kunden betalar redan.
   */
  trial_slut?: string | null;
  /**
   * Testläget (steg 7, docs/crm/TESTLAGE.md § 1.6 och 2.3): sant för en testkund som
   * varken startat provperioden eller undantagits. Saknas i äldre backendsvar; då
   * avgör sluggens prefix `testkund-` (lib/admin/statistik.ts: `arTestyta`).
   */
  testlage?: boolean;
  /**
   * Autopilotens läge (tillägg E, snajp-support/app/leads/autopilot.py:adminlage): `pa` kunden
   * får körningar, `avstangd` på hos kunden men miljöns `LEADS_AUTOPILOT` är av, `testlage`
   * startar inget, `av`, och `okant` när backenden inte kunde läsa kundens inställningar.
   * Saknas i äldre backendsvar.
   */
  autopilot?: Autopilotrad | null;
  /** Namnet på arbetsytan som är kopplad till kunden (app/tenants/arbetsytekoppling.py). */
  arbetsyta?: string | null;
  /**
   * En föräldralös kopia (Anton 2026-12-04): kunden saknar arbetsyta, men arbetsytan den
   * skapades åt är kopplad till en annan kund. Där ändras paketet och tilläggen.
   */
  arbetsytans_kund?: { id: string; namn: string; arbetsyta: string } | null;
};

export type RunRow = {
  id: string;
  tenant_slug?: string | null;
  /** Skickas av backenden (join mot ss_tenants). Kundnamnet, inte sluggen, är vad admin läser. */
  tenant_name?: string | null;
  agent_type: string;
  pack_version: string;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number | null;
  created_at: string;
  step_log?: StepLogEntry[] | string | null;
  input?: string | null;
  output?: string | null;
  prospect_id?: string | null;
  /** Systemlagrens text per hash (prompt_lager), bara på GET /runs/{id}. */
  lagertexter?: Record<string, string>;
  /**
   * Sant när innehållet (input, output, step_log) är bortlyft: flaggan
   * SUPPORTATKOMST_KRAVS är på och kunden har inte tillåtit supportåtkomst (P10).
   */
  innehall_dolt?: boolean;
  /**
   * Bara i sammandraget (`?sammandrag=true`), som saknar step_log: om
   * körningen var Kvittohanterarens chatt. Räknas i databasen.
   */
  bokforingschatt?: boolean;
};

export type StepLogEntry = {
  skill: string;
  attempts: number;
  escalated: boolean;
  escalation_reason: string | null;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  reasoning_tokens: number;
  thinking_mode: string;
  overlay: string | null;
  sources_used: string[];
  context_refs: string[];
  system_prompt?: string | null;
  user_message?: string | null;
  raw_output?: string | null;
  reasoning_content?: string | null;
  /** 2 = lagren per hash (Fas 7). Saknas eller 1 = de gamla kapade fälten. */
  spar?: number;
  lager?: LagerPost[];
  skilldelar?: SkillDel[];
  temperature?: number | null;
  model?: string;
  roll?: string;
  /** Kodgrind eller anrop utanför stegmotorn: nyckeln "step" i stället för "skill". */
  step?: string;
  [nyckel: string]: unknown;
};

/** Ett lager i prompten (step_runner.Segment.som_post). */
export type LagerPost = {
  etikett: string;
  kalla: string;
  position: "system" | "user";
  tecken: number;
  hash: string;
  vem?: string;
  redigera?: string | null;
  /** Användarlagrens text följer med; systemlagrens slås upp i `texter`. */
  text?: string;
};

/** En fil eller sektion skill-lagret läste (PlaybookStep.lasta_delar). */
export type SkillDel = {
  skill: string;
  del?: string;
  fil?: string;
  tecken?: number;
  sha256?: string;
  manifest?: string;
  orord?: boolean;
  fel?: string;
};

export type InsynSteg = {
  typ: "steg";
  id: string;
  bana: string;
  agent_type: string;
  playbook: string;
  skill: string;
  laddning: "hel" | "skopa";
  skopa: string[];
  motivering: string | null;
  extra_skills: { skill: string; skopa: string[] }[];
  radandringar: { gammal: string; ny: string; skal: string }[];
  overlays: string[];
  kraver: string[];
  villkor: string | null;
  villkor_text: { sv: string; en: string } | null;
  modell: string;
  modell_falt: string | null;
  temperatur: number;
  thinking: string;
  lager: LagerPost[];
  skilldelar: SkillDel[];
  anvandare: { run_id: string; created_at: string; kapat: boolean; lager: LagerPost[] } | null;
};

export type InsynGrind = { typ: "grind"; id: string; grind: string; kod: string };

export type InsynBana = { id: string; villkor?: string; noder: (InsynSteg | InsynGrind)[] };

export type MatrisRad = {
  id: string;
  position: "system" | "user";
  kalla: string;
  vem: string;
  tecken: number;
  celler: Record<string, { position: "system" | "user"; tecken: number; hash: string }>;
  dott: boolean;
  okant: boolean;
  saknas_i: string[];
};

export type Insyn = {
  agent: "leads" | "support";
  kedja: string;
  kanal: string | null;
  banor: InsynBana[];
  texter: Record<string, string>;
  matris: { kolumner: { id: string; skill: string; bana: string }[]; rader: MatrisRad[] };
};

export const getInsyn = (tenantId: string, agent: "leads" | "support") =>
  adminFetch<Insyn | null>(
    `/tenants/${encodeURIComponent(tenantId)}/insyn?agent=${agent}`,
    null
  );

export type EventRow = {
  id: string;
  tenant_slug?: string | null;
  level: "error" | "warning" | "info";
  source: string;
  message: string;
  detail: Record<string, unknown>;
  run_id: string | null;
  created_at: string;
};

export const listTenants = () => adminFetch<TenantRow[]>("/tenants", []);
export const listRuns = (query = "") => adminFetch<RunRow[]>(`/runs${query}`, []);
export const listEvents = (query = "") => adminFetch<EventRow[]>(`/events${query}`, []);

/**
 * `step_log` är jsonb i databasen och kom en tid tillbaka som en STRÄNG:
 * asyncpg avkodar inte jsonb utan typkodare, och backenden avkodade inte
 * kolumnen (`postgres.py::_avkoda_jsonb` gör det nu). Spårvyn föll då på
 * `steps.map is not a function` — en vit sida, inte ett felmeddelande.
 *
 * Normaliseringen står kvar även efter backend-fixen, och det är inte bälte
 * och hängslen: web och api är SKILDA tjänster på Railway och deployar var för
 * sig. Ett web som är nyare än sitt api är ett normaltillstånd i minuterna
 * efter en push, och en adminvy som kraschar under dem är värre än en som
 * visar stegen.
 */
export type AdminRun = Omit<RunRow, "step_log"> & { step_log: StepLogEntry[] };

function normaliseraSteg(run: RunRow | null): AdminRun | null {
  if (!run) {
    return null;
  }
  const rå: unknown =
    typeof run.step_log === "string" ? tolkaJson(run.step_log) : run.step_log;
  return { ...run, step_log: Array.isArray(rå) ? (rå as StepLogEntry[]) : [] };
}

function tolkaJson(värde: string): unknown {
  try {
    return JSON.parse(värde);
  } catch {
    return null;
  }
}

export async function getRun(runId: string): Promise<AdminRun | null | AdminUnavailableError> {
  const result = await adminFetch<RunRow | null>(`/runs/${encodeURIComponent(runId)}`, null);
  return result instanceof AdminUnavailableError ? result : normaliseraSteg(result);
}

/** Så att sidorna slipper upprepa instanceof-kontrollen. */
export function unwrap<T>(value: T | AdminUnavailableError): { data: T | null; error: string | null } {
  if (value instanceof AdminUnavailableError) {
    return { data: null, error: value.message };
  }
  return { data: value, error: null };
}

// headers() importeras för att tvinga dynamisk rendering även om en sida
// råkar sakna force-dynamic — adminsiffror får aldrig cachas och visas för
// nästa besökare.
export async function noStore(): Promise<void> {
  await headers();
}
