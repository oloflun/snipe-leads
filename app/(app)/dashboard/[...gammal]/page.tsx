import { ledGammalAdress, type Sokparametrar } from "@/lib/crm/omdirigering-server";

/**
 * Gamla adresser under `/dashboard` som inte längre är en sida (steg 7): `/dashboard/companies`,
 * `/dashboard/iris/korningar`, `/dashboard/leads/kontroll` med flera leder till sin motsvarighet
 * (lib/crm/omdirigering.ts: `gammalAdress`). Allt annat svarar 404. Nexts uppslagning tar varje
 * sida som finns före den här vägen.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ gammal: string[] }>; searchParams: Promise<Sokparametrar> }>) {
  const { gammal } = await params;
  await ledGammalAdress(`/dashboard/${gammal.join("/")}`, await searchParams);
  return null;
}
