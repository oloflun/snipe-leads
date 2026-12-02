"use client";

import { useEffect, useState } from "react";
import { Download, X } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Text } from "@astryxdesign/core/Text";
import { Objektikon } from "@/components/crm/app/kit";
import { useLocale } from "@/lib/i18n";
import { useInstallation } from "@/lib/pwa";

/**
 * Installera som app, i CRM:ets form (steg 5.18, SK-150, SK-153, SK-154).
 *
 * Facit för beteendet är dagens `components/InstalleraApp.tsx`, som rotlayouten
 * monterar på varje sida på Snajps domän (inte kundens). Två delar:
 *
 * - `Installationsruta` är rutan: ett kort längst ned med ikonplattan, vad det
 *   betyder och Installera, eller på iOS instruktionen utan knapp (där finns inget
 *   API). Den tar läget som prop, så att förhandsvisningen kan visa båda.
 * - `InstalleraAppCrm` är kopplingen: registrerar service workern, läser den delade
 *   källan (`useInstallation` i lib/pwa.ts: händelsen fångas EN gång på modulnivå
 *   och går bara att visa en gång, så ingen egen lyssnare här) och kommer ihåg ett
 *   Stäng i `snajp.installation.avvisad`, samma nyckel som i dag.
 *
 * Rutan syns inte när appen redan körs installerad, på macOS Safari och Firefox
 * (där finns inget att trycka på), efter ett Stäng eller en installation, och inte i
 * widgeten (`/embed`). Den startar dold för att inte blinka fram för den som stängt
 * den. Vid växlingen byter rotlayouten `InstalleraApp` mot `InstalleraAppCrm`; i dag
 * är det dagens ruta som syns, också i CRM:et.
 *
 * Dagens arbetsytemeny har ingen post för att installera, så CRM:ets meny får
 * ingen heller.
 */

const AVVISAD = "snajp.installation.avvisad";

export function Installationsruta({
  plattform,
  installera,
  stang
}: Readonly<{
  plattform: "kan-installera" | "ios";
  installera: () => void;
  stang: () => void;
}>) {
  const { text } = useLocale();
  return (
    <div className="crm-installationsruta" role="region" aria-label={text({ sv: "Installera Snajp som app", en: "Install Snajp as an app" })}>
      <Card padding={4} elevation="high" maxWidth={640} className="mx-auto">
        <div className="flex items-center gap-3">
          <span className="hidden sm:inline-flex">
            <Objektikon ikon={Download} ton="ockra" storlek={32} />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <Text weight="semibold">{text({ sv: "Installera Snajp som app", en: "Install Snajp as an app" })}</Text>
            <Text type="supporting" color="secondary">
              {plattform === "ios"
                ? text({
                    sv: "Tryck på Dela och välj Lägg till på hemskärmen.",
                    en: "Tap Share and choose Add to Home Screen."
                  })
                : text({ sv: "Egen ikon, eget fönster, ingen adressrad.", en: "Its own icon, its own window, no address bar." })}
            </Text>
          </div>
          {plattform === "kan-installera" ? (
            <Button variant="primary" label={text({ sv: "Installera", en: "Install" })} icon={<Icon icon={Download} size="sm" />} onClick={installera} />
          ) : null}
          <IconButton variant="ghost" icon={<Icon icon={X} size="sm" />} label={text({ sv: "Stäng", en: "Close" })} onClick={stang} />
        </div>
      </Card>
    </div>
  );
}

/** Rutan kopplad till webbläsaren, för rotlayouten efter växlingen. */
export function InstalleraAppCrm({ iWidgeten = false }: Readonly<{ iWidgeten?: boolean }>) {
  const { plattform, installera } = useInstallation();
  const [avvisad, setAvvisad] = useState(true);

  useEffect(() => {
    if (iWidgeten) return;
    // Registreringen sker oavsett om rutan visas: service workern bär offlinesidan
    // och gör att webbläsaren räknar sidan som installerbar (SK-150).
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch((fel) => console.error("service worker:", fel));
    }
    try {
      setAvvisad(window.localStorage.getItem(AVVISAD) === "1");
    } catch {
      // Blockerad lagring: rutan förblir stängd.
    }
  }, [iWidgeten]);

  const glom = () => {
    try {
      window.localStorage.setItem(AVVISAD, "1");
    } catch {
      // Utan lagring stängs den bara för den här sidvisningen.
    }
    setAvvisad(true);
  };

  if (iWidgeten || avvisad || (plattform !== "kan-installera" && plattform !== "ios")) return null;
  return (
    <Installationsruta
      plattform={plattform}
      stang={glom}
      installera={() =>
        void installera().then((ja) => {
          if (ja) glom();
        })
      }
    />
  );
}
