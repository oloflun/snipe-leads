import { ruttmall } from "./ruttmall.ts";

/**
 * Kundbesökets läsningar och ändringar i åtkomstloggen (planen P10, migration
 * 201).
 *
 * Förut gav ett kundbesök EN rad, när det öppnades. Nu ger varje anrop som
 * Snajps personal gör i kundens arbetsyta en rad: läsning eller ändring, och
 * ruttens mall (lib/snajp/ruttmall.ts: aldrig id, adress eller frågesträng).
 * Kunden ser raderna under Inställningar, Säkerhet.
 *
 * Databasfunktionen `logga_kundbesok` gör om kontrollen att anroparen är
 * plattformsadmin: ett anrop härifrån i någon annans namn ger ingen rad.
 *
 * Granskarens session (den autonoma supportagenten, uppgift 2.6) ger aldrig en rad per
 * anrop här: kunden ser en rad per ärende, som backenden skriver när biljetten löses in
 * (snajp-support/app/granskare/session.py: logga_besoket, migration 216).
 *
 * Modulen går att pröva utan databas: frågan skickas in. Den riktiga står i
 * lib/snajp/kundbesoksloggDb.ts, som proxyvägarna anropar.
 */

/** Det ur tenantuppslaget som avgör om anropet loggas, och i vems namn. */
export type Besokare = {
  impersonerar: boolean;
  isDemo: boolean;
  userId: string;
  slug: string;
  /** Satt för granskarens session (lib/snajp/tenant.ts). Loggas aldrig per anrop. */
  granskare?: unknown;
};

export type Kor = (userId: string, sql: string, parametrar: unknown[]) => Promise<unknown>;

/** Bara ett riktigt kundbesök loggas: inte kundens egna anrop, inte demokontot och inte granskaren. */
export function kundbesokSkaLoggas(b: Besokare): boolean {
  return b.impersonerar && !b.isDemo && !b.granskare;
}

/**
 * Skriver raden. Kastar aldrig: en logg som inte går att skriva får inte fälla
 * supportytan (samma avvägning som app/api/adminlogg.py). Felet syns i
 * serverloggen, utan vägen (den kan bära ett id).
 */
export async function loggaKundbesok(kor: Kor, b: Besokare, metod: string, vag: string): Promise<void> {
  if (!kundbesokSkaLoggas(b)) return;
  try {
    await kor(b.userId, "select public.logga_kundbesok($1, $2, $3)", [
      b.slug,
      (metod || "GET").toUpperCase(),
      ruttmall(vag)
    ]);
  } catch (error) {
    console.error("logga_kundbesok:", (error as Error)?.message ?? "okänt fel");
  }
}
