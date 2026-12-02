import { Suspense } from "react";
import { cookies } from "next/headers";
import { InloggningForhand } from "../Forhandsvisning";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import "@/lib/fonts-rubrik";

/**
 * Inloggningen i CRM:ets form, med påhittade svar (Forhandsvisning.tsx säger vilka
 * adresser som ger vilket besked). `?mode=signup` öppnar Skapa konto som i dag,
 * `?code=for_manga_forsok` och `?error=auth_callback_failed` visar adressfältets
 * besked, och `?oauth=1` visar knapparna för Google och Microsoft.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);
  const oauth = (await searchParams).oauth === "1";
  return (
    <Suspense fallback={null}>
      <InloggningForhand tema={tema} oauth={oauth} />
    </Suspense>
  );
}
