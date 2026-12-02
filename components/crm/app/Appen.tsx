"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { Download, WifiOff } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { NavHeadingMenuItem } from "@astryxdesign/core/NavMenu";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { INSTALLATION, OFFLINE, installationsval, uppkoppling } from "@/lib/crm/appinstallation";
import { useLocale } from "@/lib/i18n";
import { useInstallation } from "@/lib/pwa";

/**
 * Appen i skalet (steg 5.18, SK-150 till SK-154): Installera som app i
 * arbetsytemenyn och offlinebeskedet överst i bladet.
 *
 * Manifestet (app/manifest.ts), service workern (public/sw.js), offlinesidan
 * (public/offline.html) och rutan i sidfoten (components/InstalleraApp.tsx, monterad
 * i rotlayouten och därför också under /crm) är oförändrade. Det här lägger bara
 * till samma val i CRM:ets meny och ett besked i CRM:ets form.
 */

/** Samma nyckel som dagens ruta: efter en installation visas rutan i sidfoten inte igen. */
const AVVISAD = "snajp.installation.avvisad";

/** Kundens domän har inget Snajp-manifest (rotlayouten, SK-002): där erbjuds ingen installation. */
function harManifest(): boolean {
  return typeof document !== "undefined" && document.querySelector('link[rel="manifest"]') !== null;
}

/**
 * Menyvalet Installera Snajp som app, med samma villkor som dagens ruta (SK-153):
 * en knapp som kör webbläsarens dialog där den erbjuds (Chrome, Edge, Android), och
 * instruktionen i en dialog på iOS. Inget val när appen redan körs installerad, på
 * macOS Safari, i Firefox eller före montering. Källan är `useInstallation`
 * (lib/pwa.ts), samma som rutan och hjältebildens knapp: ingen egen lyssnare.
 */
export function InstalleraMenyval({ visaInstruktion }: Readonly<{ visaInstruktion: () => void }>) {
  const { text } = useLocale();
  const { plattform, installera } = useInstallation();
  const [manifest, setManifest] = useState(false);
  useEffect(() => setManifest(harManifest()), []);
  const val = installationsval(plattform, { kundensDoman: !manifest });
  if (!val) return null;
  return (
    <NavHeadingMenuItem
      label={text(INSTALLATION.rubrik)}
      description={text(val === "knapp" ? INSTALLATION.knapp : { sv: "Så lägger du den på hemskärmen", en: "How to add it to the Home Screen" })}
      icon={Download}
      onClick={() => {
        if (val === "instruktion") {
          visaInstruktion();
          return;
        }
        // `prompt()` i användarens klick, som webbläsaren kräver.
        void installera().then((ok) => {
          if (!ok) return;
          try {
            window.localStorage.setItem(AVVISAD, "1");
          } catch {
            /* blockerad lagring: rutan i sidfoten försvinner ändå när appen körs installerad */
          }
        });
      }}
    />
  );
}

/** Instruktionen för iOS, som saknar ett API för installation (SK-153). */
export function InstalleraDialog({ oppen, stang }: Readonly<{ oppen: boolean; stang: () => void }>) {
  const { text } = useLocale();
  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stang()} width={440}>
      <Layout
        header={<DialogHeader title={text(INSTALLATION.rubrik)} onOpenChange={(o) => !o && stang()} />}
        content={
          <LayoutContent>
            <Text type="body">{text(INSTALLATION.ios)}</Text>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Stäng", en: "Close" })} variant="ghost" onClick={stang} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

function prenumerera(anmal: () => void) {
  window.addEventListener("online", anmal);
  window.addEventListener("offline", anmal);
  return () => {
    window.removeEventListener("online", anmal);
    window.removeEventListener("offline", anmal);
  };
}

/** Webbläsarens uppkoppling; på servern och före montering räknas den som uppkopplad. */
export function useUppkoppling(): "online" | "offline" {
  return useSyncExternalStore(
    prenumerera,
    () => uppkoppling(navigator.onLine),
    () => "online"
  );
}

/**
 * Offlinebeskedet (SK-152) i CRM:ets form: en rad överst i bladet, i banderollens
 * form, med dagens ord och Försök igen (laddar om, som offlinesidan). Raden står kvar
 * så länge webbläsaren saknar nät och försvinner av sig själv när nätet kommer
 * tillbaka. Det som redan står på sidan står kvar; service workern visar
 * offlinesidan först vid nästa sidladdning, aldrig en cachad arbetsyta (SK-151).
 */
export function Offlinerad() {
  const { text } = useLocale();
  if (useUppkoppling() !== "offline") return null;
  return (
    <div role="status" className="crm-banderoll crm-banderoll-demo">
      <Banner
        status="warning"
        container="section"
        icon={<Icon icon={WifiOff} size="sm" color="inherit" />}
        title={text(OFFLINE.rubrik)}
        description={text(OFFLINE.text)}
        endContent={<Button size="sm" variant="secondary" label={text(OFFLINE.igen)} onClick={() => window.location.reload()} />}
      />
    </div>
  );
}
