import { AterstallningForhand } from "../Forhandsvisning";
import { ett, lasTema, type Fraga } from "../tema";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/**
 * Återställningen i CRM:ets form, med påhittade svar (steg 5.17). Lägen i adressen:
 * `?lage=` (ogiltig, faltfel, olika, fel, sparar, klart, inloggad) och `?tema=morkt`.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  const fraga = await searchParams;
  return <AterstallningForhand tema={await lasTema(fraga)} lage={ett(fraga, "lage")} />;
}
