import { AdminText } from "@/components/admin/AdminText";
import { Portfoljvy } from "@/components/admin/Portfoljvy";
import { Sidhuvud } from "@/components/ui";
import { berikaAlla } from "@/lib/admin/exempeldata";
import { listTenants, unwrap } from "@/lib/data/admin";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Sidan är en server-komponent som hämtar från Snajp-Support-backenden, och
 * den ligger på Renders gratisnivå: efter 15 minuters inaktivitet somnar den
 * och tar upp till ~35 sekunder att vakna (uppmätt 33,7 s 2026-08-17).
 *
 * Vercels standardtak är kortare än så. Utan den här raden dödas renderingen
 * mitt i uppvakningen, och adminvyn ser trasig ut just när den öppnas första
 * gången på morgonen — alltså nästan varje gång den faktiskt används.
 *
 * `route.ts`-filerna under app/api/ har redan raden och bevakas av
 * INV-API-001. Sidor omfattades inte, vilket är precis varför den här saknades.
 */
export const maxDuration = 60;

/**
 * Kundöversikten. Hela portföljen på en skärm: först de kunder som kräver en
 * åtgärd, sedan intäkt, uppskattad kostnad och marginal, sist övriga kunder.
 *
 * Sidan hämtar och felhanterar; Portfoljvy räknar och renderar. Delningen gör
 * att hälsologiken i lib/admin/halsa.ts går att testa utan att rendera något.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm("/admin", await searchParams);
  const { data, error } = unwrap(await listTenants());

  if (error) {
    return (
      <div>
        <Sidhuvud title={<AdminText n="oversiktRubrik" />} />
        <p role="alert" className="mt-8 max-w-[70ch] break-words text-[0.9375rem] text-danger">
          {error}
        </p>
      </div>
    );
  }

  // Klockan läses HÄR, en gång, och skickas ned. `new Date()` i en
  // klientkomponent ger besökarens klocka vid hydreringen och serverns vid
  // SSR — två olika svar på samma fråga, alltså en hydreringskrock i varje rad
  // vars dagräkning råkar ligga på en dygnsgräns. En force-dynamic server
  // component får läsa klockan; klientkomponenten får talet.
  const nu = new Date();
  return <Portfoljvy tenants={berikaAlla(data ?? [], nu)} nu={nu.getTime()} />;
}
