import { cookies } from "next/headers";
import { TEMA_COOKIE, parseTema, type Tema } from "@/lib/tema";

/** Adressens läge: ett värde, också när parametern står två gånger. */
export type Fraga = Record<string, string | string[] | undefined>;
export const ett = (fraga: Fraga, nyckel: string) => {
  const v = fraga[nyckel];
  return Array.isArray(v) ? v[0] : v;
};

/**
 * Temat följer samma cookie som resten av appen (`snajp.tema=morkt`). `?tema=morkt`
 * eller `?tema=ljust` i adressen går före, så att båda lägena går att öppna direkt.
 */
export async function lasTema(fraga: Fraga): Promise<Tema> {
  const iAdressen = ett(fraga, "tema");
  if (iAdressen === "morkt" || iAdressen === "ljust") return iAdressen;
  return parseTema((await cookies()).get(TEMA_COOKIE)?.value);
}

