/**
 * Granskarsessionen i webben (den autonoma supportagenten, uppgift 2.1).
 *
 * Granskaren öppnar kundens sida i en egen webbläsare, utan inloggning, med en biljett
 * som backenden utfärdat för ETT ärende och den arbetsyta ärendet gäller. Biljetten
 * löses in en gång (`app/api/granskare/session/route.ts`) mot en sessionsnyckel, som
 * webben lägger i en httpOnly-kaka och sedan skickar till backenden i stället för
 * kundens nyckel. Kunden avgörs av backenden ur sessionen, aldrig av något klienten
 * skickar (`lib/vy.ts:granskarLage`, `lib/snajp/tenant.ts`).
 *
 * Tre lås, och vart och ett håller utan de andra (INV-GRANSK-001 till 003):
 *
 *  1. Webbens proxy (`app/api/snajp-support/_auth.ts`) nekar varje skrivning med en
 *     granskarsession, före allt annat (`granskarNekar`).
 *  2. Backenden (`snajp-support/app/api/deps.py`) nekar varje skrivning med
 *     sessionsnyckeln, vilken väg den än kommer från.
 *  3. Sessionen är aldrig en inloggning: adminsidornas grind frågar sessionen och
 *     plattformsadmin (`app/(app)/admin/layout.tsx`), och granskargrenen i
 *     `requireSnajpTenant` tas bara när ingen inloggning finns.
 *
 * Modulen är ren (inga Next-anrop), så att `lib/snajp/granskare.test.ts` prövar den
 * med `node --test`.
 */
import type { Omfang } from "./omfangsrubriker.ts";

/** Kakan med sessionsnyckeln. httpOnly: ingen klientkod läser den. */
export const GRANSKARE_COOKIE = "snajp.granskare";

/** Samma prefix och form som backenden (`app/granskare/session.py`). */
export const BILJETT_PREFIX = "snajp_gbilj_";
export const SESSION_PREFIX = "snajp_gsess_";
const BILJETT_FORM = /^snajp_gbilj_[A-Za-z0-9_-]{43}$/;
const SESSION_FORM = /^snajp_gsess_[A-Za-z0-9_-]{43}$/;

/** Längsta tid en session kan gälla, i sekunder: biljettens tio minuter. */
export const LANGSTA_SESSION_S = 600;

/** Brytaren GRANSKARE_PA: bara `1` och `true` är på, som i backenden. */
export function granskarePa(env: Record<string, string | undefined> = process.env): boolean {
  const v = (env.GRANSKARE_PA ?? "").trim().toLowerCase();
  return v === "1" || v === "true";
}

export function arBiljett(varde: unknown): varde is string {
  return typeof varde === "string" && BILJETT_FORM.test(varde);
}

export function arSessionsnyckel(varde: unknown): varde is string {
  return typeof varde === "string" && SESSION_FORM.test(varde);
}

/**
 * Biljetten ur huvudet `Authorization: Bearer <biljett>`. Aldrig ur adressen: en adress
 * hamnar i åtkomstloggar, webbläsarens historik och Referer.
 */
export function biljettUrHuvud(huvud: string | null | undefined): string | null {
  const traff = /^Bearer\s+(\S+)$/.exec((huvud ?? "").trim());
  return traff && arBiljett(traff[1]) ? traff[1] : null;
}

/** Vad sessionen gäller, som backenden svarar (`GET /api/granskare/session`). */
export type Granskarlage = {
  biljettId: string;
  arendeId: string;
  workspaceId: string;
  slug: string;
  giltigTill: string;
  /**
   * Rapportörens roll och insyn (resten av K2), ur samma svar (`granskarensRapportorUr` i
   * lib/snajp/granskarvy.ts). Sätts av sessionens uppslag i lib/vy.ts, aldrig av
   * `granskarlageUr`: inlösningens svar bär den inte.
   */
  omfang?: Omfang;
};

const UUID_FORM = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const SLUG_FORM = /^[a-z0-9][a-z0-9-]{0,62}$/;

/**
 * Backendens svar som ett läge, eller null när något fält saknas, har fel form eller
 * tiden redan gått ut. Strikt med flit: ett läge som inte går att läsa är ingen session.
 */
export function granskarlageUr(svar: unknown, nu: number = Date.now()): Granskarlage | null {
  if (!svar || typeof svar !== "object") return null;
  const s = svar as Record<string, unknown>;
  const { biljett_id, arende_id, kund_workspace_id, kund_tenant_slug, giltig_till } = s;
  if (typeof biljett_id !== "string" || !UUID_FORM.test(biljett_id)) return null;
  if (typeof arende_id !== "string" || !UUID_FORM.test(arende_id)) return null;
  if (typeof kund_workspace_id !== "string" || !UUID_FORM.test(kund_workspace_id)) return null;
  if (typeof kund_tenant_slug !== "string" || !SLUG_FORM.test(kund_tenant_slug)) return null;
  if (typeof giltig_till !== "string") return null;
  const till = Date.parse(giltig_till);
  if (!Number.isFinite(till) || till <= nu) return null;
  return {
    biljettId: biljett_id,
    arendeId: arende_id,
    workspaceId: kund_workspace_id,
    slug: kund_tenant_slug,
    giltigTill: new Date(till).toISOString()
  };
}

/** Sekunder kvar av sessionen, för kakans maxAge: aldrig mer än tio minuter. */
export function sekunderKvar(giltigTill: string, nu: number = Date.now()): number {
  const till = Date.parse(giltigTill);
  if (!Number.isFinite(till)) return 0;
  return Math.max(0, Math.min(LANGSTA_SESSION_S, Math.floor((till - nu) / 1000)));
}

const LASMETODER = new Set(["GET", "HEAD", "OPTIONS"]);

/** Adminvägarna, i webben och i backenden. Granskaren når dem aldrig. */
const ADMINVAG = /^\/(?:api\/)?admin(?:\/|$|\?)/;

export type GranskarNej = {
  status: 403 | 404;
  kropp: { detail: { code: string; message: string; meddelande: string } };
};

/**
 * Får granskarsessionen göra anropet? null när det är en läsning utanför adminvägarna,
 * annars svaret som ska ges i stället. Skrivningar nekas med 403 `granskare_las`, som i
 * backenden; adminvägar svarar 404, som adminproxyn gör för den som inte är admin.
 */
export function granskarNekar(metod: string, vag: string): GranskarNej | null {
  if (ADMINVAG.test(vag)) {
    return {
      status: 404,
      kropp: { detail: { code: "finns_inte", message: "Not found.", meddelande: "Finns inte." } }
    };
  }
  if (!LASMETODER.has(String(metod || "GET").toUpperCase())) {
    return {
      status: 403,
      kropp: {
        detail: {
          code: "granskare_las",
          message: "The reviewer session can only read.",
          meddelande: "Granskarens session får bara läsa."
        }
      }
    };
  }
  return null;
}

/** Svaret för varje biljett som inte gäller, oavsett varför. Upprepar aldrig biljetten. */
export const BILJETTEN_GALLER_INTE = {
  error: "Biljetten gäller inte.",
  message: "The ticket is not valid.",
  kod: "biljetten_galler_inte"
} as const;
