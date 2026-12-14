// Tjänstens HTTP-yta utan webbläsare: brytaren, nyckeln, adressen och
// biljetten prövas innan fångsten anropas. Fångsten byts mot en påhittad.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import { BILJETTRUBRIK } from '../src/grans.js';
import { skapaServer } from '../src/server.js';

const VARD = 'http://127.0.0.1:4100';
const NYCKEL = 'provnyckel-som-inte-ar-hemlig';

async function starta(installningar, fanga) {
  const anrop = [];
  const server = skapaServer({
    installningar: { pa: true, vard: VARD, nyckel: NYCKEL, port: 0, ...installningar },
    fanga: fanga ?? (async (argument) => {
      anrop.push(argument);
      return { bilder: {}, text: 'ok', konsolfel: [], svar: [], nekade: [] };
    }),
    logga: () => {},
  });
  await new Promise((klar) => server.listen(0, '127.0.0.1', klar));
  const bas = `http://127.0.0.1:${server.address().port}`;
  return { bas, anrop, stang: () => new Promise((klar) => server.close(klar)) };
}

function begaran(bas, { nyckel = NYCKEL, biljett = 'biljett-1', kropp = { adress: `${VARD}/crm` } } = {}) {
  const rubriker = { 'content-type': 'application/json' };
  if (nyckel !== null) rubriker.authorization = `Bearer ${nyckel}`;
  if (biljett !== null) rubriker[BILJETTRUBRIK] = biljett;
  return fetch(`${bas}/fanga`, {
    method: 'POST',
    headers: rubriker,
    body: typeof kropp === 'string' ? kropp : JSON.stringify(kropp),
  });
}

test('med brytaren av vägrar tjänsten och fångsten anropas aldrig', async () => {
  const t = await starta({ pa: false });
  try {
    const svar = await begaran(t.bas);
    assert.equal(svar.status, 503);
    assert.equal((await svar.json()).fel, 'avstangd');
    assert.equal(t.anrop.length, 0);
  } finally {
    await t.stang();
  }
});

test('utan inställd nyckel eller värd vägrar tjänsten', async () => {
  for (const installningar of [{ nyckel: '' }, { vard: '' }]) {
    const t = await starta(installningar);
    try {
      const svar = await begaran(t.bas);
      assert.equal(svar.status, 503);
      assert.equal(t.anrop.length, 0);
    } finally {
      await t.stang();
    }
  }
});

test('fel eller saknad nyckel ger 401', async () => {
  const t = await starta();
  try {
    assert.equal((await begaran(t.bas, { nyckel: 'fel' })).status, 401);
    assert.equal((await begaran(t.bas, { nyckel: null })).status, 401);
    assert.equal(t.anrop.length, 0);
  } finally {
    await t.stang();
  }
});

test('en adress på en annan värd nekas innan fångsten startar', async () => {
  const t = await starta();
  try {
    for (const adress of ['http://annan.test/crm', 'http://127.0.0.1:4101/crm']) {
      const svar = await begaran(t.bas, { kropp: { adress } });
      assert.equal(svar.status, 400);
      assert.equal((await svar.json()).fel, 'fel_vard');
    }
    assert.equal(t.anrop.length, 0);
  } finally {
    await t.stang();
  }
});

test('biljetten krävs i rubriken och får aldrig stå i adressen', async () => {
  const t = await starta();
  try {
    const utan = await begaran(t.bas, { biljett: null });
    assert.equal(utan.status, 400);
    assert.equal((await utan.json()).fel, 'biljett_saknas');

    const iAdressen = await begaran(t.bas, {
      biljett: 'biljett-xyz-987',
      kropp: { adress: `${VARD}/crm?biljett=biljett-xyz-987` },
    });
    assert.equal(iAdressen.status, 400);
    assert.equal((await iAdressen.json()).fel, 'biljett_i_adressen');
    assert.equal(t.anrop.length, 0);
  } finally {
    await t.stang();
  }
});

test('en trasig kropp ger 400', async () => {
  const t = await starta();
  try {
    assert.equal((await begaran(t.bas, { kropp: '{inte json' })).status, 400);
    assert.equal((await begaran(t.bas, { kropp: { annat: 1 } })).status, 400);
    assert.equal((await begaran(t.bas, { kropp: 'x'.repeat(20000) })).status, 413);
  } finally {
    await t.stang();
  }
});

test('en giltig begäran når fångsten med värden och biljetten, och svaret går tillbaka', async () => {
  const t = await starta();
  try {
    const svar = await begaran(t.bas, { biljett: 'biljett-abc' });
    assert.equal(svar.status, 200);
    assert.equal((await svar.json()).text, 'ok');
    assert.equal(t.anrop.length, 1);
    assert.deepEqual(t.anrop[0], { adress: `${VARD}/crm`, biljett: 'biljett-abc', vard: VARD });
  } finally {
    await t.stang();
  }
});

test('en fångst åt gången: den andra samtidiga får 429', async () => {
  let slapp;
  const halls = new Promise((klar) => { slapp = klar; });
  const t = await starta({}, async () => {
    await halls;
    return { bilder: {}, text: '', konsolfel: [], svar: [], nekade: [] };
  });
  try {
    const forsta = begaran(t.bas);
    await new Promise((klar) => setTimeout(klar, 50));
    const andra = await begaran(t.bas);
    assert.equal(andra.status, 429);
    slapp();
    assert.equal((await forsta).status, 200);
  } finally {
    slapp();
    await t.stang();
  }
});

test('ett fångstfel blir sin kod, ett okänt fel blir 500 utan text', async () => {
  const { FangstFel } = await import('../src/grans.js');
  const t1 = await starta({}, async () => { throw new FangstFel('navigering_nekad', 422); });
  try {
    const svar = await begaran(t1.bas);
    assert.equal(svar.status, 422);
    assert.deepEqual(await svar.json(), { fel: 'navigering_nekad' });
  } finally {
    await t1.stang();
  }
  const t2 = await starta({}, async () => { throw new Error('hemlig sidtext som inte ska ut'); });
  try {
    const svar = await begaran(t2.bas);
    assert.equal(svar.status, 500);
    assert.deepEqual(await svar.json(), { fel: 'internt' });
  } finally {
    await t2.stang();
  }
});

test('hälsan svarar utan nyckel och säger om brytaren är på', async () => {
  const t = await starta({ pa: false });
  try {
    const svar = await fetch(`${t.bas}/halsa`);
    assert.equal(svar.status, 200);
    assert.deepEqual(await svar.json(), { ok: true, pa: false });
    assert.equal((await fetch(`${t.bas}/annat`)).status, 404);
    assert.equal((await fetch(`${t.bas}/fanga`)).status, 405);
  } finally {
    await t.stang();
  }
});
