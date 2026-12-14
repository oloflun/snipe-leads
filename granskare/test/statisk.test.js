// Det som inte går att se i en körning: tjänstens kod skriver aldrig till
// disk och loggar aldrig sidans innehåll. Provet läser källfilerna.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const filer = readdirSync(SRC).filter((namn) => namn.endsWith('.js'));
const kalla = Object.fromEntries(filer.map((namn) => [namn, readFileSync(join(SRC, namn), 'utf8')]));

test('källan finns', () => {
  assert.deepEqual(filer.sort(), ['fangst.js', 'grans.js', 'installningar.js', 'server.js']);
});

test('ingen fil använder filsystemet', () => {
  for (const [namn, text] of Object.entries(kalla)) {
    assert.doesNotMatch(text, /['"](node:)?fs(\/promises)?['"]/, `${namn} importerar fs`);
    assert.doesNotMatch(text, /writeFile|createWriteStream|appendFile|mkdtemp/, namn);
  }
});

test('bilder och tillstånd sparas aldrig till en sökväg', () => {
  const fangst = kalla['fangst.js'];
  assert.match(fangst, /\.screenshot\(/);
  for (const anrop of fangst.match(/\.screenshot\([^)]*\)/gs) ?? []) {
    assert.doesNotMatch(anrop, /path/, anrop);
  }
  assert.match(fangst, /\.storageState\(\)/, 'tillståndet läses bara i minnet');
  assert.match(fangst, /acceptDownloads:\s*false/);
  assert.match(fangst, /serviceWorkers:\s*'block'/);
});

test('avbildens Playwright har samma version som den låsta playwright-core', () => {
  const rot = join(SRC, '..', '..');
  const las = JSON.parse(readFileSync(join(SRC, '..', 'package-lock.json'), 'utf8'));
  const paket = JSON.parse(readFileSync(join(SRC, '..', 'package.json'), 'utf8'));
  const version = las.packages['node_modules/playwright-core'].version;
  assert.equal(paket.dependencies['playwright-core'], version, 'versionen är låst exakt');
  const docker = readFileSync(join(rot, 'railway', 'Dockerfile.granskare'), 'utf8');
  const fran = docker.match(/^FROM\s+(\S+)/m);
  assert.ok(fran, 'Dockerfilen har en FROM-rad');
  assert.equal(fran[1], `mcr.microsoft.com/playwright:v${version}-noble`);
  assert.match(docker, /^USER pwuser$/m, 'Chromium körs inte som root');
  assert.match(docker, /npm ci --omit=dev/);
  const ignorera = readFileSync(join(rot, 'railway', 'Dockerfile.granskare.dockerignore'), 'utf8');
  assert.match(ignorera, /^\*\*$/m, 'allowlisten utesluter allt först');
});

test('bara serverns loggfunktion skriver ut, och bara räknare och koder', () => {
  for (const [namn, text] of Object.entries(kalla)) {
    const traffar = text.match(/console\.\w+/g) ?? [];
    if (namn === 'server.js') {
      assert.equal(traffar.length, 1, 'en enda utskrift, i logga');
    } else {
      assert.deepEqual(traffar, [], `${namn} skriver ut`);
    }
  }
});
