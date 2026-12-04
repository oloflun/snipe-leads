/**
 * Lärande i CRM:et (steg 5.11, OV-080 till OV-091). Kör: node --test lib/crm/larande.test.ts
 *
 * Beteendet är dagens components/leads/AgentLarande.tsx, och svarens form
 * backendens (snajp-support/app/api/leads.py: list_forslag, godkann_forslag,
 * avfard_forslag, list_agent_feedback; migration 051).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  agentNamn,
  andring,
  antalFragor,
  beslutsutfall,
  delar,
  domNamn,
  filtrera,
  historik,
  kanAvgoras,
  kvarAttFyllaI,
  oftastForst,
  beslutstext,
  efterFel,
  forslagslage,
  laddfel,
  redanAvgjort,
  slagNamn,
  statusNamn,
  type Forslag
} from "./larande.ts";

const kb = (id: string, over: Partial<Forslag> = {}): Forslag => ({
  id,
  agent_type: "support",
  kind: "kb_article",
  title: `Rubrik ${id}`,
  content: { title: `Artikel ${id}`, content: `Text ${id}`, category: "leverans" },
  status: "ny",
  created_at: "2026-11-20T10:00:00Z",
  ...over
});

const insikt = (id: string, over: Partial<Forslag> = {}): Forslag => ({
  id,
  agent_type: "leads",
  kind: "marknadsinsikt",
  title: `Insikt ${id}`,
  content: { gap: "Luckan", icp_adjustment: "Justeringen", evidence: ["Belägg ett", "Belägg två"] },
  status: "ny",
  created_at: "2026-11-21T10:00:00Z",
  ...over
});

test("en kunskapsartikel visar artikelns rubrik, text och fack", () => {
  const d = delar(kb("a"));
  assert.equal(d.kand, true);
  assert.equal(d.rubrik, "Artikel a");
  assert.equal(d.brodtext, "Text a");
  assert.deepEqual(d.belagg, []);
  assert.equal(d.kategori, "leverans");
});

test("en marknadsinsikt visar luckan och justeringen, och beläggen för sig", () => {
  const d = delar(insikt("b"));
  assert.equal(d.rubrik, "Insikt b");
  assert.equal(d.brodtext, "Luckan\n\nJusteringen");
  assert.deepEqual(d.belagg, ["Belägg ett", "Belägg två"]);
  assert.equal(d.kategori, null);
});

test("innehållet tål att komma som JSON-sträng, och en trasig sträng ger inget", () => {
  const d = delar(kb("c", { content: JSON.stringify({ title: "Ur sträng", content: "Brödtext" }) }));
  assert.equal(d.rubrik, "Ur sträng");
  assert.equal(d.brodtext, "Brödtext");
  const trasig = delar(kb("d", { content: "{inte json" }));
  assert.equal(trasig.rubrik, "Rubrik d");
  assert.equal(trasig.brodtext, "");
});

test("webbplatsbedömningen och okända fält ritas aldrig, inte heller ur en känd sort", () => {
  const f = insikt("e", {
    content: {
      gap: "Luckan",
      evidence: ["Belägg", 7, { webbniva: "akut" }],
      webbrevision: { betyg: 2, brister: ["mobil"] },
      webbniva: "akut",
      betyg: 2,
      lan: "Västra Götaland",
      platshallare: "parkerad"
    } as unknown as Forslag["content"]
  });
  const d = delar(f);
  const allt = JSON.stringify(d);
  for (const ord of ["webbrevision", "webbniva", "akut", "betyg", "brister", "mobil", "Västra Götaland", "parkerad"]) assert.ok(!allt.includes(ord), ord);
  assert.deepEqual(d.belagg, ["Belägg"]);
});

test("en sort vyn inte känner igen visar bara rubriken, inga råa fält", () => {
  const d = delar({ ...kb("f"), kind: "okand_sort", content: { hemligt: "visas inte", content: "inte heller" } as unknown as Forslag["content"] });
  assert.equal(d.kand, false);
  assert.equal(d.rubrik, "Rubrik f");
  assert.equal(d.brodtext, "");
  assert.deepEqual(d.belagg, []);
});

test("förhandsgranskningen: en artikel läggs till i kunskapsbasen, en insikt ändrar ingenting", () => {
  assert.deepEqual(andring(kb("g")), { typ: "lagg_till", rubrik: "Artikel g", text: "Text g", kategori: "leverans" });
  // Backenden faller tillbaka på förslagets rubrik och facket Övrigt (godkann_forslag).
  assert.deepEqual(andring(kb("h", { content: { content: "Bara text" } })), { typ: "lagg_till", rubrik: "Rubrik h", text: "Bara text", kategori: "ovrigt" });
  assert.equal(andring(insikt("i")), null);
  assert.equal(andring({ ...kb("j"), kind: "okand_sort" }), null);
});

test("det kunderna frågar oftast står överst, och lika tal behåller ordningen", () => {
  const antal = (n: unknown) => ({ content: { title: "T", content: "X", antal: n } as Forslag["content"] });
  const rader = [kb("a"), kb("b", antal(3)), insikt("c"), kb("d", antal(9)), kb("e", { content: JSON.stringify({ antal: 3 }) })];
  assert.deepEqual(oftastForst(rader).map((f) => f.id), ["d", "b", "e", "a", "c"]);
  assert.equal(antalFragor(kb("f", antal("7"))), 1);
  assert.equal(antalFragor(kb("g", antal(-2))), 1);
});

test("en text med [fyll i kvar är inte klar", () => {
  assert.equal(kvarAttFyllaI("Vi svarar inom [Fyll i: dagar]."), true);
  assert.equal(kvarAttFyllaI("Vi svarar inom två dagar."), false);
});

test("bara ett förslag som väntar kan avgöras", () => {
  assert.equal(kanAvgoras(kb("k")), true);
  assert.equal(kanAvgoras(kb("l", { status: "godkand" })), false);
  assert.equal(kanAvgoras(kb("m", { status: "avfard" })), false);
});

test("historiken är de godkända och de avfärdade, nyast först och utan dubbletter", () => {
  const h = historik(
    [kb("n", { status: "godkand", created_at: "2026-11-01T00:00:00Z" }), kb("o", { status: "godkand", created_at: "2026-11-05T00:00:00Z" })],
    [insikt("p", { status: "avfard", created_at: "2026-11-03T00:00:00Z" }), kb("o", { status: "godkand", created_at: "2026-11-05T00:00:00Z" })]
  );
  assert.deepEqual(
    h.map((f) => f.id),
    ["o", "p", "n"]
  );
});

test("agentfiltret skiljer supportagenten från Iris", () => {
  const rader = [kb("q"), insikt("r"), kb("s")];
  assert.deepEqual(filtrera(rader, "alla").map((f) => f.id), ["q", "r", "s"]);
  assert.deepEqual(filtrera(rader, "support").map((f) => f.id), ["q", "s"]);
  assert.deepEqual(filtrera(rader, "leads").map((f) => f.id), ["r"]);
});

test("namnen finns på båda språken, och agenttypen visas aldrig rått", () => {
  assert.deepEqual(agentNamn("support"), { sv: "Supportagenten", en: "Support agent" });
  assert.deepEqual(agentNamn("leads"), { sv: "Iris", en: "Iris" });
  assert.deepEqual(agentNamn("okand"), { sv: "En agent", en: "An agent" });
  assert.deepEqual(slagNamn("kb_article"), { sv: "Kunskapsartikel", en: "Knowledge article" });
  assert.deepEqual(slagNamn("marknadsinsikt"), { sv: "Marknadsinsikt", en: "Market insight" });
  assert.deepEqual(slagNamn("okand"), { sv: "Förslag", en: "Suggestion" });
  assert.deepEqual(statusNamn("godkand"), { sv: "Godkänt", en: "Approved" });
  assert.deepEqual(statusNamn("avfard"), { sv: "Avfärdat", en: "Dismissed" });
  assert.deepEqual(domNamn("good"), { sv: "Bra", en: "Good" });
  assert.deepEqual(domNamn("bad"), { sv: "Fel", en: "Wrong" });
  assert.deepEqual(domNamn("needs_review"), { sv: "Granska", en: "Review" });
});

test("utfallet säger vad som hände, med artikelns rubrik", () => {
  assert.deepEqual(beslutsutfall(kb("t"), "godkann"), {
    sv: "Artikeln ”Artikel t” finns nu i kunskapsbasen.",
    en: "The article “Artikel t” is now in the knowledge base."
  });
  assert.deepEqual(beslutsutfall(insikt("u"), "godkann"), {
    sv: "Insikten är godkänd. Målgruppen ändrar ni själva under Inställningar, Iris.",
    en: "The insight is approved. You change the target group yourselves under Settings, Iris."
  });
  assert.deepEqual(beslutsutfall(kb("v"), "avfard"), { sv: "Förslaget är avfärdat.", en: "The suggestion is dismissed." });
});

test("laddningsfelet säger 5xx som att tjänsten inte svarar, annars statusen (OV-089)", () => {
  assert.deepEqual(laddfel(502), { sv: "Tjänsten svarar inte. Försök igen om en minut.", en: "The service is not responding. Try again in a minute." });
  assert.deepEqual(laddfel(404), { sv: "Kunde inte hämta förslagen (status 404).", en: "Could not fetch the suggestions (status 404)." });
});

test("förslagets läge i de lästa listorna: väntar, avgjort eller okänt", () => {
  const vantar = [kb("a")];
  const avgjorda = [kb("b", { status: "godkand" }), insikt("c", { status: "avfard" })];
  assert.equal(forslagslage("a", vantar, avgjorda), "ny");
  assert.equal(forslagslage("b", vantar, avgjorda), "godkand");
  assert.equal(forslagslage("c", vantar, avgjorda), "avfard");
  assert.equal(forslagslage("x", vantar, avgjorda), "okand");
});

test("historiken lovar inte att artikeln skapades: backenden sätter statusen före artikeln", () => {
  const t = beslutstext(kb("b", { status: "godkand" }));
  assert.doesNotMatch(t.sv, /skapades/);
  assert.match(t.sv, /ska artikeln ha lagts i kunskapsbasen/);
  assert.match(t.en, /should have been added/);
  assert.match(beslutstext(insikt("c", { status: "godkand" })).sv, /Inställningar, Iris/);
  assert.match(beslutstext(kb("d", { status: "avfard" })).sv, /^Avfärdat/);
});

test("ett redan avgjort förslag sägs, med beslutet", () => {
  assert.match(redanAvgjort("godkand").sv, /redan godkänt/);
  assert.match(redanAvgjort("avfard").en, /already dismissed/);
});

test("efter ett fel: står förslaget som godkänt registrerades godkännandet, men artikeln kan saknas", () => {
  const u = efterFel(kb("a"), "godkann", "godkand");
  assert.equal(u?.ton, "varning");
  assert.match(u?.text.sv ?? "", /registrerades.*artikeln kan saknas.*kunskapsbasen/);
  assert.equal(efterFel(insikt("b"), "godkann", "godkand")?.ton, "ok");
  assert.equal(efterFel(kb("a"), "avfard", "avfard")?.ton, "ok");
  assert.equal(efterFel(kb("a"), "godkann", "ny"), null, "står det kvar som nytt registrerades inget");
  assert.equal(efterFel(kb("a"), "godkann", "okand"), null);
});
