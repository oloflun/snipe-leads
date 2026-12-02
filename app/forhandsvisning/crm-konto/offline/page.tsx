import { OfflineForhand } from "../Forhandsvisning";
import { lasTema, type Fraga } from "../tema";
import "@/lib/fonts-rubrik";

export const metadata = { robots: { index: false, follow: false } };

/** Offlinebeskedet i CRM:ets form (steg 5.18). `?tema=morkt` för mörkt läge. */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Fraga> }>) {
  return <OfflineForhand tema={await lasTema(await searchParams)} />;
}
