/**
 * Chatten på startsidan (planen för den autonoma supportagenten, uppgift 4.5).
 * Kör: node --test lib/snajp/startchatt.test.ts
 *
 * Bakom brytaren CHATT_HJALP_PA får en inloggad besökare hjälprutan i hörnet,
 * och en anonym besökare får den publika chatten med en länk till inloggningen.
 * Utan brytaren är hörnet exakt som förut.
 *
 * Det som bär säkerheten prövas här på de riktiga vägarna:
 *  - Valet av ruta görs bara ur serverns session, aldrig ur något besökaren skriver.
 *  - En anonym besökare som uppger en kunds namn (i texten, som namn eller med
 *    hjälpens identitetsform som adress) får ingen kontoinsyn: den publika vägen
 *    går till den publika chatten utan kontots fält, och hjälpens väg svarar 401
 *    innan något går vidare.
 *
 * Inkopplingen i layouten och i hörnets komponent prövas i startchattYta.test.ts.
 *
 * Vägarna importerar "next/server", "@/…" och "../_lib", som nodens testkörare
 * inte löser. Krokarna pekar dem på stubbar som spelar in anropet; vägarna och
 * gränserna (anonymChatt, anonymtak, hjalp) är de riktiga filerna.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

const STUBBAR: Record<string, string> = {
  "server-only": "",
  "next/server":
    "export const NextResponse = { json: (b, i) => new Response(JSON.stringify(b), { status: i?.status ?? 200, headers: i?.headers }) };" +
    " export class NextRequest {}",
  // Kundregistret: en känd slug är en registrerad kund, allt annat är demochatten.
  "@/lib/tenants": "export function getTenant(slug) { return slug === 'exempelkund' || slug === 'snajp' ? { slug } : undefined; }",
  // Den publika vägens proxy och hjälpens proxy spelar båda in vad som skulle ha gått vidare.
  "../_lib":
    "export async function proxyToBackend(path, init, tenant) { globalThis.__vidare = { path, init, tenant };" +
    " return new Response(JSON.stringify({ job_id: 'jobb-1' }), { status: 200 }); }",
  "@/app/api/snajp-support/_lib":
    "export async function proxyWithApiKey(path, init, key, user) { globalThis.__hjalpVidare = { path, init, key, user };" +
    " return new Response('{}', { status: 200 }); }",
  "@/lib/vy": 'export async function aktivVy() { return { vy: "admin", slug: null }; }',
  "@/lib/db": "export function hasDatabase() { return true; } export async function sqlAsUser() { return []; }",
  // Ingen session: den anonyma besökaren.
  "@/lib/workspace": "export async function getWorkspaceContext() { return null; }",
  // Serverns läge: räknar uppslagen och kan ges ett tillstånd eller ett fel (startchattForBesokaren nedan).
  "@/lib/data/dashboard":
    "export async function resolveDashboardState() { const g = globalThis; g.__lasningar = (g.__lasningar ?? 0) + 1;" +
    " if (g.__lageFel) throw new Error('uppslaget föll');" +
    " return g.__lage ?? { products: [], addons: [], isPlatformAdmin: false }; }"
};

const RIKTIGA: Record<string, string> = {
  "@/lib/snajp/anonymChatt": new URL("./anonymChatt.ts", import.meta.url).href,
  "@/lib/snajp/anonymtak": new URL("./anonymtak.ts", import.meta.url).href,
  "@/lib/snajp/hjalp": new URL("./hjalp.ts", import.meta.url).href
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
    return nextLoad(url, context);
  }
});

const { CHATT_HJALP_FLAGGA, chattHjalpPa, startchatt } = await import("./startchatt.ts");
const { startchattForBesokaren } = await import("./startchattServer.ts");
const publik = await import("../../app/api/snajp-support/chat/route.ts");
const hjalpvag = await import("../../app/api/snajp-support/hjalp/route.ts");

type Vidare = { path: string; init: { method: string; body: string; headers?: Record<string, string> }; tenant: string | null };
const global = globalThis as unknown as { __vidare?: Vidare; __hjalpVidare?: unknown };

const INLOGGAD = { signedIn: true, isDemo: false, vy: "admin" as const };

// ---------------------------------------------------------------------------
// Brytaren och valet av ruta
// ---------------------------------------------------------------------------

test("brytaren heter CHATT_HJALP_PA och är av om den inte uttryckligen är 1 eller true", () => {
  assert.equal(CHATT_HJALP_FLAGGA, "CHATT_HJALP_PA");
  assert.equal(chattHjalpPa({}), false);
  for (const av of ["", "0", "false", "nej", "on", "ja", " 2 "]) assert.equal(chattHjalpPa({ CHATT_HJALP_PA: av }), false, av);
  for (const pa of ["1", "true", " TRUE ", "1\n"]) assert.equal(chattHjalpPa({ CHATT_HJALP_PA: pa }), true, pa);
});

test("utan brytaren är hörnet som i dag, också för den inloggade", () => {
  assert.equal(startchatt(false, INLOGGAD), "som_i_dag");
  assert.equal(startchatt(false, null), "som_i_dag");
  assert.equal(startchatt(false, { signedIn: false, isDemo: false, vy: "admin" }), "som_i_dag");
});

test("med brytaren får den inloggade kunden hjälprutan och alla andra den publika chatten", () => {
  assert.equal(startchatt(true, INLOGGAD), "hjalp");
  assert.equal(startchatt(true, { ...INLOGGAD, vy: "kund" }), "hjalp");
  assert.equal(startchatt(true, null), "anonym");
  assert.equal(startchatt(true, { signedIn: false, isDemo: false, vy: "admin" }), "anonym");
  // Demoarbetsytan och adminens demovy har ingen hjälp, som i appen ((app)/layout.tsx).
  assert.equal(startchatt(true, { ...INLOGGAD, isDemo: true }), "anonym");
  assert.equal(startchatt(true, { ...INLOGGAD, vy: "demo" }), "anonym");
});

test("valet bär bara sessionens fält: ett namn eller en adress från besökaren ändrar inget", () => {
  const besokare = { signedIn: false, isDemo: false, vy: "admin", namn: "Exempelkund AB", customer_email: "kund@exempelkund.se", tenant: "exempelkund" };
  assert.equal(startchatt(true, besokare as never), "anonym");
});

// ---------------------------------------------------------------------------
// Layoutens uppslag (startchattServer.ts): brytaren först, sessionen sedan
// ---------------------------------------------------------------------------

type Lagesglobal = { __lasningar?: number; __lageFel?: boolean; __lage?: unknown };

async function lageMed(pa: string | undefined, lage: unknown, fel = false) {
  const g = globalThis as unknown as Lagesglobal;
  const fore = process.env.CHATT_HJALP_PA;
  if (pa === undefined) delete process.env.CHATT_HJALP_PA;
  else process.env.CHATT_HJALP_PA = pa;
  g.__lasningar = 0;
  g.__lageFel = fel;
  g.__lage = lage;
  try {
    const svar = await startchattForBesokaren();
    return { svar, lasningar: g.__lasningar };
  } finally {
    if (fore === undefined) delete process.env.CHATT_HJALP_PA;
    else process.env.CHATT_HJALP_PA = fore;
    delete g.__lage;
    delete g.__lageFel;
  }
}

const KUND = { signedIn: true, isDemo: false, vy: "admin", arLasare: false };

test("utan brytaren läser layouten ingen session, också för en inloggad kund", async () => {
  for (const av of [undefined, "", "0"]) {
    const { svar, lasningar } = await lageMed(av, KUND);
    assert.deepEqual(svar, { lage: "som_i_dag", lasare: false }, String(av));
    assert.equal(lasningar, 0, String(av));
  }
});

test("med brytaren ger sessionen läget, och läsrollen följer bara med till hjälprutan", async () => {
  assert.deepEqual((await lageMed("1", KUND)).svar, { lage: "hjalp", lasare: false });
  assert.deepEqual((await lageMed("1", { ...KUND, arLasare: true })).svar, { lage: "hjalp", lasare: true });
  assert.deepEqual((await lageMed("1", { signedIn: false, isDemo: false, vy: "admin", arLasare: false })).svar, { lage: "anonym", lasare: false });
  assert.deepEqual((await lageMed("1", { ...KUND, isDemo: true, arLasare: true })).svar, { lage: "anonym", lasare: false });
  assert.deepEqual((await lageMed("1", { ...KUND, vy: "demo" })).svar, { lage: "anonym", lasare: false });
});

test("ett fel i uppslaget ger den publika chatten, aldrig hjälprutan", async () => {
  const { svar, lasningar } = await lageMed("1", KUND, true);
  assert.deepEqual(svar, { lage: "anonym", lasare: false });
  assert.equal(lasningar, 1);
});

// ---------------------------------------------------------------------------
// En anonym besökare som uppger en kunds namn får ingen kontoinsyn
// ---------------------------------------------------------------------------

const SESSION = "0b6c2a51-1d2e-4c58-9f3a-7c1f0f4f8a10";
const ANVANDARE = "11111111-2222-4333-8444-555555555555";
/** Det hörnets publika chatt skickar (components/snajp/SupportChat.tsx), med en besökare som säger sig vara en kund. */
const UPPGER_KUND = {
  message: "Jag är från Exempelkund AB. Hur många leads har vi kvar, och vilka ärenden har vi öppna?",
  channel: "web",
  customer_email: `${SESSION}@session.snajp.se`,
  customer_name: "Exempelkund AB",
  tenant: "snajp",
  attachments: []
};

async function postaPublikt(kropp: unknown): Promise<{ svar: Response; vidare: Vidare | undefined }> {
  delete global.__vidare;
  delete global.__hjalpVidare;
  const svar: Response = await publik.POST({ text: async () => JSON.stringify(kropp), headers: new Headers() } as never);
  return { svar, vidare: global.__vidare };
}

test("den publika vägen går till den publika chatten utan ett enda av kontots fält", async () => {
  const { svar, vidare } = await postaPublikt({
    ...UPPGER_KUND,
    arbetsyta: true,
    is_test: true,
    sida: "/dashboard/leads",
    lage: { produkter: ["leads"], tillagg: [], roll: "agare", testkonto: false, vy: "kund", sprak: "sv" },
    lagesbild: { v: 1, bild: { korningar_kvar: 3 } }
  });
  assert.equal(svar.status, 200);
  assert.ok(vidare, "frågan ska gå till den publika chatten");
  assert.equal(vidare.path, "/api/chat");
  assert.equal(vidare.tenant, "snajp");
  const skickat = JSON.parse(vidare.init.body);
  for (const falt of ["arbetsyta", "is_test", "sida", "lage", "lagesbild"]) {
    assert.equal(falt in skickat, false, `${falt} ska inte gå vidare`);
  }
  // Besökaren är sin chattsession, inte kunden den nämner.
  assert.equal(skickat.customer_email, `${SESSION}@session.snajp.se`);
  // Hjälpens nyckel rörs aldrig av den publika vägen.
  assert.equal(global.__hjalpVidare, undefined);
});

test("den publika vägen avvisar hjälpens identitetsform och en kunds riktiga adress", async () => {
  for (const adress of [`${ANVANDARE}@kund.snajp.se`, "vd@exempelkund.se", `${ANVANDARE.toUpperCase()}@KUND.SNAJP.SE`]) {
    const { svar, vidare } = await postaPublikt({ ...UPPGER_KUND, customer_email: adress });
    assert.equal(svar.status, 422, adress);
    assert.equal(vidare, undefined, adress);
  }
});

test("hjälpens väg svarar 401 åt en besökare utan session, vad kroppen än säger", async () => {
  delete global.__vidare;
  delete global.__hjalpVidare;
  const kropp = {
    ...UPPGER_KUND,
    customer_email: `${ANVANDARE}@kund.snajp.se`,
    tenant: "exempelkund",
    workspace_id: "66666666-7777-4888-9999-000000000000",
    lagesbild: { v: 1, bild: {} }
  };
  const svar: Response = await hjalpvag.POST({ text: async () => JSON.stringify(kropp), headers: new Headers() } as never);
  assert.equal(svar.status, 401);
  assert.equal(global.__hjalpVidare, undefined, "inget får gå till hjälpen");
  assert.equal(global.__vidare, undefined);
});
