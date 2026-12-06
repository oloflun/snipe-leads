/**
 * Den skyddade uteslutningslistan i CRM:et (planen P10, migration 200):
 * anropen och texten kunden får.
 *
 *   GET  /leads/uteslutning        → { salt, listor: [{ id, titel, antal, created_at }] }
 *   POST /leads/uteslutning        { titel | list_id, rader: [{ summor }] } → 201 { list, antal, hoppade_over, dubbletter, allman_doman }
 *   POST /leads/uteslutning/finns  { summor } → { finns }
 *
 * Summorna räknas i webbläsaren (`lib/leads/uteslutning.ts`). Det enda som går
 * till servern härifrån är summor: aldrig namn, organisationsnummer eller
 * webbadress. Lägg inte till ett fält i anropen utan att läsa INV-SEC-017.
 */
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Lista } from "@/lib/crm/iris/listor";
import type { Localized } from "@/lib/i18n";
import { fragerad, saltnyckel, summor, type Uteslutningsrad } from "@/lib/leads/uteslutning";

/**
 * Vad kunden får veta, ordagrant ur docs/plan-buddy/p10.md (steg 5). Meningen om
 * att den som har nyckeln och summorna kan pröva ett visst bolag är planens och
 * ska stå kvar som den är: det är vad skyddet är och inte är.
 */
export const KUNDTEXT: Localized = {
  sv: "Listan lagras som kontrollsummor. Bolagens namn, organisationsnummer och webbadresser lämnar aldrig din webbläsare, och ingen kan läsa ut listan ur vår databas. Summorna räknas med en nyckel som är er egen. Den som har både nyckeln och summorna kan pröva om ett visst bolag står på listan, och det är så Iris hoppar över era kunder. Nyckeln finns hos Snajp, skild från summorna. Listan kopieras inte till vår testmiljö.",
  en: "The list is stored as checksums. The companies' names, organisation numbers and web addresses never leave your browser, and nobody can read the list out of our database. The checksums are calculated with a key that is your own. Anyone who holds both the key and the checksums can test whether a particular company is on the list, and that is how Iris skips your customers. The key is held by Snajp, separate from the checksums. The list is not copied to our test environment."
};

export type Uppladdningssvar = { list: Lista; antal: number; hoppade_over: number; dubbletter?: number; allman_doman?: number };

/** Kundens nyckel för summorna. Hämtas en gång per uppladdning eller fråga. */
export async function hamtaNyckel(): Promise<CryptoKey> {
  const svar = await irisAnrop<{ salt: string }>("/leads/uteslutning");
  return saltnyckel(svar.salt);
}

/** En sats rader som summor. En rad utan något att räkna på (inget namn, nummer eller domän) lämnas utanför. */
export async function raknaSats(nyckel: CryptoKey, rader: Uteslutningsrad[]): Promise<{ summor: string[] }[]> {
  const ut: { summor: string[] }[] = [];
  for (const rad of rader) {
    const s = await summor(nyckel, rad);
    if (s.length) ut.push({ summor: s.slice(0, 4) });
  }
  return ut;
}

export function laddaUppSummor(mal: { titel: string } | { list_id: string }, rader: { summor: string[] }[]): Promise<Uppladdningssvar> {
  return irisAnrop<Uppladdningssvar>("/leads/uteslutning", { method: "POST", body: JSON.stringify({ ...mal, rader }) });
}

/** Står bolaget på någon av kundens skyddade listor? Värdet räknas om här och lämnar aldrig webbläsaren. */
export async function starPaListan(varde: string): Promise<boolean> {
  const nyckel = await hamtaNyckel();
  const s = await summor(nyckel, fragerad(varde));
  if (!s.length) return false;
  const svar = await irisAnrop<{ finns: boolean }>("/leads/uteslutning/finns", { method: "POST", body: JSON.stringify({ summor: s }) });
  return svar.finns === true;
}
