/**
 * Var chattknappen i hörnet (components/snajp/ChattKnapp.tsx) står, skilt från
 * komponenten så att regeln går att pröva utan React.
 *
 * Inte på sidor som själva är en chatt (`/embed` är kundens widget, `/chat` den
 * publika supportlänken), och inte på sidorna i CrmRam (`/dashboard`, `/admin`
 * och förhandsvisningen av CRM:et; den gamla CRM-adressen omdirigeras dit): där
 * monterar CrmRam en egen knapp som öppnar Hjälprutan. Två knappar i samma hörn
 * hade varit en för mycket. Förhandsvisningen av hörnets lägen
 * (`/forhandsvisning/startchatt`) monterar sin egen knapp i det läge den visar.
 */
const UTAN_KNAPP = [
  /^\/embed(\/|$)/,
  /^\/chat(\/|$)/,
  /^\/dashboard(\/|$)/,
  /^\/admin(\/|$)/,
  /^\/forhandsvisning\/crm(\/|$)/,
  // Hörnets lägen i förhandsvisningen (uppgift 4.5): sidan visar sin egen knapp i det valda läget.
  /^\/forhandsvisning\/startchatt(\/|$)/
];

export function chattknappPaSidan(sokvag: string | null): boolean {
  if (!sokvag) return true;
  return !UTAN_KNAPP.some((monster) => monster.test(sokvag));
}
