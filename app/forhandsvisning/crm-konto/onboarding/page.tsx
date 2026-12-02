import { cookies } from "next/headers";
import { OnboardingForhand } from "../Forhandsvisning";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import "@/lib/fonts-rubrik";

/** Onboardingen i CRM:ets form, med påhittade svar (Forhandsvisning.tsx). */
export default async function Page() {
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);
  return <OnboardingForhand tema={tema} />;
}
