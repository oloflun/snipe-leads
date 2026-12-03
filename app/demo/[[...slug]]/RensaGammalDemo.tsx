"use client";

import { useEffect } from "react";

/**
 * Tar bort den gamla CRM-listdemons lagring (`snajp-demo-crm`) ur besökarens
 * webbläsare. Demon togs bort efter Antons beslut 2026-12-03, men den som
 * prövade den har kvar sin uppladdade kundlista under nyckeln. Den rensas
 * här en gång när demon öppnas; cookiesidan säger det (app/cookies/CookiesSida.tsx).
 * Ritar ingenting och läser ingenting annat.
 */
export const GAMMAL_DEMONYCKEL = "snajp-demo-crm";

export function RensaGammalDemo() {
  useEffect(() => {
    try {
      window.localStorage.removeItem(GAMMAL_DEMONYCKEL);
    } catch {
      // Lagringen är avstängd eller otillgänglig: inget att rensa.
    }
  }, []);
  return null;
}
