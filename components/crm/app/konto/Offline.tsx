"use client";

import { RotateCw, WifiOff } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { Icon } from "@astryxdesign/core/Icon";
import { Text } from "@astryxdesign/core/Text";
import { Objektikon } from "@/components/crm/app/kit";
import { KontoRam } from "@/components/crm/app/konto/KontoRam";
import { useLocale } from "@/lib/i18n";
import type { Tema } from "@/lib/tema";

/**
 * Offlinebeskedet i CRM:ets form (steg 5.18, SK-152): samma ord som dagens
 * `public/offline.html`, i skalets form (bladet på den marinblå tvätten).
 *
 * Det här är FORMEN, att se i förhandsvisningen. Sidan som visas när nätet är borta
 * är en statisk fil som service workern (`public/sw.js`) har i sin cache, och den
 * kan inte hämta React, typsnitt eller loggan över nätet. Vid växlingen skrivs
 * `offline.html` om efter den här komponenten, med tokens som fasta värden och
 * systemets typsnitt, och cachens version höjs (`snajp-v4` till nästa), så att
 * gamla installationer får den nya sidan. Den växlingen rör inte den här filen.
 */
export function Offline({ tema, forsokIgen }: Readonly<{ tema: Tema; forsokIgen?: () => void }>) {
  const { text } = useLocale();
  return (
    <KontoRam tema={tema}>
      <div className="flex flex-col items-start gap-4">
        <Objektikon ikon={WifiOff} ton="ockra" storlek={32} />
        <Heading level={1}>{text({ sv: "Ingen uppkoppling", en: "No connection" })}</Heading>
        <Text color="secondary">
          {text({
            sv: "Appen når inte servern just nu. Din data ligger kvar, ingenting har gått förlorat. Försök igen när du har nät.",
            en: "The app cannot reach the server right now. Your data is still there and nothing has been lost. Try again when you are online."
          })}
        </Text>
        <div className="pt-2">
          <Button
            variant="primary"
            size="lg"
            label={text({ sv: "Försök igen", en: "Try again" })}
            icon={<Icon icon={RotateCw} size="sm" />}
            onClick={forsokIgen ?? (() => window.location.reload())}
          />
        </div>
      </div>
    </KontoRam>
  );
}
