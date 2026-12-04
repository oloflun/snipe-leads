"use client";

import { useCallback, useEffect, useState } from "react";
import { Link } from "@astryxdesign/core/Link";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { BEREDSKAP_ANDRAD, kravHref, stangerGodkann, type Beredskap, type Krav } from "@/lib/crm/beredskap";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale } from "@/lib/i18n";

/**
 * Utskicksberedskapen (P1 Redo att skicka, lib/crm/beredskap.ts) för en yta i
 * CRM:et. Med `ko` (köpostens id) gäller `galler` just det utkastets mottagare.
 * Läses om när kundens uppgifter sparats (`BEREDSKAP_ANDRAD`), så att Kom
 * igång och Godkänn öppnas i samma stund som fältet fylls i.
 *
 * Ett fel ger `null` och `fel`: ytan visar då inget om beredskapen hellre än
 * en gissning, och sändspärren står kvar som skyddet.
 */
export function useBeredskap(ko?: string | null, aktiv = true): { beredskap: Beredskap | null; laddad: boolean; fel: boolean; ladda: () => void } {
  const [beredskap, setBeredskap] = useState<Beredskap | null>(null);
  const [laddad, setLaddad] = useState(false);
  const [fel, setFel] = useState(false);

  const ladda = useCallback(() => {
    if (!aktiv) return;
    const fraga = ko ? `?ko=${encodeURIComponent(ko)}` : "";
    irisAnrop<Beredskap>(`/leads/beredskap${fraga}`)
      .then((b) => {
        setBeredskap(b);
        setFel(false);
      })
      .catch(() => setFel(true))
      .finally(() => setLaddad(true));
  }, [ko, aktiv]);

  useEffect(() => {
    ladda();
  }, [ladda]);

  useEffect(() => {
    if (!aktiv) return;
    const lyssna = () => ladda();
    window.addEventListener(BEREDSKAP_ANDRAD, lyssna);
    return () => window.removeEventListener(BEREDSKAP_ANDRAD, lyssna);
  }, [ladda, aktiv]);

  return { beredskap, laddad, fel, ladda };
}

/** Säg till varje yta som visar beredskapen att läsa om den. */
export function meddelaBeredskapAndrad(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(BEREDSKAP_ANDRAD));
}

/**
 * Det som stänger Godkänn för ett utkast (köpostens id): kraven som stoppar just
 * dess mottagare, utom testläget som Godkänn redan hanterar. `skal` är knappens
 * tooltip. Utan köpost, eller medan beredskapen hämtas, stängs ingenting:
 * sändspärren står kvar som skyddet och säger samma sak efter klicket.
 */
export function useGodkannSparr(ko: string | null): { stopp: Krav[]; skal: string | null } {
  const { text } = useLocale();
  const { beredskap } = useBeredskap(ko, Boolean(ko));
  const stopp = stangerGodkann(beredskap);
  return { stopp, skal: stopp.length ? text(stopp[0].lage) : null };
}

/**
 * Ett krav som stoppar utskicket, med vägen till fältet som åtgärdar det. Står
 * ovanför utkastet (panelen), i bekräftelsen och i felraden efter ett stopp.
 */
export function Kravnotis({ krav, bas, kompakt = false }: Readonly<{ krav: Krav; bas: string; kompakt?: boolean }>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  const href = kravHref(krav, bas, products);
  return (
    <p
      data-krav={krav.nyckel}
      role="note"
      className={`${kompakt ? "" : "crm-kallkort crm-ton-ockra rounded-[12px] px-4 py-3 "}text-[0.875rem] leading-relaxed text-ink2`}
    >
      {text(krav.lage)}{" "}
      {href && krav.atgard ? (
        <Link href={href}>{text(krav.atgard.etikett)}</Link>
      ) : krav.atgardas_av === "snajp" ? (
        text({ sv: "Snajp ordnar det.", en: "Snajp sorts it out." })
      ) : null}
    </p>
  );
}
