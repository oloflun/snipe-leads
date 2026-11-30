import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { CrmForhandsvisning } from "@/app/forhandsvisning/crm/Forhandsvisning";
import { DemoBesok } from "@/components/demo/DemoBesok";
import { DEMO_BAS, PUBLIK_DEMOLAGE, gammalDemoadress, kandVy } from "@/lib/crm/forhandsvisning";
import { sektionForVag, sektionTillaten } from "@/lib/crm/installningar";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import { notFoundOnTenant } from "@/lib/tenants/server";
import "@/lib/fonts-rubrik";

/**
 * Den publika demon: hela Snajp att prova UTAN inloggning.
 *
 * Antons beställning 2026-11-30 (handoffen § 3): demon ÄR förhandsvisningens
 * sidor (app/forhandsvisning/crm), med samma påhittade bolag och samma
 * navigering, utan adminens delar. Här står därför ingen egen vy: sidan ger
 * förhandsvisningens komponent roten `/demo` och kundens nivå, och resten är
 * samma kod som `crm`-deployen visar.
 *
 * ## Regeln som gör den ofarlig, och som inte får brytas
 *
 * INGENTING här får sträcka sig efter en session eller databasen.
 *
 *  * Läget är en konstant (`PUBLIK_DEMOLAGE`): en kund, aldrig plattformsadmin,
 *    aldrig inloggad. `resolveDashboardState()` anropas inte.
 *  * Vyerna hämtar genom `fetch`, och komponenten svarar på anropen i
 *    webbläsaren med påhittad data. Ett anrop till appens API som inget svar
 *    fångar får 404 (`stoppasIForhandsvisning`), och går aldrig vidare till
 *    backenden med besökarens cookies.
 *  * Inget läge läses ur adressen: förhandsvisningens `?vy`, `?besok`, `?roll`,
 *    `?demo`, `?produkter` och `?tillagg` gäller inte här, och inte heller
 *    svarsfilernas testlägen.
 *  * Webbplatsbedömningen (hemlig, CLAUDE.md) finns inte i något svar här,
 *    och webbpoolens lista finns inte alls (svar/iris.ts, svar/listor.ts).
 *
 * Byter någon ut en av de raderna mot en riktig hämtning blir det här en
 * oautentiserad läcka. Därför står regeln i filen och inte i en handoff.
 *
 * ## De gamla adresserna
 *
 * Till och med 2026-11-30 var /demo arbetsytans vyer mot exempeldata
 * (/demo/leads, /demo/support …). Utskick och marknadssidor bär de länkarna, så
 * de leder vidare till samma sak i den nya demon (`gammalDemoadress`), med
 * besökstoken (`?besok=`) kvar. En adress som ingen känner till svarar 404.
 *
 * `notFoundOnTenant()` gör att sidan inte finns på en kunds egen domän.
 */

// Sidans sökmotortext, som Nexts `metadata`: renderas på servern utan besökarens språkval (INV-COPY-001 undantar den).
const TITEL = "Snajp · prova utan konto";
const BESKRIVNING = "Hela Snajp med påhittade bolag: leads, utkast, konversationer, kundtjänst och kundregister. Ingen inloggning, ingen kunddata."; // inte-copy

type Egenskaper = Readonly<{
  params: Promise<{ slug?: string[] }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}>;

/** Startsidan får indexeras. Undersidorna bär samma påhittade bolag och pekar på den. */
export async function generateMetadata({ params }: Egenskaper): Promise<Metadata> {
  const { slug = [] } = await params;
  return {
    title: TITEL,
    description: BESKRIVNING,
    alternates: { canonical: DEMO_BAS },
    ...(slug.length ? { robots: { index: false, follow: true } } : {})
  };
}

export default async function Page({ params, searchParams }: Egenskaper) {
  await notFoundOnTenant();
  const slug = ((await params).slug ?? []).map((d) => decodeURIComponent(d));
  const fraga = await searchParams;
  const ett = (nyckel: string) => {
    const v = fraga[nyckel];
    return Array.isArray(v) ? v[0] : v;
  };

  const gammal = gammalDemoadress(slug, ett("vy"));
  if (gammal) {
    // Besökstoken från en spårad demolänk (app/prova/[token]) följer med, så att besöket räknas.
    const besok = ett("besok");
    redirect(besok ? `${gammal}?besok=${encodeURIComponent(besok)}` : gammal);
  }

  const vy = slug.join("/") || "oversikt";
  const sektionFinns = (delar: string[]) => {
    const sektion = sektionForVag(delar);
    return sektion != null && sektionTillaten(sektion, PUBLIK_DEMOLAGE);
  };
  if (!kandVy(vy, sektionFinns)) notFound();

  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);
  return (
    <>
      <CrmForhandsvisning
        tema={tema}
        vy={vy}
        bas={DEMO_BAS}
        utanTillagg={false}
        lagen={{ kund: true, besok: false, lasare: false, demo: null, produkter: null, publik: true }}
      />
      {/* Besöket från en spårad demolänk i ett utskick (app/prova/[token]). */}
      <DemoBesok />
    </>
  );
}
