"use client";

import { useEffect } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { useRapporteratFel } from "@/components/Felrapportor";
import { FELBESKED } from "@/lib/felrapport";
import { useLocale } from "@/lib/i18n";

/**
 * Felgränsen för en inställningssektion. Den ritas inuti skalet
 * (app/(app)/dashboard/installningar/layout.tsx), så att undermenyn står kvar och användaren
 * kan gå till en annan sektion; app/(app)/error.tsx hade ersatt hela skalet. Som
 * den återges inte felmeddelandet: felet skickas till Snajp med Nexts opaka
 * `digest` (lib/felrapport.ts), och användaren får veta att supporten åtgärdar det.
 */
export default function InstallningarFel({ error, reset }: Readonly<{ error: Error & { digest?: string }; reset: () => void }>) {
  const { text } = useLocale();

  useEffect(() => {
    console.error("CRM settings error boundary caught:", error);
  }, [error]);
  useRapporteratFel(error);

  return (
    <div className="flex flex-col gap-4 px-4 pb-8 pt-4 sm:px-6 md:pt-5">
      <Banner
        status="error"
        container="card"
        title={text({ sv: "Sektionen kunde inte visas", en: "The section could not be shown" })}
        description={`${text(FELBESKED)} ${text({ sv: "Prova igen, eller välj en annan sektion i menyn.", en: "Try again, or pick another section in the menu." })}`}
        endContent={<Button size="sm" variant="primary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={reset} />}
      />
    </div>
  );
}
