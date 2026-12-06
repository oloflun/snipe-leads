/**
 * Adminbeviset i Next-proxyn. Kör: node --test lib/snajp/adminbevis.test.ts
 *
 * Låser orkestratörens beslut 2026-12-06 (S9): proxyn sätter
 * X-Snajp-Admin-Bevis på anrop med kundens nyckel bara när sessionens
 * användare är plattformsadmin, skriver över en rubrik med samma namn som
 * kom med anropet, och skickar ingen utan master-nyckeln i miljön. Signaturen
 * prövas mot samma testvektor som backenden (tests/api/test_adminbevis.py).
 *
 * _lib.ts importerar "next/server" och "@/..." som nodens testkörare inte
 * löser; krokarna pekar dem på stubbar så att den riktiga proxyn prövas. Filen
 * har en parameteregenskap som nodens typstrippning inte tar, så kroken
 * transformerar just den (stripTypeScriptTypes i läget "transform").
 */
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { createHash, createHmac } from "node:crypto";
import { registerHooks, stripTypeScriptTypes } from "node:module";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { Omfangsrubriker } from "./omfangsrubriker";

const PROXYN = new URL("../../app/api/snajp-support/_lib.ts", import.meta.url).href;

const STUBBAR: Record<string, string> = {
  "server-only": "",
  "next/server":
    "export const NextResponse = { json: (b, i) => new Response(JSON.stringify(b), { status: i?.status ?? 200 }) };",
  "@/lib/tenants": "export async function getTenant() { return null; }",
  "@/lib/auth/admin":
    "export async function getPlatformAdmin() { if (globalThis.__adminFel) throw new Error('ingen session');" +
    " return globalThis.__admin ?? null; }"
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
      // Nodens typer känner bara läget "strip"; "transform" finns i runtime (node 22.7+).
      const transformera = stripTypeScriptTypes as unknown as (kod: string, val: { mode: "transform" }) => string;
      const js = transformera(kalla, { mode: "transform" });
      return { format: "module", source: js, shortCircuit: true };
    }
    return nextLoad(url, context);
  }
});

const MASTER = "testmaster";
const KUNDNYCKEL = "snajp_testnyckel";
const ADMIN = "11111111-2222-4333-8444-555555555555";

/** Användarens omfångsrubriker (P11): proxyn tar användaren därifrån, aldrig ett bart id. */
const som = (userId: string): Omfangsrubriker => ({ "X-Snajp-User": userId, "X-Snajp-Roll": "agare" });
process.env.SNAJP_MASTER_API_KEY = MASTER;

const bevis = await import("./adminbevis.ts");
const lib = (await import(PROXYN)) as typeof import("../../app/api/snajp-support/_lib.ts");

const g = globalThis as unknown as { __admin?: { userId: string } | null; __adminFel?: boolean };
let skickat: Record<string, string> = {};

beforeEach(() => {
  process.env.SNAJP_MASTER_API_KEY = MASTER;
  g.__admin = null;
  g.__adminFel = false;
  skickat = {};
  globalThis.fetch = (async (_url: unknown, init?: RequestInit) => {
    skickat = { ...((init?.headers ?? {}) as Record<string, string>) };
    return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
});

/** Rubriken med det namnet, oavsett skiftläge, och hur många som finns. */
function rubriker(namn: string): string[] {
  return Object.entries(skickat)
    .filter(([k]) => k.toLowerCase() === namn.toLowerCase())
    .map(([, v]) => v);
}

test("signaturen är densamma som backendens (gemensam testvektor)", () => {
  assert.equal(
    bevis.signeraAdminbevis(MASTER, KUNDNYCKEL, ADMIN, 1765000000),
    `${ADMIN}.1765000000.91901a24f65e31b209ea9cccc5e80fdb24a0f94f10642c59f2b112c84ae92855`
  );
});

test("plattformsadmin får ett giltigt bevis bundet till kundens nyckel", async () => {
  g.__admin = { userId: ADMIN };
  const fore = Math.floor(Date.now() / 1000);
  await lib.proxyWithApiKey("/api/leads/korningar", { method: "GET" }, KUNDNYCKEL, som(ADMIN));
  const [varde, ...fler] = rubriker("X-Snajp-Admin-Bevis");
  assert.ok(varde, "beviset saknas");
  assert.equal(fler.length, 0);
  const [user, ts, hmac] = varde.split(".");
  assert.equal(user, ADMIN);
  assert.ok(Math.abs(Number(ts) - fore) <= 2);
  const kund = createHash("sha256").update(KUNDNYCKEL).digest("hex");
  assert.equal(hmac, createHmac("sha256", MASTER).update(`${kund}|${ADMIN}|${ts}`).digest("hex"));
});

test("en vanlig användare får ingen rubrik", async () => {
  await lib.proxyWithApiKey("/api/leads/korningar", { method: "GET" }, KUNDNYCKEL, som("annan-anvandare"));
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
});

test("ett anonymt anrop och ett med en annan användare än sessionens admin får ingen rubrik", async () => {
  g.__admin = { userId: ADMIN };
  await lib.proxyWithApiKey("/api/chat", { method: "POST" }, KUNDNYCKEL);
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
  await lib.proxyWithApiKey("/api/x", { method: "GET" }, KUNDNYCKEL, som("annan-anvandare"));
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
});

test("en inkommande rubrik med samma namn skrivs över eller tas bort", async () => {
  const forfalskad = `${ADMIN}.1.${"0".repeat(64)}`;
  for (const namn of ["X-Snajp-Admin-Bevis", "x-snajp-admin-bevis", "X-SNAJP-ADMIN-BEVIS"]) {
    // Utan admin: bort.
    g.__admin = null;
    await lib.proxyWithApiKey("/api/x", { method: "GET", headers: { [namn]: forfalskad } }, KUNDNYCKEL, som(ADMIN));
    assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), [], `${namn} gick igenom utan admin`);
    // Med admin: serverns bevis, och bara det.
    g.__admin = { userId: ADMIN };
    await lib.proxyWithApiKey("/api/x", { method: "GET", headers: { [namn]: forfalskad } }, KUNDNYCKEL, som(ADMIN));
    const varden = rubriker("X-Snajp-Admin-Bevis");
    assert.equal(varden.length, 1, `${namn} gav ${varden.length} rubriker`);
    assert.notEqual(varden[0], forfalskad);
    assert.ok(varden[0].startsWith(`${ADMIN}.`));
  }
});

test("utan master-nyckel i miljön skickas ingen rubrik, inte heller en inkommande", async () => {
  delete process.env.SNAJP_MASTER_API_KEY;
  g.__admin = { userId: ADMIN };
  await lib.proxyWithApiKey(
    "/api/x",
    { method: "GET", headers: { "X-Snajp-Admin-Bevis": "falsk" } },
    KUNDNYCKEL,
    som(ADMIN)
  );
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
});

test("ett master-anrop bär X-Snajp-Admin som förut och inget bevis", async () => {
  g.__admin = { userId: ADMIN };
  await lib.proxyWithApiKey("/api/admin/x", { method: "GET" }, MASTER);
  assert.deepEqual(rubriker("X-Snajp-Admin"), [ADMIN]);
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
});

test("en session som inte går att läsa ger inget bevis och fäller inte anropet", async () => {
  g.__adminFel = true;
  const svar = await lib.proxyWithApiKey("/api/x", { method: "GET" }, KUNDNYCKEL, som(ADMIN));
  assert.equal(svar.status, 200);
  assert.deepEqual(rubriker("X-Snajp-Admin-Bevis"), []);
});
