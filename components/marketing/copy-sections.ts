import type { Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";

/**
 * Extra selling sections for the image-led and graphic-led landing variants.
 *
 * Written with copywriting (problem before solution, objection handling, one
 * idea per section), reworked with copy-editing (the seven sweeps, chiefly
 * So What and Specificity), then finished with humanizer on the English and
 * humanizer-svenska on the Swedish.
 *
 * ## Etiketter som är tomma
 *
 * `problemLabel` och `placeLabel` är tomma strängar. De bar tidigare orden
 * "Problemet" och "Var det kommer ifrån" över respektive rubrik, och båda är
 * borttagna på begäran. De ligger kvar som fält i stället för att tas bort ur
 * typen: renderingen hoppar över en tom etikett, och en framtida rubrik kan
 * återfå sin överrad utan att markup ändras. Se `Label`-anropen i
 * LandingPhoto.
 *
 * Binding rules unchanged: no fabricated proof, no em-dashes in either language.
 */

export type Objection = { q: Localized; a: Localized };

export type SectionCopy = {
  statementLabel: Localized;
  statement: Localized;
  problemLabel: Localized;
  problemHeading: Localized;
  problemBody: Localized;
  problemPoints: Localized[];
  placeLabel: Localized;
  placeHeading: Localized;
  placeBody: Localized;
  objectionsHeading: Localized;
  objections: Objection[];
};

const TOM: Localized = { sv: "", en: "" };

const leads: SectionCopy = {
  statementLabel: { sv: "Så tänker vi", en: "How we see it" },
  statement: {
    sv: "Effektiv kundhantering kommer alltid vara en prioritering.",
    en: "Handling customers efficiently will always be a priority."
  },
  problemLabel: TOM,
  problemHeading: {
    sv: "En agent som hanterar *allt*.",
    en: "One agent that handles *all of it*."
  },
  problemBody: {
    sv: "Slipp samma mailutskick till fyrtio bolag, tre svarar, samma sak veckan efter. Problemet är inte vad du skriver. Problemet är att researchen efter bra leads tar tiden du inte har.",
    en: "No more sending the same mailshot to forty companies, three replying, and the same thing again the week after. The problem is not what you write. The problem is that researching good leads takes the time you do not have."
  },
  problemPoints: [
    {
      sv: "Att läsa in sig på ett bolag tar tjugo minuter. Gånger fyrtio bolag.",
      en: "Reading up on one company takes twenty minutes. Times forty companies."
    },
    {
      sv: "När du hunnit skriva har tajmingen ofta hunnit gå över.",
      en: "By the time the email is written, the moment has often passed."
    },
    {
      sv: "Mallen, som ofta förblir densamma, ändras hos oss på ett knapptryck.",
      en: "The template, which usually stays the same, changes here at the press of a button."
    }
  ],
  placeLabel: TOM,
  /* The accent word carries the section. The two offices sit in the body and
     the heading stays short enough to hold at 15ch. */
  placeHeading: {
    sv: "Byggt i Göteborg, för bolag som vill *effektivisera arbetet*.",
    en: "Built in Gothenburg, for companies that want to *work more efficiently*."
  },
  placeBody: {
    sv: "Vi sitter i Göteborg och Umeå och jobbar med bolag i hela landet.",
    en: "We work from Gothenburg and Umeå, with companies across the country."
  },
  objectionsHeading: {
    sv: "Frågor och *Svar*.",
    en: "Questions and *answers*."
  },
  objections: [
    {
      q: { sv: "Hur skiljer sig det här från massutskick?", en: "How is this different from mass emailing?" },
      a: {
        sv: "Iris väljer bolag utifrån er målgrupp och skriver varje mejl utifrån bolagets egen webbplats. Ni bestämmer hur mycket som skickas automatiskt, och de tre första utskicken granskar ni alltid.",
        en: "Iris selects companies from your target audience and writes each email from the company's own website. You decide how much is sent automatically, and you always review the first three sends."
      }
    },
    {
      q: { sv: "Var kommer uppgifterna ifrån?", en: "Where does the data come from?" },
      a: {
        sv: "Urvalet görs ur bolagsregistret, efter bransch, ort och storlek. Kontaktuppgifter och det mejlet bygger på hämtas från bolagets egen webbplats. Uppgifter om privatpersoner används inte.",
        en: "The selection is made from the company register, by industry, location and size. Contact details and what the email builds on come from the company's own website. Information about private individuals is not used."
      }
    },
    {
      q: { sv: "Hur hanteras kunduppgifterna?", en: "How is customer data handled?" },
      a: {
        sv: "Ni är personuppgiftsansvariga och Snajp är personuppgiftsbiträde, under ett personuppgiftsbiträdesavtal. Uppgifterna används bara för att agenterna ska arbeta för er räkning och lagras inom EU. Våra underleverantörer står med namn i integritetspolicyn.",
        en: "You are the data controller and Snajp is the data processor, under a data processing agreement. The data is used only for the agents to work on your behalf and is stored in the EU. Our sub-processors are named in the privacy policy."
      }
    }
  ]
};

const support: SectionCopy = {
  statementLabel: { sv: "Så tänker vi", en: "How we see it" },
  statement: {
    sv: "Ett svar som gissar är sämre än inget svar.",
    en: "An answer that guesses is worse than no answer."
  },
  problemLabel: TOM,
  problemHeading: {
    sv: "En agent som hanterar *allt*.",
    en: "One agent that handles *all of it*."
  },
  problemBody: {
    sv: "Samma fyra ärenden, om och om igen. Någon måste ändå läsa varje mejl för att veta vilket som är brådskande, och den någon hinner sällan med det som faktiskt kräver en människa.",
    en: "The same four cases, over and over. Someone still has to read every email to know which one is urgent, and that someone rarely gets to the cases that genuinely need a person."
  },
  problemPoints: [
    {
      sv: "Sorteringen tar den första timmen av varje arbetsdag.",
      en: "Triage takes the first hour of every working day."
    },
    {
      sv: "Det brådskande ärendet ligger under nio som inte är det.",
      en: "The urgent case sits underneath nine that are not."
    },
    {
      sv: "Svaren finns redan skrivna, men i fel dokument.",
      en: "The answers are already written, just in the wrong document."
    }
  ],
  placeLabel: TOM,
  placeHeading: {
    sv: "Svarar på svenska, med *era* ord.",
    en: "Answers in Swedish, in *your* words."
  },
  placeBody: {
    sv: "Agenterna hämtar formuleringarna ur er kunskapsbas, så tonen blir er egen och inte en översättning. Kunden märker att svaret kommer från er, inte från en generisk assistent.",
    en: "The agents take their phrasing from your knowledge base, so the tone is yours rather than a translation. The customer can tell the reply came from you and not from a generic assistant."
  },
  objectionsHeading: {
    sv: "Frågor och *Svar*.",
    en: "Questions and *answers*."
  },
  objections: [
    {
      q: { sv: "Kan supportagenten svara fel?", en: "Can the support agent answer wrongly?" },
      a: {
        sv: "Agenten svarar bara på det som har stöd i er kunskapsbas. När underlaget inte räcker lämnas ärendet till en handläggare hos er i stället för att agenten gissar.",
        en: "The agent answers only what your knowledge base supports. When the material is not enough, the case goes to someone on your team instead of the agent guessing."
      }
    },
    {
      q: { sv: "Vad händer med en riktigt arg kund?", en: "What about a genuinely angry customer?" },
      a: {
        sv: "Den eskalerar direkt. Återbetalning, juridik och GDPR går alltid till en människa, med hela ärendehistoriken bifogad så ingen behöver börja om.",
        en: "It escalates at once. Refunds, legal matters and GDPR always go to a person, with the full case history attached so nobody starts over."
      }
    },
    {
      q: { sv: "Märker kunden att det är en agent?", en: "Can the customer tell it is an agent?" },
      a: {
        sv: "Ja. Varje svar är märkt som skrivet av en AI-agent, så att kunden vet vem som svarar.",
        en: "Yes. Every reply is labelled as written by an AI agent, so the customer knows who is answering."
      }
    }
  ]
};

/**
 * Bokföringen. Invändningarna är hårdare ställda än för de två andra, och det
 * är avsiktligt: en läsare som funderar på att låta en maskin röra sin
 * bokföring har rätt att få de obekväma frågorna besvarade på sidan, inte
 * efter köpet.
 */
const bokforing: SectionCopy = {
  statementLabel: { sv: "Så tänker vi", en: "How we see it" },
  statement: {
    sv: "Kvitton är inte svåra. De är många – och många är det som blir liggande.",
    en: "Receipts are not hard. They are many – and many is what gets left lying."
  },
  problemLabel: TOM,
  problemHeading: {
    sv: "Kvittona ligger kvar tills det är *för sent*.",
    en: "Receipts sit there until it is *too late*."
  },
  problemBody: {
    sv: "Kvitton i plånboken, fakturor i mejlen, ett kontoutdrag som ska stämma – ingen enskild sak tar lång tid. Men allt på en gång, varje månad, i tid, är det som sällan blir av.",
    en: "Receipts in your wallet, invoices in your inbox, a bank statement that has to add up – no single task takes long. But all of it at once, every month, on time, is what rarely happens."
  },
  problemPoints: [
    {
      sv: "Ett kvitto tar två minuter att hantera. Gånger hundra kvitton per kvartal blir det snabbt en hel arbetsdag.",
      en: "One receipt takes two minutes to handle. Times a hundred receipts a quarter, that quickly becomes a full working day."
    },
    {
      sv: "Ett borttappat kvitto är ett avdrag ni går miste om.",
      en: "A lost receipt is a deduction you miss out on."
    },
    {
      sv: "Momsen ska stämma på öret – något som sällan lyckas för hand.",
      en: "The VAT has to be right to the öre – something that rarely works out by hand."
    }
  ],
  placeLabel: TOM,
  placeHeading: {
    sv: "Lokalt *team* / *support*",
    en: "Local *team* / *support*"
  },
  placeBody: {
    sv: "Vi sitter i Göteborg och Umeå – inte någon annanstans. Frågor besvaras av dem som bygger produkten, inte en supportkö.",
    en: "We work from Gothenburg and Umeå – nowhere else. Questions are answered by the people building the product, not a support queue."
  },
  objectionsHeading: {
    sv: "Det ni undrar",
    en: "What you are wondering"
  },
  objections: [
    {
      q: {
        sv: "Måste jag koppla min mejl?",
        en: "Do I have to connect my mailbox?"
      },
      a: {
        sv: "Nej, du kan ladda upp kvitton manuellt. Men kopplingen är poängen: kvitton som kommer med mejlen läses in av sig själva. Åtkomsten är read-only och kan tas bort när som helst.",
        en: "No, you can upload receipts manually. But the connection is the point: receipts that arrive by mail read themselves in. Access is read-only and can be revoked at any time."
      }
    },
    {
      q: {
        sv: "Kan jag lita på siffrorna?",
        en: "Can I trust the numbers?"
      },
      a: {
        sv: "Modellen räknar aldrig. Den läser av vad som står på kvittot, och all aritmetik görs i kod med exakta decimaltal. Ett kvitto med otydligt belopp eller utländsk valuta flaggas för granskning i stället för att gissas fram.",
        en: "The model never calculates. It reads what the receipt says, and all arithmetic runs in code with exact decimals. A receipt with an unclear amount or a foreign currency is flagged for review instead of being guessed."
      }
    },
    {
      q: {
        sv: "Ersätter den min redovisningskonsult?",
        en: "Does it replace my accountant?"
      },
      a: {
        sv: "Nej. Den sköter förarbetet så att ni har koll själva, med eller utan konsult.",
        en: "No. It handles the preparation so you stay on top of things yourselves, with or without a consultant."
      }
    },
    {
      q: {
        sv: "Vad händer med mina mejl?",
        en: "What happens to my mail?"
      },
      a: {
        sv: "De läses med read-only-åtkomst och mejltexten sparas aldrig — det som lagras är de utlästa kvittofälten, avsändare och ämnesrad samt en kontrollsumma. Inget delas med tredje part utöver den AI-tjänst som tolkar kvittotexten, under personuppgiftsbiträdesavtal.",
        en: "They are read with read-only access and the mail body is never stored — what is kept are the extracted receipt fields, sender and subject line, and a checksum. Nothing is shared with third parties beyond the AI service that interprets the receipt text, under a data processing agreement."
      }
    }
  ]
};

export const sectionCopy: Record<ProductKey, SectionCopy> = {
  leads,
  support,
  bookkeeping: bokforing
};

/**
 * Startsidans frågor, för båda agenterna (Anton 2026-11-07: "texten för dessa
 * anpassade utifrån bägge agenterna"). Samma godkända frågor och svar som på
 * /leads och /support, valda så att varje agent får sin vanligaste invändning
 * och dataskyddet, som gäller båda, står sist. Här och inte i Startsida.tsx:
 * app/page.tsx läser listan till sitt FAQPage-schema, och en server-
 * komponent får inte värden ur en klientmodul.
 */
export const hemFragor: Objection[] = [
  leads.objections[0],
  support.objections[0],
  support.objections[2],
  leads.objections[2]
];

export const imagery = {
  /**
   * Photographs are vendored into `public/photos` rather than hotlinked. Each was
   * sourced from Unsplash, verified to load, and looked at before selection; the
   * originals were then downsized and re-encoded to WebP. Credits live in
   * `public/photos/credits.json`.
   *
   * The two Stockholm photographs were replaced when the place copy moved to
   * Göteborg. The old pairing put a Gamla stan street next to the words "built
   * in Malmö" and nobody caught it for a whole session: a place claim and a
   * photograph of a place are the same claim made twice.
   */
  hero: {
    src: "/photos/goteborg-golden.webp",
    alt: {
      sv: "Göteborg sett från höjden i gyllene kvällsljus",
      en: "Gothenburg seen from above in golden evening light"
    }
  },
  street: {
    src: "/photos/haga.webp",
    alt: {
      sv: "Kullerstensgata i Haga med landshövdingehus",
      en: "A cobblestone street in Haga, Gothenburg"
    }
  },
  grid: {
    src: "/photos/facade.webp",
    alt: { sv: "Fasad med rader av identiska fönster", en: "A facade of identical repeating windows" }
  },
  desk: {
    src: "/photos/desk.webp",
    alt: {
      sv: "Skandinaviskt skrivbord i dagsljus",
      en: "A Scandinavian desk in daylight"
    }
  }
} as const;

/** Kept as a single seam so the source can move again without touching markup. */
export function photo(src: string): string {
  return src;
}

/**
 * Smalare varianter av fotona, så att en telefon inte hämtar ett 2000 px brett
 * original för en bild som visas 600 px bred. Skapade med ImageMagick ur
 * originalen (`-resize <w>x -quality 78`), se public/photos/ATTRIBUTION.md.
 * `full` är originalets bredd; `w`-talen är det webbläsaren väljer efter.
 */
const SMALA: Record<string, { fil: string; w: number; full: number }> = {
  "/photos/goteborg-golden.webp": { fil: "/photos/goteborg-golden-1280.webp", w: 1280, full: 2200 },
  "/photos/haga.webp": { fil: "/photos/haga-1100.webp", w: 1100, full: 2000 },
  "/photos/facade.webp": { fil: "/photos/facade-1200.webp", w: 1200, full: 2000 },
  "/photos/desk.webp": { fil: "/photos/desk-900.webp", w: 900, full: 1762 }
};

/** `srcSet` för ett foto, eller undefined för en bild utan smal variant. */
export function photoSet(src: string): string | undefined {
  const smal = SMALA[src];
  return smal ? `${smal.fil} ${smal.w}w, ${src} ${smal.full}w` : undefined;
}

/**
 * `sizes` per plats på sidan: hur bred bilden faktiskt RITAS, inte hur bred
 * rutan är. Alla fyra är beskurna med object-cover, så ett högt och smalt
 * utsnitt ritar bilden bredare än skärmen (hjälten på mobil är 420 px hög och
 * därmed 630 px bred). Fotona med parallax ritas dessutom 12 % större.
 */
export const photoSizes = {
  hjalte: "(max-width: 767px) 630px, (max-aspect-ratio: 3/2) 150vh, 100vw",
  gata: "(max-width: 767px) 640px, 1010px",
  band: "(max-width: 767px) 620px, 100vw",
  bord: "112vw"
} as const;
