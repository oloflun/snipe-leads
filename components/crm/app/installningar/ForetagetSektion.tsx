"use client";

import { Building2, FileText, Package } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Panelkort, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { UtskicksuppgifterKort } from "@/components/crm/app/installningar/UtskicksuppgifterKort";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { uppraknat } from "@/lib/crm/felkoder";
import { useLocale, type Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";
import { sektionsvag } from "@/lib/crm/installningar";

/** Produkternas namn som de heter i CRM:ets sidofält (lib/crm/navigering.ts: KATEGORIER). */
const PRODUKTNAMN: Record<ProductKey, Localized> = {
  leads: { sv: "Leads", en: "Leads" },
  support: { sv: "Support", en: "Support" },
  bookkeeping: { sv: "Kvitton", en: "Receipts" }
};

/**
 * Företaget (steg 5.1, IN-012): arbetsytans namn, paketet och vägen till
 * bolagsuppgifterna. Facit för beteendet: `CompanySettings` i
 * components/WorkspaceViews.tsx.
 *
 * Sedan P1 Redo att skicka (planen 2026-12-04) bär sidan också kortet
 * Uppgifter i utskicken (UtskicksuppgifterKort.tsx): företagsnamnet, org.nr,
 * postadressen och policylänken som foten under varje leadsmejl visar. De
 * fanns förut bara i adminens kundregister, och sändspärren stoppade utskick
 * på fält kunden inte kunde nå. Arbetsytans kort äger fortfarande inga fält.
 *
 * Tre medvetna avvikelser från facit (redovisade i steg 5.1:s rättning, Anton bör
 * känna till dem):
 * - Paketet heter som i CRM:ets sidofält: Support i stället för Kundtjänst, och
 *   Kvitton för `bookkeeping`, som facit felaktigt visar som Kundtjänst.
 * - En produkt utan namn här visas inte. Facit visar varje produkt som inte är
 *   `leads` som Kundtjänst; `ProductKey` har i dag bara de tre namngivna.
 * - Uppstarten skriver kundens uppgifter, så länken är avstängd med skälet för
 *   läsrollen och under ett kundbesök (`useSkrivratt`). I dagens app är den
 *   öppen för alla.
 */
export function ForetagetSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { workspaceName, products, isDemo } = useDashboard();
  const skriv = useSkrivratt();
  const smal = useSmal();
  const ikon = (i: typeof Building2) => <Icon icon={i} size="sm" color="inherit" />;
  // En produkt utan namn här (en ny produkt före sitt namn) visas inte, i stället för att visas som en annan.
  const paket = products.filter((p) => PRODUKTNAMN[p]).map((p) => text(PRODUKTNAMN[p]));

  return (
    <Sektion>
      {/* Två i bredd först från 1360: mellan 1024 och 1360 delar inställningsmenyn
          bredden, och Arbetsytans etikettkolumn klämde då värdena till en bokstav per rad. */}
      <div className="grid grid-cols-1 items-start gap-4 pt-2 min-[1360px]:grid-cols-2">
        {/* Varje kort i ett eget omslag: Panelkortets höjd är 100 procent, och hos ett rutnätsbarn
            räknas den mot radens höjd. Utan omslaget sträcktes Arbetsytan till det högre kortets höjd. */}
        <div className="min-w-0">
          <Panelkort
            titel={text({ sv: "Arbetsytan", en: "The workspace" })}
            fot={text({
              sv: "Arbetsytans namn och paketet kommer från uppstarten. Namnet i mejlens fot ändras i Uppgifter i utskicken.",
              en: "The workspace name and the package come from the onboarding. The name in the email footer is changed under Details in your emails."
            })}
          >
            <MetadataList label={{ position: smal ? "top" : "start", width: 160 }}>
              <MetadataListItem label={text({ sv: "Arbetsyta", en: "Workspace" })} icon={ikon(Building2)}>
                <span className="font-semibold text-ink">{workspaceName ?? "-"}</span>
                {isDemo ? (
                  <span className="ml-2 inline-block align-middle">
                    <Badge variant="yellow" label={text({ sv: "Testarbetsyta", en: "Test workspace" })} />
                  </span>
                ) : null}
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Paket", en: "Package" })} icon={ikon(Package)}>
                {paket.length > 0 ? uppraknat(paket, locale === "sv" ? "och" : "and") : "-"}
              </MetadataListItem>
              {/* Vad ni säljer äger affärskontexten (produkt, målgrupp, erbjudande, nästa steg), inte
                  foten: org.nr och adress står i kortet Uppgifter i utskicken. Raden heter därför efter
                  det den ändrar, inte "Bolagsuppgifter". */}
              <MetadataListItem label={text({ sv: "Vad ni säljer och till vem", en: "What you sell and to whom" })} icon={ikon(FileText)}>
                <Button
                  variant="secondary"
                  size="sm"
                  label={text({ sv: "Ändra under Vad ni säljer", en: "Edit under What you sell" })}
                  // Uppstartsformuläret öppnas inte igen för en kund som gått igenom det (redirectIfOnboarded
                  // skickar till startsidan): uppgifterna ändras i sektionen Vad ni säljer (K2, 2026-11-29).
                  href={skriv.far ? sektionsvag(bas, "vad-ni-saljer") : undefined}
                  isDisabled={!skriv.far}
                  tooltip={skriv.skal ?? undefined}
                />
              </MetadataListItem>
            </MetadataList>
          </Panelkort>
        </div>
        <div className="min-w-0">
          <UtskicksuppgifterKort />
        </div>
      </div>
    </Sektion>
  );
}
