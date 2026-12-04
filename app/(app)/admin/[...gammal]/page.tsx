import { ledGammalAdress, type Sokparametrar } from "@/lib/crm/omdirigering-server";

/**
 * Gamla adresser under `/admin` som inte längre är en sida (steg 7): `/admin/korningar`,
 * `/admin/handelser`, `/admin/kunder/<id>/data`, `/admin/installningar/...` och adminprefixet
 * för kundens vyer (`/admin/leads`) leder till sin motsvarighet (lib/crm/omdirigering.ts:
 * `gammalAdress`). Allt annat svarar 404. Adminytans grind (layout.tsx här ovanför) gäller
 * först: en kund når aldrig hit.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ gammal: string[] }>; searchParams: Promise<Sokparametrar> }>) {
  const { gammal } = await params;
  await ledGammalAdress(`/admin/${gammal.join("/")}`, await searchParams);
  return null;
}
