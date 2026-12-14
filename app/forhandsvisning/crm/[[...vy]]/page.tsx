import { cookies } from "next/headers";
import { CrmForhandsvisning } from "../Forhandsvisning";
import { nyNyckel } from "@/lib/crm/adress";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import "@/lib/fonts-rubrik";

/**
 * Aldrig i ett sökindex (steg 6.1, UI-28, SEC-34): sidan visar hela produkten
 * med påhittad data. robots.ts stänger dessutom /forhandsvisning i produktionen.
 * Om sidan alls ska nås på produktionens domän är Antons beslut (UI-28).
 */
export const metadata = { robots: { index: false, follow: false } };

/**
 * Förhandsvisning (2026-11-25): Snajp CRM med påhittade bolag, ingen databas
 * och ingen inloggning. /forhandsvisning/crm/oversikt (start), /bolag,
 * /personer, /affarer, /uppgifter, /synk, /sparrar och /utvecklare. Vägar i flera
 * led (`leads/alla`) går vidare hela, så att vyer under en grupp går att visa,
 * också inställningarnas sektioner (`installningar/iris`, steg 5.1).
 * Temat följer samma cookie som resten av appen.
 *
 * Lägen i adressen: `?vy=kund` (kundens nivå), `?besok=1` (kundbesök),
 * `?roll=lasare` (läsroll), `?roll=saljare|admin|agare` (kundens roll i rolltabellen, planen
 * P11; `&korIris=1` ger säljaren körrätt, `&insyn=tom` ger säljaren eller läsaren ingen insyn),
 * `?demo=1` (adminens demovy), `?demo=yta`
 * (demoarbetsyta), `?produkter=support` (arbetsytans produkter) och
 * `?tillagg=saknas` (arbetsytan saknar tillägget) och `?listtillagg=saknas` (utan Leadslistor).
 * `?granskare=1` visar granskarens session (K2): kundens sidor som rapportören ser dem, med
 * `&roll=agare|admin|saljare|lasare` för rapportörens roll (ägaren som standard), skrivskyddat och
 * utan inloggning. En vy granskaren inte får öppna (`/admin?granskare=1`) visar proxyns 404.
 * Testkundens läge (steg 7 C) läses i webbläsaren, inte här: `?testlage=1` (testläge med körningar
 * kvar i dag) och `?testlage=slut` (taket nått), se svar/testlage.ts. Utan parametern svarar
 * förhandsvisningen som för en vanlig kund.
 * Svarspaketet (uppgift 3.4) läses också i webbläsaren: `?svarspaket=exempel|exempel-tom|exempel-fel`
 * (sidan Bolag) eller `?svarspaket=/sokvag/paket.json`, se svar/svarspaket.ts.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ vy?: string[] }>; searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  // En sparad länk med nycklarna före steg 7 (`iris/leads`, `kundtjanst`) visar samma vy.
  const vy = nyNyckel(((await params).vy ?? []).map((d) => decodeURIComponent(d)).join("/")) || "oversikt";
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);
  const fraga = await searchParams;
  const ett = (nyckel: string) => {
    const v = fraga[nyckel];
    return Array.isArray(v) ? v[0] : v;
  };
  const produkter = ett("produkter");
  return (
    <CrmForhandsvisning
      tema={tema}
      vy={vy}
      utanTillagg={ett("tillagg") === "saknas"}
      lagen={{
        kund: ett("vy") === "kund",
        besok: ett("besok") === "1",
        lasare: ett("roll") === "lasare",
        roll: (["agare", "admin", "saljare", "lasare"] as const).find((r) => r === ett("roll")) ?? null,
        korIris: ett("korIris") === "1",
        insynTom: ett("insyn") === "tom",
        demo: ett("demo") === "1" ? "vy" : ett("demo") === "yta" ? "yta" : null,
        produkter: produkter != null ? produkter.split(",").filter(Boolean) : null,
        utanListtillagg: ett("listtillagg") === "saknas",
        granskare: ett("granskare") === "1"
      }}
    />
  );
}
