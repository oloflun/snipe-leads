/**
 * Förhandsvisningens utkast skiljer sig per bolag (Anton 2026-11-30, handoffen § 2.5).
 *
 * Förr fick alla bolag samma mall där bara namn, ort och förnamn byttes. Testet
 * håller det som gör utkasten olika på riktigt, och nivån i
 * docs/UTKASTKEDJAN-REFERENS-2026-10-16.md: ämnesraden utan bolagsnamn och
 * produkt, hälsningen efter kontakten, du eller ni rakt igenom.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { BOLAG, UTKAST, exempelutkast } from "../../../app/forhandsvisning/crm/svar/iris-utkast.ts";

const SVAR = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "app", "forhandsvisning", "crm", "svar");
const ord = (text: string) => text.split(/\s+/).filter(Boolean);
/** Brödtextens stycken efter hälsningsraden. */
const stycken = (text: string) => text.split(/\n{2,}/).slice(1);

test("varje bolag har ett eget utkast, och inget utkast saknar bolag", () => {
  const namn = BOLAG.map((b) => b[0]);
  assert.equal(new Set(namn).size, namn.length);
  assert.deepEqual(Object.keys(UTKAST).sort(), [...namn].sort());
  for (const n of namn) {
    const u = exempelutkast(n);
    assert.ok(u.signal.length > 30 && u.amne && u.brodtext, n);
  }
});

test("ingen ingång, signal eller ämnesrad delas av två bolag", () => {
  for (const [vad, varden] of [
    ["signal", BOLAG.map((b) => exempelutkast(b[0]).signal)],
    ["ämnesrad", BOLAG.map((b) => exempelutkast(b[0]).amne)],
    ["ingång", BOLAG.map((b) => stycken(exempelutkast(b[0]).brodtext)[0])]
  ] as const) {
    assert.equal(new Set(varden).size, varden.length, vad);
  }
  // Inte heller samma mening med bara namn eller ort utbytt: de första fyra orden skiljer sig.
  const borjan = BOLAG.map((b) => ord(stycken(exempelutkast(b[0]).brodtext)[0]).slice(0, 4).join(" "));
  assert.equal(new Set(borjan).size, borjan.length);
});

test("utkasten har olika längd och olika form", () => {
  const langder = BOLAG.map((b) => ord(exempelutkast(b[0]).brodtext).length);
  assert.ok(Math.min(...langder) < 45, `kortaste ${Math.min(...langder)}`);
  assert.ok(Math.max(...langder) > 80, `längsta ${Math.max(...langder)}`);
  assert.ok(new Set(langder).size >= 15, "längderna klumpar sig");
  const slutarMedFraga = BOLAG.filter((b) => exempelutkast(b[0]).brodtext.trimEnd().endsWith("?")).length;
  assert.ok(slutarMedFraga >= 8 && BOLAG.length - slutarMedFraga >= 8, `${slutarMedFraga} av ${BOLAG.length} slutar med en fråga`);
});

test("ämnesraden är två till fem ord, utan bolagets namn och utan produkten", () => {
  for (const [namn] of BOLAG) {
    const { amne } = exempelutkast(namn);
    const antal = ord(amne).length;
    assert.ok(antal >= 2 && antal <= 5, `${namn}: "${amne}"`);
    for (const del of namn.replace(/ AB$/, "").split(" ")) {
      assert.ok(!amne.toLowerCase().includes(del.toLowerCase()), `${namn}: "${amne}" bär bolagsnamnet`);
    }
    assert.ok(!/växel|telefoni|abonnemang/i.test(amne), `${namn}: "${amne}" bär produkten`);
  }
});

test("hälsningen följer kontakten, och texten håller du eller ni rakt igenom", () => {
  for (const [namn, , kontakt] of BOLAG) {
    const { brodtext } = exempelutkast(namn);
    const fornamn = kontakt?.split(" ")[0];
    assert.ok(brodtext.startsWith(fornamn ? `Hej ${fornamn},\n\n` : "Hej,\n\n"), namn);
    const resten = brodtext.slice(brodtext.indexOf("\n"));
    if (fornamn) assert.ok(!/\b(ni|er|era|ert)\b/i.test(resten), `${namn}: ni-form till en namngiven`);
    else assert.ok(!/\b(du|dig|din|ditt|dina)\b/i.test(resten), `${namn}: du-form utan namn`);
  }
});

test("utkasten bär varken utropstecken, tankstreck eller tre månaders provperiod", () => {
  for (const [namn] of BOLAG) {
    const { amne, brodtext, signal } = exempelutkast(namn);
    const allt = `${amne}\n${brodtext}\n${signal}`;
    assert.ok(!/[!—–]/.test(allt), namn);
    assert.ok(!/\b(3|tre)\s+månader/i.test(allt), namn);
    assert.ok(!/Jag såg att ni/i.test(brodtext), `${namn}: slentrianöppning`);
  }
});

test("förhandsvisningens vyer har ingen kvar av de gamla mallarna", () => {
  for (const fil of ["iris.ts", "utkast.ts", "konversationer.ts", "uppfoljningar.ts", "samtal.ts"]) {
    const text = readFileSync(join(SVAR, fil), "utf8");
    assert.ok(!/Telefonin hos \$\{|Växeln hos \$\{|Jag såg att ni på \$\{|Jag läste om \$\{/.test(text), fil);
  }
});
