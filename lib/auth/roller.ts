import type { Localized } from "@/lib/i18n";

/**
 * Rolltabellen (planen P11, docs/plan-buddy/p11.md), webbens kopia.
 *
 * Backenden har samma tabell i `snajp-support/app/roller.py`, och
 * `snajp-support/tests/test_roller.py` läser blocket mellan markörerna här
 * och kräver att de är lika. Rollen tvingas i backenden; webben använder
 * tabellen för att visa och dölja (hövlighet, inte skydd).
 */

export type Roll = "agare" | "admin" | "saljare" | "lasare";
export type Handling = "betalning" | "team" | "mejl" | "foretag" | "produkter" | "kora_iris" | "arbeta" | "ansvarig";

// <rolltabell>
export const ROLLTABELL = {
  "roller": ["agare", "admin", "saljare", "lasare"],
  "lagrat": {"owner": "agare", "admin": "admin", "member": "admin", "saljare": "saljare", "viewer": "lasare"},
  "tabell": {
    "betalning": ["agare"],
    "team": ["admin", "agare"],
    "mejl": ["admin", "agare"],
    "foretag": ["admin", "agare"],
    "produkter": ["admin", "agare"],
    "kora_iris": ["admin", "agare"],
    "arbeta": ["admin", "agare", "saljare"],
    "ansvarig": ["admin", "agare"]
  }
} as const;
// </rolltabell>

/** Rollerna i den ordning de visas. */
export const ROLLER: readonly Roll[] = ROLLTABELL.roller;

/** Rollernas namn. */
export const ROLLNAMN: Record<Roll, Localized> = {
  agare: { sv: "Ägare", en: "Owner" },
  admin: { sv: "Admin", en: "Admin" },
  saljare: { sv: "Säljare", en: "Sales" },
  lasare: { sv: "Läsare", en: "Viewer" }
};

/** Vad rollen innebär, en mening. */
export const ROLLBESKRIVNING: Record<Roll, Localized> = {
  agare: { sv: "Allt, också betalning och att radera kontot.", en: "Everything, including payment and deleting the account." },
  admin: { sv: "Allt utom betalning: team, mejl, företagsuppgifter, produkter och körningar.", en: "Everything except payment: team, email, company details, products and runs." },
  saljare: { sv: "Ser sin insyn, godkänner utkast, ringer och svarar. Kör Iris om du tillåter det.", en: "Sees their access, approves drafts, calls and replies. Runs Iris if you allow it." },
  lasare: { sv: "Ser sin insyn men ändrar ingenting.", en: "Sees their access but changes nothing." }
};

/** Det lagrade värdet (`profiles.role`) för en roll. */
export const LAGRAT_FOR: Record<Roll, string> = { agare: "owner", admin: "admin", saljare: "saljare", lasare: "viewer" };

/** Rollen för ett lagrat värde. Okänt, tomt eller saknat är en läsare. */
export function rollUr(lagrat: string | null | undefined): Roll {
  const tabell: Record<string, Roll> = ROLLTABELL.lagrat;
  return tabell[lagrat ?? ""] ?? "lasare";
}

/** Får rollen göra handlingen? Säljarens körrätt är valbar (`korIris`). */
export function far(roll: Roll, handling: Handling, korIris = false): boolean {
  if (handling === "kora_iris" && roll === "saljare") return korIris;
  return (ROLLTABELL.tabell[handling] as readonly string[]).includes(roll);
}
