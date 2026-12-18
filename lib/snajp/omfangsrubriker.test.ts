/**
 * Användarens omfång till backenden (planen P11). Kör: node --test lib/snajp/omfangsrubriker.test.ts
 *
 * Två delar: rubrikbyggaren själv, och en mekanisk grind över källan. Backenden
 * gör ett anrop utan `X-Snajp-User` till ett maskinanrop utan filter, så ett
 * anrop åt en inloggad användare som glömmer rubrikerna hade sett hela kunden.
 * Grinden fäller varje fil i app/, lib/ och components/ som når backenden med
 * en nyckel utan att bygga rubrikerna här, om den inte bara använder
 * master-nyckeln eller står i registret nedan med skäl.
 */
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { AGARENS_OMFANG, INGEN_INSYN, STANDARDINSYN, harIngenInsyn, insynUr, omfangsrubriker } from "./omfangsrubriker.ts";

const ANVANDARE = "11111111-2222-4333-8444-555555555555";

test("ägare och admin skickar användare och roll, aldrig insyn", () => {
  assert.deepEqual(omfangsrubriker({ userId: ANVANDARE, omfang: AGARENS_OMFANG }), {
    "X-Snajp-User": ANVANDARE,
    "X-Snajp-Roll": "agare"
  });
  // Även med en insyn i posten: backenden ger ägare och admin allt, och rubriken hade bara varit brus.
  const admin = omfangsrubriker({ userId: ANVANDARE, omfang: { roll: "admin", insyn: STANDARDINSYN } });
  assert.equal(admin["X-Snajp-Insyn"], undefined);
  assert.equal(admin["X-Snajp-Roll"], "admin");
});

test("säljaren och läsaren skickar sin insyn i backendens form", () => {
  const insyn = { produkter: ["aaaaaaaa-0000-4000-8000-000000000001"], tilldelade: true, korIris: false };
  for (const roll of ["saljare", "lasare"] as const) {
    const rubriker = omfangsrubriker({ userId: ANVANDARE, omfang: { roll, insyn } });
    assert.equal(rubriker["X-Snajp-Roll"], roll);
    assert.deepEqual(JSON.parse(rubriker["X-Snajp-Insyn"] ?? "null"), {
      produkter: insyn.produkter,
      tilldelade: true,
      kor_iris: false
    });
  }
  // Alla produkter är null, inte en tom lista: en tom lista är ingenting.
  const alla = omfangsrubriker({ userId: ANVANDARE, omfang: { roll: "saljare", insyn: STANDARDINSYN } });
  assert.equal(JSON.parse(alla["X-Snajp-Insyn"] ?? "{}").produkter, null);
});

test("en saknad rad i medlemsinsyn är ingen insyn, aldrig alla produkter, och raden läses strikt", () => {
  assert.deepEqual(insynUr(null), INGEN_INSYN);
  assert.deepEqual(insynUr(undefined), { produkter: [], tilldelade: false, korIris: false });
  assert.deepEqual(insynUr({ produkter: ["p1"], bara_tilldelade: true, far_kora_iris: true }), {
    produkter: ["p1"],
    tilldelade: true,
    korIris: true
  });
  // Bara ett uttryckligt true ger rätten.
  assert.deepEqual(
    insynUr({ produkter: null, bara_tilldelade: "true" as unknown as boolean, far_kora_iris: 1 as unknown as boolean }),
    STANDARDINSYN
  );
});

test("en säljare eller läsare utan insyn skickar den tomma insynen, aldrig ingen rubrik", () => {
  for (const roll of ["saljare", "lasare"] as const) {
    const r = omfangsrubriker({ userId: ANVANDARE, omfang: { roll, insyn: null } });
    assert.deepEqual(JSON.parse(r["X-Snajp-Insyn"] ?? "null"), { produkter: [], tilldelade: false, kor_iris: false });
    assert.equal(harIngenInsyn(roll, null), true);
    assert.equal(harIngenInsyn(roll, INGEN_INSYN), true);
    assert.equal(harIngenInsyn(roll, STANDARDINSYN), false);
  }
  assert.equal(harIngenInsyn("admin", null), false);
  assert.equal(omfangsrubriker({ userId: ANVANDARE, omfang: { roll: "admin", insyn: null } })["X-Snajp-Insyn"], undefined);
});

// -- Grinden ------------------------------------------------------------------

const ROT = fileURLToPath(new URL("../../", import.meta.url));

/**
 * Filer som når backenden med en nyckel utan användarens rubriker, med skäl.
 * Master-nyckelns anrop (adminytan, kundregistret, felrapporten) behöver ingen
 * post: master är inget kundomfång, och grinden känner igen dem själv.
 */
const REGISTER: Record<string, string> = {
  "app/api/snajp-support/_lib.ts":
    "Proxyns definition. Rubrikerna kommer från anroparen som parametern omfang.",
  "app/api/crm/v1/[[...path]]/route.ts":
    "Kundens egen CRM-nyckel för integrationer. Ingen inloggad användare finns, och backenden ger nyckeln sitt eget omfång.",
  "lib/snajp/standard.ts":
    "Standardinnehållet när arbetsytan skapas (provisionering och onboarding): ett maskinanrop åt kunden, före första inloggningen i vyn.",
  "lib/snajp/policylank.ts":
    "Sökningen efter policylänken (P1) som onboardingen och provperiodens start gör åt kunden: ett maskinanrop, som webbplatsskanningen.",
  "lib/demo/forfragan.ts":
    "Demoförfrågan från den publika sidan går med master-nyckeln, som beroende. Ingen användare finns.",
  "lib/snajp/testtenant.ts":
    "Skapar testkundens nyckel med master-nyckeln. Inget anrop åt en användare.",
  "lib/vy.ts":
    "Granskarens sessionsuppslag (uppgift 2.1): nyckeln är granskarens egen kortlivade sessionsnyckel, inte kundens, och backenden ger den bara läsningar.",
  "lib/snajp/granskarproxy.ts":
    "Proxyns prövning av granskarens kaka (K2): samma sessionsuppslag som lib/vy.ts, med granskarens egen sessionsnyckel. Inget anrop åt en användare."
};

const ANROPAR_MED_NYCKEL = /"X-API-Key"\s*:|\bproxyWithApiKey\(|\bvidarebefordraMedNyckel\(/;

function filer(katalog: string): string[] {
  const ut: string[] = [];
  for (const namn of readdirSync(katalog)) {
    if (namn === "node_modules" || namn.startsWith(".")) continue;
    const vag = join(katalog, namn);
    if (statSync(vag).isDirectory()) ut.push(...filer(vag));
    else if (/\.(ts|tsx)$/.test(namn) && !/\.test\.tsx?$/.test(namn)) ut.push(vag);
  }
  return ut;
}

function anroparna(): Map<string, string> {
  const ut = new Map<string, string>();
  for (const katalog of ["app", "lib", "components"]) {
    const bas = join(ROT, katalog);
    if (!existsSync(bas)) continue;
    for (const fil of filer(bas)) {
      const kalla = readFileSync(fil, "utf8");
      if (ANROPAR_MED_NYCKEL.test(kalla)) ut.set(relative(ROT, fil).split(sep).join("/"), kalla);
    }
  }
  return ut;
}

/** Bara master-nyckeln: den nämns, och ingen kundnyckel (`apiKey`) gör det. */
function barMaster(kalla: string): boolean {
  return kalla.includes("SNAJP_MASTER_API_KEY") && !/\bapiKey\b/.test(kalla);
}

test("INV-SEC-021: varje anrop med kundens nyckel bär användarens omfång", () => {
  const filerna = anroparna();
  assert.ok(filerna.size > 10, `grinden hittar anroparna (${filerna.size})`);
  const utan = [...filerna]
    .filter(([fil, kalla]) => !kalla.includes("omfangsrubriker(") && !barMaster(kalla) && !(fil in REGISTER))
    .map(([fil]) => fil);
  assert.deepEqual(
    utan,
    [],
    "Bygg rubrikerna med omfangsrubriker(tenant), eller lägg filen i REGISTER med skäl om anropet inte görs åt en användare."
  );
});

test("INV-SEC-021: registret bär bara levande poster", () => {
  const filerna = anroparna();
  for (const [fil, skal] of Object.entries(REGISTER)) {
    assert.ok(filerna.has(fil), `${fil} anropar inte längre backenden med en nyckel: stryk posten`);
    assert.ok(!filerna.get(fil)?.includes("omfangsrubriker("), `${fil} bygger rubrikerna nu: stryk posten`);
    assert.ok(skal.length > 30, `${fil} behöver ett skäl`);
  }
});

test("proxyn tar inte längre ett bart användar-id", () => {
  const lib = readFileSync(join(ROT, "app/api/snajp-support/_lib.ts"), "utf8");
  assert.doesNotMatch(lib, /"X-Snajp-User":\s*userId/);
  assert.match(lib, /omfang\?: Omfangsrubriker/);
});

test("den inloggades insyn läses på användarens id, inte på adressen (granskningen av samlingsgrenen, S3)", () => {
  const kalla = readFileSync(new URL("./tenant.ts", import.meta.url), "utf8");
  const las = kalla.slice(kalla.indexOf("async function lasInsyn"), kalla.indexOf("export async function egenInsyn"));
  assert.match(las, /from public\.medlemsinsyn where workspace_id = \$1 and anvandare = \$2/);
  assert.match(las, /\[workspaceId, userId\]/);
  assert.doesNotMatch(las, /email = /, "en bytt inloggningsmejl ska inte tappa insynen");
});
