import { redirect } from "next/navigation";

/**
 * Utvecklare står i Synk sedan 2026-12-04 (Anton: "Lägg även innehållet från Utvecklare under Synk och
 * gör allt mer intuitivt"). Adressen leder till Synk › API och nycklar; `?ny=1` öppnar Ny nyckel där.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const ny = (await searchParams).ny === "1";
  redirect(`/dashboard/synk${ny ? "?nyckel=1" : ""}#api`);
}
