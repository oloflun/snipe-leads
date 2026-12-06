// Stubbe för app/api/snajp-support/_lib.ts i lib/identitet-proxy.test.ts:
// backenden svarar 200 utan nät. Det som skulle ha skickats vidare (väg och
// kropp) sparas i globalThis.__vidarebefordrat, så att testet kan läsa det.
import { NextResponse } from "next/server";

export async function proxyWithApiKey(path: string, init?: RequestInit, _nyckel?: string, omfang?: Record<string, string>) {
  // Vägen och omfångsrubrikerna som skulle ha nått backenden (lib/kundbesok-lasning.test.ts).
  (globalThis as { __senasteVag?: string }).__senasteVag = path;
  (globalThis as { __senasteOmfang?: Record<string, string> }).__senasteOmfang = omfang;
  // Väg och kropp i ordning (lib/identitet-proxy.test.ts).
  const g = globalThis as { __vidarebefordrat?: { path: string; body: unknown }[] };
  (g.__vidarebefordrat ??= []).push({ path, body: init?.body });
  return NextResponse.json({ ok: true }, { status: 200 });
}
