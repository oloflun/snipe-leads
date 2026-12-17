/**
 * Den kodande agentens paus, spärr och kostnader i adminens Felrapporter (uppgift 1.9).
 * Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att panelen aldrig visar för låg kostnad, aldrig tar ett trasigt svar för
 * ett läge, och att pausen står före dirigentens spärr.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { agentstatus, backendensRad, kronor, lasAgentlage, manadensKostnad, pausatgard, varvetsKostnad, type Agentlage } from "./kodandeagent.ts";

const LAGE: Agentlage = {
  pa: true,
  pausad: false,
  pausad_at: null,
  aterupptagen_at: null,
  sparr: null,
  sparr_at: null,
  manadens_kostnad_ore: 32000,
  tak_ore_manad: 150000,
  tak_ore_korning: 15000,
  backend: null,
  kunskap: null
};

const ren = (s: string) => s.replace(/\s/g, " ");

test("ett svar i fast form läses, och allt annat blir null", () => {
  assert.deepEqual(lasAgentlage({ ...LAGE }), LAGE);
  assert.deepEqual(lasAgentlage({ ...LAGE, sparr: "sakringen", sparr_at: "2026-12-14T10:00:00Z" })?.sparr, "sakringen");
  assert.equal(lasAgentlage(null), null);
  assert.equal(lasAgentlage({ error: "Hittades inte." }), null);
  assert.equal(lasAgentlage({ ...LAGE, pausad: "ja" }), null);
  assert.equal(lasAgentlage({ ...LAGE, sparr: "okand" }), null);
  assert.equal(lasAgentlage({ ...LAGE, manadens_kostnad_ore: -1 }), null);
  assert.equal(lasAgentlage({ ...LAGE, tak_ore_manad: 1.5 }), null);
  assert.equal(lasAgentlage({ ...LAGE, pausad_at: "" }), null);
});

test("brytaren står först, sedan pausen, sedan spärren", () => {
  assert.equal(agentstatus(LAGE), "igang");
  assert.equal(agentstatus({ ...LAGE, pa: false }), "av");
  assert.equal(agentstatus({ ...LAGE, pa: false, pausad: true, sparr: "sakringen" }), "av");
  assert.equal(agentstatus({ ...LAGE, sparr: "manadstaket" }), "manadstaket");
  assert.equal(agentstatus({ ...LAGE, sparr: "sakringen", pausad: true }), "pausad");
});

test("kostnaden visas i hela kronor, avrundad uppåt", () => {
  assert.equal(ren(kronor(15000, "sv")), "150 kr");
  assert.equal(ren(kronor(15001, "sv")), "151 kr");
  assert.equal(ren(kronor(150000, "sv")), "1 500 kr");
  assert.equal(ren(kronor(15000, "en")), "SEK 150");
  assert.equal(ren(manadensKostnad(LAGE, "sv")), "320 kr av 1 500 kr");
  assert.equal(ren(manadensKostnad(LAGE, "en")), "SEK 320 of SEK 1,500");
});

test("ett varv utan kostnad visar ingen", () => {
  assert.equal(varvetsKostnad({ kostnad_ore: 0 }, "sv"), null);
  assert.equal(varvetsKostnad({}, "sv"), null);
  assert.equal(ren(varvetsKostnad({ kostnad_ore: 30000 }, "sv") ?? ""), "300 kr");
});

test("knappen pausar, återupptar efter paus eller säkring, och finns inte när agenten är av", () => {
  assert.deepEqual(pausatgard(LAGE), { slag: "pausa", pausad: true });
  assert.deepEqual(pausatgard({ ...LAGE, pausad: true }), { slag: "ateruppta", pausad: false });
  assert.deepEqual(pausatgard({ ...LAGE, sparr: "sakringen" }), { slag: "ateruppta", pausad: false });
  assert.deepEqual(pausatgard({ ...LAGE, sparr: "manadstaket" }), { slag: "pausa", pausad: true });
  assert.equal(pausatgard({ ...LAGE, pa: false }), null);
  assert.equal(pausatgard({ ...LAGE, pa: false, pausad: true }), null);
});

test("räknaren (uppgift 5.4): backend saknas eller är null utan backendspåret, annars två heltal i ordning", () => {
  const { backend: _, ...utan } = LAGE;
  assert.equal(lasAgentlage(utan)?.backend, null);
  assert.equal(lasAgentlage({ ...LAGE, backend: null })?.backend, null);
  assert.deepEqual(lasAgentlage({ ...LAGE, backend: { ihopslagna: 3, utan_andring: 2 } })?.backend, { ihopslagna: 3, utan_andring: 2 });
});

/** Trasiga räknartal: fel ordning, negativa, brutna, ett som saknas, inget objekt. */
const TRASIGA: unknown[] = [
  { ihopslagna: 2, utan_andring: 3 },
  { ihopslagna: -1, utan_andring: 0 },
  { ihopslagna: 1.5, utan_andring: 0 },
  { ihopslagna: 1 },
  4,
  "3 av 2"
];

test("ett trasigt tal för backend eller kunskap släpper bara den raden, aldrig läget eller pausknappen", () => {
  const pausad = { ...LAGE, pausad: true, pausad_at: "2026-12-14T10:00:00Z" };
  for (const trasigt of TRASIGA) {
    for (const falt of ["backend", "kunskap"] as const) {
      const lage = lasAgentlage({ ...pausad, backend: { ihopslagna: 3, utan_andring: 2 }, kunskap: { ihopslagna: 1, utan_andring: 1 }, [falt]: trasigt });
      assert.ok(lage, `${falt}: ${JSON.stringify(trasigt)} fällde hela läget`);
      assert.equal(lage[falt], null, `${falt}: ${JSON.stringify(trasigt)}`);
      // Den andra raden och resten av läget står kvar, och knappen återupptar som förut.
      const annan = falt === "backend" ? "kunskap" : "backend";
      assert.notEqual(lage[annan], null, `${annan} försvann med ${falt}`);
      assert.equal(lage.pausad, true);
      assert.deepEqual(pausatgard(lage), { slag: "ateruppta", pausad: false });
    }
  }
});

test("kunskapsfilens räknare (uppgift 5.5): saknas eller null när den är av, annars två heltal i ordning", () => {
  assert.equal(lasAgentlage(LAGE)?.kunskap, null);
  assert.equal(lasAgentlage({ ...LAGE, kunskap: null })?.kunskap, null);
  assert.deepEqual(lasAgentlage({ ...LAGE, kunskap: { ihopslagna: 4, utan_andring: 1 } })?.kunskap, { ihopslagna: 4, utan_andring: 1 });
});

test("räknarens tal i lägesraden: orörda av ihopslagna, i adminens mall", () => {
  assert.equal(backendensRad({ ihopslagna: 3, utan_andring: 2 }, "{k} av {n} ihopslagna utan ändring"), "2 av 3 ihopslagna utan ändring");
  assert.equal(backendensRad({ ihopslagna: 0, utan_andring: 0 }, "{k} of {n} merged unchanged"), "0 of 0 merged unchanged");
});
