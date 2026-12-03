/**
 * Ett sent svar läggs in på sin plats i samtalet. Kör: node --test "lib/**\/*.test.ts"
 *
 * Före (2026-12-01): chatten slutade vänta efter ungefär tre och en halv
 * minut. Kom svaret senare visades det aldrig, bara efter en omladdning.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { laggInSvar } from "./samtalslista.ts";

const f1 = { id: "f1" };
const f2 = { id: "f2" };
const s1 = { id: "s1" };
const s2 = { id: "s2" };
const vantar = { id: "vantar" };

test("svaret hamnar efter sin fråga, och väntebeskedet tas bort", () => {
  assert.deepEqual(
    laggInSvar([f1, vantar, f2, s2], "f1", s1, "vantar").map((m) => m.id),
    ["f1", "s1", "f2", "s2"]
  );
});

test("utan väntebesked läggs svaret bara in", () => {
  assert.deepEqual(laggInSvar([f1, f2], "f1", s1).map((m) => m.id), ["f1", "s1", "f2"]);
});

test("saknas frågan läggs svaret sist", () => {
  assert.deepEqual(laggInSvar([f2, vantar], "f1", s1, "vantar").map((m) => m.id), ["f2", "s1"]);
});

test("listan som skickas in ändras inte", () => {
  const lista = [f1, vantar];
  laggInSvar(lista, "f1", s1, "vantar");
  assert.deepEqual(lista.map((m) => m.id), ["f1", "vantar"]);
});
