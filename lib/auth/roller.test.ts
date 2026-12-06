import assert from "node:assert/strict";
import test from "node:test";
import { far, LAGRAT_FOR, ROLLER, rollUr } from "./roller.ts";

test("rolltabellen: ägaren betalar, admin hanterar teamet, säljaren arbetar, läsaren skriver inget", () => {
  assert.equal(far("agare", "betalning"), true);
  assert.equal(far("admin", "betalning"), false);
  assert.equal(far("admin", "team"), true);
  assert.equal(far("saljare", "team"), false);
  assert.equal(far("saljare", "arbeta"), true);
  for (const h of ["betalning", "team", "mejl", "foretag", "produkter", "kora_iris", "arbeta", "ansvarig"] as const) {
    assert.equal(far("lasare", h, true), false, h);
  }
});

test("säljaren kör Iris bara med rätten", () => {
  assert.equal(far("saljare", "kora_iris"), false);
  assert.equal(far("saljare", "kora_iris", true), true);
});

test("lagrade värden blir roller, okänt är läsare, och varje roll har ett lagrat värde som läses tillbaka", () => {
  assert.equal(rollUr("owner"), "agare");
  assert.equal(rollUr("member"), "admin");
  assert.equal(rollUr("viewer"), "lasare");
  assert.equal(rollUr(null), "lasare");
  assert.equal(rollUr("root"), "lasare");
  for (const r of ROLLER) assert.equal(rollUr(LAGRAT_FOR[r]), r);
});

test("en saknad roll är en läsare i webben som i backenden, aldrig det äldre medlemsvärdet (granskningen S9)", async () => {
  // `member` står uttryckligen i tabellen som admin; en saknad roll får aldrig bli det.
  const { readdirSync, readFileSync, statSync } = await import("node:fs");
  const { join } = await import("node:path");
  const rot = new URL("../../", import.meta.url);
  const traffar: string[] = [];
  const gå = (katalog: string) => {
    for (const namn of readdirSync(katalog)) {
      if (namn === "node_modules" || namn.startsWith(".")) continue;
      const vag = join(katalog, namn);
      if (statSync(vag).isDirectory()) gå(vag);
      else if (/\.tsx?$/.test(namn) && !/\.test\.tsx?$/.test(namn)) {
        const kalla = readFileSync(vag, "utf8");
        if (/role\s*\?\?\s*["']member["']|coalesce\(\s*(\w+\.)?role\s*,\s*'member'\s*\)/.test(kalla)) traffar.push(vag);
      }
    }
  };
  const { fileURLToPath } = await import("node:url");
  for (const k of ["lib", "app", "components"]) gå(join(fileURLToPath(rot), k));
  assert.deepEqual(traffar, [], "rollUr(roll) ger läsaren för en saknad roll; skriv inte om den till member");
});

test("en saknad roll är läsare också i ytan: läsflaggan och rollen som visas (andra granskningen av P11)", async () => {
  const { arLasare } = await import("./lasroll.ts");
  for (const role of [null, undefined, "", "okand"]) {
    assert.equal(arLasare({ profile: { role } }), true, String(role));
  }
  assert.equal(arLasare({ profile: { role: "viewer" } }), true);
  for (const role of ["owner", "admin", "member", "saljare"]) {
    assert.equal(arLasare({ profile: { role } }), false, role);
  }
  assert.equal(arLasare(null), false, "utan inloggning finns ingen roll att läsa");
  // Sidans läsflagga (lib/data/dashboard.ts) går genom samma rolltabell.
  const { readFileSync } = await import("node:fs");
  const kalla = readFileSync(new URL("../data/dashboard.ts", import.meta.url), "utf8");
  assert.match(kalla, /arLasare:\s*rollUr\(context\.profile\.role\)\s*===\s*"lasare"/);
  assert.doesNotMatch(kalla, /arLasare:\s*\(context\.profile\.role \?\? ""\) === "viewer"/);
});
