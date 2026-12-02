"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { BellOff } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Panelkort } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Skalrad, useKontolage } from "@/components/crm/app/installningar/Kontodelar";
import { OsparatSkydd, useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, Vaxelrad } from "@/components/crm/app/installningar/iris/delar";
import { NOTIS_STANDARD, kontobesked, notiserAndrade, notisratt, vaxlaEpost, vaxlaHandelse, type Notishandelse, type Notiskalla, type Notisval } from "@/lib/crm/konto";
import { NOTISKALLA } from "@/lib/crm/kontokalla";
import { useLocale, type Localized } from "@/lib/i18n";

const HANDELSER: { nyckel: Notishandelse; etikett: Localized; beskrivning: Localized }[] = [
  { nyckel: "lead", etikett: { sv: "Nytt lead", en: "New lead" }, beskrivning: { sv: "Ett mejl per kvalificerat bolag.", en: "One email per qualified company." } },
  { nyckel: "escalation", etikett: { sv: "Eskalering", en: "Escalation" }, beskrivning: { sv: "Ett ärende lämnades över till dig.", en: "A case was handed over to you." } }
];

/**
 * Notiser (steg 5.5, IN-120 till IN-122): vill du ha mejl, och om vad. Gäller
 * bara den inloggade. Facit för beteendet: components/settings/NotisSettings.tsx
 * med SAMMA server actions (lib/actions/notiser.ts: `hamtaNotiser`,
 * `sparaNotiser`), en rad per användare i `notification_preferences`. Onboardingen
 * skriver samma rad (IN-122), så ett nej där syns här.
 *
 * Händelserna står kvar nedtonade när mejlen är av, så att man ser vad man tackar
 * ja till. Sista händelsen av slår av mejlen, och mejlen på utan vald händelse
 * ger båda tillbaka, som servern sparar (lib/crm/konto.ts).
 *
 * Läsrollen får ändra sina egna notiser: valet är personligt och har ingen
 * läsrollsspärr i dag (IN-121, app-08 Oklarhet 5). Under ett kundbesök hämtas och
 * sparas ingenting: servern läser och skriver då adminens EGNA notiser, inte
 * kundens, och ingenting på servern stoppar det.
 */
export function NotiserSektion({ kalla = NOTISKALLA }: Readonly<{ kalla?: Notiskalla }>) {
  return (
    <OsparatSkydd>
      <Sektion>
        <Innehall kalla={kalla} />
      </Sektion>
    </OsparatSkydd>
  );
}

function Innehall({ kalla }: Readonly<{ kalla: Notiskalla }>) {
  const { text } = useLocale();
  const r = notisratt(useKontolage());
  const skal =
    r.skal === "demo"
      ? text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." })
      : null;
  const [sparat, setSparat] = useState<Notisval | null>(null);
  const [val, setVal] = useState<Notisval>(NOTIS_STANDARD);
  const [saknasSession, setSaknasSession] = useState(false);
  const [sparar, setSparar] = useState(false);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);

  const hamta = useCallback(async () => {
    if (!r.lasa) return;
    try {
      const rad = await kalla.hamta();
      // null är ingen session eller ingen databas, inte "inga notiser": standarden visas men kan inte sparas.
      setSaknasSession(rad === null);
      const v = rad ?? NOTIS_STANDARD;
      setSparat(v);
      setVal(v);
    } catch (orsak) {
      setSparat(NOTIS_STANDARD);
      setVal(NOTIS_STANDARD);
      setUtfall({ text: orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Notiserna gick inte att hämta.", en: "The notifications could not be loaded." }, fel: true });
    }
  }, [kalla, r.lasa]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const andrat = useMemo(() => sparat != null && notiserAndrade(sparat, val), [sparat, val]);
  useOsparat("notiser", { sv: "notiserna", en: "the notifications" }, andrat);
  const far = r.far && !saknasSession;

  async function spara() {
    if (!far || sparar) return;
    setSparar(true);
    setUtfall(null);
    try {
      const svar = await kalla.spara(val);
      if (!svar.success) {
        setUtfall({ text: svar.error ? kontobesked(svar.error) : { sv: "Kunde inte spara.", en: "Could not save." }, fel: true });
        return;
      }
      setSparat(val);
      setUtfall({
        text: val.epost
          ? { sv: "Sparat. Notiserna går till din inloggningsadress.", en: "Saved. Notifications go to your sign-in address." }
          : { sv: "Sparat.", en: "Saved." },
        fel: false
      });
    } catch (orsak) {
      setUtfall({ text: orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Kunde inte spara.", en: "Could not save." }, fel: true });
    } finally {
      setSparar(false);
    }
  }

  if (!r.lasa) {
    return (
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={BellOff} size="lg" color="secondary" />}
          title={text({ sv: "Notiserna visas inte under ett kundbesök", en: "Notifications are not shown during a customer visit" })}
          description={text({
            sv: "Notiserna gäller den som är inloggad. Under ett kundbesök är det du, så sektionen hade visat och sparat dina egna val, inte kundens. Kundens användare ställer in sina själva.",
            en: "Notifications apply to whoever is signed in. During a customer visit that is you, so the section would have shown and saved your own choices, not the customer's. The customer's users set their own."
          })}
        />
      </div>
    );
  }

  const titel = text({ sv: "Mejlnotiser", en: "Email notifications" });

  if (sparat == null) {
    return (
      <div className="pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar notiserna", en: "Loading the notifications" })}>
        <Panelkort titel={titel}>
          <div className="flex flex-col gap-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center justify-between gap-4">
                <Skeleton width={`${50 - i * 8}%`} height={12} radius="rounded" index={i} />
                <Skeleton width={36} height={20} radius="rounded" index={i} />
              </div>
            ))}
          </div>
        </Panelkort>
      </div>
    );
  }

  const skrivEpost = { far, skal: skal ?? (saknasSession ? text({ sv: "Kräver inloggning.", en: "Requires sign-in." }) : null) };
  const skrivHandelse = val.epost
    ? skrivEpost
    : { far: false, skal: skrivEpost.skal ?? text({ sv: "Slå på Mejla mig först.", en: "Turn on Email me first." }) };

  return (
    <div className="flex flex-col gap-1 pt-2">
      <Skalrad skal={skal} />
      <Panelkort
        titel={titel}
        fot={text({
          sv: "Mejlen går till adressen du loggar in med. Valet gäller bara dig, inte dina kollegor.",
          en: "The emails go to the address you sign in with. The choice applies only to you, not your colleagues."
        })}
      >
        <div className="flex flex-col gap-4">
          <Vaxelrad
            etikett={text({ sv: "Mejla mig", en: "Email me" })}
            varde={val.epost}
            onByt={(pa) => {
              setVal((v) => vaxlaEpost(v, pa));
              setUtfall(null);
            }}
            upptagen={sparar}
            skriv={skrivEpost}
          />
          <fieldset className={val.epost ? "flex flex-col" : "flex flex-col opacity-60"}>
            <legend className="pb-1 text-[0.8125rem] font-semibold text-ink">{text({ sv: "Vad vi mejlar om", en: "What we email about" })}</legend>
            {HANDELSER.map((h) => (
              <Vaxelrad
                key={h.nyckel}
                etikett={text(h.etikett)}
                beskrivning={text(h.beskrivning)}
                varde={val.handelser.includes(h.nyckel)}
                onByt={(pa) => {
                  setVal((v) => vaxlaHandelse(v, h.nyckel, pa));
                  setUtfall(null);
                }}
                upptagen={sparar}
                skriv={skrivHandelse}
              />
            ))}
          </fieldset>
          <Utfallsrad utfall={utfall ?? (saknasSession ? { text: { sv: "Kräver inloggning.", en: "Requires sign-in." }, fel: false } : null)}>
            <Button
              variant="primary"
              label={text({ sv: "Spara notiserna", en: "Save notifications" })}
              isLoading={sparar}
              isDisabled={!far || !andrat}
              tooltip={skrivEpost.skal ?? (!andrat ? text({ sv: "Inget är ändrat sedan det sparades.", en: "Nothing has changed since it was saved." }) : undefined)}
              onClick={() => void spara()}
            />
          </Utfallsrad>
        </div>
      </Panelkort>
    </div>
  );
}
