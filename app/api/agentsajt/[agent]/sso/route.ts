import { NextResponse, type NextRequest } from "next/server";
import { AGENTSAJTER, arAgentSajt, externUrlFor } from "@/lib/agentsajt";
import { besoksgrans, type Atkomstsvar } from "@/lib/agentsajt-besok";
import { skapaBokforingsBiljett } from "@/lib/bokforing/sso";
import { resolveDashboardState } from "@/lib/data/dashboard";
import { loggaOmKundbesok } from "@/lib/snajp/kundbesoksloggDb";
import { omfangsrubriker } from "@/lib/snajp/omfangsrubriker";
import { supportatkomstKravs } from "@/lib/snajp/supportatkomst";
import { requireSnajpTenant, SnajpTenantError } from "@/lib/snajp/tenant";

/**
 * "Kör Agent"-knapparna pekar hit — EN route för alla agentsajter, styrd av
 * registret i lib/agentsajt.ts. Biljetten skapas VID KLICKET: den lever i
 * 60 sekunder, så en biljett bakad in i sidan hade varit död för kunden som
 * läser en stund innan den klickar. Formatet är detsamma för alla sajter
 * (lib/bokforing/sso.ts — namnet är historiskt, bokföringen var först).
 *
 * Grinden är bokföringsproxyns: 404 utan inloggning eller utan agentens
 * produkt — ett 403 hade bekräftat att ytan finns. Utan tenantnyckel eller
 * SSO-hemlighet skickas kunden till sajten UTAN biljett och möter dess
 * inloggningssida: sämre, men aldrig fel data.
 */

export const runtime = "nodejs";

/** Rollerna som får biljetten till en agentsajt. */
function agentsajtensRoll(roll: string): boolean {
  return roll === "agare" || roll === "admin";
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ agent: string }> }
) {
  const { agent } = await params;
  const { products, signedIn, workspaceName } = await resolveDashboardState();
  if (!arAgentSajt(agent)) {
    return NextResponse.json({ error: "Hittades inte." }, { status: 404 });
  }
  const externUrl = externUrlFor(agent);
  if (!externUrl || !signedIn || !products.includes(AGENTSAJTER[agent].produkt)) {
    return NextResponse.json({ error: "Hittades inte." }, { status: 404 });
  }

  let mal = externUrl;
  const hemlighet = process.env.AGENTSAJT_SSO_SECRET ?? process.env.BOKFORING_SSO_SECRET;
  const backend = process.env.SNAJP_SUPPORT_URL;
  if (hemlighet && backend) {
    try {
      const tenant = await requireSnajpTenant();
      // Bara ägare och admin får biljetten: support-webb-portalen har ingen
      // rollmodell (en biljett ger full redigeringsrätt och hela kundens
      // data där), så en läsare hade kunnat skriva bakvägen och en säljare
      // hade sett mer än sin insyn (planen P11). Journalen och inkorgen
      // finns i huvudappens ytor, som följer rollen.
      if (!agentsajtensRoll(tenant.omfang.roll)) {
        return NextResponse.json({ error: "Hittades inte." }, { status: 404 });
      }
      // Under ett kundbesök får adminen en biljett med kundens nyckel till agentsajten,
      // märkt som besök och med ett slut (granskningen av P10 2026-12-06, fynd 1b):
      // portalen läser då bara, och sessionen lever högst till supportåtkomstens slut
      // (lib/agentsajt-besok.ts). Utan gällande åtkomst och med tvånget på ges ingen
      // biljett. Själva överlämningen blir en rad i kundens åtkomstlogg (steg 7).
      let besok: { v: true; t: number } | null = null;
      if (tenant.impersonerar) {
        const till = besoksgrans({
          atkomst: await lasAtkomst(backend, tenant),
          kravsWebb: supportatkomstKravs(),
          nu: Date.now()
        });
        if (till === null) return NextResponse.redirect(externUrl, 303);
        besok = { v: true, t: till };
        await loggaOmKundbesok(tenant, "GET", `/agentsajt/${agent}`);
      }
      const biljett = skapaBokforingsBiljett(
        {
          k: tenant.apiKey,
          b: backend.replace(/\/$/, ""),
          s: tenant.slug,
          n: workspaceName || tenant.slug,
          ...(besok ?? {})
        },
        hemlighet
      );
      mal = `${externUrl}/sso?b=${biljett}`;
    } catch (error) {
      if (!(error instanceof SnajpTenantError)) throw error;
      // Arbetsyta utan nyckel: rak länk, sajtens inloggning tar emot.
    }
  }

  // 303 och inte 307: målet ska alltid hämtas med GET, och webbläsaren ska
  // inte cacha ett hopp vars biljett är färskvara.
  return NextResponse.redirect(mal, 303);
}

/**
 * Kundens supportåtkomst ur backenden, med kundens egen nyckel och användarens
 * omfång (INV-SEC-021; ett kundbesök bär ägarens). `null` när svaret
 * inte går att läsa: besoksgrans ger då ingen biljett med tvånget på.
 */
async function lasAtkomst(
  backend: string,
  tenant: Parameters<typeof omfangsrubriker>[0] & { apiKey: string }
): Promise<Atkomstsvar | null> {
  try {
    const svar = await fetch(`${backend.replace(/\/$/, "")}/api/sakerhet/supportatkomst`, {
      headers: { "X-API-Key": tenant.apiKey, ...omfangsrubriker(tenant) },
      cache: "no-store",
      signal: AbortSignal.timeout(5_000)
    });
    // En otolkbar kropp blir null, precis som ett nätfel.
    return svar.ok ? ((await svar.json().catch(() => null)) as Atkomstsvar | null) : null;
  } catch {
    return null;
  }
}
