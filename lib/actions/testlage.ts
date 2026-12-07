"use server";

import { revalidatePath } from "next/cache";
import {
  arDeladTestkund,
  arTestkundSlug,
  arOmkorning,
  produkttextEfterLyft,
  slutForOmkorning,
  valideraProvperiod,
  webbplatsUrProdukttext,
  type ProvperiodInput,
  type Testlage
} from "@/lib/snajp/testlage";

/**
 * Testkunden startar provperioden (Antons beställning 2026-12-03,
 * docs/crm/TESTLAGE.md § 2.4). Samma mönster som lib/actions/onboarding.ts.
 *
 * Ordningen, och varför den går att göra om:
 *
 *  1. Inloggad, ägare (`profiles.role = 'owner'`) och en testarbetsyta
 *     (`testkund-`). Organisationsnummer och faktureringsadress prövas som i
 *     onboardingen (lib/snajp/testlage.ts).
 *  2. Kundregistret får orgnr och adressen (Admin → Kunder → Data), och
 *     affärskontextens testmärkning byts mot det riktiga numret. Båda före
 *     lyftet: faller lyftet sedan finns uppgifterna redan, och en ny körning
 *     skriver samma sak igen.
 *  3. Backenden lyfter testläget (POST /api/admin/tenants/{id}/testlage/provperiod,
 *     master-nyckeln). Idempotent: en provperiod som redan startat ger tillbaka
 *     sin sparade start och sitt slut och startas inte om.
 *  4. Arbetsytan får provperiodens slut i `trial_slut` och tappar `is_demo`
 *     (migration 172, `starta_provperiod_for_testarbetsyta`), med backendens
 *     datum, så att båda databaserna säger samma dag.
 *
 *  5. Policylänken söks på kundens webbplats (P1 Redo att skicka, granskningen
 *     2026-12-05). Uppstarten hoppar över sökningen för testarbetsytor, där
 *     inget skickas; nu börjar mejlen gå, och utan länken stoppas varje mejl
 *     till en namngiven person. Fyller bara ett tomt fält och fäller aldrig
 *     starten.
 *
 * Lyftet sker direkt, utan godkännande, och Snajp får en notis (backenden).
 * Profil, kunskapsbas, körningar, leads och utkast står kvar i samma arbetsyta.
 * Utkast som skrevs under testläget skickas inte av sig själva efteråt: de
 * kräver ett nytt Godkänn och skicka (backendens sändväg).
 */
export type StartaProvperiodResultat =
  | { success: true; testlage: Testlage; provperiodSlut: string | null }
  | { success: false; error: string; errorEn: string };

const FEL = {
  inloggad: { sv: "Du måste vara inloggad.", en: "You need to be signed in." },
  agare: {
    sv: "Bara arbetsytans ägare kan starta provperioden.",
    en: "Only the owner of the workspace can start the trial."
  },
  deladTestkund: {
    sv: "Arbetsytan använder den delade testkunden och kan inte lyftas ur testläget. Den behöver först en egen kund: kontakta Snajp, så flyttar vi den.",
    en: "The workspace uses the shared test customer and cannot leave test mode. It first needs its own customer: contact Snajp and we will move it."
  },
  inteTest: {
    sv: "Arbetsytan är inte en testarbetsyta.",
    en: "The workspace is not a test workspace."
  },
  backend: {
    sv: "Provperioden gick inte att starta just nu. Försök igen om en stund. Det du fyllt i ligger kvar.",
    en: "The trial could not be started right now. Try again in a moment. What you filled in is kept."
  }
} as const;

function fel(text: { sv: string; en: string }): StartaProvperiodResultat {
  return { success: false, error: text.sv, errorEn: text.en };
}

/** Backendens läge för kunden (`GET /api/admin/tenants/{id}/testlage`), eller null. Bara för omkörningen. */
async function lasBackendensLage(tenantId: string): Promise<Testlage | null> {
  const masterKey = process.env.SNAJP_MASTER_API_KEY;
  if (!masterKey) return null;
  try {
    const { proxyWithApiKey } = await import("@/app/api/snajp-support/_lib");
    const { readJsonBody } = await import("@/lib/http/json");
    const svar = await proxyWithApiKey(`/api/admin/tenants/${tenantId}/testlage`, { method: "GET" }, masterKey);
    if (!svar.ok) return null;
    return (await readJsonBody<Testlage>(svar)) ?? null;
  } catch (error) {
    console.error("[testlage] läget kunde inte läsas för omkörningen:", error);
    return null;
  }
}

/**
 * Steg 5: backenden letar upp policylänken på kundens webbplats och fyller fältet
 * om det är tomt (lib/snajp/policylank.ts, samma anrop som uppstarten gör för
 * kunder som inte börjar i testläget). Webbplatsen står i affärskontexten, och
 * nyckeln är arbetsytans egen. Sökningen väntas in (högst nio sekunder) så att
 * Kom igång visar länken när sidan laddas om. Varje fel loggas och sväljs.
 */
async function sokPolicylank(userId: string, workspaceId: string): Promise<void> {
  try {
    const { getBusinessContextForWorkspace } = await import("@/lib/workspace");
    const { sqlAsUser } = await import("@/lib/db");
    const kontext = await getBusinessContextForWorkspace(workspaceId, userId);
    const webbplats = webbplatsUrProdukttext(kontext?.product);
    if (!webbplats) return;
    const rader = await sqlAsUser<{ nyckel: string | null }>(userId, "select public.tenant_api_key_for_current_workspace() as nyckel");
    const nyckel = rader[0]?.nyckel;
    if (!nyckel) return;
    const { hittaPolicylank } = await import("@/lib/snajp/policylank");
    await hittaPolicylank(nyckel, webbplats);
  } catch (error) {
    console.error("[testlage] policylänken söktes inte:", error);
  }
}

export async function startaProvperiod(input: ProvperiodInput): Promise<StartaProvperiodResultat> {
  const { auth } = await import("@/lib/auth");
  const session = await auth();
  const user = session?.user;
  if (!user?.id) return fel(FEL.inloggad);

  const { getProfileForUser, getWorkspaceForUser, getBusinessContextForWorkspace } = await import("@/lib/workspace");
  const { sqlAsUser } = await import("@/lib/db");

  const profile = await getProfileForUser(user.id);
  // Ägarrollen. Databasfunktionen (172) prövar samma sak igen.
  if (!profile || profile.role !== "owner") return fel(FEL.agare);

  const workspace = await getWorkspaceForUser(user.id);
  // Den delade testkunden (onboardingens reserv) kan inte lyftas: samma besked som
  // backendens 409 `delad_testkund`.
  if (arDeladTestkund(workspace?.slug)) return fel(FEL.deladTestkund);
  if (!arTestkundSlug(workspace?.slug) || !workspace?.ss_tenant_id) return fel(FEL.inteTest);

  // Omkörningen (knappen Slutför i kvittot): utan uppgifter, och bara när backenden redan
  // har startat provperioden. Då körs bara steg 4 igen med backendens sparade datum;
  // organisationsnummer och adress sparades före lyftet och krävs inte en gång till.
  if (arOmkorning(input)) {
    const sparad = await lasBackendensLage(workspace.ss_tenant_id);
    const slut = slutForOmkorning(sparad);
    if (sparad && slut) {
      try {
        await sqlAsUser(user.id, "select public.starta_provperiod_for_testarbetsyta($1::date)", [slut]);
      } catch (error) {
        console.error("[testlage] omkörningen av arbetsytans provperiod föll:", error);
        return fel(FEL.backend);
      }
      await sokPolicylank(user.id, workspace.id);
      revalidatePath("/", "layout");
      return { success: true, testlage: sparad, provperiodSlut: slut };
    }
  }

  const validerad = valideraProvperiod(input);
  if (!validerad.ok) return fel(validerad.fel);
  const { orgnr, faktureringsadress } = validerad.varde;

  // 2a. Kundregistret. Fail-soft (lib/snajp/kundregister.ts): ett fel loggas
  // och fäller inte lyftet; adminen ser det tomma fältet i Kunder → Data.
  const { registreraKunduppgifter } = await import("@/lib/snajp/kundregister");
  await registreraKunduppgifter(workspace.slug, { orgnr, faktureringsadress });

  // 2b. Affärskontextens testmärkning, i det lager som aldrig tappas bort.
  try {
    const kontext = await getBusinessContextForWorkspace(workspace.id, user.id);
    if (kontext) {
      const { sparaBusinessContext } = await import("@/lib/data/business-context");
      await sparaBusinessContext(user.id, {
        ...kontext,
        product: produkttextEfterLyft(kontext.product ?? "", validerad.varde),
        updated_at: new Date().toISOString()
      });
    }
  } catch (error) {
    console.error("[testlage] affärskontexten kunde inte uppdateras:", error);
  }

  // 3. Lyftet i backenden.
  const masterKey = process.env.SNAJP_MASTER_API_KEY;
  if (!masterKey) {
    console.error("[testlage] SNAJP_MASTER_API_KEY saknas; provperioden kan inte startas.");
    return fel(FEL.backend);
  }
  let testlage: Testlage & { provperiod_slut: string | null };
  try {
    const { proxyWithApiKey } = await import("@/app/api/snajp-support/_lib");
    const { readJsonBody } = await import("@/lib/http/json");
    const svar = await proxyWithApiKey(
      `/api/admin/tenants/${workspace.ss_tenant_id}/testlage/provperiod`,
      // Den inloggades användar-id, aldrig namn eller adress: backenden lägger
      // det i plattformsloggen och ärendet, så att det går att se vem som
      // startade provperioden. Mejlet till Snajp bär det inte.
      { method: "POST", body: JSON.stringify({ user_id: user.id }) },
      masterKey
    );
    if (!svar.ok) {
      console.error(`[testlage] backenden svarade ${svar.status} på provperiodens start`);
      return fel(FEL.backend);
    }
    const kropp = await readJsonBody<Testlage>(svar);
    if (!kropp) return fel(FEL.backend);
    testlage = kropp;
  } catch (error) {
    console.error("[testlage] provperioden kunde inte startas i backenden:", error);
    return fel(FEL.backend);
  }

  // 4. Arbetsytans provperiod och märkning. Faller den här är testläget ändå
  // lyft; en ny körning av åtgärden skriver samma datum (backenden svarar med
  // det sparade). Kunden får ett fel så att den gör om.
  if (testlage.provperiod_slut) {
    try {
      await sqlAsUser(user.id, "select public.starta_provperiod_for_testarbetsyta($1::date)", [
        testlage.provperiod_slut
      ]);
    } catch (error) {
      console.error("[testlage] arbetsytans provperiod kunde inte skrivas:", error);
      return fel(FEL.backend);
    }
  }

  // 5. Policylänken: nu börjar mejlen gå.
  await sokPolicylank(user.id, workspace.id);

  revalidatePath("/", "layout");
  return { success: true, testlage, provperiodSlut: testlage.provperiod_slut };
}
