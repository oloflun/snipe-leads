"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Panelkort } from "@/components/crm/app/kit";
import { useSkaletsTema } from "@/components/crm/app/CrmRam";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Vaxelrad } from "@/components/crm/app/installningar/iris/delar";
import { useLocale } from "@/lib/i18n";

/**
 * Tema (steg 5.5, IN-123 och IN-124): ljust eller mörkt läge, och en provbit som
 * visar ytorna i det valda. Facit för beteendet: components/settings/TemaSettings.tsx.
 *
 * Växeln styr SAMMA sak som arbetsytemenyns Mörkt läge: skalets tema
 * (CrmRam.tsx: `useSkaletsTema`), som byter `<html data-theme>` direkt och skriver
 * cookien `snajp.tema` för nästa laddning. Inget eget läge bredvid, ingen
 * Spara-knapp, ingen serveråtgärd. Gäller den här webbläsaren, och det är bara
 * ett utseende: läsrollen och kundbesöket ändrar inget i kundens konto här.
 *
 * "Följer systemet" byggs inte: cookien bär bara ljust och mörkt (lib/tema.ts),
 * servern stämplar temat ur den i app/layout.tsx, och skalet får aldrig ge Astryx
 * `mode="system"` (då tas `data-theme` bort). Ett tredje läge kräver ändringar
 * utanför CRM:et.
 */
export function TemaSektion() {
  const { text } = useLocale();
  const skalet = useSkaletsTema();
  const morkt = skalet?.tema === "morkt";

  return (
    <Sektion>
      <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2">
        <Panelkort
          titel={text({ sv: "Utseende", en: "Appearance" })}
          fot={text({
            sv: "Samma val som Mörkt läge i arbetsytans meny. Gäller den här webbläsaren, och syns direkt.",
            en: "The same choice as Dark mode in the workspace menu. Applies to this browser, and shows right away."
          })}
        >
          <Vaxelrad
            etikett={text({ sv: "Mörkt läge", en: "Dark mode" })}
            beskrivning={morkt ? text({ sv: "Mörka ytor, ljus text.", en: "Dark surfaces, light text." }) : text({ sv: "Ljusa ytor, mörk text.", en: "Light surfaces, dark text." })}
            varde={morkt}
            onByt={(pa) => skalet?.valjTema(pa ? "morkt" : "ljust")}
            upptagen={false}
            skriv={{ far: skalet != null, skal: null }}
          />
        </Panelkort>

        {/* Provbiten (IN-124): rollerna bredvid varandra, där ett tema går sönder om accenten slutar synas mot papperet. */}
        <Panelkort titel={text({ sv: "Så ser ytorna ut", en: "How the surfaces look" })}>
          <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
            <div className="flex flex-col gap-0.5">
              <p className="text-[0.9375rem] font-medium text-ink">{text({ sv: "Brödtext på papper", en: "Body text on paper" })}</p>
              <p className="text-[0.875rem] leading-6 text-ink-muted">{text({ sv: "Dämpad text", en: "Muted text" })}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2" aria-hidden>
              <span className="rounded-[10px] bg-ink px-3 py-1.5 text-[0.8125rem] font-semibold text-paper">{text({ sv: "Primär knapp", en: "Primary button" })}</span>
              <Badge variant="yellow" label={text({ sv: "Accent", en: "Accent" })} />
              <Badge variant="green" label={text({ sv: "Klart", en: "Done" })} />
              <Badge variant="red" label={text({ sv: "Fel", en: "Error" })} />
            </div>
          </div>
        </Panelkort>
      </div>
    </Sektion>
  );
}
