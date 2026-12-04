"use client";

import { Skeleton } from "@astryxdesign/core/Skeleton";
import { useLocale } from "@/lib/i18n";

/**
 * Medan en inställningssektion laddas: sektionens rubrik och ett kort i skelett,
 * inuti skalet (app/(app)/dashboard/installningar/layout.tsx), så att undermenyn står still.
 * Ersätter app/(app)/loading.tsx, vars tabellskelett inte är en inställningssida.
 */
export default function InstallningarLaddar() {
  const { text } = useLocale();
  return (
    <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar inställningarna", en: "Loading the settings" })} className="flex flex-col gap-3 px-4 pb-8 pt-4 sm:px-6 md:pt-5">
      <Skeleton width={200} height={22} radius="rounded" />
      <Skeleton width={320} height={16} radius="rounded" index={1} />
      <div className="pt-3">
        <Skeleton width="100%" height={180} radius={4} index={2} />
      </div>
    </div>
  );
}
