import { notFound, redirect } from "next/navigation";
import { InstallningarVy } from "@/components/crm/app/installningar/InstallningarVy";
import { getPlatformAdmin, getPlatformAdminUtanTvafaktorkrav } from "@/lib/auth/admin";
import { far } from "@/lib/auth/roller";
import { APPENS_BAS } from "@/lib/crm/adress";
import { forstaSektionen, harSektionensProdukt, sektionForVag, sektionsalias, sektionsvag } from "@/lib/crm/installningar";
import { plattformsvy } from "@/lib/crm/plattformen";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Inställningarna (steg 5.1): EN sida för alla sektioner, `/dashboard/installningar/<sektion>`,
 * som dagens `/settings/[[...slug]]` (IN-001). Grinden sitter här, på servern,
 * som i dagens `SettingsSection`: att en sektion inte står i menyn hindrar ingen
 * från att skriva adressen. En sektion man inte får öppna ger samma svar som en
 * som inte finns, 404, och det gäller också en sektion som inte är byggd än.
 *
 * Inloggningen, onboardingen och plattformsadminens grind för hela CRM:et sitter
 * i app/(app)/layout.tsx (IN-003). Skalet med undermenyn ritas av
 * app/(app)/dashboard/installningar/layout.tsx, så att loading.tsx och error.tsx här bredvid
 * bara byter sektionens yta och menyn står kvar. `resolveDashboardState()` är cachad per request,
 * så layouten och sidan läser samma läge.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ sektion?: string[] }>; searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const { sektion: delar = [] } = await params;
  // `/dashboard/installningar` öppnar Företaget, som `/settings` gjorde; en säljare och en
  // läsare, som inte ser Företaget (planen P11), den första sektion de får öppna.
  if (delar.length === 0) redirect(sektionsvag(APPENS_BAS, forstaSektionen(await resolveDashboardState())));

  // En sektion som bytt adress (Inkorgar står på sidan Mejl sedan P2): den gamla adressen leder
  // till den nya, med frågeparametrarna kvar och ankaret där innehållet står. Grinden nedan
  // prövar sedan den nya sektionen som vanligt.
  const alias = sektionsalias(delar);
  if (alias) {
    const fraga = new URLSearchParams();
    for (const [k, v] of Object.entries(await searchParams)) {
      for (const x of Array.isArray(v) ? v : v != null ? [v] : []) fraga.append(k, x);
    }
    const svans = fraga.toString();
    redirect(`${sektionsvag(APPENS_BAS, alias.nyckel)}${svans ? `?${svans}` : ""}#${alias.ankare}`);
  }

  // Nycklarna är rena ASCII-ord: en adress med något annat matchar ingen och ger 404.
  const sektion = sektionForVag(delar);
  if (!sektion || !sektion.byggd) notFound();
  // Vilande sektion (Kanaler, Antons ord 2026-12-07): står i menyn som Kommer snart och öppnas inte.
  if (sektion.kommerSnart) redirect(sektionsvag(APPENS_BAS, forstaSektionen(await resolveDashboardState())));

  const state = await resolveDashboardState();

  // Plattformens sektioner (IN-008) före produkten: de har ingen produkt, och en
  // kund som gissar adressen ska mötas av 404. Tvåstegsverifieringen grindas på
  // `platform_admins` utan tvåfaktorkravet, så att inrullningen går att nå.
  // Klienten får svaret för Tvåstegsverifieringen som prop: dess `isPlatformAdmin` räknas
  // med tvåfaktorkravet och skulle annars stänga sektionen igen (lib/crm/installningar.ts).
  //
  // Steg 5.6: dessutom bara i adminens egen vy. Ett kundbesök (`impersonation`), adminens
  // demovy och en läsroll möter samma 404 som en kund, fast `getPlatformAdmin()` svarar
  // för adminen även då (lib/crm/plattformen.ts: `plattformsvy`). Menyn döljer posten
  // med samma villkor, men det är hövlighet: grinden är den här raden.
  let adminUtanTvafaktorkrav = false;
  if (sektion.adminOnly) {
    const admin = sektion.utanTvafaktorkrav ? await getPlatformAdminUtanTvafaktorkrav() : await getPlatformAdmin();
    if (!admin || !plattformsvy(state)) notFound();
    adminUtanTvafaktorkrav = sektion.utanTvafaktorkrav === true;
  }
  // Produkten och tillägget (IN-007): en sektion arbetsytan inte har finns inte.
  if (!harSektionensProdukt(sektion, state.products)) notFound();
  if (sektion.tillagg && !state.addons.includes(sektion.tillagg)) notFound();
  // Team listar arbetsytans riktiga medlemsadresser och visas aldrig i demovyn (IN-009).
  if (sektion.doldIDemo && state.vy === "demo") notFound();
  // Planen P11: en sektion som hör till en handling i rolltabellen (Team) öppnas bara
  // när rollen i den egna arbetsytan får den. Serveråtgärderna prövar samma sak.
  if (sektion.handling && state.roll && !far(state.roll, sektion.handling)) notFound();

  return <InstallningarVy sektion={sektion.nyckel} adminUtanTvafaktorkrav={adminUtanTvafaktorkrav} />;
}
