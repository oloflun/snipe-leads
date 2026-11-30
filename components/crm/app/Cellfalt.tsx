"use client";

import { useEffect, useState } from "react";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";

/**
 * NYTT MÖNSTER (steg 4.9): en redigerbar cell i en tabell, som Twentys
 * (twenty-02). Astryx egna fält (`TextInput`, `TextArea`, `DateInput`) i liten
 * storlek, utan ram tills pekaren eller fokus når dem (`.crm-cellfalt`), så att
 * raden läses som en tabell och inte som ett formulär.
 *
 * Värdet sparas när fältet lämnas eller med Enter (fritext: Ctrl eller Cmd och
 * Enter), Esc ångrar. Faller sparningen står felet vid fältet och värdet går
 * tillbaka till det sparade. Ett nytt värde från servern skriver inte över det
 * någon håller på att skriva, och medan det sparas står det nya värdet kvar.
 * `las`: läsrollen ser värdet men kan inte ändra det.
 */
export function Cellfalt({
  etikett,
  varde,
  spara,
  las = false,
  lasSkal,
  typ = "text",
  platshallare = "-",
  maxLangd,
  dampad = false
}: Readonly<{
  /** Fältets namn för skärmläsare, med raden: "Kontaktperson, Exempelbolaget AB". */
  etikett: string;
  varde: string;
  /** Sparar värdet; svarar med felet på läsarens språk, eller null när det gick. */
  spara: (varde: string) => Promise<string | null>;
  las?: boolean;
  lasSkal?: string;
  typ?: "text" | "tel" | "email" | "fritext" | "datum";
  platshallare?: string;
  maxLangd?: number;
  /** Cellens andra rad (org.nr under namnet, mejlet under personen): mindre och dämpad text. */
  dampad?: boolean;
}>) {
  const [nu, setNu] = useState(varde);
  const [fokus, setFokus] = useState(false);
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  // Medan fältet har fokus eller sparar står det nya värdet kvar: annars hoppar fältet tillbaka till
  // det gamla tills servern svarat. Efter svaret bär `varde` det sparade (eller det gamla vid fel).
  useEffect(() => {
    if (!fokus && !sparar) setNu(varde);
  }, [varde, fokus, sparar]);

  async function sparaOmAndrat(nytt: string) {
    if (nytt === varde || las) return;
    setSparar(true);
    const f = await spara(nytt);
    setSparar(false);
    setFel(f);
    if (f) setNu(varde);
  }

  const status = fel ? ({ type: "error", message: fel } as const) : undefined;

  if (typ === "datum") {
    return (
      <DateInput
        label={etikett}
        isLabelHidden
        size="sm"
        value={nu ? (nu as ISODateString) : undefined}
        onChange={(x) => {
          const v = x ?? "";
          setNu(v);
          void sparaOmAndrat(v);
        }}
        weekStartsOn="mon"
        format="date"
        hasClear
        isDisabled={las}
        disabledMessage={las ? lasSkal : undefined}
        isLoading={sparar}
        status={status}
        width="100%"
        controlClassName="crm-cellfalt"
      />
    );
  }

  if (typ === "fritext") {
    return (
      <TextArea
        label={etikett}
        isLabelHidden
        value={nu}
        rows={1}
        placeholder={platshallare}
        htmlMaxLength={maxLangd}
        isReadOnly={las}
        status={status}
        width="100%"
        controlClassName="crm-cellfalt crm-cellfalt-fritext"
        onChange={(v) => setNu(v)}
        onFocus={() => {
          setFokus(true);
          setFel(null);
        }}
        onBlur={() => {
          setFokus(false);
          void sparaOmAndrat(nu.trim());
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setNu(varde);
            requestAnimationFrame(() => (e.target as HTMLElement).blur());
          }
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            (e.target as HTMLElement).blur();
          }
        }}
      />
    );
  }

  return (
    <TextInput
      label={etikett}
      isLabelHidden
      type={typ}
      size="sm"
      value={nu}
      placeholder={platshallare}
      isReadOnly={las}
      isLoading={sparar}
      status={status}
      width="100%"
      controlClassName={dampad ? "crm-cellfalt crm-cellfalt-dampad" : "crm-cellfalt"}
      onChange={(v) => setNu(maxLangd ? v.slice(0, maxLangd) : v)}
      onFocus={() => {
        setFokus(true);
        setFel(null);
      }}
      onBlur={() => {
        setFokus(false);
        void sparaOmAndrat(nu);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
        if (e.key === "Escape") {
          setNu(varde);
          const el = e.currentTarget;
          requestAnimationFrame(() => el.blur());
        }
      }}
    />
  );
}
