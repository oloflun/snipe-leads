/**
 * Körningslistans typ och kända fel (granskningen av P6, S4 och S5).
 * Kör: node --test lib/crm/iris/korning.test.ts
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { LAGE, felText, korningsTyp, lage, utfallText, type KorningsRad } from "./korning.ts";

const text = (l: { sv: string; en: string }) => l.en;
const rad = (korning: Record<string, unknown> | null): KorningsRad =>
  ({ job_id: "j", scope: "batch", status: "processing", korning } as unknown as KorningsRad);

test("en körning för en produkt bär produktens namn, också i Pågår", () => {
  const golv = korningsTyp(rad({ scope: "research_and_draft", struktur: null, produkt_id: "p1", produkt_namn: "Golvläggning" }));
  assert.deepEqual(golv, { sv: "Research och utkast, Golvläggning", en: "Research and drafts, Golvläggning" });
  const utan = korningsTyp(rad({ scope: "research_and_draft", struktur: null, produkt_id: null }));
  assert.deepEqual(utan, { sv: "Research och utkast", en: "Research and drafts" });
  // En körning från före rättningen bär bara id:t: den skiljer sig ändå från en utan produkt.
  const aldre = korningsTyp(rad({ scope: "research_and_draft", struktur: null, produkt_id: "p1" }));
  assert.notDeepEqual(aldre, utan);
  assert.equal(korningsTyp(rad({ scope: "research_and_draft", struktur: "b", produkt_id: null })).sv, "Research och utkast, B");
  assert.equal(korningsTyp(rad({ scope: "research", produkt_id: "p1", produkt_namn: "Tak" })).en, "Research, Tak");
});

test("ett känt körningsfel visas på läsarens språk, ett okänt som backenden skrev det", () => {
  const hang = "Körningen avbröts innan den blev klar — troligen av en omstart hos oss — och har markerats som misslyckad. Kör om den.";
  assert.ok(!/[åäö]/i.test(felText(hang, text)));
  assert.ok(!/[åäö]/i.test(utfallText({ ...rad(null), status: "failed", error: hang } as KorningsRad, text)));
  assert.equal(felText("Budgeten är slut.", text), "Budgeten är slut.");
});

test("en körning som kunden avbröt heter Avbruten, inte Klar (Sebbe 2026-12-15)", () => {
  const klar = (k: Record<string, unknown>) => ({ ...rad({ mal: 20, levererade: 2, klar: true, ...k }), status: "completed" }) as KorningsRad;
  assert.equal(lage(klar({ slut_orsak: "avbruten" })), "avbruten");
  assert.deepEqual(LAGE.avbruten.namn, { sv: "Avbruten", en: "Cancelled" });
  assert.equal(LAGE.avbruten.badge, "neutral");
  // Utan avbrottet är 2 av 20 en körning under målet, och 20 av 20 är klar.
  assert.equal(lage(klar({ slut_orsak: "slut" })), "under");
  assert.equal(lage(klar({ levererade: 20, slut_orsak: "klar" })), "klar");
});
