// Fångsten (planen 2026-12-13, uppgift 2.2): öppnar en sida på den inställda
// värden i Chromium, bred (1440) och telefon (390), och lämnar bilderna,
// sidans text, konsolfelen och de svar sidan fick.
//
// Gränserna hålls i tre lager:
// 1. Varje anrop webbläsaren gör går genom kontextens route. Bara GET och
//    HEAD till exakt den inställda värden (schema, värd och port) hämtas, och
//    hämtningen görs utan att följa omdirigeringar. En omdirigering lämnas
//    till webbläsaren, som gör ett nytt anrop som prövas på samma sätt. Allt
//    annat nekas: andra värdar, skrivningar, webbsocketar, service workers.
// 2. Chromium startas med en värdregel som gör att inget annat namn än
//    värdens går att slå upp, för det route inte ser.
// 3. WebRTC syns aldrig i route och går direkt till en adress. Chromium får
//    en proxy som inte finns (också för loopback) och WebRTC får bara gå
//    genom proxyn, så varken UDP eller TCP når ut.
//
// Biljetten löses in EN gång, av Node och före webbläsaren, mot värdens
// inlösning (K2, src/inlosning.js). Sessionskakan som kommer tillbaka läggs i
// båda vyernas kontext, och kontexten skickar den bara till värden. Biljetten
// går aldrig med på sidans anrop.
// Ingenting sparas på disk av den här koden: bilderna tas som buffertar och
// tillståndet mellan vyerna hålls i minnet. Ingenting ur sidan loggas.
import { chromium as standardChromium } from 'playwright-core';

import {
  FangstFel,
  arLasmetod,
  kontrolleraAdress,
  kontrolleraBiljett,
  kontrolleraVard,
  samma,
  ursprungFor,
} from './grans.js';
import { losaIn as standardLosaIn } from './inlosning.js';

export const VYER = Object.freeze([
  Object.freeze({ vy: 'bred', bredd: 1440, hojd: 900, mobil: false }),
  Object.freeze({ vy: 'telefon', bredd: 390, hojd: 844, mobil: true }),
]);

// Taken håller svaret och minnet litet.
export const TAK = Object.freeze({
  bildhojd: 6000, // CSS-pixlar, bilden kapas nedanför
  text: 100_000, // tecken
  konsolfel: 100,
  konsoltext: 2_000,
  svar: 300,
  nekade: 200,
  kropp: 256 * 1024, // byte per JSON-svar
  kroppar: 4 * 1024 * 1024, // byte totalt
});

const TIDSGRANS_NAVIGERING = 30_000;
const TIDSGRANS_LUGN = 5_000;
const TIDSGRANS_TOTAL = 90_000;

const KROPPSTYPER = new Set(['fetch', 'xhr']);
// Port 1 på loopback: ingen lyssnar där, så varje anrop via proxyn faller.
const DOD_PROXY = 'http://127.0.0.1:1';
const MAX_OMDIRIGERINGAR = 10;

function kapa(text, max) {
  const strang = String(text ?? '');
  return strang.length > max ? strang.slice(0, max) : strang;
}

// Sökvägen utan fråga och utan avslutande snedstreck (utom roten).
function sokvag(adress) {
  const { pathname } = new URL(adress);
  return pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
}

function startargument(ursprung) {
  const { hostname } = new URL(ursprung);
  return [
    // Lager 2: inget namn utom värdens går att slå upp i webbläsaren.
    `--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE ${hostname}`,
    // Lager 3: det route inte ser (WebRTC) har ingen väg ut. Allt webbläsaren
    // själv skulle skicka går till en proxy som inte finns, också för
    // loopback, och WebRTC får bara gå genom proxyn. Route besvarar varje
    // vanligt anrop innan det når nätet, så fångsten påverkas inte.
    `--proxy-server=${DOD_PROXY}`,
    '--proxy-bypass-list=<-loopback>',
    '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
    '--webrtc-ip-handling-policy=disable_non_proxied_udp',
    '--disable-background-networking',
    '--disable-component-update',
    '--disable-domain-reliability',
    '--disable-sync',
    '--no-first-run',
    '--no-pings',
    '--disable-dev-shm-usage',
  ];
}

function nyInsamling() {
  return { svar: [], nekade: [], konsolfel: [], kroppsbyte: 0 };
}

function neka(insamling, post) {
  if (insamling.nekade.length < TAK.nekade) insamling.nekade.push(post);
}

async function hanteraAnrop(route, { ursprung, vy, insamling }) {
  const anrop = route.request();
  const url = anrop.url();
  const metod = anrop.method();
  const typ = anrop.resourceType();

  if (!samma(url, ursprung)) {
    neka(insamling, { vy, metod, typ, ursprung: ursprungFor(url), skal: 'annan_vard' });
    await route.abort('blockedbyclient');
    return;
  }
  if (!arLasmetod(metod)) {
    neka(insamling, { vy, metod, typ, ursprung, skal: 'skrivning' });
    await route.abort('blockedbyclient');
    return;
  }

  // Webbläsaren får aldrig följa en omdirigering själv: Playwright låter
  // omdirigeringens nästa anrop gå förbi route. Varje steg hämtas därför här,
  // med maxRedirects 0, och prövas mot värden innan nästa steg tas. Kakorna,
  // sessionskakan med, följer med ur kontextens kakburk.
  const rubrikerUt = { ...anrop.headers() };
  const huvudsida = anrop.isNavigationRequest() && anrop.frame() === insamling.huvudram;
  let aktuell = url;
  for (let steg = 0; ; steg += 1) {
    let svar;
    try {
      svar = await route.fetch({
        url: aktuell,
        method: metod,
        headers: rubrikerUt,
        maxRedirects: 0,
        timeout: TIDSGRANS_NAVIGERING,
      });
    } catch {
      spara(insamling, { vy, metod, url: aktuell, typ, status: 0, fel: 'natfel' });
      await route.abort('failed').catch(() => {});
      return;
    }

    const kropp = await svar.body();
    const rubriker = svar.headers();
    const status = svar.status();
    const innehallstyp = rubriker['content-type'] ?? '';
    const post = { vy, metod, url: aktuell, typ, status, innehallstyp };
    const mal = status >= 300 && status < 400 && rubriker.location
      ? new URL(rubriker.location, aktuell).href
      : null;
    if (mal) post.vidare = ursprungFor(mal);
    if (!mal && KROPPSTYPER.has(typ) && /json/i.test(innehallstyp)) {
      if (kropp.length > TAK.kropp || insamling.kroppsbyte + kropp.length > TAK.kroppar) {
        post.kropp_utelamnad = 'storlek';
      } else {
        insamling.kroppsbyte += kropp.length;
        post.kropp = kropp.toString('utf8');
      }
    }
    spara(insamling, post);

    if (!mal) {
      await route.fulfill({ response: svar, body: kropp });
      return;
    }
    if (!samma(mal, ursprung)) {
      neka(insamling, { vy, metod, typ, ursprung: ursprungFor(mal), skal: 'annan_vard' });
      await route.abort('blockedbyclient');
      return;
    }
    if (steg + 1 >= MAX_OMDIRIGERINGAR) {
      neka(insamling, { vy, metod, typ, ursprung, skal: 'for_manga_omdirigeringar' });
      await route.abort('blockedbyclient');
      return;
    }
    if (huvudsida) {
      // Sidan själv flyttas på värden: fångsten öppnar målet som en ny
      // navigering, så att sidans adress och allt den laddar stämmer.
      insamling.nastaAdress = mal;
      await route.abort('aborted');
      return;
    }
    aktuell = mal;
  }
}

function spara(insamling, post) {
  if (insamling.svar.length < TAK.svar) insamling.svar.push(post);
}

async function fangaVy(webblasare, vyn, { adress, ursprung, kaka, insamling, tillstand }) {
  const kontext = await webblasare.newContext({
    viewport: { width: vyn.bredd, height: vyn.hojd },
    deviceScaleFactor: 1,
    isMobile: vyn.mobil,
    hasTouch: vyn.mobil,
    locale: 'sv-SE',
    timezoneId: 'Europe/Stockholm',
    acceptDownloads: false,
    serviceWorkers: 'block',
    permissions: [],
    ...(tillstand ? { storageState: tillstand } : {}),
  });
  try {
    // Sessionskakan i båda vyerna: bunden till värden, httpOnly och SameSite=Strict.
    await kontext.addCookies([kaka]);
    // Ett anrop som pågår när kontexten stängs (fångsten avbröts eller är klar)
    // får inte lämna ett obehandlat fel efter sig. Annars nekas det.
    await kontext.route('**/*', (route) =>
      hanteraAnrop(route, { ursprung, vy: vyn.vy, insamling })
        .catch(() => route.abort('failed').catch(() => {})),
    );
    // Webbsocketar behövs inte för att se en sida, och nekas alltid.
    await kontext.routeWebSocket(() => true, (ws) => {
      neka(insamling, { vy: vyn.vy, metod: 'GET', typ: 'websocket', ursprung: ursprungFor(ws.url()), skal: 'websocket' });
      ws.close({ code: 1008, reason: 'nekad' });
    });

    const sida = await kontext.newPage();
    // Nya fönster stängs, dialoger avfärdas: inget får hänga fångsten.
    kontext.on('page', (annan) => {
      if (annan !== sida) annan.close().catch(() => {});
    });
    sida.on('dialog', (dialog) => dialog.dismiss().catch(() => {}));
    sida.on('console', (meddelande) => {
      if (meddelande.type() !== 'error' || insamling.konsolfel.length >= TAK.konsolfel) return;
      insamling.konsolfel.push({ vy: vyn.vy, sort: 'konsol', text: kapa(meddelande.text(), TAK.konsoltext) });
    });
    sida.on('pageerror', (fel) => {
      if (insamling.konsolfel.length >= TAK.konsolfel) return;
      insamling.konsolfel.push({ vy: vyn.vy, sort: 'sidfel', text: kapa(fel && fel.message, TAK.konsoltext) });
    });

    insamling.huvudram = sida.mainFrame();
    let huvudsvar = null;
    let mal = adress;
    for (let steg = 0; steg < MAX_OMDIRIGERINGAR && !huvudsvar; steg += 1) {
      insamling.nastaAdress = null;
      try {
        huvudsvar = await sida.goto(mal, { waitUntil: 'load', timeout: TIDSGRANS_NAVIGERING });
      } catch {
        huvudsvar = null;
      }
      if (huvudsvar) break;
      if (!insamling.nastaAdress) throw new FangstFel('navigering_nekad', 422);
      mal = insamling.nastaAdress;
    }
    if (!huvudsvar || !samma(sida.url(), ursprung)) throw new FangstFel('navigering_nekad', 422);
    // Sidan som begärdes, inte en annan sida på värden: en omdirigering till
    // inloggningen eller någon annanstans ger ingen bild som räknas som sidan.
    if (sokvag(sida.url()) !== sokvag(adress)) throw new FangstFel('fel_sida', 422);
    await sida.waitForLoadState('networkidle', { timeout: TIDSGRANS_LUGN }).catch(() => {});

    const sidhojd = await sida.evaluate(() =>
      Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0),
    );
    const hojd = Math.max(1, Math.min(Math.ceil(sidhojd), TAK.bildhojd));
    const png = await sida.screenshot({
      type: 'png',
      fullPage: true,
      clip: { x: 0, y: 0, width: vyn.bredd, height: hojd },
      animations: 'disabled',
    });
    const text = await sida.evaluate(() => (document.body ? document.body.innerText : ''));

    return {
      bild: { bredd: vyn.bredd, hojd, kapad: sidhojd > TAK.bildhojd, png: png.toString('base64') },
      text: kapa(text, TAK.text),
      status: huvudsvar.status(),
      tillstand: await kontext.storageState(),
    };
  } finally {
    await kontext.close().catch(() => {});
  }
}

/**
 * Fångar adressen bred och telefon. Kastar FangstFel med en kod; ett annat fel
 * är internt och ska inte visas med sin text.
 */
export async function fanga({
  adress,
  biljett,
  vard,
  chromium = standardChromium,
  tidsgrans = TIDSGRANS_TOTAL,
  losaIn = standardLosaIn,
}) {
  const ursprung = kontrolleraVard(vard);
  kontrolleraBiljett(biljett);
  kontrolleraAdress(adress, ursprung, biljett);

  // En gång, före webbläsaren: en biljett som värden nekar startar ingen Chromium.
  const kaka = await losaIn({ ursprung, biljett });

  const webblasare = await chromium.launch({ headless: true, args: startargument(ursprung) });
  let timer;
  const tidenUte = new Promise((_, avbryt) => {
    timer = setTimeout(() => avbryt(new FangstFel('tidsgrans', 504)), tidsgrans);
  });
  try {
    const arbete = (async () => {
      const insamling = nyInsamling();
      const vyer = {};
      let tillstand = null;
      for (const vyn of VYER) {
        vyer[vyn.vy] = await fangaVy(webblasare, vyn, { adress, ursprung, kaka, insamling, tillstand });
        tillstand = vyer[vyn.vy].tillstand;
      }
      return {
        adress,
        bilder: { bred: vyer.bred.bild, telefon: vyer.telefon.bild },
        text: vyer.bred.text,
        status: { bred: vyer.bred.status, telefon: vyer.telefon.status },
        konsolfel: insamling.konsolfel,
        svar: insamling.svar,
        nekade: insamling.nekade,
      };
    })();
    arbete.catch(() => {});
    return await Promise.race([arbete, tidenUte]);
  } finally {
    clearTimeout(timer);
    await webblasare.close().catch(() => {});
  }
}
