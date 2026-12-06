// Stubbe för app/api/snajp-support/_lib.ts i lib/identitet-proxy.test.ts:
// backenden svarar 200 utan nät. Det som skulle ha skickats vidare (väg och
// kropp) sparas i globalThis.__vidarebefordrat, så att testet kan läsa det.
import { NextResponse } from "next/server";

export async function proxyWithApiKey(path: string, init: RequestInit) {
  const g = globalThis as { __vidarebefordrat?: { path: string; body: unknown }[] };
  (g.__vidarebefordrat ??= []).push({ path, body: init.body });
  return NextResponse.json({ ok: true }, { status: 200 });
}
