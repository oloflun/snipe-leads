"use client";

import { useEffect, useRef } from "react";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { FileInput } from "@astryxdesign/core/FileInput";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Step, Stepper } from "@astryxdesign/core/Stepper";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { useSmal } from "@/components/crm/app/kit";
import { useLocale } from "@/lib/i18n";

/**
 * NYTT MÖNSTER (steg 4.9): uppladdning och import i steg, efter Twentys import
 * (twenty-09). En gång här, så att Leads › Listor, Kundtjänst och Kvitton
 * använder samma: en Dialog med Layout som BolagFormular, stegen överst
 * (Astryx `Stepper`), stegets innehåll och knapparna i foten.
 *
 * Delarna:
 * - `Importguide`: ramen. Ett nytt steg flyttar fokus till stegets rubrik
 *   (`Stegrubrik`), så att en skärmläsare inte står kvar på en knapp som är borta.
 *   Dialogen stängs inte medan något pågår (`upptagen`).
 * - `Filval`: dra och släpp eller välj en fil (Astryx `FileInput` som dropzon).
 * - `Kolumnkoppling`: varje kolumn i filen, exempel ur den, och vad den blir.
 * - `Importforlopp`: "Importerar 500 av 1 200" med stapel.
 *
 * Tolkningen av filen och fälten hör till den som använder guiden (för leads:
 * `lib/leads/import*.ts`); guiden vet ingenting om bolag.
 */
export function Importguide({
  oppen,
  titel,
  undertitel,
  steg,
  aktivt,
  upptagen,
  stang,
  fot,
  children
}: Readonly<{
  oppen: boolean;
  titel: string;
  undertitel?: string;
  /** Stegens namn i ordning. */
  steg: string[];
  /** Det aktiva stegets index. */
  aktivt: number;
  /** Något pågår (läsning, granskning, import): dialogen går inte att stänga. */
  upptagen: boolean;
  stang: () => void;
  /** Stegets knappar, i foten. */
  fot: React.ReactNode;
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
    // Ett nytt steg: fokus till dess rubrik (LK-100).
    const id = window.setTimeout(() => yta.current?.querySelector<HTMLElement>("[data-stegrubrik]")?.focus(), 40);
    return () => window.clearTimeout(id);
  }, [aktivt]);
  const stangOmFri = () => {
    if (!upptagen) stang();
  };
  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={880}>
      <Layout
        header={<DialogHeader title={titel} subtitle={undertitel} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <div ref={yta} className="flex flex-col gap-5">
              <Stepper activeStep={aktivt} label={text({ sv: "Importens steg", en: "Import steps" })} density="compact" indicatorPosition="on-track" horizontalOptions={{ minimumStepWidth: 72, collapsedVariant: "withLabel" }}>
                {steg.map((s, i) => (
                  <Step key={s} step={i} label={s} />
                ))}
              </Stepper>
              {children}
            </div>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2} wrap="wrap">
              {fot}
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

/** Stegets rubrik och en dämpad rad under. Rubriken tar fokus när steget byts. */
export function Stegrubrik({ rubrik, rad }: Readonly<{ rubrik: string; rad?: string | null }>) {
  return (
    <div className="flex flex-col gap-1">
      <h3 data-stegrubrik tabIndex={-1} className="crm-autofokus font-sans text-[1rem] font-semibold tracking-normal text-ink">
        {rubrik}
      </h3>
      {rad ? (
        <Text type="supporting" color="secondary">
          {rad}
        </Text>
      ) : null}
    </div>
  );
}

/**
 * Filen in: dra och släpp eller välj. Inget skickas någonstans här; den som
 * använder guiden läser filen i webbläsaren (`onFil`).
 *
 * Format och storlek prövas av den som läser filen, inte av `FileInput`: Astryx
 * egen kontroll (`accept`, `maxSize`) avvisar filen med en allmän engelsk text
 * innan tolkningen hunnit säga vad som är fel och vad man gör åt det (för leads
 * `lasImportfil` med `FELTEXT`). Därför får fältet inga sådana gränser, och
 * felet visas i `fel`.
 */
export function Filval({
  label,
  beskrivning,
  laser,
  fel,
  isDisabled,
  disabledMessage,
  onFil,
  onFiler
}: Readonly<{
  label: string;
  beskrivning: string;
  laser: boolean;
  fel: string | null;
  isDisabled?: boolean;
  disabledMessage?: string;
  onFil?: (fil: File) => void;
  /** Flera filer på en gång (steg 5.2, kunskapsbasens textfiler). Med den tar fältet emot flera. */
  onFiler?: (filer: File[]) => void;
}>) {
  return (
    <FileInput
      label={label}
      description={beskrivning}
      mode="dropzone"
      value={null}
      isMultiple={onFiler != null}
      onChange={(f) => {
        const filer = Array.isArray(f) ? f : f ? [f] : [];
        if (onFiler) {
          if (filer.length) onFiler(filer);
          return;
        }
        if (filer[0]) onFil?.(filer[0]);
      }}
      isLoading={laser}
      isDisabled={isDisabled || laser}
      disabledMessage={disabledMessage}
      status={fel ? { type: "error", message: fel } : undefined}
      width="100%"
    />
  );
}

export type Filkolumn = { index: number; rubrik: string; exempel: string };

/**
 * Kolumnkopplingen: en rad per kolumn i filen med rubriken, upp till tre
 * exempel och valet av fält. På telefon står exemplen under rubriken.
 */
export function Kolumnkoppling({
  kolumner,
  val,
  alternativ,
  onVal,
  isDisabled
}: Readonly<{
  kolumner: Filkolumn[];
  val: string[];
  alternativ: { value: string; label: string }[];
  onVal: (index: number, varde: string) => void;
  isDisabled?: boolean;
}>) {
  const { text } = useLocale();
  const smal = useSmal();
  const valet = (k: Filkolumn) => (
    <Selector
      label={text({ sv: `${k.rubrik} blir`, en: `${k.rubrik} becomes` })}
      isLabelHidden
      size="sm"
      value={val[k.index] ?? ""}
      onChange={(v) => v && onVal(k.index, v)}
      options={alternativ}
      width="100%"
      isDisabled={isDisabled}
    />
  );
  if (smal) {
    // Ingen Astryx List här: varje rad bär ett val, och ListItem lägger beskrivningen i ett span som läses upp som text.
    return (
      <ul className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]" aria-label={text({ sv: "Kolumner i filen", en: "Columns in the file" })}>
        {kolumner.map((k) => (
          <li key={k.index} className="flex flex-col gap-2 py-3">
            <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{k.rubrik}</span>
            {k.exempel ? <span className="min-w-0 break-words text-[0.8125rem] text-ink-muted">{k.exempel}</span> : null}
            {valet(k)}
          </li>
        ))}
      </ul>
    );
  }
  const kol: TableColumn<Filkolumn>[] = [
    { key: "rubrik", header: text({ sv: "Kolumn i filen", en: "Column in the file" }), width: proportional(1, { minWidth: 160 }), renderCell: (k) => <span className="block truncate font-semibold text-ink">{k.rubrik}</span> },
    { key: "exempel", header: text({ sv: "Exempel", en: "Examples" }), width: proportional(1.4, { minWidth: 180 }), renderCell: (k) => <span className="block truncate text-ink-muted" title={k.exempel}>{k.exempel || "-"}</span> },
    { key: "val", header: text({ sv: "Blir", en: "Becomes" }), width: pixel(250), renderCell: valet }
  ];
  return (
    <div className="crm-tabell crm-tabell-utan-val crm-tabellram overflow-hidden">
      <Table<Filkolumn> data={kolumner} columns={kol} idKey="index" density="balanced" dividers="rows" textOverflow="truncate" />
    </div>
  );
}

/** Förloppet medan raderna skickas i satser. Räknaren läses inte upp vid varje sats, bara utfallet. */
export function Importforlopp({ klara, totalt, etikett }: Readonly<{ klara: number; totalt: number; etikett: string }>) {
  return (
    <div className="flex flex-col gap-2" aria-live="off">
      <Text type="supporting" color="secondary">
        <span className="tabular-nums">{etikett}</span>
      </Text>
      <ProgressBar label={etikett} isLabelHidden value={klara} max={Math.max(1, totalt)} />
    </div>
  );
}
