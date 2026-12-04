import { OnboardingWizard } from "@/components/auth/OnboardingWizard";
import { auth } from "@/lib/auth";
import { redirectIfOnboarded } from "@/lib/auth/onboarding-gate";
// Målgruppsstegets förifyllning — samma tal och roller som standardinställningarna
// skriver när steget saknas. Modulen är server-only, därför props och inte import
// i klienten.
import { SMAFORETAG, STANDARDROLLER, roststartpunkt } from "@/lib/snajp/standard";
// Förladdar Fraunces på den här sidan (lib/fonts-rubrik.ts säger varför).
import "@/lib/fonts-rubrik";

/**
 * Dagens onboarding, med och utan nödbromsen. Anton 2026-12-03, om onboardingen i det
 * nya gränssnittets form: "Behåll det befintliga, rena onboardingflödets utseende och
 * lägg ändringarna om testkontot där istället för att göra om det helt". Valet mellan
 * provperioden och testläget ligger därför i OnboardingWizard (steg 7 C), och kan
 * förifyllas med `?vag=testa` eller `?vag=provperiod` (lib/crm/registrering.ts).
 */
export default async function Page() {
  // Den som redan är klar ska inte fastna här. Kontrollen låg i proxyn och
  // läste ett sessionsanspråk; nu läses den färskt.
  await redirectIfOnboarded();

  // Kontots namn och adress förifyller kontaktpersonssteget: den som
  // registrerar sig ÄR oftast kontaktpersonen, och ett förifyllt SANT värde
  // är motsatsen till det gamla formulärets påhittade defaultar.
  const session = await auth();

  return (
    <main className="min-h-screen bg-paper text-ink">
      <div className="mx-auto max-w-[1480px] px-6 py-10 md:px-8">
        <OnboardingWizard
          epost={session?.user?.email ?? null}
          namn={session?.user?.name ?? null}
          standardMalgrupp={{ roller: STANDARDROLLER, anstallda: SMAFORETAG }}
          standardRost={roststartpunkt()}
        />
      </div>
    </main>
  );
}
