"use client";

import { useMemo } from "react";
import { Forhandsgranskning } from "@/components/crm/app/Forhandsgranskning";
import { useSkrivratt } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd } from "@/components/crm/app/installningar/Osparat";
import { rostAnrop } from "@/lib/crm/foretaget";
import { useLocale } from "@/lib/i18n";

/**
 * Så ska agenten låta (steg 5.2, IN-040 till IN-042): kundens röstdokument, som
 * styr tonen i utskick och svar för båda agenterna. Facit för beteendet:
 * components/SoulEditor.tsx (`GET`/`PUT /leads/soul`, taket 4 000 tecken).
 *
 * Mönstret är `Forhandsgranskning` i läget `dokument`: fältet står ifyllt med det
 * som gäller, räknaren visar längden mot taket, förhandsgranskningen visar före
 * och efter innan något sparas, och de sparade versionerna står bredvid med Visa
 * och Återställ (versionerna ur `GET /leads/context-docs?kind=soul`). Texten
 * hamnar i agentens användarmeddelande som opålitligt innehåll, aldrig i
 * systemprompten (INV-SEC-009): kunden styr tonen, inte reglerna. Bara kunden
 * skriver dokumentet; ingen agent har en väg dit (IN-042).
 *
 * Under ett kundbesök och för läsrollen är fältet avstängt med skälet.
 */
export function RostSektion() {
  const { text } = useLocale();
  const skriv = useSkrivratt("stangt");
  const anrop = useMemo(() => rostAnrop(), []);
  return (
    <OsparatSkydd>
      <Sektion>
        <div className="pt-2">
          <Forhandsgranskning
            lage="dokument"
            anrop={anrop}
            id="rostdokument"
            titel={text({ sv: "Röstdokumentet", en: "The voice document" })}
            om={text({
              sv: "Båda agenterna läser texten innan de skriver. Den styr tonen och orden, inte reglerna för vad agenterna får påstå.",
              en: "Both agents read the text before they write. It steers the tone and the words, not the rules on what the agents may claim."
            })}
            nuEtikett={text({ sv: "Det agenterna läser nu", en: "What the agents read now" })}
            osparatNamn={{ sv: "röstdokumentet", en: "the voice document" }}
            sparatText={{ sv: "Sparat. Gäller från nästa utskick och svar.", en: "Saved. Applies from the next message and reply." }}
            aterstalldText={{ sv: "Återställd. Gäller från nästa utskick och svar.", en: "Restored. Applies from the next message and reply." }}
            skrivratt={skriv}
            falt={{
              etikett: text({ sv: "Röstdokument", en: "Voice document" }),
              platshallare: text({
                sv: "Vi säger du, aldrig ni.\nKorta meningar. Inga utropstecken.\nVi säger hör av dig, inte tveka inte att kontakta oss.\nVi skriver order, inte beställning.",
                en: "We talk to the reader as a person.\nShort sentences. No exclamation marks.\nWe say get in touch, not do not hesitate to contact us.\nWe write order, not purchase."
              })
            }}
          />
        </div>
      </Sektion>
    </OsparatSkydd>
  );
}
