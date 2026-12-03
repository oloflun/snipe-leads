/**
 * Bolagen en körning hittar när besökaren startar den själv (svar/korningsbolag.ts),
 * som ren data utan andra importer än typen, så att `node --test` kan läsa dem
 * (lib/demo/demoflode.test.ts). Påhittade bolag, personer och adresser.
 */
import type { Exempelutkast } from "./iris-utkast";

/**
 * `orgnr`: påhittat i 5599-serien och med FEL kontrollsiffra (Luhn), så att det aldrig
 * kan vara ett riktigt bolags nummer (testat i lib/demo/demoflode.test.ts).
 */
export type Korningsbolag = { namn: string; ort: string; kontakt: string | null; roll: string | null; anstallda: number; orgnr: string; utkast: Exempelutkast };

export const KORNINGSBOLAG: readonly Korningsbolag[] = [
  {
    namn: "Låtsasbagarna AB",
    ort: "Sundsvall",
    kontakt: "Tove Exempelsdotter",
    roll: "VD",
    anstallda: 14,
    orgnr: "5599120000",
    utkast: {
      signal: "Bageriet har öppnat ett andra café i centrum och tar beställningar på tårtor per telefon.",
      amne: "Tårtbeställningarna i höst",
      brodtext:
        "Hej Tove,\n\n" +
        "Med två caféer ringer tårtbeställningarna nu till två ställen, och den som svarar står ofta vid ugnen.\n\n" +
        "Om samtalen gick till det café där någon är ledig, och den som ringde fick ett sms när ingen kunde svara, skulle det göra höstens beställningar enklare för dig?"
    }
  },
  {
    namn: "Provhuset Ventilation AB",
    ort: "Västerås",
    kontakt: "Nils Provberg",
    roll: "Ägare",
    anstallda: 22,
    orgnr: "5599120311",
    utkast: {
      signal: "Ventilationsfirma som tecknat serviceavtal med tre bostadsrättsföreningar i år och söker en servicetekniker.",
      amne: "Felanmälningarna från föreningarna",
      brodtext:
        "Hej Nils,\n\n" +
        "Tre nya serviceavtal betyder att styrelserna ringer dig direkt när ventilationen krånglar, ofta efter kontorstid.\n\n" +
        "Vår molnväxel kan ge avtalen ett eget nummer som går till den tekniker som har jouren, och du ser i efterhand hur snabbt varje anmälan togs om hand. Det brukar vara det föreningarna frågar efter vid uppföljningen.\n\n" +
        "Hör av dig, så tar vi tjugo minuter och går igenom hur det ser ut hos dig i dag."
    }
  },
  {
    namn: "Exempelvarvet AB",
    ort: "Karlskrona",
    kontakt: null,
    roll: null,
    anstallda: 9,
    orgnr: "5599120623",
    utkast: {
      signal: "Båtvarv som tar emot vinterförvaring och bokar upptagning per telefon under hösten.",
      amne: "Upptagningen i oktober",
      brodtext:
        "Hej,\n\n" +
        "I oktober vill alla båtägare ha sin upptagning bokad samma vecka, och telefonen ringer medan ni står vid kranen.\n\n" +
        "Vi har en växel där den som ringer kan välja upptagning, förvaring eller verkstad och hamnar hos rätt person, och ett missat samtal blir ett sms tillbaka. Nya kunder får de två första månaderna utan månadsavgift.\n\n" +
        "Passar det med ett kort samtal nästa vecka?"
    }
  },
  {
    namn: "Påhittat Glas AB",
    ort: "Jönköping",
    kontakt: "Hedda Låtsasson",
    roll: "Kontorschef",
    anstallda: 31,
    orgnr: "5599120933",
    utkast: {
      signal: "Glasmästeri som har flyttat kontoret till nya lokaler och samtidigt bytt till ett nytt ärendesystem.",
      amne: "Efter flytten",
      brodtext:
        "Hej Hedda,\n\n" +
        "En flytt och ett nytt ärendesystem samma höst är mycket att få på plats, och telefonin brukar vara det som blir kvar sist.\n\n" +
        "Om växeln visade vem i butiken som är ledig och kopplade glasakuten till montören i tjänst, skulle det spara dig tid?"
    }
  },
  {
    namn: "Skisslinjen Bemanning AB",
    ort: "Norrköping",
    kontakt: "Omar Exempelsson",
    roll: "VD",
    anstallda: 47,
    orgnr: "5599121244",
    utkast: {
      signal: "Bemanningsföretag som annonserar efter fyra rekryterare och öppnat ett kontor i Linköping.",
      amne: "Kandidaterna som ringer",
      brodtext:
        "Hej Omar,\n\n" +
        "Fyra nya rekryterare och ett kontor till betyder fler kandidater som ringer och undrar hur det gick, och fler samtal som hamnar hos fel person.\n\n" +
        "Vår molnväxel låter kandidater och kunder ringa samma nummer men komma till sin egen kontaktperson, oavsett vilket kontor hon sitter på. Du ser också vilka samtal som aldrig blev besvarade.\n\n" +
        "Vill du att vi tar ett kort samtal om hur samtalen tas emot i dag?"
    }
  },
  {
    namn: "Attrappgården Trädgård AB",
    ort: "Kalmar",
    kontakt: "Lisa Påhittsberg",
    roll: "Ägare",
    anstallda: 6,
    orgnr: "5599121555",
    utkast: {
      signal: "Trädgårdsföretag som börjat sälja skötselavtal till företagsparker och söker säsongsanställda.",
      amne: "Skötselavtalen till våren",
      brodtext:
        "Hej Lisa,\n\n" +
        "Skötselavtal med företagsparker gör att fastighetsförvaltare ringer dig mitt i en plantering.\n\n" +
        "Om samtalen gick till den som har avtalet just den dagen, och du fick en lista på missade samtal på kvällen, skulle det fungera för dig?"
    }
  }
];
