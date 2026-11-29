"use client";

import { useEffect } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { useLocale } from "@/lib/i18n";

/**
 * Felgränsen för en inställningssektion. Den ritas inuti skalet
 * (app/crm/installningar/layout.tsx), så att undermenyn står kvar och användaren
 * kan gå till en annan sektion; app/crm/error.tsx hade ersatt hela skalet. Som
 * den återges inte felmeddelandet, bara Nexts opaka `digest`.
 */
export default function InstallningarFel({ error, reset }: Readonly<{ error: Error & { digest?: string }; reset: () => void }>) {
  const { text } = useLocale();

  useEffect(() => {
    console.error("CRM settings error boundary caught:", error);
  }, [error]);

  return (
    <div className="flex flex-col gap-4 px-4 pb-8 pt-4 sm:px-6 md:pt-5">
      <Banner
        status="error"
        container="card"
        title={text({ sv: "Sektionen kunde inte visas", en: "The section could not be shown" })}
        description={text({
          sv: "Felet är loggat på vår sida. Prova igen, eller välj en annan sektion i menyn. Hjälper inte det, mejla kontakt@snajp.se.",
          en: "The error has been logged on our side. Try again, or pick another section in the menu. If that does not help, email kontakt@snajp.se."
        })}
        endContent={<Button size="sm" variant="primary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={reset} />}
      />
      {error.digest ? (
        <p className="text-[0.8125rem] text-ink-muted">
          {text({ sv: "Felkod", en: "Error code" })} <code className="crm-kod">{error.digest}</code>
        </p>
      ) : null}
    </div>
  );
}
