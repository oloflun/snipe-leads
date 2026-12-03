import { redirect } from "next/navigation";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

/**
 * Bokföringens användningsvy bor sedan 2026-09-15 i den samlade
 * /admin/agentanvandning (alla tre agenterna på en sida). Routen står kvar
 * som omdirigering: bokmärken och gamla länkar ska landa rätt, inte i 404.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm("/admin/bokforingsanvandning", await searchParams);
  redirect("/admin/agentanvandning");
}
