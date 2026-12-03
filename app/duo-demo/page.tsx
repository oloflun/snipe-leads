import { redirect } from "next/navigation";
import { adressForProdukt } from "@/lib/demo/produkt";
import { notFoundOnTenant } from "@/lib/tenants/server";

/**
 * Duo-ytan: båda agenterna i samma vy, utan inloggning.
 *
 * Till och med 2026-12-03 var sidan dagens översikt (`StartView` med `demo`)
 * för en påhittad arbetsyta. Antons beslut 2026-12-03 (docs/BESLUT.md, svar 4):
 * "CRM:ets totala översikt". Den finns redan i den publika demon, med samma
 * påhittade data och samma regel (ingen session, ingen databas, inget riktigt
 * anrop, ingen webbplatsbedömning; se app/demo/[[...slug]]/page.tsx), så
 * adressen leder dit med båda produkterna i stället för att bära en egen kopia.
 * Bara Leads eller bara Support: `/demo?produkt=leads` och `/demo?produkt=support`.
 *
 * Omdirigeringen står i sidan och inte i proxyn, och den läser ingenting ur
 * adressen. `notFoundOnTenant()` gör att sidan inte finns på en kunds egen
 * domän, som förut.
 */
export const metadata = {
  title: "Snajp Duo · båda agenterna i samma vy",
  robots: { index: false, follow: true }
};

export default async function Page() {
  await notFoundOnTenant();
  redirect(adressForProdukt("duo", []) ?? "/demo");
}
