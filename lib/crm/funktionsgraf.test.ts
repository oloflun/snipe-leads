/**
 * Funktionsgrafen (planen 2026-12-04, del J2 steg 6 till 8). Kör: node --test lib/crm/funktionsgraf.test.ts
 *
 * Grafen byggs här i minnet ur registren och jämförs byte för byte med den incheckade
 * filen, som scripts/crm_openapi.py --kontroll gör för det publika API:t. En ny vy, en
 * ny sektion eller en ändrad kod fäller testet tills `node scripts/funktionsgraf.mjs`
 * körts, och då fäller hjälpens test i snajp-support de artiklar som ska läsas om.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FUNKTIONSGRAF_FIL, byggFunktionsgraf, funktionsgrafText } from "./funktionsgraf.ts";
import { PAKET } from "../pricing.ts";
import { NAVDATA, SEKTIONSDATA } from "./vyregister.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

test("den incheckade filen är exakt den graf registren ger", () => {
  const fil = readFileSync(join(ROT, FUNKTIONSGRAF_FIL), "utf8");
  assert.equal(fil, funktionsgrafText(), `${FUNKTIONSGRAF_FIL} stämmer inte med registren. Kör: node scripts/funktionsgraf.mjs`);
});

test("varje vy och varje sektion i registren är en nod, och id:na är unika", () => {
  const id = new Set(byggFunktionsgraf().noder.map((n) => n.id));
  for (const p of NAVDATA) assert.ok(id.has(`vy:${p.nyckel}`), p.nyckel);
  for (const s of SEKTIONSDATA) assert.ok(id.has(`installning:${s.nyckel}`), s.nyckel);
  assert.equal(id.size, byggFunktionsgraf().noder.length);
});

test("grafen bär inga belopp, inga ändpunkter och inga källfiler", () => {
  const text = funktionsgrafText();
  for (const p of PAKET) {
    if (p.prisPerManad !== null) assert.equal(text.includes(String(p.prisPerManad)), false, `${p.id}: priset står i grafen`);
  }
  // Ett belopp är ett tal med valuta; valutakoden ensam ("till exempel SEK" i en felkod) är inget belopp.
  assert.doesNotMatch(text, /\d[\d\s]*(kr|kronor|SEK)\b|prisPerManad/);
  assert.doesNotMatch(text, /\/api\//, "en ändpunkt står i grafen");
  assert.doesNotMatch(text, /\.(tsx?|py|mjs|sql)\b/, "ett filnamn står i grafen");
  assert.doesNotMatch(text, /\b(lib|components|snajp-support)\//, "en källsökväg står i grafen");
});

test("en nod säger var den finns, vad den kräver och vem som ser den", () => {
  const nod = (id: string) => byggFunktionsgraf().noder.find((n) => n.id === id);
  assert.deepEqual(
    { meny: nod("vy:leads/utkast")?.meny, adress: nod("vy:leads/utkast")?.adress, kraver: nod("vy:leads/utkast")?.kraver, vem: nod("vy:leads/utkast")?.vem },
    { meny: { sv: "Leads › Leads › Utkast", en: "Leads › Leads › Drafts" }, adress: "/dashboard/leads/utkast", kraver: { produkt: "leads" }, vem: "alla" }
  );
  assert.deepEqual(nod("vy:kalender")?.kraver, { produktEllerTillagg: { produkt: "leads", tillagg: "crm" } });
  assert.equal(nod("vy:admin/kunder")?.vem, "plattformsadmin");
  assert.equal(nod("vy:admin")?.meny?.sv, "Plattform › Admin-översikt");
  assert.equal(nod("vy:larande")?.iMenyn, false);
  assert.equal(nod("installning:provperiod")?.vem, "testkonto");
  assert.equal(nod("installning:iris")?.meny?.sv, "Inställningar › Iris › Målgrupp och automation");
  assert.equal(nod("kategori:plattform")?.vem, "plattformsadmin");
  assert.ok(nod("vy:leads/korningar")?.koder?.includes("testlage_dagstak"));
  assert.ok(nod("kod:testlage_dagstak")?.text?.sv.includes("körningar per dygn"));
  assert.deepEqual(nod("paket:duo")?.produkter, ["leads", "support"]);
});
