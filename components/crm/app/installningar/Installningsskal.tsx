"use client";

import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { createContext, useContext, useId, useMemo } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUpRight, LogOut } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { Sida } from "@/components/crm/app/Sida";
import { useSkaletsAtgarder } from "@/components/crm/app/Skalet";
import { lamnaSidan } from "@/components/crm/app/installningar/Osparat";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { FORSTA_SEKTION, INSTALLNINGSSEKTIONER, menyGrupper, menyvag, type Installningssektion } from "@/lib/crm/installningar";
import { useLocale } from "@/lib/i18n";
// .crm-installningsmeny och de andra CRM-vyernas klasser, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * NYTT MÖNSTER (steg 5.1): inställningsskalet, efter Twentys inställningssidor
 * (twenty-12 UX-088, UX-208) och Astryx mall `settings-sidebar`. Varje sektion i
 * fas 5 (Vad ni säljer, Kunskapsbas, Inkorgar, Team ...) ritas i det här skalet
 * och bygger bara sitt innehåll:
 *
 * - `Installningsskal`: sidan. `Sida` med rubriken Inställningar, och i bladet en
 *   grupperad undermeny till vänster (Astryx `List` per grupp, en `ListItem` per
 *   sektion, vald sektion markerad) med Logga ut nederst (IN-011), och sektionen
 *   till höger. Under 768 px står ett val överst i stället för menyn, och Logga ut
 *   under sektionen. Menyn och sektionen rullar var för sig.
 *   I appen ritas skalet av app/(app)/dashboard/installningar/layout.tsx och läser den öppna
 *   sektionen ur adressen, så att menyn står kvar när sektionen laddar eller faller
 *   (loading.tsx och error.tsx under [[...sektion]] byter bara sektionens yta).
 *   Förhandsvisningen, som saknar layout, anger sektionen med `aktiv`.
 * - `Sektion`: sektionens ram. Rubriken och beskrivningen ur registret
 *   (lib/crm/installningar.ts, IN-010), sektionens egna knappar till höger,
 *   en valfri vyrad (flikar inom sektionen) och innehållet.
 *
 * Vilka sektioner som syns avgörs av registret, och vilka som går att öppna av
 * servern (app/(app)/dashboard/installningar/[[...sektion]]/page.tsx). Menyn är en artighet.
 * Undermenyn är sidans egen meny, inte en kategori i sidofältet: sidofältet har
 * bara posten Inställningar i foten.
 */

const SektionKontext = createContext<Installningssektion | null>(null);

export function Installningsskal({ bas, aktiv: angiven, children }: Readonly<{ bas: string; aktiv?: string; children: React.ReactNode }>) {
  const { text } = useLocale();
  const router = useRouter();
  const vag = usePathname() ?? "";
  // `/dashboard/installningar/plattformen/tvasteg` ger `plattformen/tvasteg`; utan sektion öppnar sidan Företaget.
  const prefix = `${bas}/installningar`;
  const aktiv = angiven ?? ((vag.startsWith(`${prefix}/`) ? vag.slice(prefix.length + 1).replace(/\/+$/, "") : "") || FORSTA_SEKTION);
  const { products, addons, isPlatformAdmin, vy, signedIn, userEmail, roll } = useDashboard();
  const { loggaUt } = useSkaletsAtgarder();
  // Starta provperioden står bara i menyn för en testkund (steg 7 C), ur skalets enda läsning av läget.
  const testkund = useTestlage().testlage?.testkund === true;
  // Byggda sektioner, och de som ännu bara finns i arbetsytan som länk dit (steg 6.1).
  const grupper = useMemo(() => {
    const alla = menyGrupper({ products, addons, isPlatformAdmin, vy, testkund, roll });
    // Den publika demon (/demo) visar bara det som går att öppna där: en sektion som ännu bara finns i
    // arbetsytan leder till den riktiga appen, och i demon hade posten stått som en död knapp.
    // En underflik (Mejl › Signatur) står bara när föräldern eller fliken själv är öppen, som i Gmail.
    const oppnaFamiljen = (s: Installningssektion) => !s.forelder || aktiv === s.forelder || aktiv === s.nyckel;
    const synliga = alla.map((g) => ({ ...g, sektioner: g.sektioner.filter(oppnaFamiljen) }));
    if (!arPublikDemo(bas)) return synliga;
    return synliga.map((g) => ({ ...g, sektioner: g.sektioner.filter((s) => s.byggd) })).filter((g) => g.sektioner.length > 0);
  }, [products, addons, isPlatformAdmin, vy, testkund, bas, roll, aktiv]);
  // Telefonens val visar alla flikar, också underflikarna, så att Signatur går att välja direkt.
  const allaGrupper = useMemo(() => menyGrupper({ products, addons, isPlatformAdmin, vy, testkund, roll }), [products, addons, isPlatformAdmin, vy, testkund, roll]);
  const iArbetsytan = text({ sv: "öppnas i arbetsytan", en: "opens in the workspace" });
  const kommerSnart = text({ sv: "Kommer snart", en: "Coming soon" });
  const sektion = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === aktiv) ?? null;
  const menynamn = text({ sv: "Inställningar", en: "Settings" });
  const utloggning = (
    <List density="balanced" edge="padded">
      <ListItem
        label={text({ sv: "Logga ut", en: "Sign out" })}
        description={userEmail ?? undefined}
        startContent={<Icon icon={LogOut} size="sm" color="secondary" />}
        onClick={() => void loggaUt()}
      />
    </List>
  );

  // Telefonens val: samma grupper och sektioner som menyn. Ett byte frågar först om något är osparat (Osparat.tsx).
  const byt = (nyckel: string) => {
    if (nyckel === aktiv) return;
    const vald = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === nyckel);
    if (!vald || vald.kommerSnart) return;
    const mal = menyvag(bas, vald);
    if (!mal) return;
    lamnaSidan(mal, () => router.push(mal));
  };

  return (
    <Sida objekt="installningar" rubrik={menynamn} utfyllnad="tavla">
      <div className="flex min-h-0 flex-1">
        <nav aria-label={menynamn} className="crm-installningsmeny hidden w-[248px] shrink-0 flex-col gap-5 overflow-y-auto px-3 pb-4 pt-4 md:flex">
          {grupper.map((g) => (
            <List
              key={g.nyckel}
              density="balanced"
              edge="padded"
              header={<span className="crm-installningsgrupp">{text(g.namn)}</span>}
            >
              {g.sektioner.map((s) =>
                s.kommerSnart ? (
                  // Vilande: namnet med "Kommer snart" i dämpad text och ingen länk, som Kvitton i sidofältet.
                  <ListItem
                    key={s.nyckel}
                    label={text(s.namn)}
                    isDisabled
                    startContent={<Icon icon={s.ikon} size="sm" color="secondary" />}
                    endContent={<span className="crm-navsnart">{kommerSnart}</span>}
                  />
                ) : s.byggd && s.forelder ? (
                  // Underflik: indragen under föräldern med en tunn linje, som Gmails inställningar.
                  <ListItem
                    key={s.nyckel}
                    label={text(s.namn)}
                    href={menyvag(bas, s) ?? undefined}
                    startContent={
                      <span className="crm-underflik flex items-center gap-2">
                        <span aria-hidden className="crm-underflik-linje" />
                        <Icon icon={s.ikon} size="sm" color={s.nyckel === aktiv ? "primary" : "secondary"} />
                      </span>
                    }
                    isSelected={s.nyckel === aktiv}
                  />
                ) : s.byggd ? (
                  <ListItem
                    key={s.nyckel}
                    label={text(s.namn)}
                    href={menyvag(bas, s) ?? undefined}
                    startContent={<Icon icon={s.ikon} size="sm" color={s.nyckel === aktiv ? "primary" : "secondary"} />}
                    isSelected={s.nyckel === aktiv}
                  />
                ) : (
                  // Inte byggd här än: länken leder till dagens sida, märkt med en pil ut (steg 6.1, punkt 6).
                  // I förhandsvisningen står posten utan länk (menyvag ger null, UI-29).
                  <ListItem
                    key={s.nyckel}
                    label={
                      <>
                        {text(s.namn)}
                        <span className="sr-only">, {iArbetsytan}</span>
                      </>
                    }
                    href={menyvag(bas, s) ?? undefined}
                    isDisabled={menyvag(bas, s) == null}
                    startContent={<Icon icon={s.ikon} size="sm" color="secondary" />}
                    endContent={<Icon icon={ArrowUpRight} size="sm" color="secondary" />}
                  />
                )
              )}
            </List>
          ))}
          {/* Utloggningen hör till kontot och står under menyn, avskild med en linje (IN-011). */}
          {signedIn ? <div className="mt-auto border-t border-ink/[0.08] pt-3">{utloggning}</div> : null}
        </nav>
        <div className="crm-installningsinnehall min-w-0 flex-1 overflow-y-auto">
          <div className="px-4 pt-3 md:hidden">
            <Selector
              label={menynamn}
              isLabelHidden
              variant="secondary"
              size="md"
              value={aktiv}
              onChange={(v) => v && byt(String(v))}
              options={(arPublikDemo(bas) ? grupper : allaGrupper).map((g) => ({
                type: "section" as const,
                title: text(g.namn),
                options: g.sektioner.map((s) => {
                  // Underfliken står efter föräldern: "Mejl › Signatur".
                  const foralder = s.forelder ? INSTALLNINGSSEKTIONER.find((f) => f.nyckel === s.forelder) : undefined;
                  const namn = foralder ? `${text(foralder.namn)} › ${text(s.namn)}` : text(s.namn);
                  return {
                    value: s.nyckel,
                    label: s.kommerSnart ? `${namn} (${kommerSnart})` : s.byggd ? namn : `${namn} (${iArbetsytan})`
                  };
                })
              }))}
            />
          </div>
          <SektionKontext.Provider value={sektion}>{children}</SektionKontext.Provider>
          {/* På telefon är menyn ett val överst; utloggningen står då under sektionen, som i dagens inställningar (IN-011). */}
          {signedIn ? <div className="mx-4 mb-6 border-t border-ink/[0.08] pt-3 md:hidden">{utloggning}</div> : null}
        </div>
      </div>
    </Sida>
  );
}

/**
 * Sektionens ram i skalet: rubriken (Geist halvfet; Fraunces står bara i sidhuvudet)
 * och beskrivningen ur registret, `atgarder` till höger om rubriken, `vyrad` under
 * den (sektionens flikar), och innehållet. Rubriken är sektionens `h2`, och
 * sektionen är en region med den som namn.
 */
export function Sektion({ atgarder, vyrad, children }: Readonly<{ atgarder?: React.ReactNode; vyrad?: React.ReactNode; children: React.ReactNode }>) {
  const { text } = useLocale();
  const sektion = useContext(SektionKontext);
  const id = useId();
  return (
    <section aria-labelledby={sektion ? id : undefined} className="flex flex-col">
      {sektion ? (
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 pt-4 sm:px-6 md:pt-5">
          <div className="min-w-0">
            {/* På telefon står sektionens namn redan i valet ovanför: rubriken finns kvar för skärmläsaren. */}
            <h2 id={id} className="sr-only break-words font-sans text-[1.125rem] font-semibold leading-7 tracking-normal text-ink md:not-sr-only">

              {text(sektion.namn)}
            </h2>
            {sektion.beskrivning ? <p className="mt-0.5 max-w-[68ch] text-[0.875rem] leading-relaxed text-ink-muted">{text(sektion.beskrivning)}</p> : null}
          </div>
          {atgarder ? <div className="flex flex-wrap items-center gap-2">{atgarder}</div> : null}
        </div>
      ) : null}
      {vyrad ? <div className="px-4 pt-3 sm:px-6">{vyrad}</div> : null}
      <div className="px-4 pb-8 pt-2 sm:px-6">{children}</div>
    </section>
  );
}
