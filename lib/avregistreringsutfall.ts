/**
 * Utfallet av en avregistrering, utan databasen: sidorna `/avregistrera/<kod>` och
 * `/a/<kod>` och routen för ett klick (`/api/avregistrera/<kod>`) läser det härifrån,
 * så att de tre aldrig tolkar SQL-funktionens svar olika (planen 2026-12-04, P3).
 */

export type Utfall = "avregistrerad" | "redan_avregistrerad" | "okand_token" | "fel";

const KANDA: readonly Utfall[] = ["avregistrerad", "redan_avregistrerad", "okand_token"];

/** Svaret från `avregistrera_via_token` (migration 046/049), eller "fel" för allt annat. */
export function utfallUr(svar: unknown): Utfall {
  return KANDA.includes(svar as Utfall) ? (svar as Utfall) : "fel";
}

/**
 * Svaret på ett klick utan bekräftelse (RFC 8058). En okänd kod får samma 200 som en
 * känd, så att adressen inte går att använda för att pröva vilka koder som finns. Bara
 * ett fel hos oss ger 503, så att den som skickade klicket kan försöka igen.
 */
export function ettKlickStatus(utfall: Utfall): number {
  return utfall === "fel" ? 503 : 200;
}
