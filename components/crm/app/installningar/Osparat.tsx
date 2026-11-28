"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { uppraknat } from "@/lib/crm/felkoder";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Varningen innan man lämnar osparade ändringar (steg 4.5, för inställningarna i
 * fas 5 också). Varje formulär säger själv om det är ändrat (`useOsparat`), och
 * `OsparatSkydd` runt sidan frågar innan något av det försvinner:
 *
 * - en länk till en annan sida (sidofältet, kommandopalettens länkar, knappar med `href`),
 * - en flik på samma sida (`useLamna()(byt)`), där formuläret monteras av,
 * - omladdning och stängning (webbläsarens egen fråga, `beforeunload`).
 *
 * Frågan är en AlertDialog som säger vilka formulär som har osparat. Lämnar man
 * ändå glöms ändringarna; stannar man är allt kvar som det var.
 */

type Kontext = {
  rapportera: (nyckel: string, namn: Localized | null) => void;
  begar: (fortsatt: () => void) => void;
};

const OsparatKontext = createContext<Kontext | null>(null);

export function OsparatSkydd({ children }: Readonly<{ children: React.ReactNode }>) {
  const { text } = useLocale();
  const router = useRouter();
  const [osparat, setOsparat] = useState<Record<string, Localized>>({});
  const [fortsatt, setFortsatt] = useState<(() => void) | null>(null);
  const harOsparat = Object.keys(osparat).length > 0;
  const harRef = useRef(harOsparat);
  harRef.current = harOsparat;

  const rapportera = useCallback((nyckel: string, namn: Localized | null) => {
    setOsparat((o) => {
      if (namn) return o[nyckel] ? o : { ...o, [nyckel]: namn };
      if (!o[nyckel]) return o;
      const kvar = { ...o };
      delete kvar[nyckel];
      return kvar;
    });
  }, []);

  const begar = useCallback((gor: () => void) => {
    if (harRef.current) setFortsatt(() => gor);
    else gor();
  }, []);

  // Omladdning och stängning: webbläsaren ställer sin egen fråga.
  useEffect(() => {
    if (!harOsparat) return;
    const fore = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", fore);
    return () => window.removeEventListener("beforeunload", fore);
  }, [harOsparat]);

  // Länkar till en annan sida fångas före Next-länkens egen hantering (fångstfasen på dokumentet).
  useEffect(() => {
    if (!harOsparat) return;
    const klick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const lank = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!lank || lank.target === "_blank" || lank.hasAttribute("download")) return;
      const url = new URL(lank.href, window.location.href);
      if (url.protocol !== "http:" && url.protocol !== "https:") return;
      if (url.origin === window.location.origin && url.pathname === window.location.pathname) return;
      e.preventDefault();
      e.stopPropagation();
      setFortsatt(() => () => {
        if (url.origin === window.location.origin) router.push(`${url.pathname}${url.search}${url.hash}`);
        else window.location.assign(url.href);
      });
    };
    document.addEventListener("click", klick, true);
    return () => document.removeEventListener("click", klick, true);
  }, [harOsparat, router]);

  const varde = useMemo(() => ({ rapportera, begar }), [rapportera, begar]);
  const namn = Object.values(osparat);
  const lista = { sv: uppraknat(namn.map((n) => n.sv), "och"), en: uppraknat(namn.map((n) => n.en), "and") };

  return (
    <OsparatKontext.Provider value={varde}>
      {children}
      <AlertDialog
        isOpen={fortsatt != null}
        onOpenChange={(o) => !o && setFortsatt(null)}
        title={text({ sv: "Lämna utan att spara?", en: "Leave without saving?" })}
        description={text({
          sv: `Du har ändrat ${lista.sv} utan att spara. Ändringarna försvinner om du lämnar.`,
          en: `You have changed ${lista.en} without saving. The changes are lost if you leave.`
        })}
        actionLabel={text({ sv: "Lämna utan att spara", en: "Leave without saving" })}
        actionVariant="destructive"
        cancelLabel={text({ sv: "Stanna kvar", en: "Stay" })}
        onAction={() => {
          const gor = fortsatt;
          setFortsatt(null);
          setOsparat({});
          harRef.current = false;
          gor?.();
        }}
      />
    </OsparatKontext.Provider>
  );
}

/** Formuläret säger om det har osparade ändringar. `namn` är det frågan nämner ("målgruppen"). */
export function useOsparat(nyckel: string, namn: Localized, andrad: boolean) {
  const k = useContext(OsparatKontext);
  const namnRef = useRef(namn);
  namnRef.current = namn;
  useEffect(() => {
    k?.rapportera(nyckel, andrad ? namnRef.current : null);
  }, [k, nyckel, andrad]);
  useEffect(() => () => k?.rapportera(nyckel, null), [k, nyckel]);
}

/** Ett byte på samma sida (en flik) som ska frågas om först. Utan skydd runt sidan byts det direkt. */
export function useLamna(): (fortsatt: () => void) => void {
  const k = useContext(OsparatKontext);
  return k?.begar ?? ((gor) => gor());
}
