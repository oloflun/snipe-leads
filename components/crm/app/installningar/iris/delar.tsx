"use client";

import { createContext, useCallback, useContext, useState } from "react";
import { Switch } from "@astryxdesign/core/Switch";
import type { Konfig, Konfigandring } from "@/lib/crm/iris/installningar";
import { feltext } from "@/lib/crm/iris/installningar";
import { sparfeltext } from "@/lib/crm/sparfel";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Det Iris inställningars sektioner delar (steg 4.5): konfigen som sidan hämtat
 * en gång, sparningen mot `PUT /leads/config` och skrivrätten. En sektion får
 * allt härifrån, så att den går att lyfta in i inställningsskalet (steg 5.1)
 * utan att skrivas om: skalet behöver bara ge samma kontext.
 */

export type Skrivratt = { far: boolean; skal: string | null };

export type IrisKonfigLage = {
  konfig: Konfig;
  /**
   * Sparar en ändring. `optimistiskt` visas direkt och tas tillbaka om sparningen
   * faller. Kastar backendens fel (`CrmFel`, med fältfelen i `falt`).
   */
  spara: (andring: Konfigandring, optimistiskt?: Partial<Konfig>) => Promise<void>;
  skriv: Skrivratt;
  /** Roten vyerna ligger under: `/dashboard`, eller förhandsvisningens. */
  bas: string;
};

export const IrisKonfigKontext = createContext<IrisKonfigLage | null>(null);

export function useIrisKonfig(): IrisKonfigLage {
  const lage = useContext(IrisKonfigKontext);
  if (!lage) throw new Error("useIrisKonfig outside IrisKonfigKontext");
  return lage;
}

export const SPARAT: Localized = { sv: "Sparat.", en: "Saved." };

/**
 * Ett korts sparning: om något sparas just nu, och utfallet. Utfallet står kvar
 * tills nästa ändring i samma kort, i kortets statusregion (`Utfallsrad`).
 */
export function useKortsparning() {
  const [sparar, setSparar] = useState(false);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  const kor = useCallback(async (gor: () => Promise<void>, klart: Localized = SPARAT): Promise<boolean> => {
    setSparar(true);
    setUtfall(null);
    try {
      await gor();
      setUtfall({ text: klart, fel: false });
      return true;
    } catch (orsak) {
      // Ett fel som kortet redan satt vid sitt fält (`VisatVidFalt`) upprepas inte här.
      setUtfall({ text: sparfeltext(orsak, feltext), fel: true });
      return false;
    } finally {
      setSparar(false);
    }
  }, []);
  return { sparar, utfall, setUtfall, kor };
}

/**
 * Kortets nedersta rad: utfallet till vänster i en statusregion som finns hela
 * tiden (den byter bara text), och knapparna till höger.
 */
export function Utfallsrad({ utfall, children }: Readonly<{ utfall: { text: Localized; fel: boolean } | null; children?: React.ReactNode }>) {
  const { text } = useLocale();
  return (
    <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
      <span role="status" className={`mr-auto min-w-0 text-[0.8125rem] leading-5 ${utfall?.fel ? "text-danger" : "text-ink-muted"}`}>
        {utfall ? text(utfall.text) : ""}
      </span>
      {children}
    </div>
  );
}

/**
 * Ett val som gäller direkt (Astryx `Switch`): etiketten och förklaringen till
 * vänster, växeln till höger. Raderna står under varandra med en hårlinje emellan.
 */
export function Vaxelrad({
  etikett,
  beskrivning,
  varde,
  onByt,
  upptagen,
  skriv
}: Readonly<{
  etikett: string;
  beskrivning?: string;
  varde: boolean;
  onByt: (v: boolean) => void;
  upptagen: boolean;
  skriv: Skrivratt;
}>) {
  return (
    <div className="crm-vaxelrad py-3">
      <Switch
        label={etikett}
        description={beskrivning}
        value={varde}
        onChange={(v) => onByt(v)}
        labelPosition="start"
        labelSpacing="spread"
        width="100%"
        isDisabled={!skriv.far || upptagen}
        disabledMessage={skriv.skal ?? undefined}
      />
    </div>
  );
}
