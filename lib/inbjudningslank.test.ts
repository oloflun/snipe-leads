/**
 * Länken i inbjudningsmejlet (`app/inbjudan/[token]/route.ts`), andra
 * granskningen av P11. Kör: node --test lib/inbjudningslank.test.ts
 *
 * Token ska inte loggas av appen: vägen tar token, lägger den i en kaka som
 * bara servern läser och leder direkt vidare till en adress utan token. Den
 * första begäran kan ändå stå i värdens åtkomstlogg (AUTH.md); den är en
 * engångslänk som går ut efter 14 dagar.
 */
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";

const STUBBAR: Record<string, string> = {
  "@/lib/mail": "export function appBasUrl() { return 'https://app.exempelbolaget.test'; }"
};
const RIKTIGA: Record<string, string> = {
  "@/lib/inbjudan": new URL("./inbjudan.ts", import.meta.url).href
};

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier in STUBBAR) return { url: `stub:${specifier}`, shortCircuit: true };
    if (specifier in RIKTIGA) return { url: RIKTIGA[specifier], shortCircuit: true };
    if (specifier === "next/server") return nextResolve("next/server.js", context);
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith("stub:")) return { format: "module", source: STUBBAR[url.slice(5)], shortCircuit: true };
    return nextLoad(url, context);
  }
});

const { GET } = await import(new URL("../app/inbjudan/[token]/route.ts", import.meta.url).href);
const { INBJUDNINGSKAKA, nyInbjudningstoken } = await import("./inbjudan.ts");

async function oppna(token: string) {
  const skrivet: string[] = [];
  const original = { log: console.log, info: console.info, warn: console.warn, error: console.error, debug: console.debug };
  for (const namn of Object.keys(original) as (keyof typeof original)[]) {
    console[namn] = (...delar: unknown[]) => void skrivet.push(delar.map(String).join(" "));
  }
  try {
    const svar = await GET(new Request(`https://intern.railway.test/inbjudan/${token}`), { params: Promise.resolve({ token }) });
    return { svar, skrivet };
  } finally {
    Object.assign(console, original);
  }
}

test("länken lägger token i en kaka och leder direkt vidare till en adress utan token", async () => {
  const { token } = nyInbjudningstoken();
  const { svar, skrivet } = await oppna(token);
  assert.equal(svar.status, 303);
  assert.equal(svar.headers.get("location"), "https://app.exempelbolaget.test/login?mode=signup");
  assert.ok(!(svar.headers.get("location") ?? "").includes(token), "adressen dit bär inte token");
  assert.equal(svar.headers.get("cache-control"), "no-store");
  assert.equal(svar.headers.get("referrer-policy"), "no-referrer", "token läcker inte vidare i Referer");
  const kaka = svar.headers.getSetCookie().find((k: string) => k.startsWith(`${INBJUDNINGSKAKA}=`)) ?? "";
  assert.ok(kaka.startsWith(`${INBJUDNINGSKAKA}=${token};`));
  assert.match(kaka, /HttpOnly/i);
  assert.match(kaka, /Secure/i);
  assert.match(kaka, /Max-Age=86400/);
  assert.deepEqual(skrivet, [], "appen loggar inget, och aldrig token");
});

test("ett värde som inte är en token leder likadant vidare men lägger ingen kaka", async () => {
  const { svar, skrivet } = await oppna("inte-en-token");
  assert.equal(svar.status, 303);
  assert.equal(svar.headers.get("location"), "https://app.exempelbolaget.test/login?mode=signup");
  assert.deepEqual(svar.headers.getSetCookie(), []);
  assert.deepEqual(skrivet, []);
});
