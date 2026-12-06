/**
 * Följningen av Gör till lead och minnet i webbläsaren (granskningen av
 * gränssnitten 2026-12-06, M1 och S1). Kör: node --test lib/crm/iris/leadfoljning.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { backoff, lasLeadminnen, leadminnesAgare, skrivLeadminne, startaLeadfoljning, type Foljt, type Timer } from "./leadfoljning.ts";

/** En påhittad klocka: varje schemalagd timeout körs när provet säger till, och provet ser väntan. */
function klocka() {
  const kö: { fn: () => void; ms: number; id: number }[] = [];
  let nasta = 1;
  const vantan: number[] = [];
  const timer: Timer = {
    setTimeout: (fn, ms) => {
      const id = nasta++;
      kö.push({ fn, ms, id });
      vantan.push(ms);
      return id;
    },
    clearTimeout: (id) => {
      const i = kö.findIndex((t) => t.id === id);
      if (i >= 0) kö.splice(i, 1);
    }
  };
  /** Kör nästa timeout och låter dess anrop bli klara. */
  async function tick() {
    const t = kö.shift();
    if (!t) return false;
    t.fn();
    for (let i = 0; i < 20; i += 1) await Promise.resolve();
    return true;
  }
  return { timer, tick, vantan, kvar: () => kö.length };
}

test("ett jobb som står kvar i samma läge följs vidare tills det är klart (M1: provet vänder)", async () => {
  // Köat två varv, research tre varv, sedan klart: läget ändras inte mellan flera varv i rad.
  const svar = ["queued", "queued", "processing", "processing", "processing", "completed"];
  let anrop = 0;
  const minne: Record<string, Foljt> = { p1: { pid: "p1", jobb: "j1", status: "queued" } };
  const k = klocka();
  startaLeadfoljning({
    las: async () => ({ status: svar[Math.min(anrop++, svar.length - 1)] }),
    aktuella: () => Object.values(minne),
    andrad: (pid, status) => {
      minne[pid] = { ...minne[pid], status };
    },
    timer: k.timer
  });
  for (let i = 0; i < 20 && (await k.tick()); i += 1);
  assert.equal(minne.p1.status, "completed");
  assert.equal(anrop, 6, "ett anrop per varv, och inget efter att jobbet blev klart");
  assert.equal(k.kvar(), 0, "följningen slutar av sig själv");
  assert.deepEqual(k.vantan.slice(0, 6), [800, 800, 800, 800, 800, 2000]);
});

test("ett nätfel stoppar inte följningen: nästa varv väntar längre och sedan som vanligt", async () => {
  let anrop = 0;
  const minne: Record<string, Foljt> = { p1: { pid: "p1", jobb: "j1", status: "queued" } };
  const k = klocka();
  startaLeadfoljning({
    las: async () => {
      anrop += 1;
      if (anrop === 2 || anrop === 3) throw new Error("nätet föll");
      return { status: anrop >= 5 ? "completed" : "processing" };
    },
    aktuella: () => Object.values(minne),
    andrad: (pid, status) => {
      minne[pid] = { ...minne[pid], status };
    },
    timer: k.timer
  });
  for (let i = 0; i < 20 && (await k.tick()); i += 1);
  assert.equal(minne.p1.status, "completed");
  // 800 (första), 800 (efter lyckat), 2000 och 4000 (backoff efter två fel), 800 (tillbaka).
  assert.deepEqual(k.vantan, [800, 800, 2000, 4000, 800]);
  assert.equal(backoff(1), 2000);
  assert.equal(backoff(10), 30_000);
});

test("ett jobb som försvunnit (404) blir borta och följs inte längre; ett fallet jobb likaså", async () => {
  const minne: Record<string, Foljt> = {
    p1: { pid: "p1", jobb: "j1", status: "processing" },
    p2: { pid: "p2", jobb: "j2", status: "queued" }
  };
  const k = klocka();
  startaLeadfoljning({
    las: async (jobb) => (jobb === "j1" ? null : { status: "failed" }),
    aktuella: () => Object.values(minne),
    andrad: (pid, status) => {
      minne[pid] = { ...minne[pid], status };
    },
    timer: k.timer
  });
  for (let i = 0; i < 5 && (await k.tick()); i += 1);
  assert.equal(minne.p1.status, "borta");
  assert.equal(minne.p2.status, "failed");
  assert.equal(k.kvar(), 0);
});

test("stoppet avbryter följningen, också mitt i ett varv", async () => {
  let anrop = 0;
  const k = klocka();
  const stopp = startaLeadfoljning({
    las: async () => {
      anrop += 1;
      return { status: "processing" };
    },
    aktuella: () => [{ pid: "p1", jobb: "j1", status: "queued" }],
    andrad: () => {},
    timer: k.timer
  });
  await k.tick();
  stopp();
  assert.equal(k.kvar(), 0);
  assert.equal(anrop, 1);
});

/** En localStorage i minnet. */
function lagring() {
  const m = new Map<string, string>();
  return {
    get length() {
      return m.size;
    },
    key: (i: number) => [...m.keys()][i] ?? null,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
    nycklar: () => [...m.keys()]
  };
}

test("minnet är per kund och användare: en annan identitet i samma webbläsare ser inget (S1)", () => {
  const l = lagring();
  const nu = Date.parse("2026-12-06T10:00:00Z");
  const post = { jobb: "j1", namn: "Svea AB", startad: "2026-12-06T09:59:00Z", status: "queued" };
  skrivLeadminne("kund-a-anvandare-1", "p1", post, l);
  assert.deepEqual(lasLeadminnen("kund-a-anvandare-1", l, nu), { p1: post });
  assert.deepEqual(lasLeadminnen("kund-b-anvandare-2", l, nu), {});
  // Förhandsvisningen och demon har sin egen nyckel.
  assert.equal(leadminnesAgare("kund-a-anvandare-1", true), "pahittad");
  assert.deepEqual(lasLeadminnen(leadminnesAgare(null, true), l, nu), {});
  // Utan identitet utanför en påhittad yta: inget minne alls, varken läst eller skrivet.
  assert.equal(leadminnesAgare(null, false), null);
  skrivLeadminne(null, "p2", post, l);
  assert.deepEqual(lasLeadminnen(null, l, nu), {});
  assert.equal(l.nycklar().length, 1);
});

test("gamla poster utan ägare och poster äldre än ett dygn tas bort vid läsning", () => {
  const l = lagring();
  const nu = Date.parse("2026-12-06T10:00:00Z");
  l.setItem("snajp:crm:gortilllead:p9", JSON.stringify({ jobb: "j9", namn: "Gammal AB", startad: "2026-12-06T09:00:00Z" }));
  skrivLeadminne("a", "p1", { jobb: "j1", namn: "Gårdagens AB", startad: "2026-12-05T08:00:00Z" }, l);
  skrivLeadminne("a", "p2", { jobb: "j2", namn: "Dagens AB", startad: "2026-12-06T09:00:00Z" }, l);
  l.setItem("annat:nyckel", "rörs inte");
  assert.deepEqual(Object.keys(lasLeadminnen("a", l, nu)), ["p2"]);
  assert.deepEqual(l.nycklar().sort(), ["annat:nyckel", "snajp:crm:gortilllead:v2:a:p2"]);
});
