import { InstallationForhand } from "../Forhandsvisning";
import { ett, lasTema, type Fraga } from "../tema";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/**
 * Installationsrutan i CRM:ets form (steg 5.18). `?plattform=ios` visar iOS
 * instruktion utan knapp; utan parametern visas läget där webbläsaren erbjuder
 * installationen (Chrome, Edge, Android). `?tema=morkt` för mörkt läge.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  const fraga = await searchParams;
  return <InstallationForhand tema={await lasTema(fraga)} plattform={ett(fraga, "plattform") === "ios" ? "ios" : "kan-installera"} />;
}
