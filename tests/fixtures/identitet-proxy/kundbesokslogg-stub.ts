// Stubbe för lib/snajp/kundbesoksloggDb.ts i lib/identitet-proxy.test.ts: samma logik
// (lib/snajp/kundbesokslogg.ts), men raderna hamnar i globalThis.__kundbesoksrader i
// stället för i databasen.
import { loggaKundbesok, type Besokare } from "../../../lib/snajp/kundbesokslogg.ts";

export function loggaOmKundbesok(b: Besokare, metod: string, vag: string): Promise<void> {
  return loggaKundbesok(
    async (userId, sql, parametrar) => {
      const g = globalThis as { __kundbesoksrader?: { userId: string; sql: string; parametrar: unknown[] }[] };
      (g.__kundbesoksrader ??= []).push({ userId, sql, parametrar });
    },
    b,
    metod,
    vag
  );
}
