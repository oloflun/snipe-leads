"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "@astryxdesign/core/Link";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import {
  BEREDSKAP_ANDRAD,
  beredskapForKo,
  beredskapStart,
  beredskapSvar,
  kravlank,
  kravtext,
  stangerGodkann,
  tomtBeredskapslage,
  type Beredskap,
  type Beredskapslage,
  type Krav
} from "@/lib/crm/beredskap";
import { farValjaMejlvag } from "@/lib/crm/mejl";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale } from "@/lib/i18n";

/**
 * Utskicksberedskapen (P1 Redo att skicka, lib/crm/beredskap.ts) för en yta i
 * CRM:et. Med `ko` (köpostens id) gäller `galler` just det utkastets mottagare.
 * Läses om när kundens uppgifter sparats (`BEREDSKAP_ANDRAD`), så att Kom
 * igång och Godkänn öppnas i samma stund som fältet fylls i.
 *
 * Ett fel ger `null` och `fel`: ytan visar då inget om beredskapen hellre än
 * en gissning, och sändspärren står kvar som skyddet. Det gäller också när en
 * omläsning faller: ett tidigare svar står inte kvar som ett lås.
 *
 * Läget och dess övergångar bor i lib/crm/beredskap.ts (`Beredskapslage`): ett
 * nytt utkast börjar tomt, och bara svaret på den senast startade hämtningen
 * räknas. `levande` kastar svar som kommer efter att ytan stängts.
 */
export function useBeredskap(ko?: string | null, aktiv = true): { beredskap: Beredskap | null; laddad: boolean; fel: boolean; ladda: () => void } {
  const nyckel = ko ?? "";
  const [lage, setLage] = useState<Beredskapslage>(() => tomtBeredskapslage(nyckel));
  const lopnr = useRef(0);
  const levande = useRef(true);

  useEffect(() => {
    levande.current = true;
    return () => {
      levande.current = false;
    };
  }, []);

  const ladda = useCallback(() => {
    if (!aktiv) return;
    const nr = ++lopnr.current;
    setLage((l) => beredskapStart(l, nyckel, nr));
    const fraga = nyckel ? `?ko=${encodeURIComponent(nyckel)}` : "";
    const klar = (svar: Beredskap | null) => {
      if (levande.current) setLage((l) => beredskapSvar(l, nyckel, nr, svar));
    };
    irisAnrop<Beredskap>(`/leads/beredskap${fraga}`)
      .then((b) => klar(b))
      .catch(() => klar(null));
  }, [nyckel, aktiv]);

  useEffect(() => {
    ladda();
  }, [ladda]);

  // Läget för utkastet som visas NU: före effekten efter ett byte hör `lage` till det förra.
  const { beredskap, laddad, fel } = aktiv ? beredskapForKo(lage, nyckel) : tomtBeredskapslage(nyckel);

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
  // Den som inte får välja hur kunden skickar (säljare, läsare) får veta att en admin behöver göra det (tillägg A punkt 6).
  const farValja = farValjaMejlvag(useDashboard());
  const stopp = stangerGodkann(beredskap);
  return { stopp, skal: stopp.length ? text(kravtext(stopp[0], farValja)) : null };
}

/**
 * Ett krav som stoppar utskicket, med vägen till fältet som åtgärdar det. Står
 * ovanför utkastet (panelen), i bekräftelsen och i felraden efter ett stopp.
 */
export function Kravnotis({ krav, bas, kompakt = false }: Readonly<{ krav: Krav; bas: string; kompakt?: boolean }>) {
  const { text } = useLocale();
  const lage = useDashboard();
  // Länken till fältet, eller beskedet när ingen länk hjälper: ägaren behöver välja, eller Snajp ordnar det.
  const far = farValjaMejlvag(lage);
  const lank = kravlank(krav, bas, lage.products, far);
  return (
    <p
      data-krav={krav.nyckel}
      role="note"
      className={`${kompakt ? "" : "crm-kallkort crm-ton-ockra rounded-[12px] px-4 py-3 "}text-[0.875rem] leading-relaxed text-ink2`}
    >
      {/* Den som inte får åtgärda kravet får den korta texten, samma som knappens förklaring (bildfynd B7). */}
      {krav.atgardas_av === "agare" && !far ? text(kravtext(krav, false)) : (
        <>
          {text(krav.lage)}{" "}
          {lank?.href ? <Link href={lank.href}>{text(lank.etikett)}</Link> : lank?.not ? text(lank.not) : null}
        </>
      )}
    </p>
  );
}
