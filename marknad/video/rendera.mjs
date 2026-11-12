// Renderar filmerna i båda formaten till out/. Utan argument: alla tre.
//   node rendera.mjs            alla
//   node rendera.mjs Support    bara supportfilmen
import { execFileSync } from "node:child_process";

const FILMER = {
  Iris: "snajp-iris",
  Support: "snajp-support",
  LeadsRen: "snajp-leads-ren"
};
const FORMAT = { "9x16": "reel-9x16", "4x5": "inlagg-4x5" };

const valda = process.argv.slice(2);
for (const [id, namn] of Object.entries(FILMER)) {
  if (valda.length && !valda.includes(id)) continue;
  for (const [format, suffix] of Object.entries(FORMAT)) {
    const ut = `out/${namn}-${suffix}.mp4`;
    console.log(`Renderar ${id}-${format} -> ${ut}`);
    execFileSync("npx", ["remotion", "render", "src/index.ts", `${id}-${format}`, ut, "--log=error"], {
      stdio: "inherit",
      shell: true
    });
  }
}
