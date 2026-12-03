/**
 * Bolagen en körning hittar när besökaren startar den själv, i förhandsvisningen
 * och i den publika demon (steg 5.22, Antons beslut 2026-12-03: demon är CRM:et
 * med förhandsvisningens exempeldata).
 *
 * Förut levererade en startad körning två bolag som redan stod i listan (ett av
 * dem redan kontaktat), så flödet gick inte att följa: inget nytt dök upp. Nu
 * lägger sökjobbet nya bolag överst i Iris leads (nyast först), de står under
 * Research pågår, blir bedömda och får ett utkast som väntar på granskning, i
 * jobbkönas takt (`framat` i svar/iris.ts). Samma rader syns i körningens egen
 * sida, i Utkast och i leadets panel. Allt i webbläsaren; ingenting skickas.
 *
 * Påhittade bolag, personer och adresser (domänen .test, numren 070-174 06 8x),
 * märkta som exempel här och bara här. Utkasten håller samma nivå som
 * svar/iris-utkast.ts (docs/UTKASTKEDJAN-REFERENS-2026-10-16.md): ämnesraden
 * utan bolagets namn och produkten, hälsningen efter kontakten, ett möte som mål.
 * Bolagen tar slut efter sex; en körning därefter levererar som förut.
 */
import { EGNA_UTKAST, RADER, nyttId, type Rad } from "./iris";
import { KORNINGSBOLAG } from "./korningsbolag-data";

const ascii = (s: string) => s.toLowerCase().replace(/[åä]/g, "a").replace(/ö/g, "o").replace(/é/g, "e").replace(/[^a-z]+/g, "");

let nasta = 0;

/**
 * Lägger upp till `antal` nya bolag i Iris leads som en körnings research, och ger raderna.
 * De står under Research pågår och blir klara en efter en (`klart_vid`). Tom när bolagen tagit slut.
 */
export function nyaKorningsrader(antal: number): Rad[] {
  const ut: Rad[] = [];
  const nu = Date.now();
  while (ut.length < antal && nasta < KORNINGSBOLAG.length) {
    const b = KORNINGSBOLAG[nasta];
    const doman = `${ascii(b.namn.replace(/ AB$/, ""))}.test`;
    EGNA_UTKAST.set(b.namn, b.utkast);
    const rad: Rad = {
      id: nyttId("8100"),
      company_name: b.namn,
      contact_name: b.kontakt,
      contact_role: b.roll,
      contact_email: b.kontakt ? `${ascii(b.kontakt.split(" ")[0])}@${doman}` : `info@${doman}`,
      contact_phone: `+4670174068${nasta}`,
      status: "researching",
      origin: "manual",
      niva: null,
      qualified: null,
      score_total: null,
      icp_fit: null,
      created_at: new Date(nu + ut.length).toISOString(),
      senaste_handelse_at: new Date(nu + ut.length).toISOString(),
      website: `https://${doman}`,
      ort: b.ort,
      orgnr: `55991${String(20000 + nasta * 311).slice(-5)}`,
      sni: nasta % 2 ? "43221" : "56101",
      anstallda: b.anstallda,
      motivering: null,
      disqualifiers: null,
      arkiverad_at: null,
      pafylld: false,
      pafylld_skal: null,
      // Webbplatsbedömningen är hemlig och finns aldrig i demon (svar/iris.ts: webbSynlig); här finns ingen alls.
      webbrevision: null,
      utkast_status: "saknas",
      utkast_skal: null,
      queue_item_id: null,
      skickas_tidigast: null,
      skickat_at: null,
      amne: null,
      brodtext: null,
      // Researchen och utkastet blir klara en efter en, som när jobbkön tar dem i tur.
      klart_vid: nu + 5000 + ut.length * 6000,
      jobb: "research"
    };
    RADER.push(rad);
    ut.push(rad);
    nasta += 1;
  }
  return ut;
}
