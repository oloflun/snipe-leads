"use client";

import { useMemo } from "react";
import { Forhandsgranskning } from "@/components/crm/app/Forhandsgranskning";
import { useIrisKonfig } from "@/components/crm/app/installningar/iris/delar";
import { onskemalAnrop } from "@/lib/crm/onskemal";
import { useLocale } from "@/lib/i18n";

/**
 * Era önskemål till Iris (IN-108): kundens egna ord, förhandsgranskade innan de
 * sparas, med versionerna och återställning. Mönstret är `Forhandsgranskning`.
 * Facit för beteendet: components/settings/AgentOnskemal.tsx med `agent="leads"`.
 */
export function OnskemalSektion() {
  const { text } = useLocale();
  const { skriv } = useIrisKonfig();
  const anrop = useMemo(() => onskemalAnrop("leads"), []);
  return (
    <div className="pt-2">
      <Forhandsgranskning
        anrop={anrop}
        id="iris-onskemal"
        titel={text({ sv: "Era önskemål till Iris", en: "Your instructions to Iris" })}
        om={text({
          sv: "Skriv vad Iris ska göra annorlunda. Önskemålen styr ton och fokus, inte reglerna för vad Iris får påstå. Högst tio ändringar per dygn.",
          en: "Write what Iris should do differently. Your instructions steer tone and focus, not the rules on what Iris may claim. At most ten changes a day."
        })}
        nuEtikett={text({ sv: "Det Iris läser nu", en: "What Iris reads now" })}
        osparatNamn={{ sv: "önskemålen till Iris", en: "the instructions to Iris" }}
        skrivratt={skriv}
      />
    </div>
  );
}
