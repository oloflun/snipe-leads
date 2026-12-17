// Upplösning för lib/snajp/granskarlage-webb.test.ts, ovanpå tests/fixtures/supportatkomst-webb:
// `next/server` byts mot en stubbe, eftersom lib/vy.ts laddar backendens bas ur
// app/api/snajp-support/_lib.ts, som drar in den. Inget annat byts här.
import { resolve as losUpp } from "node:path";
import { pathToFileURL } from "node:url";

export async function resolve(specifier, context, nextResolve) {
  if (specifier === "next/server") {
    return { url: pathToFileURL(losUpp(import.meta.dirname, "next-server-stub.mjs")).href, shortCircuit: true };
  }
  return nextResolve(specifier, context);
}
