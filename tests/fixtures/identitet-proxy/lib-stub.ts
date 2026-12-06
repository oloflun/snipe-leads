// Stubbe för app/api/snajp-support/_lib.ts i lib/identitet-proxy.test.ts:
// backenden svarar 200 utan nät.
import { NextResponse } from "next/server";

export async function proxyWithApiKey(path: string, _init?: unknown, _nyckel?: string, omfang?: Record<string, string>) {
  // Vägen och omfångsrubrikerna som skulle ha nått backenden (lib/kundbesok-lasning.test.ts).
  (globalThis as { __senasteVag?: string }).__senasteVag = path;
  (globalThis as { __senasteOmfang?: Record<string, string> }).__senasteOmfang = omfang;
  return NextResponse.json({ ok: true }, { status: 200 });
}
