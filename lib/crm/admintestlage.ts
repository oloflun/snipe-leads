/**
 * Kundens testläge på adminens kundsida (steg 7, docs/crm/TESTLAGE.md § 2.3): vad läget
 * betyder för den som tittar, utan gränssnitt och utan anrop, så att `node --test` kan pröva
 * det (admintestlage.test.ts). Anropen står i admintestlageanrop.ts.
 *
 * Läget står i backenden (kundens leads-inställningar), så det som visas efter en omladdning
 * är alltid det backenden svarar, aldrig något klienten minns.
 */
import type { Testlage } from "../snajp/testlage.ts";

/** Svaret på undantaget: läget efter skrivningen, och om anropet ändrade det. */
export type Undantagssvar = Testlage & { andrat?: boolean };

/** Vad kundsidan visar: testläge, undantagen, provperiod till ett datum, eller ingen testkund alls. */
export type Lagesbild =
  | { slag: "vanlig" }
  | { slag: "testlage"; kvar: number | null; perDygn: number; arendenKvar: number | null; arendenPerDygn: number }
  | { slag: "undantag" }
  | { slag: "provperiod"; slut: string | null; undantag: boolean };

/**
 * Lägets bild ur backendens svar. En vanlig kund (inte skapad som testkund) har inget
 * testläge att visa. Provperioden går före undantaget när båda finns: den gäller till ett
 * datum, och ett borttaget undantag återinför då inte testläget (§ 2.3).
 */
export function lagesbild(t: Testlage): Lagesbild {
  if (!t.testkund && !t.testlage) return { slag: "vanlig" };
  if (t.testlage) {
    return {
      slag: "testlage",
      kvar: t.korningar_kvar_idag,
      perDygn: t.korningar_per_dygn,
      // Supportärendena har ett eget tak bredvid körningarnas (TESTLAGE.md § 1.4).
      arendenKvar: t.arenden_kvar_idag ?? null,
      arendenPerDygn: t.arenden_per_dygn ?? 10
    };
  }
  if (t.lyft === "provperiod" || t.provperiod_start) return { slag: "provperiod", slut: t.provperiod_slut, undantag: t.undantag };
  return { slag: "undantag" };
}

/**
 * Vilken knapp adminen får: undanta en kund i testläge, ta tillbaka ett undantag som står,
 * annars ingen (en vanlig kund, eller en provperiod utan undantag: där finns inget att ändra,
 * och backenden svarar 409 `inte_testkund` på en vanlig kund).
 */
export function undantagsval(t: Testlage): "undanta" | "ta_tillbaka" | null {
  if (!t.testkund) return null;
  if (t.undantag) return "ta_tillbaka";
  if (t.testlage) return "undanta";
  return null;
}
