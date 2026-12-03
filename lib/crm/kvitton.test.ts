/**
 * Kvitton i CRM:et (steg 5.13). Kör: node --test lib/crm/kvitton.test.ts
 *
 * Beteendet är dagens kvittoyta (components/kvitton/KvittoYta.tsx, KvittoOversikt.tsx)
 * och svaren backendens (snajp-support/app/api/kvitton.py, app/kvitton/sammanfattning.py).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  avlasning,
  berakna,
  ejGodkant,
  exportfilnamn,
  faltForFel,
  godkannKropp,
  granskningsordning,
  hamtningar,
  handelseUtfall,
  helaKronor,
  innevarandeManad,
  isoVecka,
  kanRensa,
  kategoriAv,
  kronor,
  mandagar,
  momsOre,
  momsPerSats,
  namnAv,
  obetalda,
  omvandPeriod,
  ore,
  over,
  periodFor,
  periodUrAdress,
  periodvalFor,
  perKategori,
  radbelopp,
  rensatext,
  saknadeFalt,
  satsEtikett,
  senaste,
  skanningstext,
  sorteraGranska,
  statusAv,
  topplista,
  uppladdningstext,
  utanAnmarkning,
  type Kvitto
} from "./kvitton.ts";
import { adminvyVisas, kvittovyVisas } from "./forhandsvisning.ts";

const kvitto = (over_: Partial<Kvitto>): Kvitto => ({
  id: "k",
  datum: "2026-11-30",
  motpart: "Exempelbolaget AB",
  filnamn: null,
  brutto: "125.00",
  momssats: "0.25",
  kategori: "kontorsmateriel",
  kategorietikett: "Kontorsmateriel",
  riktning: "kostnad",
  status: "klar",
  betalstatus: "betald",
  kalla: "mejl",
  mejl_amne: null,
  mejl_avsandare: null,
  valuta: "SEK",
  belopp_original: null,
  anmarkning: "",
  granskningsstatus: "KLAR_FÖR_GRANSKNING",
  flaggor: [],
  ...over_
});

test("beloppen formateras ur strängen, aldrig som flyttal", () => {
  assert.equal(kronor("1234.5"), "1 234,50 kr");
  assert.equal(kronor("1234.5", "en"), "1,234.50 kr");
  assert.equal(kronor("-99.90"), "−99,90 kr");
  assert.equal(kronor(null), "-");
  assert.equal(ore("623.50"), 62350);
  assert.equal(ore("0.1"), 10);
  assert.equal(ore("12,5"), null);
  // Intl grupperar med ett hårt mellanslag.
  assert.equal(helaKronor(1234567).replace(/\s/g, " "), "12 346 kr");
});

test("listans belopp: intäkt med plus, utan kronor originalbeloppet", () => {
  assert.equal(radbelopp(kvitto({ riktning: "intakt", brutto: "1000.00" })), "+1 000,00 kr");
  assert.equal(radbelopp(kvitto({ brutto: null, belopp_original: "49.00 USD" })), "49.00 USD");
  assert.equal(radbelopp(kvitto({ brutto: null, belopp_original: null })), "-");
});

test("momsen räknas ur bruttot och satsen läses som backenden skriver den", () => {
  assert.equal(momsOre(kvitto({ brutto: "125.00", momssats: "0.250" })), 2500);
  assert.equal(momsOre(kvitto({ brutto: "112.00", momssats: "0.12" })), 1200);
  assert.equal(momsOre(kvitto({ momssats: "0" })), 0);
  assert.equal(satsEtikett("0.060"), "6 %");
  assert.equal(satsEtikett("0.3"), "-");
});

test("statusen visar det skarpaste skälet och kön sorteras på angelägenhet", () => {
  assert.equal(statusAv(kvitto({})), "klar");
  assert.equal(statusAv(kvitto({ status: "granska_manuellt", granskningsstatus: "PRIORITERAD_GRANSKNING" })), "prioriterad");
  assert.equal(statusAv(kvitto({ status: "granska_manuellt", granskningsstatus: "KRÄVER_MANUELL_HÄMTNING" })), "hamta");
  assert.equal(statusAv(kvitto({ status: "granska_manuellt", granskningsstatus: null })), "granska");
  assert.equal(granskningsordning({ granskningsstatus: undefined }), 2);
  const rader = sorteraGranska([
    kvitto({ id: "a", granskningsstatus: "BEHÖVER_GRANSKNING", datum: "2026-11-01" }),
    kvitto({ id: "b", granskningsstatus: "PRIORITERAD_GRANSKNING", datum: "2026-10-01" }),
    kvitto({ id: "c", granskningsstatus: "BEHÖVER_GRANSKNING", datum: "2026-11-20" })
  ]);
  assert.deepEqual(rader.map((r) => r.id), ["b", "c", "a"]);
});

test("namn och kategori följer dagens ordning", () => {
  assert.deepEqual(namnAv(kvitto({ motpart: null, mejl_amne: "Kvitto 42" })), { sv: "Kvitto 42", en: "Kvitto 42" });
  assert.equal(namnAv(kvitto({ motpart: null, riktning: "intakt" })).sv, "Kundfaktura");
  assert.equal(kategoriAv(kvitto({ kategori: "biljett" })).en, "Travel & transport");
  assert.equal(kategoriAv(kvitto({ kategori: null })).sv, "Okategoriserat");
  assert.equal(kategoriAv(kvitto({ kategori: "ny_nyckel", kategorietikett: "Ny" })).sv, "Ny");
});

test("perioden: innevarande månad, adressens om den är giltig", () => {
  const nu = new Date(2026, 1, 14);
  assert.deepEqual(innevarandeManad(nu), { fran: "2026-02-01", till: "2026-02-28" });
  assert.deepEqual(periodUrAdress("2026-01-01", "2026-01-31", nu), { fran: "2026-01-01", till: "2026-01-31" });
  assert.deepEqual(periodUrAdress("igår", null, nu), { fran: "2026-02-01", till: "2026-02-28" });
});

test("periodväljarens förval, och en egen period", () => {
  const nu = new Date(2026, 0, 15);
  assert.deepEqual(periodFor("forra", nu), { fran: "2025-12-01", till: "2025-12-31" });
  assert.deepEqual(periodFor("kvartal", nu), { fran: "2025-11-01", till: "2026-01-31" });
  assert.deepEqual(periodFor("ar", nu), { fran: "2026-01-01", till: "2026-12-31" });
  assert.deepEqual(periodFor("tolv", nu), { fran: "2025-01-15", till: "2026-01-15" });
  assert.equal(periodvalFor({ fran: "2026-01-01", till: "2026-01-31" }, nu), "manad");
  assert.equal(periodvalFor({ fran: "2026-01-02", till: "2026-01-31" }, nu), "egen");
});

test("tolv veckor som slutar med veckan för i dag, med ISO-veckor", () => {
  const m = mandagar("2026-12-02");
  assert.equal(m.length, 12);
  assert.equal(m[11], "2026-11-30");
  assert.equal(m[0], "2026-09-14");
  assert.equal(isoVecka("2026-11-30"), 49);
  assert.equal(isoVecka("2027-01-01"), 53);
});

test("översikten räknar bara klara underlag, intäkter för sig", () => {
  const idag = "2026-12-02";
  const rader = [
    kvitto({ id: "1", datum: "2026-11-30", brutto: "125.00", momssats: "0.25" }),
    kvitto({ id: "2", datum: "2026-11-30", brutto: "1000.00", momssats: "0.25", riktning: "intakt", kategori: null }),
    kvitto({ id: "3", datum: "2026-11-25", brutto: "500.00", status: "granska_manuellt" }),
    kvitto({ id: "4", datum: "2026-10-20", brutto: "250.00" }),
    kvitto({ id: "5", datum: null, brutto: "99.00" })
  ];
  const s = berakna(rader, idag);
  assert.deepEqual(s.nu, { in: 100000, ut: 12500, utgaende: 20000, ingaende: 2500 });
  assert.deepEqual(s.forra, { in: 0, ut: 25000, utgaende: 0, ingaende: 5000 });
  assert.equal(s.granska.length, 1);
  assert.deepEqual(s.antalNu, { kvitton: 1, fakturor: 1 });
  assert.equal(s.veckor.at(-1)?.intakter, 1000);
  assert.equal(over(s.nu), 100000 - 20000 - (12500 - 2500));
  const moms = momsPerSats(s.period);
  assert.equal(moms.utgaende, 20000);
  assert.equal(moms.ingaende, 2500);
  assert.equal(moms.netto, 17500);
  assert.deepEqual(perKategori(s.period).map((p) => p.nyckel), ["kontorsmateriel"]);
});

test("topplistan, obetalda och de senaste", () => {
  const rader = [
    kvitto({ id: "a", motpart: "A AB", brutto: "100.00" }),
    kvitto({ id: "b", motpart: "A AB", brutto: "300.00" }),
    kvitto({ id: "c", motpart: "B AB", brutto: "100.00", betalstatus: "obetald", forfallodatum: "2026-12-20" }),
    kvitto({ id: "d", motpart: "C AB", brutto: "50.00", betalstatus: "obetald", forfallodatum: "2026-12-10", datum: "2026-12-01" })
  ];
  const topp = topplista(rader, 2);
  assert.deepEqual(topp.map((t) => [t.namn, t.antal, t.ore]), [["A AB", 2, 40000], ["B AB", 1, 10000]]);
  assert.deepEqual(obetalda(rader).map((k) => k.id), ["d", "c"]);
  assert.equal(senaste(rader, 1)[0].id, "d");
});

test("avläsningen: rena av de med granskningsstatus, och de vanligaste flaggorna", () => {
  const rader = [
    kvitto({ id: "a" }),
    kvitto({ id: "b", status: "granska_manuellt", flaggor: ["oläsligt"] }),
    kvitto({ id: "c", granskningsstatus: null, kalla: "uppladdning", momssats: null, datum: null })
  ];
  assert.deepEqual(utanAnmarkning(rader), { rena: 1, av: 2, andel: 0.5 });
  const a = avlasning(rader);
  assert.equal(a.mejl, 2);
  assert.equal(a.uppladdat, 1);
  assert.equal(a.utanMoms, 1);
  assert.equal(a.utanDatum, 1);
  assert.deepEqual(a.flaggor.map((f) => f.flagga), ["oläsligt"]);
});

test("godkännandet frågar bara efter det som saknas, och kategori aldrig för en intäkt", () => {
  assert.deepEqual(saknadeFalt(kvitto({})), []);
  assert.deepEqual(saknadeFalt(kvitto({ brutto: null, momssats: null, datum: null, motpart: null, kategori: null, betalstatus: null })), ["brutto", "momssats", "datum", "motpart", "kategori", "betalstatus"]);
  assert.deepEqual(saknadeFalt(kvitto({ kategori: null, riktning: "intakt" })), []);
});

test("godkännandets kropp prövas som backenden prövar den", () => {
  const falt = ["brutto", "momssats", "datum", "betalstatus"] as const;
  const ok = godkannKropp(falt, { brutto: "1 234,5", momssats: "12", datum: "2026-11-30", betalstatus: "obetald" });
  assert.deepEqual(ok, { kropp: { brutto: "1234.5", momssats: "0.12", datum: "2026-11-30", betalstatus: "obetald" } });
  const fel = godkannKropp(falt, { brutto: "abc", momssats: "", datum: "30/11", betalstatus: "" });
  assert.ok("fel" in fel);
  assert.deepEqual(Object.keys(fel.fel).sort(), ["betalstatus", "brutto", "datum", "momssats"]);
  assert.ok("fel" in godkannKropp(["kategori"], { kategori: "it_tjanst" }));
  assert.equal(faltForFel("Datum ska vara ÅÅÅÅ-MM-DD."), "datum");
  assert.equal(faltForFel("Beloppet går inte att tolka."), "brutto");
  assert.equal(faltForFel("Kvittot är redan godkänt."), null);
  assert.equal(ejGodkant(["moms saknas"]).sv, "Kvittot kunde inte godkännas ännu: moms saknas");
  assert.equal(ejGodkant([]).en, "The receipt could not be approved yet: fields missing.");
});

test("utfallen i klartext, ental och flertal", () => {
  assert.equal(uppladdningstext({ in: 1, fel: [] }).sv, "1 fil kom in.");
  assert.equal(uppladdningstext({ in: 2, fel: [{ filnamn: "a.pdf", skal: { sv: "x", en: "x" } }] }).en, "2 files got in, 1 file did not get in.");
  assert.equal(skanningstext(null).sv, "Hämtar inkorgen");
  assert.equal(skanningstext({ lasta: 3, totalt: 12 }).sv, "Läser mejl 3 av 12");
  assert.equal(handelseUtfall({ utfall: "kvitto_granska", granskningsstatus: "PRIORITERAD_GRANSKNING" }).badge, "red");
  assert.equal(handelseUtfall({ utfall: "ej_kvitto" }).badge, null);
  assert.equal(exportfilnamn('attachment; filename="kvitton-2026-11-01-2026-11-30.csv"', "a", "b"), "kvitton-2026-11-01-2026-11-30.csv");
  assert.equal(exportfilnamn(null, "2026-11-01", "2026-11-30"), "kvitton-2026-11-01-2026-11-30.csv");
  assert.match(rensatext(3, 1).sv, /3 underlag raderas.*1 underlag utan datum.*inte att ångra/);
  assert.match(rensatext(1, 0).en, /^1 document will be deleted/);
});

test("en avbruten uppladdning säger vad som inte hann bekräftas", () => {
  assert.equal(uppladdningstext({ in: 2, fel: [], kvar: ["c.pdf"] }).sv, "2 filer kom in, 1 fil hann inte bekräftas.");
  assert.equal(
    uppladdningstext({ in: 0, fel: [{ filnamn: "a.pdf", skal: { sv: "x", en: "x" } }], kvar: ["b.pdf", "c.pdf"] }).en,
    "0 files got in, 1 file did not get in, 2 files were not confirmed."
  );
  assert.equal(uppladdningstext({ in: 1, fel: [], kvar: [] }).sv, "1 fil kom in.");
});

test("Rensa bara när listan är den visade periodens (KV-30)", () => {
  const p = { fran: "2026-11-01", till: "2026-11-30" };
  const bas = { far: true, laddar: false, fel: false, antal: 12, rensar: false, period: p };
  assert.equal(kanRensa(bas), true);
  assert.equal(kanRensa({ ...bas, laddar: true }), false, "medan listan laddas efter ett periodbyte");
  assert.equal(kanRensa({ ...bas, fel: true }), false, "efter ett hämtfel");
  assert.equal(kanRensa({ ...bas, antal: 0 }), false);
  assert.equal(kanRensa({ ...bas, far: false }), false);
  assert.equal(kanRensa({ ...bas, rensar: true }), false);
  assert.equal(kanRensa({ ...bas, period: { fran: "2026-12-01", till: "2026-11-30" } }), false, "omvänd period");
  assert.equal(omvandPeriod({ fran: "2026-12-01", till: "2026-11-30" }), true);
  assert.equal(omvandPeriod(p), false);
  assert.equal(omvandPeriod({ fran: "2026-11-30", till: "2026-11-30" }), false);
});

test("bara senaste hämtningen för den visade perioden får skriva", () => {
  const h = hamtningar();
  const nov = "2026-11-01|2026-11-30";
  const okt = "2026-10-01|2026-10-31";
  h.visa(nov);
  const a = h.starta(nov);
  assert.ok(a != null);
  // Perioden byts till oktober medan novembers svar är på väg: novembers svar kastas.
  h.visa(okt);
  assert.equal(h.galler(a, nov), false);
  // Ett anrop från en gammal closure (novembers period) startar inte och stör inte oktobers.
  const b = h.starta(okt);
  assert.equal(h.starta(nov), null);
  assert.ok(b != null && h.galler(b, okt));
  // Två anrop för samma period: det äldre kastas, det nyare gäller.
  const c = h.starta(okt);
  assert.ok(c != null);
  assert.equal(h.galler(b, okt), false);
  assert.equal(h.galler(c, okt), true);
  // Samma period igen (en ny rendering) gör inget ogiltigt.
  h.visa(okt);
  assert.equal(h.galler(c, okt), true);
});

test("förhandsvisningen visar kvittovyerna bara för plattformsadmin, aldrig i demon", () => {
  const admin = { isPlatformAdmin: true, vy: "admin" as const };
  assert.equal(kvittovyVisas("kvitton", admin, false), true);
  assert.equal(kvittovyVisas("kvitton/underlag", admin, false), true);
  assert.equal(kvittovyVisas("kvitton/assistenten", admin, false), true);
  assert.equal(kvittovyVisas("kvitton", admin, true), false);
  assert.equal(kvittovyVisas("kvitton", { isPlatformAdmin: false, vy: "admin" as const }, false), false);
  assert.equal(kvittovyVisas("kvitton", { isPlatformAdmin: true, vy: "demo" as const }, false), false);
  assert.equal(kvittovyVisas("kvitton/okand", admin, false), false);
  // Adminvyerna rörs inte av kvittovyerna.
  assert.equal(adminvyVisas("kvitton", admin, false), false);
});
