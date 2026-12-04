"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { HStack } from "@astryxdesign/core/Stack";
import { Step, Stepper } from "@astryxdesign/core/Stepper";
import { Text } from "@astryxdesign/core/Text";
import { useLocale } from "@/lib/i18n";

/**
 * NYTT MÖNSTER (steg 5.3): stegguiden. Ett flöde i några steg som man tar sig
 * igenom i ordning, med framsteget överst, valideringen per steg och Tillbaka och
 * Fortsätt i foten. Koppla inkorg (installningar/inkorgar/KopplaInkorg.tsx) är
 * den första; onboardingen i ett senare steg använder samma.
 *
 * Skillnaden mot `Importguide`: importguiden är en dialog vars steg drivs av
 * filen (läsning, kolumner, import), där den som använder den ritar foten själv.
 * Stegguiden äger navigeringen:
 *
 * - `steg`: stegens namn. Framsteget är Astryx `Stepper`; ett avklarat steg går
 *   att klicka på för att gå tillbaka, aldrig framåt.
 * - `validera(index)`: körs när man trycker Fortsätt. Svarar den falskt står man
 *   kvar, och den som använder guiden visar felen vid fälten. Ett steg utan
 *   validering går alltid vidare.
 * - `handling`: stegets egen primärknapp i stället för Fortsätt (Koppla inkorgen),
 *   när steget gör något och inte bara går vidare. Den som använder guiden byter
 *   steg själv när handlingen lyckats.
 * - `sista`: guiden är klar (utfallet står i steget). Foten har bara Klar, och
 *   ingen väg tillbaka.
 * - `upptagen`: något pågår. Dialogen går inte att stänga och knapparna står still
 *   (också Klar). Låt det som får pågå medan man stänger (en hämtning efter
 *   kopplingen) ligga utanför `upptagen`.
 * - Enter i ett fält gör samma sak som stegets primärknapp (Fortsätt eller
 *   `handling`), som i ett vanligt formulär. Ge därför inte fälten egen `onEnter`.
 * - `andrad` (valfri, standard falsk): det som fyllts i är inte sparat. Avbryt,
 *   Escape och krysset frågar då först ("Stäng utan att spara?"); en orörd guide,
 *   och Klar i sista steget, stänger direkt. Utan propen är beteendet det gamla.
 *   Sidbyten fångar `useOsparat` (installningar/Osparat.tsx), som guiden ska
 *   rapportera till samtidigt.
 *
 * Ett nytt steg flyttar fokus till stegets rubrik (`Stegrubrik` ur Importguide.tsx),
 * så att en skärmläsare inte står kvar på en knapp som är borta. `som="dialog"`
 * (standard) ritar guiden i en Dialog med Layout som BolagFormular; `som="sida"`
 * ritar samma delar i bladet, för en guide som är hela sidan.
 */
export function Stegguide({
  som = "dialog",
  oppen = true,
  titel,
  undertitel,
  steg,
  aktivt,
  onSteg,
  validera,
  handling,
  sista = false,
  upptagen = false,
  andrad = false,
  kanAvbryta = true,
  stang,
  children
}: Readonly<{
  som?: "dialog" | "sida";
  /** Bara för `som="dialog"`. */
  oppen?: boolean;
  titel: string;
  undertitel?: string;
  steg: string[];
  aktivt: number;
  onSteg: (index: number) => void;
  validera?: (index: number) => boolean;
  handling?: { label: string; onClick: () => void; isLoading?: boolean; isDisabled?: boolean; tooltip?: string; icon?: React.ReactNode };
  sista?: boolean;
  upptagen?: boolean;
  /** Osparat i guiden: stängningen frågar först. */
  andrad?: boolean;
  /**
   * Avbryt i första stegets fot (standard sant). Falskt för en guide som är hela
   * sidan och inte har något att stänga till (onboardingen, steg 5.17): första
   * steget har då bara Fortsätt, som dagens guide.
   */
  kanAvbryta?: boolean;
  stang: () => void;
  children: React.ReactNode;
}>) {
  const { text } = useLocale();
  const yta = useRef<HTMLDivElement>(null);
  const forsta = useRef(true);
  useEffect(() => {
    if (forsta.current) {
      forsta.current = false;
      return;
    }
    const id = window.setTimeout(() => yta.current?.querySelector<HTMLElement>("[data-stegrubrik]")?.focus(), 40);
    return () => window.clearTimeout(id);
  }, [aktivt]);

  const [fragaStang, setFragaStang] = useState(false);
  const stangOmFri = () => {
    if (upptagen) return;
    if (andrad && !sista) setFragaStang(true);
    else stang();
  };
  const fortsatt = () => {
    if (upptagen) return;
    if (validera && !validera(aktivt)) return;
    onSteg(Math.min(aktivt + 1, steg.length - 1));
  };
  const tillbaka = () => {
    if (!upptagen && aktivt > 0) onSteg(aktivt - 1);
  };
  // Enter i ett fält gör det stegets primärknapp gör: Fortsätt, eller stegets
  // handling (Koppla inkorgen). Bara fält i guidens egen yta (inte en popover som
  // ritas i en portal), inte textrutor, kryssrutor eller knappar, och inte mitt i
  // en teckensammansättning.
  const enter = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "Enter" || e.defaultPrevented || e.nativeEvent.isComposing || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey) return;
    const mal = e.target;
    if (!(mal instanceof HTMLInputElement) || !e.currentTarget.contains(mal)) return;
    if (["checkbox", "radio", "button", "submit", "reset", "file", "range", "color"].includes(mal.type)) return;
    if (mal.getAttribute("role") === "combobox" || mal.getAttribute("aria-expanded") === "true") return;
    e.preventDefault();
    if (sista || upptagen) return;
    if (handling) {
      if (!handling.isDisabled && !handling.isLoading) handling.onClick();
      return;
    }
    fortsatt();
  };

  const nummer = aktivt + 1;
  const antal = steg.length;
  const framsteg = (
    <Stepper
      activeStep={aktivt}
      label={text({ sv: "Stegen", en: "The steps" })}
      density="compact"
      indicatorPosition="on-track"
      horizontalOptions={{ minimumStepWidth: 72, collapsedVariant: "withLabel" }}
      onStepClick={(i) => {
        if (!sista && !upptagen && i < aktivt) onSteg(i);
      }}
    >
      {steg.map((s, i) => (
        <Step key={s} step={i} label={s} />
      ))}
    </Stepper>
  );

  const fot = (
    <HStack gap={2} wrap="wrap" vAlign="center">
      <span className="mr-auto">
        <Text type="supporting" color="secondary">
          {sista ? text({ sv: "Klart", en: "Done" }) : text({ sv: `Steg ${nummer} av ${antal}`, en: `Step ${nummer} of ${antal}` })}
        </Text>
      </span>
      {sista ? (
        <Button variant="primary" label={text({ sv: "Klar", en: "Done" })} onClick={stangOmFri} isDisabled={upptagen} />
      ) : (
        <>
          {aktivt > 0 ? (
            <Button variant="secondary" label={text({ sv: "Tillbaka", en: "Back" })} icon={<Icon icon={ArrowLeft} size="sm" />} onClick={tillbaka} isDisabled={upptagen} />
          ) : kanAvbryta ? (
            <Button variant="secondary" label={text({ sv: "Avbryt", en: "Cancel" })} onClick={stangOmFri} isDisabled={upptagen} />
          ) : null}
          {handling ? (
            <Button
              variant="primary"
              label={handling.label}
              icon={handling.icon}
              onClick={handling.onClick}
              isLoading={handling.isLoading}
              isDisabled={handling.isDisabled || upptagen}
              tooltip={handling.tooltip}
            />
          ) : (
            <Button variant="primary" label={text({ sv: "Fortsätt", en: "Continue" })} endContent={<Icon icon={ArrowRight} size="sm" />} onClick={fortsatt} isDisabled={upptagen} />
          )}
        </>
      )}
    </HStack>
  );

  const innehall = (
    // Tangentbordets Enter, inte en egen handling: knapparna i foten gör samma sak.
    <div ref={yta} className="flex flex-col gap-5" onKeyDown={enter}>
      {framsteg}
      {children}
    </div>
  );

  const fraga = (
    <AlertDialog
      isOpen={fragaStang}
      onOpenChange={(o) => !o && setFragaStang(false)}
      title={text({ sv: "Stäng utan att spara?", en: "Close without saving?" })}
      description={text({ sv: "Det du fyllt i är inte sparat och försvinner om du stänger.", en: "What you have filled in is not saved and is lost if you close." })}
      actionLabel={text({ sv: "Stäng utan att spara", en: "Close without saving" })}
      actionVariant="destructive"
      cancelLabel={text({ sv: "Fortsätt fylla i", en: "Keep editing" })}
      onAction={() => {
        setFragaStang(false);
        stang();
      }}
    />
  );

  if (som === "sida") {
    return (
      <Card padding={5} className="crm-kort">
        <section aria-label={titel} className="flex flex-col gap-5">
          {innehall}
          <div className="border-t border-ink/[0.08] pt-4">{fot}</div>
        </section>
        {fraga}
      </Card>
    );
  }

  return (
    <>
      <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={640}>
        <Layout
          header={<DialogHeader title={titel} subtitle={undertitel} onOpenChange={(o) => !o && stangOmFri()} />}
          content={<LayoutContent>{innehall}</LayoutContent>}
          footer={<LayoutFooter>{fot}</LayoutFooter>}
        />
      </Dialog>
      {fraga}
    </>
  );
}
