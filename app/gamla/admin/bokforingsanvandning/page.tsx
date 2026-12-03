import { redirect } from "next/navigation";
import type { Sokparametrar } from "@/lib/crm/omdirigering-server";

/**
 * Bokföringens användningsvy bor sedan 2026-09-15 i den samlade
 * /admin/agentanvandning (alla tre agenterna på en sida). Routen står kvar
 * som omdirigering: bokmärken och gamla länkar ska landa rätt, inte i 404.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  redirect("/admin/agentanvandning");
}
