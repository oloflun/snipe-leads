/**
 * Snajps chattwidget — det enda kunden lägger in på sin sajt:
 *
 *   <script src="https://<vår domän>/widget.js"
 *           data-nyckel="pk_<kund>_…" async></script>
 *
 * Valfritt på script-taggen:
 *   data-farg="#e30646" data-textfarg="#fff"   knappens färg från första stund,
 *                                              innan inställningarna hämtats
 *   data-epost, data-telefon, data-kontaktsida kundens egna kontaktvägar, som
 *                                              reservläget visar även när
 *                                              ingenting hos oss går att nå
 *
 * Principer, i den ordning de betyder något:
 *
 * 1. INGA HEMLIGHETER. data-nyckel är en publik adressbokspost (lib/tenants).
 *    Domänlistan upprätthålls av webbläsaren: CSP frame-ancestors på
 *    /embed-sidan och CORS på /api/widget/<nyckel>.
 * 2. KUNDENS SIDA FÅR ALDRIG GÅ SÖNDER. Allt ligger i en IIFE, varje fel
 *    fångas, och värsta utfallet är att knappen inte visas eller att panelen
 *    visar kundens kontaktuppgifter. Inget kastas vidare till kundens sida.
 * 3. KUNDENS SIDA OCH WIDGETEN RÖR INTE VARANDRA. Knapp och panel ligger i en
 *    Shadow DOM: sajtens CSS når inte in och vår når inte ut. Det enda som
 *    ärvs med flit är typsnittet, så att knappens texter ser ut som sajtens.
 * 4. INGET VID SIDLADDNING SOM INTE BEHÖVS. Skriptet ritar en knapp. Chatten
 *    (iframen mot /embed/<nyckel>) laddas först när besökaren pekar på,
 *    tabbar till eller trycker på knappen, eller hade chatten öppen nyss.
 * 5. INGET BEROENDE. Ren DOM, ingen bundler — filen ska gå att läsa rakt upp
 *    och ned av den som undrar vad den gör på ens sajt.
 *
 * Meddelanden mellan sidan och iframen (postMessage, bara mot vår origin):
 *   från iframen:  "snajp:redo"   chatten är laddad och går att använda
 *                  "snajp:stang"  besökaren stängde (kryss, eller Esc: tangent "1")
 *   till iframen:  "snajp:oppnad" panelen öppnades (fokus: sätt markören)
 *
 * Sidan kan öppna och stänga chatten själv: window.SnajpWidget.oppna() och
 * .stang(), till exempel från en "Chatta med oss"-länk.
 */
(function () {
  "use strict";

  if (window.__snajpWidget) {
    return;
  }

  var script =
    document.currentScript ||
    document.querySelector('script[data-nyckel][src*="widget.js"]');
  if (!script || !document.documentElement.attachShadow) {
    return;
  }

  var nyckel = script.getAttribute("data-nyckel");
  if (!nyckel) {
    // Utvecklarens fel, inte besökarens — sägs i konsolen och ingen annanstans.
    console.warn("Snajp-widget: attributet data-nyckel saknas i script-taggen.");
    return;
  }

  var origin;
  try {
    origin = new URL(script.src, window.location.href).origin;
  } catch (fel) {
    return;
  }
  window.__snajpWidget = true;

  // -- Spårad webbplatslänk ---------------------------------------------------
  // Kommer besökaren från en länk i kundens utskick (?snajp_besok=<token>, tillägget
  // Spårad webbplatslänk) laddas besöksraden public/besok.js från samma
  // origin, så att en kund som redan har widgeten inte behöver en rad till.
  // Utan token i adressen händer ingenting här. Se besok.js för vad den gör.
  try {
    if (!window.__snajpBesok && /[?&]snajp_besok=[A-Za-z0-9_-]{6,64}(?:&|$)/.test(window.location.search)) {
      var besok = document.createElement("script");
      besok.src = origin + "/besok.js";
      besok.async = true;
      (document.head || document.documentElement).appendChild(besok);
    }
  } catch (fel) {
    // Besöksraden är ett tillägg: widgeten fortsätter utan den.
  }

  // -- Texter ---------------------------------------------------------------
  // Svenska som standard. Engelska bara när kundens sida själv säger att den
  // är engelsk (<html lang="en">).

  var engelska = /^en\b/i.test(document.documentElement.lang || "");
  var T = engelska
    ? {
        oppna: "Open chat",
        stang: "Close chat",
        dialog: "Chat",
        dialogMed: "Chat with ",
        laddar: "Loading the chat…",
        felRubrik: "The chat could not be opened right now",
        felText: "Try again in a moment, or contact us directly and we will help you.",
        forsok: "Try again",
        mejla: "Email ",
        ring: "Call ",
        kontaktsida: "Go to the contact page",
        inbjudanStang: "Dismiss the message"
      }
    : {
        oppna: "Öppna chatt",
        stang: "Stäng chatt",
        dialog: "Chatt",
        dialogMed: "Chatt med ",
        laddar: "Chatten laddas…",
        felRubrik: "Chatten gick inte att öppna just nu",
        felText: "Försök igen om en liten stund, eller hör av dig direkt så hjälper vi dig.",
        forsok: "Försök igen",
        mejla: "Mejla ",
        ring: "Ring ",
        kontaktsida: "Till kontaktsidan",
        inbjudanStang: "Stäng meddelandet"
      };

  // -- Lagring som aldrig kastar --------------------------------------------
  // sessionStorage på KUNDENS origin, alltså per flik: öppet-läget ska följa
  // med mellan sidbyten men inte dyka upp i en ny flik en vecka senare.

  var OPPEN_NYCKEL = "snajp.widget.oppen." + nyckel;
  var INBJUDAN_NYCKEL = "snajp.widget.inbjudan.avfardad";

  function las(k) {
    try {
      return window.sessionStorage.getItem(k);
    } catch (fel) {
      return null;
    }
  }

  function skriv(k, v) {
    try {
      if (v === null) {
        window.sessionStorage.removeItem(k);
      } else {
        window.sessionStorage.setItem(k, v);
      }
    } catch (fel) {
      // Privat läge eller blockerad lagring: läget gäller då bara den här sidan.
    }
  }

  // -- Stilar ---------------------------------------------------------------
  // --a accent, --at text på accent, --yta chattens botten, --topp chattens
  // sidhuvud, --toppt text på sidhuvudet, --tx brödtext. Sätts ur
  // inställningarna (tillampaKonfig).

  var CSS =
    ":host{all:initial;display:block;position:fixed;right:0;bottom:0;width:0;height:0;" +
    "z-index:2147483000;font-family:inherit;" +
    "--a:#1e293b;--at:#fff;--yta:#fff;--topp:#fff;--tx:#17151a;--m:24px;--k:58px}" +
    "*,*::before,*::after{box-sizing:border-box}" +
    ".rot{font-family:inherit;font-size:15px;line-height:1.5;color:var(--tx);" +
    "-webkit-font-smoothing:antialiased;text-align:left;letter-spacing:normal}" +
    "@media (max-width:640px){:host{--m:16px;--k:56px}}" +
    "button{font:inherit;color:inherit;margin:0}" +

    // Knappen
    ".knapp{position:fixed;right:calc(var(--m) + env(safe-area-inset-right,0px));" +
    "bottom:calc(var(--m) + env(safe-area-inset-bottom,0px));width:var(--k);height:var(--k);" +
    "border:0;border-radius:50%;padding:0;cursor:pointer;background:var(--a);color:var(--at);" +
    "display:grid;place-items:center;-webkit-tap-highlight-color:transparent;touch-action:manipulation;" +
    "box-shadow:0 1px 2px rgba(0,0,0,.16),0 10px 22px -10px rgba(0,0,0,.45);" +
    "opacity:0;transform:scale(.7);" +
    "transition:transform .18s cubic-bezier(.16,1,.3,1),box-shadow .18s ease,opacity .2s ease}" +
    ".knapp.synlig{opacity:1;transform:none}" +
    "@media (hover:hover) and (pointer:fine){.knapp.synlig:hover{transform:scale(1.1);" +
    "box-shadow:0 1px 2px rgba(0,0,0,.16),0 16px 30px -12px rgba(0,0,0,.5)}}" +
    ".knapp.synlig:active{transform:scale(.96)}" +
    ".knapp:focus{outline:none}" +
    ".knapp:focus-visible,.knapp.ring:focus{outline:2px solid var(--a);outline-offset:3px;" +
    "box-shadow:0 0 0 3px #fff,0 10px 22px -10px rgba(0,0,0,.45)}" +
    "@supports (color:color-mix(in srgb,red,blue)){" +
    ".knapp{box-shadow:0 1px 2px rgba(0,0,0,.16),0 10px 22px -10px color-mix(in srgb,var(--a) 70%,#000)}" +
    "@media (hover:hover) and (pointer:fine){.knapp.synlig:hover{" +
    "box-shadow:0 1px 2px rgba(0,0,0,.16),0 16px 30px -12px color-mix(in srgb,var(--a) 75%,#000)}}" +
    ".knapp:focus-visible,.knapp.ring:focus{" +
    "box-shadow:0 0 0 3px #fff,0 10px 22px -10px color-mix(in srgb,var(--a) 70%,#000)}}" +
    ".knapp svg{grid-area:1/1;transition:opacity .16s ease,transform .2s cubic-bezier(.16,1,.3,1)}" +
    ".knapp .kryss{opacity:0;transform:rotate(-45deg) scale(.7)}" +
    ".rot.oppen .knapp .bubbla{opacity:0;transform:rotate(45deg) scale(.7)}" +
    ".rot.oppen .knapp .kryss{opacity:1;transform:none}" +

    // Panelen
    ".panel{position:fixed;right:calc(var(--m) + env(safe-area-inset-right,0px));" +
    "bottom:calc(var(--m) + var(--k) + 14px + env(safe-area-inset-bottom,0px));" +
    "width:380px;max-width:calc(100vw - 2*var(--m));height:600px;" +
    "max-height:calc(100vh - 2*var(--m) - var(--k) - 14px);" +
    "max-height:calc(100dvh - 2*var(--m) - var(--k) - 14px);" +
    "display:flex;flex-direction:column;border-radius:16px;overflow:hidden;" +
    "background:var(--yta);" +
    "box-shadow:0 0 0 1px rgba(0,0,0,.07),0 28px 64px -24px rgba(0,0,0,.45);" +
    "opacity:0;transform:translateY(10px) scale(.98);transform-origin:100% 100%;" +
    "visibility:hidden;pointer-events:none;" +
    "transition:opacity .2s ease,transform .24s cubic-bezier(.16,1,.3,1),visibility 0s linear .24s}" +
    ".rot.oppen .panel{opacity:1;transform:none;visibility:visible;pointer-events:auto;transition-delay:0s}" +
    ".rot.direkt .panel,.rot.direkt .knapp,.rot.direkt .knapp svg{transition:none}" +
    ".panel iframe{flex:1 1 auto;min-height:0;width:100%;border:0;display:block;background:var(--yta)}" +
    ".rot:not(.redo) .panel iframe{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}" +

    // Liten skärm: nästan helskärm. Knappen viker undan, chatten har eget kryss.
    "@media (max-width:480px),(max-height:520px){" +
    ".panel{left:0;top:0;right:0;bottom:0;width:auto;max-width:none;height:auto;max-height:none;" +
    "border-radius:0;transform:translateY(16px);" +
    "padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px);" +
    "background:linear-gradient(var(--topp) 0,var(--topp) 50%,var(--yta) 50%,var(--yta) 100%)}" +
    ".rot.oppen .knapp{opacity:0;visibility:hidden;pointer-events:none}}" +

    // Läget innan chatten är redo: laddar, eller kunde inte laddas.
    ".lage{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;background:var(--yta)}" +
    ".rot.redo .lage{display:none}" +
    ".lage-topp{display:flex;justify-content:flex-end;padding:6px;background:var(--topp)}" +
    ".stang{width:44px;height:44px;border:0;border-radius:50%;padding:0;cursor:pointer;" +
    "background:transparent;color:var(--toppt,var(--tx));display:grid;place-items:center}" +
    ".stang:hover{background:rgba(128,128,128,.22)}" +
    ".stang:focus-visible{outline:2px solid var(--toppt,var(--a));outline-offset:-4px}" +
    ".lank:focus-visible,.forsok:focus-visible,.inbjudan button:focus-visible{" +
    "outline:2px solid var(--a);outline-offset:2px}" +
    ".lage-kropp{flex:1 1 auto;display:flex;flex-direction:column;justify-content:center;gap:10px;" +
    "padding:24px 28px 32px;overflow:auto}" +
    ".laddar{display:flex;align-items:center;justify-content:center;gap:10px;color:var(--tx);opacity:.75}" +
    ".snurra{width:18px;height:18px;border-radius:50%;border:2px solid currentColor;border-right-color:transparent;" +
    "animation:snajp-snurr .8s linear infinite}" +
    "@keyframes snajp-snurr{to{transform:rotate(360deg)}}" +
    ".fel{display:none}" +
    ".rot.trasig .fel{display:block}.rot.trasig .laddar{display:none}" +
    ".fel h2{margin:0 0 6px;font:inherit;font-weight:700;font-size:17px;line-height:1.3}" +
    ".fel p{margin:0 0 14px}" +
    ".lankar{display:flex;flex-direction:column;gap:4px;margin:0 0 18px;padding:0;list-style:none}" +
    ".lank{display:inline-flex;align-items:center;min-height:40px;color:inherit;font-weight:600;" +
    "text-decoration:underline;text-decoration-color:var(--a);text-underline-offset:.2em}" +
    ".forsok{min-height:44px;padding:0 20px;border:0;border-radius:999px;cursor:pointer;" +
    "background:var(--a);color:var(--at);font-weight:600}" +

    // Etiketten: en liten rad ovanför knappen som säger vad den är till för.
    // Står kvar så länge chatten är stängd, och är själv tryckbar.
    ".etikett{position:fixed;right:calc(var(--m) + env(safe-area-inset-right,0px));" +
    "bottom:calc(var(--m) + var(--k) + 10px + env(safe-area-inset-bottom,0px));" +
    "padding:6px 12px;border:0;border-radius:999px 999px 4px 999px;cursor:pointer;" +
    "background:#fff;color:#17151a;font-size:13px;font-weight:600;line-height:1.3;white-space:nowrap;" +
    "box-shadow:0 0 0 1px rgba(0,0,0,.08),0 8px 20px -10px rgba(0,0,0,.5);" +
    "-webkit-tap-highlight-color:transparent;touch-action:manipulation;" +
    "opacity:0;transform:translateY(4px);visibility:hidden;pointer-events:none;" +
    "transition:opacity .2s ease,transform .2s cubic-bezier(.16,1,.3,1),visibility 0s linear .2s}" +
    ".etikett.synlig{opacity:1;transform:none;visibility:visible;pointer-events:auto;transition-delay:0s}" +
    "@media (hover:hover) and (pointer:fine){.etikett.synlig:hover{transform:translateY(-2px)}}" +
    ".rot.oppen .etikett{opacity:0;transform:translateY(4px);visibility:hidden;pointer-events:none;" +
    "transition-delay:0s,0s,.2s}" +
    "@media (max-width:640px){.etikett{font-size:12.5px;padding:5px 11px}}" +

    // Inbjudan: pratbubblan ovanför knappen.
    ".inbjudan{position:fixed;right:calc(var(--m) + env(safe-area-inset-right,0px));" +
    "bottom:calc(var(--m) + var(--k) + 12px + env(safe-area-inset-bottom,0px));" +
    "max-width:260px;padding:12px 40px 12px 16px;border-radius:14px 14px 4px 14px;" +
    "background:#fff;color:#17151a;font-size:14px;line-height:1.45;" +
    "box-shadow:0 0 0 1px rgba(0,0,0,.06),0 12px 30px -14px rgba(0,0,0,.4);" +
    "opacity:0;transform:translateY(6px);visibility:hidden;pointer-events:none;" +
    "transition:opacity .22s ease,transform .22s ease,visibility 0s linear .22s}" +
    ".inbjudan.synlig{opacity:1;transform:none;visibility:visible;pointer-events:auto;transition-delay:0s}" +
    ".inbjudan .oppna{all:unset;display:block;cursor:pointer;font:inherit}" +
    ".inbjudan b{display:block;font-weight:700;margin-bottom:2px}" +
    ".inbjudan span{display:block;opacity:.75}" +
    ".inbjudan .bort{position:absolute;top:4px;right:4px;width:32px;height:32px;border:0;border-radius:50%;" +
    "padding:0;background:transparent;color:#6f6873;cursor:pointer;display:grid;place-items:center}" +
    ".inbjudan .bort:hover{background:rgba(0,0,0,.06)}" +
    "@media (max-width:640px){.inbjudan{display:none}}" +

    // Minskad rörelse: inget som glider eller växer av sig självt. Knappens
    // lilla förstoring under pekaren står kvar — den sker bara på besökarens
    // egen pekning, och utan den ser knappen död ut på en dator där
    // "animeringar av" bara betyder ett rappare skrivbord.
    "@media (prefers-reduced-motion:reduce){" +
    ".knapp{transform:none}" +
    ".etikett,.etikett.synlig,.etikett.synlig:hover,.rot.oppen .etikett{transform:none}" +
    ".panel,.rot.oppen .panel,.inbjudan,.inbjudan.synlig{transform:none;" +
    "transition:opacity .15s ease,visibility 0s linear .15s}" +
    ".rot.oppen .panel,.inbjudan.synlig{transition-delay:0s}" +
    ".knapp svg{transition:opacity .15s ease}" +
    ".knapp .kryss,.rot.oppen .knapp .bubbla{transform:none}" +
    ".snurra{animation-duration:1.6s}}";

  var IKON_BUBBLA =
    "<svg class='bubbla' aria-hidden='true' width='26' height='26' viewBox='0 0 24 24' fill='none' " +
    "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>" +
    "<path d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/></svg>";
  var IKON_KRYSS =
    "<svg class='kryss' aria-hidden='true' width='24' height='24' viewBox='0 0 24 24' fill='none' " +
    "stroke='currentColor' stroke-width='2.2' stroke-linecap='round'>" +
    "<line x1='6' y1='6' x2='18' y2='18'/><line x1='18' y1='6' x2='6' y2='18'/></svg>";
  var IKON_LITET_KRYSS =
    "<svg aria-hidden='true' width='20' height='20' viewBox='0 0 24 24' fill='none' " +
    "stroke='currentColor' stroke-width='2.2' stroke-linecap='round'>" +
    "<line x1='6' y1='6' x2='18' y2='18'/><line x1='18' y1='6' x2='6' y2='18'/></svg>";

  // -- Tillstånd ------------------------------------------------------------

  var konfig = null;
  var oppen = false;
  var redo = false;
  var iframe = null;
  var laddTimer = null;
  var inbjudanTimer = null;
  var inbjudanBortTimer = null;

  var vard, rot, panel, felKropp, knapp, stangKnapp, inbjudan, etikett;

  function el(tagg, klass, text) {
    var e = document.createElement(tagg);
    if (klass) {
      e.className = klass;
    }
    if (text) {
      e.textContent = text;
    }
    return e;
  }

  function giltigFarg(v) {
    // Värdet hamnar i en CSS-variabel. Det kommer från vår egen origin eller
    // från kundens egen script-tagg, men ett fält utan form är ett fält som
    // kan bära något annat än en färg.
    return typeof v === "string" && v.length < 64 && /^[#a-zA-Z0-9(),.%\s/-]+$/.test(v);
  }

  function sattFarg(namn, v) {
    if (vard && giltigFarg(v)) {
      vard.style.setProperty(namn, v);
    }
  }

  // -- Bygget ---------------------------------------------------------------

  function bygg() {
    vard = document.createElement("div");
    vard.id = "snajp-widget";
    // Lenis och andra mjukscrollare på kundens sida ska inte fånga hjulet
    // när pekaren står över widgeten.
    vard.setAttribute("data-lenis-prevent", "");

    var skugga = vard.attachShadow({ mode: "open" });
    try {
      // Konstruerat stilark: går igenom även där kundens CSP förbjuder
      // inline-stilar. Äldre webbläsare får en vanlig style-tagg.
      var ark = new CSSStyleSheet();
      ark.replaceSync(CSS);
      skugga.adoptedStyleSheets = [ark];
    } catch (fel) {
      var stil = document.createElement("style");
      stil.textContent = CSS;
      skugga.appendChild(stil);
    }

    rot = el("div", "rot");

    panel = el("div", "panel");
    panel.id = "snajp-panel";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", T.dialog);

    var lage = el("div", "lage");
    var topp = el("div", "lage-topp");
    stangKnapp = el("button", "stang");
    stangKnapp.type = "button";
    stangKnapp.setAttribute("aria-label", T.stang);
    stangKnapp.innerHTML = IKON_LITET_KRYSS;
    stangKnapp.addEventListener("click", function () {
      dolj(true);
    });
    topp.appendChild(stangKnapp);

    var kropp = el("div", "lage-kropp");
    var laddar = el("div", "laddar");
    laddar.setAttribute("role", "status");
    laddar.appendChild(el("span", "snurra"));
    laddar.appendChild(el("span", "", T.laddar));
    felKropp = el("div", "fel");
    kropp.appendChild(laddar);
    kropp.appendChild(felKropp);
    lage.appendChild(topp);
    lage.appendChild(kropp);
    panel.appendChild(lage);

    knapp = el("button", "knapp");
    knapp.type = "button";
    knapp.setAttribute("aria-label", T.oppna);
    knapp.setAttribute("aria-expanded", "false");
    knapp.setAttribute("aria-controls", "snajp-panel");
    knapp.setAttribute("aria-haspopup", "dialog");
    knapp.innerHTML = IKON_BUBBLA + IKON_KRYSS;
    knapp.addEventListener("click", function () {
      if (oppen) {
        dolj(true);
      } else {
        visa(false);
      }
    });
    // Förladdning: chatten börjar hämtas när besökaren närmar sig knappen, så
    // att klicket öppnar en färdig chatt i stället för en laddindikator.
    knapp.addEventListener("blur", function () {
      knapp.classList.remove("ring");
    });
    knapp.addEventListener("pointerenter", forladda);
    knapp.addEventListener("focus", forladda);
    knapp.addEventListener("touchstart", forladda, { passive: true });

    // Panelen före knappen i DOM: Tab ut ur chatten landar på stängknappen.
    rot.appendChild(panel);
    rot.appendChild(knapp);
    skugga.appendChild(rot);

    sattFarg("--a", script.getAttribute("data-farg"));
    sattFarg("--at", script.getAttribute("data-textfarg"));
  }

  function ritaFel() {
    felKropp.textContent = "";
    felKropp.appendChild(el("h2", "", T.felRubrik));
    felKropp.appendChild(el("p", "", T.felText));

    // Våra inställningar i första hand, script-taggens egna uppgifter annars:
    // är vi helt nere kom inställningarna aldrig fram, men kundens sajt vet
    // fortfarande hur man når kunden.
    var fran = (konfig && konfig.kontakt) || {};
    var kontakt = {
      epost: fran.epost || script.getAttribute("data-epost"),
      telefon: fran.telefon || script.getAttribute("data-telefon"),
      sida: fran.sida || script.getAttribute("data-kontaktsida")
    };
    var lista = el("ul", "lankar");
    function rad(href, text) {
      var li = el("li");
      var a = el("a", "lank", text);
      a.href = href;
      li.appendChild(a);
      lista.appendChild(li);
    }
    if (typeof kontakt.epost === "string" && /^[^\s@<>"']+@[^\s@<>"']+$/.test(kontakt.epost)) {
      rad("mailto:" + kontakt.epost, T.mejla + kontakt.epost);
    }
    if (typeof kontakt.telefon === "string" && /^[0-9+()\s-]{5,24}$/.test(kontakt.telefon)) {
      rad("tel:" + kontakt.telefon.replace(/[^0-9+]/g, ""), T.ring + kontakt.telefon);
    }
    // En hel https-adress, eller en sökväg på kundens egen sajt ("/kontakt").
    if (typeof kontakt.sida === "string" && /^(https:\/\/|\/(?!\/))/.test(kontakt.sida)) {
      rad(kontakt.sida, T.kontaktsida);
    }
    if (lista.childNodes.length) {
      felKropp.appendChild(lista);
    }

    var forsok = el("button", "forsok", T.forsok);
    forsok.type = "button";
    forsok.addEventListener("click", function () {
      rivIframe();
      rot.classList.remove("trasig");
      skapaIframe();
      stangKnapp.focus();
    });
    felKropp.appendChild(forsok);
  }

  // -- Iframen (lat) --------------------------------------------------------

  function skapaIframe() {
    if (iframe) {
      return;
    }
    redo = false;
    rot.classList.remove("redo");
    iframe = document.createElement("iframe");
    iframe.title = panel.getAttribute("aria-label") || T.dialog;
    iframe.src = origin + "/embed/" + encodeURIComponent(nyckel);
    panel.appendChild(iframe);
    // Blir chatten inte redo ska panelen säga det och visa kundens
    // kontaktvägar — aldrig en tom ruta och aldrig en evig laddindikator.
    laddTimer = window.setTimeout(function () {
      laddTimer = null;
      if (!redo) {
        ritaFel();
        rot.classList.add("trasig");
      }
    }, 15000);
  }

  function rivIframe() {
    if (laddTimer) {
      window.clearTimeout(laddTimer);
      laddTimer = null;
    }
    if (iframe && iframe.parentNode) {
      iframe.parentNode.removeChild(iframe);
    }
    iframe = null;
    redo = false;
    rot.classList.remove("redo");
  }

  function forladda() {
    try {
      skapaIframe();
    } catch (fel) {
      // Princip 2.
    }
  }

  function tillIframen(data) {
    try {
      if (iframe && iframe.contentWindow) {
        iframe.contentWindow.postMessage(data, origin);
      }
    } catch (fel) {
      // Iframen är på väg bort; inget att säga till den.
    }
  }

  function litenSkarm() {
    return !!window.matchMedia && window.matchMedia("(max-width:480px),(max-height:520px)").matches;
  }

  function finPekare() {
    return !!window.matchMedia && window.matchMedia("(hover:hover) and (pointer:fine)").matches;
  }

  // -- Öppna och stäng ------------------------------------------------------

  /** direkt = återställt läge efter sidbyte: ingen animation, inget fokus. */
  function visa(direkt) {
    if (!rot) {
      return;
    }
    oppen = true;
    doljInbjudan(true);
    skapaIframe();
    rot.classList.toggle("direkt", !!direkt);
    rot.classList.add("oppen");
    knapp.setAttribute("aria-label", T.stang);
    knapp.setAttribute("aria-expanded", "true");
    panel.setAttribute("aria-modal", litenSkarm() ? "true" : "false");
    skriv(OPPEN_NYCKEL, "1");
    if (direkt) {
      // Släpp spärren efter första målningen, så att nästa stängning animeras.
      window.setTimeout(function () {
        rot.classList.remove("direkt");
      }, 60);
      return;
    }
    fokuseraPanelen();
  }

  function fokuseraPanelen() {
    try {
      if (redo && iframe) {
        iframe.focus();
        // Markören i skrivfältet bara där det finns ett tangentbord framme:
        // på en telefon hade det fällt upp skärmtangentbordet över chatten.
        tillIframen({ typ: "snajp:oppnad", fokus: finPekare() });
      } else {
        stangKnapp.focus();
      }
    } catch (fel) {
      // Fokus är en hjälp, inte ett villkor.
    }
  }

  /**
   * aterFokus: lämna tillbaka fokus till knappen. medRing: stängningen kom
   * från tangentbordet INNE i chatten (Esc), och då vet inte den här sidan
   * att besökaren tabbar — ringen måste sättas för hand för att synas.
   */
  function dolj(aterFokus, medRing) {
    if (!rot) {
      return;
    }
    oppen = false;
    rot.classList.remove("oppen");
    rot.classList.remove("direkt");
    knapp.setAttribute("aria-label", T.oppna);
    knapp.setAttribute("aria-expanded", "false");
    skriv(OPPEN_NYCKEL, null);
    if (aterFokus) {
      try {
        knapp.classList.toggle("ring", !!medRing);
        knapp.focus({ preventScroll: true });
      } catch (fel) {
        // Se ovan.
      }
    }
  }

  // -- Inbjudan -------------------------------------------------------------
  // Bubblan som FRÅGAR om den får hjälpa till. Texten kommer ur kundens
  // inställningar; saknas den ritas ingen bubbla. Visas en gång per session,
  // bara på större skärmar, och drar sig undan av sig själv efter en stund.

  function doljInbjudan(permanent) {
    if (inbjudanTimer) {
      window.clearTimeout(inbjudanTimer);
      inbjudanTimer = null;
    }
    if (inbjudanBortTimer) {
      window.clearTimeout(inbjudanBortTimer);
      inbjudanBortTimer = null;
    }
    if (inbjudan) {
      inbjudan.classList.remove("synlig");
    }
    if (permanent) {
      skriv(INBJUDAN_NYCKEL, "1");
    }
  }

  function ritaInbjudan(rubrik, text) {
    if (inbjudan || oppen || las(INBJUDAN_NYCKEL) === "1") {
      return;
    }
    inbjudan = el("div", "inbjudan");
    var oppna = el("button", "oppna");
    oppna.type = "button";
    oppna.appendChild(el("b", "", rubrik));
    oppna.appendChild(el("span", "", text));
    oppna.addEventListener("click", function () {
      visa(false);
    });
    var bort = el("button", "bort");
    bort.type = "button";
    bort.setAttribute("aria-label", T.inbjudanStang);
    bort.innerHTML = IKON_LITET_KRYSS;
    bort.addEventListener("click", function (event) {
      event.stopPropagation();
      doljInbjudan(true);
    });
    inbjudan.appendChild(oppna);
    inbjudan.appendChild(bort);
    rot.insertBefore(inbjudan, knapp);

    // Efter en stund, inte i samma ögonblick som sidan laddar: en bubbla som
    // slår upp mitt i att besökaren börjar läsa är i vägen, inte hjälpsam.
    inbjudanTimer = window.setTimeout(function () {
      inbjudanTimer = null;
      if (oppen || las(INBJUDAN_NYCKEL) === "1") {
        return;
      }
      inbjudan.classList.add("synlig");
      inbjudanBortTimer = window.setTimeout(function () {
        doljInbjudan(true);
      }, 12000);
    }, 4500);
  }

  // -- Etiketten ------------------------------------------------------------
  // En kort rad ovanför knappen ("Behöver du hjälp?"), ur kundens
  // inställningar. Till skillnad från inbjudan står den kvar, så den som inte
  // känner igen en chattknapp ser vad den är till för. Skärmläsare får redan
  // knappens egen etikett, så raden är dold för dem och står inte i tabbordningen.

  function ritaEtikett(text) {
    if (etikett) {
      etikett.textContent = text;
      return;
    }
    // Etiketten och inbjudan står på samma plats: etiketten går före.
    doljInbjudan(false);
    etikett = el("button", "etikett", text);
    etikett.type = "button";
    etikett.tabIndex = -1;
    etikett.setAttribute("aria-hidden", "true");
    etikett.addEventListener("click", function () {
      visa(false);
    });
    etikett.addEventListener("pointerenter", forladda);
    rot.insertBefore(etikett, knapp);
    // Ett varv senare, så att den tonar in i stället för att slå upp.
    window.setTimeout(function () {
      etikett.classList.add("synlig");
    }, 30);
  }

  // -- Inställningarna ------------------------------------------------------

  function tillampaKonfig(k) {
    if (!k || typeof k !== "object") {
      return;
    }
    konfig = k;
    sattFarg("--a", k.farg);
    sattFarg("--at", k.fargText);
    sattFarg("--yta", k.yta);
    sattFarg("--topp", k.topp);
    sattFarg("--toppt", k.toppText);
    sattFarg("--tx", k.text);
    if (typeof k.namn === "string" && k.namn && k.namn.length < 80) {
      panel.setAttribute("aria-label", T.dialogMed + k.namn);
      if (iframe) {
        iframe.title = T.dialogMed + k.namn;
      }
    }
    if (typeof k.etikett === "string" && k.etikett && k.etikett.length <= 40) {
      ritaEtikett(k.etikett);
    }
    var i = k.inbjudan;
    // Texterna kapas med flit: ett fält utan tak är ett fält som kan spränga
    // kundens layout.
    if (
      !etikett && i && typeof i.rubrik === "string" && typeof i.text === "string" &&
      i.rubrik && i.text && i.rubrik.length < 80 && i.text.length < 120
    ) {
      ritaInbjudan(i.rubrik, i.text);
    }
  }

  function hamtaKonfig(forsok) {
    var avbryt = typeof AbortController === "function" ? new AbortController() : null;
    var timer = window.setTimeout(function () {
      if (avbryt) {
        avbryt.abort();
      }
    }, 6000);
    return window
      .fetch(origin + "/api/widget/" + encodeURIComponent(nyckel), {
        credentials: "omit",
        signal: avbryt ? avbryt.signal : undefined
      })
      .then(function (svar) {
        window.clearTimeout(timer);
        if (!svar.ok) {
          throw new Error(String(svar.status));
        }
        return svar.json();
      })
      .then(tillampaKonfig)
      .catch(function () {
        window.clearTimeout(timer);
        // Ett omförsök. Utan inställningar fungerar knappen ändå, i
        // standardfärg eller färgen från script-taggen.
        if (forsok < 1) {
          window.setTimeout(function () {
            hamtaKonfig(forsok + 1);
          }, 3000);
        }
      });
  }

  // -- Meddelanden från iframen --------------------------------------------
  // Bara från VÅR origin och bara från vår egen iframe.

  window.addEventListener("message", function (event) {
    if (
      event.origin !== origin || !iframe || event.source !== iframe.contentWindow ||
      !event.data || typeof event.data !== "object"
    ) {
      return;
    }
    if (event.data.typ === "snajp:redo") {
      var forstaGangen = !redo;
      redo = true;
      if (laddTimer) {
        window.clearTimeout(laddTimer);
        laddTimer = null;
      }
      // Stod fokus på laddlägets stängknapp tar chatten över det.
      var flyttaFokus =
        forstaGangen && oppen && vard.shadowRoot && vard.shadowRoot.activeElement === stangKnapp;
      rot.classList.remove("trasig");
      rot.classList.add("redo");
      if (flyttaFokus) {
        fokuseraPanelen();
      }
    }
    if (event.data.typ === "snajp:stang") {
      dolj(true, event.data.tangent === "1");
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && oppen) {
      dolj(true, true);
    }
  });

  // -- Start ----------------------------------------------------------------

  function starta() {
    try {
      bygg();
      document.body.appendChild(vard);
    } catch (fel) {
      // Princip 2: kundens sida rör vi aldrig vid ett fel.
      return;
    }

    var visad = false;
    function visaKnappen() {
      if (visad) {
        return;
      }
      visad = true;
      knapp.classList.add("synlig");
      if (las(OPPEN_NYCKEL) === "1") {
        visa(true);
      }
    }

    // Knappen väntar på sin färg, men inte länge: har script-taggen en färg
    // eller dröjer svaret visas den ändå.
    var vanta = window.setTimeout(visaKnappen, script.getAttribute("data-farg") ? 0 : 1500);
    hamtaKonfig(0).then(function () {
      window.clearTimeout(vanta);
      visaKnappen();
    });

    window.SnajpWidget = {
      oppna: function () {
        visa(false);
      },
      stang: function () {
        dolj(false);
      }
    };
  }

  function narLedigt(fn) {
    // Efter sidans egna arbete: knappen ska inte konkurrera med innehållet.
    if (typeof window.requestIdleCallback === "function") {
      window.requestIdleCallback(fn, { timeout: 2000 });
    } else {
      window.setTimeout(fn, 200);
    }
  }

  if (document.body) {
    narLedigt(starta);
  } else {
    document.addEventListener("DOMContentLoaded", function () {
      narLedigt(starta);
    });
  }
})();
