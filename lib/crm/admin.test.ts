/**
 * Admin-översikten i Snajp CRM (steg 5.14). Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att plattformsadmin ser rätt sak först: ordningen (sämst först,
 * testarbetsytan sist), vad som räknas som Kräver åtgärd, paketets härledning,
 * topplistorna, felens gruppering och att adminvyn aldrig visas i den publika demon.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import type { EventRow } from "../data/admin.ts";
import {
  FELFONSTER_DAGAR,
  demolankVag,
  demolanksKund,
  harledProdukter,
  halsofordelning,
  intaktPerPaket,
  kraverAtgard,
  oppnaFelrapporter,
  ordnaPortfolj,
  sammanfattaFel,
  topplista,
  type Ekonomidel,
  type Halsolage
} from "./admin.ts";
import { KANDA_VYER, PUBLIK_DEMOLAGE, adminvyVisas, kandVy } from "./forhandsvisning.ts";

const ek = (halsa: Halsolage, intakt = 0, kostnad = 0, paketNamn: string | null = null): Ekonomidel => ({ halsa, intakt, kostnad, marginal: intakt > 0 ? (intakt - kostnad) / intakt : null, paketNamn });

test("sämst först, sedan högst intäkt, testarbetsytan sist", () => {
  const rader = [
    { namn: "bra", ekonomi: ek("bra", 100) },
    { namn: "test", ekonomi: ek("test") },
    { namn: "tyst", ekonomi: ek("tyst", 50) },
    { namn: "dalig-liten", ekonomi: ek("dalig", 10) },
    { namn: "dalig-stor", ekonomi: ek("dalig", 900) },
    { namn: "okand", ekonomi: ek("okand") },
    { namn: "ok", ekonomi: ek("ok", 20) }
  ];
  assert.deepEqual(ordnaPortfolj(rader).map((r) => r.namn), ["dalig-stor", "dalig-liten", "tyst", "ok", "okand", "bra", "test"]);
  // Listan vyn fick ändras inte.
  assert.equal(rader[0].namn, "bra");
});

test("Kräver åtgärd är dålig marginal eller tyst, inget annat", () => {
  const ja = (["dalig", "tyst"] as Halsolage[]).filter(kraverAtgard);
  const nej = (["bra", "ok", "okand", "test"] as Halsolage[]).filter(kraverAtgard);
  assert.deepEqual(ja, ["dalig", "tyst"]);
  assert.deepEqual(nej, []);
});

test("paketet härleds ur aktiviteten bara när produkterna inte gick att läsa", () => {
  assert.deepEqual(harledProdukter({ products: ["support"], runs: 9, tickets: 0 }), ["support"]);
  // En tom lista är läst: inget paket påhittas.
  assert.deepEqual(harledProdukter({ products: [], runs: 9, tickets: 4 }), []);
  assert.deepEqual(harledProdukter({ products: null, runs: 0, test_runs: 2, tickets: 3 }), ["leads", "support"]);
  assert.deepEqual(harledProdukter({ products: undefined, runs: 0, tickets: 0 }), []);
});

test("intäkt per paket och hälsofördelningen räknar samma rader", () => {
  const rader = [{ ekonomi: ek("bra", 9990, 0, "Snajp Support") }, { ekonomi: ek("ok", 9990, 0, "Snajp Support") }, { ekonomi: ek("dalig", 19990, 0, "Snajp Duo") }, { ekonomi: ek("test", 0, 0, "Snajp Leads") }];
  assert.deepEqual(intaktPerPaket(rader), [{ namn: "Snajp Support", summa: 19980 }, { namn: "Snajp Duo", summa: 19990 }].sort((a, b) => b.summa - a.summa));
  assert.deepEqual(halsofordelning(rader), { bra: 1, ok: 1, dalig: 1, tyst: 0, okand: 0, test: 1 });
});

test("topplistan: sex högsta, utan testarbetsytor och utan nollor", () => {
  const rader = Array.from({ length: 9 }, (_, i) => ({ id: i, ekonomi: ek(i === 8 ? "test" : "bra", 0, i === 0 ? 0 : i * 10) }));
  const topp = topplista(rader, (r) => r.ekonomi.kostnad);
  assert.deepEqual(topp.map((r) => r.id), [7, 6, 5, 4, 3, 2]);
});

const handelse = (id: string, level: EventRow["level"], timmar: number, source = "leads.research", message = "429"): EventRow => ({
  id,
  level,
  source,
  message,
  detail: {},
  run_id: null,
  tenant_slug: null,
  created_at: new Date(Date.UTC(2026, 11, 2, 12) - timmar * 36e5).toISOString()
});

test("felen grupperas på källa och meddelande, inom fönstret, senaste först", () => {
  const nu = Date.UTC(2026, 11, 2, 12);
  const events = [
    handelse("a", "error", 1),
    handelse("b", "error", 30),
    handelse("c", "error", 5, "support.smtp", "avbröts"),
    handelse("d", "warning", 2),
    handelse("e", "error", (FELFONSTER_DAGAR + 1) * 24),
    handelse("f", "info", 1)
  ];
  const s = sammanfattaFel(events, [{ escalated: 3 }, { escalated: undefined }, { escalated: 2 }], nu, false);
  assert.equal(s.fel, 3);
  assert.equal(s.varningar, 1);
  assert.equal(s.eskalerade, 5);
  assert.equal(s.minst, false);
  assert.deepEqual(s.grupper.map((g) => [g.senaste.id, g.antal]), [["a", 2], ["c", 1]]);
  assert.equal(sammanfattaFel(events, [], nu, true).minst, true);
});

test("öppna felrapporter: allt utom i main och stängt", () => {
  assert.equal(oppnaFelrapporter([{ status: "mottagen" }, { status: "undersoks" }, { status: "i_main" }, { status: "stangd" }, { status: "redo_att_testa" }]), 3);
});

test("adminvyn visas bara för plattformsadmin, aldrig i demovyn och aldrig i den publika demon", () => {
  const admin = { isPlatformAdmin: true, vy: "admin" as const };
  assert.equal(adminvyVisas("admin", admin, false), true);
  assert.equal(adminvyVisas("admin", { isPlatformAdmin: true, vy: "kund" }, false), true);
  assert.equal(adminvyVisas("admin", { isPlatformAdmin: true, vy: "demo" }, false), false);
  assert.equal(adminvyVisas("admin", { isPlatformAdmin: false, vy: "admin" }, false), false);
  assert.equal(adminvyVisas("admin", admin, true), false);
  assert.equal(adminvyVisas("admin", PUBLIK_DEMOLAGE, false), false);
  assert.equal(adminvyVisas("oversikt", admin, false), false);
  // Den publika demon känner inte adminvyn.
  assert.equal((KANDA_VYER as readonly string[]).includes("admin"), false);
  assert.equal(kandVy("admin", () => true), false);
});

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

test("demolänken läses genom adminproxyn, med backendens tak", () => {
  assert.equal(demolankVag("00000000-0000-4000-a000-000000000001", 4), "/tenants/00000000-0000-4000-a000-000000000001/demolank?limit=4");
  assert.equal(demolankVag("a/b", 9999), "/tenants/a%2Fb/demolank?limit=500");
  assert.equal(demolankVag("x", 0), "/tenants/x/demolank?limit=1");
});

test("demolänkens kund: kundbesöket först, annars adminens egen arbetsyta", () => {
  const tenants = [
    { id: "t1", slug: "egen", name: "Egen AB" },
    { id: "t2", slug: "kunden", name: "Kunden AB" }
  ];
  assert.equal(demolanksKund(null, { besokSlug: "kunden" }), undefined);
  assert.equal(demolanksKund(tenants, { besokSlug: "kunden", egenId: "t1" })?.id, "t2");
  assert.equal(demolanksKund(tenants, { besokSlug: "saknas", egenId: "t1" }), null);
  assert.equal(demolanksKund(tenants, { egenId: "t1" })?.id, "t1");
  assert.equal(demolanksKund(tenants, { egenId: "okand", egenSlug: "egen" })?.id, "t1");
  assert.equal(demolanksKund(tenants, {}), null);
});

test("ingen vy läser demolänken genom kundproxyn (SEC-08: kundvägen /leads/demobesok är borttagen)", () => {
  const kort = las("components/crm/app/admin/Demolank.tsx");
  assert.doesNotMatch(kort, /\/leads\/demobesok|hamtaDemobesok|irisAnrop/);
  assert.match(kort, /adminAnrop<Besokssvar>\(demolankVag\(/);
  assert.doesNotMatch(las("lib/crm/iris/kampanjer.ts"), /hamtaDemobesok|irisAnrop<Besokssvar>/);
  // Förhandsvisningen döljer inte felet: kundvägen har inget svar, adminvägen har det.
  assert.doesNotMatch(las("app/forhandsvisning/crm/svar/kampanjer.ts"), /"\/demobesok"/);
  assert.match(las("app/forhandsvisning/crm/svar/admin.ts"), /\/demolank\$/);
});

test("adminens påhittade svar nämner inte webbplatsbedömningen (den följer med den publika demons kod)", () => {
  assert.doesNotMatch(las("app/forhandsvisning/crm/svar/admin.ts"), /webbpool|webbniv|webbrevision|webbplatsbed/i);
});
