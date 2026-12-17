// Inlösningen utan webbläsare (K2): biljetten löses in en gång mot värdens
// POST /api/granskare/session, med biljetten som Bearer, och kakan som kommer
// tillbaka blir en kaka för webbläsarens kontext. Hämtningen byts mot en påhittad.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import { FangstFel } from '../src/grans.js';
import { INLOSNINGSVAG, SESSIONSKAKA, losaIn, sessionskakaUr } from '../src/inlosning.js';

const URSPRUNG = 'http://127.0.0.1:4100';
const BILJETT = 'snajp_gbilj_' + 'A'.repeat(43);
const SESSION = 'snajp_gsess_' + 'b'.repeat(43);
const NU = Date.parse('2026-12-14T12:00:00Z');

function svar(status, setCookie = [], kropp = '{}') {
  const rubriker = new Headers({ 'content-type': 'application/json' });
  for (const rad of setCookie) rubriker.append('set-cookie', rad);
  return new Response(kropp, { status, headers: rubriker });
}

function hamtning(utfall) {
  const anrop = [];
  const hamta = async (url, init) => {
    anrop.push({ url, init });
    if (utfall instanceof Error) throw utfall;
    return utfall;
  };
  return { anrop, hamta };
}

const KAKA = `${SESSIONSKAKA}=${SESSION}; Path=/; Max-Age=540; HttpOnly; SameSite=Strict`;

test('biljetten går en gång som Bearer till värdens inlösning, med POST och utan att följa omdirigeringar', async () => {
  const { anrop, hamta } = hamtning(svar(200, [KAKA]));
  const kaka = await losaIn({ ursprung: URSPRUNG, biljett: BILJETT, hamta, nu: () => NU });
  assert.equal(anrop.length, 1);
  assert.equal(anrop[0].url, `${URSPRUNG}${INLOSNINGSVAG}`);
  assert.equal(INLOSNINGSVAG, '/api/granskare/session');
  assert.equal(anrop[0].init.method, 'POST');
  assert.equal(anrop[0].init.redirect, 'manual');
  assert.deepEqual(anrop[0].init.headers, { authorization: `Bearer ${BILJETT}` });
  assert.ok(!anrop[0].url.includes(BILJETT), 'biljetten står aldrig i adressen');
  assert.deepEqual(kaka, {
    name: 'snajp.granskare',
    value: SESSION,
    url: URSPRUNG,
    httpOnly: true,
    secure: false,
    sameSite: 'Strict',
    expires: NU / 1000 + 540,
  });
});

test('en nekad biljett, en omdirigering, ett nätfel och ett svar utan kaka ger var sin kod, aldrig biljetten', async () => {
  const fall = [
    [svar(401), 'biljett_nekad'],
    [svar(403), 'biljett_nekad'],
    [svar(302), 'inlosning_misslyckad'],
    [svar(404), 'inlosning_misslyckad'],
    [svar(500), 'inlosning_misslyckad'],
    [svar(200, []), 'inlosning_misslyckad'],
    [svar(200, [`annan=${SESSION}; Max-Age=60`]), 'inlosning_misslyckad'],
    [new Error(`nätet föll för ${BILJETT}`), 'inlosning_natfel'],
  ];
  for (const [utfall, kod] of fall) {
    const { hamta } = hamtning(utfall);
    await assert.rejects(
      losaIn({ ursprung: URSPRUNG, biljett: BILJETT, hamta, nu: () => NU }),
      (fel) => {
        assert.ok(fel instanceof FangstFel, String(fel));
        assert.equal(fel.kod, kod);
        const allt = `${fel.message} ${fel.stack} ${JSON.stringify(fel)}`;
        assert.ok(!allt.includes(BILJETT), 'felet bär biljetten');
        assert.ok(!allt.includes(SESSION), 'felet bär kakan');
        return true;
      },
      kod,
    );
  }
});

test('kakan tas bara i rätt form, med en tid, och lever aldrig längre än tio minuter', () => {
  assert.equal(sessionskakaUr([KAKA], URSPRUNG, NU).value, SESSION);
  assert.equal(sessionskakaUr([`${SESSIONSKAKA}=${SESSION}; Max-Age=86400`], URSPRUNG, NU).expires, NU / 1000 + 600);
  assert.equal(sessionskakaUr([`${SESSIONSKAKA}=${SESSION}; Path=/`], URSPRUNG, NU), null, 'utan tid');
  assert.equal(sessionskakaUr([`${SESSIONSKAKA}=${SESSION}; Max-Age=0`], URSPRUNG, NU), null, 'redan slut');
  assert.equal(sessionskakaUr([`${SESSIONSKAKA}=skrap; Max-Age=60`], URSPRUNG, NU), null, 'fel form');
  assert.equal(sessionskakaUr([`${SESSIONSKAKA}=${BILJETT}; Max-Age=60`], URSPRUNG, NU), null, 'en biljett är ingen session');
  // Flera kakor: den rätta hittas, och https ger en säker kaka.
  const kaka = sessionskakaUr(['annan=1; Path=/', KAKA], 'https://app.exempel.test', NU);
  assert.equal(kaka.secure, true);
  assert.equal(kaka.url, 'https://app.exempel.test');
});
