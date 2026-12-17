/**
 * Överlämningskortets klickvägar (planen 2026-12-13, uppgift 2.9). Kör: node --test lib/crm/overlamning.test.ts
 *
 * Varje skäl till överlämning har ett nästa steg i backenden (snajp-support/tests/ka/
 * test_overlamning.py prövar det). Här prövas att varje steg har en klickväg, att vägen
 * bara pekar på poster som finns i navigationens register och syns för plattformsadmin, och
 * att orden i den finns på båda språken. Listorna jämförs med backendens, som läses som text.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { ADMIN } from "../admin/sprak.ts";
import { KORTET_FEL } from "./adminfelrapporter.ts";
import {
  KLICKVAGAR,
  OV_FRAGOR,
  OV_GRUNDER,
  OV_KRAV,
  OV_MAIN_VILLKOR,
  OV_STEG,
  arOverlamning,
  klickvag,
  kontrollenIMain,
  type Vagdel
} from "./overlamning.ts";
import { ADMINOVERSIKT, NAVDATA } from "./vyregister.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const PY = readFileSync(join(ROT, "snajp-support", "app", "ka", "overlamning.py"), "utf8");

/** En tupel eller en ordboks nycklar ur backendens fil. */
function pythonlista(namn: string, nycklar = false): string[] {
  const traff =
    PY.match(new RegExp(`^${namn}: [^=\\n]+= [({]([^\\n]*)[)}]$`, "m")) ?? PY.match(new RegExp(`^${namn}: [^=\\n]+= [({]\\n([\\s\\S]*?)^[)}]`, "m"));
  assert.ok(traff, namn);
  const rader = traff[1].split("\n").filter((r) => !r.trim().startsWith("#"));
  const monster = nycklar ? /"([a-z_]+)":/g : /"([a-z_]+)"/g;
  return [...rader.join("\n").matchAll(monster)].map((m) => m[1]);
}

test("stegen, frågorna, grunderna och kraven är desamma som backendens", () => {
  assert.deepEqual([...OV_STEG].sort(), pythonlista("STEG").sort());
  assert.deepEqual([...OV_FRAGOR].sort(), pythonlista("FRAGOR").sort());
  assert.deepEqual([...OV_GRUNDER].sort(), pythonlista("GRUNDER").sort());
  assert.deepEqual([...OV_KRAV].sort(), pythonlista("REGLER", true).sort());
});

test("varje steg i backenden har en klickväg, och varje väg börjar i sidofältet", () => {
  for (const steg of pythonlista("STEG")) {
    const vag = (KLICKVAGAR as Record<string, Vagdel[]>)[steg];
    assert.ok(vag && vag.length >= 2, steg);
    assert.ok("post" in vag[0], `${steg}: vägen börjar inte med en post i sidofältet`);
  }
  // Varje skäl i backendens NASTA_STEG leder till ett steg med en väg.
  const block = PY.match(/^NASTA_STEG: [^=]+= \{([\s\S]*?)^\}/m);
  assert.ok(block, "NASTA_STEG");
  const par = [...block[1].matchAll(/"([a-z_]+)": "([a-z_]+)"/g)];
  assert.ok(par.length >= 20, "NASTA_STEG gick inte att läsa");
  for (const [, skal, steg] of par) assert.ok((KLICKVAGAR as Record<string, Vagdel[]>)[steg], `${skal} → ${steg}`);
});

test("vägarna pekar bara på byggda poster som plattformsadmin ser, och på ord som finns", () => {
  for (const [steg, vag] of Object.entries(KLICKVAGAR)) {
    for (const del of vag) {
      if ("post" in del) {
        const post = NAVDATA.find((p) => p.nyckel === del.post);
        assert.ok(post, `${steg}: ${del.post} finns inte i registret`);
        assert.equal(post.byggd, true, `${steg}: ${del.post} är inte byggd`);
        assert.ok(post.iMenyn !== false, `${steg}: ${del.post} står inte i sidofältet`);
        assert.ok(!post.produkt && !post.tillagg, `${steg}: ${del.post} kräver en produkt eller ett tillägg`);
      }
      if ("admin" in del) assert.ok(ADMIN[del.admin]?.sv && ADMIN[del.admin]?.en, `${steg}: ${del.admin}`);
    }
  }
});

test("klickvägen står hela på båda språken, med ärendets värden insatta", () => {
  const varden = { nummer: "F-0058", slug: "exempelbolaget", systemarende: "F-0099" };
  for (const steg of OV_STEG) {
    const vag = klickvag(steg, varden);
    for (const del of vag) {
      assert.ok(del.sv.trim() && del.en.trim(), steg);
    }
  }
  const oversikt = NAVDATA.find((p) => p.nyckel === ADMINOVERSIKT)!;
  assert.deepEqual(
    klickvag("ta_rattningen", varden).map((d) => d.sv),
    [oversikt.kortnamn!.sv, KORTET_FEL.sv, ADMIN.frRubrik.sv, "F-0058", ADMIN.frBytLage.sv, ADMIN.frAtgard_rattning.sv]
  );
  assert.deepEqual(klickvag("miljon", varden).map((d) => d.en), ["Platform", "Customers", "exempelbolaget"]);
  assert.deepEqual(klickvag("systemarendet", varden).map((d) => d.sv).slice(-1), ["F-0099"]);
  // Ett okänt steg får ingen gissad väg: samma som när spåret ska väljas.
  assert.deepEqual(klickvag("nagot_nytt", varden), klickvag("valj_spar", varden));
  assert.equal(klickvag("systemarendet", { ...varden, systemarende: null }).at(-1)!.sv, "–");
});

test("ett svar utan kortet, eller i fel form, ritar inget kort", () => {
  assert.equal(arOverlamning(null), false);
  assert.equal(arOverlamning({ steg: "ta_rattningen" }), false);
  assert.equal(
    arOverlamning({ steg: "ta_rattningen", varv: 1, provat: {}, lagen: {}, regler: [] }),
    true
  );
});

test("kontrollen i main: samma villkor som backenden, och varje villkor har en text på båda språken", () => {
  // Uppgift 8.2b: villkoren läses ur snajp-support/app/ka/kontroll_main.py som text.
  const km = readFileSync(join(ROT, "snajp-support", "app", "ka", "kontroll_main.py"), "utf8");
  const traff = km.match(/^VILLKOR: [^=\n]+= \(([^\n]*)\)$/m);
  assert.ok(traff, "VILLKOR");
  assert.deepEqual([...traff[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]), [...OV_MAIN_VILLKOR]);
  for (const v of OV_MAIN_VILLKOR) {
    assert.ok(ADMIN[`frOvMain_${v}`]?.sv && ADMIN[`frOvMain_${v}`]?.en, v);
  }
  assert.ok(ADMIN.frOvMain?.sv && ADMIN.frOvMain?.en);
});

test("kontrollen i main på kortet: bara i rätt form, annars ingen", () => {
  const alla = { driftsatt: true, sett: false, las: true, andra_kunder: true, svaret: true, kunskapen: true };
  assert.deepEqual(kontrollenIMain({ kontroll_main: { ...alla, delas_av: 1, utfall: "nej" } }), {
    ...alla,
    delas_av: 1,
    utfall: "nej"
  });
  assert.equal(kontrollenIMain({ kontroll_main: null }), null);
  assert.equal(kontrollenIMain({}), null);
  assert.equal(kontrollenIMain(null), null);
  assert.equal(kontrollenIMain({ kontroll_main: { ...alla, delas_av: 1, utfall: "kanske" } as never }), null);
  assert.equal(kontrollenIMain({ kontroll_main: { ...alla, sett: "ja", delas_av: 1, utfall: "ja" } as never }), null);
  assert.equal(kontrollenIMain({ kontroll_main: { ...alla, delas_av: -3, utfall: "ja" } })?.delas_av, 0);
});
