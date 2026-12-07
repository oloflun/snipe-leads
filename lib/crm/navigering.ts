/**
 * Snajp CRM:s navigering som ett register (docs/crm/MIGRERING-FUNKTIONSLISTA.md
 * § Navigeringen i det nya gränssnittet, DESIGN-CRM.md § Skalet).
 *
 * Sidofältet visar huvudkategorier (Kunder, Leads, Support, Data ...). Ett tryck
 * på en kategori byter sidofältets innehåll mot kategorins poster (Antons
 * beställning 2026-11-28). Översikt och Inställningar står fast.
 *
 * Nyckeln är vyns adress under appens bas (lib/crm/adress.ts: `adress`): `bolag` står på
 * `/dashboard/bolag`, och en nyckel som börjar med `admin` direkt under roten
 * (`/admin/kunder`). Förhandsvisningen och demon har allt under sin egen bas.
 *
 * Sidofältet, kommandopaletten, strandningsskyddet och notisräknaren läser alla
 * härifrån, så att en ny vy läggs till på ETT ställe: steget som bygger vyn lägger
 * dess post här (eller slår om `byggd` till sant). Bara poster som gör något visas:
 * en post med `byggd: false` står i registret men syns ingenstans, och en kategori
 * utan synlig post syns inte heller.
 *
 * Vem som ser en post (`produkt`, `tillagg`, `roll`) är en ritregel, inte en
 * grind. Grindarna sitter i servern och i proxyn (Sekretess punkt 5 till 8).
 */
import { Database, Headset, LayoutDashboard, Package, Receipt, ScrollText, ShieldCheck, Sparkles, Users, type LucideIcon } from "lucide-react";
import { OBJEKT, type Ton } from "@/components/crm/app/kit";
import type { ProductKey } from "@/lib/routes";
import { adress, nyckelUr } from "@/lib/crm/adress";
import { AGENTNYCKEL, lastaAgenter, type Lastagent } from "@/lib/crm/erbjudande";
import { ADMINOVERSIKT, KATEGORIDATA, NAVDATA, type Kategori, type Navdata } from "@/lib/crm/vyregister";
import type { Localized } from "@/lib/i18n";
import type { AddonKey } from "@/lib/addons";

export { ADMINSTART, APPENS_BAS, STARTSIDA, adress, arAdminnyckel, nyNyckel, nyckelUr } from "@/lib/crm/adress";
export { ADMINOVERSIKT, type Kategori, type Raknare } from "@/lib/crm/vyregister";

/*
 * Registrets rena uppgifter (nyckel, namn, kategori, produkt, tillägg, roll) står i
 * lib/crm/vyregister.ts, som går att läsa utan React (funktionsgrafen, planen 2026-12-04
 * del J2). Här kläs de på med ikon och färg. En ny vy läggs i NAVDATA där och, om den
 * inte har ett objekt i verktygslådan, får sin ikon i UTSEENDE nedan.
 */

/** Kategoriernas ikon och färg. */
const KATEGORIUTSEENDE: Record<Kategori, { ikon: LucideIcon; ton: Ton }> = {
  kunder: { ikon: Users, ton: "bla" },
  leads: { ikon: OBJEKT.leads.ikon, ton: "ockra" },
  kundtjanst: { ikon: Headset, ton: "mossa" },
  kvitton: { ikon: Receipt, ton: "mineral" },
  data: { ikon: Database, ton: "sigill" },
  plattform: { ikon: ShieldCheck, ton: "mineral" }
};

export const KATEGORIER: { nyckel: Kategori; namn: Localized; ikon: LucideIcon; ton: Ton }[] = KATEGORIDATA.map((k) => ({
  ...k,
  ...KATEGORIUTSEENDE[k.nyckel]
}));

export type Navpost = Omit<Navdata, "objekt"> & {
  ikon: LucideIcon;
  ton: Ton;
  /**
   * En låst post för en agent arbetsytan saknar (`lastaPoster`), aldrig en post i registret:
   * `erbjudande` leder till agentens erbjudande, `vilande` går inte att öppna (lib/crm/erbjudande.ts).
   */
  last?: Lastagent["slag"];
};

/** Ikon och färg för posterna som inte har ett objekt i verktygslådan, per nyckel. */
const UTSEENDE: Record<string, { ikon: LucideIcon; ton: Ton }> = {
  leads: { ikon: LayoutDashboard, ton: "ockra" },
  support: { ikon: LayoutDashboard, ton: "mossa" },
  kvitton: { ikon: LayoutDashboard, ton: "mineral" },
  "kvitton/assistenten": { ikon: Sparkles, ton: "ockra" },
  [ADMINOVERSIKT]: { ikon: LayoutDashboard, ton: "mineral" },
  "admin/paket": { ikon: Package, ton: "ockra" },
  "admin/logg": { ikon: ScrollText, ton: "sigill" }
};

function klad({ objekt, ...data }: Navdata): Navpost {
  const utseende = objekt ? { ikon: OBJEKT[objekt].ikon, ton: OBJEKT[objekt].ton } : UTSEENDE[data.nyckel];
  if (!utseende) throw new Error(`Menyposten ${data.nyckel} saknar ikon: lägg den i UTSEENDE i lib/crm/navigering.ts.`);
  return { ...data, ...utseende };
}

/** Arbetsytans egen översikt i plattformsadminens meny, där Översikt är Admin-översikten (dagens `/admin/arbetsyta`). */
const ARBETSYTAN_KORT: Localized = { sv: "Arbetsytan", en: "Workspace" };

export const NAVPOSTER: Navpost[] = NAVDATA.map(klad);

/** Det skalet vet om den som tittar: samma fält som `useDashboard()`. */
export type Navlage = {
  products: readonly ProductKey[];
  addons: readonly AddonKey[];
  isPlatformAdmin: boolean;
  /**
   * Når arbetsytan tillägget Snajp CRM, enligt backenden (Tillagg.tsx: `useTillgang`).
   * Provperioden ger tillgång utan att tillägget står i `addons`, så backendens besked
   * går före. Saknas fältet avgör `addons`.
   */
  crm?: boolean;
  /**
   * Adminens läge (`vy` i DashboardState). I demovyn är adminen en kund bland andra:
   * plattformens poster syns inte (AD-007, AD-017), som i dagens app.
   */
  vy?: string;
};

/** Har arbetsytan tillägget? Snajp CRM enligt backendens besked när det finns, annars `addons`. */
function harTillagg(tillagg: AddonKey, lage: Navlage): boolean {
  if (tillagg === "crm" && lage.crm !== undefined) return lage.crm;
  return lage.addons.includes(tillagg);
}

/** Får den som tittar se posten, bortsett från om den är byggd. */
export function narbar(post: Navpost, lage: Navlage): boolean {
  if (post.produkt && !lage.products.includes(post.produkt)) return false;
  if (post.tillagg && !harTillagg(post.tillagg, lage)) return false;
  if (post.produktEllerTillagg && !lage.products.includes(post.produktEllerTillagg.produkt) && !harTillagg(post.produktEllerTillagg.tillagg, lage)) return false;
  if (post.roll === "plattformsadmin" && (!lage.isPlatformAdmin || lage.vy === "demo")) return false;
  return true;
}

/** Posterna som syns för den som tittar, i registrets ordning. */
export function synligaPoster(lage: Navlage): Navpost[] {
  return NAVPOSTER.filter((p) => p.byggd && narbar(p, lage));
}

/** Posterna sidofältet visar: de synliga, utom de som står utanför menyn (`iMenyn: false`). */
const iMenyn = (p: Navpost) => p.iMenyn !== false;

/**
 * De fasta posterna överst (Översikt, Att göra). För en plattformsadmin utanför demovyn är Översikt
 * Admin-översikten och står först, och arbetsytans egen översikt heter Arbetsytan (Anton 2026-12-03).
 */
export function fastaPoster(lage: Navlage): Navpost[] {
  const poster = synligaPoster(lage).filter((p) => !p.kategori && iMenyn(p));
  const admin = poster.find((p) => p.nyckel === ADMINOVERSIKT);
  if (!admin) return poster;
  return [admin, ...poster.filter((p) => p !== admin).map((p) => (p.nyckel === "oversikt" ? { ...p, kortnamn: ARBETSYTAN_KORT } : p))];
}

/** Dit loggan leder: den första fasta posten (Admin-översikten för plattformsadmin, annars översikten). */
export function startpost(lage: Navlage): string {
  return fastaPoster(lage)[0]?.nyckel ?? "oversikt";
}

export type SynligKategori = (typeof KATEGORIER)[number] & { poster: Navpost[] };

/** Kategorierna med sina synliga poster. En kategori utan synlig post är borta. */
export function synligaKategorier(lage: Navlage): SynligKategori[] {
  const poster = synligaPoster(lage).filter(iMenyn);
  return KATEGORIER.map((k) => ({ ...k, poster: poster.filter((p) => p.kategori === k.nyckel) })).filter((k) => k.poster.length > 0);
}

/** Kategorin en agent står i: Leads under Leads, Support under Support, Kvitton under Kvitton. */
const AGENTKATEGORI: Record<ProductKey, Kategori> = { leads: "leads", support: "kundtjanst", bookkeeping: "kvitton" };

/**
 * De låsta posterna (lib/crm/erbjudande.ts: `lastaAgenter`): en agent arbetsytan saknar står kvar i
 * sidofältet som EN post med kategorins namn, ikon och ton, utan underposter, som i dagens meny
 * (AppShell: `morkaRoutes`, `vilandeRoutes`). Kommandopaletten tar de med erbjudande, aldrig de vilande.
 */
export function lastaPoster(lage: Navlage, publikDemo = false): Navpost[] {
  return lastaAgenter({ products: lage.products, isPlatformAdmin: lage.isPlatformAdmin, publikDemo }).map(({ produkt, slag }) => {
    const kategori = KATEGORIER.find((k) => k.nyckel === AGENTKATEGORI[produkt])!;
    return { nyckel: AGENTNYCKEL[produkt], kategori: kategori.nyckel, namn: kategori.namn, ikon: kategori.ikon, ton: kategori.ton, byggd: true, last: slag };
  });
}

/**
 * Posten adressen hör till: den längsta nyckeln som adressen (`nyckelUr`) börjar med,
 * så att `leads/alla/42` hör till `leads/alla` och `leads` till Leads-översikten.
 * Roten är översikten.
 */
export function postForVag(vag: string, bas: string): Navpost | undefined {
  const under = nyckelUr(vag, bas) || "oversikt";
  let bast: Navpost | undefined;
  for (const p of NAVPOSTER) {
    if ((under === p.nyckel || under.startsWith(`${p.nyckel}/`)) && (!bast || p.nyckel.length > bast.nyckel.length)) bast = p;
  }
  return bast;
}

/** En post ur registret på nyckeln, byggd eller inte. */
export const navpost = (nyckel: string) => NAVPOSTER.find((p) => p.nyckel === nyckel);

/** Adressen till en post under basen. */
export const postadress = (bas: string, post: Navpost) => adress(bas, post.nyckel);

/**
 * Menyposten en adress markerar i sidofältet: posten själv, eller posten den står under som flik
 * (`under`, Sebbes beställning 2026-12-06), så att Leads är markerad på Utkast och Konversationer på Samtal.
 */
export const menynyckel = (post: Navpost | undefined) => post?.under ?? post?.nyckel;

/**
 * Flikgruppen en post hör till: menyposten först och sedan flikarna under den, i registrets ordning.
 * Tom när posten varken står under en annan eller har flikar under sig.
 */
export function flikgrupp(nyckel: string): Navpost[] {
  const post = navpost(nyckel);
  if (!post) return [];
  const huvud = post.under ? navpost(post.under) : post;
  if (!huvud) return [];
  const flikar = NAVPOSTER.filter((p) => p.under === huvud.nyckel && p.byggd);
  return flikar.length ? [huvud, ...flikar] : [];
}

/** Flikarna under en menypost, för sidofältets tal (Konversationer bär Samtals "ring i dag"). */
export const flikarUnder = (nyckel: string) => NAVPOSTER.filter((p) => p.under === nyckel && p.byggd);
