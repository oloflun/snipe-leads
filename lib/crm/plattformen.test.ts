/**
 * Plattformens inställningar (steg 5.6): vem som får se dem, agentinstruktionernas
 * regler och tvåstegsflödets lägen. Exempelvärdena är korta och påhittade med flit
 * (hemlighetsskannern i CI larmar på långa slumpliknande strängar).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { PUBLIK_DEMOLAGE } from "./forhandsvisning.ts";
import { INSTALLNINGSSEKTIONER, menyGrupper, sektionSynlig, sektionTillaten, type Installningslage } from "./installningar.ts";
import {
  AGENTLAGER,
  FEEDBACK_MAX,
  TAK_RESERV,
  TVASTEG_FEL,
  andradForHand,
  far,
  grupperaHemlighet,
  instruktionsfel,
  kallanamn,
  kodRedo,
  lageUrStatus,
  lasesNu,
  plattformsvy,
  rensaKod,
  sparbarGranskning,
  takFor,
  tillDokumentlage,
  type Instruktionslage,
  type Tvasteglage
} from "./plattformen.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

// ---- Vem som får se gruppen ----------------------------------------------------

test("plattformen gäller bara adminvyn: aldrig kundbesök, demovy, kundvy eller läsroll", () => {
  assert.equal(plattformsvy({ vy: "admin", impersonation: null, arLasare: false }), true);
  assert.equal(plattformsvy({ vy: "kund", impersonation: { slug: "x", namn: "X" }, arLasare: false }), false);
  assert.equal(plattformsvy({ vy: "admin", impersonation: { slug: "x", namn: "X" }, arLasare: false }), false);
  assert.equal(plattformsvy({ vy: "demo", impersonation: null, arLasare: false }), false);
  assert.equal(plattformsvy({ vy: "admin", impersonation: null, arLasare: true }), false);
});

const plattformen = () => INSTALLNINGSSEKTIONER.filter((s) => s.grupp === "plattformen");
const admin: Installningslage = { products: ["leads", "support"], addons: [], isPlatformAdmin: true, vy: "admin", impersonation: null, arLasare: false };

test("plattformens båda sektioner är byggda adminsektioner utan länk till dagens sida", () => {
  assert.deepEqual(plattformen().map((s) => s.nyckel), ["plattformen/instruktioner", "plattformen/tvasteg"]);
  for (const s of plattformen()) {
    assert.equal(s.adminOnly, true, s.nyckel);
    assert.equal(s.byggd, true, s.nyckel);
    assert.equal(s.idag, undefined, s.nyckel);
  }
});

test("bara plattformsadmin i adminvyn ser och öppnar plattformen: aldrig kund, läsroll, kundbesök eller demovy", () => {
  const lagen: [string, Installningslage, boolean][] = [
    ["admin", admin, true],
    ["kund", { ...admin, isPlatformAdmin: false }, false],
    ["läsroll", { ...admin, isPlatformAdmin: false, arLasare: true }, false],
    ["kundbesök", { ...admin, vy: "kund", impersonation: { slug: "exempelbolaget", namn: "Exempelbolaget AB" } }, false],
    ["adminens demovy", { ...admin, vy: "demo" }, false],
    ["publika demon", PUBLIK_DEMOLAGE, false]
  ];
  for (const s of plattformen()) {
    for (const [namn, l, vantat] of lagen) {
      assert.equal(sektionTillaten(s, l), vantat, `${s.nyckel}: ${namn}`);
      assert.equal(sektionSynlig(s, l), vantat, `${s.nyckel}: ${namn} (menyn)`);
    }
  }
  // Tvåstegsverifieringen öppnas också för en admin som stoppas av tvåfaktorkravet, men bara i adminvyn.
  const tvasteg = plattformen()[1];
  assert.equal(sektionTillaten(tvasteg, { ...admin, isPlatformAdmin: false, adminUtanTvafaktorkrav: true }), true);
  assert.equal(sektionTillaten(tvasteg, { ...admin, isPlatformAdmin: false, adminUtanTvafaktorkrav: true, vy: "demo" }), false);
  assert.equal(sektionTillaten(plattformen()[0], { ...admin, isPlatformAdmin: false, adminUtanTvafaktorkrav: true }), false);
});

test("den publika demon når aldrig plattformen, varken i menyn eller på adressen", () => {
  assert.equal(PUBLIK_DEMOLAGE.isPlatformAdmin, false);
  assert.ok(!menyGrupper(PUBLIK_DEMOLAGE).some((g) => g.nyckel === "plattformen"));
  // Demosidan frågar registret med demons läge: en okänd eller otillåten sektion svarar 404.
  // Läget är PUBLIK_DEMOLAGE med bara produkterna valda (lib/demo/produkt.ts: demolage, aldrig admin).
  assert.match(las("app/demo/[[...slug]]/page.tsx"), /const lage = demolage\(produkter\);[\s\S]*sektionTillaten\(sektion, lage\)/);
  // Svarsfilen läser inga testlägen i demon.
  assert.match(las("app/forhandsvisning/crm/svar/plattformen.ts"), /typeof window === "undefined" \|\| arPublikDemo\(window\.location\.pathname\) \? null : new URLSearchParams/);
});

test("sidan på servern kräver plattformsadmin OCH adminvyn för plattformens sektioner", () => {
  const sidan = las("app/crm/installningar/[[...sektion]]/page.tsx");
  assert.match(sidan, /if \(!admin \|\| !plattformsvy\(state\)\) notFound\(\);/);
});

// ---- Agentinstruktionerna -----------------------------------------------------

const lage = (over: Partial<Instruktionslage> = {}): Instruktionslage => ({
  agent: "alla",
  ravtext: "",
  feedback: "",
  strukturerad_md: "",
  kalla: "",
  uppdaterad: null,
  aktiv_text: "Regel ett.",
  fran_fil: true,
  hash: "",
  tak: 12_000,
  historik: [],
  ...over
});

test("tre lager med filen som gäller utan sparad version", () => {
  assert.deepEqual(AGENTLAGER.map((l) => l.id), ["alla", "support", "leads"]);
  assert.equal(AGENTLAGER[0].fil, "agent-core/AGENTS.md");
  for (const l of AGENTLAGER) assert.ok(l.namn.sv && l.namn.en && l.om.sv && l.om.en, l.id);
});

test("taket kommer från backenden, 12 000 bara när svaret saknar det", () => {
  assert.equal(takFor(lage({ tak: 40_000 })), 40_000);
  assert.equal(takFor(lage({ tak: 0 })), TAK_RESERV);
  assert.equal(takFor(null), TAK_RESERV);
  assert.equal(TAK_RESERV, 12_000);
  assert.equal(FEEDBACK_MAX, 20_000);
});

test("det agenten läser: filen när inget är sparat, annars tid, källa och hash", () => {
  assert.deepEqual(lasesNu(lage(), "agent-core/AGENTS.md"), { typ: "fil", fil: "agent-core/AGENTS.md", hash: null });
  const sparad = lasesNu(lage({ fran_fil: false, kalla: "bakad", uppdaterad: "2026-11-30T10:00:00Z", hash: "abc123" }), "agent-core/AGENTS.md");
  assert.equal(sparad.typ, "sparad");
  if (sparad.typ === "sparad") {
    assert.equal(sparad.uppdaterad, "2026-11-30T10:00:00Z");
    assert.deepEqual(sparad.kalla, kallanamn("bakad"));
    assert.equal(sparad.hash, "abc123");
  }
});

test("källorna har namn, och en okänd källa heter manuell som i dag", () => {
  assert.equal(kallanamn("ai").sv, "Strukturerad");
  assert.equal(kallanamn("aterstalld").sv, "Återställd");
  assert.equal(kallanamn("bakad").sv, "Inbakad feedback");
  assert.equal(kallanamn("okand").sv, "Manuell");
});

test("lägets form blir förhandsgranskningens: den aktiva texten, taket och versionerna med aktiv markerad", () => {
  const d = tillDokumentlage(
    lage({
      tak: 40_000,
      historik: [
        { id: "v2", kalla: "bakad", aktiv: true, created_at: "2026-11-30T10:00:00Z", ravtext_tecken: 0, strukturerad_tecken: 1200, strukturerad_md: "Ny.", feedback: "Kortare." },
        { id: "v1", kalla: "manuell", aktiv: false, created_at: "2026-11-01T10:00:00Z", ravtext_tecken: 0, strukturerad_tecken: 1, strukturerad_md: undefined, feedback: undefined }
      ]
    })
  );
  assert.equal(d.dokument, "Regel ett.");
  assert.equal(d.max_tecken, 40_000);
  assert.deepEqual(d.historik.map((v) => [v.id, v.aktiv, v.content, v.feedback]), [["v2", true, "Ny.", "Kortare."], ["v1", false, "", ""]]);
  assert.equal(d.historik[0].etikett?.sv, "Inbakad feedback, 1 200 tecken");
  assert.equal(d.historik[1].etikett?.sv, "Manuell, 1 tecken");
  assert.equal(d.historik[1].etikett?.en, "Manual, 1 character");
});

test("Spara kräver ett dokument inom taket och, vid stora borttagningar, kryssrutan", () => {
  assert.deepEqual(sparbarGranskning({ dokument: "Text.", tak: 10, varning: "", lastBorttagning: false }), { far: true, skal: null });
  assert.equal(sparbarGranskning({ dokument: "   ", tak: 10, varning: "", lastBorttagning: false }).far, false);
  const lang = sparbarGranskning({ dokument: "x".repeat(11), tak: 10, varning: "", lastBorttagning: false });
  assert.equal(lang.far, false);
  assert.match(lang.skal?.sv ?? "", /10 tecken/);
  const varning = sparbarGranskning({ dokument: "Text.", tak: 10, varning: "Tar bort mycket.", lastBorttagning: false });
  assert.equal(varning.far, false);
  assert.match(varning.skal?.sv ?? "", /borttagningarna/);
  assert.equal(sparbarGranskning({ dokument: "Text.", tak: 10, varning: "Tar bort mycket.", lastBorttagning: true }).far, true);
});

test("dokumentet är redigerat för hand när det skiljer sig från förhandsgranskningens", () => {
  assert.equal(andradForHand("A", "A"), false);
  assert.equal(andradForHand("A", "A "), true);
});

test("kända fel från servern översätts, okända visas ordagrant", () => {
  assert.equal(instruktionsfel("Kräver plattformsadmin.").en, "Requires platform admin.");
  assert.match(instruktionsfel("SNAJP_MASTER_API_KEY är inte satt i den här miljön. Instruktionerna kan inte nå backenden förrän den finns.").en, /SNAJP_MASTER_API_KEY is not set/);
  assert.equal(instruktionsfel("Backenden svarade 502.").en, "The backend answered 502.");
  assert.equal(instruktionsfel("Okänd agent: x. Giltiga: alla, support, leads.").en, "Unknown agent: x. Valid: alla, support, leads.");
  assert.deepEqual(instruktionsfel("Versionen finns inte."), { sv: "Versionen finns inte.", en: "The version does not exist." });
  assert.deepEqual(instruktionsfel("Något annat."), { sv: "Något annat.", en: "Något annat." });
  assert.equal(instruktionsfel("").sv, "Det gick inte. Försök igen.");
});

// ---- Tvåstegsverifieringen -----------------------------------------------------

test("läget ur statusen: på, av eller påbörjad, och felet som det är", () => {
  assert.deepEqual(lageUrStatus({ ok: true, aktiv: true, paborjad: false, koderKvar: 7, kravs: false }), { typ: "pa", koderKvar: 7, kravs: false });
  assert.deepEqual(lageUrStatus({ ok: true, aktiv: false, paborjad: true, koderKvar: 0, kravs: true }), { typ: "av", paborjad: true, kravs: true });
  assert.deepEqual(lageUrStatus({ ok: false, fel: "ej_admin" }), { typ: "fel", fel: "ej_admin" });
});

test("varje läge har sina handlingar och inga andra", () => {
  const lagen: Tvasteglage[] = [
    { typ: "laddar" },
    { typ: "fel", fel: "fel" },
    { typ: "av", paborjad: false, kravs: false },
    { typ: "inrullning", hemlighet: "EXEMPEL", qr: [[true]], kravs: false },
    { typ: "koder", koder: ["kod-1"] },
    { typ: "pa", koderKvar: 10, kravs: false }
  ];
  const vantat: Record<Tvasteglage["typ"], string[]> = {
    laddar: [],
    fel: [],
    av: ["borja"],
    inrullning: ["bekrafta", "avbryt"],
    koder: ["kopiera", "klar"],
    pa: ["stangAv"]
  };
  const alla = ["borja", "bekrafta", "avbryt", "kopiera", "klar", "stangAv"] as const;
  for (const l of lagen) {
    for (const h of alla) assert.equal(far(l, h), vantat[l.typ].includes(h), `${l.typ}: ${h}`);
  }
});

test("engångskoden: sex tecken krävs, och fältet tar högst 7 siffror eller 12 tecken", () => {
  assert.equal(kodRedo("12345"), false);
  assert.equal(kodRedo(" 12345 "), false);
  assert.equal(kodRedo("123456"), true);
  assert.equal(kodRedo("123 456"), true);
  assert.equal(rensaKod("1234567890", true), "1234567");
  assert.equal(rensaKod("ABCDE-FGHJK-XYZ", false), "ABCDE-FGHJK-");
});

test("hemligheten visas i grupper om fyra för inmatning för hand", () => {
  assert.equal(grupperaHemlighet("EXEMPELKOD"), "EXEM PELK OD");
  assert.equal(grupperaHemlighet("ABCD"), "ABCD");
});

test("varje felkod har text på båda språken, som dagens komponent", () => {
  const koder = ["ej_admin", "fel_kod", "fel_losenord", "for_manga_forsok", "redan_aktiv", "ingen_inrullning", "kraver_losenord", "fel"] as const;
  for (const k of koder) assert.ok(TVASTEG_FEL[k].sv && TVASTEG_FEL[k].en, k);
  assert.equal(TVASTEG_FEL.for_manga_forsok.sv, "För många försök. Vänta några minuter och försök igen.");
});

test("hemligheten och koderna hålls bara i minnet: aldrig i lagring, adress eller konsol", () => {
  const vyn = las("components/crm/app/installningar/TvastegSektion.tsx");
  for (const forbjudet of ["localStorage", "sessionStorage", "console.", "searchParams", "router.replace", "router.push", "history."]) {
    assert.ok(!vyn.includes(forbjudet), forbjudet);
  }
  assert.match(vyn, /inputMode="numeric"/);
  assert.match(vyn, /autoComplete="one-time-code"/);
});
