import { getPlatformAdmin } from "@/lib/auth/admin";
import { rollUr, type Roll } from "@/lib/auth/roller";
import { getWorkspaceContext } from "@/lib/workspace";
import { hasDatabase, sqlAsUser } from "@/lib/db";
import { SCOPE_COOKIE, arVilande, isProductKey, productKeys, type ProductKey, type Scope } from "@/lib/routes";
import { isAddonKey, type AddonKey } from "@/lib/addons";
import { hamtaTillagg } from "@/lib/actions/tillagg";
import { listTenants, unwrap } from "@/lib/data/admin";
import { DEMO_ARBETSYTA, aktivVy, granskarensArbetsyta, type Vy } from "@/lib/vy";
import { egenInsyn, snajpIdentitet } from "@/lib/snajp/tenant";
import { granskarTillstand } from "@/lib/snajp/granskarvy";
import type { Insyn } from "@/lib/snajp/omfangsrubriker";
import { cookies } from "next/headers";
import { cache } from "react";

/**
 * What the dashboard needs to know before it renders anything.
 *
 * Two independent questions:
 *  - Which products may this workspace use?  (entitlement, server-decided)
 *  - Does it have data yet?                  (fresh vs seeded)
 *
 * A brand new signup gets an empty workspace and therefore the fresh dashboard.
 * A workspace seeded with the demo dataset gets the demo dashboard. Seeding is
 * what makes an account a demo, so no schema flag is needed for it.
 */
export type DashboardState = {
  /**
   * Products this workspace is entitled to. MAY be empty since Fas 3 —
   * entitlements är fail-closed, och en felkonfigurerad arbetsyta ska se
   * mindre, inte allt. Varje konsument måste tåla en tom lista.
   */
  products: ProductKey[];
  /** Tillköpta tilläggstjänster (migration 022). Tomt = inga. */
  addons: AddonKey[];
  workspaceName: string | null;
  /**
   * Den INLOGGADES e-post — till förifyllning (inkorgskopplingen föreslår
   * kontots adress). Null anonymt och i demo-/kundvyn: där är den inloggade
   * adminen, och att föreslå adminens adress i en kunds arbetsyta vore fel
   * åt båda hållen.
   */
  userEmail: string | null;
  signedIn: boolean;
  /** Demo-läge: egen instans utan förladdad data, begränsat antal körningar. */
  isDemo: boolean;
  /**
   * Plattformsadmin — enbart för att kunna VISA vägen till /admin.
   *
   * Grinden är och förblir `requirePlatformAdmin()` i app/admin/layout.tsx, som
   * svarar 404. Det här fältet är en navigationsledtråd, inte ett villkor.
   */
  isPlatformAdmin: boolean;
  /**
   * Plattformsadminens aktiva yta. `demo` betyder att hela trädet renderas som
   * en kundinloggning mot demokontot — se lib/vy.ts. Alltid `admin` för alla
   * andra, och avgjort på servern: fältet är resultatet av grinden, inte
   * ingången till den.
   */
  vy: Vy;
  /**
   * Vilken kund plattformsadminen tittar som, när `vy` är "kund".
   *
   * Bärs som eget fält och inte bara som `workspaceName`, eftersom bannern
   * måste kunna skilja "det här ÄR min arbetsyta" från "det här är någon
   * annans". Null i alla andra lägen.
   */
  impersonation: { slug: string; namn: string } | null;
  /**
   * Läsrollen (lib/auth/lasroll.ts): profilen är en `viewer` — extern kontakt
   * med full läsrätt och noll skrivrätt. UI:t använder fältet för bannern och
   * för att dölja skrivåtgärder; SPÄRREN sitter serverside (proxyAsTenant och
   * server actions), inte här.
   */
  arLasare: boolean;
  /**
   * Ägaren av arbetsytan (`profiles.role = 'owner'`), läst ur samma profilrad som
   * läsrollen, utan något eget anrop. Testläget (steg 7) visar knappen Starta
   * provperioden bara för ägaren, eftersom `startaProvperiod` (lib/actions/testlage.ts)
   * avvisar alla andra. Valfri: ett läge som inte sätter den (förhandsvisningen) räknas
   * som okänt. Spärren sitter i serveråtgärden, inte här.
   */
  arAgare?: boolean;
  /**
   * Rolltabellens roll i den egna arbetsytan (planen P11, lib/auth/roller.ts).
   * Menyn och knapparna följer den; spärren sitter i backenden. Saknas den
   * (kundbesöket, demon, förhandsvisningen) gäller lägets egna regler.
   */
  roll?: Roll;
  /** Säljarens och läsarens insyn (`medlemsinsyn`); null för ägare och admin. Säljarens körrätt står här. */
  insyn?: Insyn | null;
  /**
   * Arbetsytan skapades som testkund (sluggen `testkund-…`, eller den delade `testkund`),
   * läst ur samma arbetsyterad, utan något eget anrop. Testläget (steg 7) låser bara en
   * testkunds ytor innan backendens besked kommit; en vanlig demoarbetsyta låses aldrig.
   * Valfri: ett läge som inte sätter den (förhandsvisningen) räknas som okänt.
   */
  arTestkund?: boolean;
  /**
   * Läget vid första renderingen — Duo, bara Leads eller bara Support.
   *
   * Avgörs på servern ur cookien så att `/settings/*` kan grinda på det, och
   * så att klienten slipper rätta sig efter mount. Alltid ett värde arbetsytan
   * faktiskt får se: en cookie som säger "leads" i en support-arbetsyta ger
   * "support", inte en tom vy.
   */
  initialScope: Scope;
  /**
   * Vem trädet renderades för: samma opaka värde som proxyns svarshuvud
   * X-Snajp-Identitet (lib/snajp/tenant.ts:snajpIdentitet, INV-SEC-014).
   * DashboardProvider laddar om fliken när de skiljer sig. Saknas på de
   * publika demosidorna, som inte har någon session att jämföra med.
   */
  identitet?: string;
  /**
   * Granskarens session (den autonoma supportagenten, K2): ärendet den är bunden till och
   * när den slutar gälla. Finns bara utan inloggning, när backenden just bekräftat sessionen
   * (`granskarTillstand` i lib/snajp/granskarvy.ts). Då är tillståndet skrivskyddat.
   */
  granskare?: { arendeId: string; giltigTill: string };
};

/**
 * Alla produkter, HÄRLEDDA och inte uppräknade.
 *
 * Listan stod tidigare som `["leads", "support"]`, och den blev fel i samma
 * sekund som bokföringen blev en produkt: demovyn och impersonationens
 * fallback hade fortsatt visa två av tre utan att något sa ifrån. En andra
 * uppräkning av samma sanning är en uppräkning som glider.
 */
const ALL_PRODUCTS: ProductKey[] = [...productKeys];

/**
 * Anonymous and unconfigured environments both land here: the demo dataset with
 * both products, which is what /dashboard has always shown without auth.
 */
const ANONYMOUS: DashboardState = {
  // Utan inloggning är man aldrig admin: vilande agenter syns inte här heller.
  products: ALL_PRODUCTS.filter((p) => !arVilande(p)),
  addons: [],
  workspaceName: null,
  userEmail: null,
  signedIn: false,
  isDemo: false,
  isPlatformAdmin: false,
  vy: "admin",
  impersonation: null,
  arLasare: false,
  arAgare: false,
  arTestkund: false,
  initialScope: "both"
};

/**
 * Läget ur cookien, begränsat till vad arbetsytan äger.
 *
 * En arbetsyta med EN produkt har inget läge att välja: allt annat än den
 * produkten vore en tom skärm med en meny som inte leder någonstans.
 */
async function scopeFranCookie(products: readonly ProductKey[]): Promise<Scope> {
  if (products.length < 2) {
    return products[0] ?? "both";
  }
  const rad = (await cookies()).get(SCOPE_COOKIE)?.value ?? "";
  if (rad === "both") return "both";
  if (isProductKey(rad) && products.includes(rad)) return rad;
  return "both";
}

/**
 * Tilläggen hos kunden en plattformsadmin besöker.
 *
 * ## Varför omvägen via adminlistan och inte en rak SELECT
 *
 * `workspaces` är RLS-skyddad till den inloggades EGEN arbetsyta, och adminens
 * arbetsyta är inte kundens. Läsningen går därför samma väg som adminytans
 * tilläggsväljare: `hamtaTillagg` → `admin_workspace_addons()` (migration 063),
 * som själv kontrollerar platform_admins. Den funktionen adresseras på
 * tenant-id, och besöket bär bara sluggen — uppslaget slug → id görs mot
 * adminlistan, som redan är grindad bakom `getPlatformAdmin()` och
 * master-nyckeln. Ingen ny väg in över tenant-gränsen öppnas.
 *
 * Priset är en adminlistning per rendering i kundbesök. Det är ett
 * supportläge som används sällan, och alternativet — en egen RPC — hör hemma
 * i en migration, inte här.
 *
 * Varje fel ger `[]`: ett kundbesök ska rendera även när backenden sover
 * eller 063 saknas, och tilläggsväljaren i /admin säger vad som är fel.
 */
async function tillaggForKundbesok(
  slug: string
): Promise<{ addons: AddonKey[]; namn: string | null; products: string[] | null }> {
  try {
    const { data } = unwrap(await listTenants());
    const tenant = data?.find((rad) => rad.slug === slug);
    if (!tenant) return { addons: [], namn: null, products: null };
    return {
      addons: (await hamtaTillagg(tenant.id)).addons ?? [],
      namn: tenant.name ?? null,
      products: tenant.products ?? null
    };
  } catch {
    return { addons: [], namn: null, products: null };
  }
}

/**
 * Avdupliceras per request med React `cache`, av samma skäl som
 * `getWorkspaceContext`: layouten OCH `WorkspaceSection` frågar båda, och i
 * kundbesöket kostade varje fråga en adminlistning mot backenden. Två
 * identiska svar per sidbyte är inte fel, bara betalda två gånger.
 */
export const resolveDashboardState = cache(async function resolveDashboardState(): Promise<DashboardState> {
  const state = await tillstandUtanIdentitet();
  // Ett fel i uppslaget ger ingen identitet, alltså ingen kontroll, i stället
  // för en identitet som aldrig stämmer och en flik som laddar om.
  return { ...state, identitet: await snajpIdentitet().catch(() => undefined) };
});

async function tillstandUtanIdentitet(): Promise<DashboardState> {
  if (!hasDatabase()) {
    return ANONYMOUS;
  }

  const context = await getWorkspaceContext();
  if (!context) {
    // Granskarens session (K2): kundens arbetsyta och rapportörens roll och insyn ur
    // sessionen, prövade mot backenden vid varje sida. Brytaren av, en inloggning eller
    // ingen giltig session: som förut.
    const granskare = await granskarensArbetsyta();
    if (!granskare) return ANONYMOUS;
    return granskarTillstand(granskare.lage, granskare.arbetsyta, granskare.rapportor, await scopeFranCookie(granskare.arbetsyta.produkter));
  }

  // Fail-CLOSED. Tidigare föll en tom eller okänd produktlista tillbaka på
  // BÅDA produkterna: en kund med felaktig konfiguration såg alltså MER än
  // den betalat för, och felet var osynligt eftersom resultatet såg normalt
  // ut. En felkonfigurerad kund ska se mindre, inte mer — den varianten
  // upptäcks samma dag av kunden själv.
  //
  // ANONYMOUS ovan behåller sin öppna lista: den är marknadsföringsdemon och
  // innehåller ingen kunddata alls.
  const products = (context.workspace.products ?? []).filter(isProductKey);
  const lage = await aktivVy();
  const vy = lage.vy;

  /**
   * Kundbesök: adminen tittar i en NAMNGIVEN kunds arbetsyta.
   *
   * Namnet hämtas ur kundens egen rad, inte ur adminens, av samma skäl som
   * demogrenen nedan — och dessutom för att bannern ska kunna säga vems data
   * som visas. Kan namnet inte slås upp faller vi tillbaka på sluggen i
   * stället för att visa adminens eget bolagsnamn: fel namn i en gul banner
   * är värre än ett tekniskt.
   */
  if (lage.vy === "kund") {
    const [rader, kund] = await Promise.all([
      sqlAsUser<{ name: string | null; products: string[] | null }>(
        context.user.id,
        "select name, products from public.workspaces where slug = $1",
        [lage.slug]
      ).catch(() => []),
      tillaggForKundbesok(lage.slug)
    ]);
    const { addons } = kund;
    // Arbetsytans rad är ofta osynlig för adminens RLS-roll (kundens rad, inte
    // adminens). Då föll besöket tillbaka på ALLA produkter: adminen såg
    // Kvitton och Kundtjänst hos en kund som bara har Leads, och sidorna
    // svarade med felrutor när backendens produktgrind sa 404. Admin-API:ets
    // kundlista bär samma `workspaces.products` och namnet.
    const namn = rader[0]?.name ?? kund.namn;

    return {
      // Kundbesöket visar kundens yta som kunden ser den: en vilande agent (Kvitton) syns inte
      // där heller (Anton 2026-12-04: "Kvitton inte syns alls för kunder").
      products: (rader[0]?.products ?? kund.products ?? ALL_PRODUCTS).filter(isProductKey).filter((p) => !arVilande(p)),
      // Kundens RIKTIGA tillägg. Här stod `[]`, så en admin som slog på
      // Leadslistor åt en kund och sedan öppnade kundens arbetsyta för att
      // kontrollera såg ingen Leadslistor-vy — och drog slutsatsen att
      // påslaget inte fungerade.
      addons,
      workspaceName: namn ?? lage.slug,
      userEmail: null,
      signedIn: true,
      isDemo: false,
      isPlatformAdmin: true,
      vy,
      impersonation: { slug: lage.slug, namn: namn ?? lage.slug },
      arLasare: false,
      initialScope: await scopeFranCookie(ALL_PRODUCTS)
    };
  }

  // Demovyn ska se ut som demokontots egen inloggning, inte som adminens
  // arbetsyta med annan data i. Namnet i huvudet och produktlistan kommer
  // därför från demokontot — arbetsytans egna värden vore fel bolag och,
  // om arbetsytan bara hade en produkt, fel meny.
  if (lage.vy === "demo") {
    return {
      products: ALL_PRODUCTS.filter((p) => !arVilande(p)),
      addons: [],
      workspaceName: DEMO_ARBETSYTA,
      userEmail: null,
      signedIn: true,
      // Medvetet false. Flaggan går vidare som X-Snajp-Demo och sänker
      // löptaket; demovyn ska kunna köra skarpa testkörningar. Att vyn ÄR en
      // demo syns på `vy`, som är det fältet som faktiskt betyder det.
      isDemo: false,
      isPlatformAdmin: true,
      vy,
      // Demokontot är inte en kund. Ingen gul banner — se lib/vy.ts.
      impersonation: null,
      arLasare: false,
      initialScope: await scopeFranCookie(ALL_PRODUCTS)
    };
  }

  // Vilande agenter (lib/routes.ts: VILANDE_PRODUKTER) försvinner ur kundens
  // produkter HÄR, en gång, så att varje entitlement-grind nedströms (menyn,
  // WorkspaceSection, Att göra, kvittoproxyn) säger samma sak. Admin behåller
  // dem bara i sin egen arbetsyta: kundbesöket och demon ovan visar kundens yta
  // (Anton 2026-12-04: "Kvitton inte syns alls för kunder").
  const arAdmin = Boolean(await getPlatformAdmin());
  const synliga = arAdmin ? products : products.filter((p) => !arVilande(p));

  return {
    products: synliga,
    addons: (context.workspace.addons ?? []).filter(isAddonKey),
    workspaceName: context.workspace.name,
    userEmail: context.user.email,
    signedIn: true,
    isDemo: context.workspace.is_demo,
    isPlatformAdmin: arAdmin,
    vy,
    impersonation: null,
    // En saknad roll är läsare, som i rolltabellen (andra granskningen av P11).
    arLasare: rollUr(context.profile.role) === "lasare",
    arAgare: context.profile.role === "owner",
    roll: rollUr(context.profile.role),
    insyn: await insynForRollen(rollUr(context.profile.role), context.user.id, context.workspace.id),
    arTestkund: context.workspace.slug === "testkund" || Boolean(context.workspace.slug?.startsWith("testkund-")),
    initialScope: await scopeFranCookie(synliga)
  };
}

/**
 * `workspaceHasData` och `variant` är BORTA, och det var inte en förenkling.
 *
 * Sonden frågade `public.companies`. Den tabellen skrivs inte av någon kodväg
 * i appen — den är ett fossil från mock-eran, och den hade noll rader i
 * development medan `prospects` hade 2, `business_contexts` 5 och
 * `ss_knowledge_base` 51. Alltså returnerade den false för VARJE arbetsyta,
 * alltid, och `variant` var permanent "fresh".
 *
 * Följden var mätbar i skärmdump: startsidan kortslöt till "Inget här ännu" för
 * varje inloggad kund, oavsett hur mycket de hade konfigurerat. Översikten
 * bakom den gick aldrig att se.
 *
 * Den ersätts inte av en bättre sond. Översikten ÄR sitt eget tomläge: varje
 * ruta visar sin nolla, varje sektion säger vad som kommer att stå där, och
 * saknas underlaget står det överst. En sida som döljer siffrorna för att de är
 * noll döljer också att de är noll.
 */

/**
 * Säljarens och läsarens insyn till gränssnittet. Ett fel ger ingen insyn
 * (null): knapparna faller då tillbaka på rollen ensam, och backenden tvingar
 * ändå den riktiga insynen på varje anrop.
 */
async function insynForRollen(roll: Roll, userId: string, workspaceId: string): Promise<Insyn | null> {
  if (roll !== "saljare" && roll !== "lasare") return null;
  try {
    return await egenInsyn(userId, workspaceId);
  } catch {
    return null;
  }
}
