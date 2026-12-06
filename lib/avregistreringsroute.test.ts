import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ettKlickStatus } from "./avregistreringsutfall.ts";

const las = (vag: string) => readFileSync(new URL(vag, import.meta.url), "utf8");

test("ett klick svarar 200 också för en okänd kod, så att adressen inte går att pröva", () => {
  assert.equal(ettKlickStatus("avregistrerad"), 200);
  assert.equal(ettKlickStatus("redan_avregistrerad"), 200);
  assert.equal(ettKlickStatus("okand_token"), 200);
  assert.equal(ettKlickStatus("fel"), 503);
});

test("ett klick utan bekräftelse finns bara som POST: GET avregistrerar ingen", () => {
  const route = las("../app/api/avregistrera/[kod]/route.ts");
  assert.match(route, /export async function POST/);
  assert.match(route, /losIn\(/);
  assert.match(route, /export function GET[\s\S]*status: 405/);
  assert.doesNotMatch(route.split("export function GET")[1] ?? "", /losIn/);
});
