/**
 * Bolagen en körning hittar i demon och förhandsvisningen (svar/korningsbolag-data.ts,
 * steg 5.22): påhittade på riktigt, och utkast på samma nivå som de andra exempelbolagens.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { KORNINGSBOLAG } from "../../app/forhandsvisning/crm/svar/korningsbolag-data.ts";
import { BOLAG } from "../../app/forhandsvisning/crm/svar/iris-utkast.ts";

/** Luhn över tio siffror, som Bolagsverkets kontrollsiffra. */
function luhn(nummer: string): boolean {
  let summa = 0;
  [...nummer].reverse().forEach((c, i) => {
    let d = Number(c);
    if (i % 2 === 1) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    summa += d;
  });
  return summa % 10 === 0;
}

test("inget organisationsnummer klarar kontrollsiffran: inget kan vara ett riktigt bolags", () => {
  assert.equal(luhn("5560360793"), true, "kontrollen själv räknar rätt");
  for (const b of KORNINGSBOLAG) {
    assert.match(b.orgnr, /^5599\d{6}$/, b.namn);
    assert.equal(luhn(b.orgnr), false, `${b.namn}: ${b.orgnr}`);
  }
});

test("bolagen är nya: inget delar namn med förhandsvisningens andra exempelbolag", () => {
  const namn = KORNINGSBOLAG.map((b) => b.namn);
  assert.equal(new Set(namn).size, namn.length);
  const andra = new Set(BOLAG.map((b) => b[0] as string));
  for (const n of namn) assert.ok(!andra.has(n), n);
});

test("utkasten: ämnesrad utan bolagsnamn, hälsning efter kontakten, du eller ni rakt igenom", () => {
  for (const b of KORNINGSBOLAG) {
    const { amne, brodtext, signal } = b.utkast;
    const ord = amne.split(/\s+/).filter(Boolean).length;
    assert.ok(ord >= 2 && ord <= 5, `${b.namn}: "${amne}"`);
    for (const del of b.namn.replace(/ AB$/, "").split(" ")) assert.ok(!amne.toLowerCase().includes(del.toLowerCase()), amne);
    assert.ok(signal.length > 30, b.namn);
    const halsning = brodtext.split("\n")[0];
    assert.equal(halsning, b.kontakt ? `Hej ${b.kontakt.split(" ")[0]},` : "Hej,", b.namn);
    const du = /(?<!\p{L})(du|dig|din|ditt|dina)(?!\p{L})/iu.test(brodtext);
    const ni = /(?<!\p{L})(ni|er|era|ert)(?!\p{L})/iu.test(brodtext);
    assert.ok(!(du && ni), `${b.namn} blandar du och ni`);
    assert.ok(!/ {2}/.test(brodtext), `${b.namn}: dubbelt mellanslag`);
    assert.ok(brodtext.split(/\s+/).length <= 120, `${b.namn}: för långt`);
  }
});
