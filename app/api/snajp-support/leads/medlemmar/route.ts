import { NextResponse } from "next/server";
import { sqlAsUser } from "@/lib/db";
import { aktivVy } from "@/lib/vy";
import { getWorkspaceContext } from "@/lib/workspace";

export const runtime = "nodejs";

/**
 * Arbetsytans medlemmar med namn, för leadets Ansvarig (planen P11). Backenden
 * känner bara användarens id (`prospects.ansvarig_anvandare`); namnet står i
 * `profiles`, som bara webben läser. Ingen adress följer med.
 *
 * Under ett kundbesök och i demovyn läser sessionen adminens EGEN arbetsyta,
 * inte kundens (samma fälla som Team, lib/actions/team.ts): då svarar vägen
 * med en tom lista, och panelen säger bara att leadet har en ansvarig.
 */
export async function GET() {
  const context = await getWorkspaceContext();
  if (!context) {
    return NextResponse.json(
      { detail: { code: "ej_inloggad", message: "You must be signed in.", meddelande: "Du måste vara inloggad." } },
      { status: 401 }
    );
  }
  if ((await aktivVy()).vy !== "admin") {
    return NextResponse.json({ medlemmar: [] });
  }
  const rader = await sqlAsUser<{ id: string; label: string; role: string | null }>(
    context.user.id,
    `select id, coalesce(nullif(full_name, ''), 'Namnlös medlem') as label, role
       from public.profiles where workspace_id = $1
      order by label`,
    [context.workspace.id]
  );
  return NextResponse.json({
    medlemmar: rader.map((r) => ({ id: String(r.id), label: r.label, role: r.role ?? "viewer", sjalv: String(r.id) === context.user.id }))
  });
}
