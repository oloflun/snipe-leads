import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ettKlickStatus, utfallUr } from "./avregistreringsutfall.ts";

const las = (vag: string) => readFileSync(new URL(vag, import.meta.url), "utf8");

test("utfallet ur SQL-funktionen: bara de kända svaren, annars fel", () => {
  assert.equal(utfallUr("avregistrerad"), "avregistrerad");
  assert.equal(utfallUr("redan_avregistrerad"), "redan_avregistrerad");
  assert.equal(utfallUr("okand_token"), "okand_token");
  assert.equal(utfallUr("något annat"), "fel");
  assert.equal(utfallUr(undefined), "fel");
});

test("sidan /a/<kod> löser in koden genom samma väg som /avregistrera/<kod> och visar samma besked", () => {
  const sida = las("../app/a/[kod]/page.tsx");
  assert.match(sida, /from "@\/lib\/avregistrering"/);
  assert.match(sida, /losIn\(/);
  assert.match(sida, /<Avregistrering /);
  assert.match(sida, /robots: \{ index: false, follow: false \}/);
  assert.match(sida, /redirect\(`\/a\/\$\{/);
  const gamla = las("../app/avregistrera/[token]/page.tsx");
  assert.match(gamla, /losIn\(/);
  const lib = las("./avregistrering.ts");
  assert.match(lib, /avregistrera_via_token\(\$1\)/);
});
