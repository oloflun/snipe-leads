/**
 * Granskarens läge i webben (K2): ett fel från inloggningens uppslag är ingen utloggning.
 *
 * Laddar de RIKTIGA lib/vy.ts och lib/auth med allt de importerar ur repot. Bara databasen
 * (`pg`), kakan (`next/headers`), sessionen (`next-auth`), `server-only` och `next/server` är
 * utbytta (tests/fixtures/supportatkomst-webb och granskarlage-webb), och backendens svar på
 * `GET /api/granskare/session`
 * kommer ur en utbytt `fetch`. Allt är påhittat.
 *
 * Kör: node --test lib/snajp/granskarlage-webb.test.ts
 */
import { test, beforeEach, after } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("../../tests/fixtures/supportatkomst-webb/hooks.mjs", import.meta.url);
register("../../tests/fixtures/granskarlage-webb/hooks.mjs", import.meta.url);

const g = globalThis as unknown as { __kakor: Record<string, string>; __session: unknown };
const riktigFetch = globalThis.fetch;
let fragor = 0;

/** Backendens svar för en giltig session, med rapportören som ägare. */
function backenden() {
  globalThis.fetch = (async () => {
    fragor += 1;
    return new Response(
      JSON.stringify({
        biljett_id: "11111111-1111-4111-8111-111111111111",
        arende_id: "22222222-2222-4222-8222-222222222222",
        kund_workspace_id: "33333333-3333-4333-8333-333333333333",
        kund_tenant_slug: "exempel-ab",
        giltig_till: new Date(Date.now() + 300_000).toISOString(),
        rapportor: { roll: "agare", insyn: null },
        arbetsyta: { namn: "Exempel AB", produkter: ["leads"], tillagg: [] }
      }),
      { status: 200, headers: { "content-type": "application/json" } }
    );
  }) as typeof fetch;
}

const { GRANSKARE_COOKIE } = await import("./granskare.ts");
const { granskarLage, granskarensArbetsyta } = await import("../vy.ts");

let lopnummer = 0;
/** En ny sessionsnyckel per prov, så att lagets minne i vy.ts inte bär över mellan proven. */
const nyKaka = () => "snajp_gsess_" + String(++lopnummer).padStart(43, "k");

beforeEach(() => {
  process.env.GRANSKARE_PA = "1";
  process.env.DATABASE_URL = "postgres://test@localhost:1/test";
  fragor = 0;
  backenden();
  g.__kakor = { [GRANSKARE_COOKIE]: nyKaka() };
  delete (globalThis as Record<string, unknown>).__session;
  g.__session = null;
});

after(() => {
  globalThis.fetch = riktigFetch;
});

test("utan inloggning och med en session backenden känner: granskarens läge", async () => {
  const lage = await granskarLage();
  assert.ok(lage, "läget finns");
  assert.equal(lage.slug, "exempel-ab");
  assert.ok(await granskarensArbetsyta());
});

test("en inloggad användare får aldrig granskarens läge", async () => {
  g.__session = { user: { id: "44444444-4444-4444-8444-444444444444" } };
  assert.equal(await granskarLage(), null);
  assert.equal(await granskarensArbetsyta(), null);
  assert.equal(fragor, 0, "backenden frågas inte ens");
});

test("ett fel från inloggningens uppslag ger aldrig granskarens läge", async () => {
  Object.defineProperty(globalThis, "__session", {
    configurable: true,
    get() {
      throw new Error("trasig inloggning");
    }
  });
  assert.equal(await granskarLage(), null);
  assert.equal(await granskarensArbetsyta(), null);
  assert.equal(fragor, 0, "backenden frågas inte ens");
});
