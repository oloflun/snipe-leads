/**
 * Granskarsessionen i webben (den autonoma supportagenten, uppgift 2.1).
 * Kör: node --test lib/snajp/granskare.test.ts
 *
 * Två delar: de rena reglerna i lib/snajp/granskare.ts, och en grind över källan som
 * låser att proxyn, tenantuppslaget, inlösningen och adminsidorna faktiskt går den vägen.
 * Backendens del av samma prov står i snajp-support/tests/granskare/test_session.py.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

import {
  BILJETTEN_GALLER_INTE,
  GRANSKARE_COOKIE,
  LANGSTA_SESSION_S,
  arBiljett,
  arSessionsnyckel,
  biljettUrHuvud,
  granskarNekar,
  granskarePa,
  granskarlageUr,
  sekunderKvar
} from "./granskare.ts";

const ROT = fileURLToPath(new URL("../../", import.meta.url));
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

const BILJETT = "snajp_gbilj_" + "A".repeat(43);
const SESSION = "snajp_gsess_" + "b".repeat(43);
const NU = Date.parse("2026-12-14T12:00:00Z");
const SVAR = {
  biljett_id: "11111111-1111-4111-8111-111111111111",
  arende_id: "22222222-2222-4222-8222-222222222222",
  kund_workspace_id: "33333333-3333-4333-8333-333333333333",
  kund_tenant_slug: "exempel-ab",
  giltig_till: "2026-12-14T12:09:00+00:00"
};

// -- Prov 1: en skrivning nekas i webben ------------------------------------------

test("en skrivning nekas med 403 granskare_las, en läsning släpps", () => {
  for (const metod of ["POST", "PUT", "PATCH", "DELETE", "post", "CONNECT"]) {
    const nej = granskarNekar(metod, "/api/leads/soul");
    assert.equal(nej?.status, 403, metod);
    assert.equal(nej?.kropp.detail.code, "granskare_las");
    assert.ok(nej?.kropp.detail.message && nej?.kropp.detail.meddelande, "felet står på båda språken");
  }
  for (const metod of ["GET", "HEAD", "OPTIONS", "get"]) {
    assert.equal(granskarNekar(metod, "/api/leads/soul"), null, metod);
  }
});

// -- Prov 3: en adminsida nekas -------------------------------------------------------

test("en adminväg nekas med 404 också som läsning", () => {
  for (const vag of ["/api/admin/tenants", "/api/admin", "/admin", "/admin/logg", "/api/admin?x=1"]) {
    assert.equal(granskarNekar("GET", vag)?.status, 404, vag);
  }
  // Ett namn som bara börjar likadant är ingen adminväg.
  assert.equal(granskarNekar("GET", "/api/administrativ"), null);
});

// -- Prov 4 och 5: biljettens form, tiden och huvudet ---------------------------------------

test("biljetten läses bara ur Authorization-huvudet, och bara i rätt form", () => {
  assert.equal(biljettUrHuvud(`Bearer ${BILJETT}`), BILJETT);
  assert.equal(biljettUrHuvud(`bearer ${BILJETT}`), null);
  assert.equal(biljettUrHuvud(BILJETT), null);
  assert.equal(biljettUrHuvud(`Bearer ${SESSION}`), null, "en sessionsnyckel är ingen biljett");
  assert.equal(biljettUrHuvud(`Bearer ${BILJETT}x`), null);
  assert.equal(biljettUrHuvud(null), null);
  assert.ok(arBiljett(BILJETT) && !arBiljett(SESSION));
  assert.ok(arSessionsnyckel(SESSION) && !arSessionsnyckel(BILJETT));
  assert.ok(!arSessionsnyckel(SESSION + "; Path=/"));
});

test("ett läge som gått ut eller har fel form är ingen session", () => {
  assert.deepEqual(granskarlageUr(SVAR, NU), {
    biljettId: SVAR.biljett_id,
    arendeId: SVAR.arende_id,
    workspaceId: SVAR.kund_workspace_id,
    slug: SVAR.kund_tenant_slug,
    giltigTill: "2026-12-14T12:09:00.000Z"
  });
  assert.equal(granskarlageUr({ ...SVAR, giltig_till: "2026-12-14T11:59:59Z" }, NU), null, "gammal");
  assert.equal(granskarlageUr({ ...SVAR, giltig_till: "2026-12-14T12:00:00Z" }, NU), null, "precis slut");
  assert.equal(granskarlageUr({ ...SVAR, kund_tenant_slug: "../admin" }, NU), null);
  assert.equal(granskarlageUr({ ...SVAR, kund_workspace_id: "x" }, NU), null);
  assert.equal(granskarlageUr({ ...SVAR, arende_id: undefined }, NU), null);
  assert.equal(granskarlageUr(null, NU), null);
});

test("kakan lever aldrig längre än tio minuter", () => {
  assert.equal(LANGSTA_SESSION_S, 600);
  assert.equal(sekunderKvar("2026-12-14T12:09:00Z", NU), 540);
  assert.equal(sekunderKvar("2026-12-14T13:00:00Z", NU), 600);
  assert.equal(sekunderKvar("2026-12-14T11:00:00Z", NU), 0);
  assert.equal(sekunderKvar("skräp", NU), 0);
});

test("brytaren: bara 1 och true är på", () => {
  assert.equal(granskarePa({}), false);
  assert.equal(granskarePa({ GRANSKARE_PA: "" }), false);
  assert.equal(granskarePa({ GRANSKARE_PA: "yes" }), false);
  assert.equal(granskarePa({ GRANSKARE_PA: "1" }), true);
  assert.equal(granskarePa({ GRANSKARE_PA: " TRUE " }), true);
});

test("svaret på en biljett som inte gäller är detsamma för alla och bär ingen biljett", () => {
  assert.equal(BILJETTEN_GALLER_INTE.kod, "biljetten_galler_inte");
  assert.ok(!JSON.stringify(BILJETTEN_GALLER_INTE).includes("snajp_g"));
});

// -- Grinden över källan ------------------------------------------------------------

/** Källan utan kommentarer, så att en förklaring aldrig räknas som kod. */
function kod(vag: string): string {
  return las(vag)
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|[^:"'])\/\/[^\n]*/g, "$1");
}

test("proxyn nekar granskarens skrivning före allt annat", () => {
  const k = kod("app/api/snajp-support/_auth.ts");
  const nej = k.indexOf("granskarNekar(metod, backendPath)");
  assert.ok(nej > 0, "_auth.ts frågar granskarNekar");
  assert.match(k, /if \(tenant\.granskare\) \{\s*const nej = granskarNekar\(metod, backendPath\);\s*if \(nej\) return NextResponse\.json\(nej\.kropp, \{ status: nej\.status \}\);/);
  for (const senare of ["error: LASROLL_FEL", "medTestflagga(backendPath)", "await loggaOmKundbesok(", "await proxyWithApiKey("]) {
    const plats = k.indexOf(senare);
    assert.ok(plats > nej, `${senare} kommer efter granskarens spärr`);
  }
});

test("granskarens tenant tas bara utan inloggning, med sessionsnyckeln och rapportörens omfång ur backenden", () => {
  const k = kod("lib/snajp/tenant.ts");
  const start = k.indexOf("export async function requireSnajpTenant");
  const utan = k.indexOf("if (!context) {", start);
  const slut = k.indexOf('throw new SnajpTenantError(401, "Du måste vara inloggad."', utan);
  assert.ok(start > 0 && utan > start && slut > utan, "granskargrenen ligger i if (!context)");
  const gren = k.slice(utan, slut);
  assert.match(gren, /granskarLage\(\)/);
  assert.match(gren, /apiKey: nyckel/);
  assert.match(gren, /impersonerar: false/);
  // Rapportörens roll och insyn, som backenden svarade för sessionen (lib/vy.ts:
  // granskarLage), aldrig läsarens fasta omfång och aldrig något ur kakan.
  assert.match(gren, /if \(granskare && nyckel && granskare\.omfang\) \{/);
  assert.match(gren, /roll: LAGRAT_FOR\[granskare\.omfang\.roll\]/);
  assert.match(gren, /omfang: granskare\.omfang/);
  assert.doesNotMatch(gren, /STANDARDINSYN/);
  assert.match(gren, /granskare: \{/);
  // Ingen annan gren sätter granskare: en inloggad kan aldrig få läget.
  assert.equal(k.split("granskare: {").length - 1, 1);
  // Kundens nyckel hämtas aldrig i granskargrenen.
  assert.doesNotMatch(gren, /tenant_api_key|supportKeyEnv|sakerstall/);
});

test("sessionen slås upp i backenden med nyckeln i ett huvud, aldrig i adressen", () => {
  const k = kod("lib/vy.ts");
  assert.match(k, /\/api\/granskare\/session`, \{/);
  assert.match(k, /headers: \{ "X-API-Key": nyckel \}/);
  assert.doesNotMatch(k, /granskare\/session\?/);
  assert.doesNotMatch(k, /console\.[a-z]+\([^)]*nyckel/);
  assert.match(k, /if \(!granskarePa\(\)\) return null;/);
});

test("inlösningen läser biljetten ur huvudet, loggar den aldrig och ger en httpOnly-kaka", () => {
  const k = kod("app/api/granskare/session/route.ts");
  assert.match(k, /biljettUrHuvud\(request\.headers\.get\("authorization"\)\)/);
  assert.doesNotMatch(k, /searchParams|nextUrl\.search|request\.url/);
  assert.doesNotMatch(k, /console\.[a-z]+\([^)]*(biljett|nyckel|kropp)/);
  assert.match(k, /"X-Snajp-Biljett": biljett/);
  assert.match(k, /\/api\/granskare\/inlos`/);
  assert.doesNotMatch(k, /inlos\?/);
  assert.match(k, new RegExp(`cookies\\.set\\(GRANSKARE_COOKIE, nyckel, \\{`));
  assert.match(k, /httpOnly: true/);
  assert.match(k, /sameSite: "strict"/);
  assert.match(k, /maxAge: sekunderKvar\(lage\.giltigTill\)/);
  // Svaret bär tiden, aldrig nyckeln eller biljetten.
  assert.match(k, /NextResponse\.json\(\{ giltig_till: lage\.giltigTill \}/);
  // En inloggad får ingen granskarsession.
  assert.match(k, /if \(session\?\.user\?\.id\) \{/);
  assert.equal(GRANSKARE_COOKIE, "snajp.granskare");
});

test("adminsidorna kräver en inloggning och plattformsadmin, som granskaren aldrig har", () => {
  const layout = kod("app/(app)/admin/layout.tsx");
  const sessionen = layout.indexOf("await auth()");
  const omdirigering = layout.indexOf('redirect("/login?next=/admin")');
  const admin = layout.indexOf("await getPlatformAdmin()");
  assert.ok(sessionen > 0 && omdirigering > sessionen && admin > omdirigering,
    "layouten frågar sessionen först och skickar den utan session till inloggningen");
  const proxy = kod("app/api/admin/[...path]/route.ts");
  assert.match(proxy, /if \(!\(await getPlatformAdmin\(\)\)\) \{\s*return NOT_FOUND;/);
  // Granskarens kaka nämns aldrig i adminens grindar.
  assert.doesNotMatch(layout + proxy + kod("lib/auth/admin.ts"), /granskare/i);
});
