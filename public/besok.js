/**
 * Snajps besöksrad, för kunder med tillägget Spårad webbplatslänk:
 *
 *   <script src="https://<vår domän>/besok.js" async></script>
 *
 * Länken i kundens utskick går direkt till kundens sajt med ?snajp_besok=<token>
 * (app/leads/webblank.py). Det här skriptet gör tre saker, och bara när
 * adressen bär en sådan token:
 *
 *   1. tar bort token ur adressfältet direkt, så att en kopierad eller delad
 *      adress aldrig räknas som mottagaren,
 *   2. säger till Snajp att länken öppnats (ett KLICK: kan vara ett
 *      e-postskydd som kör sidan i en sandlåda),
 *   3. säger till Snajp vid besökarens första riktiga interaktion (ett
 *      BESÖK: klick, tangent, hjul eller touch av en människa).
 *
 * Utan token i adressen gör skriptet ingenting alls: inget anrop, ingen
 * lyssnare. Vanliga besökare på sajten syns aldrig hos Snajp.
 *
 * INGA KAKOR OCH INGEN LAGRING. Skriptet sätter inga kakor och skriver
 * ingenting i besökarens webbläsare (varken localStorage, sessionStorage
 * eller IndexedDB). Det läser bara adressen. Dubbletter (två flikar, en
 * omladdning) sorteras bort hos Snajp. Se docs/crm/SPARAD-LANK.md och
 * docs/JURIDIK_ATGARDER.md för vad kunden ändå behöver upplysa om.
 *
 * KUNDENS SIDA FÅR ALDRIG GÅ SÖNDER. Allt ligger i en IIFE och varje fel
 * fångas. Inget beroende, ingen bundler: filen ska gå att läsa rakt upp och
 * ned av den som undrar vad den gör på ens sajt.
 *
 * Chattwidgeten (public/widget.js) laddar den här filen själv när adressen
 * bär en token, så en kund som redan har widgeten behöver ingen egen rad.
 */
(function () {
  "use strict";

  try {
    if (window.__snajpBesok) {
      return;
    }
    window.__snajpBesok = true;

    var TOKEN = /^[A-Za-z0-9_-]{6,64}$/;
    // Ett namn som bara kan vara Snajps: kundens egna parametrar rörs aldrig.
    var PARAM = "snajp_besok";
    // Bara händelser som kräver en hand. Inte "scroll": den avfyras också när
    // sidan skrollar själv (ett #ankare, en återställd position).
    var HANDELSER = ["pointerdown", "keydown", "wheel", "touchstart"];

    // Token ur frågesträngen, och frågesträngen utan just den delen. Resten
    // klipps inte om och kodas inte om: "?ref&x=a%2Fb" står kvar tecken för
    // tecken (URLSearchParams hade gjort "?ref=&x=a%2Fb" av den).
    var sok = window.location.search || "";
    var delar = sok.charAt(0) === "?" ? sok.slice(1).split("&") : [];
    var kvar = [];
    var token = null;
    for (var d = 0; d < delar.length; d++) {
      var lika = delar[d].indexOf("=");
      var namn = lika < 0 ? delar[d] : delar[d].slice(0, lika);
      if (namn === PARAM) {
        if (token === null) {
          token = lika < 0 ? "" : delar[d].slice(lika + 1);
        }
      } else {
        kvar.push(delar[d]);
      }
    }
    if (!token || !TOKEN.test(token)) {
      return;
    }

    // 1. Token ur adressfältet, innan något annat. Hash och history.state står kvar.
    try {
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname + (kvar.length ? "?" + kvar.join("&") : "") + (window.location.hash || "")
      );
    } catch (fel) {
      // En sida som inte tillåter replaceState: token står kvar, inget annat händer.
    }

    // Vart anropen går: skriptets egen origin (Snajp), aldrig sidans.
    var skript =
      document.currentScript ||
      document.querySelector('script[src*="/besok.js"]');
    if (!skript || !skript.src) {
      return;
    }
    var origin = new URL(skript.src, window.location.href).origin;
    var adress = origin + "/prova/" + encodeURIComponent(token);

    function skicka(typ) {
      var mal = adress + "?typ=" + typ;
      try {
        if (typeof fetch === "function") {
          // no-cors: inget svar behövs, och inget förhandsanrop görs.
          // strict-origin: Snajp får bara sajtens origin, aldrig sidans hela adress.
          return fetch(mal, {
            method: "POST",
            mode: "no-cors",
            keepalive: true,
            credentials: "omit",
            referrerPolicy: "strict-origin"
          }).catch(
            function () {
              return null;
            }
          );
        }
        // Ingen sendBeacon som reserv: den går inte att ge strict-origin och
        // hade skickat sidans hela adress. Utan fetch: inget anrop alls.
      } catch (fel) {
        // Ett tappat besök är bättre än ett fel på kundens sida.
      }
      return null;
    }

    // 2. Klicket: sidan öppnades med token.
    var klick = skicka("klick");

    // 3. Besöket: första betrodda interaktionen, en gång. Efter klicket, så
    // att Snajp alltid ser klicket först.
    var skickat = false;
    function taBort() {
      for (var i = 0; i < HANDELSER.length; i++) {
        window.removeEventListener(HANDELSER[i], vidInteraktion, true);
      }
    }
    function vidInteraktion(handelse) {
      if (skickat || !handelse || handelse.isTrusted === false) {
        return;
      }
      skickat = true;
      taBort();
      if (klick && typeof klick.then === "function") {
        klick.then(function () {
          skicka("besok");
        });
      } else {
        skicka("besok");
      }
    }
    for (var j = 0; j < HANDELSER.length; j++) {
      window.addEventListener(HANDELSER[j], vidInteraktion, { capture: true, passive: true });
    }
  } catch (fel) {
    // Se ovan: inget fel får nå kundens sida.
  }
})();
