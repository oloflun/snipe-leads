/**
 * Teamets serveråtgärder (planen P11 steg 7). Kör: node --test lib/actions/team.test.ts
 *
 * Databasen, sessionen och mejlet är stubbar: inget mejl lämnar testet och
 * ingen databas nås. Testet låser att ägare och admin (och bara de) bjuder in
 * och ändrar, att insynen sparas i samma sats som inbjudan, att mejlet går
 * genom sändaren och att kvittot säger om det gick. Databasens egen prövning
 * (policyerna och funktionerna i migration 196) står i
 * snajp-support/tests/db/test_roller_och_insyn_db.py.
 */
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";

type Fraga = { text: string; params: unknown[] };
type G = {
  __context?: unknown;
  __vy?: string;
  __fragor?: Fraga[];
  __svar?: (f: Fraga) => unknown[];
  __fel?: { code: string } | null;
  __mejl?: { till: string; amne: string; brodtext: string }[];
  __mailvag?: boolean;
  __glomt?: number;
};
const g = globalThis as G;

const STUBBAR: Record<string, string> = {
  "next/cache": "export function revalidatePath() {}",
  "@/lib/vy": "export async function aktivVy() { return { vy: globalThis.__vy ?? 'admin', slug: null }; }",
  "@/lib/workspace": "export async function getWorkspaceContext() { return globalThis.__context ?? null; }",
  "@/lib/snajp/tenant": "export function glomInsyn() { globalThis.__glomt = (globalThis.__glomt ?? 0) + 1; }",
  "@/lib/db":
    "function kor(text, params) { const f = { text, params }; (globalThis.__fragor ??= []).push(f);" +
    " if (globalThis.__fel) { const e = new Error('fel'); e.code = globalThis.__fel.code; throw e; }" +
    " return globalThis.__svar ? globalThis.__svar(f) : []; }" +
    " export async function sqlAsUser(user, text, params = []) { return kor(text, params); }" +
    " export async function withUser(user, fn) { return fn({ query: async (text, params = []) => ({ rows: kor(text, params) }) }); }",
  "@/lib/mail":
    "export function appBasUrl() { return 'https://app.exempelbolaget.test'; }" +
    " export function harMailvag() { return globalThis.__mailvag !== false; }" +
    " export async function skickaTransaktionsmail(m) { (globalThis.__mejl ??= []).push(m); }"
};
const RIKTIGA: Record<string, string> = {
  "@/lib/auth/roller": new URL("../auth/roller.ts", import.meta.url).href,
  "@/lib/inbjudan": new URL("../inbjudan.ts", import.meta.url).href
};

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier in STUBBAR) return { url: `stub:${specifier}`, shortCircuit: true };
    if (specifier in RIKTIGA) return { url: RIKTIGA[specifier], shortCircuit: true };
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith("stub:")) return { format: "module", source: STUBBAR[url.slice(5)], shortCircuit: true };
    return nextLoad(url, context);
  }
});

const team = await import("./team.ts");
const { inbjudningshash } = await import("../inbjudan.ts");

/** Satsen som skapar inbjudan (taket prövas i en egen fråga före den). */
const inbjudningsfraga = () => (g.__fragor ?? []).filter((f) => /insert into public\.workspace_invites/.test(f.text));

const AGARE = "11111111-2222-4333-8444-555555555555";
const ROBIN = "22222222-2222-4333-8444-555555555555";
const ARBETSYTA = "66666666-7777-4888-9999-000000000000";
const VAXEL = "00000000-0000-4000-e500-000000000001";

function som(role: string) {
  g.__context = {
    user: { id: AGARE, email: "kim@exempelbolaget.test" },
    profile: { role, full_name: "Kim Exempel" },
    workspace: { id: ARBETSYTA, name: "Exempelbolaget AB" }
  };
  g.__vy = "admin";
  g.__fragor = [];
  g.__svar = undefined;
  g.__fel = null;
  g.__mejl = [];
  g.__mailvag = true;
  g.__glomt = 0;
}

test("säljaren och läsaren bjuder inte in, ändrar inget och tar inte bort", async () => {
  for (const roll of ["saljare", "viewer"]) {
    som(roll);
    const bjud = await team.inviteMember("ny@exempelbolaget.test", "saljare");
    assert.equal(bjud.success, false);
    assert.equal(bjud.kod, "roll_saknar_ratt");
    assert.equal(bjud.error, "Bara arbetsytans ägare och admin kan bjuda in nya medlemmar.");
    assert.equal((await team.andraMedlem(ROBIN, { roll: "admin" })).kod, "roll_saknar_ratt");
    assert.equal((await team.revokeInvite(ROBIN)).kod, "roll_saknar_ratt");
    assert.deepEqual(g.__fragor, [], "databasen nås aldrig");
    assert.deepEqual(g.__mejl, []);
  }
});

test("kundbesöket och demovyn bjuder aldrig in", async () => {
  som("owner");
  g.__vy = "kund";
  assert.equal((await team.inviteMember("ny@exempelbolaget.test", "admin")).kod, "kundbesok");
  assert.deepEqual(g.__fragor, []);
});

test("ingen bjuds in som ägare eller som det äldre medlemsvärdet", async () => {
  som("owner");
  for (const roll of ["owner", "member"]) {
    const svar = await team.inviteMember("ny@exempelbolaget.test", roll);
    assert.equal(svar.kod, "okand_roll", roll);
  }
});

test("admin bjuder in en säljare: inbjudan och insynen i samma sats, mejlet genom sändaren", async () => {
  // Det äldre medlemsvärdet är admin och hanterar teamet (fråga 1 till Anton).
  for (const roll of ["admin", "member"]) {
    som(roll);
    const svar = await team.inviteMember(" Ny@Exempelbolaget.test ", "saljare", { produkter: [VAXEL], tilldelade: true, korIris: true });
    assert.equal(svar.success, true, roll);
    assert.equal(svar.kod, "mejlad");
    assert.equal(svar.message, "ny@exempelbolaget.test är inbjuden och har fått ett mejl med länken.");
    assert.equal(inbjudningsfraga().length, 1, "en sats");
    const [f] = inbjudningsfraga();
    assert.match(f.text, /with inbjudan as \(\s*insert into public\.workspace_invites/);
    assert.match(f.text, /insert into public\.medlemsinsyn/);
    assert.deepEqual(f.params.slice(0, 7), ["ny@exempelbolaget.test", ARBETSYTA, "saljare", AGARE, [VAXEL], true, true]);
    assert.equal(g.__mejl?.length, 1);
    assert.equal(g.__mejl?.[0].till, "ny@exempelbolaget.test");
    assert.match(g.__mejl?.[0].brodtext ?? "", /Kim Exempel har bjudit in dig till arbetsytan Exempelbolaget AB i Snajp, som säljare\./);
    // Länken i mejlet bär token, och databasen bara dess hash (granskningen S3).
    const token = (g.__mejl?.[0].brodtext ?? "").match(/\/inbjudan\/([A-Za-z0-9_-]{43})/)?.[1] ?? "";
    assert.equal(f.params[7], inbjudningshash(token));
    assert.ok(!f.params.includes(token), "token sparas aldrig i klartext");
    assert.equal(g.__glomt, 1, "insynscachen töms");
  }
});

test("en läsare får aldrig körrätt, och en admin får ingen insynsrad", async () => {
  som("owner");
  await team.inviteMember("sam@exempelbolaget.test", "viewer", { produkter: null, tilldelade: false, korIris: true });
  assert.equal(inbjudningsfraga()[0].params[6], false);
  som("owner");
  await team.inviteMember("robin@exempelbolaget.test", "admin", { produkter: [VAXEL], tilldelade: true, korIris: true });
  assert.doesNotMatch(inbjudningsfraga()[0].text, /medlemsinsyn/);
  assert.deepEqual(inbjudningsfraga()[0].params.slice(0, 4), ["robin@exempelbolaget.test", ARBETSYTA, "admin", AGARE]);
  assert.match(String(inbjudningsfraga()[0].params[4]), /^[0-9a-f]{64}$/);
});

test("en säljare utan vald insyn får standardinsynen, aldrig en saknad rad", async () => {
  som("owner");
  await team.inviteMember("ny@exempelbolaget.test", "saljare");
  assert.deepEqual(inbjudningsfraga()[0].params.slice(4, 7), [null, false, false]);
});

test("insynen prövas strikt: tom lista, fel form", async () => {
  som("owner");
  assert.equal((await team.inviteMember("ny@exempelbolaget.test", "saljare", { produkter: [], tilldelade: false, korIris: false })).kod, "tom_insyn");
  const trasig = { produkter: ["inte-ett-id"], tilldelade: false, korIris: false };
  assert.equal((await team.inviteMember("ny@exempelbolaget.test", "saljare", trasig)).kod, "ogiltig_insyn");
  assert.deepEqual(g.__fragor, []);
});

test("utan mailväg, och när mejlet faller, är inbjudan ändå skapad och kvittot säger det", async () => {
  som("owner");
  g.__mailvag = false;
  const svar = await team.inviteMember("ny@exempelbolaget.test", "admin");
  assert.equal(svar.success, true);
  assert.equal(svar.kod, "utan_mailvag");
  // Länken bär token och finns bara i mejlet: utan mejlet bjuds personen in igen.
  assert.equal(svar.message, "ny@exempelbolaget.test är inbjuden, men mejlet gick inte iväg. Ta bort inbjudan och bjud in igen.");
  assert.deepEqual(g.__mejl, []);
});

test("en inbjudan som redan väntar sägs vid adressen", async () => {
  som("owner");
  g.__svar = (f) => {
    if (/insert into public\.workspace_invites/.test(f.text)) throw Object.assign(new Error("fel"), { code: "23505" });
    return [];
  };
  const svar = await team.inviteMember("ny@exempelbolaget.test", "admin");
  assert.equal(svar.kod, "finns_redan");
  assert.equal(svar.error, "ny@exempelbolaget.test har redan en inbjudan som väntar.");
  assert.deepEqual(g.__mejl, [], "inget mejl för en inbjudan som inte skapades");
});

test("taket: högst 20 inbjudningsmejl per arbetsyta och dygn, prövat i databasen (granskningen S3)", async () => {
  som("admin");
  g.__svar = (f) => (/rakna_inbjudningsmejl/.test(f.text) ? [{ ok: false }] : []);
  const svar = await team.inviteMember("ny@exempelbolaget.test", "saljare");
  assert.equal(svar.success, false);
  assert.equal(svar.kod, "tak");
  assert.equal(svar.error, "Arbetsytan har skickat 20 inbjudningar det senaste dygnet. Försök igen i morgon.");
  assert.deepEqual(inbjudningsfraga(), [], "ingen inbjudan skapas");
  assert.deepEqual(g.__mejl, []);
  const tak = (g.__fragor ?? []).find((f) => /rakna_inbjudningsmejl/.test(f.text));
  assert.deepEqual(tak?.params, [20]);
});

test("rollbytet och insynen går genom databasens funktioner i en transaktion", async () => {
  som("owner");
  g.__svar = (f) => {
    if (/from public\.profiles/.test(f.text)) return [{ role: "viewer" }];
    if (/satt_medlemsroll|satt_medlemsinsyn/.test(f.text)) return [{ kod: "ok" }];
    return [];
  };
  const svar = await team.andraMedlem(ROBIN, { roll: "saljare", insyn: { produkter: [VAXEL], tilldelade: false, korIris: true } });
  assert.equal(svar.success, true);
  assert.equal(svar.message, "Rollen och insynen är sparade.");
  const texter = (g.__fragor ?? []).map((f) => f.text);
  assert.ok(texter.some((t) => /select public\.satt_medlemsroll\(\$1, \$2\)/.test(t)));
  const insyn = (g.__fragor ?? []).find((f) => /satt_medlemsinsyn/.test(f.text));
  assert.deepEqual(insyn?.params, [ROBIN, [VAXEL], false, true]);
  assert.equal(g.__glomt, 1);
});

test("databasens nej blir meningar med kod", async () => {
  for (const [kod, mening] of [
    ["agare", "Ägarens roll går inte att byta."],
    ["sig_sjalv", "Du kan inte byta din egen roll."],
    ["nekad", "Bara arbetsytans ägare och admin kan ändra roller och insyn."]
  ]) {
    som("owner");
    g.__svar = (f) => (/from public\.profiles/.test(f.text) ? [{ role: "admin" }] : /satt_medlemsroll/.test(f.text) ? [{ kod }] : []);
    const svar = await team.andraMedlem(ROBIN, { roll: "saljare" });
    assert.equal(svar.success, false);
    assert.equal(svar.error, mening);
    assert.equal(g.__glomt, 0);
  }
});

test("en inbjudans roll byts inte, men insynen gör det", async () => {
  som("owner");
  g.__svar = (f) => (/from public\.workspace_invites/.test(f.text) ? [{ email: "ny@exempelbolaget.test", role: "saljare" }] : []);
  assert.equal((await team.andraMedlem(ROBIN, { roll: "admin" })).kod, "inbjudans_roll");
  som("owner");
  g.__svar = (f) => (/from public\.workspace_invites/.test(f.text) ? [{ email: "ny@exempelbolaget.test", role: "saljare" }] : []);
  const svar = await team.andraMedlem(ROBIN, { insyn: { produkter: null, tilldelade: true, korIris: false } });
  assert.equal(svar.success, true);
  const skriv = (g.__fragor ?? []).find((f) => /insert into public\.medlemsinsyn/.test(f.text));
  assert.deepEqual(skriv?.params, [ARBETSYTA, "ny@exempelbolaget.test", null, true, false, AGARE]);
  // En inbjudans rad står på adressen; medlemmens på id:t (granskningen av samlingsgrenen, S3).
  assert.match(skriv?.text ?? "", /on conflict \(workspace_id, email\) where email is not null do update/);
});

test("inbjudans insyn skrivs på adressen med samma konflikt som databasens index (S3)", async () => {
  som("admin");
  await team.inviteMember("ny@exempelbolaget.test", "saljare", { produkter: [VAXEL], tilldelade: false, korIris: false });
  const [f] = inbjudningsfraga();
  assert.match(f.text, /on conflict \(workspace_id, email\) where email is not null do update/);
});

test("listan bär säljarens insyn och markerar den egna raden", async () => {
  som("owner");
  g.__svar = (f) => {
    if (/medlemmarnas_insyn/.test(f.text)) return [{ medlem: ROBIN, produkter: [VAXEL], bara_tilldelade: true, far_kora_iris: false }];
    return [
      { id: AGARE, label: "Kim Exempel", role: "owner", status: "member" },
      { id: ROBIN, label: "Robin Exempel", role: "saljare", status: "member" },
      { id: "i-1", label: "ny@exempelbolaget.test", role: "viewer", status: "invited", produkter: null, bara_tilldelade: false, far_kora_iris: false }
    ];
  };
  const lista = await team.listTeam();
  assert.deepEqual(lista[0], { id: AGARE, label: "Kim Exempel", role: "owner", status: "member", inbjudan: null, insyn: null, sjalv: true });
  assert.deepEqual(lista[1].insyn, { produkter: [VAXEL], tilldelade: true, korIris: false });
  assert.deepEqual(lista[2].insyn, { produkter: null, tilldelade: false, korIris: false });
  assert.equal(lista[2].sjalv, false);
});

test("teamlistan är ägarens och adminens: säljaren och läsaren får en tom lista och databasen nås inte (granskningen S7)", async () => {
  for (const roll of ["saljare", "viewer"]) {
    som(roll);
    g.__svar = () => [{ id: AGARE, label: "Kim Exempel", role: "owner", status: "member" }];
    assert.deepEqual(await team.listTeam(), [], roll);
    assert.deepEqual(g.__fragor, [], roll);
  }
});

// ---- En inbjudan gäller i 14 dagar (andra granskningen av P11) --------------

const INBJUDAN = "33333333-2222-4333-8444-555555555555";

test("listan säger vilka inbjudningar som gått ut eller saknar länkens token", async () => {
  som("admin");
  g.__svar = (f) => {
    if (/medlemmarnas_insyn/.test(f.text)) return [];
    return [
      { id: AGARE, label: "Kim Exempel", role: "owner", status: "member", inbjudan: null },
      { id: "i-1", label: "ny@exempelbolaget.test", role: "viewer", status: "invited", inbjudan: null },
      { id: "i-2", label: "gammal@exempelbolaget.test", role: "saljare", status: "invited", inbjudan: "utgangen" },
      { id: "i-3", label: "tidig@exempelbolaget.test", role: "admin", status: "invited", inbjudan: "utan_token" }
    ];
  };
  const lista = await team.listTeam();
  assert.deepEqual(lista.map((m) => m.inbjudan), [null, null, "utgangen", "utan_token"]);
  const fraga = (g.__fragor ?? []).find((f) => /union all/.test(f.text));
  assert.match(fraga?.text ?? "", /when w\.token_hash is null then 'utan_token'/);
  assert.match(fraga?.text ?? "", /when w\.created_at <= now\(\) - interval '14 days' then 'utgangen'/);
});

test("skicka igen: säljaren, läsaren och kundbesöket når aldrig databasen", async () => {
  for (const roll of ["saljare", "viewer"]) {
    som(roll);
    const svar = await team.skickaInbjudanIgen(INBJUDAN);
    assert.equal(svar.kod, "roll_saknar_ratt", roll);
    assert.deepEqual(g.__fragor, [], roll);
    assert.deepEqual(g.__mejl, [], roll);
  }
  som("owner");
  g.__vy = "kund";
  assert.equal((await team.skickaInbjudanIgen(INBJUDAN)).kod, "kundbesok");
  assert.deepEqual(g.__fragor, []);
  som("owner");
  assert.equal((await team.skickaInbjudanIgen("inte-ett-id")).kod, "finns_inte");
  assert.deepEqual(g.__fragor, []);
});

test("skicka igen: den gamla raden tas bort och en ny skapas med ny token, samma adress och roll", async () => {
  for (const [sparad, ny] of [["saljare", "saljare"], ["member", "admin"], [null, "viewer"]] as const) {
    som("admin");
    g.__svar = (f) => (/delete from public\.workspace_invites/.test(f.text) ? [{ email: "Gammal@Exempelbolaget.test", role: sparad }] : []);
    const svar = await team.skickaInbjudanIgen(INBJUDAN);
    assert.equal(svar.success, true, String(sparad));
    assert.equal(svar.kod, "mejlad");
    assert.equal(svar.message, "gammal@exempelbolaget.test är inbjuden och har fått ett mejl med länken.");
    const bort = (g.__fragor ?? []).find((f) => /delete from public\.workspace_invites/.test(f.text));
    assert.deepEqual(bort?.params, [INBJUDAN, ARBETSYTA]);
    assert.match(bort?.text ?? "", /accepted_at is null/);
    const [f] = inbjudningsfraga();
    assert.equal(inbjudningsfraga().length, 1);
    assert.deepEqual(f.params.slice(0, 4), ["gammal@exempelbolaget.test", ARBETSYTA, ny, AGARE]);
    assert.equal(g.__mejl?.length, 1);
    assert.equal(g.__mejl?.[0].till, "gammal@exempelbolaget.test");
    const token = (g.__mejl?.[0].brodtext ?? "").match(/\/inbjudan\/([A-Za-z0-9_-]{43})/)?.[1] ?? "";
    assert.ok(token, "mejlet bär en ny länk");
    assert.equal(f.params[4], inbjudningshash(token));
    assert.ok(!f.params.includes(token), "token sparas aldrig i klartext");
  }
});

test("skicka igen: en inbjudan som inte finns, och taket, skapar ingenting", async () => {
  som("owner");
  g.__svar = () => [];
  const saknas = await team.skickaInbjudanIgen(INBJUDAN);
  assert.equal(saknas.kod, "finns_inte");
  assert.equal(saknas.error, "Inbjudan finns inte.");
  assert.deepEqual(inbjudningsfraga(), []);
  assert.deepEqual(g.__mejl, []);

  som("owner");
  g.__svar = (f) => (/rakna_inbjudningsmejl/.test(f.text) ? [{ ok: false }] : [{ email: "gammal@exempelbolaget.test", role: "viewer" }]);
  const tak = await team.skickaInbjudanIgen(INBJUDAN);
  assert.equal(tak.kod, "tak");
  assert.ok(!(g.__fragor ?? []).some((f) => /delete from/.test(f.text)), "den gamla raden står kvar");
  assert.deepEqual(inbjudningsfraga(), []);
  assert.deepEqual(g.__mejl, []);
});
