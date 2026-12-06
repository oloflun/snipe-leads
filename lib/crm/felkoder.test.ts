import { test } from "node:test";
import assert from "node:assert/strict";
import { INTE_TESTKUND_TEXT, TESTLAGEKODER, TESTLAGE_TEXT, detaljpar, testlagekod, testlagetext } from "./felkoder.ts";

// Testlägets koder (docs/crm/TESTLAGE.md § 2.4): ett stoppat anrop förklarar sig alltid, på båda språken.

test("koden läses ur leadsvägarnas form (kod) och CRM-API:ts (code)", () => {
  assert.equal(testlagekod({ kod: "testlage", code: "testlage", message: "Arbetsytan …", message_en: "The workspace …" }), "testlage");
  assert.equal(testlagekod({ code: "testlage_dagstak", message: "In test mode …", meddelande: "I testläge …" }), "testlage_dagstak");
  assert.equal(testlagekod({ kod: "inte_testkund" }), "inte_testkund");
});

test("andra fel och andra former ger null", () => {
  assert.equal(testlagekod("Arbetsytan är i testläge."), null);
  assert.equal(testlagekod(null), null);
  assert.equal(testlagekod([{ msg: "fel" }]), null);
  assert.equal(testlagekod({ kod: "lasroll" }), null);
  assert.equal(testlagekod({ code: "conflict" }), null);
  assert.equal(testlagetext({ code: "conflict", message: "x" }), null);
});

test("varje kod har text på svenska och engelska", () => {
  for (const kod of TESTLAGEKODER) {
    const t = testlagetext({ kod });
    assert.ok(t, kod);
    assert.ok(t.sv.length > 20 && t.en.length > 20, kod);
    assert.notEqual(t.sv, t.en, kod);
  }
  assert.deepEqual(testlagetext({ kod: "testlage" }), TESTLAGE_TEXT);
  assert.deepEqual(testlagetext({ code: "inte_testkund" }), INTE_TESTKUND_TEXT);
});

test("dagstaket läser taket som namn och talet ur per_dygn", () => {
  const t = testlagetext({ kod: "testlage_dagstak", tak: "korningar", per_dygn: 10, kvar: 0, nollstalls: "2026-12-03T23:00:00Z" });
  assert.match(t!.sv, /10 körningar per dygn/);
  assert.match(t!.en, /10 runs per day/);
  assert.match(testlagetext({ kod: "testlage_dagstak", tak: "korningar", per_dygn: 3 })!.sv, /3 körningar/);
  const a = testlagetext({ kod: "testlage_dagstak", tak: "arenden", per_dygn: 10, kvar: 0 });
  assert.equal(a!.sv, "I testläget går det att pröva 10 supportärenden per dygn, och dagens är gjorda. Taket nollställs vid midnatt.");
  assert.match(a!.en, /10 support cases per day/);
  // Det gamla svaret (`tak` som tal) läses inte som ett tal längre: kontraktets 10 körningar.
  assert.match(testlagetext({ kod: "testlage_dagstak", tak: 3 })!.sv, /10 körningar/);
});

test("meddelandegränsen per ärende", () => {
  const t = testlagetext({ code: "testlage_meddelanden", max_meddelanden: 5 });
  assert.equal(t!.sv, "I testläget kan ett supportärende ha högst 5 meddelanden. Starta ett nytt ärende, eller starta provperioden för att fortsätta utan gräns.");
  assert.match(t!.en, /at most 5 messages/);
  assert.match(testlagetext({ kod: "testlage_meddelanden" })!.sv, /högst 5 meddelanden/);
});

test("gränsen per körning och per lista", () => {
  assert.match(testlagetext({ kod: "testlage_max", grans: 5, slag: "iris", bestallt: 20 })!.sv, /högst 5 leads/);
  assert.match(testlagetext({ kod: "testlage_max", grans: 25, slag: "lista", bestallt: 100 })!.sv, /högst 25 rader/);
  assert.match(testlagetext({ kod: "testlage_max", grans: 25, slag: "lista" })!.en, /at most 25 rows/);
});

test("saknade eller trasiga tal ger kontraktets", () => {
  assert.match(testlagetext({ kod: "testlage_dagstak" })!.sv, /10 körningar/);
  assert.match(testlagetext({ kod: "testlage_max", grans: "fem" })!.sv, /högst 5 leads/);
  assert.match(testlagetext({ kod: "testlage_max", slag: "lista", grans: -1 })!.sv, /högst 25 rader/);
});

test("felets text på båda språken läses ur detail, med message_en före message", () => {
  // Leadsvägarnas form: message är svensk, message_en engelsk.
  assert.deepEqual(detaljpar({ kod: "krav", message: "Ni har inte valt.", meddelande: "Ni har inte valt.", message_en: "You have not chosen." }), {
    sv: "Ni har inte valt.",
    en: "You have not chosen."
  });
  // Proxyns och CRM-API:ts form: message är engelsk och message_en saknas.
  assert.deepEqual(detaljpar({ code: "impersonation_no_send", message: "No email is sent.", meddelande: "Inget mejl skickas." }), { sv: "Inget mejl skickas.", en: "No email is sent." });
  // Utan båda språken finns inget par: anroparen faller tillbaka på sin vanliga tolkning.
  for (const d of [null, "text", [], {}, { message: "bara en" }, { meddelande: "bara sv" }, { meddelande: 1, message: 2 }]) assert.equal(detaljpar(d), null);
});
