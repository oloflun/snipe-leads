/**
 * Iris samtal i CRM:et (steg 4.8, LU-130 till LU-138, LU-170): återkopplingen och
 * ringlistan som leads-API:t lämnar dem (snajp-support/app/api/leads_suite.py,
 * app/leads/samtal.py), och anropet som registrerar ett samtal.
 *
 * Vilka som står i listorna, ordningen (i dag först), spärrade nummer och vad ett
 * utfall leder till avgör backenden (CLAUDE.md, leadsreglerna 15 och 17). Här
 * finns bara typerna, anropen och räknaren "ring i dag" för sidofältet.
 */
import { useCallback, useEffect, useState } from "react";
import { LEADS_UPPDATERADE, irisAnrop } from "@/lib/crm/iris/anrop";
import type { Localized } from "@/lib/i18n";

export type Utfall = "ej_svar" | "aterkom" | "ej_intresserad" | "kontakta_inte" | "mote";

/** Utfallen i den ordning de står i dialogen; Ej svar är förvalt, som i dagens Ringd. */
export const UTFALLEN: Utfall[] = ["ej_svar", "aterkom", "ej_intresserad", "kontakta_inte", "mote"];

/** De som avslutar: leadet lämnar listan och alla väntande utskick ställs in (samtal.registrera). */
export const AVSLUTANDE: ReadonlySet<Utfall> = new Set(["ej_intresserad", "kontakta_inte", "mote"]);

export type Samtalslista = "aterkoppling" | "ring";

/** En rad i återkopplingen eller ringlistan (`GET /leads/samtal`, samtal.samtalslista). */
export type Samtalsrad = {
  prospect_id: string;
  company_name: string | null;
  ort: string | null;
  website: string | null;
  contact_name: string | null;
  contact_role: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  anstallda: number | null;
  status: string | null;
  /** Datum för det första mejlet (bara ur kundens 500 senaste utskick). */
  kontaktad: string | null;
  antal_samtal: number;
  senaste_utfall: Utfall | null;
  senaste_samtal: string | null;
  aterkom_datum: string | null;
  /** Nästa dag att ringa. */
  nasta: string | null;
  ring_idag: boolean;
};

export type Samtalssvar = { rader: Samtalsrad[]; ring_idag: number };

/** Det `POST /leads/prospects/{id}/samtal` tar (SamtalRequest, okända fält avvisas). */
export type Nyttsamtal = { utfall: Utfall; aterkom_datum: string | null; anteckning: string | null };

export const hamtaSamtalslista = (lista: Samtalslista) => irisAnrop<Samtalssvar>(`/leads/samtal?lista=${lista}`);

export const registreraSamtal = (prospektId: string, kropp: Nyttsamtal) =>
  irisAnrop<{ samtal: { id: string; utfall: Utfall } }>(`/leads/prospects/${encodeURIComponent(prospektId)}/samtal`, { method: "POST", body: JSON.stringify(kropp) });

/** Antal anställda med ental och flertal. Numret kan gå till någon annan när de är fler än en (leadsregel 15). */
export function anstalldaText(n: number | null, text: (v: Localized) => string): string | null {
  if (n == null) return null;
  if (n <= 1) return text({ sv: "1 anställd", en: "1 employee" });
  return text({ sv: `${n} anställda`, en: `${n} employees` });
}

/** Signalen vyn sänder när ett samtal sparats: räknaren i sidofältet hämtar om. */
export const SAMTAL_UPPDATERADE = "crm-samtal-uppdaterade";

/** Räknaren hämtar om så här ofta medan fliken syns: dagen byts sällan, och anropet läser hela kundens leads. */
const RAKNARE_MS = 10 * 60_000;

/**
 * "Ring i dag" för sidofältets post Samtal: summan av båda listornas rader att
 * ringa i dag (`GET /leads/samtal/antal`, samma underlag som listorna). Hämtas vid
 * start, när något i Leads ändrats, när ett samtal sparats och var tionde minut.
 * Ett anrop som faller visar ingenting, inte ett fel.
 */
export function useRingIdag(aktiv: boolean): number {
  const [antal, setAntal] = useState(0);
  const hamta = useCallback(async () => {
    try {
      const s = await irisAnrop<{ aterkoppling?: number; ring?: number }>("/leads/samtal/antal");
      setAntal((s?.aterkoppling ?? 0) + (s?.ring ?? 0));
    } catch {
      // En räknare som inte går att läsa visar ingenting.
    }
  }, []);
  useEffect(() => {
    if (!aktiv) return;
    void hamta();
    const om = () => void hamta();
    window.addEventListener(LEADS_UPPDATERADE, om);
    window.addEventListener(SAMTAL_UPPDATERADE, om);
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void hamta();
    }, RAKNARE_MS);
    return () => {
      window.removeEventListener(LEADS_UPPDATERADE, om);
      window.removeEventListener(SAMTAL_UPPDATERADE, om);
      window.clearInterval(id);
    };
  }, [aktiv, hamta]);
  return aktiv ? antal : 0;
}
