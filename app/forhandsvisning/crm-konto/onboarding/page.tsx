import { OnboardingForhand } from "../Forhandsvisning";
import { ett, lasTema, type Fraga } from "../tema";
// Samma förifyllning som dagens /onboarding (server-only, därför här och inte i klienten).
import { SMAFORETAG, STANDARDROLLER, roststartpunkt } from "@/lib/snajp/standard";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/**
 * Onboardingen i CRM:ets form, med påhittade svar (steg 5.17). Lägen i adressen:
 * `?steg=1` till `?steg=6`, `?fel=1` (stegets fel), `?ifyllt=1` (påhittade uppgifter),
 * `?test=1` (testarbetsyta), `?paket=support|leads|duo`, `?lage=sparar` och
 * `?lage=serverfel` (sista steget), och `?tema=morkt`.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  const fraga = await searchParams;
  return (
    <OnboardingForhand
      tema={await lasTema(fraga)}
      steg={ett(fraga, "steg")}
      fel={ett(fraga, "fel") === "1"}
      ifyllt={ett(fraga, "ifyllt") === "1"}
      test={ett(fraga, "test") === "1"}
      lage={ett(fraga, "lage")}
      paket={ett(fraga, "paket")}
      standardMalgrupp={{ roller: STANDARDROLLER, anstallda: SMAFORETAG }}
      standardRost={roststartpunkt()}
    />
  );
}
