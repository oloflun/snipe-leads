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
import { INSTALLATION, OFFLINE, installationsval, offlinetext, provaNatet, uppkoppling } from "@/lib/crm/appinstallation";
import { useLocale } from "@/lib/i18n";
import { useInstallation } from "@/lib/pwa";

/**
 * Appen i skalet (steg 5.18, SK-150 till SK-154): Installera som app i
 * arbetsytemenyn och offlinebeskedet överst i bladet.
 *
 * Manifestet (app/manifest.ts), service workern (public/sw.js), offlinesidan
 * (public/offline.html) och rutan i sidfoten (components/InstalleraApp.tsx, monterad
 * i rotlayouten och därför också under /dashboard) är oförändrade. Det här lägger bara
 * till samma val i CRM:ets meny och ett besked i CRM:ets form.
 */

/** Samma nyckel som dagens ruta: efter en installation visas rutan i sidfoten inte igen. */
const AVVISAD = "snajp.installation.avvisad";

/** Kundens domän har inget Snajp-manifest (rotlayouten, SK-002): där erbjuds ingen installation. */
function harManifest(): boolean {
  return typeof document !== "undefined" && document.querySelector('link[rel="manifest"]') !== null;
}

/**
 * Menyvalet Installera Snajp som app, med samma villkor som dagens ruta (SK-153).
 * Aldrig i den publika demon (`publikDemo`): den installerade appen öppnar
 * inloggningen, inte demon, och en besökare där har inget konto att öppna.
 * Villkoren i övrigt:
 * en knapp som kör webbläsarens dialog där den erbjuds (Chrome, Edge, Android), och
 * instruktionen i en dialog på iOS. Inget val när appen redan körs installerad, på
 * macOS Safari, i Firefox eller före montering. Källan är `useInstallation`
 * (lib/pwa.ts), samma som rutan och hjältebildens knapp: ingen egen lyssnare.
 */
export function InstalleraMenyval({ visaInstruktion, publikDemo = false }: Readonly<{ visaInstruktion: () => void; publikDemo?: boolean }>) {
  const { text } = useLocale();
  const { plattform, installera } = useInstallation();
  const [manifest, setManifest] = useState(false);
  useEffect(() => setManifest(harManifest()), []);
  const val = installationsval(plattform, { kundensDoman: !manifest, publikDemo });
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
 * form men i en egen ton (crm.css: .crm-banderoll-offline, marinblå), så att den
 * aldrig förväxlas med kundbesökets ockra säkerhetsupplysning när båda står där.
 *
 * Raden visas så länge webbläsaren saknar nät och försvinner av sig själv när nätet
 * kommer tillbaka. Försök igen laddar INTE om sidan: utan nät svarar service
 * workern med offlinesidan, och det osparade på CRM-sidan försvinner. Knappen gör
 * i stället ett litet nätprov (lib/crm/appinstallation.ts: provaNatet) och säger
 * bara utfallet: nås servern försvinner raden och regionen säger att uppkopplingen
 * är tillbaka; nås den inte säger raden det, med klockslaget för provet.
 *
 * Regionen (`role="status"`) finns hela tiden och bara innehållet byts, så att en
 * skärmläsare läser upp raden när den kommer (ui-gemensamt.md § Formen).
 *
 * `publikDemo`: den publika demon har ingen egen data, så raden säger bara att nätet saknas.
 */
export function Offlinerad({ publikDemo = false }: Readonly<{ publikDemo?: boolean }>) {
  const { text, locale } = useLocale();
  const natet = useUppkoppling();
  // Nätprovets utfall. Nollställs varje gång webbläsaren tappar nätet igen.
  const [prov, setProv] = useState<"vilar" | "provar" | "saknas" | "finns">("vilar");
  const [provat, setProvat] = useState<string | null>(null);
  // Har raden visats: då säger regionen att nätet är tillbaka när den försvinner.
  const [visad, setVisad] = useState(false);
  useEffect(() => {
    const nollstall = () => {
      setProv("vilar");
      setProvat(null);
    };
    window.addEventListener("offline", nollstall);
    return () => window.removeEventListener("offline", nollstall);
  }, []);

  const visas = natet === "offline" && prov !== "finns";
  if (visas && !visad) setVisad(true);

  async function forsokIgen() {
    setProv("provar");
    const utfall = await provaNatet((url, init) => window.fetch(url, init));
    setProvat(new Date().toLocaleTimeString(locale === "sv" ? "sv-SE" : "en-GB", { hour: "2-digit", minute: "2-digit" }));
    setProv(utfall);
  }

  const forklaring = text(offlinetext({ publikDemo }));
  return (
    <div role="status" aria-live="polite" className={visas ? "crm-banderoll crm-banderoll-offline" : undefined}>
      {visas ? (
        <Banner
          status="info"
          container="section"
          icon={<Icon icon={WifiOff} size="sm" color="inherit" />}
          title={prov === "saknas" ? text(OFFLINE.fortfarande) : text(OFFLINE.rubrik)}
          description={
            prov === "saknas" && provat
              ? `${forklaring} ${text({ sv: `Prövat ${provat}.`, en: `Checked at ${provat}.` })}`
              : forklaring
          }
          endContent={<Button size="sm" variant="secondary" label={text(OFFLINE.igen)} isLoading={prov === "provar"} onClick={() => void forsokIgen()} />}
        />
      ) : visad ? (
        <span className="sr-only">{publikDemo ? text({ sv: "Uppkopplingen är tillbaka.", en: "The connection is back." }) : text(OFFLINE.tillbaka)}</span>
      ) : null}
    </div>
  );
}
