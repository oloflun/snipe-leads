/**
 * Loggen i Snajp CRM (steg 5.16). Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att admin läser loggen rätt: filtret skickar bara kända värden,
 * fönstret räknas bakåt från den senaste raden, händelserna grupperas på källa och
 * meddelande, kvittona delas i underlag och frågor, och stegspåret säger var
 * körningen stannade.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import type { EventRow, RunRow, StepLogEntry } from "../data/admin.ts";
import {
  agenttypUrAdress,
  anvandartexter,
  arBokforingschatt,
  arLoggvy,
  dagarBakat,
  dyrastKunder,
  grupperaHandelser,
  handelsefraga,
  handelserPerDag,
  korningarPerDag,
  korningsfraga,
  latenshinkar,
  nivaUrAdress,
  normaliseraSteg,
  percentil,
  perKund,
  rakna,
  sammanfattaHandelser,
  sammanfattaKorningar,
  sekunder,
  stegspar,
  tyngsta,
  utcTid
} from "./adminlogg.ts";

const run = (id: string, typ: string, tid: string, extra: Partial<RunRow> = {}): RunRow => ({
  id,
  agent_type: typ,
  pack_version: "v1",
  tokens_in: 100,
  tokens_out: 50,
  latency_ms: 2000,
  created_at: tid,
  tenant_slug: "exempelbolaget",
  tenant_name: "Exempelbolaget AB",
  ...extra
});
const ev = (id: string, level: EventRow["level"], source: string, message: string, tid: string, slug: string | null = null): EventRow => ({
  id,
  level,
  source,
  message,
  detail: {},
  run_id: null,
  created_at: tid,
  tenant_slug: slug
});
const steg = (skill: string, extra: Partial<StepLogEntry> = {}): StepLogEntry => ({
  skill,
  attempts: 1,
  escalated: false,
  escalation_reason: null,
  latency_ms: 10,
  tokens_in: 1,
  tokens_out: 1,
  reasoning_tokens: 0,
  thinking_mode: "av",
  overlay: null,
  sources_used: [],
  context_refs: [],
  ...extra
});

test("vyerna och filtren tar bara kända värden", () => {
  assert.equal(arLoggvy("kostnad"), true);
  assert.equal(arLoggvy("annat"), false);
  assert.equal(nivaUrAdress("error"), "error");
  assert.equal(nivaUrAdress("drop table"), "");
  assert.equal(agenttypUrAdress("support", ["", "support"]), "support");
  assert.equal(agenttypUrAdress("hittepa", ["", "support"]), "");
});

test("frågorna har taket och sammandraget", () => {
  assert.equal(korningsfraga(null, ""), "?limit=200&sammandrag=true");
  assert.equal(korningsfraga("t1", "support"), "?tenant_id=t1&agent_type=support&limit=200&sammandrag=true");
  assert.equal(handelsefraga(""), "?limit=300");
  assert.equal(handelsefraga("info"), "?level=info&limit=300");
});

test("tiden är den råa UTC-strängen", () => {
  assert.equal(utcTid("2026-11-30T23:15:42.123Z"), "2026-11-30 23:15");
});

test("sammanfattningen: antal, tokens, median och tidsspann", () => {
  const s = sammanfattaKorningar([run("a", "support", "2026-11-02T10:00:00Z", { latency_ms: 1000 }), run("b", "support", "2026-11-01T10:00:00Z", { latency_ms: 3000 }), run("c", "support", "2026-11-03T10:00:00Z", { latency_ms: null })]);
  assert.equal(s.antal, 3);
  assert.equal(s.tokensIn, 300);
  assert.equal(s.tokensUt, 150);
  assert.equal(s.median, 1000);
  assert.equal(s.medLatens, 2);
  assert.equal(s.forsta, "2026-11-01T10:00:00Z");
  assert.equal(s.sista, "2026-11-03T10:00:00Z");
  assert.equal(percentil([], 0.5), null);
});

test("dagarna räknas bakåt från den senaste raden, inte från klockan", () => {
  const d = dagarBakat("2026-11-03T22:00:00Z", 3);
  assert.deepEqual(d, ["2026-11-01", "2026-11-02", "2026-11-03"]);
  assert.deepEqual(dagarBakat(null), []);
  const per = korningarPerDag([run("a", "support", "2026-11-03T01:00:00Z"), run("b", "leads_research", "2026-11-03T02:00:00Z"), run("c", "demo", "2026-10-01T02:00:00Z")], d);
  assert.deepEqual(per[2], { dag: "2026-11-03", alla: 2, kundtjanst: 1, iris: 1 });
});

test("räkningen slår ihop resten under övriga", () => {
  const r = rakna(["a", "a", "b", "c", "d"], (x) => x, 2);
  assert.deepEqual(r, [{ nyckel: "a", antal: 2 }, { nyckel: "b", antal: 1 }, { nyckel: "ovriga", antal: 2 }]);
});

test("svarstiderna hamnar i rätt hink och de tyngsta först", () => {
  const h = latenshinkar([run("a", "s", "t", { latency_ms: 500 }), run("b", "s", "t", { latency_ms: 1000 }), run("c", "s", "t", { latency_ms: 70_000 }), run("d", "s", "t", { latency_ms: null })]);
  assert.deepEqual(h.map((x) => x.antal), [1, 1, 0, 0, 1]);
  assert.deepEqual(tyngsta([run("a", "s", "t", { tokens_in: 1 }), run("b", "s", "t", { tokens_in: 900 })], 1).map((r) => r.id), ["b"]);
  assert.equal(sekunder(450, "sv"), "450 ms");
  assert.equal(sekunder(1500, "sv"), "1,5 s");
  assert.equal(sekunder(null, "en"), "–");
});

test("händelserna grupperas på källa och meddelande med första och senaste", () => {
  const events = [
    ev("1", "error", "leads.research", "429", "2026-11-03T10:00:00Z"),
    ev("2", "error", "leads.research", "429", "2026-11-01T10:00:00Z"),
    ev("3", "info", "admin.impersonation", "Besök", "2026-11-02T10:00:00Z", "exempelbolaget")
  ];
  const g = grupperaHandelser(events);
  assert.equal(g.length, 2);
  assert.equal(g[0].antal, 2);
  assert.equal(g[0].forsta.id, "2");
  assert.equal(g[0].senaste.id, "1");
  const s = sammanfattaHandelser(events);
  assert.deepEqual([s.fel, s.varningar, s.info, s.unika], [2, 0, 1, 2]);
  assert.equal(s.vanligast?.antal, 2);
  const per = handelserPerDag(events, dagarBakat(s.sista, 3));
  assert.deepEqual(per.map((d) => d.fel + d.info), [1, 1, 1]);
});

test("kvittona delas i underlag och frågor, dyrast först", () => {
  const runs = [
    run("a", "bookkeeping", "2026-11-01T00:00:00Z", { bokforingschatt: true, tenant_name: "A AB" }),
    run("b", "bookkeeping", "2026-11-02T00:00:00Z", { bokforingschatt: false, tenant_name: "A AB" }),
    run("c", "bookkeeping", "2026-11-02T00:00:00Z", { tenant_name: "B AB", tokens_in: 10_000, step_log: '[{"step":"bokforing-chatt"}]' })
  ];
  assert.equal(arBokforingschatt(runs[2]), true);
  const kostnad = (i: number, u: number) => i + u;
  const rader = perKund(runs, kostnad, arBokforingschatt);
  assert.equal(rader[0].kund, "B AB");
  assert.deepEqual([rader[1].a, rader[1].b], [1, 1]);
  assert.equal(rader[1].senast, "2026-11-02T00:00:00Z");
  const dyrast = dyrastKunder([{ id: "kvitton", runs }, { id: "iris", runs: [run("d", "leads", "t", { tenant_name: "A AB" })] }], kostnad, 1);
  assert.equal(dyrast.length, 1);
  assert.equal(dyrast[0].kund, "B AB");
});

test("spåret tolkas defensivt", () => {
  assert.deepEqual(normaliseraSteg("inte json"), []);
  assert.deepEqual(normaliseraSteg({ skill: "x" }), []);
  assert.equal(normaliseraSteg(JSON.stringify([steg("a")])).length, 1);
});

test("stegspåret säger var körningen stannade", () => {
  const tom = stegspar([]);
  assert.deepEqual(tom.stopp, { typ: "tom" });

  const igenom = stegspar([steg("a"), { step: "anrop:hamta" } as unknown as StepLogEntry, steg("b", { attempts: 3 })]);
  assert.deepEqual(igenom.stopp, { typ: "igenom", steg: 2 });
  assert.equal(igenom.stannade, null);
  assert.equal(igenom.forsok, 2);
  assert.equal(igenom.poster[1].typ, "anrop");
  assert.equal(igenom.poster[2].typ === "steg" && igenom.poster[2].nummer, 2);

  const eskalerade = stegspar([steg("a"), steg("b", { escalated: true, escalation_reason: "Osäker" }), steg("c", { escalated: true })]);
  assert.deepEqual(eskalerade.stopp, { typ: "eskalerade", nummer: 2, skill: "b", skal: "Osäker" });
  assert.equal(eskalerade.stannade, 1);
  assert.equal(eskalerade.eskalerade, 2);

  const grind = stegspar([steg("a"), { step: "grind:sparr", utslag: "stopp", skal: "Spärrad" } as unknown as StepLogEntry]);
  assert.deepEqual(grind.stopp, { typ: "grind", namn: "grind:sparr", skal: "Spärrad" });
  assert.equal(grind.stannade, 1);
  assert.deepEqual(grind.poster[1].typ === "grind" ? grind.poster[1].data : null, { utslag: "stopp", skal: "Spärrad" });
});

const post = (x: Record<string, unknown>) => x as unknown as StepLogEntry;

test("supporten: faktagrinden står alltid sist och fäller bara när ok är falskt", () => {
  // support_agent.py: steglogg.append({"step": "grind:faktagrind", niva, ok, reparerad, detalj})
  const ok = stegspar([steg("svara"), post({ step: "grind:faktagrind", niva: "strikt", ok: true, reparerad: false, detalj: {} })]);
  assert.deepEqual(ok.stopp, { typ: "igenom", steg: 1 });
  assert.equal(ok.stannade, null);
  assert.equal(ok.poster[1].typ === "grind" && ok.poster[1].utfall, "slappt");
  const fall = stegspar([steg("svara"), post({ step: "grind:faktagrind", niva: "strikt", ok: false, reparerad: true, detalj: {} })]);
  assert.deepEqual(fall.stopp, { typ: "grind", namn: "grind:faktagrind", skal: null });
});

test("researchen: den första grinden som fäller är stoppet, fast underlagsposten står sist", () => {
  // leads_research_v2.py: kallmaterial, bedomning, kontakt, sedan underlag:utkast.
  const falld = stegspar([
    steg("research-bolag"),
    post({ step: "grind:kallmaterial", tecken: 0, utslag: "falld", kallor: [] }),
    post({ step: "grind:bedomning", qualified: false, niva: null, score_total: 0, disqualifiers: ["inget underlag"], rader: [] }),
    post({ step: "grind:kontakt", kontaktniva: null, saknas: true, skal: "Ingen adress" }),
    post({ step: "underlag:utkast", company_summary: null, qualified: false })
  ]);
  assert.deepEqual(falld.stopp, { typ: "grind", namn: "grind:kallmaterial", skal: null });
  assert.equal(falld.stannade, 1);
  assert.equal(falld.poster[4].typ, "anrop");

  const kontakt = stegspar([
    steg("research-bolag"),
    post({ step: "grind:kallmaterial", tecken: 4200, utslag: "slappt", kallor: [] }),
    post({ step: "grind:bedomning", qualified: true }),
    post({ step: "grind:kontakt", kontaktniva: null, saknas: true, skal: "Ingen adress på sajten" }),
    post({ step: "underlag:utkast", qualified: true })
  ]);
  assert.deepEqual(kontakt.stopp, { typ: "grind", namn: "grind:kontakt", skal: "Ingen adress på sajten" });

  const igenom = stegspar([
    steg("research-bolag"),
    post({ step: "grind:kallmaterial", tecken: 4200, utslag: "slappt" }),
    post({ step: "grind:bedomning", qualified: true }),
    post({ step: "grind:kontakt", saknas: false, skal: null }),
    post({ step: "underlag:utkast", qualified: true })
  ]);
  assert.deepEqual(igenom.stopp, { typ: "igenom", steg: 1 });
});

test("utkastet: faktagrinden och kön, med strukturposten sist", () => {
  const ejKoad = stegspar([steg("skriv-utkast"), post({ step: "grind:faktagrind", ok: true, fired: false, repaired: false }), post({ step: "grind:ko", koad: false, skal: "Ingen mottagare" }), post({ step: "struktur", struktur: "a" })]);
  assert.deepEqual(ejKoad.stopp, { typ: "grind", namn: "grind:ko", skal: "Ingen mottagare" });
  const koad = stegspar([steg("skriv-utkast"), post({ step: "grind:faktagrind", ok: true }), post({ step: "grind:ko", koad: true, skal: null }), post({ step: "struktur", struktur: "b" })]);
  assert.deepEqual(koad.stopp, { typ: "igenom", steg: 1 });
});

test("ett eskalerat steg före en fällande grind är stoppet", () => {
  const s = stegspar([steg("a", { escalated: true }), post({ step: "grind:faktagrind", ok: false })]);
  assert.equal(s.stopp.typ, "eskalerade");
  assert.equal(s.stannade, 0);
});

test("användarlagren skärs ur meddelandet i ordning", () => {
  assert.deepEqual(anvandartexter([{ tecken: 3 }, { tecken: 2, text: "XY" }, { tecken: 2 }], "abcdefg"), ["abc", "XY", "fg"]);
  assert.deepEqual(anvandartexter([{ tecken: 3 }], null), [undefined]);
});
