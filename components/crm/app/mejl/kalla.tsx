"use client";

import { useCallback, useEffect, useState } from "react";
import { meddelaBeredskapAndrad } from "@/components/crm/app/beredskap";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { MEJL_ANDRAT, Svarsordning, farValjaMejlvag, type Domankonfig, type Mejloversikt, type Mejlval } from "@/lib/crm/mejl";
import { useLocale } from "@/lib/i18n";
import { useSkrivratt, type Skrivratt } from "@/components/crm/app/kit";

/**
 * Mejlinställningarnas anrop (P2 och tillägg A): översikten (`GET /mejl`), valet
 * (`PUT /mejl/val`), en avsändare (`PUT /mejl/avsandare/{id}`) och domänen hos
 * mejlleverantören (`/sending-domain`). Sidan Inställningar › Mejl och rutan Välj
 * hur ni skickar läser samma översikt och säger till varandra när något ändrats
 * (`MEJL_ANDRAT`), och beredskapen (Kom igång, Godkänn) läser om sina krav.
 */

export const mejlanrop = {
  oversikt: () => irisAnrop<Mejloversikt>("/mejl"),
  valj: (mejlval: Mejlval, vidare_till?: string) =>
    irisAnrop<Mejloversikt>("/mejl/val", { method: "PUT", body: JSON.stringify(vidare_till ? { mejlval, vidare_till } : { mejlval }) }),
  andra: (id: string, falt: { namn?: string; svarslage?: "via_snajp" | "direkt"; vidare_till?: string; standard?: true }) =>
    irisAnrop<Mejloversikt>(`/mejl/avsandare/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(falt) }),
  doman: () => irisAnrop<{ domain: Domankonfig | null }>("/sending-domain").then((s) => s?.domain ?? null),
  laggTillDoman: (kropp: { domain: string; from_local_part: string; from_name: string; reply_to: string }) =>
    irisAnrop<Domankonfig>("/sending-domain", { method: "POST", body: JSON.stringify(kropp) }),
  kontrolleraDoman: () => irisAnrop<Domankonfig>("/sending-domain/verify", { method: "POST" })
};

/** Säger till sidan, rutan och beredskapen att mejlinställningarna ändrats. */
export function meddelaMejlAndrat(o: Mejloversikt) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<Mejloversikt>(MEJL_ANDRAT, { detail: o }));
  meddelaBeredskapAndrad();
}

/**
 * Översikten, läst en gång och hållen i takt med ändringar från andra ytor.
 * `pa` falskt läser ingenting (rutan för den som inte får välja).
 */
export function useMejloversikt(pa = true) {
  const [oversikt, setOversikt] = useState<Mejloversikt | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(false);
  // Ett svar i fel ordning skriver aldrig över ett nyare läge (lib/crm/mejl.ts: Svarsordning).
  const [ordning] = useState(() => new Svarsordning());

  const hamta = useCallback(async () => {
    if (!pa) return null;
    const nr = ordning.start();
    setLaddar(true);
    setFel(null);
    try {
      const o = await mejlanrop.oversikt();
      if (ordning.galler(nr)) setOversikt(o);
      return o;
    } catch (orsak) {
      if (ordning.galler(nr)) setFel(orsak);
      return null;
    } finally {
      if (ordning.galler(nr)) setLaddar(false);
    }
  }, [pa, ordning]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  useEffect(() => {
    const vidAndring = (h: Event) => {
      const o = (h as CustomEvent<Mejloversikt>).detail;
      if (!o || typeof o !== "object") return;
      ordning.skrivet();
      setOversikt(o);
      setLaddar(false);
    };
    window.addEventListener(MEJL_ANDRAT, vidAndring);
    return () => window.removeEventListener(MEJL_ANDRAT, vidAndring);
  }, [ordning]);

  /** En skrivning svarade med den nya översikten: den gäller här och överallt annars. */
  const satt = useCallback((o: Mejloversikt) => {
    ordning.skrivet();
    setOversikt(o);
    setLaddar(false);
    meddelaMejlAndrat(o);
  }, [ordning]);

  return { oversikt, fel, laddar, hamta, satt };
}

/**
 * Får den som tittar ändra hur kunden skickar, och varför inte. Läsrollen och
 * kundbesöket får sina vanliga skäl (`useSkrivratt`); en demo ändrar ingenting,
 * och en medlem som inte äger arbetsytan får veta att en admin väljer
 * (tillägg A punkt 2). Spärren sitter i proxyn (lib/crm/mejl.ts: `mejlsparr`).
 */
export function useMejlratt(): Skrivratt {
  const { text } = useLocale();
  const lage = useDashboard();
  const skriv = useSkrivratt("stangt");
  if (!skriv.far) return skriv;
  if (lage.isDemo || lage.vy === "demo") return { far: false, skal: text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }) };
  if (!farValjaMejlvag(lage)) {
    return {
      far: false,
      skal: text({ sv: "En admin behöver välja hur ni skickar. Be arbetsytans ägare.", en: "An admin needs to choose how you send. Ask the workspace owner." })
    };
  }
  return { far: true, skal: null };
}
