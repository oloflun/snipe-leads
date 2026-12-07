/**
 * Webben frågar om supportåtkomsten (planen P10; granskningen 2026-12-06, 2f).
 *
 * Laddar de RIKTIGA lib/snajp/tenant.ts och lib/actions/vy.ts, med allt de
 * importerar ur repot. Bara databasen (`pg`), cookien (`next/headers`), sessionen
 * (`next-auth`) och `server-only` är utbytta (tests/fixtures/supportatkomst-webb).
 * Testet prövar alltså att kedjan sessionen → admingrinden → kundbesöket →
 * `supportatkomst_galler` faktiskt ställer frågan och nekar på ett nej, inte bara
 * att den rena logiken i supportatkomst.ts gör rätt.
 *
 * Kör: node --test "lib/**\/*.test.ts"
 */
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("../tests/fixtures/supportatkomst-webb/hooks.mjs", import.meta.url);

const ADMIN = "11111111-1111-4111-8111-111111111111";
const SLUG = "kund-fiktiv";
type Fraga = { text: string; params: unknown[] };
const g = globalThis as unknown as {
  __fragor: Fraga[];
  __svara: (text: string, params: unknown[]) => unknown[];
  __session: unknown;
  __kakor: Record<string, string>;
};

/** Databasens svar: en inloggad plattformsadmin utan tvåfaktor, och kundens svar om åtkomsten. */
function databas(galler: boolean) {
  g.__svara = (text) => {
    if (text.includes("supportatkomst_galler")) return [{ galler }];
    if (text.includes("to_jsonb(p.*)")) {
      return [{ profile: { id: ADMIN, role: "owner", workspace_id: "w1" }, workspace: { id: "w1", slug: "snajp" }, business_context: null, is_platform_admin: true }];
    }
    if (text.includes("from public.platform_admins")) return [{ user_id: ADMIN }];
    return [];
  };
}

const fragadeOmAtkomst = () => g.__fragor.filter((f) => f.text.includes("supportatkomst_galler"));

beforeEach(() => {
  process.env.DATABASE_URL = "postgres://test@localhost:1/test";
  g.__fragor = [];
  g.__session = { user: { id: ADMIN, email: "admin@snajp.test" } };
  g.__kakor = { [VY_COOKIE]: kundVyVarde(SLUG) };
});

const { requireSnajpTenant } = await import("./snajp/tenant.ts");
const { supportatkomstFor } = await import("./actions/vy.ts");
const { VY_COOKIE, kundVyVarde } = await import("./vy.ts");

test("flaggan på och kunden har sagt nej: kundbesöket nekas, och frågan ställdes med kundens slug", async () => {
  process.env.SUPPORTATKOMST_KRAVS = "true";
  databas(false);
  await assert.rejects(requireSnajpTenant(), (fel: { kod?: string; status?: number }) => fel.kod === "supportatkomst_saknas" && fel.status === 403);
  assert.deepEqual(fragadeOmAtkomst().map((f) => f.params), [[SLUG]]);
  assert.equal(await supportatkomstFor(SLUG), false);
});

test("flaggan på och kunden har sagt ja: frågan ställs och besöket går vidare förbi spärren", async () => {
  process.env.SUPPORTATKOMST_KRAVS = "1";
  databas(true);
  // Längre fram saknar den låtsade databasen kundens nyckel; det som prövas är att spärren släpper.
  await requireSnajpTenant().catch((fel: { kod?: string }) => assert.notEqual(fel.kod, "supportatkomst_saknas"));
  assert.equal(fragadeOmAtkomst().length >= 1, true);
  assert.equal(await supportatkomstFor(SLUG), true);
});

test("flaggan av: ingen fråga om åtkomsten, och besöket nekas inte för den", async () => {
  delete process.env.SUPPORTATKOMST_KRAVS;
  databas(false);
  await requireSnajpTenant().catch((fel: { kod?: string }) => assert.notEqual(fel.kod, "supportatkomst_saknas"));
  assert.equal(await supportatkomstFor(SLUG), true);
  assert.equal(fragadeOmAtkomst().length, 0);
});

test("databasen svarar inte: spärren håller (nej), inte öppen", async () => {
  process.env.SUPPORTATKOMST_KRAVS = "true";
  databas(true);
  const svara = g.__svara;
  g.__svara = (text, params) => {
    if (text.includes("supportatkomst_galler")) throw new Error("anslutningen bröts");
    return svara(text, params);
  };
  await assert.rejects(requireSnajpTenant(), (fel: { kod?: string }) => fel.kod === "supportatkomst_saknas");
  assert.equal(await supportatkomstFor(SLUG), false);
});
