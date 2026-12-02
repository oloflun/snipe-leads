/**
 * Att göra som en kö (steg 5.10, OV-060 till OV-079, KV-170). Kör: node --test lib/crm/attgora.test.ts
 *
 * Beteendet är dagens components/leads/AttGora.tsx och köläget i
 * components/snajp/Dashboard.tsx; svarens form backendens (inbox.py:list_inbox,
 * leads.py:list_review_queue, leads_suite.py:samtalsantal, kvitton.py).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  HINKAR,
  KOER,
  SKRIVLAGE,
  aldsta,
  arUtskick,
  detaljvag,
  far,
  handlingsvagar,
  hinkar,
  inkorgsrader,
  kandSumma,
  kolage,
  kolank,
  koerFor,
  kovag,
  kvittorader,
  ordna,
  radhandlingar,
  samtalsantal,
  total,
  utkastrader,
  utkastutfall,
  type Inkorgsrad,
  type Ko
} from "./attgora.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const mejl = (id: string, extra: Partial<Inkorgsrad> = {}): Inkorgsrad => ({
  id,
  from_email: `${id}@exempel.test`,
  from_name: null,
  subject: `Ämne ${id}`,
  received_at: "2026-12-01T10:00:00Z",
  status: "escalated",
  hanterad_at: null,
  ...extra
});

test("köerna följer produkterna, i viktordning, och kvitton bara med bookkeeping", () => {
  assert.deepEqual(koerFor(["leads", "support"]), ["eskalerade", "vantar", "larm", "leadsvar", "utkast", "samtal"]);
  assert.deepEqual(koerFor(["support"]), ["eskalerade", "vantar", "larm"]);
  assert.deepEqual(koerFor(["leads"]), ["leadsvar", "utkast", "samtal"]);
  assert.deepEqual(koerFor(["leads", "support", "bookkeeping"]).at(-1), "kvitton");
  assert.deepEqual(koerFor([]), []);
  // Ordningen i registret är viktordningen: det eskalerade först, kvittona sist.
  assert.deepEqual(KOER.map((k) => k.id), ["eskalerade", "vantar", "larm", "leadsvar", "utkast", "samtal", "kvitton"]);
});

test("varje kö läses genom samma ändpunkt som dagens Att göra", () => {
  const idag = new Date(2026, 11, 2, 9, 0);
  assert.equal(kovag("eskalerade"), "/inbox?status=escalated");
  assert.equal(kovag("vantar"), "/inbox?status=awaiting_approval");
  assert.equal(kovag("larm"), "/inbox?status=att_hantera");
  assert.equal(kovag("leadsvar"), "/inbox?klass=lead&limit=200");
  assert.equal(kovag("utkast"), "/leads/queue");
  assert.equal(kovag("samtal"), "/leads/samtal/antal");
  assert.equal(kovag("kvitton", idag), "/kvitton?fran=2025-12-02&till=2026-12-02");
});

test("larm med samma ämne blir en rad med alla larmen, och tomt ämne är ett ämne", () => {
  const rader = inkorgsrader("larm", [
    mejl("a", { subject: "Studsat", received_at: "2026-12-01T08:00:00Z", status: "att_hantera" }),
    mejl("b", { subject: "Studsat", received_at: "2026-12-01T09:00:00Z", status: "att_hantera" }),
    mejl("c", { subject: "", status: "att_hantera" }),
    mejl("d", { subject: null, status: "att_hantera" })
  ]);
  assert.equal(rader.length, 2);
  const studsat = rader.find((r) => r.rubrik === "Studsat");
  assert.equal(studsat?.id, "b", "raden är det senaste larmet");
  assert.deepEqual(studsat?.ids.sort(), ["a", "b"]);
  assert.equal(studsat?.antal, 2);
  assert.equal(rader.find((r) => r.rubrik === "")?.antal, 2);
  // Räknaren räknar larmen, inte grupperna (OV-068).
  assert.equal(kolage("larm", rader)?.antal, 4);
});

test("en larmgrupp är avbockad först när alla larmen i den är det", () => {
  const halv = inkorgsrader("larm", [mejl("a", { subject: "X", hanterad_at: "2026-12-01T11:00:00Z" }), mejl("b", { subject: "X" })]);
  assert.equal(halv[0].hanterad, false);
  const hel = inkorgsrader("larm", [mejl("a", { subject: "X", hanterad_at: "t" }), mejl("b", { subject: "X", hanterad_at: "t" })]);
  assert.equal(hel[0].hanterad, true);
});

test("eskalerat räknar också avbockade (OV-069), leadsvar bara ohanterade (OV-071)", () => {
  const esk = inkorgsrader("eskalerade", [mejl("a"), mejl("b", { hanterad_at: "2026-12-01T11:00:00Z" })]);
  assert.equal(kolage("eskalerade", esk)?.antal, 2);
  const svar = inkorgsrader("leadsvar", [mejl("a", { status: "lead" }), mejl("b", { status: "lead", hanterad_at: "t" })]);
  assert.deepEqual(svar.map((r) => r.id), ["a"]);
  assert.equal(kolage("leadsvar", svar)?.antal, 1);
});

test("bara ett väntande svarsutkast går att godkänna i raden", () => {
  const [med, utan, hanterat] = inkorgsrader("vantar", [
    mejl("a", { status: "awaiting_approval", draft: { id: "d1", content: "Hej!", status: "pending" } }),
    mejl("b", { status: "awaiting_approval", draft: null }),
    mejl("c", { status: "awaiting_approval", draft: { id: "d3", content: "Hej!", status: "approved" } })
  ]);
  assert.deepEqual(med.utkast, { id: "d1", text: "Hej!", mottagare: "a@exempel.test", amne: "Ämne a" });
  assert.deepEqual(radhandlingar(med), ["godkann", "taover"]);
  assert.deepEqual(radhandlingar(utan), []);
  assert.deepEqual(radhandlingar(hanterat), []);
});

test("åtgärderna per kö: bocka av, ångra, godkänn, och inget för samtal och kvitton", () => {
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.deepEqual(radhandlingar(esk), ["hanterad"]);
  const [avbockad] = inkorgsrader("eskalerade", [mejl("a", { hanterad_at: "t" })]);
  assert.deepEqual(radhandlingar(avbockad), ["ohanterad"]);
  const [svar] = inkorgsrader("leadsvar", [mejl("a", { status: "lead" })]);
  assert.deepEqual(radhandlingar(svar), ["hanterad"]);
  const [utk] = utkastrader([{ id: "q1", company_name: "Exempelbolaget AB", prospect_email: "kim@exempelbolaget.test", subject: "Hej", brodtext: " Text " }]);
  assert.deepEqual(radhandlingar(utk), ["godkann"]);
  assert.equal(utk.utkast?.text, "Text");
  const [kv] = kvittorader([{ id: "k1", motpart: "Exempelbolaget AB", status: "granska", brutto: "125.5" }]);
  assert.deepEqual(radhandlingar(kv), []);
});

test("vad som får göras i vilket läge: läsrollen ingenting, kundbesöket ingenting", () => {
  for (const h of ["godkann", "taover", "hanterad", "ohanterad"] as const) {
    assert.deepEqual(far(h, { lasare: false, besok: false }), { far: true, skal: null });
    assert.deepEqual(far(h, { lasare: true, besok: false }), { far: false, skal: "lasroll" });
    assert.deepEqual(far(h, { lasare: false, besok: true }), { far: false, skal: "besok" });
    // Läsrollen går före kundbesöket, som i useSkrivratt.
    assert.equal(far(h, { lasare: true, besok: true }).skal, "lasroll");
  }
  assert.equal(SKRIVLAGE.godkann, "skicka");
  assert.equal(SKRIVLAGE.taover, "stangt");
  assert.equal(arUtskick("godkann"), true);
  assert.equal(arUtskick("hanterad"), false);
});

test("varje skickande väg står i proxyns spärr för kundbesök (UTSKICK_VAGAR)", () => {
  const auth = readFileSync(join(ROT, "app/api/snajp-support/_auth.ts"), "utf8");
  const m = auth.match(/export const UTSKICK_VAGAR =\s*\/(.+)\/;/);
  assert.ok(m, "UTSKICK_VAGAR finns inte i _auth.ts");
  const spärr = new RegExp(m[1]);
  const [svar] = inkorgsrader("vantar", [mejl("a b", { status: "awaiting_approval", draft: { id: "d 1", content: "Hej", status: "pending" } })]);
  const [utk] = utkastrader([{ id: "q-1", prospect_email: "kim@exempelbolaget.test" }]);
  for (const r of [svar, utk]) {
    const vagar = handlingsvagar(r, "godkann");
    assert.equal(vagar.length, 1);
    assert.ok(spärr.test(`/api${vagar[0].vag}`), `${vagar[0].vag} stoppas inte under kundbesök`);
  }
  // Bocka av och ta över skickar inget, och står inte där.
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.equal(spärr.test(`/api${handlingsvagar(esk, "hanterad")[0].vag}`), false);
  assert.equal(spärr.test(`/api${handlingsvagar(svar, "taover")[0].vag}`), false);
});

test("åtgärdens vägar: kundtjänstens svar utan ändrad text, en larmgrupp ett mejl i taget", () => {
  const [svar] = inkorgsrader("vantar", [mejl("a", { status: "awaiting_approval", draft: { id: "d1", content: "Hej", status: "pending" } })]);
  assert.deepEqual(handlingsvagar(svar, "godkann"), [{ vag: "/drafts/d1/approve", kropp: "{}" }]);
  assert.deepEqual(handlingsvagar(svar, "taover"), [{ vag: "/inbox/a/takeover", kropp: "" }]);
  const [grupp] = inkorgsrader("larm", [mejl("a", { subject: "X" }), mejl("b", { subject: "X" })]);
  assert.deepEqual(
    handlingsvagar(grupp, "hanterad").map((v) => v.vag).sort(),
    ["/inbox/a/hanterad", "/inbox/b/hanterad"]
  );
  assert.equal(handlingsvagar(grupp, "ohanterad")[0].kropp, JSON.stringify({ hanterad: false }));
  const [utk] = utkastrader([{ id: "q1" }]);
  assert.deepEqual(handlingsvagar(utk, "godkann"), [{ vag: "/leads/queue/q1/approve", kropp: "" }]);
});

test("ordningen: ohanterat före avbockat, och det som väntat längst först", () => {
  const rader = inkorgsrader("eskalerade", [
    mejl("ny", { received_at: "2026-12-02T08:00:00Z" }),
    mejl("gammal", { received_at: "2026-11-28T08:00:00Z" }),
    mejl("klar", { received_at: "2026-11-20T08:00:00Z", hanterad_at: "t" }),
    mejl("mitten", { received_at: "2026-12-01T08:00:00Z" })
  ]);
  assert.deepEqual(ordna(rader).map((r) => r.id), ["gammal", "mitten", "ny", "klar"]);
  // Utan tid: backendens ordning står kvar.
  const kv = kvittorader([{ id: "k2", status: "ny" }, { id: "k1", status: "ny" }, { id: "k0", status: "klar" }]);
  assert.deepEqual(ordna(kv).map((r) => r.id), ["k2", "k1"]);
});

test("totalen är okänd tills varje kö svarat, och ett fel räknas aldrig som noll", () => {
  const koer: Ko[] = ["eskalerade", "vantar", "leadsvar"];
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] } }, koer), null);
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] }, leadsvar: null }, koer), null);
  assert.equal(total({ eskalerade: { antal: 2, tider: [] }, vantar: { antal: 1, tider: [] }, leadsvar: { antal: 0, tider: [] } }, koer), 3);
  assert.equal(total({ eskalerade: { antal: 0, tider: [] }, vantar: { antal: 0, tider: [] }, leadsvar: { antal: 0, tider: [] } }, koer), 0);
  // Menypostens tal: det kända, så att talet inte försvinner när en kö faller.
  assert.equal(kandSumma({ eskalerade: { antal: 2, tider: [] }, leadsvar: null }, koer), 2);
});

test("samtalen räknar båda listorna, och kvittona har ingen ankomsttid", () => {
  assert.equal(samtalsantal({ aterkoppling: 2, ring: 3 }), 5);
  assert.equal(samtalsantal(null), 0);
  assert.deepEqual(kolage("samtal", [], 4), { antal: 4, tider: [] });
  const kv = kvittorader([{ id: "k1", status: "granska", datum: "2026-11-30", brutto: "99.5", valuta: null }]);
  assert.deepEqual(kolage("kvitton", kv), { antal: 1, tider: [] });
  assert.deepEqual(kv[0].kvitto, { datum: "2026-11-30", kategori: null, brutto: 99.5, valuta: "SEK" });
  assert.equal(kvittorader([{ id: "k1", status: "ny", brutto: "" }])[0].kvitto?.brutto, null);
});

test("åldershinkarna: fyra i fast ordning, gränserna vid en timme, ett dygn och tre dygn", () => {
  const nu = Date.parse("2026-12-02T12:00:00Z");
  const h = 3_600_000;
  const tider = [nu - 10 * 60_000, nu - h, nu - 23 * h, nu - 24 * h, nu - 71 * h, nu - 72 * h, nu - 400 * h, nu + 5 * 60_000];
  const ut = hinkar(tider, nu);
  assert.deepEqual(ut.map((x) => x.id), HINKAR.map((x) => x.id));
  assert.deepEqual(ut.map((x) => x.antal), [2, 2, 2, 2]);
  assert.deepEqual(ut.map((x) => x.andel), [25, 25, 25, 25]);
  assert.deepEqual(hinkar([], nu).map((x) => x.antal), [0, 0, 0, 0]);
  assert.equal(aldsta({ eskalerade: { antal: 2, tider: [5, 3] }, vantar: null }, ["eskalerade", "vantar"]), 3);
  assert.equal(aldsta({}, ["eskalerade"]), null);
});

test("raden leder till den befintliga vyn under samma rot", () => {
  const [esk] = inkorgsrader("eskalerade", [mejl("a")]);
  assert.equal(detaljvag(esk, "/crm"), "/crm/kundtjanst/arenden?status=escalated&arende=a");
  const [larm] = inkorgsrader("larm", [mejl("b", { status: "att_hantera" })]);
  assert.equal(detaljvag(larm, "/demo"), "/demo/kundtjanst/arenden?status=att_hantera&arende=b");
  const [svar] = inkorgsrader("leadsvar", [mejl("c", { status: "lead" })]);
  assert.equal(detaljvag(svar, "/crm"), "/crm/iris/konversationer?mejl=c");
  const [utk] = utkastrader([{ id: "q1" }]);
  assert.equal(detaljvag(utk, "/forhandsvisning/crm"), "/forhandsvisning/crm/iris/utkast?utkast=q1");
  const [kv] = kvittorader([{ id: "k1", status: "ny" }]);
  assert.equal(detaljvag(kv, "/crm"), null);
  // Kvittons sida finns bara i appen; i förhandsvisningen och demon ingen länk.
  assert.equal(kolank("kvitton", "/crm"), "/dashboard/kvitton");
  assert.equal(kolank("kvitton", "/demo"), null);
  assert.equal(kolank("vantar", "/crm"), "/crm/kundtjanst/arenden?status=awaiting_approval");
});

test("utfallet av ett godkänt Iris-utkast i egna ord", () => {
  assert.equal(utkastutfall({ utfall: "sent" }).ton, "ok");
  assert.match(utkastutfall({ utfall: "requeued" }).text.sv, /i tur och ordning/);
  const stopp = utkastutfall({ utfall: "blocked", skal: "Adressen är spärrad." });
  assert.equal(stopp.ton, "varning");
  assert.equal(stopp.text.sv, "Mejlet skickades inte: Adressen är spärrad.");
  assert.equal(utkastutfall(null).text.sv, "Mejlet skickades inte.");
});
