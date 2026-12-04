"use client";

import { ButtonLink } from "@/components/ui";
import { useLocale } from "@/lib/i18n";

/**
 * 404-sidans text på besökarens språk.
 *
 * Sidan själv (app/not-found.tsx) är en serverkomponent: den läser vart länken
 * ska leda. Språkvalet bor i webbläsaren (lib/i18n.tsx), så texten ritas här.
 * Före 2026-12-01 stod sidan bara på svenska, också för den som valt engelska
 * (sett i genomgången av Leads-kundens väg i main).
 */
export function SidanFinnsInte({ start }: Readonly<{ start: string }>) {
  const { text } = useLocale();
  return (
    <main className="grid min-h-screen place-items-center bg-paper p-6">
      <div className="max-w-lg text-center">
        <h1 className="font-display text-[2.5rem] leading-tight tracking-[-0.02em]">
          {text({ sv: "Sidan finns inte", en: "Page not found" })}
        </h1>
        <p className="mt-4 text-[17px] leading-8 text-ink2">
          {text({
            sv: "Adressen kan ha ändrats eller skrivits fel. Länkarna i menyn leder alltid rätt.",
            en: "The address may have changed or been mistyped. The links in the menu always lead to the right place."
          })}
        </p>
        <div className="mt-8 flex justify-center">
          <ButtonLink href={start}>{text({ sv: "Till dashboard", en: "To the dashboard" })}</ButtonLink>
        </div>
      </div>
    </main>
  );
}
