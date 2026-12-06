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
import type { Kontaktspar, LeadHinder } from "@/lib/crm/iris/kontaktspar";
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
  /** P8, bara i ringlistan: efterkontrollens spår (null när bolaget inte kontrollerats). */
  kontaktspar?: Kontaktspar | null;
  /** Knappen Gör till lead visas när den är sann (regel 24: bara på kundens klick). */
  kan_bli_lead?: boolean;
  lead_hinder?: LeadHinder | null;
};

/** `ring_idag`: radernas antal att ringa i dag, det vyvalet visar per lista (LU-130, LU-136). */
export type Samtalssvar = { rader: Samtalsrad[]; ring_idag: number };

/** Det `POST /leads/prospects/{id}/samtal` tar (SamtalRequest, okända fält avvisas). */
export type Nyttsamtal = { utfall: Utfall; aterkom_datum: string | null; anteckning: string | null };

export const hamtaSamtalslista = (lista: Samtalslista) => irisAnrop<Samtalssvar>(`/leads/samtal?lista=${lista}`);

/** Svaret på Gör till lead: 202 med jobben, eller 200 med `andrad: false` när bolaget redan är lead. */
export type Gortilllead = { andrad: boolean; prospect?: { id: string; origin?: string | null } | null; jobs: { job_id: string; prospect_id?: string }[]; fase?: string };

/**
 * Gör till lead (P8, regel 24): ringbolaget med en mejladress blir Iris-lead på
 * kundens klick. Backenden byter ursprunget och köar research och utkast; utkastet
 * granskas som alla utkast. Faller köningen står bolaget kvar på ringlistan.
 */
export const gorTillLead = (prospektId: string) =>
  irisAnrop<Gortilllead>(`/leads/prospects/${encodeURIComponent(prospektId)}/gor-till-lead`, { method: "POST", body: "{}" });

/**
 * Ett bolag som blir lead, i localStorage (alla flikar ser det), så att förloppet
 * står kvar på raden efter en omladdning. Jobbet lever en timme hos backenden;
 * efter det säger raden att leadet står i Leads. Posten tas bort när någon stänger den.
 */
export type Leadminne = { jobb: string | null; namn: string; startad: string; status?: string | null; fel?: Localized | null };
const LEADMINNE = "snajp:crm:gortilllead:";
/** Hur länge en post står kvar utan att någon stängt den. */
const LEADMINNE_MS = 24 * 3600_000;

export function lasLeadminnen(): Record<string, Leadminne> {
  const ut: Record<string, Leadminne> = {};
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const nyckel = window.localStorage.key(i);
      if (!nyckel?.startsWith(LEADMINNE)) continue;
      const varde = JSON.parse(window.localStorage.getItem(nyckel) ?? "null") as Leadminne | null;
      if (!varde || typeof varde !== "object") continue;
      if (Date.now() - Date.parse(varde.startad) > LEADMINNE_MS) {
        window.localStorage.removeItem(nyckel);
        continue;
      }
      ut[nyckel.slice(LEADMINNE.length)] = varde;
    }
  } catch {
    // Blockerad eller trasig lagring: inget minne.
  }
  return ut;
}

export function skrivLeadminne(prospektId: string, minne: Leadminne | null) {
  try {
    if (minne) window.localStorage.setItem(`${LEADMINNE}${prospektId}`, JSON.stringify(minne));
    else window.localStorage.removeItem(`${LEADMINNE}${prospektId}`);
  } catch {
    // Blockerad lagring: förloppet syns ändå i den här fliken.
  }
}

/** Jobbets läge, eller null när det inte finns längre (städat efter en timme, 404). */
export async function lasLeadjobb(jobb: string): Promise<{ status: string | null } | null> {
  try {
    const j = await irisAnrop<{ status?: string }>(`/leads/jobb/${encodeURIComponent(jobb)}`);
    return { status: j?.status ?? null };
  } catch (e) {
    if (e && typeof e === "object" && "status" in e && (e as { status: number }).status === 404) return null;
    throw e;
  }
}

export const registreraSamtal = (prospektId: string, kropp: Nyttsamtal) =>
  irisAnrop<{ samtal: { id: string; utfall: Utfall } }>(`/leads/prospects/${encodeURIComponent(prospektId)}/samtal`, { method: "POST", body: JSON.stringify(kropp) });

/**
 * Antal anställda med ental och flertal, alltid något (leadsregel 15: säljaren ska se hur många
 * numret kan nå). Okänt antal sägs som okänt, inte som tomt.
 */
export function anstalldaText(n: number | null, text: (v: Localized) => string): string {
  if (n == null) return text({ sv: "Antal anställda okänt", en: "Employees unknown" });
  if (n === 0) return text({ sv: "0 anställda", en: "No employees" });
  if (n === 1) return text({ sv: "1 anställd", en: "1 employee" });
  return text({ sv: `${n} anställda`, en: `${n} employees` });
}

/**
 * Signalen vyn sänder när listorna lästs (efter start, ett sparat samtal eller en ändring):
 * `detail` bär listornas `ring_idag`, så att sidofältets räknare tar talen ur samma svar som
 * sidan och inte hämtar dem en gång till.
 */
export const SAMTAL_UPPDATERADE = "crm-samtal-uppdaterade";

export type RingIdag = Record<Samtalslista, number>;

/** Vyn läser listorna: räknaren får talen ur deras svar. */
export function meddelaRingIdag(antal: RingIdag) {
  window.dispatchEvent(new CustomEvent<RingIdag>(SAMTAL_UPPDATERADE, { detail: antal }));
}

/** Så många samtalsvyer som är monterade. Medan någon är det läser räknaren vyns svar i stället för att hämta. */
let monteradeVyer = 0;

/** Anropas av SamtalVy när den monteras; svaret avregistrerar. */
export function anmalSamtalsvy(): () => void {
  monteradeVyer += 1;
  return () => {
    monteradeVyer = Math.max(0, monteradeVyer - 1);
  };
}

/** Räknaren hämtar om så här ofta medan fliken syns: dagen byts sällan, och anropet läser hela kundens leads. */
const RAKNARE_MS = 10 * 60_000;
/** Flera ändringar i följd (en massåtgärd, ett sparat samtal och listans signal) blir ett anrop. */
const DEBOUNCE_MS = 800;

/**
 * "Ring i dag" för sidofältets post Samtal: summan av båda listornas rader att
 * ringa i dag (`GET /leads/samtal/antal`, samma underlag som listorna). Samma tal
 * som de två vyvalen på sidan (" · N i dag"), så att de går att stämma av mot varandra.
 *
 * Hämtas vid start, var tionde minut och, med en kort fördröjning som slår ihop
 * flera signaler, när något i Leads ändrats. Medan SamtalVy är monterad tar räknaren
 * talen ur vyns egna listsvar (`meddelaRingIdag`) och hämtar inte själv. Ett anrop
 * som faller visar ingenting, inte ett fel.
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
    let vantar: number | undefined;
    const senare = () => {
      // Listans svar kommer strax och bär talen: ingen egen hämtning medan vyn är monterad.
      if (monteradeVyer > 0) return;
      window.clearTimeout(vantar);
      vantar = window.setTimeout(() => void hamta(), DEBOUNCE_MS);
    };
    const franVyn = (e: Event) => {
      const d = (e as CustomEvent<RingIdag | undefined>).detail;
      if (d && typeof d.aterkoppling === "number" && typeof d.ring === "number") {
        window.clearTimeout(vantar);
        setAntal(d.aterkoppling + d.ring);
      } else senare();
    };
    window.addEventListener(LEADS_UPPDATERADE, senare);
    window.addEventListener(SAMTAL_UPPDATERADE, franVyn);
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible" && monteradeVyer === 0) void hamta();
    }, RAKNARE_MS);
    return () => {
      window.removeEventListener(LEADS_UPPDATERADE, senare);
      window.removeEventListener(SAMTAL_UPPDATERADE, franVyn);
      window.clearInterval(id);
      window.clearTimeout(vantar);
    };
  }, [aktiv, hamta]);
  return aktiv ? antal : 0;
}
