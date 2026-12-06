/**
 * Leads › Produkter: anropen mot backenden (snajp-support/app/api/leads_produkter.py).
 * Typerna och de rena funktionerna står i produkter.ts.
 *
 * Varje skrivning nekas av backenden för demonyckeln och under ett kundbesök
 * (`require_skrivande_tenant`), och en annan kunds produkt, upplägg eller test
 * ger 404. Vyerna stänger knapparna i förväg med `useSkrivratt()`.
 */
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { KorningsRad } from "@/lib/crm/iris/korning";
import type { Armval, Falt, Lank, Malgrupp, Produkt, Produktlista, Test, Teststatus, Testsvar, Upplagg, Upplaggslista } from "@/lib/crm/iris/produkter";

const id = (v: string) => encodeURIComponent(v);
const json = (method: string, kropp: unknown): RequestInit => ({ method, body: JSON.stringify(kropp) });

/** De aktiva produkterna; med `arkiverade` också de arkiverade (en körning kan ha gällt en sådan). */
/**
 * Automationens sparade upplägg (Iris inställningar › Automation): "a" eller "b" när kunden valt ett
 * uttryckligen, annars null. Testvyn säger då att de automatiska leaden går förbi testet
 * (granskningen av P6, T1). Ett läsfel ger null: raden är en upplysning.
 */
export async function hamtaAutomationsval(): Promise<"a" | "b" | null> {
  try {
    const k = await irisAnrop<{ automation?: { struktur?: string | null } | null }>("/leads/config");
    const v = k?.automation?.struktur;
    return v === "a" || v === "b" ? v : null;
  } catch {
    return null;
  }
}

export const hamtaProdukter = (arkiverade = false) => irisAnrop<Produktlista>(arkiverade ? "/leads/produkter?arkiverade=true" : "/leads/produkter");
export const hamtaProdukt = (produktId: string) => irisAnrop<Produkt>(`/leads/produkter/${id(produktId)}`);

export type Produktfalt = { namn: string; nytta: string; instruktion: string; lankar: Lank[]; malgrupp: Malgrupp };
export const skapaProdukt = (falt: Pick<Produktfalt, "namn"> & Partial<Produktfalt>) => irisAnrop<Produkt>("/leads/produkter", json("POST", falt));
/** Bara fälten som skickas ändras. `arkiverad: false` tar tillbaka en arkiverad produkt. */
export const andraProdukt = (produktId: string, falt: Partial<Produktfalt> & { arkiverad?: boolean }) =>
  irisAnrop<Produkt>(`/leads/produkter/${id(produktId)}`, json("PUT", falt));
export const arkiveraProdukt = (produktId: string) => irisAnrop<Produkt>(`/leads/produkter/${id(produktId)}`, { method: "DELETE" });

export const hamtaProduktensKorningar = (produktId: string) =>
  irisAnrop<{ korningar: KorningsRad[] }>(`/leads/produkter/${id(produktId)}/korningar?limit=30`);

export const hamtaUpplaggen = (produktId: string) => irisAnrop<Upplaggslista>(`/leads/produkter/${id(produktId)}/upplagg`);
export const hamtaUpplagg = (upplaggId: string) => irisAnrop<Upplagg>(`/leads/upplagg/${id(upplaggId)}`);
export const skapaUpplagg = (produktId: string, namn: string, falt: Falt) =>
  irisAnrop<Upplagg>(`/leads/produkter/${id(produktId)}/upplagg`, json("POST", { namn, falt }));
export const andraUpplagg = (upplaggId: string, andring: { namn?: string; falt?: Falt }) =>
  irisAnrop<Upplagg>(`/leads/upplagg/${id(upplaggId)}`, json("PUT", andring));
export const arkiveraUpplagg = (upplaggId: string) => irisAnrop<Upplagg>(`/leads/upplagg/${id(upplaggId)}`, { method: "DELETE" });
export const valjStandard = (upplaggId: string) => irisAnrop<Upplagg>(`/leads/upplagg/${id(upplaggId)}/standard`, { method: "PUT" });
/** Startar ett provutkast (202). Förloppet och utfallet står sedan på upplägget. */
export const visaExempel = (upplaggId: string) => irisAnrop<Upplagg>(`/leads/upplagg/${id(upplaggId)}/exempel`, { method: "POST" });

export const hamtaTestet = (produktId: string) => irisAnrop<Testsvar>(`/leads/produkter/${id(produktId)}/test`);
export const startaTest = (produktId: string, armar: Armval[]) => irisAnrop<Test>(`/leads/produkter/${id(produktId)}/test`, json("POST", { armar }));
export const sattTeststatus = (testId: string, status: Teststatus) => irisAnrop<Test>(`/leads/tester/${id(testId)}`, json("PUT", { status }));
