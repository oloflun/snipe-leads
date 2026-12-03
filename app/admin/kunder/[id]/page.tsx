import Link from "next/link";

import { AdminText } from "@/components/admin/AdminText";
import { Avstangning } from "@/components/admin/Avstangning";
import { KonverteraTestkund } from "@/components/admin/KonverteraTestkund";
import { Kundprofil } from "@/components/admin/Kundprofil";
import { Tillaggsvaljare } from "@/components/admin/Tillaggsvaljare";
import { Ytavaljare } from "@/components/admin/Ytavaljare";
import { KundHuvud } from "@/components/admin/KundHuvud";
import { chip, chipAktiv, chipInaktiv, chiplista } from "@/components/ui";
import { hamtaKundprofil } from "@/lib/actions/agentinstruktioner";
import { hamtaTillagg } from "@/lib/actions/tillagg";
import { hamtaYta } from "@/lib/actions/yta";
import { crmForKunder } from "@/lib/vaxling";
import { listTenants, unwrap } from "@/lib/data/admin";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

/**
 * En enskild kunds agentprofil.
 *
 * Statiskt segment under `kunder/`, alltså före `app/admin/[...slug]` — samma
 * mönster som `app/admin/installningar`. Grinden är `app/admin/layout.tsx`
 * (notFound för den som inte är plattformsadmin), och server-actionerna
 * kontrollerar dessutom själva: en action är en POST-endpoint med ett eget id,
 * och att den bara anropas från den här sidan är ett antagande om klienten.
 *
 * Adressen bär tenantens UUID och inte sluggen. Backendens profil-endpoint
 * scopar på tenant_id, och att översätta slug -> id i en yta som skriver
 * betyder ett uppslag till som kan peka fel kund.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{
  params: Promise<{ id: string }>;
  searchParams: Promise<{ agent?: string }>;
}>) {
  const { id } = await params;
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm(`/admin/kunder/${encodeURIComponent(id)}`, await searchParams);
  const { agent } = await searchParams;
  const agentType = agent === "leads" ? "leads" : "support";
  // Parallellt, inte i följd: profilen är ett master-nyckelanrop över HTTP
  // till snajp-support och tilläggen en databasrundtur, och de vet inget om
  // varandra. Sekventiellt lade de sina latenser på varandra i en sida som
  // redan bär maxDuration = 60.
  // Kundlistan hämtas alltid, inte bara för testkund-flytten: avstängningen
  // längst ned behöver radens aktiv-läge, trialdatum och avtalsstatus, och
  // de bor i list_tenants_with_stats — profil-endpointen bär dem inte.
  // Växlingen (steg 6.1, X-13): läget läses bara när CRM_FOR_KUNDER=1, och
  // växeln visas bara då. Med flaggan av är sidan som förut.
  const vaxling = crmForKunder();
  const [{ profil, error }, tillagg, tenantsSvar, yta] = await Promise.all([
    hamtaKundprofil(id, agentType),
    hamtaTillagg(id),
    listTenants(),
    vaxling ? hamtaYta(id) : Promise.resolve(null)
  ]);
  const rad = unwrap(tenantsSvar).data?.find((t) => t.id === id);

  if (error || !profil) {
    return (
      <div>
        <h1 className="font-display text-4xl tracking-[-0.03em]">
          <AdminText n="kundprofilRubrik" />
        </h1>
        <p role="alert" className="mt-6 max-w-[70ch] break-words text-[0.9375rem] text-danger">
          {error ?? <AdminText n="kundSaknas" />}
        </p>
        <Link href="/admin/kunder" className="mt-6 inline-block text-[0.9375rem] underline underline-offset-4">
          <AdminText n="tillbakaKundlistan" />
        </Link>

        {/* Tilläggen står kvar även när agentprofilen inte gick att hämta.
            De läses ur databasen, inte ur backenden, och adressen bär redan
            tenant-id:t. Förut försvann hela Tillägg-sektionen med profilen —
            en sovande backend gjorde alltså tilläggen omöjliga att slå på. */}
        <div className="mt-14">
          <Tillaggsvaljare
            tenantId={id}
            initialaAddons={tillagg.addons ?? []}
            lasfel={tillagg.error}
            migrationSaknas={tillagg.migrationSaknas}
          />
        </div>
      </div>
    );
  }

  return (
    <div>
      <KundHuvud id={profil.tenant.id} namn={profil.tenant.name} slug={profil.tenant.slug} />

      {/* Två agenter, två profiler. Samma kund kan behöva olika instruktioner för
          kundtjänst och för utskick, och agent_configs är nycklad på båda.
          Chips och inte en andra flikrad: valet filtrerar vyn ovanför. */}
      <div className={`mt-5 ${chiplista}`}>
        {(["support", "leads"] as const).map((typ) => (
          <Link
            key={typ}
            href={`/admin/kunder/${profil.tenant.id}?agent=${typ}`}
            aria-current={agentType === typ ? "page" : undefined}
            className={`${chip} ${agentType === typ ? chipAktiv : chipInaktiv}`}
          >
            <AdminText n={typ === "support" ? "railKundtjanst" : "leads"} />
          </Link>
        ))}
      </div>

      <p className="mt-3 max-w-[70ch] text-[0.875rem] leading-6 text-ink-muted">
        <AdminText n="kundprofilIngress" />
      </p>

      <div className="mt-8">
        <Kundprofil profil={profil} />
      </div>

      {/* Tilläggen står EFTER agentprofilen och före befordran: profilen är
          det som formar agentens svar, tilläggen är vad agenten får göra —
          och befordran flyttar hela kunden. Ordningen är från innehåll till
          omfattning till flytt.

          Läsfelet skickas ned i stället för att fälla sidan: en trasig
          tilläggsläsning ska inte dölja instruktionerna ovanför, som är
          sidans huvudsak. */}
      <div className="mt-14">
        <Tillaggsvaljare
          tenantId={profil.tenant.id}
          initialaAddons={tillagg.addons ?? []}
          lasfel={tillagg.error}
          migrationSaknas={tillagg.migrationSaknas}
        />
      </div>

      {yta ? (
        <div className="mt-14">
          <Ytavaljare tenantId={profil.tenant.id} initial={yta.yta ?? "klassisk"} lasfel={yta.fel} />
        </div>
      ) : null}

      {profil.tenant.slug?.startsWith("testkund-") ? (
        <KonverteraTestkund
          fran={profil.tenant.slug}
          mal={
            unwrap(tenantsSvar)
              .data?.filter((t) => t.slug && !t.slug.startsWith("testkund-"))
              .map((t) => ({ slug: t.slug as string, name: t.name })) ?? []
          }
        />
      ) : null}

      {/* Sist på sidan, efter innehåll, omfattning och flytt: avstängningen
          gäller HELA kontot och är den manuella trial-konverteringen. Rendera
          bara när raden gick att läsa — utan aktiv-läget vore knappen en
          gissning om vilket håll den slår åt. */}
      {rad ? (
        <Avstangning
          tenantId={id}
          namn={profil.tenant.name}
          aktiv={rad.active !== false}
          trialSlut={rad.trial_slut ?? null}
          avtalSignerat={rad.avtal_signerat ?? null}
        />
      ) : null}
    </div>
  );
}
