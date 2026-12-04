import { cookies } from "next/headers";
import { AterstallningForhand } from "../Forhandsvisning";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import "@/lib/fonts-rubrik";

/**
 * Återställningens andra steg i CRM:ets form, med påhittade svar: formuläret för
 * nytt lösenord, eller med `?lank=utgangen` beskedet om en utgången eller använd
 * länk (som dagens sida avgör på servern). Med `?inloggad=nej` svarar bytet att man
 * ska logga in med det nya lösenordet. Första steget, Begär länk, står i
 * inloggningen under Glömt lösenordet.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);
  const fraga = await searchParams;
  const giltig = fraga.lank !== "utgangen";
  return <AterstallningForhand tema={tema} giltig={giltig} inloggad={fraga.inloggad !== "nej"} />;
}
