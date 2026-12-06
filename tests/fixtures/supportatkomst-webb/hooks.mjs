// Upplösning för lib/supportatkomst-webb.test.ts (granskningen 2026-12-06, 2f):
// laddar de RIKTIGA lib/snajp/tenant.ts och lib/actions/vy.ts med allt de
// importerar ur repot. Bara det som går utanför processen eller kräver Next byts:
// `pg` (databasen, nätet), `next/headers` (cookien), `next-auth` (sessionen) och
// `server-only`. Repots egna moduler stubbas inte.
//
// TypeScript laddas med Nodes egen omvandling (`stripTypeScriptTypes`, läget
// transform), eftersom tenant.ts har parameteregenskaper som typstrykningen
// ensam inte klarar.
import { existsSync, readFileSync, statSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { dirname, resolve as losUpp } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const ROT = losUpp(import.meta.dirname, "..", "..", "..");
const HAR = import.meta.dirname;
const STUBBAR = {
  pg: "pg-stub.mjs",
  "next/headers": "headers-stub.mjs",
  "next-auth": "next-auth-stub.mjs",
  "server-only": "tom-stub.mjs"
};

function forsta(bas) {
  for (const kandidat of [`${bas}.ts`, `${bas}.tsx`, `${bas}/index.ts`, bas]) {
    if (existsSync(kandidat) && statSync(kandidat).isFile()) return kandidat;
  }
  return null;
}

export async function resolve(specifier, context, nextResolve) {
  if (STUBBAR[specifier]) {
    return { url: pathToFileURL(losUpp(HAR, STUBBAR[specifier])).href, shortCircuit: true };
  }
  if (specifier.startsWith("next-auth/")) {
    return { url: pathToFileURL(losUpp(HAR, "next-auth-stub.mjs")).href, shortCircuit: true };
  }
  if (specifier.startsWith("@/")) {
    const fil = forsta(losUpp(ROT, specifier.slice(2)));
    if (fil) return { url: pathToFileURL(fil).href, shortCircuit: true };
  }
  if ((specifier.startsWith("./") || specifier.startsWith("../")) && context.parentURL?.startsWith("file:")) {
    const fil = forsta(losUpp(dirname(fileURLToPath(context.parentURL)), specifier));
    if (fil) return { url: pathToFileURL(fil).href, shortCircuit: true };
  }
  return nextResolve(specifier, context);
}

export async function load(url, context, nextLoad) {
  if (url.startsWith("file:") && /\.tsx?$/.test(url) && !url.includes("/node_modules/")) {
    const kalla = readFileSync(fileURLToPath(url), "utf8");
    return { format: "module", source: stripTypeScriptTypes(kalla, { mode: "transform", sourceUrl: url }), shortCircuit: true };
  }
  return nextLoad(url, context);
}
