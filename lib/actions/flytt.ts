"use server";

import { proxyWithApiKey } from "@/app/api/snajp-support/_lib";
import { getPlatformAdmin } from "@/lib/auth/admin";
import { readJsonBody } from "@/lib/http/json";
import { aktivMiljo } from "@/lib/miljo";
import { getWorkspaceContext } from "@/lib/workspace";
import { adminfelText } from "@/lib/crm/adminfel";

/**
 * Flytta till main — serveractions för panelen i Byt kund (plan del E).
 *
 * Webbläsaren ser aldrig masternyckeln och når aldrig main: panelen anropar
 * de här actions, som anropar DEN HÄR miljöns api (`/api/admin/flytt/*`) med
 * masternyckeln, och det är api:t som signerar och skickar paketet till main
 * (FLYTT_MAL_URL + FLYTT_NYCKEL). Panelen finns bara i development: i main
 * returnerar `hamtaFlyttbart` null och inget renderas.
 */

export type FlyttKandidater = {
  tenant_id: string;
  mejl: { id: string; subject: string; from_email: string; status: string; klass: string | null; received_at: string | null; is_test: boolean }[];
  korningar: { job_id: string; status: string; scope: string; created_at: string | null; is_test: boolean; mal: number | null; levererade: number | null }[];
  /** Leadslistor (2026-10-18). Importeras skarpa i main, se admin_flytt.py. */
  listor?: { id: string; titel: string | null; status: string | null; kalla: string | null; is_test: boolean | null; rader: number | null; created_at: string | null }[];
  flyttade: { typ: string; ref_id: string; resultat: string; flyttad_at: string | null }[];
};

export type FlyttStatus = {
  /**
   * Spegelmarkören (mirror_meta). Synkfälten finns när synken
   * (scripts/railway_synk.py) har skapat kolumnerna; en äldre spegel saknar dem.
   * senaste_utfall: "ok", "hoppade:<n>", "avbruten: <skäl>" eller "fel: <typ>".
   */
  spegel: {
    environment: string;
    seeded_at: string | null;
    lage?: string | null;
    synkad_at?: string | null;
    senaste_forsok_at?: string | null;
    senaste_utfall?: string | null;
    senaste_antal?: Record<string, Record<string, number>> | null;
  } | null;
  /** Minuter sedan senaste lyckade synk; null = okänt (runbookens steg 11). */
  synk_alder_min?: number | null;
  /** Senaste lyckade synk äldre än 60 minuter, samma gräns som api:ts larm. */
  synk_forsenad?: boolean;
  mal_konfigurerat: boolean;
  nyckel_konfigurerad: boolean;
};

async function masterFetch<T>(path: string, init: RequestInit): Promise<{ data?: T; error?: string }> {
  if (!(await getPlatformAdmin())) return { error: "Kräver plattformsadmin." };
  const masterKey = process.env.SNAJP_MASTER_API_KEY;
  if (!masterKey) return { error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön." };
  const response = await proxyWithApiKey(`/api/admin/flytt${path}`, init, masterKey);
  const body = await readJsonBody<Record<string, unknown>>(response).catch(() => null);
  if (!response.ok) {
    // Ett felbesked med kod (en skyddad lista flyttas inte, granskningen 2026-12-06) bär
    // `detail` som ett objekt: texten tas ur det i stället för att objektet skickas vidare.
    return { error: adminfelText(body, response.status).sv };
  }
  return { data: (body ?? {}) as T };
}

/** null = inte en spegel (main): panelen renderas inte. */
export async function hamtaFlyttbart(slug: string): Promise<{ status: FlyttStatus; kandidater: FlyttKandidater } | { error: string } | null> {
  if (aktivMiljo() !== "development") return null;
  const status = await masterFetch<FlyttStatus>("/status", { method: "GET" });
  if (status.error || !status.data) return { error: status.error ?? "Statusen gick inte att läsa." };
  if (!status.data.spegel) return null;
  const kandidater = await masterFetch<FlyttKandidater>(`/kandidater?slug=${encodeURIComponent(slug)}`, { method: "GET" });
  if (kandidater.error || !kandidater.data) return { error: kandidater.error ?? "Kandidaterna gick inte att läsa." };
  return { status: status.data, kandidater: kandidater.data };
}

export async function flyttaTillMain(
  slug: string,
  typ: "mejl" | "korning" | "prospekt" | "lista",
  ids: string[]
): Promise<{ rader?: { ref_id: string; resultat: string; fel?: string }[]; error?: string }> {
  if (aktivMiljo() !== "development") return { error: "Flytt till main går bara från development." };
  const { data, error } = await masterFetch<{ rader: { ref_id: string; resultat: string; fel?: string }[] }>("/skicka", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug, typ, ids })
  });
  return error ? { error } : { rader: data?.rader ?? [] };
}

/**
 * Markerade leads ur leadsvyn (Sebbe 2026-10-06). Sluggen härleds ur den
 * INLOGGADES arbetsyta på servern — klienten väljer aldrig vems leads som
 * flyttas. Bara plattformsadmin (masterFetch), bara från development.
 */
export async function flyttaProspektTillMain(
  ids: string[]
): Promise<{
  rader?: { ref_id: string; resultat: string; fel?: string }[];
  error?: string;
  /** Det här lagrets egna fel, översatta i vyn (LeadsTabell). */
  felkod?: "miljo" | "arbetsyta" | "antal";
}> {
  if (aktivMiljo() !== "development") return { error: "Flytt till main går bara från development.", felkod: "miljo" };
  const context = await getWorkspaceContext();
  const slug = context?.workspace?.slug;
  if (!slug) return { error: "Arbetsytan gick inte att läsa.", felkod: "arbetsyta" };
  if (!Array.isArray(ids) || ids.length === 0 || ids.length > 50) {
    return { error: "Markera 1–50 leads.", felkod: "antal" };
  }
  return flyttaTillMain(String(slug), "prospekt", ids.map(String));
}
