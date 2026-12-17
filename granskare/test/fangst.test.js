// Fångsten i en riktig Chromium mot två små lokala servrar: A är den
// inställda värden, B är en annan värd som aldrig får nås. Proven hoppas över
// med skälet utskrivet när Playwrights Chromium inte finns på maskinen.
//
// A löser in biljetten som webben gör (K2): POST /api/granskare/session med
// biljetten som Bearer ger kakan snajp.granskare. Inlösningen görs av Node,
// en gång per fångst, och webbläsaren bär sedan bara kakan.
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import dgram from 'node:dgram';
import http from 'node:http';
import net from 'node:net';

import { chromium } from 'playwright-core';

import { FangstFel } from '../src/grans.js';
import { fanga } from '../src/fangst.js';

const BILJETT = 'provbiljett.ABC-123_ogenomskinlig';
const SESSION = 'snajp_gsess_' + 'k'.repeat(43);
const KAKAN = `snajp.granskare=${SESSION}`;

async function webblasarensSkal() {
  try {
    const webblasare = await chromium.launch({ headless: true });
    await webblasare.close();
    return null;
  } catch (fel) {
    const forsta = String(fel && fel.message ? fel.message : fel).split('\n')[0];
    return `Playwrights Chromium för playwright-core 1.60.0 (revision 1223) går inte att starta här: ${forsta}`;
  }
}

function lyssna(server) {
  return new Promise((klar) => server.listen(0, '127.0.0.1', () => klar(server.address().port)));
}

function startaB() {
  const b = { anrop: [], uppgraderingar: 0 };
  b.server = http.createServer((req, res) => {
    b.anrop.push({ metod: req.method, url: req.url });
    res.writeHead(200, { 'content-type': 'text/plain' });
    res.end('B ska aldrig nås');
  });
  b.server.on('upgrade', (req, socket) => {
    b.uppgraderingar += 1;
    socket.destroy();
  });
  return b;
}

function startaA(b) {
  const a = { anrop: [], inlosningar: [], nekaBiljetten: false };
  a.server = http.createServer((req, res) => {
    if (req.url === '/api/granskare/session') {
      // Inlösningen, som app/api/granskare/session/route.ts: bara POST med biljetten som Bearer.
      a.inlosningar.push({
        metod: req.method,
        auth: req.headers.authorization,
        kaka: req.headers.cookie,
        agent: req.headers['user-agent'] ?? '',
      });
      if (req.method !== 'POST' || a.nekaBiljetten || req.headers.authorization !== `Bearer ${BILJETT}`) {
        res.writeHead(401, { 'content-type': 'application/json' });
        res.end('{"kod":"biljetten_galler_inte"}');
        return;
      }
      res.writeHead(200, {
        'content-type': 'application/json',
        'set-cookie': `${KAKAN}; Path=/; Max-Age=540; HttpOnly; SameSite=Strict`,
      });
      res.end('{"giltig_till":"2026-12-14T12:09:00Z"}');
      return;
    }
    a.anrop.push({
      metod: req.method,
      url: req.url,
      biljett: req.headers['x-granskare-biljett'],
      kaka: req.headers.cookie ?? '',
    });
    const bAdress = `http://127.0.0.1:${b.port}`;
    if (req.url === '/sida') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      res.end(`<!doctype html><html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Prov</title></head>
<body style="margin:0;font-family:sans-serif">
<h1>Granskarprov</h1><p>Texten som ska fångas</p><p id="d">väntar</p>
<img src="http://localhost:${b.port}/bild.png" alt="">
<img src="${bAdress}/bild2.png" alt="">
<script>
console.error('konsolfel-markor');
setTimeout(function () { throw new Error('sidfel-markor'); }, 0);
fetch('/api/data').then(function (r) { return r.json(); }).then(function (d) {
  document.getElementById('d').textContent = d.namn;
});
fetch('${bAdress}/spion').catch(function () {});
fetch('/api/vidare').catch(function () {});
fetch('/api/kedja').catch(function () {});
fetch('/api/skriv', { method: 'POST', body: 'x' }).catch(function () {});
navigator.sendBeacon && navigator.sendBeacon('/api/fyr', 'x');
try { new WebSocket('ws://127.0.0.1:${b.port}/ws'); } catch (e) {}
try { new WebSocket('ws://127.0.0.1:' + location.port + '/ws'); } catch (e) {}
</script></body></html>`);
      return;
    }
    if (req.url === '/api/data') {
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ namn: 'Från svaret' }));
      return;
    }
    if (req.url === '/api/vidare') {
      res.writeHead(302, { location: `${bAdress}/spion-efter-omdirigering` });
      res.end();
      return;
    }
    if (req.url === '/api/kedja') {
      res.writeHead(307, { location: '/api/vidare' });
      res.end();
      return;
    }
    if (req.url === '/rtc') {
      // WebRTC går över UDP och syns aldrig i route: STUN-anropet till B får inte gå ut.
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      res.end(`<!doctype html><html><body><p>rtc</p><img src="/vanta" alt="">
<script>
try {
  var pc = new RTCPeerConnection({ iceServers: [
    { urls: 'stun:127.0.0.1:${a.stunPort}' },
    { urls: 'turn:127.0.0.1:${a.turnPort}?transport=tcp', username: 'u', credential: 'p' },
  ] });
  pc.createDataChannel('x');
  pc.createOffer().then(function (o) { return pc.setLocalDescription(o); });
} catch (e) {}
</script></body></html>`);
      return;
    }
    if (req.url === '/vanta') {
      setTimeout(() => { res.writeHead(204); res.end(); }, 1500);
      return;
    }
    if (req.url === '/hanger') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      res.end('<!doctype html><html><body><p>hänger</p><img src="/svarar-aldrig" alt=""></body></html>');
      return;
    }
    if (req.url === '/svarar-aldrig') {
      return;
    }
    if (req.url === '/flytta') {
      res.writeHead(302, { location: '/sida' });
      res.end();
      return;
    }
    if (req.url === '/skyddad') {
      // Som proxyn när granskarkakan inte bekräftas: sidan leder till inloggningen på samma värd.
      res.writeHead(307, { location: '/login?next=%2Fskyddad' });
      res.end();
      return;
    }
    if (req.url.startsWith('/login')) {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      res.end('<!doctype html><html><body><h1>Logga in</h1></body></html>');
      return;
    }
    if (req.url === '/sida?flik=2') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      res.end('<!doctype html><html><body><p>flik två</p></body></html>');
      return;
    }
    if (req.url === '/kedja') {
      res.writeHead(301, { location: '/omdirigera' });
      res.end();
      return;
    }
    if (req.url === '/omdirigera') {
      res.writeHead(302, { location: `${bAdress}/landning` });
      res.end();
      return;
    }
    res.writeHead(404, { 'content-type': 'text/plain' });
    res.end('saknas');
  });
  a.server.on('upgrade', (req, socket) => {
    a.anrop.push({ metod: 'UPGRADE', url: req.url, biljett: req.headers['x-granskare-biljett'], kaka: req.headers.cookie ?? '' });
    socket.destroy();
  });
  return a;
}

function pngBredd(base64) {
  const bytes = Buffer.from(base64, 'base64');
  assert.equal(bytes.subarray(1, 4).toString('latin1'), 'PNG', 'bilden är en PNG');
  return bytes.readUInt32BE(16);
}

const skal = await webblasarensSkal();

const villkor = { skip: skal ?? false };

describe('fångsten i Chromium', () => {
  let a;
  let b;
  let stun;
  let vard;

  before(async () => {
    b = startaB();
    b.port = await lyssna(b.server);
    stun = { paket: 0, socket: dgram.createSocket('udp4') };
    stun.socket.on('message', () => { stun.paket += 1; });
    await new Promise((klar) => stun.socket.bind(0, '127.0.0.1', klar));
    stun.tcp = 0;
    stun.turn = net.createServer((socket) => { stun.tcp += 1; socket.destroy(); });
    await new Promise((klar) => stun.turn.listen(0, '127.0.0.1', klar));
    a = startaA(b);
    a.stunPort = stun.socket.address().port;
    a.turnPort = stun.turn.address().port;
    a.port = await lyssna(a.server);
    vard = `http://127.0.0.1:${a.port}`;
  });

  after(async () => {
    stun.socket.close();
    await new Promise((klar) => stun.turn.close(klar));
    a.server.closeAllConnections();
    await new Promise((klar) => a.server.close(klar));
    await new Promise((klar) => b.server.close(klar));
  });

  test('två bilder, texten, konsolfelen och svaren kommer tillbaka, och B nås aldrig', villkor, async () => {
    const inlostaFore = a.inlosningar.length;
    const utfall = await fanga({ adress: `${vard}/sida`, biljett: BILJETT, vard });

    assert.equal(pngBredd(utfall.bilder.bred.png), 1440);
    assert.equal(pngBredd(utfall.bilder.telefon.png), 390);
    assert.equal(utfall.bilder.bred.bredd, 1440);
    assert.equal(utfall.bilder.telefon.bredd, 390);

    assert.match(utfall.text, /Texten som ska fångas/);
    assert.match(utfall.text, /Från svaret/);

    const konsol = utfall.konsolfel.map((f) => f.text).join('\n');
    assert.match(konsol, /konsolfel-markor/);
    assert.match(konsol, /sidfel-markor/);

    const data = utfall.svar.find((s) => s.url === `${vard}/api/data` && s.vy === 'bred');
    assert.ok(data, 'svaret från /api/data finns med');
    assert.equal(data.status, 200);
    assert.equal(data.metod, 'GET');
    assert.deepEqual(JSON.parse(data.kropp), { namn: 'Från svaret' });

    const huvud = utfall.svar.find((s) => s.url === `${vard}/sida` && s.vy === 'telefon');
    assert.ok(huvud, 'telefonvyn hämtade sidan');
    assert.equal(huvud.status, 200);
    assert.equal(huvud.kropp, undefined, 'sidans HTML följer inte med som kropp');

    const vidare = utfall.svar.find((s) => s.url === `${vard}/api/vidare`);
    assert.ok(vidare, 'omdirigeringen syns som svar');
    assert.equal(vidare.status, 302);

    // B fick ingenting: varken bilder, fetch, omdirigeringens mål eller webbsocketen.
    assert.deepEqual(b.anrop, []);
    assert.equal(b.uppgraderingar, 0);

    const nekadeB = utfall.nekade.filter((n) => n.ursprung === `http://127.0.0.1:${b.port}`);
    assert.ok(nekadeB.some((n) => n.skal === 'annan_vard'), 'B står bland de nekade');
    assert.ok(utfall.nekade.some((n) => n.skal === 'skrivning' && n.metod === 'POST'), 'POST nekas');
    assert.ok(utfall.nekade.some((n) => n.skal === 'websocket'), 'webbsocketen nekas');
    for (const n of utfall.nekade) {
      assert.deepEqual(Object.keys(n).sort(), ['metod', 'skal', 'typ', 'ursprung', 'vy'].sort());
    }

    // Biljetten löstes in en gång, av Node och inte av webbläsaren, med POST och som Bearer.
    const inlosta = a.inlosningar.slice(inlostaFore);
    assert.equal(inlosta.length, 1, 'en inlösning per fångst, för båda vyerna');
    assert.equal(inlosta[0].metod, 'POST');
    assert.equal(inlosta[0].auth, `Bearer ${BILJETT}`);
    assert.equal(inlosta[0].kaka, undefined, 'inlösningen bär ingen kaka');
    assert.doesNotMatch(inlosta[0].agent, /Chrome|Mozilla/, 'inlösningen kom inte från webbläsaren');

    // A fick bara läsningar, alla med kakan och ingen med biljetten, varken i en rubrik eller i adressen.
    assert.ok(a.anrop.length >= 4);
    assert.ok(a.anrop.every((x) => x.metod === 'GET'), JSON.stringify(a.anrop.map((x) => x.metod)));
    assert.ok(a.anrop.every((x) => x.biljett === undefined), 'biljetten går inte längre som rubrik');
    assert.ok(a.anrop.every((x) => x.kaka.split(/;\s*/).includes(KAKAN)), 'varje anrop bär kakan');
    assert.ok(a.anrop.every((x) => !x.url.includes(BILJETT) && !x.url.includes(SESSION)));
    assert.equal(a.anrop.filter((x) => x.url === '/sida').length, 2, 'en hämtning per vy');
    const telefon = a.anrop.filter((x) => x.url === '/sida')[1];
    assert.ok(telefon.kaka.includes(KAKAN), 'telefonvyn bär kakan');

    assert.ok(!JSON.stringify(utfall).includes(BILJETT), 'biljetten finns inte i utfallet');
    assert.ok(!JSON.stringify(utfall).includes(SESSION), 'kakan finns inte i utfallet');
  });

  test('en biljett som värden nekar ger biljett_nekad, och webbläsaren startas aldrig', async () => {
    let startad = false;
    const spion = { launch: async () => { startad = true; throw new Error('ska inte startas'); } };
    const fore = a.anrop.length;
    a.nekaBiljetten = true;
    try {
      await assert.rejects(
        fanga({ adress: `${vard}/sida`, biljett: BILJETT, vard, chromium: spion }),
        (fel) => fel instanceof FangstFel && fel.kod === 'biljett_nekad' && !String(fel.stack).includes(BILJETT),
      );
    } finally {
      a.nekaBiljetten = false;
    }
    assert.equal(startad, false);
    assert.equal(a.anrop.length, fore, 'ingen sida hämtades');
  });

  test('en omdirigering av själva sidan till en annan värd nekas, också i andra steget', villkor, async () => {
    for (const vag of ['/omdirigera', '/kedja']) {
      await assert.rejects(
        fanga({ adress: `${vard}${vag}`, biljett: BILJETT, vard }),
        (fel) => fel instanceof FangstFel && fel.kod === 'navigering_nekad',
        vag,
      );
    }
    assert.deepEqual(b.anrop, []);
    assert.equal(b.uppgraderingar, 0);
  });

  test('en omdirigering på värden till en annan sida ger fel_sida, inte en bild av fel sida', villkor, async () => {
    // Inloggningssidan och varje annan sida på värden: fångsten lämnar aldrig en
    // bild av en annan sida än den som begärdes.
    for (const vag of ['/skyddad', '/flytta']) {
      const fore = a.anrop.length;
      await assert.rejects(
        fanga({ adress: `${vard}${vag}`, biljett: BILJETT, vard }),
        (fel) => fel instanceof FangstFel && fel.kod === 'fel_sida' && fel.status === 422,
        vag,
      );
      const nya = a.anrop.slice(fore);
      assert.ok(nya.every((x) => x.kaka.includes(KAKAN) && x.biljett === undefined && x.metod === 'GET'));
    }
    assert.deepEqual(b.anrop, []);
  });

  test('samma sida med en annan fråga i adressen fångas', villkor, async () => {
    const utfall = await fanga({ adress: `${vard}/sida?flik=2`, biljett: BILJETT, vard });
    assert.match(utfall.text, /flik två/);
    assert.equal(utfall.adress, `${vard}/sida?flik=2`);
  });

  test('sidan når ingen annan värd över WebRTC (UDP eller TCP), som route aldrig ser', villkor, async () => {
    const utfall = await fanga({ adress: `${vard}/rtc`, biljett: BILJETT, vard });
    assert.match(utfall.text, /rtc/);
    await new Promise((klar) => setTimeout(klar, 300));
    assert.equal(stun.paket, 0, 'STUN-anropet gick ut');
    assert.equal(stun.tcp, 0, 'TURN över TCP nådde en annan värd');
  });

  test('tidsgränsen ger sin kod och lämnar inga obehandlade fel efter sig', villkor, async () => {
    const obehandlade = [];
    const lyssnare = (fel) => obehandlade.push(String(fel && fel.message ? fel.message : fel).split('\n')[0]);
    process.on('unhandledRejection', lyssnare);
    try {
      await assert.rejects(
        fanga({ adress: `${vard}/hanger`, biljett: BILJETT, vard, tidsgrans: 2_000 }),
        (fel) => fel instanceof FangstFel && fel.kod === 'tidsgrans',
      );
      await new Promise((klar) => setTimeout(klar, 1_000));
      assert.deepEqual(obehandlade, []);
    } finally {
      process.off('unhandledRejection', lyssnare);
    }
  });

  test('en adress på en annan värd nekas innan webbläsaren startar', async () => {
    let startad = false;
    const spion = { launch: async () => { startad = true; throw new Error('ska inte startas'); } };
    await assert.rejects(
      fanga({ adress: `http://127.0.0.1:${b.port}/sida`, biljett: BILJETT, vard, chromium: spion }),
      (fel) => fel instanceof FangstFel && fel.kod === 'fel_vard',
    );
    assert.equal(startad, false);
    assert.deepEqual(b.anrop, []);
  });
});
