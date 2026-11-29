/**
 * Förhandsvisningen når aldrig den riktiga backenden (steg 6.1, UI-29).
 *
 * app/forhandsvisning/crm/Forhandsvisning.tsx byter ut `window.fetch` och svarar
 * med påhittad data på de vägar vyerna anropar. Ett anrop som ingen svarsfil tar
 * hand om gick förut vidare till den riktiga `fetch`, med besökarens cookies: en
 * inloggad kund eller admin som öppnade förhandsvisningen kunde få riktig data
 * inblandad i den påhittade ytan, och i värsta fall göra en riktig skrivning.
 *
 * Nu svarar förhandsvisningen 404 med koden nedan på varje anrop till appens API
 * och varje server action som inget svar fångat. Andra anrop (sidbyten, typsnitt,
 * bilder) går som förut. Ren logik, så att `node --test` kan pröva den.
 */

/** Koden i 404-svaret, så att en vy som saknar sitt påhittade svar syns som just det. */
export const FORHANDSVISNING_FANGAR_INTE = "forhandsvisning_fangar_inte";

/** Nexts rubrik på en server action (next/dist/client/components/app-router-headers.js). */
const SERVER_ACTION = "next-action";

/**
 * Ska anropet stoppas: sidan är förhandsvisningen, och anropet går till appens
 * eget API eller är en server action. `sida` är `window.location`.
 */
export function stoppasIForhandsvisning(sida: { pathname: string; origin: string }, url: URL, init?: { headers?: HeadersInit }): boolean {
  if (!sida.pathname.startsWith("/forhandsvisning/")) return false;
  if (url.origin !== sida.origin) return false;
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return true;
  return new Headers(init?.headers).has(SERVER_ACTION);
}

/** Svaret på ett stoppat anrop, i samma form som proxyns fel (`kod`, `error`) och API:ts (`detail.code`). */
export function stoppatSvar(url: URL): Response {
  const text = {
    sv: `Förhandsvisningen svarar inte på ${url.pathname}. Inget anrop lämnar förhandsvisningen.`,
    en: `The preview does not answer ${url.pathname}. No request leaves the preview.`
  };
  return new Response(
    JSON.stringify({
      kod: FORHANDSVISNING_FANGAR_INTE,
      error: text.sv,
      detail: { code: FORHANDSVISNING_FANGAR_INTE, meddelande: text.sv, message: text.en }
    }),
    { status: 404, headers: { "Content-Type": "application/json" } }
  );
}
