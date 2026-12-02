import { InloggningForhand } from "../Forhandsvisning";
import { ett, lasTema, type Fraga } from "../tema";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/**
 * Inloggningen i CRM:ets form, med påhittade svar (steg 5.17). Lägen i adressen:
 * `?mode=signup`, `?lage=` (aterstall, faltfel, fel, okant, sparr, tvasteg,
 * tvasteg-tomt, tvasteg-fel, laddar, skickad, konto-finns), `?error=auth_callback_failed`,
 * `?code=for_manga_forsok`, `?oauth=1` (Google och Microsoft) och `?tema=morkt`.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  const fraga = await searchParams;
  return (
    <InloggningForhand
      tema={await lasTema(fraga)}
      lage={ett(fraga, "lage")}
      mode={ett(fraga, "mode")}
      error={ett(fraga, "error")}
      code={ett(fraga, "code")}
      oauth={ett(fraga, "oauth") === "1"}
    />
  );
}
