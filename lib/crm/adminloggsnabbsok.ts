/**
 * Snabbsöket under Logg › Testkörningar (AD-092, FLIKJAMFORELSE-2026-12-03 punkt 3): dagens
 * "Sök bolag" (`components/leads/LeadsSnabbsok.tsx` med `isTest`) utan gränssnitt, så att
 * `node --test` kan pröva det. Kör: node --test "lib/**\/*.test.ts"
 *
 * Beteendet är dagens, rad för rad: `POST /api/snajp-support/leads/runs/batch` med
 * `scope: "sok"`, `limit: 12`, `is_test` och raden som `overrides.must_have`, sedan
 * `GET /api/snajp-support/leads/jobb/{id}` tills jobbet är klart (800 ms de fem första
 * gångerna, sedan 2 s, högst 150 gånger: ungefär fem minuter, så att formuläret aldrig ger
 * upp före backendens tak). Raden kapas vid 200 tecken, backendens `normalize_icp`.
 *
 * Svaret (`api/leads.py:_run_batch`, grenen `sok`) bär bara bolagsnivå och kontaktväg:
 * namn, webbplats, ort, kontaktperson, roll, mejl, kontaktnivå och kontaktformulär. Ingenting
 * ur webbplatsbedömningen (webbrevision, webbnivå, brister, län) finns i det, och inget här
 * läser eller visar det.
 *
 * Nytt mot dagens: proxyns och testlägets koder får sin text på båda språken
 * (lib/crm/felkoder.ts), och jobbet sparas så att utfallet står kvar efter en omladdning
 * medan backenden har det (jobben lever en timme, `app/jobs/store.py:JOB_TTL_SECONDS`).
 */
import type { Localized } from "../i18n.tsx";
import { PROXYKODER, testlagetext } from "./felkoder.ts";

/** Träffarna en sökning ber om (dagens `limit: 12`). */
export const SNABBSOK_ANTAL = 12;
/** Radens tak, backendens `normalize_icp` (MAX_CHARS_PER_ITEM=200): längre text kapas annars tyst på servern. */
export const SNABBSOK_MAXTECKEN = 200;
/** Hämtningar innan formuläret ger upp: ~5 min, längre än backendens sökning (~3,3 min). */
export const SNABBSOK_FORSOK = 150;
/** Så länge backenden har jobbet kvar (JOB_TTL_SECONDS). Ett äldre sparat jobb läses inte. */
export const SNABBSOK_LIVSLANGD_MS = 3_600_000;

/** Väntan före hämtning nummer `forsok` (från 0), som dagens. */
export const vantetid = (forsok: number) => (forsok < 5 ? 800 : 2000);

/** En träff i svaret, i backendens form. */
export type SnabbLead = {
  prospect_id: string;
  company_name: string | null;
  website: string | null;
  ort: string | null;
  contact_name: string | null;
  contact_role: string | null;
  contact_email: string | null;
  contact_level: string | null;
  contact_form_url: string | null;
};

export type SokResultat = {
  fase?: string;
  prospects?: SnabbLead[];
  count?: number;
  utan_kontakt?: number;
};

/** Startens kropp. Fältet kapas och trimmas här, så att servern får exakt raden användaren ser. */
export function startkropp(fraga: string, isTest: boolean) {
  return {
    scope: "sok",
    limit: SNABBSOK_ANTAL,
    is_test: isTest,
    overrides: { must_have: [fraga.slice(0, SNABBSOK_MAXTECKEN).trim()] }
  };
}

/** Kontaktnivåerna (discovery.contact_level) i användarens ord. Okända visas som de står. */
export const KONTAKTETIKETT: Record<string, Localized> = {
  named_role_match: { sv: "Namngiven beslutsfattare", en: "Named decision-maker" },
  named_other: { sv: "Namngiven kontakt", en: "Named contact" },
  role_address: { sv: "Rolladress", en: "Role address" },
  contact_form: { sv: "Kontaktformulär", en: "Contact form" }
};

export function kontaktetikett(niva: string | null | undefined): Localized | null {
  if (!niva) return null;
  return KONTAKTETIKETT[niva] ?? { sv: niva, en: niva };
}

type Felkropp = { detail?: unknown; error?: unknown; kod?: unknown; jobs?: { job_id?: unknown }[] };

/**
 * Startens svar: jobbets id, eller felet. Ordningen är dagens (FastAPI:s `detail` som text,
 * sedan proxyns `error`, sist statusen), med testlägets och proxyns koder först, eftersom de
 * har en text på båda språken.
 */
export function tolkaStart(status: number, ok: boolean, kropp: unknown): { jobbId: string } | { fel: Localized } {
  const k = (kropp && typeof kropp === "object" ? kropp : {}) as Felkropp;
  const id = Array.isArray(k.jobs) ? k.jobs[0]?.job_id : undefined;
  if (ok && typeof id === "string" && id) return { jobbId: id };
  const testlage = testlagetext(k.detail);
  if (testlage) return { fel: testlage };
  if (typeof k.kod === "string" && PROXYKODER[k.kod]) return { fel: PROXYKODER[k.kod] };
  const objekt = k.detail && typeof k.detail === "object" && !Array.isArray(k.detail) ? (k.detail as { message?: unknown; meddelande?: unknown }) : null;
  if (typeof objekt?.meddelande === "string" && typeof objekt.message === "string") return { fel: { sv: objekt.meddelande, en: objekt.message } };
  const detalj = typeof k.detail === "string" ? k.detail : typeof objekt?.message === "string" ? objekt.message : typeof k.error === "string" ? k.error : null;
  if (detalj) return { fel: { sv: detalj, en: detalj } };
  return { fel: { sv: `Kunde inte starta sökningen (${status}).`, en: `Could not start the search (${status}).` } };
}

export type Jobblage = { lage: "pagar" } | { lage: "klar"; resultat: SokResultat } | { lage: "fel"; fel: Localized } | { lage: "borta" };

/**
 * En hämtning av jobbet. `borta` är 404: jobbet har städats bort (efter en timme) eller
 * hör till en annan arbetsyta. Dagens formulär hämtade då vidare tills det gav upp.
 */
export function tolkaJobb(status: number, kropp: unknown): Jobblage {
  if (status === 404) return { lage: "borta" };
  const j = (kropp && typeof kropp === "object" ? kropp : {}) as { status?: unknown; result?: unknown; error?: unknown };
  if (j.status === "completed" && j.result && typeof j.result === "object") return { lage: "klar", resultat: j.result as SokResultat };
  if (j.status === "failed") {
    return typeof j.error === "string" && j.error ? { lage: "fel", fel: { sv: j.error, en: j.error } } : { lage: "fel", fel: { sv: "Sökningen misslyckades.", en: "The search failed." } };
  }
  return { lage: "pagar" };
}

export const FOR_LANG: Localized = { sv: "Sökningen tog för lång tid. Försök igen om en stund.", en: "The search took too long. Try again in a while." };
export const BORTA: Localized = {
  sv: "Sökningen finns inte längre hos servern. Ett utfall sparas en timme. Sök igen.",
  en: "The search is no longer on the server. A result is kept for an hour. Search again."
};

/** Fotnoten om träffarna utan kontaktväg, med ental och flertal på båda språken. */
export function utanKontaktText(antal: number): Localized {
  return antal === 1
    ? { sv: "1 träff utan kontaktväg listas inte här, men finns i bolagsregistret för komplettering.", en: "1 hit without a contact route is not listed here, but can be completed in the company register." }
    : { sv: `${antal} träffar utan kontaktväg listas inte här, men finns i bolagsregistret för komplettering.`, en: `${antal} hits without a contact route are not listed here, but can be completed in the company register.` };
}

/** Antalet träffar i kortets fot. */
export function traffText(antal: number): Localized {
  return antal === 1 ? { sv: "1 bolag med kontaktväg.", en: "1 company with a contact route." } : { sv: `${antal} bolag med kontaktväg.`, en: `${antal} companies with a contact route.` };
}

/** Det som sparas i webbläsaren, så att utfallet står kvar efter en omladdning. */
export type SparadSokning = { jobbId: string; fraga: string; yta: string; startad: number };

/**
 * Den sparade sökningen, om den hör till arbetsytan admin står i och backenden fortfarande
 * har jobbet. Allt annat ger null (och läses aldrig mot fel arbetsyta).
 */
export function lasSparad(radata: string | null, yta: string, nu: number): SparadSokning | null {
  if (!radata) return null;
  try {
    const v = JSON.parse(radata) as Partial<SparadSokning>;
    if (typeof v.jobbId !== "string" || !v.jobbId || typeof v.fraga !== "string" || v.yta !== yta || typeof v.startad !== "number") return null;
    if (nu - v.startad > SNABBSOK_LIVSLANGD_MS || v.startad > nu + 60_000) return null;
    return { jobbId: v.jobbId, fraga: v.fraga, yta: v.yta, startad: v.startad };
  } catch {
    return null;
  }
}
