/**
 * INV-SEC-022: varje serveråtgärd och route handler som skriver prövar rollen
 * (granskningen M4 och S5, planen P11). Kör: node --test lib/auth/serveratgarder.test.ts
 *
 * En serveråtgärd ("use server") är en POST-endpoint som varje inloggad
 * användare når med åtgärdens id, oavsett vilken sida som visar knappen. Det
 * som skyddar är därför kontrollen i funktionen: rolltabellen (`farHandling`,
 * `far`, `rollUr`, teamets `hanterarTeam`), plattformsadmin
 * (`getPlatformAdmin`), eller ett anrop till backenden med användarens omfång
 * (`proxyAsTenant`, `omfangsrubriker`), där backenden prövar rollen
 * (INV-SEC-020). `arLasare` ensam räcker inte: den stänger bara läsaren, och en
 * säljare hade nått företagets inställningar (granskningen M4).
 *
 * Grinden läser källan: varje exporterad åtgärd i lib/actions och varje
 * POST, PUT, PATCH och DELETE i app/**\/route.ts ska bära en kontroll som
 * avgör (se `KONTROLL`), själv eller genom en funktion i samma fil som den
 * anropar. Annars står den i
 * REGISTER med skälet (läsningar, egna inställningar, publika vägar).
 */
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const ROT = join(fileURLToPath(new URL(".", import.meta.url)), "..", "..");

/**
 * En kontroll som AVGÖR (andra granskningen): prövningen står i ett villkor som
 * avbryter med `return` eller `throw`, eller så går anropet till backenden med
 * användarens omfång, där backenden prövar rollen (`proxyAsTenant`,
 * `omfangsrubriker`, `vidarebefordraBilaga`). Ett namn som bara står i kroppen
 * (`console.info(rollUr(...))`) räknas inte. Formerna:
 *
 * - `if (!farHandling(...)) return`, `if (!(await getPlatformAdmin())) return`,
 *   `if (skriv && !farHandling(...)) return`, `if (!hanterarTeam(context)) {`
 * - `if (rollUr(profile.role) !== "agare") {` och `if (!profile || profile.role !== "owner") return`
 * - `const admin = await getPlatformAdmin(); if (!admin) return`
 */
const KONTROLL =
  /\bif\s*\(\s*(?:\w+\s*&&\s*)?!\s*\(?\s*(?:await\s+)?(?:farHandling|far|hanterarTeam|getPlatformAdmin|getPlatformAdminUtanTvafaktorkrav)\((?:[^()]|\([^()]*\))*\)\s*\)?\s*\)\s*\{?\s*(?:return|throw)\b|\bif\s*\(\s*rollUr\([^()]*\)\s*!==\s*"\w+"\s*\)\s*\{?\s*(?:return|throw)\b|\bif\s*\([^()]*profile\.role\s*!==\s*"owner"\s*\)\s*\{?\s*(?:return|throw)\b|\bconst\s+(\w+)\s*=\s*await\s+(?:getPlatformAdmin|getPlatformAdminUtanTvafaktorkrav)\(\);?\s*if\s*\(\s*!\s*\1\s*\)\s*\{?\s*(?:return|throw)\b|\b(?:proxyAsTenant|omfangsrubriker|vidarebefordraBilaga)\(/;

/** "fil:funktion" -> skäl. Varje post måste vara levande och sakna kontroll. */
const REGISTER: Record<string, string> = {
  "lib/actions/auth.ts:signInWithPassword":
    "Inloggningen: ingen användare finns ännu, och rollen finns först efter den.",
  "lib/actions/auth.ts:signUpWithPassword":
    "Registreringen: skapar ett eget konto och en egen arbetsyta, ingen roll i någon annans.",
  "lib/actions/auth.ts:signOut": "Utloggningen rör bara den egna sessionen och ingen arbetsyta.",
  "lib/actions/auth.ts:startDemo":
    "Demokontot från den publika sidan: ingen inloggad användare, och demon har sin egen arbetsyta.",
  "lib/actions/auth.ts:requestDemoAccess":
    "Demoförfrågan från den publika sidan: ingen inloggad användare och ingen arbetsyta rörs.",
  "lib/actions/auth.ts:requestPasswordReset":
    "Återställningslänken till en adress: ingen inloggad användare, svaret är detsamma oavsett adress.",
  "lib/actions/auth.ts:updatePassword":
    "Det egna lösenordet, med engångstoken eller den egna sessionen. Ingen roll i arbetsytan rörs.",
  "lib/actions/auth.ts:signInWithOAuth":
    "Inloggningen med en leverantör: ingen användare finns ännu, och rollen finns först efter den.",
  "lib/actions/demo.ts:bokaDemo":
    "Demoförfrågan från den publika sidan: ingen inloggad användare, taket per ip i funktionen.",
  "lib/actions/emails.ts:refineEmail":
    "Skriver om en text i modellen och svarar med den. Sparar inget i arbetsytan.",
  "lib/actions/notiser.ts:hamtaNotiser": "Läser den inloggades egna notisval, nycklade på användarens id.",
  "lib/actions/notiser.ts:sparaNotiser":
    "Den inloggades egna notisval (notification_preferences per user_id): varje roll väljer sina egna mejl.",
  "lib/actions/notiser.ts:sparaNotissvarViaOnboarding":
    "Samma egna notisval som sparaNotiser, ur onboardingens ruta.",
  "app/api/crm/v1/[[...path]]/route.ts:vidare":
    "Det publika CRM-API:t: anroparens egen nyckel går vidare oförändrad, och backenden prövar nyckelns omfång och rollen (INV-SEC-020).",
  "app/api/email-studio/route.ts:POST":
    "Skriver om en text i modellen och svarar med den. Sparar inget i arbetsytan.",
  "app/api/avregistrera/[kod]/route.ts:POST":
    "Avregistreringen med ett klick (RFC 8058): mottagaren har inget konto och ingen roll, koden i adressen avgör vilken adress som spärras.",
  "app/api/felrapport/route.ts:POST": "Felrapporten till Snajp: rör ingen kunddata och ingen inställning.",
  "app/api/granskare/session/route.ts:POST":
    "Granskarens biljett löses in mot en kaka: ingen inloggad användare och ingen roll, biljetten avgör, och sessionen den ger får bara läsa (INV-GRANSK-001).",
  "app/api/snajp-support/chat/route.ts:POST":
    "Den publika supportchatten på kundens sajt: besökaren har ingen roll, kunden avgörs av kantproxyn.",
  "app/api/snajp-support/chat/samtal/route.ts:POST":
    "Den publika supportchattens samtal: besökaren har ingen roll, kunden avgörs av kantproxyn.",
  "app/api/snajp-support/hjalp/route.ts:POST":
    "Hjälpen svarar den inloggade om Snajp. Frågan går under Snajps nyckel, aldrig kundens data.",
  "app/api/snajp-support/hjalp/samtal/route.ts:POST":
    "Hjälpens samtal om Snajp, under Snajps nyckel. Rör ingen kunddata.",
  "app/api/snajp-support/hjalp/arenden/route.ts:POST":
    "Den inloggades eget ärende till Snajps support. Varje roll får fråga Snajp.",
  "app/api/snajp-support/hjalp/arenden/[id]/svar/route.ts:POST":
    "Den inloggades svar i sitt eget ärende till Snajps support.",
  "app/api/snajp-support/hjalp/arenden/[id]/utslag/route.ts:POST":
    "Den inloggades utslag på svaret i sitt eget ärende till Snajps support.",
  "app/api/snajp-support/triage/route.ts:POST":
    "Klassar en text och svarar. Skriver inget (se kommentaren i filen).",
  "app/prova/[token]/route.ts:POST":
    "Provalänken i ett utskick: mottagaren har ingen roll, token avgör vad som registreras.",
  "app/epost/signatur/[id]/route.ts:POST":
    "Bara i utvecklingsläget: förhandsvisningens uppladdning till processens minne. I drift svarar den 404 (prövas nedan)."
};

test("undantaget för signaturens uppladdning gäller bara så länge den är stängd i drift", () => {
  const kalla = readFileSync(join(ROT, "app/epost/signatur/[id]/route.ts"), "utf8");
  assert.match(kalla, /const UTVECKLING = process\.env\.NODE_ENV === "development";/);
  const kropp = kalla.slice(kalla.indexOf("function POST("));
  const las = kropp.search(/if \(!UTVECKLING \|\| [^\n]*return [^\n]*status: 404/);
  assert.ok(las > 0 && las < kropp.indexOf("request.json("), "låset står före allt som läser eller sparar filen");
});

type Funktion = { namn: string; kropp: string; exporterad: boolean };

/** Funktionerna i en fil, med kroppen ungefär till nästa funktion. */
function funktioner(kalla: string): Funktion[] {
  const start = /(^|\n)(export\s+)?(async\s+)?function\s+(\w+)\s*(<[^(]*>)?\s*\(|(^|\n)(export\s+)?const\s+(\w+)\s*=\s*(async\s*)?\(/g;
  const traffar = [...kalla.matchAll(start)];
  return traffar.map((m, i) => ({
    namn: m[4] ?? m[8],
    exporterad: Boolean(m[2] ?? m[7]),
    kropp: kalla.slice(m.index, traffar[i + 1]?.index ?? kalla.length)
  }));
}

/** Funktionerna som prövar rollen, själva eller genom en annan funktion i filen. */
function provade(alla: Funktion[]): Set<string> {
  const ut = new Set(alla.filter((f) => KONTROLL.test(f.kropp)).map((f) => f.namn));
  let andrat = true;
  while (andrat) {
    andrat = false;
    for (const f of alla) {
      if (ut.has(f.namn)) continue;
      if ([...ut].some((n) => new RegExp(`\\b${n}\\s*(<[^(]*>)?\\(`).test(f.kropp))) {
        ut.add(f.namn);
        andrat = true;
      }
    }
  }
  return ut;
}

function filer(katalog: string, villkor: (namn: string) => boolean): string[] {
  const ut: string[] = [];
  for (const namn of readdirSync(katalog)) {
    if (namn === "node_modules" || namn.startsWith(".")) continue;
    const vag = join(katalog, namn);
    if (statSync(vag).isDirectory()) ut.push(...filer(vag, villkor));
    else if (villkor(namn)) ut.push(vag);
  }
  return ut;
}

const rel = (fil: string) => relative(ROT, fil).split(sep).join("/");

/** "fil:funktion" -> prövar den rollen? För varje åtgärd och skrivande handler. */
function ingangarna(): Map<string, boolean> {
  const ut = new Map<string, boolean>();
  for (const fil of filer(join(ROT, "lib", "actions"), (n) => /\.ts$/.test(n) && !/\.test\.ts$/.test(n))) {
    const kalla = readFileSync(fil, "utf8");
    if (!/^\s*["']use server["']/.test(kalla)) continue;
    const alla = funktioner(kalla);
    const ok = provade(alla);
    for (const f of alla) if (f.exporterad && /^export\s+async\s+function/.test(f.kropp.trimStart())) {
      ut.set(`${rel(fil)}:${f.namn}`, ok.has(f.namn));
    }
  }
  const app = join(ROT, "app");
  if (existsSync(app)) {
    for (const fil of filer(app, (n) => n === "route.ts")) {
      const kalla = readFileSync(fil, "utf8");
      const alla = funktioner(kalla);
      const ok = provade(alla);
      for (const metod of ["POST", "PUT", "PATCH", "DELETE"]) {
        if (new RegExp(`export\\s+(async\\s+)?function\\s+${metod}\\s*\\(`).test(kalla)) {
          ut.set(`${rel(fil)}:${metod}`, ok.has(metod));
        }
        const alias = kalla.match(new RegExp(`export\\s+const\\s+${metod}\\s*=\\s*(\\w+)\\s*;`));
        if (alias) ut.set(`${rel(fil)}:${alias[1]}`, ok.has(alias[1]));
      }
    }
  }
  return ut;
}

test("INV-SEC-022: varje serveråtgärd och skrivande route handler prövar rollen", () => {
  const alla = ingangarna();
  assert.ok(alla.size > 60, `grinden hittar ingångarna (${alla.size})`);
  // Kontrollen hittar de kända: affärskontexten och onboardingen (granskningen M4).
  assert.equal(alla.get("lib/actions/affarskontext.ts:sparaAffarskontext"), true);
  assert.equal(alla.get("lib/actions/onboarding.ts:saveBusinessContext"), true);
  const utan = [...alla].filter(([namn, ok]) => !ok && !(namn in REGISTER)).map(([namn]) => namn);
  assert.deepEqual(
    utan,
    [],
    "Pröva rollen i funktionen (farHandling(context, handling) ur lib/auth/lasroll, eller getPlatformAdmin), " +
      "eller skriv den i REGISTER med skälet om den inte skriver något som är rollens."
  );
});

test("INV-SEC-022: ett namn som inte avgör något räknas inte som en kontroll", () => {
  const bara = (kropp: string) => KONTROLL.test(kropp);
  // Loggar rollen och skriver sedan (andra granskningen): ingen kontroll.
  assert.equal(bara('console.info("byter namn som", rollUr(context.profile.role));\nawait sqlAsUser(a, b, c);'), false);
  assert.equal(bara("const ok = farHandling(context, \"foretag\");\nawait spara();"), false);
  assert.equal(bara("if (!farHandling(context, \"foretag\")) console.warn(\"nej\");"), false);
  assert.equal(bara("await getPlatformAdmin();"), false);
  // Avgörande former.
  assert.equal(bara('if (!farHandling(context, "foretag")) {\n    return { success: false };'), true);
  assert.equal(bara('if (!(await getPlatformAdmin())) {\n    return { error: "x" };'), true);
  assert.equal(bara('if (skriv && !farHandling(context, "arbeta")) return { ok: false };'), true);
  assert.equal(bara('if (rollUr(profile.role) !== "agare") {\n      return x;'), true);
  assert.equal(bara('if (!profile || profile.role !== "owner") return fel(FEL.agare);'), true);
  assert.equal(bara("const admin = await getPlatformAdmin();\n  if (!admin) return { error: \"x\" };"), true);
  assert.equal(bara("return proxyAsTenant(request, path);"), true);
});

test("INV-SEC-022: registret bär bara levande poster med skäl", () => {
  const alla = ingangarna();
  for (const [namn, skal] of Object.entries(REGISTER)) {
    assert.ok(alla.has(namn), `${namn} finns inte längre: stryk posten`);
    assert.equal(alla.get(namn), false, `${namn} prövar rollen nu: stryk posten`);
    assert.ok(skal.length > 30, `${namn} behöver ett skäl`);
  }
});

test("affärskontexten och onboardingen prövar rolltabellen, inte bara läsrollen", () => {
  const affar = readFileSync(join(ROT, "lib/actions/affarskontext.ts"), "utf8");
  const spara = affar.slice(affar.indexOf("export async function sparaAffarskontext"));
  assert.ok(spara.indexOf('farHandling(context, "foretag")') < spara.indexOf("sparaBusinessContext("));
  const onb = readFileSync(join(ROT, "lib/actions/onboarding.ts"), "utf8");
  const save = onb.slice(onb.indexOf("export async function saveBusinessContext"));
  const forsta = save.indexOf("sparaBusinessContext(");
  assert.ok(save.indexOf('rollUr(profile.role) !== "agare"') < forsta, "ägaren prövas före första skrivningen");
  assert.ok(save.indexOf("hasCompletedOnboarding(user.id)") < forsta, "en färdig arbetsyta vägras före första skrivningen");
  assert.ok(save.indexOf("set_workspace_products") > forsta || save.indexOf("rollUr(") < save.indexOf("set_workspace_products"));
});
