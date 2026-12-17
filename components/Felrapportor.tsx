"use client";

import { useEffect } from "react";
import { rapporteraFel, skaRapporteras, sparUrFel } from "@/lib/felrapport";

/**
 * Fångar oväntade svar på anrop från webbläsaren och skickar dem till Snajp
 * (lib/felrapport.ts, Antons beställning 2026-11-30).
 *
 * Monteras en gång i rotlayouten. Den lägger sig runt `window.fetch` och läser
 * bara svaret: anropet, svaret och felhanteringen i vyn är orörda. Det gör att
 * varje anrop i hela appen täcks på ett ställe, i dagens arbetsyta och i det
 * nya gränssnittet, i stället för att varje anropsfunktion ska komma ihåg det.
 *
 * Bara vårt eget API (`/api/...` på samma ursprung) räknas. Sidnavigeringar,
 * Nexts egna hämtningar och anrop till andra värdar lämnas ifred.
 */
export function Felfangare() {
  useEffect(() => {
    const w = window as Window & { __snajpFelfangare?: boolean };
    if (w.__snajpFelfangare) return;
    w.__snajpFelfangare = true;
    const riktig = window.fetch.bind(window);

    window.fetch = async (in_: RequestInfo | URL, init?: RequestInit) => {
      const svar = await riktig(in_, init);
      try {
        if (skaRapporteras(svar.status)) {
          const adress = new URL(svar.url || String(in_ instanceof Request ? in_.url : in_), window.location.href);
          if (adress.origin === window.location.origin && adress.pathname.startsWith("/api/")) {
            const metod = init?.method ?? (in_ instanceof Request ? in_.method : "GET");
            // Backendens referens står i felsvaret. Kroppen läses ur en kopia, så att vyn får sin orörd.
            void svar
              .clone()
              .json()
              .then((kropp: { referens?: unknown } | null) => (typeof kropp?.referens === "string" ? kropp.referens : null))
              .catch(() => null)
              .then((referens) => rapporteraFel({ kod: svar.status, vag: adress.pathname, metod, referens, feltyp: "fetch" }));
          }
        }
      } catch {
        // Rapporten får aldrig fälla anropet.
      }
      return svar;
    };
  }, []);
  return null;
}

/**
 * Felgränsernas rapport: felet som fick vyn att falla skickas till Snajp en
 * gång. Sökvägen, Nexts opaka `digest`, felklassen (`error.name`) och spåret
 * (filnamn, funktioner och rader, `sparUrFel`) följer med, aldrig felmeddelandet.
 */
export function useRapporteratFel(error: Error & { digest?: string }, pa = true) {
  useEffect(() => {
    if (pa)
      rapporteraFel({ kod: null, vag: window.location.pathname, referens: error.digest ?? null, feltyp: "felgrans", felnamn: error.name, spar: sparUrFel(error) });
  }, [error, pa]);
}
