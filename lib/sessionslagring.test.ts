/**
 * Chattens sessionsidentitet. Kör: node --test "lib/*.test.ts"
 *
 * Kontraktet: `sessionsId` kastar aldrig. I en iframe med blockerad
 * tredjepartslagring kastar webbläsaren redan på `window.sessionStorage`, och
 * widgeten föll på det (Fas 0-fyndet H8, 2026-11-09).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { bestandigtSessionsId, harSessionsId, sessionsId } from "./sessionslagring.ts";

type Fonster = { sessionStorage: Storage; localStorage?: Storage };
const globalt = globalThis as unknown as { window?: Fonster };

function medFonster<T>(fonster: Fonster, kor: () => T): T {
  const forut = globalt.window;
  globalt.window = fonster;
  try {
    return kor();
  } finally {
    globalt.window = forut;
  }
}

function minneslagring(): Storage {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
    clear: () => data.clear(),
    key: () => null,
    get length() {
      return data.size;
    }
  } as Storage;
}

test("samma nyckel ger samma id, och det sparas i sessionStorage", () => {
  const lagring = minneslagring();
  medFonster({ sessionStorage: lagring }, () => {
    const forsta = sessionsId("snajp.embed.session.prov");
    assert.match(forsta, /^[0-9a-f-]{20,}$/);
    assert.equal(sessionsId("snajp.embed.session.prov"), forsta);
    assert.equal(lagring.getItem("snajp.embed.session.prov"), forsta);
  });
});

test("blockerad lagring kastar inte, och id:t är stabilt så länge sidan lever", () => {
  const blockerat = {
    get sessionStorage(): Storage {
      throw new DOMException("The operation is insecure.", "SecurityError");
    }
  };
  medFonster(blockerat, () => {
    const forsta = sessionsId("snajp.embed.session.blockerad");
    assert.ok(forsta.length >= 20);
    assert.equal(sessionsId("snajp.embed.session.blockerad"), forsta);
    assert.notEqual(sessionsId("snajp.embed.session.annan"), forsta);
  });
});

test("utan randomUUID (osäker kontext) kommer id:t ändå ur kryptografisk slump, inte Math.random", () => {
  // Id:t läser tillbaka samtalet, så det får inte gå att gissa.
  const mathRandom = Math.random;
  Object.defineProperty(crypto, "randomUUID", {
    configurable: true,
    value: () => {
      throw new TypeError("randomUUID kräver säker kontext");
    }
  });
  Math.random = () => 0.5;
  try {
    medFonster({ sessionStorage: minneslagring() }, () => {
      const forsta = sessionsId("snajp.demo.session.osaker.1");
      const andra = sessionsId("snajp.demo.session.osaker.2");
      assert.match(forsta, /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
      assert.notEqual(forsta, andra);
    });
  } finally {
    // Egenskapen lades på instansen; den riktiga sitter kvar på prototypen.
    delete (crypto as unknown as { randomUUID?: unknown }).randomUUID;
    Math.random = mathRandom;
  }
});

test("lagring som kastar vid skrivning (full kvot) ger ändå ett stabilt id", () => {
  const full = {
    sessionStorage: {
      ...minneslagring(),
      getItem: () => null,
      setItem: () => {
        throw new DOMException("Quota exceeded.", "QuotaExceededError");
      }
    } as Storage
  };
  medFonster(full, () => {
    const forsta = sessionsId("snajp.demo.session.full");
    assert.equal(sessionsId("snajp.demo.session.full"), forsta);
  });
});

test("harSessionsId skapar ingen identitet, och ser en som finns", () => {
  const lagring = minneslagring();
  medFonster({ sessionStorage: lagring }, () => {
    // En ny besökare har ingen: då finns inget samtal att hämta, och frågan
    // till backenden ska inte gå (SupportChat, hämtningen vid sidladdning).
    assert.equal(harSessionsId("snajp.demo.session.prov"), false);
    assert.equal(lagring.getItem("snajp.demo.session.prov"), null);
    const id = sessionsId("snajp.demo.session.prov");
    assert.equal(harSessionsId("snajp.demo.session.prov"), true);
    assert.equal(sessionsId("snajp.demo.session.prov"), id);
  });
});

test("harSessionsId kastar inte när lagringen är blockerad", () => {
  const blockerad = {
    get sessionStorage(): Storage {
      throw new DOMException("blockerad", "SecurityError");
    }
  } as Fonster;
  medFonster(blockerad, () => {
    assert.equal(harSessionsId("snajp.demo.session.blockerad"), false);
    sessionsId("snajp.demo.session.blockerad");
    assert.equal(harSessionsId("snajp.demo.session.blockerad"), true);
  });
});

// -- Widgetens beständiga identitet ------------------------------------------

const DYGN = 24 * 60 * 60 * 1000;

test("widgetens identitet delas mellan flikar: samma localStorage ger samma id", () => {
  const delad = minneslagring();
  // Två flikar: var sin sessionStorage, samma localStorage.
  const flikA = medFonster({ sessionStorage: minneslagring(), localStorage: delad }, () =>
    bestandigtSessionsId("snajp.embed.session.prov", DYGN, 1_000)
  );
  const flikB = medFonster({ sessionStorage: minneslagring(), localStorage: delad }, () =>
    bestandigtSessionsId("snajp.embed.session.prov", DYGN, 2_000)
  );
  assert.match(flikA, /^[0-9a-f]{8}-[0-9a-f]{4}-/);
  assert.equal(flikB, flikA);
});

test("ett samtal som legat orört längre än gränsen ger en ny identitet", () => {
  const delad = minneslagring();
  const fonster = { sessionStorage: minneslagring(), localStorage: delad };
  const forsta = medFonster(fonster, () => bestandigtSessionsId("k", DYGN, 0));
  const strax = medFonster(fonster, () => bestandigtSessionsId("k", DYGN, DYGN - 1));
  // Läsningen ovan räknas som aktivitet, så gränsen löper från den.
  const sent = medFonster(fonster, () => bestandigtSessionsId("k", DYGN, 3 * DYGN));
  assert.equal(strax, forsta);
  assert.notEqual(sent, forsta);
});

test("en identitet från sessionStorage följer med in i localStorage", () => {
  const gammal = "11111111-2222-4333-8444-555555555555";
  const session = minneslagring();
  session.setItem("k", gammal);
  const delad = minneslagring();
  const id = medFonster({ sessionStorage: session, localStorage: delad }, () => bestandigtSessionsId("k", DYGN, 5));
  assert.equal(id, gammal);
  assert.equal(JSON.parse(delad.getItem("k") ?? "{}").id, gammal);
});

test("trasigt eller främmande värde i localStorage ersätts, kastar inte", () => {
  const delad = minneslagring();
  delad.setItem("k", "{inte json");
  const fonster = { sessionStorage: minneslagring(), localStorage: delad };
  const id = medFonster(fonster, () => bestandigtSessionsId("k", DYGN, 5));
  assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-/);
  delad.setItem("k", JSON.stringify({ id: "inte-ett-uuid", senast: 5 }));
  assert.notEqual(medFonster(fonster, () => bestandigtSessionsId("k", DYGN, 6)), "inte-ett-uuid");
});

test("blockerad localStorage faller tillbaka på sessionStorage, sedan minnet", () => {
  const session = minneslagring();
  const utanLokal = {
    sessionStorage: session,
    get localStorage(): Storage {
      throw new DOMException("The operation is insecure.", "SecurityError");
    }
  };
  const id = medFonster(utanLokal, () => bestandigtSessionsId("snajp.embed.session.reserv", DYGN, 5));
  assert.equal(session.getItem("snajp.embed.session.reserv"), id);

  const helt = {
    get sessionStorage(): Storage {
      throw new DOMException("The operation is insecure.", "SecurityError");
    },
    get localStorage(): Storage {
      throw new DOMException("The operation is insecure.", "SecurityError");
    }
  };
  medFonster(helt, () => {
    const forsta = bestandigtSessionsId("snajp.embed.session.minne", DYGN, 5);
    assert.equal(bestandigtSessionsId("snajp.embed.session.minne", DYGN, 6), forsta);
  });
});
