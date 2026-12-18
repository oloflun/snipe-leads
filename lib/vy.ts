import "server-only";

import { createHash } from "node:crypto";
import { cookies, headers } from "next/headers";
import { getPlatformAdmin } from "@/lib/auth/admin";
import {
  GRANSKARE_COOKIE,
  arSessionsnyckel,
  granskarePa,
  granskarlageUr,
  type Granskarlage
} from "@/lib/snajp/granskare";
import { arServeratgard, granskarensArbetsytaUr, granskarensRapportorUr, type GranskarArbetsyta } from "@/lib/snajp/granskarvy";
import type { Omfang } from "@/lib/snajp/omfangsrubriker";

/**
 * Vilken av plattformsadminens två ytor som är aktiv.
 *
 * `admin` är Snajps egna körningar och supportärenden — den skarpa sidan.
 * `demo` renderar produkten exakt som en kundinloggning mot demokontot, utan
 * en enda adminkontroll, för att kunna visa den för någon.
 *
 * ## Varför en cookie och inte en URL
 *
 * Ytan ska följa med genom VARJE undersida, inklusive de som renderas på
 * servern (`/settings/*`). En query-parameter måste bäras vidare av varje länk
 * i appen, och den länk som glöms bort tar användaren tillbaka till fel yta
 * mitt i ett flöde — precis den klassen av fel som `useArbetsvag()` finns för
 * att laga en gång till.
 *
 * ## Varför cookien inte är ett tenant-byte
 *
 * `requireSnajpTenant()` härleder kunden ur SESSIONEN, aldrig ur något
 * klienten skickar — en cookie ÄR något klienten skickar. Därför är
 * `getPlatformAdmin()` inte en detalj här utan hela villkoret: för alla andra
 * betyder cookien ingenting alls, och en manipulerad rad ger sin egen
 * arbetsyta, inte demokontots. Uppslaget failar dessutom stängt (se
 * lib/auth/admin.ts), så ett databasavbrott ger `admin`, inte `demo`.
 *
 * `httpOnly` för att ingen klientkod behöver läsa den: läget kommer till
 * webbläsaren som ett fält i DashboardState, från servern som redan avgjort.
 */

export const VY_COOKIE = "snajp.vy";

export type Vy = "admin" | "demo" | "kund";

/** Demokontot. Fortfarande hårdkodat — `demo` är en visning, inte ett kundbesök. */
export const DEMO_TENANT_SLUG = "nordlys-handel";
export const DEMO_ARBETSYTA = "Nordlys Handel";

/**
 * Läget, och vilken kund det gäller.
 *
 * `kund` är läsläge hos en NAMNGIVEN kund och tillkom efter `demo`. De är inte
 * samma sak och slås därför inte ihop: demovyn visar produkten för någon och
 * kör mot ett konto som inte tillhör en riktig kund, medan `kund` öppnar
 * riktiga ärenden och riktiga mejladresser. Det andra kräver en gul banner och
 * en logg; det första gör det inte.
 */
export type Lage =
  | { vy: "admin"; slug: null }
  | { vy: "demo"; slug: typeof DEMO_TENANT_SLUG }
  | { vy: "kund"; slug: string };

/** Cookievärdet för ett kundbesök. Prefixet gör läget läsbart i en logg. */
const KUND_PREFIX = "kund:";

/**
 * Sluggens tillåtna form. Samma teckenmängd som `workspaces.slug` använder.
 *
 * Kontrollen sker FÖRE databasfrågan, inte i stället för den: cookien är
 * klientdata, och `tenant_api_key_for_admin()` i migration 042 är den grind
 * som faktiskt avgör. Det här är bara att inte skicka skräp vidare.
 */
const SLUG_MONSTER = /^[a-z0-9][a-z0-9-]{0,62}$/;

export function kundVyVarde(slug: string): string {
  return `${KUND_PREFIX}${slug}`;
}

export async function aktivVy(): Promise<Lage> {
  const rad = (await cookies()).get(VY_COOKIE)?.value ?? "";

  if (rad !== "demo" && !rad.startsWith(KUND_PREFIX)) {
    return { vy: "admin", slug: null };
  }

  // Ett enda uppslag för båda lägena, och det avgör allt: för den som inte är
  // plattformsadmin betyder cookien ingenting alls. `getPlatformAdmin()` failar
  // stängt (se lib/auth/admin.ts), så ett databasavbrott ger `admin`.
  if (!(await getPlatformAdmin())) {
    return { vy: "admin", slug: null };
  }

  if (rad === "demo") {
    return { vy: "demo", slug: DEMO_TENANT_SLUG };
  }

  const slug = rad.slice(KUND_PREFIX.length);
  if (!SLUG_MONSTER.test(slug)) {
    return { vy: "admin", slug: null };
  }

  return { vy: "kund", slug };
}

/**
 * Granskarens läge (den autonoma supportagenten, uppgift 2.1): sessionen i kakan
 * `snajp.granskare`, och vad backenden säger att den gäller.
 *
 * Inte ett fjärde värde i `Vy`, med flit: vyerna ovan är plattformsadminens, och de
 * kräver en inloggning och `platform_admins`. Granskaren har ingen inloggning och blir
 * aldrig admin. `requireSnajpTenant` frågar det här bara när ingen inloggning finns.
 *
 * Kakan är klientdata. Därför avgör backenden allt: sessionsnyckeln slås upp där
 * (`GET /api/granskare/session`, nyckeln som `X-API-Key`), och kunden, ärendet och
 * tiden kommer ur svaret. Brytaren av, en nyckel med fel form, ett nekat svar eller ett
 * nätfel ger null, aldrig ett gissat läge. Nyckeln skrivs aldrig i en logg och aldrig i
 * en adress.
 *
 * Läget finns aldrig för en inloggad användare och aldrig under en serveråtgärd (K2,
 * `inteGranskaren`): en åtgärd ser då en besökare utan inloggning och nekas.
 */
export async function granskarLage(): Promise<Granskarlage | null> {
  if (!granskarePa()) return null;
  const nyckel = (await cookies()).get(GRANSKARE_COOKIE)?.value ?? "";
  if (!arSessionsnyckel(nyckel)) return null;
  if (await inteGranskaren()) return null;
  return medGranskarcache(nyckel, () => slaUppGranskarsession(nyckel));
}

/**
 * Granskarens arbetsyta för layouten (K2, `app/(app)/layout.tsx` genom
 * `resolveDashboardState`): sessionen och kundens namn, produkter och tillägg, frågade
 * hos backenden vid VARJE sida och aldrig ur minnet, så att en session som stängts med
 * ärendet eller kunden slutar rita kundens sidor direkt. Null med brytaren av, utan en
 * kaka i sessionens form, med en inloggning, under en serveråtgärd och för varje svar som
 * inte går att läsa.
 */
export async function granskarensArbetsyta(): Promise<{ lage: Granskarlage; arbetsyta: GranskarArbetsyta; rapportor: Omfang } | null> {
  if (!granskarePa()) return null;
  const nyckel = (await cookies()).get(GRANSKARE_COOKIE)?.value ?? "";
  if (!arSessionsnyckel(nyckel)) return null;
  if (await inteGranskaren()) return null;
  const svar = await hamtaGranskarsessionen(nyckel);
  const lage = granskarlageUr(svar);
  const arbetsyta = granskarensArbetsytaUr(svar);
  // Rapportörens roll och insyn (resten av K2), som backenden läst ur ärendet och registret.
  const rapportor = granskarensRapportorUr(svar);
  return lage && arbetsyta && rapportor ? { lage, arbetsyta, rapportor } : null;
}

/** Sessionsnyckeln ur kakan, för proxyn. Samma prövning som `granskarLage`. */
export async function granskarNyckel(): Promise<string | null> {
  if (!granskarePa()) return null;
  const nyckel = (await cookies()).get(GRANSKARE_COOKIE)?.value ?? "";
  return arSessionsnyckel(nyckel) ? nyckel : null;
}

/**
 * Sant när granskarens läge inte får finnas, vad kakan än säger: en inloggad användare
 * (plattformsadmin inräknad) kan aldrig få läget, och en serveråtgärd ser aldrig
 * granskaren (K2). Ett fel från inloggningens uppslag är ingen utloggning: det ger aldrig
 * granskarens läge. Sessionen laddas här och inte överst, av samma skäl som backendBas.
 */
async function inteGranskaren(): Promise<boolean> {
  if (arServeratgard(await headers())) return true;
  try {
    const { auth } = await import("@/lib/auth");
    const session = await auth();
    return Boolean(session?.user?.id);
  } catch {
    return true;
  }
}

/** Sessionen med rapportörens omfång, eller null när någon del saknas: utan omfång ingen session. */
async function slaUppGranskarsession(nyckel: string): Promise<Granskarlage | null> {
  const svar = await hamtaGranskarsessionen(nyckel);
  const lage = granskarlageUr(svar);
  const omfang = granskarensRapportorUr(svar);
  return lage && omfang ? { ...lage, omfang } : null;
}

/** Backendens svar för sessionsnyckeln, eller null. Nyckeln går i ett huvud, aldrig i adressen. */
async function hamtaGranskarsessionen(nyckel: string): Promise<unknown> {
  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), 5000);
  try {
    // Laddas här och inte överst: proxyns modul drar in next/server, och vy.ts laddas
    // utan Next i lib/supportatkomst-webb.test.ts. Med brytaren av nås raden aldrig.
    const { backendBas } = await import("@/app/api/snajp-support/_lib");
    const svar = await fetch(`${backendBas()}/api/granskare/session`, {
      method: "GET",
      headers: { "X-API-Key": nyckel },
      cache: "no-store",
      signal: avbryt.signal
    });
    if (!svar.ok) return null;
    return await svar.json().catch(() => null);
  } catch {
    // Nätfel eller tidsgräns: ingen session. Felet säger ingenting om nyckeln.
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Uppslaget i processens minne i högst 15 sekunder och aldrig efter sessionens slut:
 * en sida ger många anrop till proxyn. Nycklat på nyckelns sha256, så att nyckeln själv
 * aldrig ligger i minnet som nyckel. Bara giltiga lägen sparas.
 */
const GRANSKARE_TTL_MS = 15_000;
const granskarcache = new Map<string, { lage: Granskarlage; giltigTill: number }>();

async function medGranskarcache(
  nyckel: string,
  hamta: () => Promise<Granskarlage | null>
): Promise<Granskarlage | null> {
  const id = createHash("sha256").update(nyckel).digest("hex");
  const nu = Date.now();
  const traff = granskarcache.get(id);
  if (traff && traff.giltigTill > nu) return traff.lage;
  const lage = await hamta();
  if (lage) {
    if (granskarcache.size > 1000) granskarcache.clear();
    granskarcache.set(id, { lage, giltigTill: Math.min(nu + GRANSKARE_TTL_MS, Date.parse(lage.giltigTill)) });
  } else {
    granskarcache.delete(id);
  }
  return lage;
}
