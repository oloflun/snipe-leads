/**
 * Loggraden för en okänd kund i Next-proxyn. Kör: node --test lib/snajp/okandTenantLogg.test.ts
 *
 * Den publika chattvägen skickar kundens slug ur besökarens kropp till
 * apiKeyForTenant (app/api/snajp-support/_lib.ts). En okänd slug ger demonyckeln
 * och en rad i loggen. Raden bär högst 64 tecken av sluggen och står på en enda
 * rad, som loggaStopp i lib/snajp/anonymtak.ts.
 *
 * Krokarna pekar _lib.ts importer på stubbar, som i adminbevis.test.ts.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks, stripTypeScriptTypes } from "node:module";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const PROXYN = new URL("../../app/api/snajp-support/_lib.ts", import.meta.url).href;

const STUBBAR: Record<string, string> = {
  "server-only": "",
  "next/server":
    "export const NextResponse = { json: (b, i) => new Response(JSON.stringify(b), { status: i?.status ?? 200 }) };",
  "@/lib/tenants": "export function getTenant() { return undefined; }",
  "@/lib/auth/admin": "export async function getPlatformAdmin() { return null; }"
};
const RIKTIGA: Record<string, string> = {
  "@/lib/snajp/adminbevis": new URL("./adminbevis.ts", import.meta.url).href,
  "@/lib/snajp/proxybudget": new URL("./proxybudget.ts", import.meta.url).href
};

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier in STUBBAR) return { url: `stub:${specifier}`, shortCircuit: true };
    if (specifier in RIKTIGA) return { url: RIKTIGA[specifier], shortCircuit: true };
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith("stub:")) {
      return { format: "module", source: STUBBAR[url.slice(5)], shortCircuit: true };
    }
    if (url === PROXYN) {
      const kalla = readFileSync(fileURLToPath(url), "utf8");
      const transformera = stripTypeScriptTypes as unknown as (kod: string, val: { mode: "transform" }) => string;
      return { format: "module", source: transformera(kalla, { mode: "transform" }), shortCircuit: true };
    }
    return nextLoad(url, context);
  }
});

const lib = (await import(PROXYN)) as typeof import("../../app/api/snajp-support/_lib.ts");

test("en okänd kund ger en loggrad med högst 64 tecken av sluggen, på en rad", (t) => {
  const rader: string[] = [];
  t.mock.method(console, "warn", (...delar: unknown[]) => rader.push(delar.map(String).join(" ")));
  lib.apiKeyForTenant("a".repeat(5000));
  lib.apiKeyForTenant('okand"\n{"handelse":"chattstopp_proxy"}\r\nslut');
  assert.equal(rader.length, 2);
  assert.ok(rader[0].includes("a".repeat(64)));
  assert.ok(!rader[0].includes("a".repeat(65)));
  assert.ok(rader.every((rad) => !/[\r\n]/.test(rad)), "raden ska stå på en enda rad");
  assert.ok(rader.every((rad) => rad.length < 200));
});
