/**
 * Överlämningskortets ord (planen 2026-12-13, uppgift 2.9). Kör: node --test lib/crm/overlamningstext.test.ts
 *
 * Varje kod kortet kan bära har en text på båda språken i lib/admin/sprak.ts. Koderna läses ur
 * backendens filer som text, så att en ny kod där fäller provet tills den har sina ord.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { ADMIN } from "../admin/sprak.ts";
import { OV_FRAGOR, OV_GRUNDER, OV_KRAV, OV_LAGEN, OV_STEG } from "./overlamning.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const fil = (...delar: string[]) => readFileSync(join(ROT, "snajp-support", "app", ...delar), "utf8");

/** En tupel ur en Python-fil, på en rad. */
function tupel(text: string, namn: string): string[] {
  const traff = text.match(new RegExp(`^${namn}: [^=\\n]+= \\(([^\\n]*)\\)$`, "m"));
  assert.ok(traff, namn);
  return [...traff[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
}

const harText = (nyckel: string) => assert.ok(ADMIN[nyckel]?.sv?.trim() && ADMIN[nyckel]?.en?.trim(), nyckel);

test("kortets egna koder har ord på båda språken", () => {
  for (const steg of OV_STEG) harText(`frOvSteg_${steg}`);
  for (const fraga of OV_FRAGOR) harText(`frOvFraga_${fraga}`);
  for (const grund of OV_GRUNDER) harText(`frOvGrund_${grund}`);
  for (const krav of OV_KRAV) {
    harText(`frOvKrav_${krav}`);
    harText(`frOvRegelText_${krav}`);
  }
  for (const lage of OV_LAGEN) harText(`frOvLage_${lage}`);
  for (const nyckel of ["frOv", "frOvFragaRubrik", "frOvSkal", "frOvRapport", "frOvBedomning", "frOvProvat", "frOvLagen", "frOvRegel", "frOvNasta", "frOvKlickvag", "frOvJa", "frOvInteAn"]) harText(nyckel);
});

test("granskarens och sorteringens koder har ord på båda språken", () => {
  const rapport = fil("granskare", "rapport.py");
  const underlag = fil("ka", "underlag.py");
  for (const kategori of [...tupel(underlag, "KATEGORIER"), "behorighet", "miljo", "kundens_atgard", "beslut", "juridik"]) harText(`frOvKat_${kategori}`);
  for (const slag of tupel(rapport, "SLAG")) harText(`frOvSlag_${slag}`);
  for (const stammer of tupel(rapport, "STAMMER")) harText(`frOvStammer_${stammer}`);
  for (const visshet of tupel(rapport, "VISSHET")) harText(`frOvVisshet_${visshet}`);
  for (const skal of tupel(rapport, "SKAL")) harText(`frOvGrSkal_${skal}`);
  for (const spar of tupel(fil("granskare", "spar.py"), "SPAR")) harText(`frOvSpar_${spar}`);
  // Rapportens kategorier i backenden är underlagets och de fem som läggs till där.
  assert.match(rapport, /RAPPORTKATEGORIER: tuple\[str, \.\.\.\] = \(\*KATEGORIER, "behorighet", "miljo", "kundens_atgard", "beslut", "juridik"\)/);
});
