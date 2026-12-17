/**
 * Förhandsvisningens svar för felrapporterna och demoförfrågningarna på Admin-översikten
 * (`/forhandsvisning/crm/admin`), i adminproxyns och backendens form
 * (snajp-support/app/api/admin_plattformsarenden.py, plattformsarenden.py:adminvy):
 *
 * - `GET /api/admin/plattformsarenden` → `{ arenden }`
 * - `GET /api/admin/plattformsarenden/{id}/bild` → `{ bild }`, 404 utan bild
 * - `POST /api/admin/plattformsarenden/{id}/status` → hela ärendet med den nya händelsen.
 * - `POST /api/admin/plattformsarenden/{id}/ka/stoppa` → hela ärendet med varven, det
 *   aktuella stoppat (den kodande agenten, planen 2026-12-04 del L4).
 * - `GET /api/admin/ka/lage` och `POST /api/admin/ka/paus` → agentens paus, spärr och
 *   månadskostnad (planen 2026-12-13, uppgift 1.9), med `?agent=` för lägena och
 *   `?backend=pa` för räknaren (uppgift 5.4; se `agent`).
 *   Samma regler som backenden: 422 utan meddelande för Stäng och Fråga kunden (utom för en
 *   demoförfrågan, som får en intern händelse), och testversionen töms vid Ute och Stängd.
 *
 * Lägen i adressen: `?felrapporter=tom` (inga ärenden), `?felrapporter=fel` (listan svarar
 * 503, som när master-nyckeln saknas), `?felrapporter=sparfel` (lägesbytet svarar 503).
 * `?admin=tom` tömmer också listan, som resten av översikten.
 *
 * Den kodande agentens spår (`ka_varv`): F-057 granskas, F-056 är i sitt andra varv hos
 * kunden med en förhandsvisning, F-055 eskalerades av grinden, F-053 är löst och F-058 är
 * inte tagen. Stoppa-knappen syns i panelen för varje kundärende som inte är stängt.
 * `?sortering=spar_miljo` (eller ett annat av sorteringens skäl) låter F-058 gå till en
 * människa direkt, som sorteringen gör (uppgift 2.4).
 * `?overlamning=<skäl>` (vilket skäl som helst i `tillstand.ESKALERINGSSKAL`) lämnar F-058 till
 * en människa med överlämningskortet (uppgift 2.9), och `&granskning=ingen` eller
 * `&granskning=olast` visar kortet utan granskarens rapport.
 * `?vantar=lank` låter F-058 vänta på dig (uppgift 5.3): en ändring i backenden med en öppen
 * ändringsbegäran som en människa ska slå ihop, och länken dit. `?vantar=utan_lank` visar samma
 * rad när KA_GITHUB_REPO inte är inställt (numret utan länk). Ihopslagen går varvet till kunden
 * som förut; stängd lämnas ärendet över: `?overlamning=andringsbegaran_stangd` eller
 * `?overlamning=vantade_for_lange` visar det kortet.
 * `?sparr=kodgranskaren` låter kodgranskaren säga nej till F-058 med `sparr_utan_ifyllnad`, och
 * `?sparr=grinden` låter grinden fälla F-058 för en ny spärr utan ifyllnad bakåt (uppgift 5.6).
 *
 * Granskarens rapport och bilder (uppgift 2.6, `granskning` på ärendet, ytan.py): F-057 har en
 * rapport och två bilder, F-056 ingen granskning, F-055 en granskning som lämnade över och F-053
 * en rapport vars bilder gallrats. `?granskning=olast` låter granskningarna inte gå att läsa,
 * `?granskning=bildfel` låter bilderna svara 503. Bilderna är påhittade och visar ingen kunds sida.
 *
 * Kunskapsfilen (uppgift 5.5): `?kunskap=<läge>` ger F-056:s andra varv en kunskapsfil i det
 * läget (`vantar_manniska` med länken, `vantar_utan_lank`, `ihopslagen`, `falld` …), och
 * `?kunskapsraknare=pa|noll|trasig` står i agentens lägesrad (se `agent`).
 *
 * Kontrollen i main (uppgift 8.2b): `?main=vantar` låter F-058 vänta på din merge mot main efter
 * kundens ja, `?main=kontroll` står i kontrollen i main och `?main=ute` har gått igenom den (kundens
 * status Ute i Snajp). Kunden står i Godkänd under de två första, som hos backenden. Kortet efter en
 * kontroll som inte höll: `?overlamning=kontroll_main_foll&villkor=<villkor>` (`sett` om inget
 * anges), där villkoret är det som inte höll; `?overlamning=main_stangd`,
 * `?overlamning=main_vantade_for_lange` och `?overlamning=main_publicering_foll` (uppgift 8.2:
 * ändringsbegäran mot main gick inte att öppna) visar kortet utan kontroll.
 *
 * Slutkontrollen i kundens vy (uppgift 8.1b): `?slutkontroll=pagar` låter F-058 stå i
 * slutkontrollen efter ihopslagningen (kunden ser Rättning pågår), och `?slutkontroll=tillbaka`
 * visar varvet som slutkontrollen skickade tillbaka och nästa varv som kodar. Kortet:
 * `?overlamning=slutkontrollen_foll` (fångsten föll, kunden har inte fått något att testa) och
 * `?overlamning=slutkontrollen_hollt_inte` (felet syntes fortfarande efter tre varv).
 *
 * Starten och kodgranskningen (sömgranskningen 2026-12-17): `?overlamning=starten_avvisad` (GitHub
 * avvisade starten, ingen körning och ingen kostnad) och `?overlamning=granskningen_foll`
 * (kodgranskningens körning föll, inget utslag).
 *
 * Skuggläget (uppgift 6.1): `?skugga=<utfall>` ger F-058 ett varv i skuggläget, och ärendet står
 * kvar i Mottagen som hos backenden. `hade_publicerats`, `publiceringen_hade_fallit`,
 * `andringen_kunde_inte_lasas` och `kontrollfraga` slutar i läget skuggad med det utfallet;
 * `eskalerad` slutar med grindens skäl; `granskas` är ett skuggat varv som pågår.
 *
 * Exempel: alla namn, bolag och adresser är påhittade, märkta som exempel här och bara här.
 * Ändringarna lever i minnet tills sidan laddas om.
 */

import { KA_KUNSKAPSLAGEN } from "@/lib/admin/plattformsarenden";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const uuid = (n: number) => `00000000-0000-4000-c000-${String(n).padStart(12, "0")}`;

/** En liten skärmbild (240 x 120, png) som kundens bild. Exempel. */
const BILD =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAPAAAAB4CAIAAABD1OhwAAABZUlEQVR42u3aoQ2AMBRF0Y5TyRgMh+4QaIZgFCymqgkIHAJDQkp7kjtBc9R/DXnfpGYKnkBAS0BLQEtAC2gJaAloCWgJaAEtAS0BLQEtAS2gHzpKlj4LaAENtICWgJaAFtBAC2igBbQEtAS0gAZaQL8HHYdRt9AEGmgBDTTQQAMNNNBAAw20gAYaaKCBBtqwIqAloCWgBTTQAhpoAS0BLQEtoIEW0EALaKlF0Muc1HlAC2igBTTQAhpoAS2gne0koAU00AIaaAEtAS0BLaCBFtCGFfMH0AIaaAENtIAGGmiggQba2U4CWkADLaCBFtAS0BLQAhpoAQ20gJaAloAW0EALaKAFtAS0BLSu1in+NKAFNNBAAw000EALaKAFNNACGmiggQYaaKAFNNACGmgBDbR8TgJaQEtAS0ALaKAFNNACWqobtFRzQAtoCWgJaAloAS0BLQEtAS0BLaAloCWgJaAloNVVJ1qmXaqfyDF6AAAAAElFTkSuQmCC";

/** Granskarens två bilder av en sida, bred skärm och telefon: påhittade, utan text och utan kunddata. */
const GRANSKARBILD: Record<string, string> = {
  bred: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAtAAAAHCBAMAAAA0j+OiAAAAGFBMVEX////49/Ts6uXo5uDe29TNycF4dGxAYlRelHhWAAAG8ElEQVR42u3dMW4bRxSH8SdLShfAOYGB1CoIqBbAQgdg415VDqXKvRoeQAWB1ARY6BApDJhVCpGEUiSIyISSuMOZ5c7u79/YgMgn48Pb2dnZzzNnv0a2fFmEvJVPEAANtAANNNACNNACNNBAC9BAC9BADzsXr38b7/v5I0SZO3o/57iFKHdHyyFp0njr2b6OHr/x6TG4qRf4ziBRrKMvJ/lqPVR6/V+0MeuYdLTWURmnf74U6MvOFmvzhnZRHvSkw9U8sHQ94yO+AbSOBlqOAT174wMzjHR0laDX+1vX6l32OfgaU0MH0HJq0NMOV+sV6FVni/Vt6Jhq6J2c+c9Cia9MDsqjm6FZR4ezPuILQDfJLP3zQBds6bWhIzWNlil2lo8INAVJt2IqNZ8KnRpFnbOOk3Huqi1ojK4c9DgqkgJ0tI4WoIEGugurAv341Tq6v6DXs/Bk2MojOE3kLdBnnxNL/ECx0dCRyjn9i8MEfZZc4gzFJqCP6EstbXoHNNACNNACNNBAC9BAy+Ggl+k1ljA2AP2SXOIFxUZDx1JDRysL/y8W8Cvd9+58lKvSvOq6pUGfX2V7a3g7r7hu8end1SxbqcdRxXWj8P8zPP+ec4D7udq6xTv6Kmex9ajauqU7OmuDbLVIbXU9gvdlreMqb7l/r8Xa6upoq3fcu+Dece+4d8K9czMEWrp7DssHh1c8DKVu6Y7+6JCQrwOpa+joyxg9iTLnUdRWV0ebdQAtQA/Yvftwn9zEjXRrq8u964t7t5qWOamwtrrl3btVoUMfa6vrZmjWAbQADbQADTTQAjTQ4S14HPheMu35/6e7xvXuD/lQbXW3Ojr5bdgk7787fivD46R1t0BfJl8Ul8aFJqAnUeJV911KvbssH+lUXTdDsw6gBWigBWiggZYOgv5W6Eu11dXR7Xf0EafJv/PV54QWOWQ1rLa6W8ukq2TO737z+b5Mg9RWd2vomBZoaNmz8F/MOhM3Q6CBFqC7nfNf8tX6/Mfr37//mfee/aPSujq6L0PHZpy13E2tdYsPHXmvxa0rsba6xYeOrC1yU2/d8mP0U75/+e2i4rrx301gj9/37svCjuhv7oj+Cjp5sH5Z7gct9r2z7515tAANtAANNNACNNACNND2vQtHdDpz1r53Es6cdeZsXzKv7szZSrNz9GwVZ85Wmp2jZ4uBPh8854jfqztzttJsHx/5SUO309IewZ0526+xQ0dbvXPmbDhz1pmz3DuguXduhkBL586cTdpWNZJ2xBh2R+fgfOB+toYOaQH0XYeq6GgdLUADLdw77h337uiG/hYn2+KUe+dmWCDPOZrx3qLSCTf71NECNNBAC9BAC9BAB/cuuHfcO+6dcO/cDIEWoIGWthf+LycREf07Huq9vRvmJ+jovznH1yFxjutTdPQ+7NnykGWjkHnCb37/V4wWrXf0ZPvP3Jz3XyiNN2S5Tmjoxj92M+zjrGPSSsVR5nEg5Rsj7h33jnunobl3bobR0nnL+yo2P3Yn/zcWpnd97ejp9p+r3C2998lws4jiT4abxj9u9xG8nbPHN/Pyv2MxajiylO7of5q4d6t3714281MsKq36t0KadNm4GXrDArQAPVz37nqYWP8/KbnI4N4tM78m4t4F945752YoQANNCQtKWFDCKGGUMEoYJcysgxJ2nBIm9r3j3gX3jns3aPduOmlFCRu1oISNKGGUMEpYUMIoYUEJo4RZ+PeGBWgB2jvDKLSo3nclrEwoYYYOoIEWoIEWSlhQwihhlLCghFHChBIWlDAdLUADLXYJC7uE6WhKGCWMEhaUMEoYJczNUIAGOrwzDEoYJczQIUADDbQAbXoXlDBKGCWMEhaUMEqYWQclLChh5tFAC9BAByUsKGGUMEpYUMIoYUEJo4SZ3plHAy1Ah3eGQQmjhBk6gBaggRagKWFBCaOEUcKCEhaUMEoYJSwoYWIeDbQATQmjhAkljBIWlDBKGCWMEibm0UAL0EEJo4QFJczQAbQADTTQQgkLShgljBJGCQtKmFDCKGECNNBACyUsKGFCCaOEBSWMEkYJo4QJ0EADLUEJo4RRwgwdQAMtQAMtlLCghFHCKGFBCaOECSUsKGE6WoAGWihhQQnT0ZQwShgljBJGCaOEuRkK0EALJYwSZugQoIEGGgKgTe+CEkYJo4RRwoISRgkz66CEBSVMRwMtQAMdlLCghFHCKGFBCaOEBSWMEmZ6Zx4NtAAd3hkGJYwSZugAWoAGWoAGGmgBGmg5IegnaCPiYqGj+9LRmzG2ETctjNHGjp2RoxxoLb3T0AXH6KfBk75dtLIevXm6HTjoeUsL/xuL/h5YgAZagAZagAYaaAEaaAEaaKAFaKAFaKCBliPyF2V+NEd5Ao1QAAAAAElFTkSuQmCC",
  telefon: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMMAAAGmBAMAAAAzHy3EAAAAFVBMVEX////49/Ts6uXo5uDe29TNycF4dGx/RdFGAAAC+ElEQVR42u2dsW6jQBCGBzDpIl1e4WpLh5Takos8gBv3qfJQqdK74QGuQEptyUUeJLWB+Io4RnDYZpcZguOPxk5k9mN2h9nf+1tL8FuMj49QzA8QIED8VMREtbUoqd6Xm/2bYF8GHz5fikyLcGB8lcGJSlBJHVgfi/nX/+d9gmgnXlhGJe1RceuBGC9i0/i7HDqKQ/XrUwbL9qj2iELqrxo9VTaKud188REgm0GAAOGtac0LSBHcWSN2DDcIECAuYfUgXrifu3KKwocgy7GNxcLr5AVJC+L7EKnXyenIosh9wuhYo1CDVznrPah+pchaopgYrvU3F7R1jjkZNWpEpttqW9IWqoSCSgsCBAgQbTN5lKg2fDDtK0Q0/at77bNNo6OiqfKsVLwmjfniT6Y/BrdDzxdRZrCSPfhvD6YWbb9SQMb9y6LjS3F5qhNFfPxzsVJHnVqIW5BRPw1xKjGVkjY//rlc69ZbMdwgLm2+eHJvYPviFMWNxzXeuHXUo08/PJJRIED0RLz4tOBWQLYehK1jGXxmuK8C8WbR9mzoKMq5gSzYDD7cb+phTGYNRKnNqFbVKovEam1whwsDAgQI/Av8C/wLwb/Av8C/IKME/0LwL0AwX+BfkFEgQOBfMNyCfyH4F/gX+BcUEBAgQIAAAUJwJ3EncSdxJ6lRVFoR6bxdk5vlGvoZqbGFxyrelisZBeKbnGLxNo5DPzs4vzqnuB7FfQf92C+KSDpvTe+LOCWck4u5L071t9JYlN13+fbOqDVlsFNH3as1uz6GWDMlgUCZo8xJWhAoc5Q5yhxlThlEmYMAgTJHmYNAmaPMUeYoc5Q5yhxlDgJljjInaUGgzFHmKHOUOcocZQ4CBMocZT6CjFo6nRcvOz9zNvQjiMNzscP+G8ydS7qw9/5yZ++d0CyIw2UPl7S/LNoOuLtBgDiDeLdoezf4g84t2k7rUaT6hLwx3LlZENVYqK+wrP6XBytuPWEXLGEXLHbBYhcsCggIECBAgGg7/gEa3tc1YY65qAAAAABJRU5ErkJggg=="
};

type Handelse = { tid: string; typ: string; status: string | null; meddelande: string | null; synlig_for_kund: boolean; aktor: string | null };
type Arende = Record<string, unknown> & {
  id: string;
  status: string;
  testversion_url: string | null;
  updated_at: string;
  demoforfragan: boolean;
  stoppat_utskick?: boolean;
  handelser: Handelse[];
};

const skapad = (timmar: number): Handelse => ({ tid: iso(timmar), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: true, aktor: "kund" });
const byte = (timmar: number, status: string, meddelande: string | null): Handelse => ({ tid: iso(timmar), typ: "status", status, meddelande, synlig_for_kund: true, aktor: "plattformsadmin" });

function rapport(
  nr: number,
  status: string,
  timmar: number,
  falt: { namn: string; slug: string; sida: string; gjorde: string; hande: string; vantade: string; vy?: string; roll?: string; bild?: boolean; besok?: boolean; test?: string | null },
  handelser: Handelse[] = [skapad(timmar)]
): Arende {
  return {
    id: uuid(nr),
    nummer: `F-0${nr}`,
    status,
    sida: falt.sida,
    gjorde: falt.gjorde,
    created_at: iso(timmar),
    updated_at: handelser.length > 1 ? handelser[handelser.length - 1].tid : iso(timmar),
    vantar_pa_kund: status === "behover_mer" || status === "redo_att_testa",
    testversion_url: falt.test ?? null,
    rapportor_user_id: `00000000-0000-4000-d000-0000000000${nr}`,
    rapportor_namn: falt.namn,
    kund_workspace_id: `00000000-0000-4000-e000-0000000000${nr}`,
    kund_tenant_slug: falt.slug,
    vy: falt.vy ?? "egen",
    roll: falt.roll ?? "owner",
    besok_av_admin: falt.besok ?? false,
    hande: falt.hande,
    vantade: falt.vantade,
    har_bild: falt.bild ?? false,
    demoforfragan: false,
    kalla: "kund",
    ka_varv: [],
    handelser
  };
}

/** Ett varv i backendens form (plattformsarenden.py: kavy_admin). Exempel. */
function varv(n: number, lage: string, timmar: number, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    varv: n,
    slag: "rattning",
    lage,
    granskarvarv: 0,
    gren: `ka/F-0xx-v${n}`,
    andringsbegaran: null,
    version: null,
    grind: null,
    granskare: null,
    bilder: 0,
    har_underlag: true,
    forhandsvisning_url: null,
    eskalering: null,
    kostnad_ore: 0,
    forsok: 0,
    created_at: iso(timmar + 1),
    updated_at: iso(timmar),
    ...extra
  };
}

const GRIND_OK = { godkand: true, brister: [] };

/** En demoförfrågan i backendens form (demoforfragan.py: `hande` med fälten överst). */
function demo(nr: number, status: string, timmar: number, f: { namn: string; foretag: string; epost: string; tid: string; vad: string }, handelser?: Handelse[]): Arende {
  const hande = [
    `Namn: ${f.namn}`,
    `Företag: ${f.foretag}`,
    `E-post: ${f.epost}`,
    `Tid som passar: ${f.tid}`,
    "Från sidan: /boka-demo",
    "",
    "Vad de vill titta på:",
    `  ${f.vad}`,
    "",
    "Förfrågan är också sparad i demo_requests. Svara besökaren från Snajps inkorg och stäng ärendet."
  ].join("\n");
  return {
    ...rapport(nr, status, timmar, {
      namn: "Demoformuläret",
      slug: "snajp-plattformen",
      sida: "/boka-demo",
      gjorde: "Bokade en demo",
      hande,
      vantade: "Att någon på Snajp hör av sig och bokar en tid.",
      vy: "system",
      roll: "system"
    }),
    demoforfragan: true,
    kalla: "system",
    handelser: handelser ?? [{ tid: iso(timmar), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" }]
  };
}

/** Kravens rubriker så som backenden skickar dem (snajp-support/app/leads/beredskap.py, KRAV). */
const KRAVRUBRIK: Record<string, { sv: string; en: string }> = {
  mejlval: { sv: "Hur ni skickar mejl", en: "How you send email" },
  policylank: { sv: "Länk till er integritetspolicy", en: "Link to your privacy policy" },
  svarsvag: { sv: "Vart svaren går", en: "Where replies go" }
};

/**
 * Ett stoppat utskick i backendens form (leads/stoppat_utskick.py, P4): ett ärende per kund och
 * krav med räknarna (`stopp`), aldrig mottagaren.
 */
function stopp(
  nr: number,
  status: string,
  timmar: number,
  krav: string,
  slug: string,
  handelser?: Handelse[],
  rakning: { antal: number; dygn: number } = { antal: 1, dygn: 1 }
): Arende {
  const forst = iso(timmar).slice(0, 10);
  const senast = (handelser?.length ? handelser[handelser.length - 1].tid : iso(timmar)).slice(0, 10);
  return {
    ...rapport(nr, status, timmar, {
      namn: "Snajp, utskicken",
      slug,
      sida: krav === "fot" ? "/dashboard" : `/dashboard/installningar/${krav === "policylank" ? "foretaget" : "mejl"}`,
      gjorde: `Utskicken stoppas av kravet ${krav}.`,
      hande: `Kundens utskick stoppas av kravet ${krav}. Ärendet räknar stoppen och dygnen och stängs av sig självt när kravet är uppfyllt. Mottagare, ämne och mejltext står med flit inte här.`,
      vantade: "Att kundens utskick går.",
      vy: "stoppat_utskick",
      roll: "system"
    }),
    stoppat_utskick: true,
    stopp: { krav, rubrik: KRAVRUBRIK[krav] ?? null, antal: rakning.antal, dygn: rakning.dygn, forst, senast },
    kalla: "system",
    handelser: handelser ?? [{ tid: iso(timmar), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" }]
  };
}

function startlista(): Arende[] {
  return [
    rapport(58, "mottagen", 3, {
      namn: "Kim Exempel",
      slug: "exempelbolaget",
      sida: "/dashboard/leads/alla",
      gjorde: "Öppnade ett lead i listan och tryckte på Utkast.",
      hande: "Panelen öppnades men utkastet var tomt.\nEfter en omladdning syntes det.",
      vantade: "Att utkastet skulle synas direkt.",
      bild: true
    }),
    rapport(
      57,
      "undersoks",
      26,
      { namn: "Alex Prov", slug: "provhandeln", sida: "/dashboard/support/arenden", gjorde: "Sökte efter ett ärende på kundens namn.", hande: "Sökningen gav inga träffar fast ärendet fanns.", vantade: "Att ärendet skulle hittas." },
      [skapad(26), byte(20, "undersoks", "Tack, vi tittar på sökningen.")]
    ),
    rapport(
      56,
      "redo_att_testa",
      70,
      {
        namn: "Robin Låtsas",
        slug: "latsasbygg",
        sida: "/dashboard/leads/korningar",
        gjorde: "Startade en körning med tio leads.",
        hande: "Förloppet stod still på 0 av 10 i en timme.",
        vantade: "Att förloppet skulle röra sig.",
        test: "https://test-56.exempel.test/dashboard/leads/korningar"
      },
      [skapad(70), byte(60, "undersoks", null), byte(30, "rattning_pagar", null), byte(6, "redo_att_testa", "Rättningen finns i testversionen. Pröva gärna.")]
    ),
    rapport(
      55,
      "behover_mer",
      96,
      { namn: "Sam Skiss", slug: "skissforetaget", sida: "/dashboard/kvitton", gjorde: "Laddade upp ett kvitto.", hande: "Det stod att filen inte gick att läsa.", vantade: "Att kvittot skulle läsas in." },
      [skapad(96), byte(80, "behover_mer", "Vilket filformat hade kvittot?")]
    ),
    rapport(
      54,
      "rattning_pagar",
      120,
      {
        namn: "Plattformsadmin",
        slug: "fiktiva-fastigheter",
        sida: "/dashboard/installningar/iris",
        gjorde: "Sparade målgruppen under ett kundbesök.",
        hande: "Sparat stod kvar, men orten försvann efter omladdning.",
        vantade: "Att orten skulle sparas.",
        vy: "kund",
        besok: true
      },
      [skapad(120), byte(110, "undersoks", null), byte(100, "rattning_pagar", null)]
    ),
    rapport(
      53,
      "kund_godkand",
      150,
      { namn: "Kim Exempel", slug: "exempelbolaget", sida: "/dashboard/oversikt", gjorde: "Bytte språk till engelska.", hande: "Två rubriker stod kvar på svenska.", vantade: "Att allt skulle bytas." },
      [skapad(150), byte(140, "redo_att_testa", "Testa gärna i testversionen."), { tid: iso(130), typ: "utslag", status: "kund_godkand", meddelande: "Ser bra ut nu.", synlig_for_kund: true, aktor: "kund" }]
    ),
    rapport(
      50,
      "i_main",
      400,
      { namn: "Alex Prov", slug: "provhandeln", sida: "/dashboard/support", gjorde: "Öppnade Support-översikten.", hande: "Diagrammet visade fel vecka.", vantade: "Att veckan skulle stämma." },
      [skapad(400), byte(380, "i_main", "Rättningen är ute i Snajp.")]
    ),
    rapport(
      49,
      "stangd",
      500,
      { namn: "Sam Skiss", slug: "skissforetaget", sida: "/dashboard/bolag", gjorde: "Importerade en fil.", hande: "Importen tog lång tid.", vantade: "Att den skulle gå fortare." },
      [skapad(500), byte(480, "stangd", "Importen gör vad den ska: stora filer tar några minuter, och förloppet syns.")]
    ),
    stopp(62, "mottagen", 2, "mejlval", "exempelbolaget", undefined, { antal: 4, dygn: 1 }),
    stopp(
      61,
      "mottagen",
      50,
      "policylank",
      "provhandeln",
      [
        { tid: iso(50), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(26), typ: "stoppat_utskick", status: "mottagen", meddelande: "Utskicken stoppades igen.", synlig_for_kund: false, aktor: "system" },
        { tid: iso(4), typ: "stoppat_utskick", status: "mottagen", meddelande: "Utskicken stoppades igen.", synlig_for_kund: false, aktor: "system" }
      ],
      { antal: 17, dygn: 3 }
    ),
    stopp(47, "stangd", 40, "svarsvag", "skissforetaget", [
      { tid: iso(40), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
      { tid: iso(38), typ: "status", status: "stangd", meddelande: "Kravet är uppfyllt: ärendet stängdes av sig självt.", synlig_for_kund: false, aktor: "system" }
    ]),
    demo(60, "mottagen", 1, { namn: "Robin Exempel", foretag: "Exempelverkstaden AB", epost: "robin@exempelverkstaden.test", tid: "Tisdag förmiddag", vad: "Hur supportagenten svarar på mejl." }),
    demo(
      59,
      "undersoks",
      30,
      { namn: "Kim Påhitt", foretag: "Mockupmedia AB", epost: "kim@mockupmedia.test", tid: "(inte angivet)", vad: "Leads i Norrland." },
      [
        { tid: iso(30), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(28), typ: "status", status: "undersoks", meddelande: "Mejlat och föreslagit torsdag.", synlig_for_kund: false, aktor: "plattformsadmin" }
      ]
    ),
    demo(
      48,
      "stangd",
      300,
      { namn: "Alex Låtsas", foretag: "Påhittade Partners HB", epost: "alex@pahittade.test", tid: "Fredag", vad: "Kvitton." },
      [
        { tid: iso(300), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(290), typ: "status", status: "stangd", meddelande: "Ingen kund får meddelandet: besökaren kontaktas på den e-postadress som står i ärendet.", synlig_for_kund: false, aktor: "plattformsadmin" }
      ]
    )
  ];
}

/** Skuggans utfall för ändringen i exemplen: två filer, bara koder och tal. */
const SKUGGANS_FORM = { profil: "granssnitt", filer: 2, tillagda: 14, borttagna: 3, vyer: ["kampanjer"], bilder: 4, granskarvarv: 0, kostnad_ore: 4100, forsok: 0, kunskapsfil: false, kraver_manniskans_merge: false };

/** F-058 i skuggläget (`?skugga=<utfall>`, uppgift 6.1), ett varv per utfall. */
const SKUGGANS_EXEMPEL: Record<string, () => Record<string, unknown>> = {
  hade_publicerats: () =>
    varv(1, "skuggad", 2, { gren: "ka/F-058-v1", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 4100, skugga: true, skuggans_utfall: { utfall: "hade_publicerats", brister: 0, ...SKUGGANS_FORM } }),
  publiceringen_hade_fallit: () =>
    varv(1, "skuggad", 2, { gren: "ka/F-058-v1", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 4100, skugga: true, skuggans_utfall: { utfall: "publiceringen_hade_fallit", skal: "grinden", brister: 1, ...SKUGGANS_FORM } }),
  andringen_kunde_inte_lasas: () =>
    varv(1, "skuggad", 2, { gren: "ka/F-058-v1", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 4100, skugga: true, skuggans_utfall: { utfall: "andringen_kunde_inte_lasas", profil: "granssnitt", vyer: ["kampanjer"], bilder: 4, granskarvarv: 0, kostnad_ore: 4100, forsok: 0, kraver_manniskans_merge: false } }),
  kontrollfraga: () => varv(1, "skuggad", 1, { gren: null, har_underlag: false, skugga: true, skuggans_utfall: { utfall: "kontrollfraga" } }),
  eskalerad: () =>
    varv(1, "eskalerad", 2, {
      eskalering: "grinden_fallde",
      kostnad_ore: 2600,
      grind: { godkand: false, brister: [{ regel: "kundens ord", var: "components/crm/app/kampanjer/Lista.tsx:12" }] },
      skugga: true,
      skuggans_utfall: { utfall: "eskalerad", skal: "grinden_fallde", granskarvarv: 0, kostnad_ore: 2600, forsok: 0 }
    }),
  granskas: () => varv(1, "granskas", 1, { gren: "ka/F-058-v1", grind: GRIND_OK, kostnad_ore: 3000, skugga: true, skuggans_utfall: null })
};

/** Den kodande agentens spår på exemplen (se rubriken). */
function medVarv(arenden: Arende[]): Arende[] {
  const spar: Record<string, Record<string, unknown>[]> = {
    // F-057: en körning dog och räknades med hela taket (150 kr), den andra kostade 42 kr.
    [uuid(57)]: [varv(1, "granskas", 18, { andringsbegaran: 412, version: "a1b2c3d", grind: GRIND_OK, forsok: 1, kostnad_ore: 19200 })],
    [uuid(56)]: [
      varv(1, "nytt_varv", 40, { andringsbegaran: 398, version: "9f8e7d6", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, forhandsvisning_url: "https://forhand-56-1.exempel.test", kostnad_ore: 6100 }),
      varv(2, "hos_kunden", 6, { andringsbegaran: 405, version: "5c4b3a2", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, forhandsvisning_url: "https://forhand-56-2.exempel.test", granskarvarv: 1, kostnad_ore: 3800 })
    ],
    [uuid(55)]: [
      varv(1, "eskalerad", 80, {
        andringsbegaran: 377,
        version: "1a2b3c4",
        eskalering: "grinden_fallde",
        kostnad_ore: 5200,
        grind: { godkand: false, brister: [{ regel: "spärrad fil", var: "lib/auth.ts" }, { regel: "nytt beroende", var: "components/crm/app/kvitton/Lista.tsx:4" }] }
      })
    ],
    [uuid(53)]: [varv(1, "lost", 130, { andringsbegaran: 350, version: "0f0e0d0", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 2900 })]
  };
  // Sorteringen (planen 2026-12-13, uppgift 2.4): `?sortering=<kod>` låter F-058 gå till en
  // människa direkt, med ett varv utan underlag som eskalerats med sorteringens skäl, och
  // ärendet i Undersöks, som backenden gör.
  const sok = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
  const sortering = sok.get("sortering");
  const sorterat = sortering && SORTERINGENS_SKAL.includes(sortering);
  if (sorterat) spar[uuid(58)] = [varv(1, "eskalerad", 1, { gren: null, har_underlag: false, eskalering: sortering })];
  // Överlämningskortet (uppgift 2.9): `?overlamning=<skäl>` lämnar F-058 till en människa med det skälet.
  const ov = sok.get("overlamning");
  const overlamnat = ov && ov in NASTA_STEG ? overlamning(ov, sok.get("granskning"), sok.get("skal"), sok.get("villkor")) : null;
  if (overlamnat) spar[uuid(58)] = overlamnat.varv;
  // Kontrollen i main (uppgift 8.2b): `?main=vantar|kontroll|ute` efter kundens ja på F-058.
  const main = sok.get("main");
  const mainlage = main === "vantar" ? "vantar_main" : main === "kontroll" ? "kontroll_main" : main === "ute" ? "lost" : null;
  if (mainlage) {
    spar[uuid(58)] = [
      varv(1, mainlage, main === "ute" ? 0.2 : 2, {
        andringsbegaran: 452,
        version: "d7e8f90",
        grind: GRIND_OK,
        granskare: { beslut: "ja", skal: [] },
        bilder: 2,
        kostnad_ore: 2800,
        ...(main === "ute"
          ? { main_kontroll: { driftsatt: true, sett: true, las: true, andra_kunder: true, svaret: true, kunskapen: true, delas_av: 1, utfall: "ja" } }
          : {})
      })
    ];
  }
  // Slutkontrollen i kundens vy (uppgift 8.1b): `?slutkontroll=pagar|tillbaka` på F-058.
  const slut = sok.get("slutkontroll");
  const slutlage = slut === "pagar" || slut === "tillbaka" ? slut : null;
  if (slutlage === "pagar") {
    spar[uuid(58)] = [
      varv(1, "slutkontroll", 0.3, { andringsbegaran: 455, version: "5a6b7c8", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 2700 })
    ];
  } else if (slutlage === "tillbaka") {
    spar[uuid(58)] = [
      varv(1, "nytt_varv", 2, { andringsbegaran: 455, version: "5a6b7c8", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 2700 }),
      varv(2, "kodar", 0.5, { kostnad_ore: 800 })
    ];
  }
  // Backendspåret (uppgift 5.3): `?vantar=lank` eller `?vantar=utan_lank`.
  const vantar = sok.get("vantar");
  const vantas = vantar === "lank" || vantar === "utan_lank";
  if (vantas) {
    spar[uuid(58)] = [
      varv(1, "vantar_manniska", 3, {
        andringsbegaran: 446,
        andringsbegaran_url: vantar === "lank" ? "https://github.com/exempel-org/exempel-repo/pull/446" : null,
        version: "b4c5d6e",
        grind: { ...GRIND_OK, profil: "backend", utan_bilder: true },
        granskare: { beslut: "ja", skal: [], prov_forst: "faller_forst" },
        forhandsvisning_url: "https://forhand-58-1.exempel.test",
        kostnad_ore: 3300
      })
    ];
  }
  // En ny spärr fylls i bakåt (uppgift 5.6): `?sparr=kodgranskaren` låter kodgranskaren säga nej
  // till F-058:s ändring med koden `sparr_utan_ifyllnad`, och agenten kodar om; `?sparr=grinden`
  // låter grindens egen kontroll fälla ändringen, så att varvet lämnas över.
  const sparr = sok.get("sparr");
  if (sparr === "kodgranskaren") {
    spar[uuid(58)] = [
      varv(1, "nytt_varv", 4, {
        grind: { ...GRIND_OK, profil: "backend", utan_bilder: true },
        granskare: { beslut: "nej", skal: ["sparr_utan_ifyllnad"], prov_forst: "faller_forst" },
        granskarvarv: 1,
        kostnad_ore: 3100
      }),
      varv(2, "kodar", 1, { kostnad_ore: 900 })
    ];
  } else if (sparr === "grinden") {
    spar[uuid(58)] = [
      varv(1, "eskalerad", 2, {
        eskalering: "grinden_fallde",
        kostnad_ore: 2700,
        grind: { godkand: false, profil: "backend", brister: [{ regel: "spärr utan ifyllnad", var: "snajp-support/app/leads/beredskap.py:84" }] }
      })
    ];
  }
  // Skuggläget (uppgift 6.1): `?skugga=<utfall>` ger F-058 ett skuggat varv. Ärendets status rörs inte.
  const skugga = sok.get("skugga");
  if (skugga && SKUGGANS_EXEMPEL[skugga]) spar[uuid(58)] = [SKUGGANS_EXEMPEL[skugga]()];
  // Kunskapsfilen (uppgift 5.5): `?kunskap=<läge>` (vilket läge som helst i KA_KUNSKAPSLAGEN) ger
  // F-056:s andra varv en kunskapsfil i det läget, med ändringsbegäran #406 från publiceringen och
  // framåt. `?kunskap=vantar_utan_lank` visar väntan när KA_GITHUB_REPO inte är inställt.
  const kunskap = sok.get("kunskap");
  const kunskapslage = kunskap === "vantar_utan_lank" ? "vantar_manniska" : kunskap;
  if (kunskapslage && (KA_KUNSKAPSLAGEN as readonly string[]).includes(kunskapslage)) {
    const publicerad = ["vantar_manniska", "ihopslagen", "stangd"].includes(kunskapslage);
    const sista = spar[uuid(56)][spar[uuid(56)].length - 1];
    sista.kunskap = {
      lage: kunskapslage,
      andringsbegaran: publicerad ? 406 : null,
      andringsbegaran_url: publicerad && kunskap !== "vantar_utan_lank" ? "https://github.com/exempel-org/exempel-repo/pull/406" : null
    };
  }
  return arenden.map((x) => {
    const med = spar[x.id] ? { ...x, ka_varv: spar[x.id] } : x;
    if (slutlage && x.id === uuid(58)) {
      // Kunden ser Rättning pågår under slutkontrollen och när den skickat tillbaka.
      return { ...med, status: "rattning_pagar", handelser: [...med.handelser, { tid: iso(3), typ: "status", status: "rattning_pagar", meddelande: null, synlig_for_kund: true, aktor: "system" }] };
    }
    if (vantas && x.id === uuid(58)) {
      return { ...med, status: "rattning_pagar", handelser: [...med.handelser, { tid: iso(3), typ: "status", status: "rattning_pagar", meddelande: null, synlig_for_kund: true, aktor: "system" }] };
    }
    if (mainlage && x.id === uuid(58)) {
      const kundens: Handelse[] = [
        { tid: iso(30), typ: "status", status: "redo_att_testa", meddelande: null, synlig_for_kund: true, aktor: "system" },
        { tid: iso(6), typ: "utslag", status: "kund_godkand", meddelande: null, synlig_for_kund: true, aktor: "kund" },
        { tid: iso(5.9), typ: "status", status: "i_development", meddelande: null, synlig_for_kund: true, aktor: "system" },
        ...(main === "ute" ? [{ tid: iso(0.2), typ: "status", status: "i_main", meddelande: null, synlig_for_kund: true, aktor: "system" } as Handelse] : [])
      ];
      return { ...med, status: main === "ute" ? "i_main" : "i_development", handelser: [...med.handelser, ...kundens] };
    }
    if (overlamnat && x.id === uuid(58)) {
      // Efter kundens ja (uppgift 8.2b) står kunden kvar i Godkänd: rättningen ligger i development.
      const status = MAINS_SKAL.includes(String(ov)) ? "i_development" : "undersoks";
      return { ...med, status, overlamning: overlamnat.kort, handelser: [...med.handelser, ...overlamnat.handelser] };
    }
    // Ett ifyllt fält räcker i rutan: `?ettfalt=1` ger F-058 bara "Vad som hände".
    if (sok.get("ettfalt") && x.id === uuid(58)) return { ...med, gjorde: "", vantade: "" };
    return sorterat && x.id === uuid(58) ? { ...med, status: "undersoks" } : med;
  });
}

/**
 * Överlämningskortet (planen 2026-12-13, uppgift 2.9) i backendens form
 * (snajp-support/app/ka/overlamning.py: kort). Lägen i adressen: `?overlamning=<skäl>` med
 * vilket skäl som helst i `NASTA_STEG`, och `&granskning=ingen` (sidan inte granskad) eller
 * `&granskning=olast` (granskningen gick inte att läsa). Med `?overlamning=granskartaket` väljer
 * `&skal=<kod>` kodgranskarens skäl för nejet (förval `fel_lage`), till exempel
 * `prov_faller_inte_forst` (uppgift 5.2). Exempel.
 */
const NASTA_STEG: Record<string, string> = {
  underlaget_bar_personuppgifter: "ta_rattningen",
  kodningen_foll: "ta_rattningen",
  grinden_fallde: "ta_rattningen",
  granskartaket: "ta_rattningen",
  forhandsvisningen_foll: "ta_rattningen",
  mergen_foll: "los_konflikten",
  kundtaket: "fraga_kunden",
  aterstalld: "las_kundens_svar",
  alltid_eskaleras: "las_sjalv",
  kraver_backenden: "ta_rattningen",
  tidsgransen: "ta_rattningen",
  taket: "ta_rattningen",
  utanfor_uppdraget: "ta_rattningen",
  kunde_inte_aterskapa: "fraga_kunden",
  styrforsok: "las_sjalv",
  publiceringen_foll: "ta_rattningen",
  spar_sakerhet: "las_sjalv",
  spar_data: "data",
  spar_miljo: "miljon",
  spar_beslut: "beslut",
  spar_oklart: "valj_spar",
  spar_svar: "svara_kunden",
  samma_lage: "systemarendet",
  andringsbegaran_stangd: "ta_rattningen",
  vantade_for_lange: "ta_rattningen",
  main_stangd: "ta_rattningen",
  main_vantade_for_lange: "ta_rattningen",
  kontroll_main_foll: "ta_rattningen",
  main_publicering_foll: "ta_rattningen",
  slutkontrollen_foll: "ta_rattningen",
  slutkontrollen_hollt_inte: "ta_rattningen",
  starten_avvisad: "ta_rattningen",
  granskningen_foll: "ta_rattningen"
};
const KRAVER_JA: Record<string, string> = { spar_miljo: "fraga_miljo", spar_data: "fraga_data", spar_beslut: "fraga_beslut" };
const REGLER: Record<string, string> = {
  foretagsnamn: "lag",
  fot: "lag",
  policylank: "lag_och_snajps_val",
  mejlval: "snajps_val",
  avsandare: "snajps_val",
  svarsvag: "snajps_val",
  testlage: "snajps_val"
};
/** Skälen sorteringen ger (uppgift 2.4 och 2.5): varvet har inget underlag och bär sorteringens bedömning. */
const SORTERADE: Record<string, { spar: string[]; kategori: string; lage?: Record<string, unknown>; delas_av?: number; ror?: string[] }> = {
  spar_sakerhet: { spar: ["rattning", "sakerhet"], kategori: "granssnitt", ror: ["behorighet"], lage: { behorighet: "skiljer" } },
  spar_data: { spar: ["data"], kategori: "data", lage: { sparr_utan_ifyllnad: true } },
  spar_miljo: { spar: ["rattning", "miljo"], kategori: "miljo", lage: { las: { LEADS_AUTOPILOT: "av" }, konto: "kund" } },
  spar_beslut: { spar: ["rattning", "beslut"], kategori: "beslut" },
  spar_oklart: { spar: [], kategori: "oklart" },
  spar_svar: { spar: ["svar", "kundens_atgard"], kategori: "kundens_atgard", lage: { ko_sparrar: ["policylank", "mejlval"], konto: "kund" } },
  kraver_backenden: { spar: ["backend"], kategori: "backend" },
  alltid_eskaleras: { spar: ["rattning"], kategori: "betalning" },
  samma_lage: { spar: ["rattning", "miljo"], kategori: "granssnitt", lage: { las: { LEADS_AUTOPILOT: "av" }, kunde_inte_lasas: ["tidigare"] }, delas_av: 3 }
};
/** Skäl där agenten aldrig hann koda: underlaget stoppade det först. */
const FORE_KODNINGEN = ["underlaget_bar_personuppgifter", "styrforsok"];

/** Skälen efter kundens ja (uppgift 8.2b): kunden står kvar i Godkänd. */
const MAINS_SKAL = ["main_stangd", "main_vantade_for_lange", "kontroll_main_foll", "main_publicering_foll"];
/** Slutkontrollens skäl (uppgift 8.1b): rättningen ligger i development, kunden fick inget att testa. */
const SLUTKONTROLLENS_SKAL = ["slutkontrollen_foll", "slutkontrollen_hollt_inte"];
/** Kontrollens villkor (snajp-support/app/ka/kontroll_main.py: VILLKOR), för `&villkor=`. */
const MAINS_VILLKOR = ["driftsatt", "sett", "las", "andra_kunder", "svaret", "kunskapen"];

function overlamning(
  skal: string,
  granskning: string | null,
  nejSkal: string | null = null,
  villkorIn: string | null = null
): { varv: Record<string, unknown>[]; kort: Record<string, unknown>; handelser: Handelse[] } {
  // Kontrollen i main (uppgift 8.2b): villkoret som inte höll, och hela kontrollens utfall.
  const villkor = villkorIn && MAINS_VILLKOR.includes(villkorIn) ? villkorIn : "sett";
  const kontroll: Record<string, boolean | number | string> | null =
    skal === "kontroll_main_foll"
      ? {
          ...Object.fromEntries(MAINS_VILLKOR.map((v) => [v, v !== villkor && !(villkor === "driftsatt" && v === "sett")])),
          delas_av: villkor === "andra_kunder" ? 3 : 1,
          utfall: "nej"
        }
      : null;
  const kodNej = nejSkal && /^[a-z_]{1,40}$/.test(nejSkal) ? nejSkal : "fel_lage";
  const sorterad = SORTERADE[skal];
  const bedomning = sorterad
    ? {
        spar: sorterad.spar,
        skal: skal === "samma_lage" ? null : skal,
        manniska: true,
        arende_till_snajp: (sorterad.delas_av ?? 1) >= 2 || skal === "spar_beslut",
        arendeslag: skal === "spar_svar" ? "mejlen_gar_inte" : null,
        las_forst: skal === "spar_svar" ? ["ko_sparrar", "godkanda", "mejlval", "las", "testlage"] : [],
        delas_av: sorterad.delas_av ?? 1,
        systemarende: skal === "samma_lage" ? "F-099" : null,
        lage: sorterad.lage ?? {}
      }
    : null;
  // Varven: ett sorterat ärende har ett varv utan underlag; agentens skäl har körningar bakom sig.
  let varven: Record<string, unknown>[];
  let rad: { kodningar: number; grind: string | null; granskare: string | null; skal: string[]; granskarvarv: number; bilder: number; hos_kunden: number; varv: number };
  if (sorterad || FORE_KODNINGEN.includes(skal)) {
    varven = [varv(1, "eskalerad", 1, { gren: null, har_underlag: false, eskalering: skal })];
    rad = { kodningar: 0, grind: null, granskare: null, skal: [], granskarvarv: 0, bilder: 0, hos_kunden: 0, varv: 1 };
  } else if (skal === "kundtaket") {
    varven = [
      varv(1, "nytt_varv", 50, { andringsbegaran: 420, version: "aa11bb2", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 4100 }),
      varv(2, "nytt_varv", 26, { andringsbegaran: 424, version: "cc33dd4", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 3900 }),
      varv(3, "eskalerad", 1, { andringsbegaran: 431, version: "ee55ff6", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, eskalering: skal, kostnad_ore: 3600 })
    ];
    rad = { kodningar: 3, grind: "godkand", granskare: "ja", skal: [], granskarvarv: 0, bilder: 12, hos_kunden: 3, varv: 3 };
  } else if (MAINS_SKAL.includes(skal)) {
    // Efter kundens ja: varvet var hos kunden och lämnades över i vantar_main eller kontroll_main.
    varven = [
      varv(1, "eskalerad", 1, {
        andringsbegaran: 452,
        version: "d7e8f90",
        grind: GRIND_OK,
        granskare: { beslut: "ja", skal: [] },
        bilder: 2,
        eskalering: skal,
        kostnad_ore: 2800,
        ...(kontroll ? { main_kontroll: kontroll } : {})
      })
    ];
    rad = { kodningar: 1, grind: "godkand", granskare: "ja", skal: [], granskarvarv: 0, bilder: 2, hos_kunden: 1, varv: 1 };
  } else if (skal === "slutkontrollen_foll") {
    // Slutkontrollen (uppgift 8.1b): rättningen slogs ihop, men granskaren kunde inte se sidan.
    varven = [
      varv(1, "eskalerad", 1, {
        andringsbegaran: 455,
        version: "5a6b7c8",
        grind: GRIND_OK,
        granskare: { beslut: "ja", skal: [] },
        bilder: 2,
        eskalering: skal,
        kostnad_ore: 2700
      })
    ];
    rad = { kodningar: 1, grind: "godkand", granskare: "ja", skal: [], granskarvarv: 0, bilder: 2, hos_kunden: 0, varv: 1 };
  } else if (skal === "slutkontrollen_hollt_inte") {
    // Tre varv som slutkontrollen skickade tillbaka: inget av dem nådde kunden.
    varven = [
      varv(1, "nytt_varv", 40, { andringsbegaran: 456, version: "6b7c8d9", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 3200 }),
      varv(2, "nytt_varv", 20, { andringsbegaran: 459, version: "7c8d9e0", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 3000 }),
      varv(3, "eskalerad", 1, { andringsbegaran: 463, version: "8d9e0f1", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, eskalering: skal, kostnad_ore: 2900 })
    ];
    rad = { kodningar: 3, grind: "godkand", granskare: "ja", skal: [], granskarvarv: 0, bilder: 6, hos_kunden: 0, varv: 3 };
  } else if (skal === "aterstalld") {
    varven = [
      varv(1, "aterstalls", 30, { andringsbegaran: 433, version: "1122aab", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, kostnad_ore: 4400 }),
      varv(2, "aterstalld", 1, { slag: "aterstallning", gren: null, har_underlag: false, eskalering: skal })
    ];
    rad = { kodningar: 1, grind: "godkand", granskare: "ja", skal: [], granskarvarv: 0, bilder: 4, hos_kunden: 1, varv: 1 };
  } else {
    const nej = skal === "granskartaket";
    const grind = skal === "grinden_fallde" ? { godkand: false, brister: [{ regel: "spärrad fil", var: "lib/auth.ts" }] } : skal === "kodningen_foll" || skal === "tidsgransen" || skal === "taket" || skal === "starten_avvisad" ? null : GRIND_OK;
    varven = [
      varv(1, "eskalerad", 1, {
        andringsbegaran: skal === "mergen_foll" ? 440 : skal === "andringsbegaran_stangd" || skal === "vantade_for_lange" ? 446 : null,
        grind,
        granskare: nej ? { beslut: "nej", skal: [kodNej] } : grind?.godkand && skal !== "utanfor_uppdraget" && skal !== "kunde_inte_aterskapa" && skal !== "granskningen_foll" ? { beslut: "ja", skal: [] } : null,
        granskarvarv: nej ? 2 : 0,
        bilder: nej ? 3 : grind?.godkand && skal !== "granskningen_foll" ? 2 : 0,
        forsok: skal === "kodningen_foll" ? 1 : 0,
        eskalering: skal,
        kostnad_ore: skal === "taket" ? 15000 : skal === "starten_avvisad" ? 0 : 2600
      })
    ];
    const granskaren = varven[0].granskare as { beslut: string; skal: string[] } | null;
    rad = {
      kodningar: skal === "kodningen_foll" ? 2 : skal === "starten_avvisad" ? 0 : 1,
      grind: grind ? (grind.godkand ? "godkand" : "fallen") : null,
      granskare: granskaren?.beslut ?? null,
      skal: granskaren?.skal ?? [],
      granskarvarv: nej ? 2 : 0,
      bilder: Number(varven[0].bilder),
      hos_kunden: 0,
      varv: 1
    };
  }
  const handelser: Handelse[] = [];
  // "Fortfarande": en tidigare rättning nådde main, och kunden ser felet igen.
  if (skal === "kunde_inte_aterskapa") handelser.push({ tid: iso(2.5), typ: "status", status: "i_main", meddelande: "Rättningen är ute i Snajp.", synlig_for_kund: true, aktor: "plattformsadmin" });
  handelser.push({
    tid: iso(1),
    typ: "status",
    status: MAINS_SKAL.includes(skal) ? "i_development" : "undersoks",
    meddelande: `${sorterad ? "Sorteringen lämnade över" : "Den kodande agenten eskalerade"} (${skal}).`,
    synlig_for_kund: false,
    aktor: "system"
  });
  const sorteradKategori =
    sorterad?.kategori ?? (["kraver_backenden", "andringsbegaran_stangd", "vantade_for_lange"].includes(skal) ? "backend" : "granssnitt");
  const rapport =
    granskning === "ingen" || granskning === "olast"
      ? null
      : skal === "spar_oklart"
        ? { utfall: "overlamning", skal: "fel_form", bilder: ["bred", "telefon"], konsolfel: 0, sidfel: 0, created_at: iso(1.2), kategori: null, slag: null, visshet: null, stammer_med_kunden: null, besked_utan_nasta_steg: null, ror: [], granskaren_sag: null }
        : skal === "slutkontrollen_foll"
          ? // Slutkontrollens granskning (uppgift 8.1b) är den senaste: fångsten föll, inga bilder.
            { utfall: "overlamning", skal: "fangsten_foll", bilder: [], konsolfel: 0, sidfel: 0, created_at: iso(1.1), kategori: null, slag: null, visshet: null, stammer_med_kunden: null, besked_utan_nasta_steg: null, ror: [], granskaren_sag: null }
          : skal === "slutkontrollen_hollt_inte"
            ? // Slutkontrollens tredje granskning: sidan med rättningen, där felet syns kvar.
              { utfall: "rapport", skal: null, bilder: ["bred", "telefon"], konsolfel: 0, sidfel: 0, created_at: iso(1.1), kategori: null, slag: null, visshet: "hog", stammer_med_kunden: null, besked_utan_nasta_steg: null, ror: [], granskaren_sag: "Panelen öppnas med rättningen, men utkastets ruta är fortfarande tom på båda bilderna. Anropet till utkasten svarar 200 med en tom lista." }
        : {
            utfall: "rapport",
            skal: null,
            bilder: ["bred", "telefon"],
            konsolfel: skal === "kodningen_foll" ? 2 : 0,
            sidfel: 0,
            created_at: iso(1.2),
            kategori: sorteradKategori,
            slag: skal === "spar_beslut" ? "onskemal" : "fel",
            visshet: skal === "alltid_eskaleras" ? "lag" : "hog",
            stammer_med_kunden: skal === "kunde_inte_aterskapa" || (kontroll && villkor !== "sett") ? "nej" : "ja",
            besked_utan_nasta_steg: skal === "spar_svar",
            ror: sorterad?.ror ?? (skal === "alltid_eskaleras" ? ["betalning"] : []),
            granskaren_sag:
              skal === "spar_svar"
                ? "Panelen visar utkastet med raden ”Kan inte skickas”. Raden säger inte vad som saknas. Inkorgskortet under Mejl visar att policylänken saknas."
                : skal === "kunde_inte_aterskapa"
                  ? "Panelen öppnas och utkastet syns direkt på båda bilderna. Inga konsolfel och inga anrop som föll."
                  : "Panelen öppnas, men utkastets ruta är tom på båda bilderna. Anropet till utkasten svarar 200 med en tom lista."
          };
  const sparrar = ((bedomning?.lage as { ko_sparrar?: string[] } | undefined)?.ko_sparrar ?? []).filter((k) => k in REGLER);
  const kort = {
    varv: Number(varven[varven.length - 1].varv),
    skal,
    steg: NASTA_STEG[skal],
    fraga: KRAVER_JA[skal] ?? null,
    rapport,
    rapport_kunde_inte_lasas: granskning === "olast",
    bedomning,
    provat: {
      varv: rad.varv,
      kodningar: rad.kodningar,
      grind: rad.grind,
      granskare: rad.granskare,
      granskarens_skal: rad.skal,
      granskarvarv: rad.granskarvarv,
      bilder: rad.bilder,
      hos_kunden: rad.hos_kunden,
      granskning: granskning === "olast" ? null : granskning === "ingen" ? null : rapport ? rapport.utfall : null
    },
    lagen: {
      byggt_i_development:
        skal === "kundtaket" || skal === "kunde_inte_aterskapa" || MAINS_SKAL.includes(skal) || SLUTKONTROLLENS_SKAL.includes(skal),
      slappt_i_main: skal === "kunde_inte_aterskapa" || kontroll?.driftsatt === true,
      sett_i_kundens_vy: kontroll?.sett === true
    },
    regler: sparrar.map((krav) => ({ krav, grund: REGLER[krav] })),
    systemarende: bedomning?.systemarende ?? null,
    kontroll_main: kontroll
  };
  return { varv: varven, kort, handelser };
}

/** Sorteringens skäl (`granskare/spar.py:SKAL`), och klassens (`granskare/klass.py`, `samma_lage`),
 * lägena för `?sortering=`. */
const SORTERINGENS_SKAL = [
  "spar_sakerhet", "spar_data", "spar_miljo", "spar_beslut", "spar_oklart", "spar_svar", "kraver_backenden", "alltid_eskaleras",
  "samma_lage"
];

/**
 * Granskarens senaste granskning på exemplen (planen 2026-12-13, uppgift 2.6) i backendens form
 * (snajp-support/app/granskare/ytan.py: granskningsvy): kortets rapport, granskningens id och om
 * bilderna gallrats. Aldrig kundens ord, aldrig bilderna själva. Exempel.
 */
const gid = (n: number) => `00000000-0000-4000-f000-${String(n).padStart(12, "0")}`;
function granskningen(nr: number, timmar: number, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: gid(nr),
    utfall: "rapport",
    skal: null,
    bilder: ["bred", "telefon"],
    bilder_gallrade: false,
    konsolfel: 0,
    sidfel: 0,
    created_at: iso(timmar),
    kategori: "granssnitt",
    slag: "fel",
    visshet: "hog",
    stammer_med_kunden: "ja",
    besked_utan_nasta_steg: false,
    ror: [],
    granskaren_sag: null,
    ...extra
  };
}

function medGranskning(arenden: Arende[]): Arende[] {
  const sok = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
  const lage = sok.get("granskning");
  const exempel: Record<string, Record<string, unknown>> = {
    [uuid(57)]: granskningen(57, 19, {
      konsolfel: 1,
      stammer_med_kunden: "ja",
      granskaren_sag: "Sökfältet står överst i listan. En sökning på ett namn som finns i listan ger rutan ”Inga träffar”, på bred skärm och på telefon. Anropet till sökningen svarar 200 med en tom lista."
    }),
    [uuid(55)]: granskningen(55, 81, { utfall: "overlamning", skal: "fangsten_foll", bilder: [], kategori: null, slag: null, visshet: null, stammer_med_kunden: null, besked_utan_nasta_steg: null }),
    [uuid(53)]: granskningen(53, 140, {
      bilder: [],
      bilder_gallrade: true,
      stammer_med_kunden: "ja",
      granskaren_sag: "Två rubriker på översikten står kvar på svenska när språket är engelska."
    })
  };
  return arenden.map((x) => {
    if (x.kalla !== "kund") return x;
    // Granskningarna gick inte att läsa: det gäller hela listan, som i backenden.
    if (lage === "olast") return { ...x, granskning: null, granskning_kunde_inte_lasas: true };
    const ov = x.overlamning as { rapport?: Record<string, unknown> | null } | undefined;
    // F-058 lämnad till en människa: samma granskning som kortet visar, nu under Rapporten.
    const fran = x.id === uuid(58) && ov?.rapport && lage !== "ingen" ? { ...ov.rapport, id: gid(58), bilder_gallrade: false } : exempel[x.id];
    return { ...x, granskning: fran ?? null, granskning_kunde_inte_lasas: false };
  });
}

let ARENDEN: Arende[] | null = null;
const lista = () => (ARENDEN ??= medGranskning(medVarv(startlista())));

/**
 * Den kodande agentens paus, spärr och månadskostnad (`GET /api/admin/ka/lage`, planen
 * 2026-12-13 uppgift 1.9) i backendens form. Läget i adressen: `?agent=pausad`,
 * `?agent=sakringen`, `?agent=manadstaket`, `?agent=av` eller `?agent=fel` (läget går inte
 * att läsa); utan värde tar agenten nya ärenden. `?agent=pausfel` låter pausen svara 503.
 * Månadens kostnad är summan av exemplens varv, 372 kr av 1 500 kr. `?backend=pa` slår på
 * backendspåret, så att räknaren (uppgift 5.4) står i raden: 2 av 3 ihopslagna utan en
 * människas ändring; `?backend=noll` visar den utan ihopslagningar. Utan värde: av, ingen rad.
 * `?kunskapsraknare=pa` (1 av 2) och `?kunskapsraknare=noll` gör samma sak för kunskapsfilens
 * räknare (uppgift 5.5) på raden under. `?backend=trasig` och `?kunskapsraknare=trasig` svarar med
 * ett tal som inte stämmer: bara den raden försvinner, läget och knappen står kvar.
 */
type Raknare = { ihopslagna: number; utan_andring: number };
function raknare(varde: string | null, pa: Raknare): Raknare | null {
  if (varde === "pa") return pa;
  if (varde === "noll") return { ihopslagna: 0, utan_andring: 0 };
  // Fler orörda än ihopslagna: ett trasigt tal, som webben inte visar.
  if (varde === "trasig") return { ihopslagna: 1, utan_andring: 4 };
  return null;
}
type Agent = {
  pa: boolean;
  pausad: boolean;
  pausad_at: string | null;
  aterupptagen_at: string | null;
  sparr: string | null;
  sparr_at: string | null;
  manadens_kostnad_ore: number;
  tak_ore_manad: number;
  tak_ore_korning: number;
  backend: Raknare | null;
  kunskap: Raknare | null;
};
let AGENT: Agent | null = null;
function agent(lage: string | null, backend: string | null = null, kunskap: string | null = null): Agent {
  if (AGENT) return AGENT;
  const grund: Agent = {
    pa: lage !== "av",
    pausad: lage === "pausad",
    pausad_at: lage === "pausad" ? iso(2) : null,
    aterupptagen_at: null,
    sparr: lage === "sakringen" || lage === "manadstaket" ? lage : null,
    sparr_at: lage === "sakringen" || lage === "manadstaket" ? iso(1) : null,
    manadens_kostnad_ore: lage === "manadstaket" ? 152400 : 37200,
    tak_ore_manad: 150000,
    tak_ore_korning: 15000,
    backend: raknare(backend, { ihopslagna: 3, utan_andring: 2 }),
    kunskap: raknare(kunskap, { ihopslagna: 2, utan_andring: 1 })
  };
  return (AGENT = grund);
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const NYCKEL_SAKNAS = { error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false };

/** Svarar på felrapporternas vägar, och `null` för allt annat. */
export function svaraAdminFelrapporter(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  const arAgent = vag === "/api/admin/ka/lage" || vag === "/api/admin/ka/paus";
  if (!arAgent && vag !== "/api/admin/plattformsarenden" && !vag.startsWith("/api/admin/plattformsarenden/")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const sok = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
  const lage = sok.get("felrapporter");
  const tom = lage === "tom" || sok.get("admin") === "tom";
  const vanta = (svar: () => Response, ms = 300) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  if (arAgent) {
    const agentlage = sok.get("agent");
    if (vag === "/api/admin/ka/lage" && metod === "GET") {
      if (agentlage === "fel") return vanta(() => json(NYCKEL_SAKNAS, 503));
      return vanta(() => json(agent(agentlage, sok.get("backend"), sok.get("kunskapsraknare"))));
    }
    if (vag === "/api/admin/ka/paus" && metod === "POST") {
      return vanta(() => {
        if (agentlage === "pausfel") return json(NYCKEL_SAKNAS, 503);
        let kropp: { pausad?: unknown } = {};
        try {
          kropp = JSON.parse(typeof init?.body === "string" ? init.body : "{}");
        } catch {
          return json({ detail: "Ogiltig kropp." }, 422);
        }
        if (typeof kropp.pausad !== "boolean") return json({ detail: "pausad ska vara sant eller falskt." }, 422);
        const nu = new Date().toISOString();
        const fore = agent(agentlage, sok.get("backend"), sok.get("kunskapsraknare"));
        // Samma regler som backenden: återupptagandet nollställer säkringen, månadstaket står kvar.
        AGENT = kropp.pausad
          ? { ...fore, pausad: true, pausad_at: nu }
          : { ...fore, pausad: false, aterupptagen_at: nu, sparr: fore.sparr === "sakringen" ? null : fore.sparr, sparr_at: fore.sparr === "sakringen" ? null : fore.sparr_at };
        return json(AGENT);
      }, 500);
    }
    return vanta(() => json({ error: "Hittades inte." }, 404));
  }

  if (vag === "/api/admin/plattformsarenden") {
    if (metod !== "GET") return vanta(() => json({ error: "Hittades inte." }, 404));
    if (lage === "fel") return vanta(() => json(NYCKEL_SAKNAS, 503));
    return vanta(() => json({ arenden: tom ? [] : lista() }));
  }

  const bild = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/bild$/);
  if (bild && metod === "GET") {
    const x = lista().find((a) => a.id === decodeURIComponent(bild[1]));
    if (!x || !x.har_bild) return vanta(() => json({ detail: "Ärendet har ingen bild." }, 404));
    return vanta(() => json({ bild: BILD }), 500);
  }

  // Granskarens bilder (uppgift 2.6): en i taget, bara för ärendets egen granskning och en vy som finns kvar.
  const gbild = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/granskningar\/([^/]+)\/bilder\/([^/]+)$/);
  if (gbild && metod === "GET") {
    if (sok.get("granskning") === "bildfel") return vanta(() => json(NYCKEL_SAKNAS, 503), 600);
    const x = lista().find((a) => a.id === decodeURIComponent(gbild[1]));
    const g = x?.granskning as { id?: string; bilder?: string[] } | null | undefined;
    const vy = decodeURIComponent(gbild[3]);
    if (!g || g.id !== decodeURIComponent(gbild[2]) || !g.bilder?.includes(vy) || !GRANSKARBILD[vy]) {
      return vanta(() => json({ detail: "Bilden finns inte, eller är gallrad." }, 404));
    }
    return vanta(() => json({ bild: GRANSKARBILD[vy] }), 600);
  }

  const status = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/status$/);
  if (status && metod === "POST") {
    return vanta(() => {
      if (lage === "sparfel") return json(NYCKEL_SAKNAS, 503);
      const x = lista().find((a) => a.id === decodeURIComponent(status[1]));
      if (!x) return json({ detail: "Ärendet finns inte." }, 404);
      let kropp: { status?: string; meddelande_till_kund?: string | null; testversion_url?: string | null } = {};
      try {
        kropp = JSON.parse(typeof init?.body === "string" ? init.body : "{}");
      } catch {
        return json({ detail: "Ogiltig kropp." }, 422);
      }
      const ny = String(kropp.status ?? "");
      const meddelande = (kropp.meddelande_till_kund ?? "").trim() || null;
      const tid = new Date().toISOString();
      if (x.demoforfragan || x.stoppat_utskick) {
        x.handelser = [
          ...x.handelser,
          { tid, typ: "status", status: ny, meddelande: meddelande ?? "Ingen kund får meddelandet: besökaren kontaktas på den e-postadress som står i ärendet.", synlig_for_kund: false, aktor: "plattformsadmin" }
        ];
      } else {
        if ((ny === "stangd" || ny === "behover_mer") && !meddelande) {
          return json({ detail: "Skriv ett meddelande till kunden när ärendet stängs eller behöver mer." }, 422);
        }
        x.handelser = [...x.handelser, { tid, typ: "status", status: ny, meddelande, synlig_for_kund: true, aktor: "plattformsadmin" }];
        if (ny === "i_main" || ny === "stangd") x.testversion_url = null;
        else if (kropp.testversion_url != null) x.testversion_url = kropp.testversion_url;
      }
      x.status = ny;
      x.updated_at = tid;
      x.vantar_pa_kund = ny === "behover_mer" || ny === "redo_att_testa";
      return json(x);
    }, 700);
  }
  const stopp = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/ka\/stoppa$/);
  if (stopp && metod === "POST") {
    return vanta(() => {
      if (lage === "sparfel") return json(NYCKEL_SAKNAS, 503);
      const x = lista().find((a) => a.id === decodeURIComponent(stopp[1]));
      if (!x) return json({ detail: "Ärendet finns inte." }, 404);
      const varven = [...((x.ka_varv as Record<string, unknown>[] | undefined) ?? [])];
      const sista = varven[varven.length - 1];
      const slut = ["lost", "nytt_varv", "aterstalls", "aterstalld", "eskalerad", "stoppad", "utgangen"];
      if (sista && !slut.includes(String(sista.lage))) varven[varven.length - 1] = { ...sista, lage: "stoppad", updated_at: new Date().toISOString() };
      else varven.push(varv((Number(sista?.varv) || 0) + 1, "stoppad", 0, { gren: null, har_underlag: false }));
      x.ka_varv = varven;
      x.handelser = [...x.handelser, { tid: new Date().toISOString(), typ: "status", status: x.status, meddelande: "Den kodande agenten stoppades.", synlig_for_kund: false, aktor: "plattformsadmin" }];
      return json(x);
    }, 500);
  }
  return vanta(() => json({ error: "Hittades inte." }, 404));
}
