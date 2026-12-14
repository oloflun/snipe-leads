import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { HJUL, TAKT, hjulsteg, kanRulla, nastaLage } from "./hjulscroll.ts";

test("samma takt i produkten som på startsidan", () => {
  const lenis = readFileSync(new URL("../smooth-scroll.js", import.meta.url), "utf8");
  assert.equal(Number(/^\s+lerp: ([\d.]+),/m.exec(lenis)?.[1]), TAKT);
  assert.equal(Number(/^\s+wheelMultiplier: ([\d.]+),/m.exec(lenis)?.[1]), HJUL);
});

test("glidningen når målet utan att passera det, lika långt på 60 och 120 Hz", () => {
  const kor = (hz: number) => {
    let lage = 0;
    for (let i = 0; i < hz * 0.2; i++) { const nytt = nastaLage(lage, 300, 1 / hz); assert.ok(nytt >= lage && nytt <= 300); lage = nytt; }
    return lage;
  };
  assert.ok(Math.abs(kor(60) - kor(120)) < 0.01);
  let lage = 0;
  for (let i = 0; i < 120; i++) lage = nastaLage(lage, 300, 1 / 60);
  assert.equal(lage, 300);
});

test("rader och sidor räknas om till bildpunkter", () => {
  assert.equal(hjulsteg(100, 0, 800), 60);
  assert.equal(Math.round(hjulsteg(6, 1, 800)), 60);
  assert.equal(hjulsteg(1, 2, 800), 480);
});

test("en behållare i sitt slut lämnar hjulet vidare", () => {
  assert.equal(kanRulla(0, 500, 60), true);
  assert.equal(kanRulla(500, 500, 60), false);
  assert.equal(kanRulla(0, 500, -60), false);
  assert.equal(kanRulla(20, 500, -60), true);
});
