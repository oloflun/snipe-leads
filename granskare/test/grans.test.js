// Gränserna i fångsten utan webbläsare: vilken värd som nås, hur biljetten
// ser ut och vilka metoder som räknas som läsningar (planen 2026-12-13,
// uppgift 2.2).
import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  FangstFel,
  arLasmetod,
  kontrolleraAdress,
  kontrolleraBiljett,
  kontrolleraVard,
  samma,
} from '../src/grans.js';
import { arSann, lasInstallningar } from '../src/installningar.js';

const VARD = 'http://127.0.0.1:4100';

function kod(fn) {
  try {
    fn();
  } catch (fel) {
    assert.ok(fel instanceof FangstFel, `väntade FangstFel, fick ${fel}`);
    return fel.kod;
  }
  assert.fail('inget fel kastades');
}

test('värden blir ett ursprung, och allt utom http och https vägras', () => {
  assert.equal(kontrolleraVard('http://127.0.0.1:4100/'), VARD);
  assert.equal(kontrolleraVard('https://exempel.test'), 'https://exempel.test');
  assert.equal(kod(() => kontrolleraVard('')), 'vard_saknas');
  assert.equal(kod(() => kontrolleraVard(undefined)), 'vard_saknas');
  assert.equal(kod(() => kontrolleraVard('ftp://exempel.test')), 'vard_saknas');
  assert.equal(kod(() => kontrolleraVard('inte en adress')), 'vard_saknas');
});

test('samma ursprung kräver samma schema, värd och port', () => {
  assert.equal(samma('http://127.0.0.1:4100/sida?x=1', VARD), true);
  assert.equal(samma('http://127.0.0.1:4101/sida', VARD), false);
  assert.equal(samma('https://127.0.0.1:4100/sida', VARD), false);
  assert.equal(samma('http://localhost:4100/sida', VARD), false);
  assert.equal(samma('http://127.0.0.1:4100@annan.test/', VARD), false);
  assert.equal(samma('data:text/plain,hej', VARD), false);
  assert.equal(samma('inte en adress', VARD), false);
});

test('adressen måste ligga på den inställda värden', () => {
  assert.equal(kontrolleraAdress('http://127.0.0.1:4100/crm', VARD, 'b1'), 'http://127.0.0.1:4100/crm');
  assert.equal(kod(() => kontrolleraAdress('http://annan.test/crm', VARD, 'b1')), 'fel_vard');
  assert.equal(kod(() => kontrolleraAdress('http://127.0.0.1:9999/crm', VARD, 'b1')), 'fel_vard');
  assert.equal(kod(() => kontrolleraAdress('javascript:alert(1)', VARD, 'b1')), 'fel_vard');
  assert.equal(kod(() => kontrolleraAdress('', VARD, 'b1')), 'adress_saknas');
  assert.equal(kod(() => kontrolleraAdress(42, VARD, 'b1')), 'adress_saknas');
});

test('adressen får inte bära inloggningsuppgifter eller biljetten', () => {
  assert.equal(kod(() => kontrolleraAdress('http://a:b@127.0.0.1:4100/crm', VARD, 'b1')), 'fel_vard');
  assert.equal(
    kod(() => kontrolleraAdress('http://127.0.0.1:4100/crm?b=hemlig-biljett-123', VARD, 'hemlig-biljett-123')),
    'biljett_i_adressen',
  );
  assert.equal(
    kod(() => kontrolleraAdress('http://127.0.0.1:4100/crm#hemlig-biljett-123', VARD, 'hemlig-biljett-123')),
    'biljett_i_adressen',
  );
});

test('biljetten är en ogenomskinlig sträng utan radbrytningar', () => {
  assert.equal(kontrolleraBiljett('abc.DEF_123-~+/='), 'abc.DEF_123-~+/=');
  assert.equal(kod(() => kontrolleraBiljett('')), 'biljett_saknas');
  assert.equal(kod(() => kontrolleraBiljett(undefined)), 'biljett_saknas');
  assert.equal(kod(() => kontrolleraBiljett('rad\r\nX-Annan: 1')), 'biljett_ogiltig');
  assert.equal(kod(() => kontrolleraBiljett('med mellanslag')), 'biljett_ogiltig');
  assert.equal(kod(() => kontrolleraBiljett('å')), 'biljett_ogiltig');
  assert.equal(kod(() => kontrolleraBiljett('x'.repeat(4097))), 'biljett_ogiltig');
});

test('bara GET och HEAD räknas som läsningar', () => {
  assert.equal(arLasmetod('GET'), true);
  assert.equal(arLasmetod('head'), true);
  for (const metod of ['POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'CONNECT']) {
    assert.equal(arLasmetod(metod), false, metod);
  }
});

test('brytaren är av som standard och läses som api:ts och webbens brytare', () => {
  for (const varde of ['1', 'true', 'TRUE', ' True ']) assert.equal(arSann(varde), true, varde);
  for (const varde of [undefined, '', '0', 'false', 'nej', 'off', 'pa', 'yes', 'on', 't', 'y', 'ja']) {
    assert.equal(arSann(varde), false, String(varde));
  }
  const inst = lasInstallningar({});
  assert.equal(inst.pa, false);
  assert.equal(inst.vard, '');
  assert.equal(inst.nyckel, '');
  assert.equal(inst.port, 8080);
  const pa = lasInstallningar({ GRANSKARE_PA: '1', GRANSKARE_VARD: VARD, GRANSKARE_NYCKEL: 'n', PORT: '9123' });
  assert.deepEqual([pa.pa, pa.vard, pa.nyckel, pa.port], [true, VARD, 'n', 9123]);
});
