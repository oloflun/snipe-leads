import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { sandskal, sandtid, utkastSkal } from "./utkast.ts";

// Måndag 2026-11-16 09:00 svensk tid.
const NU = new Date("2026-11-16T08:00:00Z");

test("sändtiden: klockslag i dag, veckodag inom en vecka, datum längre fram", () => {
  assert.equal(sandtid("2026-11-16T09:14:00Z", "sv", NU), "10:14");
  assert.match(sandtid("2026-11-17T07:00:00Z", "sv", NU), /^tis 08:00$/);
  const langt = sandtid("2026-12-18T07:00:00Z", "sv", NU);
  assert.match(langt, /^18 dec/);
  assert.doesNotMatch(langt, /08:00/);
  assert.match(sandtid("2026-12-18T07:00:00Z", "en", NU), /^18 Dec/);
});

// Granskningen av P1 2026-12-05 (rättning 14): sändspärrarnas skäl fanns bara på svenska, så en
// kund med engelskt gränssnitt fick texten om policylänken på svenska. Backenden lämnar nu
// `skal_en` och `utkast_skal_en`; ett äldre stopp utan engelska visas som det står.
test("skälet visas på gränssnittets språk, och svenskan står kvar där engelskan saknas", () => {
  const stopp = { utfall: "blocked", skal: "Fyll i länken under Inställningar › Företaget.", skal_en: "Fill in the link under Settings › Company." };
  assert.equal(sandskal(stopp, "sv"), "Fyll i länken under Inställningar › Företaget.");
  assert.equal(sandskal(stopp, "en"), "Fill in the link under Settings › Company.");
  assert.equal(sandskal({ skal: "Avregistrerad.", skal_en: null }, "en"), "Avregistrerad.");
  // Utan `skal` läses skälet ur beskedet, som förut.
  assert.equal(sandskal({ besked: "Stoppat av en sändspärr: Avregistrerad." }, "sv"), "Avregistrerad.");
  assert.equal(sandskal({}, "en"), "");

  const rad = { utkast_skal: "Dagens tak är nått.", utkast_skal_en: "Today's limit is reached." };
  assert.equal(utkastSkal(rad, "sv"), "Dagens tak är nått.");
  assert.equal(utkastSkal(rad, "en"), "Today's limit is reached.");
  assert.equal(utkastSkal({ utkast_skal: "Faktagrinden stoppade utkastet." }, "en"), "Faktagrinden stoppade utkastet.");
  assert.equal(utkastSkal({ utkast_skal: null, utkast_skal_en: "x" }, "en"), null);
});

test("ingen yta visar spärrens svenska skäl rakt av, och den gamla listan lägger inget efter det", () => {
  const las = (fil: string) => readFileSync(new URL(`../../components/${fil}`, import.meta.url), "utf8");
  // Den gamla vyn lade "Fyll i … i kundregistret (Kunder & Data)" efter spärrens text, som nu
  // själv säger var fältet finns (Inställningar › Företaget).
  const tabell = las("leads/LeadsTabell.tsx");
  assert.doesNotMatch(tabell, /fyllKundregistret/);
  assert.doesNotMatch(tabell, /kundregistret \(Kunder & Data\)/);
  for (const fil of ["leads/LeadsTabell.tsx", "crm/app/iris/LeadsVy.tsx", "crm/app/iris/LeadUtkast.tsx", "crm/app/iris/ListaVy.tsx"]) {
    const kod = las(fil);
    assert.match(kod, /utkastSkal\(/, fil);
    assert.doesNotMatch(kod, /[>{]\s*(p|svar|rad\.utkast_status)\.utkast_skal\s*[}<]/, fil);
  }
  for (const fil of ["KorningVy.tsx", "LeadUtkast.tsx", "UppfoljningarVy.tsx", "UtkastVy.tsx"]) {
    assert.doesNotMatch(las(`crm/app/iris/${fil}`), /skalUr\(s\)/, fil);
  }
});

// Granskningen av P2 2026-12-05, fynd 11: ett godkänt utkast som dagstaket eller mejlvalet
// håller kvar i kön bar skälet i svaret, men ingen yta visade det för status godkant.
test("ett godkänt utkast som hålls visar skälet i leadets panel och i tabellen", () => {
  for (const fil of ["../../components/crm/app/iris/LeadUtkast.tsx", "../../components/leads/LeadsTabell.tsx"]) {
    const kalla = readFileSync(new URL(fil, import.meta.url), "utf8");
    const villkor = kalla.split("\n").filter((r) => /utkast_status === "stoppat"|status === "stoppat"/.test(r) && /utkast_skal/.test(r));
    assert.ok(villkor.length > 0, fil);
    for (const rad of villkor) assert.match(rad, /"godkant"/, `${fil}: ${rad.trim()}`);
  }
});
