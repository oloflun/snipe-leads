"use client";

import { useEffect, useState } from "react";
import { FELBESKED, FELRUBRIK, rapporteraFel, sparUrFel } from "@/lib/felrapport";

/**
 * Sista skyddsnätet: fångar fel i rotlayouten själv, där app/error.tsx inte
 * når. Renderas UTANFÖR layouten och måste därför bära sin egen <html>/<body>
 * — och kan inte lita på att globals.css laddats, därav inline-stilarna.
 *
 * ## Färgerna är literala OKLCH, inte hex, och inte gissade
 *
 * Utan globals.css finns inga `--ink`/`--paper`-variabler att peka på, så
 * värdena måste stå här. Första versionen hade hex jag skrev ur minnet
 * (#1f1d1a mot #faf7f2) och de bröt husets bärande regel: DESIGN.md säger
 * "warm ground, cool ink", alltså varmt papper (hue 88) och KALL ink
 * (hue 252). Min varma ink vände på precis det som gör paletten till vår.
 * Värdena nedan är kopierade ur app/globals.css.
 *
 * Samma princip som app/error.tsx i övrigt: inget felinnehåll visas. Felet
 * skickas till Snajp med Nexts opaka `digest` (lib/felrapport.ts), och
 * användaren får veta att supporten åtgärdar det.
 *
 * Språket: här finns ingen LocaleProvider (layouten har inte kört), så sidan
 * läser webbläsarens språk efter monteringen. Svenska tills dess.
 */

const PAPER = "oklch(0.965 0.008 88)";
const INK = "oklch(0.20 0.018 252)";
const INK2 = "oklch(0.28 0.018 252)";

export default function GlobalError({
  error,
  reset
}: Readonly<{
  error: Error & { digest?: string };
  reset: () => void;
}>) {
  const [sprak, setSprak] = useState<"sv" | "en">("sv");
  useEffect(() => {
    if (!navigator.language?.toLowerCase().startsWith("sv")) setSprak("en");
    rapporteraFel({ kod: null, vag: window.location.pathname, referens: error.digest ?? null, feltyp: "felgrans", felnamn: error.name, spar: sparUrFel(error) });
  }, [error]);
  return (
    <html lang={sprak}>
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          background: PAPER,
          color: INK,
          // Fraunces laddas via layouten, som inte kört här. Georgia är den
          // närmaste stationära serifen och står redan som fallback i
          // tailwind.config.ts font-display.
          fontFamily: "Georgia, 'Times New Roman', serif",
          padding: "24px"
        }}
      >
        <div style={{ maxWidth: "34rem", textAlign: "center" }}>
          <h1
            style={{
              fontSize: "2.5rem",
              lineHeight: 1.15,
              letterSpacing: "-0.02em",
              margin: 0,
              fontWeight: 600
            }}
          >
            {FELRUBRIK[sprak]}
          </h1>
          <p
            style={{
              fontSize: "17px",
              lineHeight: 1.8,
              marginTop: "16px",
              color: INK2,
              fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif"
            }}
          >
            {FELBESKED[sprak]}
          </p>
          <button
            type="button"
            onClick={reset}
            style={{
              marginTop: "32px",
              minHeight: "44px",
              padding: "0 24px",
              borderRadius: "8px",
              border: "none",
              background: INK,
              color: PAPER,
              fontSize: "15px",
              fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif",
              cursor: "pointer"
            }}
          >
            {sprak === "sv" ? "Försök igen" : "Try again"}
          </button>
        </div>
      </body>
    </html>
  );
}
