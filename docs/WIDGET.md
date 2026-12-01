# Chattwidgeten — inbäddad support på kundens egen sajt

Byggd för Livrustning-piloten (2026-09-19) som en generell per-tenant-widget,
inte en engångslösning. Kundens besökare chattar med supportagenten direkt på
kundens webbplats, i en panel som bär kundens logotyp, färger och typsnitt.
Omgjord 2026-11-30 (Shadow DOM, lat laddning, kundens formspråk, se
`docs/BESLUT.md`).

## Vad kunden lägger in

```html
<script src="https://www.snajp.se/widget.js"
        data-nyckel="pk_<kund>_…" async></script>
```

En rad, före `</body>` eller i sajtens gemensamma layout, så finns knappen på
varje sida. Livrustnings nyckel står i `lib/tenants/livrustning.ts`
(`publicKey`). Nyckeln är publik: den pekar ut vilken chatt som visas och ger
ingen åtkomst.

Valfria attribut på script-taggen:

| Attribut | Vad det gör |
|---|---|
| `data-farg`, `data-textfarg` | Knappens färg från första stund, innan inställningarna hämtats. Annars visas knappen när de kommit, eller efter 1,5 s i neutral färg. |
| `data-epost`, `data-telefon`, `data-kontaktsida` | Kundens egna kontaktvägar. Reservläget visar dem även när ingenting hos oss går att nå. |

I en Next-sajt: `next/script` med `strategy="lazyOnload"` i rotlayouten
(Livrustnings `src/components/Chattwidget.tsx` i Umeå Webbdesigns repo är
mönstret, med nyckel och adress i miljövariabler).

Sidan kan öppna chatten själv, till exempel från en länk:
`window.SnajpWidget.oppna()` och `window.SnajpWidget.stang()`.

## Arkitekturen

1. **`public/widget.js`** ritar knappen och panelen i en **Shadow DOM** på
   kundens sida: sajtens CSS når inte in och vår når inte ut. Det enda som
   ärvs med flit är typsnittet. Ren DOM, inga beroenden, allt i en IIFE som
   aldrig kan fälla kundens sida.
2. **`GET /api/widget/<nyckel>`** ger knappen dess inställningar: kundens
   färger, namn, inbjudan och kontaktvägar (`lib/tenants/widget.ts`,
   `widgetKonfig`). Ren kod ur registret, ingen databas och ingen backend.
   CORS släpper bara igenom kundens egna domäner.
3. **Chatten laddas lat.** Iframen mot `/embed/<nyckel>` skapas först när
   besökaren pekar på, tabbar till eller trycker på knappen, eller hade
   chatten öppen på förra sidan. En sidvisning hos kunden kostar alltså ett
   litet skript och ett cachat JSON-svar, inte en hel chatt.
4. **`app/embed/[nyckel]/page.tsx`** löser nyckeln mot registret, sätter
   kundens palett och typsnitt och renderar `SupportChat` i fyll-layout —
   samma chatt och samma anonyma API som `/chat/<slug>`.
5. **`proxy.ts`** sätter `Content-Security-Policy: frame-ancestors` per nyckel
   ur tenantens `embedOrigins` — webbläsaren vägrar rendera iframen på en
   domän som inte står i listan.
6. Chatten går same-origin inuti iframen till `/api/snajp-support/chat` —
   **ingen CORS behövs där**, och ingen hemlig nyckel finns i klientkod.

Meddelanden mellan sidan och iframen (postMessage, bara mot vår origin):
`snajp:redo` och `snajp:stang` från iframen, `snajp:oppnad` till den.

## Beteendet

| | |
|---|---|
| Plats | Fast nere till höger, 24 px från kanterna (16 px under 640 px bredd), plus telefonens säkerhetsmarginaler. Knappen är 58 px (56 px på mobil). |
| Hovring | Knappen växer 10 % på 180 ms. Sker bara under en riktig muspekare. |
| Öppna | Dator: panel 380 × 600 px ovanför knappen. Under 480 px bredd eller 520 px höjd: hela skärmen, knappen viker undan och chatten har ett eget kryss. |
| Stänga | Knappen, krysset i chatten, eller Esc (också när fokus står inne i chatten). |
| Fokus | Öppnas panelen ställs markören i skrivfältet (på telefon bara i panelen, så att tangentbordet inte fälls upp). Stängs den går fokus tillbaka till knappen, med synlig ring när det skedde från tangentbordet. |
| Sidbyten | Öppet eller stängt läge följer med mellan sidor i samma flik (`sessionStorage` på kundens origin). Ett återställt läge tar aldrig fokus. |
| Samtalet | Följer med mellan sidor, omladdningar och flikar: identiteten ligger i iframens `localStorage` (vår origin, uppdelad per kundsajt av webbläsaren) och historiken hämtas från backenden. Efter ett dygn utan besök börjar besökaren om (`lib/sessionslagring.ts`). |
| Etikett | `widgetEtikett` (högst 40 tecken, till exempel "Behöver du hjälp?") står som en liten rad ovanför knappen så länge chatten är stängd, också på mobil. Den är tryckbar och öppnar chatten. Per kund: utan fältet visas ingen rad. |
| Inbjudan | Pratbubblan ur `widgetInbjudan` visas en gång per session efter 4,5 s, bara över 640 px bredd, och drar sig undan efter 12 s. Visas inte för en kund som har en etikett. |
| Minskad rörelse | Inget glider eller växer av sig självt. Knappens förstoring under pekaren står kvar, eftersom den bara sker på besökarens egen pekning. |
| Språk | Svenska. Engelska bara när kundens sida själv är märkt `<html lang="en">`; inne i chatten väljer besökaren under Meny. |

Under skrivfältet står alltid "Chatten använder AI. Dela inte känsliga
personuppgifter." med länk till kundens integritetspolicy
(`integritetspolicy` i configfilen). Kunden är personuppgiftsansvarig, så det
är deras policy som länkas.

## Säkerhetsmodellen

| Fråga | Svar |
|---|---|
| Är nyckeln hemlig? | Nej — den är en adressbokspost, samma exponering som sluggen i `/chat/<slug>`. Slumpad så att `/embed` inte går att räkna upp. |
| Vad händer om nyckeln läcker? | Ingenting utöver det publika: `frame-ancestors` stoppar rendering på främmande domäner, och direktöppning visar bara den publika chatten. |
| Vad lämnar `/api/widget/<nyckel>` ut? | Färger, visningsnamn, inbjudans text och kundens offentliga kontaktvägar. Ingen nyckel, ingen slug, inget namn på en miljövariabel (`lib/tenants/widget.test.ts`). |
| Kan kundens sajt läsa samtalet? | Nej. Samtalets identitet ligger i iframens lagring på vår origin; kundens skript når varken den eller iframens innehåll. |
| Rate limits? | I dag bara tenant-taket (400 LLM-anrop per timme) och supportens dygnsbudget (`app/budget.py`, av som standard). **Det finns inget tak per IP eller session på den här vägen.** Kommentaren i `app/api/snajp-support/chat/route.ts` och äldre versioner av det här dokumentet påstod det, men koden gör det inte. Se Kvar att göra. |
| Avtalsgrinden? | `kraver_avtal` utan registrerat avtal ⇒ chatten svarar med den vänliga spärrtexten (migration 070, `app/avtalsgrind.py`). |

## Graciös degradering

- `widget.js` går inte att hämta ⇒ ingenting händer på kundens sida.
- Inställningarna går inte att hämta ⇒ knappen visas ändå, i färgen från
  script-taggen eller i neutral färg. Ett omförsök efter 3 s.
- Iframen blir inte redo inom 15 s ⇒ panelen visar "Chatten gick inte att
  öppna just nu" med kundens mejl, telefon och kontaktsida samt Försök igen.
  Aldrig en tom ruta och aldrig en evig laddindikator. Prövat med hela
  Next-appen avstängd.
- Backend nere ⇒ chatten visar sin egen vänliga mening; kundens sida påverkas
  inte.
- Rate limit eller budget nådd ⇒ backendens egna svenska 429-text visas.

## Lägga till widget för en ny kund

1. Sätt `publicKey` (slumpad, `pk_<slug>_<24 hex>`) och `embedOrigins`
   (fullständiga origins med schema) i kundens `lib/tenants/<slug>.ts`.
2. Sätt kundens utseende i samma fil: `palette` (sajtens färger i OKLCH),
   `accentText` (minst 4,5:1 mot accenten), `logo`, och `typsnitt` om sajten
   har ett eget. Ett nytt typsnitt läggs till i `lib/fonts-tenant.ts` och i
   `TenantTypsnitt` (`lib/tenants/types.ts`).
3. Sätt `visningsnamn` om namnet besökaren ska se skiljer sig från `name`,
   samt `integritetspolicy` och `kontaktsida` (sökvägar på kundens sajt).
4. Verifiera: öppna `/widget-test.html` (testsidan bäddar in via 'self'),
   och kontrollera att `/embed/<nyckel>` svarar med rätt
   `Content-Security-Policy`-huvud.
5. Skicka snippet-raden till kunden.

### Testa mot kundens sajt lokalt eller i en förhandsversion

Sätt `WIDGET_DEV_ORIGINS` (kommaseparerade origins, till exempel
`http://localhost:3002`) i Next-appens miljö. De läggs till i
`frame-ancestors` och i CORS för alla kunder, men **aldrig i produktion**
(`RAILWAY_ENVIRONMENT_NAME=main`). Peka sedan kundsajtens script-tagg på den
miljöns `widget.js`.

Testerna bor i `lib/tenants/widget.test.ts` och `lib/sessionslagring.test.ts`
(`npm test`).

## Kvar att göra

Inte gjort i omgången 2026-11-30, som gällde utseende och beteende:

- Tak per IP och per session på den anonyma chatten, botskydd och tak för
  tokens per session.
- Idempotens: ett meddelande kan i dag dubbleras eller tappas vid ett
  nätverksfel, och texten rensas ur fältet innan sändningen lyckats.
- Reservläget inne i chatten (backend nere) visar ännu inte kundens
  kontaktvägar, bara panelens eget reservläge gör det.
- Reservmodell hos modelleverantören, larm på felprocent, extern
  upptidsövervakning, gallring av samtal.
- Ingen webbläsartest (e2e) av widgeten finns i CI; `widget-test.html` är en
  manuell sida.
