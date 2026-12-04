"use client";

import { useEffect } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Sida } from "@/components/crm/app/Sida";
import { useRapporteratFel } from "@/components/Felrapportor";
import { FELBESKED, FELRUBRIK } from "@/lib/felrapport";
import { useLocale } from "@/lib/i18n";

/**
 * Felgränsen för CRM:ets vyer. Den ritas inuti skalet (app/(app)/layout.tsx), så
 * navigeringen står kvar och användaren kan gå vidare till en annan vy. Som
 * app/error.tsx återges inte felmeddelandet: det kan bära interna detaljer.
 * Felet skickas till Snajp när gränsen slår till (lib/felrapport.ts), med Nexts
 * opaka `digest`, och användaren får bara veta att supporten åtgärdar det.
 */
export default function CrmFel({ error, reset }: Readonly<{ error: Error & { digest?: string }; reset: () => void }>) {
  const { text } = useLocale();

  useEffect(() => {
    console.error("CRM error boundary caught:", error);
  }, [error]);
  useRapporteratFel(error);

  return (
    <Sida rubrik={text(FELRUBRIK)} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-4">
        <Banner
          status="error"
          container="card"
          title={text({ sv: "Vyn kunde inte visas", en: "The view could not be shown" })}
          description={`${text(FELBESKED)} ${text({ sv: "Prova igen, eller välj en annan vy i menyn.", en: "Try again, or pick another view in the menu." })}`}
          endContent={<Button size="sm" variant="primary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={reset} />}
        />
      </div>
    </Sida>
  );
}
