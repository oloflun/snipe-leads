/**
 * Hårdtestets kundstock genom webbens listimport (Antons handoff 2026-11-30 § 5).
 *
 * Filerna i fixtures/kunddata är samma byte som API:t mäts med
 * (snajp-support/tests/crm/kunddata.py): en påhittad kundstock med känt facit,
 * skriven som svensk Excel sparar den i fem teckenkodningar, som en engelsk
 * export och som Excels Unicode-text, med varje värde i de skrivsätt som
 * förekommer. Här går varje fil genom hela kedjan (filläsare, rubrikrad,
 * kolumnmatchning, radbyggare) och jämförs med facit, fält för fält.
 *
 * Regeln: ett värde som går att tolka blir facits värde, och inget faller bort
 * utan en anmärkning. Samma fil ska ge samma utfall här och i API:t.
 *
 * Filerna skrivs av `python -m tests.crm.kunddata_fixturer` (snajp-support/),
 * aldrig för hand. Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { lasImportfil } from "./importfil.ts";
import { gissaKolumner, tolkaTabell } from "./importmallar.ts";
import { tolkaRader } from "./importrader.ts";
import { TOMT, tolkaDatum, tolkaOrgnr, tolkaTelefon } from "./importvarden.ts";

type Bolag = Record<"name" | "org_number" | "domain" | "email" | "phone" | "address.city" | "contract_end", string>;
type Facit = { antal: number; former: { fil: string; beskrivning: string }[]; bolag: Bolag[] };
type Datumfall = {
  lika: [string, string | null][];
  manadforst: [string, string][];
  olika: { text: string; webben: string | null; api: string | null; skal: string }[];
};

const mapp = new URL("./fixtures/kunddata/", import.meta.url);
const facit = JSON.parse(readFileSync(new URL("facit.json", mapp), "utf-8")) as Facit;
const datum = JSON.parse(readFileSync(new URL("datum.json", mapp), "utf-8")) as Datumfall;

/** Importradens fält och facits namn. */
const FALT = {
  company_name: "name",
  orgnr: "org_number",
  website: "domain",
  contact_email: "email",
  contact_phone: "phone",
  ort: "address.city",
  avtalsslut: "contract_end"
} as const;

/** Kodningen filläsaren ska känna igen. */
const KODNING: Record<string, string> = {
  "csv_excel_utf8_bom.csv": "utf-8",
  "csv_excel_windows1252.csv": "windows-1252",
  "csv_engelsk_citerad.csv": "utf-8",
  "tsv_excel_utf16.csv": "utf-16le",
  "csv_sep_rad_tomma.csv": "utf-8",
  "csv_mac_roman.csv": "macintosh",
  "csv_excel_msdos.csv": "cp850"
};

/** Listan sparar numret som det skrevs. Jämförbart blir det som E.164, som facit. */
function e164(v: string | undefined): string | undefined {
  if (!v) return v;
  const d = v.replace(/\D/g, "");
  return v.trim().startsWith("+") ? `+${d}` : d.startsWith("0") ? `+46${d.slice(1)}` : d;
}

test("korpusen: facit och filerna hör ihop", () => {
  assert.equal(facit.bolag.length, facit.antal);
  assert.deepEqual(facit.former.map((f) => f.fil).sort(), Object.keys(KODNING).sort());
  // Varje skrivsätt av organisationsnumret finns i filen: med streck, utan, med sekel, som momsnummer.
  const text = readFileSync(new URL("csv_excel_utf8_bom.csv", mapp), "utf-8");
  for (const monster of [/;\d{6}-\d{4};/, /;\d{10};/, /;16\d{6}-\d{4};/, /;SE\d{12};/, /;\d{6} \d{4};/]) assert.match(text, monster);
});

for (const { fil, beskrivning } of facit.former) {
  test(`korpusen genom listimporten: ${fil} (${beskrivning})`, async () => {
    const last = await lasImportfil(readFileSync(new URL(fil, mapp)));
    assert.equal(last.kodning, KODNING[fil], "teckenkodningen");
    const tabell = tolkaTabell(last.blad[0].rader);
    const val = gissaKolumner(tabell);
    const karta = tabell.rubriker.map((r, i) => `${r}=${val[i]}`).join(" | ");
    for (const falt of Object.keys(FALT)) assert.equal(val.filter((v) => v === falt).length, 1, `${falt} ska ha en kolumn: ${karta}`);

    const utfall = tolkaRader(tabell, val);
    assert.equal(utfall.length, facit.antal, "varje rad i filen blir en rad");
    const fel: string[] = [];
    utfall.forEach((u, i) => {
      const sant = facit.bolag[i];
      if (!u.rad) return fel.push(`rad ${i}: inget bolagsnamn`);
      if (u.dubblettAv !== undefined) fel.push(`rad ${i}: räknad som dubblett av ${u.dubblettAv}`);
      if (u.anmarkningar.length) fel.push(`rad ${i}: ${u.anmarkningar.map((a) => `${a.falt}:${a.kod}:${a.varde}`).join(", ")}`);
      for (const [falt, namn] of Object.entries(FALT) as [keyof typeof FALT, keyof Bolag][]) {
        let fick = u.rad[falt];
        if (falt === "contact_phone") fick = e164(fick);
        if (falt === "contact_email") fick = fick?.toLowerCase();
        if (fick !== sant[namn]) fel.push(`rad ${i} ${falt}: fick ${JSON.stringify(u.rad[falt])}, facit ${JSON.stringify(sant[namn])}`);
      }
      // Kolumner listan inte bär som egna fält följer med som de står (anställda, omsättning, status),
      // eller hoppas över synligt i kolumnsteget (adress, momsnummer), där användaren kan välja om.
      assert.ok(Object.keys(u.rad.extra ?? {}).length >= 3, `rad ${i}: anställda, omsättning och status följer med: ${karta}`);
    });
    assert.deepEqual(fel.slice(0, 10), [], `${fel.length} avvikelser i ${fil}`);
  });
}

test("datum: webben och API:t läser samma text som samma dag", () => {
  for (const [text, vantat] of datum.lika) {
    const fick = tolkaDatum(text);
    assert.equal(fick.varde ?? null, vantat, `${JSON.stringify(text)} gav ${JSON.stringify(fick)}`);
  }
  for (const [text, vantat] of datum.manadforst) assert.deepEqual(tolkaDatum(text, "md"), { varde: vantat }, text);
  // De kända skillnaderna står i filen med skäl, så att ingen av dem är en överraskning.
  for (const { text, webben, skal } of datum.olika) {
    assert.equal(tolkaDatum(text).varde ?? null, webben, text);
    assert.ok(skal.length > 40, text);
  }
});

test("ett tal som ett kalkylblad gjort till flyttal är numret det var", () => {
  // Förut blev decimalnollan en siffra: 701740605.0 sparades som telefonnumret 7017406050.
  assert.deepEqual(tolkaTelefon("701740605.0"), { varde: "0701740605" });
  assert.deepEqual(tolkaTelefon("701740605,0"), { varde: "0701740605" });
  assert.deepEqual(tolkaTelefon("46701740605.0"), { varde: "+46701740605" });
  assert.deepEqual(tolkaOrgnr("5699001219.0"), { varde: "569900-1219" });
  assert.deepEqual(tolkaOrgnr("5699001219,00"), { varde: "569900-1219" });
  // Ett riktigt decimaltal är inget nummer.
  assert.deepEqual(tolkaOrgnr("5699001219.5"), { fel: "orgnr" });
});

test("anknytningen hör inte till numret", () => {
  // Förut sparades siffrorna efter "ext." som en del av numret: ett annat nummer.
  assert.deepEqual(tolkaTelefon("08-465 004 01 ext. 12"), { varde: "08-465 004 01" });
  assert.deepEqual(tolkaTelefon("08-465 004 01 ankn 123"), { varde: "08-465 004 01" });
  assert.deepEqual(tolkaTelefon("070-174 06 05 anknytning 7"), { varde: "070-174 06 05" });
  // Snedstrecket efter riktnumret delar inte numret, men skiljer två nummer.
  assert.deepEqual(tolkaTelefon("08/465 004 01"), { varde: "08465 004 01" });
  assert.deepEqual(tolkaTelefon("08-465 004 01/070-174 06 05"), { varde: "08-465 004 01" });
});

test("ett tvåsiffrigt år långt fram är förra seklet", () => {
  // Förut blev 31/3/98 den 31 mars 2098, ett avtal som löper ut om sjuttio år.
  assert.deepEqual(tolkaDatum("31/3/98"), { varde: "1998-03-31" });
  assert.deepEqual(tolkaDatum("31/3/27"), { varde: "2027-03-31" });
  assert.deepEqual(tolkaDatum("31-Mar-27"), { varde: "2027-03-31" });
  // Ett år före 1990 är inget avtalsslut: raden anmärks.
  assert.deepEqual(tolkaDatum("1/2/50"), { fel: "datum" });
});

test("riktnumret inom parentes blir ett nummer utan lös parentes", () => {
  assert.deepEqual(tolkaTelefon("(08) 465 004 01"), { varde: "08 465 004 01" });
  assert.deepEqual(tolkaTelefon("(070) 174 06 05"), { varde: "070 174 06 05" });
  assert.deepEqual(tolkaTelefon("08-465 004 01 (växel)"), { varde: "08-465 004 01" });
  assert.deepEqual(tolkaTelefon("+46 (0)70-174 06 05"), { varde: "+46 70-174 06 05" });
});

test("det ett program skriver i en tom cell är tomt, inte ett värde", () => {
  for (const tomt of ["#SAKNAS!", "#N/A", "#REF!", "#VÄRDEFEL!", "#DIVISION/0!", "nan", "NaN", "undefined", "(tom)", "(blank)", "-", "N/A", "saknas"]) {
    assert.ok(TOMT.test(tomt), tomt);
    assert.deepEqual(tolkaTelefon(tomt), {}, tomt);
    assert.deepEqual(tolkaOrgnr(tomt), {}, tomt);
    assert.deepEqual(tolkaDatum(tomt), {}, tomt);
  }
  // Men ett bolag får heta något som innehåller ordet.
  for (const namn of ["Nan AB", "Null & Intet AB", "N/A Konsult AB", "Saknas Ej AB"]) assert.ok(!TOMT.test(namn), namn);
});
