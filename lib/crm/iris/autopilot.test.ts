/**
 * Autopilotens läge i kundens ord (Antons handoff 2026-11-30 § 4.1): varje
 * utfall backenden kan ge har en mening på båda språken, och ett utfall där
 * inget startades säger varför.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { autopilotbesked, type Autopilotlage, type Autopilotutfall } from "./autopilot.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const lage = (utfall: Autopilotutfall, mer: Partial<Autopilotlage> = {}): Autopilotlage => ({ pa: true, utfall, leads_per_dag: 10, uppfoljningar: 0, korning: null, kvar: 50, starttimme: 6, ...mer });

test("av eller utan läge: ingen rad", () => {
  assert.equal(autopilotbesked(null), null);
  assert.equal(autopilotbesked(undefined), null);
  assert.equal(autopilotbesked({ pa: false, utfall: "av", leads_per_dag: 10 }), null);
});

test("varje utfall backenden kan ge har en mening på båda språken", () => {
  const backend = readFileSync(join(ROT, "snajp-support/app/leads/autopilot.py"), "utf8");
  const utfall = [...backend.slice(backend.indexOf("async def lage")).matchAll(/utfall = "([a-z]+)"/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(utfall)].sort(), ["avstangd", "dagstak", "helg", "pagar", "startad", "strax", "testlage", "uppfoljningar", "vantar"]);
  for (const u of utfall as Autopilotutfall[]) {
    const besked = autopilotbesked(lage(u, { korning: 7, uppfoljningar: 3, kvar: 5 }));
    assert.ok(besked, u);
    assert.ok(besked.text.sv.length > 20 && besked.text.en.length > 20, u);
    assert.notEqual(besked.text.sv, besked.text.en, u);
    assert.ok(!/[—–!]/.test(besked.text.sv + besked.text.en), u);
  }
});

test("en startad körning säger hur dagens antal fördelades", () => {
  assert.equal(autopilotbesked(lage("startad", { korning: 7, uppfoljningar: 3 }))?.text.sv, "Autopiloten startade dagens körning: 7 leads och 3 uppföljningar.");
  assert.equal(autopilotbesked(lage("startad", { korning: 10 }))?.text.sv, "Autopiloten startade dagens körning: 10 leads.");
  assert.equal(autopilotbesked(lage("startad", { korning: 1, uppfoljningar: 1 }))?.text.en, "The autopilot started today's run: 1 lead and 1 follow-up.");
  assert.equal(autopilotbesked(lage("startad", { korning: 7 }))?.ton, "lugn");
});

test("när inget startades står skälet, och det räknas som ett hinder", () => {
  const tak = autopilotbesked(lage("dagstak", { kvar: 5 }));
  assert.equal(tak?.ton, "hinder");
  assert.match(tak?.text.sv ?? "", /ryms inte under dagens tak \(5 leads kvar\)/);
  const upp = autopilotbesked(lage("uppfoljningar", { leads_per_dag: 2, uppfoljningar: 2 }));
  assert.equal(upp?.ton, "hinder");
  assert.match(upp?.text.sv ?? "", /dagens 2 gick till 2 uppföljningar/);
  assert.equal(autopilotbesked(lage("avstangd"))?.ton, "hinder");
  assert.match(autopilotbesked(lage("vantar", { starttimme: 6 }))?.text.sv ?? "", /klockan 06:00/);
  assert.equal(autopilotbesked(lage("helg"))?.ton, "lugn");
});
