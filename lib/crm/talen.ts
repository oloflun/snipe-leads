/**
 * Talen i ytan (planen för den autonoma supportagenten, fas 7, underlagets Ä21): varje
 * nyckeltal på översikterna och varje tal på en menypost, med vad det räknar och var
 * raderna bakom det står. Funktionsgrafen (lib/crm/funktionsgraf.ts) bär dem som `tal`,
 * och hjälpens artiklar om talen skrivs ur grafen (snajp-support/app/tenants/hjalp_funktionsgraf.py),
 * så att hjälpagenten kan förklara ett tal kunden inte hittar raderna till.
 *
 * Varje rad är läst i komponenten som ritar talet och i koden som räknar det. Etiketten är
 * ordagrant den som står på kortet. lib/crm/funktionsgraf.test.ts läser komponenterna och
 * fäller när ett kort saknas här, när en etikett ändrats eller när kortet leder någon
 * annanstans än raderna som står här. Inga filnamn, inga ändpunkter och inga belopp.
 *
 * Ren data: bara typer importeras, så att skriptet och nodens testkörare läser filen.
 */
import type { Localized } from "@/lib/i18n";

/** Var raderna bakom ett tal står: en plats i grafen, och orden inne på sidan som visar just dem. */
export type Talrad = {
  /** Platsens nod i funktionsgrafen: `vy:leads/alla`. */
  nod: string;
  /** Vyn, fliken eller urvalet inne på sidan, med orden på skärmen: "vyn Att bearbeta". */
  ord?: Localized;
};

export type Tal = {
  /** `tal:<platsens nyckel>/<namn>`. */
  id: string;
  /** Platsen där talet står: översikten för ett nyckeltal, menyposten för ett tal i menyn. */
  plats: string;
  /** Ett nyckeltalskort på en översikt, eller ett tal på en post i sidofältet. */
  slag: "nyckeltal" | "meny";
  /** Orden ovanför talet på kortet, eller postens namn för ett tal i menyn. */
  etikett: Localized;
  /** Vad talet räknar. */
  raknar: Localized;
  /** Raden under talet och vad dess tal räknar, när den bär ett eget tal. */
  rad?: Localized;
  /** När kortet står där: en produkt, tillägget eller hur många kort som ryms. Saknas: alltid. */
  nar?: Localized;
  /** Var raderna bakom talet står, i den ordning de räknas. */
  rader: Talrad[];
  /** Platsen kortet leder till när den inte är radernas: Svar från leads öppnar Leads-översikten. */
  lank?: string;
};

export const TAL: Tal[] = [
  // ---- Översikt (Arbetsytan för plattformsadmin): ett kort per del, högst fyra ----------------
  {
    id: "tal:oversikt/kunder",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Kunder", en: "Customers" },
    raknar: { sv: "Bolagen i registret som har relationen Kund.", en: "The companies in the register with the relation Customer." },
    rad: { sv: "Talet efter \"av\" är alla bolag i registret, oavsett relation.", en: "The number after \"of\" is all companies in the register, whatever the relation." },
    nar: { sv: "Med tillägget Snajp CRM.", en: "With the Snajp CRM add-on." },
    rader: [{ nod: "vy:bolag", ord: { sv: "vyn Kund", en: "the view Customer" } }]
  },
  {
    id: "tal:oversikt/svar",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Svar från leads", en: "Replies from leads" },
    raknar: { sv: "Konversationer där ett lead har svarat och svaret inte är läst än.", en: "Conversations where a lead has replied and the reply is not read yet." },
    rad: {
      sv: "Med tillägget Snajp CRM säger raden hur många utkast som väntar på granskning, annars hur många leads du ska återkomma till i dag.",
      en: "With the Snajp CRM add-on the line says how many drafts wait for review, otherwise how many leads to get back to today."
    },
    nar: { sv: "Med Leads.", en: "With Leads." },
    rader: [{ nod: "vy:leads/konversationer", ord: { sv: "fliken Inkorg", en: "the Inbox tab" } }],
    lank: "vy:leads"
  },
  {
    id: "tal:oversikt/arenden",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Ärenden som väntar", en: "Cases waiting" },
    raknar: { sv: "Kundmejl där agentens svar väntar på ert godkännande.", en: "Customer emails where the agent's reply waits for your approval." },
    rad: { sv: "Raden räknar alla kundmejl som kommit in de senaste 28 dygnen.", en: "The line counts every customer email received in the last 28 days." },
    nar: { sv: "Med Support.", en: "With Support." },
    rader: [{ nod: "vy:support/arenden", ord: { sv: "statusen Väntar på godkännande", en: "the status Awaiting approval" } }],
    lank: "vy:support"
  },
  {
    id: "tal:oversikt/uppgifter",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Uppgifter i dag", en: "Tasks today" },
    raknar: {
      sv: "Uppgifter med förfallodag i dag plus de som är försenade: CRM:ets uppgifter och Iris uppgifter på leads.",
      en: "Tasks due today plus the overdue ones: the CRM's tasks and Iris's tasks on leads."
    },
    rad: { sv: "Raden säger hur många av dem som är försenade.", en: "The line says how many of them are overdue." },
    nar: { sv: "Med Leads eller tillägget Snajp CRM. Utan tillägget räknas bara Iris uppgifter.", en: "With Leads or the Snajp CRM add-on. Without the add-on only Iris's tasks count." },
    rader: [
      { nod: "vy:uppgifter" },
      { nod: "vy:leads/alla", ord: { sv: "uppgiften på leadet", en: "the task on the lead" } }
    ]
  },
  {
    id: "tal:oversikt/utkast",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Utkast att granska", en: "Drafts to review" },
    raknar: { sv: "Iris utkast som väntar på ditt ja.", en: "Iris's drafts waiting for your yes." },
    nar: { sv: "Med Leads och utan tillägget Snajp CRM.", en: "With Leads and without the Snajp CRM add-on." },
    rader: [{ nod: "vy:leads/utkast" }]
  },
  {
    id: "tal:oversikt/moten",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Möten bokade", en: "Meetings booked" },
    raknar: { sv: "Konversationer i steget Möte bokat.", en: "Conversations in the step Meeting booked." },
    rad: { sv: "Raden säger hur många av mötena som saknar tid.", en: "The line says how many of the meetings have no time." },
    nar: { sv: "Med Leads och utan tillägget Snajp CRM.", en: "With Leads and without the Snajp CRM add-on." },
    rader: [{ nod: "vy:leads/konversationer", ord: { sv: "urvalet Alla och steget Möte bokat", en: "the view All and the step Meeting booked" } }]
  },
  {
    id: "tal:oversikt/besvarade",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Besvarade av agenten", en: "Answered by the agent" },
    raknar: {
      sv: "Andelen av kundmejlen de senaste 28 dygnen som agenten svarade på, själv eller efter ert godkännande.",
      en: "The share of the customer emails in the last 28 days that the agent answered, on its own or after your approval."
    },
    rad: { sv: "Raden visar talen bakom andelen: besvarade av inkomna.", en: "The line shows the numbers behind the share: answered of received." },
    nar: { sv: "Med Support och utan tillägget Snajp CRM.", en: "With Support and without the Snajp CRM add-on." },
    rader: [{ nod: "vy:support" }]
  },
  {
    id: "tal:oversikt/ratta",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Att rätta", en: "To fix" },
    raknar: {
      sv: "Poster som inte kom in i den senaste avslutade synken, räknat per koppling.",
      en: "Records that did not come in on the latest finished sync, counted per connection."
    },
    nar: { sv: "Med tillägget Snajp CRM, när det finns plats bland korten.", en: "With the Snajp CRM add-on, when there is room among the cards." },
    rader: [{ nod: "vy:synk", ord: { sv: "Körningar, den senaste körningen per koppling", en: "Runs, the latest run per connection" } }]
  },
  {
    id: "tal:oversikt/personer",
    plats: "vy:oversikt",
    slag: "nyckeltal",
    etikett: { sv: "Personer", en: "People" },
    raknar: { sv: "Kontaktpersonerna hos bolagen i registret.", en: "The contacts at the companies in the register." },
    nar: { sv: "Med tillägget Snajp CRM, när det finns plats bland korten.", en: "With the Snajp CRM add-on, when there is room among the cards." },
    rader: [{ nod: "vy:personer" }]
  },

  // ---- Leads-översikt ------------------------------------------------------------------------
  {
    id: "tal:leads/att-bearbeta",
    plats: "vy:leads",
    slag: "nyckeltal",
    etikett: { sv: "Att bearbeta", en: "To work on" },
    raknar: {
      sv: "Leads som inte nått utskick än, utom de provkörda. Ett lead vars utkast du godkänt räknas som bearbetat.",
      en: "Leads that have not reached sending yet, except the test-run ones. A lead whose draft you approved counts as processed."
    },
    rad: {
      sv: "Talet efter \"av\" är alla leads i listan utom de provkörda: de i vyn Att bearbeta och de i vyn Bearbetade tillsammans. Listan öppnar på Att bearbeta, så resten står under Bearbetade.",
      en: "The number after \"of\" is every lead in the list except the test-run ones: those in the view To work on and those in the view Processed together. The list opens on To work on, so the rest are under Processed."
    },
    rader: [
      { nod: "vy:leads/alla", ord: { sv: "vyn Att bearbeta", en: "the view To work on" } },
      { nod: "vy:leads/alla", ord: { sv: "vyn Bearbetade", en: "the view Processed" } }
    ]
  },
  {
    id: "tal:leads/utkast",
    plats: "vy:leads",
    slag: "nyckeltal",
    etikett: { sv: "Utkast att granska", en: "Drafts to review" },
    raknar: { sv: "Iris utkast som väntar på ditt ja.", en: "Iris's drafts waiting for your yes." },
    rader: [{ nod: "vy:leads/utkast" }]
  },
  {
    id: "tal:leads/svar",
    plats: "vy:leads",
    slag: "nyckeltal",
    etikett: { sv: "Svar, 4 veckor", en: "Replies, 4 weeks" },
    raknar: { sv: "Svaren från leads på Iris mejl de senaste fyra veckorna.", en: "The replies from leads to Iris's emails in the last four weeks." },
    rad: { sv: "Raden säger hur många mejl som skickades under samma tid.", en: "The line says how many emails were sent in the same time." },
    rader: [{ nod: "vy:leads/konversationer", ord: { sv: "urvalet Alla", en: "the view All" } }]
  },
  {
    id: "tal:leads/moten",
    plats: "vy:leads",
    slag: "nyckeltal",
    etikett: { sv: "Möten bokade", en: "Meetings booked" },
    raknar: { sv: "Konversationer i steget Möte bokat.", en: "Conversations in the step Meeting booked." },
    rad: {
      sv: "Raden säger hur många av mötena som saknar tid, och hur många leads du ska återkomma till i dag.",
      en: "The line says how many of the meetings have no time, and how many leads to get back to today."
    },
    rader: [{ nod: "vy:leads/konversationer", ord: { sv: "urvalet Alla och steget Möte bokat", en: "the view All and the step Meeting booked" } }]
  },

  // ---- Support-översikt -----------------------------------------------------------------------
  {
    id: "tal:support/inkomna",
    plats: "vy:support",
    slag: "nyckeltal",
    etikett: { sv: "Inkomna ärenden", en: "Incoming cases" },
    raknar: { sv: "Kundmejl som kommit in de senaste 28 dygnen.", en: "Customer emails received in the last 28 days." },
    rad: { sv: "Procenten jämför med de 28 dygnen innan.", en: "The percentage compares with the 28 days before." },
    rader: [{ nod: "vy:support/arenden" }]
  },
  {
    id: "tal:support/besvarade",
    plats: "vy:support",
    slag: "nyckeltal",
    etikett: { sv: "Besvarade av agenten", en: "Answered by the agent" },
    raknar: {
      sv: "Andelen av kundmejlen de senaste 28 dygnen som agenten svarade på, själv eller efter ert godkännande.",
      en: "The share of the customer emails in the last 28 days that the agent answered, on its own or after your approval."
    },
    rad: {
      sv: "Raden visar besvarade av inkomna, och hur många som gick till en människa: lämnade över, tagna över eller avvisade.",
      en: "The line shows answered of received, and how many went to a person: handed over, taken over or rejected."
    },
    rader: [{ nod: "vy:support/arenden" }]
  },
  {
    id: "tal:support/svarstid",
    plats: "vy:support",
    slag: "nyckeltal",
    etikett: { sv: "Svarstid, median", en: "Response time, median" },
    raknar: { sv: "Mediantiden från att kundmejlet kom in till svaret, de senaste 28 dygnen.", en: "The median time from the customer email arriving to the reply, in the last 28 days." },
    rad: { sv: "Raden säger hur stor del som besvarades inom en timme.", en: "The line says how large a share was answered within an hour." },
    rader: [{ nod: "vy:support/arenden" }]
  },
  {
    id: "tal:support/vantar",
    plats: "vy:support",
    slag: "nyckeltal",
    etikett: { sv: "Väntar på dig", en: "Waiting for you" },
    raknar: { sv: "Kundmejl där agentens svar väntar på ert godkännande.", en: "Customer emails where the agent's reply waits for your approval." },
    rad: { sv: "Raden säger hur länge det äldsta har väntat.", en: "The line says how long the oldest has waited." },
    rader: [{ nod: "vy:support/arenden", ord: { sv: "statusen Väntar på godkännande", en: "the status Awaiting approval" } }]
  },

  // ---- Talen i menyn --------------------------------------------------------------------------
  {
    id: "tal:meny/leadsnotiser",
    plats: "vy:leads/konversationer",
    slag: "meny",
    etikett: { sv: "Konversationer", en: "Conversations" },
    raknar: {
      sv: "Olästa notiser från Iris: svar från leads, svarsutkast och möten. Samma tal står på klockan i sidhuvudet och på fliken Inkorg.",
      en: "Unread notifications from Iris: replies from leads, reply drafts and meetings. The same number is on the bell in the page header and on the Inbox tab."
    },
    nar: { sv: "Med Leads. På posten Konversationer läggs talet från fliken Samtal till.", en: "With Leads. On the Conversations item the number from the Calls tab is added." },
    rader: [{ nod: "vy:leads/konversationer", ord: { sv: "fliken Inkorg", en: "the Inbox tab" } }]
  },
  {
    id: "tal:meny/ringidag",
    plats: "vy:leads/samtal",
    slag: "meny",
    etikett: { sv: "Samtal", en: "Calls" },
    raknar: { sv: "Samtal att ringa i dag, i återkopplingen och i ringlistan.", en: "Calls to make today, in the follow-up and in the call list." },
    nar: { sv: "Med Leads. Talet står på fliken Samtal och läggs till talet på Konversationer i sidofältet.", en: "With Leads. The number is on the Calls tab and is added to the number on Conversations in the sidebar." },
    rader: [{ nod: "vy:leads/samtal" }]
  },
  {
    id: "tal:meny/overlamnade",
    plats: "vy:support/overlamnade",
    slag: "meny",
    etikett: { sv: "Överlämnade", en: "Handed over" },
    raknar: { sv: "Samtal som supportagenten lämnat över där kunden väntar på svar.", en: "Conversations the support agent handed over where the customer is waiting for a reply." },
    nar: { sv: "Med Support.", en: "With Support." },
    rader: [{ nod: "vy:support/overlamnade" }]
  }
];
