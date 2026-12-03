/**
 * Chattens väntläge. Kör: node --test "lib/**\/*.test.ts"
 *
 * Före (fas 2, 2026-11-10): "Agenten arbetar" stod stilla i omkring tio
 * sekunder, och svaret hämtades med två sekunders mellanrum efter de första
 * fyra sekunderna, så ett färdigt svar väntade i snitt en sekund på att bli
 * hämtat.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { EFTERPOLL_FORSOK, EFTERPOLL_PAUS_MS, efterpollUtfall, fastext, pollpaus, POLL_FORSOK } from "./chattfas.ts";

test("varje skede har en egen text på båda språken", () => {
  const texter = ["laser", "soker", "skriver", "kontrollerar"].map((f) => fastext(f));
  assert.equal(new Set(texter.map((t) => t.sv)).size, 4);
  assert.equal(new Set(texter.map((t) => t.en)).size, 4);
  for (const t of texter) assert.ok(t.sv && t.en);
});

test("okänt eller saknat skede ger den allmänna texten", () => {
  assert.deepEqual(fastext(undefined), { sv: "Agenten arbetar", en: "The agent is working" });
  assert.deepEqual(fastext("arbetar"), fastext(undefined));
  assert.deepEqual(fastext("nagot-nytt"), fastext(undefined));
});

test("svaret hämtas tätt medan ett vanligt svar blir klart", () => {
  // Ett svar tar 8–12 sekunder i median: under den tiden en sekund mellan
  // hämtningarna. Det var 700 ms till 2026-12-01. Då nådde tre till fyra
  // besökare bakom samma adress skurspärren bara genom att vänta samtidigt.
  let tid = 0;
  for (let forsok = 0; tid < 12_000; forsok += 1) {
    assert.equal(pollpaus(forsok), 1000, `försök ${forsok}`);
    tid += pollpaus(forsok);
  }
});

test("den som står i kö får veta det, på båda språken", () => {
  assert.deepEqual(fastext("ko"), {
    sv: "Många frågar just nu. Din fråga står på tur.",
    en: "Many people are asking right now. Your question is next in line."
  });
});

test("pollningen glesnar och ger inte upp tidigare än förut", () => {
  assert.ok(pollpaus(POLL_FORSOK - 1) >= 2000);
  let total = 0;
  for (let forsok = 0; forsok < POLL_FORSOK; forsok += 1) total += pollpaus(forsok);
  // Förut: 5 × 0,8 s + 85 × 2 s = 174 s.
  assert.ok(total >= 174_000, `väntar bara ${total} ms`);
});

test("efter att chatten slutat vänta hämtas svaret var femte sekund i tio minuter", () => {
  assert.equal(EFTERPOLL_PAUS_MS, 5000);
  assert.equal(EFTERPOLL_FORSOK * EFTERPOLL_PAUS_MS, 10 * 60 * 1000);
});

test("ett sent jobb är klart, fallet eller väntar", () => {
  assert.equal(efterpollUtfall({ status: "completed", result: { reply: "Hej" } }), "klart");
  assert.equal(efterpollUtfall({ status: "failed", error: "x" }), "fallet");
  // Jobbet finns inte längre: det kommer inte tillbaka.
  assert.equal(efterpollUtfall({ httpStatus: 404, error: "Jobbet finns inte." }), "fallet");
  for (const pagar of [
    { status: "queued" },
    { status: "processing", fas: "skriver" },
    // Skurspärr, backend som startar om, eller ett svar utan läge: fråga igen.
    { httpStatus: 429, error: "många frågor" },
    { offline: true },
    {},
    // Klart utan resultat är inte ett svar att visa.
    { status: "completed" }
  ]) {
    assert.equal(efterpollUtfall(pagar), "vantar", JSON.stringify(pagar));
  }
});
