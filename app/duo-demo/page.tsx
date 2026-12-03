import { redirect } from "next/navigation";
import { DEMO_BAS } from "@/lib/crm/forhandsvisning";
import { TOKEN } from "@/lib/demo/provalank";
import { notFoundOnTenant } from "@/lib/tenants/server";

/**
 * Duo-ytan: båda agenterna i samma vy, utan inloggning.
 *
 * Till och med 2026-12-03 var sidan dagens översikt (`StartView` med `demo`)
 * för en påhittad arbetsyta. Antons beslut 2026-12-03 (docs/BESLUT.md, svar 4):
 * "CRM:ets totala översikt". Den finns redan i den publika demon, med samma
 * påhittade data och samma regel (ingen session, ingen databas, inget riktigt
 * anrop, ingen webbplatsbedömning; se app/demo/[[...slug]]/page.tsx), så
 * adressen leder dit i stället för att bära en egen kopia. Demon har alltid båda
 * produkterna (steg 7 D): ett val av en enda produkt finns inte längre.
 *
 * Omdirigeringen står i sidan och inte i proxyn, och den läser ingenting ur
 * adressen utom besökstoken (`?besok=`) från en spårad demolänk, som följer
 * med så att besöket räknas (app/prova/[token], docs/crm/SPARAD-LANK.md).
 * `notFoundOnTenant()` gör att sidan inte finns på en kunds egen domän, som förut.
 */
export const metadata = {
  title: "Snajp Duo · båda agenterna i samma vy",
  robots: { index: false, follow: true }
};

export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  await notFoundOnTenant();
  const varde = (await searchParams).besok;
  const besok = Array.isArray(varde) ? varde[0] : varde;
  if (besok && TOKEN.test(besok)) redirect(`${DEMO_BAS}?besok=${encodeURIComponent(besok)}`);
  redirect(DEMO_BAS);
}
