"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { uppraknat } from "@/lib/crm/felkoder";
import { sattSkrivvakt } from "@/lib/crm/iris/installningar";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Varningen innan man lämnar osparade ändringar (steg 4.5, för inställningarna i
 * fas 5 också). Varje formulär säger själv om det är ändrat (`useOsparat`), och
 * `OsparatSkydd` runt sidan frågar innan något av det försvinner:
 *
 * - en länk till en annan sida (`<a href>`: sidofältet, knappar med `href`),
 * - kommandopalettens Gå till och Skapa (`lamnaSidan`, som paletten anropar före `router.push`),
 * - en flik på samma sida (`useLamna()(byt)`), där formuläret monteras av,
 * - omladdning och stängning (webbläsarens egen fråga, `beforeunload`).
 *
 * Det som INTE fångas: webbläsarens Bakåt och Framåt, och andra `router.push`
 * utanför paletten. Där försvinner osparade ändringar utan fråga.
 *
 * Frågan är en AlertDialog som säger vilka formulär som har osparat. Lämnar man
 * ändå glöms ändringarna; stannar man är allt kvar som det var.
 *
 * Identitetsbyten (INV-SEC-014, DashboardContext.tsx): ett kundbyte laddar om
 * fliken hårt. Då frågar `beforeunload` inte, så att omladdningen aldrig stoppas
 * och lämnar förra kundens formulär kvar. Bytet märks på identitetskanalen (ett
 * byte i en annan flik, eller i samma flik när meddelandet hunnit fram) och på
 * skrivvakten, som jämför sidans identitet med `/api/snajp-support/identitet`
 * före varje anrop som skriver och vägrar när de skiljer sig. Ett byte i samma
 * flik kan hinna visa webbläsarens fråga en gång innan meddelandet kommer fram;
 * stannar man då, sparas ändå ingenting hos den nya kunden.
 */

type Kontext = {
  rapportera: (nyckel: string, namn: Localized | null) => void;
  begar: (fortsatt: () => void) => void;
};

const OsparatKontext = createContext<Kontext | null>(null);

/** Samma namn som DashboardContext.tsx (IDENTITETSKANAL och IDENTITET_HUVUD). */
const IDENTITETSKANAL = "snajp-identitet";
const IDENTITET_HUVUD = "X-Snajp-Identitet";

const BYTT: Localized = {
  sv: "Du har bytt arbetsyta sedan sidan öppnades, så ingenting sparades. Ladda om sidan.",
  en: "You have switched workspace since the page was opened, so nothing was saved. Reload the page."
};

/** Skyddet som visas just nu, för det som ligger utanför sidan (kommandopaletten). */
let aktivtSkydd: ((fortsatt: () => void) => void) | null = null;

/**
 * Navigering till `mal` från något utanför sidans träd (kommandopaletten): frågar
 * först om sidan har osparade ändringar. Utan skydd, eller till samma sida, körs
 * `gor` direkt.
 */
export function lamnaSidan(mal: string, gor: () => void): void {
  const sammaSida = typeof window !== "undefined" && new URL(mal, window.location.href).pathname === window.location.pathname;
  if (!aktivtSkydd || sammaSida) gor();
  else aktivtSkydd(gor);
}

export function OsparatSkydd({ children }: Readonly<{ children: React.ReactNode }>) {
  const { text } = useLocale();
  const router = useRouter();
  const { identitet } = useDashboard();
  const [osparat, setOsparat] = useState<Record<string, Localized>>({});
  const [fortsatt, setFortsatt] = useState<(() => void) | null>(null);
  const harOsparat = Object.keys(osparat).length > 0;
  const harRef = useRef(harOsparat);
  harRef.current = harOsparat;
  // Ett identitetsbyte har startats (kanalen) eller bekräftats (skrivvakten).
  const bytetStartat = useRef(false);
  const bytetBekraftat = useRef(false);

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

  // Kommandopaletten ligger i skalet, utanför sidans kontext: den når skyddet härigenom.
  useEffect(() => {
    aktivtSkydd = begar;
    return () => {
      if (aktivtSkydd === begar) aktivtSkydd = null;
    };
  }, [begar]);

  // Identitetskanalen: en annan flik (eller den här) har bytt kund, vy eller loggat ut.
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const lyssnare = new BroadcastChannel(IDENTITETSKANAL);
    lyssnare.onmessage = () => {
      bytetStartat.current = true;
    };
    return () => lyssnare.close();
  }, []);

  // Skrivvakten: inget anrop som skriver går iväg om identiteten inte längre är sidans.
  useEffect(() => {
    return sattSkrivvakt(async () => {
      if (bytetBekraftat.current) throw new CrmFel(BYTT, 409, "identitet_bytt");
      // Utan identitet (förhandsvisningen, ett fallet uppslag) finns inget att jämföra med, som i DashboardContext.
      if (!identitet) return;
      const svar = await fetch("/api/snajp-support/identitet", { cache: "no-store" }).catch(() => null);
      const aktuell = svar?.headers.get(IDENTITET_HUVUD);
      if (aktuell && aktuell !== identitet) {
        bytetStartat.current = true;
        bytetBekraftat.current = true;
        throw new CrmFel(BYTT, 409, "identitet_bytt");
      }
    });
  }, [identitet]);

  // Omladdning och stängning: webbläsaren ställer sin egen fråga, utom när ett identitetsbyte laddar om fliken.
  useEffect(() => {
    if (!harOsparat) return;
    const fore = (e: BeforeUnloadEvent) => {
      if (bytetStartat.current) return;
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
