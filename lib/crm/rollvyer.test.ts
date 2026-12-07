/**
 * Vyerna följer rolltabellen (planen P11 steg 8). Kör: node --test lib/crm/rollvyer.test.ts
 *
 * Kör Iris, produktens redigering, ansvarig i leadpanelen och inställningarnas
 * sektioner visas efter `far` (lib/auth/roller.ts). Backenden nekar samma sak en
 * gång till (INV-SEC-020); det här låser att knapparna säger det i förväg, med
 * skälet, och att förhandsvisningen kan visa varje roll (`?roll=`, `&korIris=1`).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { test } from "node:test";

const ROT = new URL("../../", import.meta.url);
// Radsluten normaliseras: i en CRLF-utcheckning (core.autocrlf) hittade ett prov som söker "\n}\n"
// aldrig slutet på funktionen och prövade resten av filen (granskningen av samlat, småsak 9).
const las = (fil: string) => readFileSync(new URL(fil, ROT), "utf8").replace(/\r\n/g, "\n");

// `@/x` → repoets x.ts, som tsconfigs paths gör i Next, och relativa importer utan ändelse får `.ts`.
registerHooks({
  resolve(specifier, context, nextResolve) {
    const utanAndelse = !/\.[cm]?[jt]sx?$/.test(specifier);
    if (specifier.startsWith("@/")) return nextResolve(new URL(`${specifier.slice(2)}.ts`, ROT).href, context);
    if (utanAndelse && specifier.startsWith(".") && context.parentURL) return nextResolve(new URL(`${specifier}.ts`, context.parentURL).href, context);
    return nextResolve(specifier, context);
  }
});

const { INSTALLNINGSSEKTIONER, forstaSektionen, sektionTillaten, sektionsalias } = await import("./installningar.ts");
const { svaraIris } = await import("../../app/forhandsvisning/crm/svar/iris.ts");

type Lage = Parameters<typeof forstaSektionen>[0];
const KUND: Lage = { products: ["leads"], addons: [], isPlatformAdmin: false, vy: "admin" };

test("sektionerna hör till rätt handling", () => {
  const handling = (nyckel: string) => INSTALLNINGSSEKTIONER.find((s) => s.nyckel === nyckel)?.handling;
  for (const n of ["foretaget", "iris", "kundtjanst", "integrationer"]) assert.equal(handling(n), "foretag", n);
  for (const n of ["vad-ni-saljer", "kunskapsbas", "rost"]) assert.equal(handling(n), "produkter", n);
  assert.equal(handling("kanaler"), "mejl");
  // Inkorgar står på sidan Mejl sedan P2, som alla roller ser (valen låsta med skälet). Inkorgarnas
  // knappar prövar därför själva handlingen mejl, som sektionen gjorde förut.
  assert.deepEqual(sektionsalias(["inkorgar"]), { nyckel: "mejl", ankare: "mejl-inkorgar" });
  assert.match(las("components/crm/app/installningar/InkorgarSektion.tsx"), /const skrivratt = useRollratt\("mejl"\);/);
  assert.equal(handling("team"), "team");
});

test("säljaren och läsaren öppnar inte Företaget, och första sektionen är en de får öppna", () => {
  for (const roll of ["saljare", "lasare"] as const) {
    const lage = { ...KUND, roll };
    const foretaget = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "foretaget");
    assert.ok(foretaget);
    assert.equal(sektionTillaten(foretaget, lage), false, roll);
    const forsta = forstaSektionen(lage);
    assert.notEqual(forsta, "foretaget", roll);
    const sektion = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === forsta);
    assert.ok(sektion && sektionTillaten(sektion, lage), `${roll}: ${forsta}`);
  }
  for (const roll of ["agare", "admin"] as const) assert.equal(forstaSektionen({ ...KUND, roll }), "foretaget", roll);
  assert.equal(forstaSektionen(KUND), "foretaget");
});

test("vyernas knappar prövar rollen med rätt handling", () => {
  const krav: [string, RegExp][] = [
    ["components/crm/app/iris/IrisOversiktVy.tsx", /useRollratt\("kora_iris", "test"\)/],
    ["components/crm/app/iris/KorningarVy.tsx", /useRollratt\("kora_iris", "test"\)/],
    ["components/crm/app/iris/LeadsVy.tsx", /useRollratt\("kora_iris"/],
    ["components/crm/app/iris/ProdukterVy.tsx", /useRollratt\("produkter"\)/],
    ["components/crm/app/iris/ProduktVy.tsx", /useRollratt\("produkter"\)[\s\S]*useRollratt\("kora_iris"\)/],
    ["components/crm/app/iris/Ansvarig.tsx", /useRollratt\("ansvarig"\)/],
    // Gör till lead startar utkastkedjan: körrätt, med skälet synligt (samlingsgranskningens S2).
    ["components/crm/app/iris/SamtalVy.tsx", /const korIris = useRollratt\("kora_iris"\)[\s\S]*<MedSkal ratt=\{korIris\}>\s*<Button\s+label=\{text\(\{ sv: "Gör till lead"/],
    ["components/crm/app/iris/LeadPanel.tsx", /<Ansvarig\b/],
    // Länkarna till Iris inställningar (sektionen hör till foretag) visas bara för den som får öppna den.
    ["components/crm/app/iris/KorningarVy.tsx", /useRollenSer\("foretag"\)[\s\S]*serInstallningar \? \(\s*<Button[^\n]*installningar\/iris/],
    ["components/crm/app/Arbetsytemeny.tsx", /useRollenSer\("foretag"\)[\s\S]*products\.includes\("leads"\) && serIrisInstallningar/]
  ];
  for (const [fil, monster] of krav) assert.match(las(fil), monster, fil);
});

test("Kör Iris visar skälet som synlig text bredvid knappen när den är avstängd (granskningen S4)", () => {
  const kit = las("components/crm/app/kit.tsx");
  const medSkal = kit.slice(kit.indexOf("export function MedSkal"));
  assert.match(medSkal, /!ratt\.far && ratt\.skal/);
  assert.match(medSkal, /\{ratt\.skal\}/);
  // Ingen brytpunkt döljer texten: den står vid alla bredder.
  assert.doesNotMatch(medSkal.slice(0, medSkal.indexOf("\n}\n")), /\b(hidden|sm:|md:|lg:)/);
  for (const fil of ["components/crm/app/iris/KorningarVy.tsx", "components/crm/app/iris/IrisOversiktVy.tsx", "components/crm/app/iris/LeadsVy.tsx"]) {
    assert.match(las(fil), /<MedSkal ratt=\{(skriv|korIrisRatt)\}>\s*<Button[\s\S]{0,200}Kör Iris/, fil);
  }
});

test("Leads massåtgärder stängs av med skäl för roller som backenden nekar (granskningen S8)", () => {
  const vy = las("components/crm/app/iris/LeadsVy.tsx");
  // Bearbeta om, Skapa utkast, Skapa om och Skapa uppföljning är körningar (kora_iris); Ta bort är företagets.
  assert.match(vy, /label: text\(\{ sv: "Bearbeta om"[^\n]*\.\.\.menyFor\(korIrisRatt/);
  assert.match(vy, /label: text\(\{ sv: "Skapa om utkast"[^\n]*\.\.\.menyFor\(korSkicka\)/);
  assert.match(vy, /label: text\(\{ sv: "Skapa uppföljning"[^\n]*\.\.\.menyFor\(korSkicka\)/);
  assert.match(vy, /const korSkicka = useRollratt\("kora_iris", "skicka"\)/);
  assert.match(vy, /Skapa utkast \(\$\{utan\}\)[^\n]*isDisabled=\{avKor\.isDisabled/);
  assert.match(vy, /label=\{text\(\{ sv: "Ta bort", en: "Delete" \}\)\}[^\n]*\{\.\.\.avTaBort\}/);
  assert.match(vy, /const avTaBort = avFor\(bada\(valtRatt, foretagRatt\)\)/);
});

test("useRollratt bygger på skrivrätten och ger skälet på båda språken", () => {
  const kit = las("components/crm/app/kit.tsx");
  const krop = kit.slice(kit.indexOf("export function useRollratt"), kit.indexOf("export type Skrivratt"));
  assert.match(krop, /const bas = useSkrivratt\(underBesok\);\s*[\s\S]*if \(!bas\.far \|\| !roll\) return bas;/);
  assert.match(kit, /rollenFar\(roll, handling, insyn\?\.korIris === true\)/);
  const block = kit.slice(kit.indexOf("const ROLLSKAL"), kit.indexOf("export function useRollratt"));
  for (const h of ["betalning", "team", "mejl", "foretag", "produkter", "kora_iris", "arbeta", "ansvarig"]) {
    assert.match(block, new RegExp(`${h}: \\{\\s*sv: "[^"]+",\\s*en: "[^"]+"\\s*\\}`), h);
  }
});

test("förhandsvisningen läser ?roll= och &korIris=1 och ger dem till dashboardläget", () => {
  assert.match(las("app/forhandsvisning/crm/[[...vy]]/page.tsx"), /\["agare", "admin", "saljare", "lasare"\][^\n]*ett\("roll"\)/);
  assert.match(las("app/forhandsvisning/crm/[[...vy]]/page.tsx"), /korIris: ett\("korIris"\) === "1"/);
  const fv = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  assert.match(fv, /roll: l\.roll \?\? undefined/);
  assert.match(fv, /korIris: l\.roll === "saljare" && l\.korIris === true/);
  // Utan sektion öppnas den första sektion rollen får, som på appens sida.
  assert.match(fv, /vy\.slice\("installningar\/"\.length\) \|\| forstaSektionen\(state\)/);
});

const anrop = async (vag: string, init?: RequestInit) => {
  const svar = svaraIris(new URL(`https://forhandsvisning.test/api/snajp-support/leads${vag}`), init);
  assert.ok(svar, vag);
  const r = await svar;
  return { status: r.status, kropp: JSON.parse(await r.text()) as Record<string, unknown> };
};

test("förhandsvisningen svarar med medlemmarna och byter ansvarig", async () => {
  const { kropp: m } = await anrop("/medlemmar");
  const medlemmar = m.medlemmar as { id: string; label: string; sjalv?: boolean }[];
  assert.ok(medlemmar.length >= 2);
  assert.ok(medlemmar.some((x) => x.sjalv));
  for (const x of medlemmar) assert.match(x.label, /Exempel$/);

  const { kropp: lista } = await anrop("/prospects?lista=1");
  const id = (lista.prospects as { id: string }[])[0].id;
  const ny = medlemmar[0].id;
  const byt = await anrop(`/prospects/${id}/ansvarig`, { method: "PUT", body: JSON.stringify({ ansvarig_anvandare: ny }) });
  assert.equal(byt.status, 200);
  assert.equal((byt.kropp.prospect as { ansvarig_anvandare: string }).ansvarig_anvandare, ny);
  const { kropp: hela } = await anrop(`/prospects/${id}`);
  assert.equal((hela.prospect as { ansvarig_anvandare: string }).ansvarig_anvandare, ny);

  const okand = await anrop(`/prospects/${id}/ansvarig`, { method: "PUT", body: JSON.stringify({ ansvarig_anvandare: "inte-en-medlem" }) });
  assert.equal(okand.status, 422);
  const tom = await anrop(`/prospects/${id}/ansvarig`, { method: "PUT", body: JSON.stringify({ ansvarig_anvandare: null }) });
  assert.equal((tom.kropp.prospect as { ansvarig_anvandare: string | null }).ansvarig_anvandare, null);
});
