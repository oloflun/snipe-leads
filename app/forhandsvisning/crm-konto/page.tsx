import { Innehall } from "./Forhandsvisning";
import { lasTema, type Fraga } from "./tema";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/** Innehållet: varje sida och läge utanför skalet på en egen adress (steg 5.17 och 5.18). */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  return <Innehall tema={await lasTema(await searchParams)} />;
}
