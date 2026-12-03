import {
  Handelsefilter,
  Handelselista
} from "@/components/admin/Handelselista";
import { listEvents, unwrap } from "@/lib/data/admin";
import { AdminVyhuvud } from "@/components/admin/AdminVyhuvud";
import { HandelseOversikt } from "@/components/admin/HandelseOversikt";
import { Panelrubrik } from "@/components/dashboard/OversiktPaneler";
import { panelKort } from "@/components/ui";
import { ADMIN } from "@/lib/admin/sprak";
import { cn } from "@/lib/utils";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

// Backenden ligger på Renders gratisnivå och tar upp till ~35 s att vakna.
// Utan detta dödar Vercel renderingen mitt i uppvakningen. Se app/admin/page.tsx.
export const maxDuration = 60;

/** Nivåerna filtret får skicka vidare. Allt annat behandlas som "alla". */
const NIVAER = new Set(["error", "warning", "info"]);

/** Fönstret översikten och listan räknar på. Backendens tak är 500. */
const HAMTA = 300;

/**
 * Notiscentret.
 *
 * Sidan hämtar och felhanterar; `components/admin/Handelselista.tsx` grupperar,
 * tolkar och renderar. Samma delning som Översikten, och av samma två skäl:
 * grupperings- och tolkningslogiken går att läsa utan JSX omkring sig, och
 * vyn kan vara en klientkomponent så att språkväxlaren når hela sidan.
 */
export default async function Page({
  searchParams
}: Readonly<{ searchParams: Promise<Record<string, string | undefined>> }>) {
  const params = await searchParams;
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm("/admin/handelser", params);
  // Vitlista och inte rå genomsläppning: `level` går rakt in i en query mot
  // backenden, och en parameter som kommer ur URL:en ska inte kunna vara vad
  // som helst bara för att den råkar tolkas snällt i andra änden.
  const niva = NIVAER.has(params.level ?? "") ? (params.level as string) : "";
  const { data, error } = unwrap(
    await listEvents(niva ? `?level=${niva}&limit=${HAMTA}` : `?limit=${HAMTA}`)
  );

  if (error) {
    return (
      <div>
        <AdminVyhuvud grupp="logg" />
        <p role="alert" className="mt-8 max-w-[70ch] break-words text-[15px] text-danger">
          {error}
        </p>
      </div>
    );
  }

  return (
    <div>
      <AdminVyhuvud grupp="logg" />
      <HandelseOversikt events={data ?? []} niva={niva} />
      <section aria-labelledby="handelser-lista" className={cn(panelKort, "mt-4 min-w-0")}>
        <Panelrubrik id="handelser-lista" titel={ADMIN.handelser} under={ADMIN.handelserIngress} />
        <Handelsefilter niva={niva} />
        <Handelselista events={data ?? []} niva={niva} />
      </section>
    </div>
  );
}
