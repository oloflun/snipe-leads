"use client";

import { useEffect, useState } from "react";
import { ForhandsramYta } from "@/components/snajp/KaForhandsram";
import { useLocale } from "@/lib/i18n";

/**
 * Förhandsvisning av ramen kunden ser den kodande agentens rättning i (planen 2026-12-04, del L
 * steg L8), utan databas och utan inloggning. Bara ytan: rubriken, beskedet, Stäng och den
 * avgränsade ramen, här med CRM:ets egen förhandsvisning inuti (påhittade data, samma ursprung).
 *
 * I appen visas ramen av `KaForhandsram` bara när brytaren `NEXT_PUBLIC_KA_PA` är på och adressen är
 * en förhandsmiljö; där läser ramen kundens riktiga data genom appen. Den vägen prövas i
 * `lib/crm/forhandsram.test.ts`, inte här.
 *
 * `?vy=` väljer vyn i ramen, till exempel `?vy=kalender`. Standard är `oversikt`.
 */
export default function ForhandsramForhandsvisning() {
  const { text } = useLocale();
  const [oppen, setOppen] = useState(true);
  const [vy, setVy] = useState("oversikt");
  useEffect(() => {
    const vald = new URLSearchParams(window.location.search).get("vy");
    if (vald && /^[a-z/-]{1,40}$/.test(vald)) setVy(vald);
  }, []);
  return oppen ? (
    <ForhandsramYta adress={`/forhandsvisning/crm/${vy}`} stang={() => setOppen(false)} />
  ) : (
    <main className="p-6">
      <button type="button" className="underline" onClick={() => setOppen(true)}>
        {text({ sv: "Öppna ramen igen", en: "Open the frame again" })}
      </button>
    </main>
  );
}
