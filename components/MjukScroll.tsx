"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { startaHjulscroll } from "@/lib/hjulscroll";
import { scrollagare } from "@/lib/mjukscroll";

/**
 * Samma mjuka scroll på hela Snajp. Monteras i app/layout.tsx.
 *
 * Publika sidor: Lenis (smooth-scroll.js) mjukar fönstret. Förut laddades den bara av
 * startsidans rörelse, så den som öppnade /faq direkt fick en annan scroll. Den laddas
 * dynamiskt, eftersom den rör `window` vid import, och hämtas aldrig i produkten. Har
 * den redan laddats när besökaren går in i produkten släpper den hjulet där.
 *
 * Alla sidor utom kundernas chattar: lib/hjulscroll.ts mjukar det som rullar inuti sidan.
 */
let modul: Promise<typeof import("@/smooth-scroll.js")> | null = null;

export function MjukScroll() {
  const agare = scrollagare(usePathname());

  useEffect(() => (agare === "egen" ? undefined : startaHjulscroll(agare === "behallare")), [agare]);

  useEffect(() => {
    const lenis = agare === "fonster";
    if (!lenis && !modul) return;
    let avbruten = false;
    modul ??= import("@/smooth-scroll.js");
    modul.then(
      (m) => { if (!avbruten) m.satMjukscroll(lenis); },
      (e: unknown) => {
        // Importen föll: webbläsarens egen scroll gäller, och nästa sida försöker igen.
        modul = null;
        console.error("mjukscroll:", e);
      }
    );
    return () => { avbruten = true; };
  }, [agare]);

  return null;
}
