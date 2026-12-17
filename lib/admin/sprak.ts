import type { Locale, Localized } from "@/lib/i18n";

/**
 * Adminytans texter på svenska och engelska.
 *
 * ## Varför de ligger samlade här och inte i komponenterna
 *
 * `lib/i18n.tsx` bär appens GEMENSAMMA copy — navigation, knappar, statusord.
 * Adminytans texter är många, långa och används på ett enda ställe var; hade
 * de lagts i samma ordbok hade den gemensamma ordboken blivit en adminordbok
 * med lite navigation i.
 *
 * Alternativet — `text({ sv: "…", en: "…" })` direkt i JSX — prövades och gör
 * tabellrubriker oläsbara: en rad med nio kolumnrubriker blev nio inbäddade
 * objekt i en map. Här står svenskan och engelskan bredvid varandra, vilket
 * också är det enda sättet att SE att en text saknar sin översättning.
 *
 * Nyckelnamnen är svenska av samma skäl som resten av kodbasen är det.
 */

export const ADMIN: Record<string, Localized> = {
  /* -------------------------------------------------- Översikt */
  oversiktRubrik: { sv: "Admin-översikt", en: "Admin overview" },
  manadsintakt: { sv: "Månadsintäkt", en: "Monthly revenue" },
  uppskattadKostnad: { sv: "Uppskattad kostnad", en: "Estimated cost" },
  tokensAllaKunder: { sv: "Tokens, alla kunder", en: "Tokens, all customers" },
  marginal: { sv: "Marginal", en: "Margin" },
  ingenIntakt: { sv: "Ingen intäkt att räkna på", en: "No revenue to measure against" },
  intaktMinusToken: { sv: "Intäkt minus tokenkostnad", en: "Revenue minus token cost" },
  kraverAtgard: { sv: "Kräver åtgärd", en: "Needs attention" },

  /* -------------------------------------------------- Kolumner */
  kolKund: { sv: "Kund", en: "Customer" },
  kolPaket: { sv: "Paket", en: "Plan" },
  kolArenden: { sv: "Ärenden", en: "Tickets" },
  kolKorningar: { sv: "Körningar", en: "Runs" },
  kolTokens: { sv: "Tokens", en: "Tokens" },
  kolKostnad: { sv: "Kostnad", en: "Cost" },
  kolMarginal: { sv: "Marginal", en: "Margin" },
  kolFel: { sv: "Fel", en: "Errors" },
  kolSlug: { sv: "Slug", en: "Slug" },
  kolKundSedan: { sv: "Kund sedan", en: "Customer since" },
  kolAvtal: { sv: "Avtal", en: "Contract" },
  kolTrial: { sv: "Trial", en: "Trial" },
  kolSenastAktiv: { sv: "Senast aktiv", en: "Last active" },

  /* -------------------------------------------------- Hälsa */
  halsaBra: { sv: "Bra", en: "Healthy" },
  halsaOk: { sv: "Håll koll", en: "Watch" },
  halsaDalig: { sv: "Åtgärda", en: "Act now" },
  halsaTyst: { sv: "Tyst", en: "Dormant" },
  halsaOkand: { sv: "Okänd", en: "Unknown" },

  /* -------------------------------------------------- Fotnoter, Översikt */
  ingaKunder: {
    sv: "Inga kunder ännu. Tom lista är ett giltigt svar, inte ett fel.",
    en: "No customers yet. An empty list is a valid answer, not a failure."
  },
  seAllaKorningar: { sv: "Se alla körningar", en: "See all runs" },
  perManad: { sv: "/mån", en: "/mo" },
  test: { sv: "test", en: "test" },

  /* -------------------------------------------------- Kunder & Data */
  kunderRubrik: { sv: "Kunder & Data", en: "Customers & Data" },
  kunderIngress: {
    sv: "Alla registrerade kunder med volym, avtal och senaste aktivitet. Klicka på kundnamnet för kontaktpersoner och faktureringsuppgifter. Ekonomin och hälsobedömningen ligger under Översikt.",
    en: "Every registered customer with volume, contract and last activity. Click a customer name for contacts and billing details. Finances and the health assessment live under Overview."
  },
  ingaRegistrerade: {
    sv: "Inga kunder registrerade ännu.",
    en: "No customers registered yet."
  },
  saknas: { sv: "saknas", en: "missing" },
  inget: { sv: "inget", en: "none" },
  profil: { sv: "Profil", en: "Profile" },
  oppnaProfilen: { sv: "Öppna agentprofilen för", en: "Open the agent profile for" },
  profilOchArbetsyta: { sv: "Profil och arbetsyta", en: "Profile and workspace" },

  /* -------------------------------------------------- Statistik */
  statistik: { sv: "Statistik", en: "Statistics" },
  statistikIngress: {
    sv: "Signerade avtal och nya kunder över tid. Försäljningstakten nedan är definierad som nya kunder och signerade avtal per vecka — säg till om den ska mäta något annat.",
    en: "Signed contracts and new customers over time. The sales rate below is defined as new customers and signed contracts per week — say so if it should measure something else."
  },
  avtalIdag: { sv: "Avtal i dag", en: "Contracts today" },
  avtalVeckan: { sv: "Avtal denna vecka", en: "Contracts this week" },
  avtalManaden: { sv: "Avtal denna månad", en: "Contracts this month" },
  avtalAret: { sv: "Avtal i år", en: "Contracts this year" },
  nyaKunder: { sv: "Nya kunder", en: "New customers" },
  signeradeAvtal: { sv: "Signerade avtal", en: "Signed contracts" },
  perVecka12: { sv: "per vecka, senaste 12 veckorna", en: "per week, last 12 weeks" },
  visaSomTabell: { sv: "Visa som tabell", en: "Show as table" },
  vecka: { sv: "Vecka", en: "Week" },

  /* -------------------------------------------------- Fel & eskaleringar */
  felOchEskaleringar: { sv: "Fel & eskaleringar", en: "Errors & escalations" },
  eskaleradeArenden: { sv: "Eskalerade ärenden", en: "Escalated tickets" },
  allaKunderTotalt: { sv: "alla kunder, totalt", en: "all customers, total" },
  handelser: { sv: "Händelser", en: "Events" },
  minst: { sv: "minst ", en: "at least " },
  ggr: { sv: "ggr", en: "times" },
  tillKorningen: { sv: "till körningen", en: "to the run" },
  plattformsniva: { sv: "plattformsnivå", en: "platform level" },

  /* -------------------------------------------------- Händelser */
  filterAlla: { sv: "Alla", en: "All" },
  filterFel: { sv: "Fel", en: "Errors" },
  filterVarningar: { sv: "Varningar", en: "Warnings" },
  filterInfo: { sv: "Info", en: "Info" },
  handelserIngress: {
    sv: "Allt som plattformen loggat, grupperat på källa och orsak. Samma fel hundra gånger är ett problem, inte hundra — antalet står vid raden.",
    en: "Everything the platform has logged, grouped by source and cause. The same error a hundred times is one problem, not a hundred — the count sits on the row."
  },
  ingaHandelser: {
    sv: "Inga händelser. Det är det önskade tillståndet.",
    en: "No events. That is the desired state."
  },
  ingaHandelserFilter: {
    sv: "Inga händelser på den här nivån.",
    en: "No events at this level."
  },
  tekniskaDetaljer: { sv: "Tekniska detaljer", en: "Technical detail" },
  senast: { sv: "Senast", en: "Last seen" },
  forsta: { sv: "första", en: "first" },

  /* -------------------------------------------------- Exempeldata */
  exempel: { sv: "Exempel", en: "Example" },
  exempeldataMarkning: {
    sv: "Exempeldata — arbetsytan har ingen egen aktivitet",
    en: "Example data — this workspace has no activity of its own"
  },

  /* -------------------------------------------------- Sidrubriker och railnamn */
  korningarRubrik: { sv: "Körningar", en: "Runs" },
  visaAllaKorningar: { sv: "Visa alla", en: "Show all" },
  visaFarre: { sv: "Visa färre", en: "Show fewer" },
  korningRubrik: { sv: "Körning", en: "Run" },
  paketRubrik: { sv: "Paket", en: "Packages" },
  paketEtt: { sv: "Paket", en: "Package" },
  testkorningarRubrik: { sv: "Testkörningar", en: "Test runs" },
  agentanvandningRubrik: { sv: "Agentanvändning", en: "Agent usage" },
  kunddataRubrik: { sv: "Kunddata", en: "Customer data" },
  kundprofilRubrik: { sv: "Kundprofil", en: "Customer profile" },
  kunderLank: { sv: "Kunder", en: "Customers" },
  railIris: { sv: "Iris", en: "Iris" },
  railKundtjanst: { sv: "Kundtjänst", en: "Customer service" },
  railKvitton: { sv: "Kvitton", en: "Receipts" },
  leads: { sv: "Leads", en: "Leads" },

  /* -------------------------------------------------- Körningar */
  typIrisResearch: { sv: "Iris, research", en: "Iris, research" },
  typIrisUtskick: { sv: "Iris, utskick", en: "Iris, outreach" },
  typIrisSvar: { sv: "Iris, svar", en: "Iris, replies" },
  typIrisUppfoljning: { sv: "Iris, uppföljning", en: "Iris, follow-up" },
  typDemo: { sv: "Demo", en: "Demo" },
  ingaKorningarMatchar: { sv: "Inga körningar matchar.", en: "No runs match." },
  kolTid: { sv: "Tid", en: "Time" },
  kolTyp: { sv: "Typ", en: "Type" },
  kolPack: { sv: "Pack", en: "Pack" },
  kolLatens: { sv: "Latens", en: "Latency" },
  kolSpar: { sv: "Spår", en: "Trace" },
  steg: { sv: "Steg", en: "Step" },
  stegLista: { sv: "Steg", en: "Steps" },
  eskalerade: { sv: "Eskalerade", en: "Escalated" },
  forsok: { sv: "Försök", en: "Attempts" },
  reasoning: { sv: "Reasoning", en: "Reasoning" },
  thinking: { sv: "Thinking", en: "Thinking" },
  overlay: { sv: "Overlay", en: "Overlay" },
  grundatI: { sv: "Grundat i", en: "Grounded in" },
  systemprompt: { sv: "Systemprompt", en: "System prompt" },
  anvandarmeddelande: { sv: "Användarmeddelande", en: "User message" },
  rasvar: { sv: "Råsvar", en: "Raw output" },
  korningSaknas: { sv: "Körningen finns inte.", en: "The run does not exist." },
  tillbakaKorningar: { sv: "Tillbaka till körningarna", en: "Back to runs" },
  ingenSparning: {
    sv: "Körningen har ingen spårning. Onboardingkörningar (fas A) loggar inga steg.",
    en: "This run has no trace. Onboarding runs (phase A) log no steps."
  },

  /* -------------------------------------------------- Agentanvändning */
  okand: { sv: "okänd", en: "unknown" },
  ut: { sv: "ut", en: "out" },
  aiKostnadUppskattad: { sv: "AI-kostnad, uppskattad", en: "AI cost, estimated" },

  /* -------------------------------------------------- Kund: profil och data */
  kundSaknas: { sv: "Kunden gick inte att hämta.", en: "Could not load the customer." },
  tillbakaKundlistan: { sv: "Tillbaka till kundlistan", en: "Back to the customer list" },
  kundprofilIngress: {
    sv: "Allt som formar den här kundens agent. Ändringar gäller nästa körning. Pågående ärenden kör klart på de regler de startade med.",
    en: "Everything that shapes this customer's agent. Changes apply from the next run. Open tickets finish on the rules they started with."
  },
  agentprofil: { sv: "Agentprofil", en: "Agent profile" },
  bladdraKunder: { sv: "Bläddra mellan kunder", en: "Browse customers" },
  forra: { sv: "Förra:", en: "Previous:" },
  nasta: { sv: "Nästa:", en: "Next:" },
  av: { sv: "av", en: "of" },
  kunskapsbasKolon: { sv: "Kunskapsbas:", en: "Knowledge base:" },
  artiklar: { sv: "artiklar", en: "articles" },
  fackKolon: { sv: "Fack:", en: "Categories:" },
  standard: { sv: "standard", en: "default" },
  instruktionsversionKolon: { sv: "Instruktionsversion:", en: "Instruction version:" },
  ingenGlobalInstruktion: {
    sv: "Ingen global instruktion är sparad. Agenten kör på den incheckade agent-core/AGENTS.md ovanpå det som står här.",
    en: "No global instruction is saved. The agent runs on the checked-in agent-core/AGENTS.md on top of what is here."
  },
  vadAgentenLaserKund: { sv: "Vad agenten läser för den här kunden", en: "What the agent reads for this customer" },
  sparatNastaKorning: { sv: "Sparat. Gäller nästa körning.", en: "Saved. Applies from the next run." },
  kontaktpersoner: { sv: "Kontaktpersoner", en: "Contacts" },
  ingaKontaktpersoner: { sv: "Inga kontaktpersoner ännu.", en: "No contacts yet." },
  laggTillKontaktperson: { sv: "Lägg till kontaktperson", en: "Add contact" },
  laggTill: { sv: "Lägg till", en: "Add" },
  laggerTill: { sv: "Lägger till…", en: "Adding…" },
  kunduppgifter: { sv: "Kunduppgifter", en: "Customer details" },
  sparaKunduppgifter: { sv: "Spara kunduppgifter", en: "Save customer details" },
  saknasStor: { sv: "Saknas", en: "Missing" },
  kontaktNamn: { sv: "Namn", en: "Name" },
  kontaktRoll: { sv: "Roll", en: "Role" },
  kontaktMejl: { sv: "Mejl", en: "Email" },
  kontaktDirektnummer: { sv: "Direktnummer", en: "Direct number" },
  taBort: { sv: "Ta bort", en: "Remove" },
  ingetAndrat: { sv: "Inget ändrat.", en: "Nothing changed." },
  sparatPunkt: { sv: "Sparat.", en: "Saved." },
  kontaktBehoverNamn: { sv: "Kontaktpersonen behöver ett namn.", en: "The contact needs a name." },
  kundeInteSparaKontakt: { sv: "Kunde inte spara kontaktpersonen.", en: "Could not save the contact." },
  kundeInteTaBortKontakt: { sv: "Kunde inte ta bort kontaktpersonen.", en: "Could not remove the contact." },
  kundeInteLaggaTillKontakt: {
    sv: "Kunde inte lägga till kontaktpersonen.",
    en: "Could not add the contact."
  },

  /* -------------------------------------------------- Konvertera testkund */
  flyttaTillRiktigt: { sv: "Flytta till riktigt konto", en: "Move to a real account" },
  malkonto: { sv: "Målkonto", en: "Target account" },
  ingaRiktigaKonton: { sv: "Inga riktiga konton att flytta till", en: "No real accounts to move to" },
  kor: { sv: "Kör…", en: "Running…" },
  visaVadSomFlyttas: { sv: "Visa vad som skulle flyttas", en: "Show what would be moved" },
  skrivOver: { sv: "Skriv över", en: "Overwrite" },
  raderIMaletRaderas: { sv: "rader i målet raderas,", en: "rows in the target are deleted," },
  raderas: { sv: "raderas,", en: "deleted," },
  kopieras: { sv: "kopieras.", en: "copied." },
  rostdokumentKolon: { sv: "Röstdokument:", en: "Voice documents:" },
  fackreglerKolon: { sv: "Fackregler:", en: "Category rules:" },

  /* -------------------------------------------------- Agentinstruktioner */
  hamtarInstruktionerna: { sv: "Hämtar instruktionerna", en: "Loading the instructions" },
  instruktionernaKundeInteHamtas: {
    sv: "Instruktionerna kunde inte hämtas:",
    en: "The instructions could not be loaded:"
  },
  vadAgentenLaserNu: { sv: "Vad agenten läser just nu", en: "What the agent reads right now" },
  lagetKundeInteLasas: { sv: "Läget kunde inte läsas.", en: "The state could not be read." },
  ingenInstruktionSparad: {
    sv: "Ingen instruktion är sparad. Agenten kör på den incheckade",
    en: "No instruction is saved. The agent runs on the checked-in"
  },
  sparad: { sv: "Sparad", en: "Saved" },
  oknatDatum: { sv: "okänt datum", en: "unknown date" },
  struktureradAvModellen: { sv: "strukturerad av modellen", en: "structured by the model" },
  sparadSomDenSkrevs: { sv: "sparad som den skrevs", en: "saved as written" },
  tomtParentes: { sv: "(tomt)", en: "(empty)" },
  policyOchSakerhet: {
    sv: "Här står policy och säkerhet. Ton och röst ställer varje kund in själv.",
    en: "Policy and safety go here. Each customer sets tone and voice themselves."
  },
  dinaInstruktioner: { sv: "Dina instruktioner och din feedback", en: "Your instructions and feedback" },
  tecken: { sv: "tecken", en: "characters" },
  teckenRubrik: { sv: "Tecken", en: "Characters" },
  vadAgentenKommerLasa: { sv: "Vad agenten kommer att läsa", en: "What the agent will read" },
  strukturerasNar: {
    sv: "(struktureras när du förhandsgranskar eller sparar)",
    en: "(structured when you preview or save)"
  },
  redigeradForHand: { sv: "Redigerad för hand, sparas ordagrant.", en: "Edited by hand, saved verbatim." },
  strukturerasAvModellen: { sv: "Struktureras av modellen.", en: "Structured by the model." },
  forhandsgranska: { sv: "Förhandsgranska", en: "Preview" },
  sparar: { sv: "Sparar…", en: "Saving…" },
  spara: { sv: "Spara", en: "Save" },
  sparaOchAktivera: { sv: "Spara och aktivera", en: "Save and activate" },
  historik: { sv: "Historik", en: "History" },
  kalla: { sv: "Källa", en: "Source" },
  status: { sv: "Status", en: "Status" },
  strukturerad: { sv: "Strukturerad", en: "Structured" },
  manuell: { sv: "Manuell", en: "Manual" },
  aktiv: { sv: "Aktiv", en: "Active" },
  kundeInteStrukturera: { sv: "Kunde inte strukturera texten.", en: "Could not structure the text." },
  kundeInteSpara: { sv: "Kunde inte spara.", en: "Could not save." },
  sparandetNaddeInteFram: {
    sv: "Sparandet nådde inte fram, inget är sparat. Ladda om sidan (F5) och försök igen.",
    en: "The save did not go through and nothing was saved. Reload the page (F5) and try again."
  },
  forhandsgranskningEjSparad: {
    sv: "Förhandsgranskning. Ingenting är sparat ännu.",
    en: "Preview. Nothing is saved yet."
  },
  sparatAllaKunder: {
    sv: "Sparat. Gäller nästa körning, för alla kunder.",
    en: "Saved. Applies from the next run, for all customers."
  },
  instruktionslager: { sv: "Instruktionslager", en: "Instruction layer" },
  lagerAlla: { sv: "Gemensamt", en: "Shared" },
  lagerSupport: { sv: "Supportagenten", en: "Support agent" },
  lagerLeads: { sv: "Iris", en: "Iris" },
  lagerOmAlla: {
    sv: "Sanningsreglerna som gäller alla agenter, i varje steg.",
    en: "The truth rules that apply to every agent, in every step."
  },
  lagerOmSupport: {
    sv: "Supportagentens grundprompt. Gäller chatten, mejlinkorgen och omskrivningar.",
    en: "The support agent's base prompt. Applies to chat, the email inbox and rewrites."
  },
  lagerOmLeads: {
    sv: "Iris grundprompt. Gäller research och utkast.",
    en: "Iris's base prompt. Applies to research and drafts."
  },
  ingenVersionSparad: {
    sv: "Ingen version är sparad. Agenten läser den incheckade filen",
    en: "No version is saved. The agent reads the checked-in file"
  },
  dinFeedback: { sv: "Din feedback", en: "Your feedback" },
  andringar: { sv: "Ändringar", en: "Changes" },
  typLaggTill: { sv: "Läggs till", en: "Added" },
  typErsatt: { sv: "Ersätts", en: "Replaced" },
  typTaBort: { sv: "Tas bort", en: "Removed" },
  skalKolon: { sv: "Skäl:", en: "Reason:" },
  fore: { sv: "Före", en: "Before" },
  efter: { sv: "Efter", en: "After" },
  ejTillampade: { sv: "Gick inte att tillämpa", en: "Could not be applied" },
  dokumentetEfter: { sv: "Dokumentet efter ändringarna", en: "The document after the changes" },
  forhandsgranskaForst: {
    sv: "Förhandsgranska för att se ändringarna innan något sparas.",
    en: "Preview to see the changes before anything is saved."
  },
  lastBorttagningarna: { sv: "Jag har läst borttagningarna", en: "I have read the removals" },
  kundeInteBakaIn: { sv: "Kunde inte baka in feedbacken.", en: "Could not add the feedback." },
  aterstall:{ sv: "Återställ", en: "Restore" },
  aterstalldNastaKorning: {
    sv: "Återställd. Gäller från nästa körning.",
    en: "Restored. Applies from the next run."
  },
  kallaBakad: { sv: "Inbakad feedback", en: "Feedback added" },
  kallaAterstalld: { sv: "Återställd", en: "Restored" },
  feedbackRubrik: { sv: "Feedback", en: "Feedback" },
  visa: { sv: "Visa", en: "Show" },

  /* -------------------------------------------------- Paket */
  aktivaKunder: { sv: "Aktiva kunder", en: "Active customers" },
  pausade: { sv: "Pausade", en: "Paused" },
  avslutade: { sv: "Avslutade", en: "Closed" },
  paketvardePerManad: { sv: "Paketvärde per månad", en: "Package value per month" },
  aktivaMedExaktPaket: { sv: "Aktiva kunder med exakt paket", en: "Active customers on an exact package" },
  ingaKunderPaket: {
    sv: "Inga kunder ännu. Raderna dyker upp när första kunden onboardats.",
    en: "No customers yet. Rows appear once the first customer is onboarded."
  },
  kundernasPaket: { sv: "Kundernas paket och kontoläge", en: "Customer packages and account status" },
  pris: { sv: "Pris", en: "Price" },
  hantera: { sv: "Hantera", en: "Manage" },
  prisPaForfragan: { sv: "Pris på förfrågan", en: "Price on request" },
  egetUrval: { sv: "Eget urval:", en: "Custom selection:" },
  ingenArbetsyta: { sv: "Ingen arbetsyta", en: "No workspace" },
  trialTill: { sv: "Provperiod till", en: "Trial until" },
  ingetAvtal: { sv: "Inget avtal", en: "No contract" },
  ingenKoppladArbetsyta: {
    sv: "Kunden har ingen kopplad arbetsyta, så det finns inget paket att byta här.",
    en: "The customer has no linked workspace, so there is no package to change here."
  },
  nuvarande: { sv: "Nuvarande", en: "Current" },
  valt: { sv: "Valt", en: "Selected" },
  byterPaket: { sv: "Byter paket …", en: "Changing package …" },
  bytTill: { sv: "Byt till", en: "Change to" },
  avbryt: { sv: "Avbryt", en: "Cancel" },
  bytetGallerDirekt: {
    sv: "Bytet gäller direkt: vyer utanför det nya paketet försvinner ur kundens meny, och faktureringen är manuell så nästa faktura skrivs efter det nya paketet.",
    en: "The change applies immediately: views outside the new package disappear from the customer's menu, and billing is manual, so the next invoice follows the new package."
  },
  paketetKundeInteBytas: { sv: "Paketet kunde inte bytas.", en: "The package could not be changed." },
  tillagg: { sv: "Tillägg", en: "Add-ons" },
  hamtarTillaggen: { sv: "Hämtar tilläggen …", en: "Loading add-ons …" },
  kontolage: { sv: "Kontoläge", en: "Account status" },
  kontotOppet: {
    sv: "Kontot är öppet: agenterna, arbetsytan och den publika chatten svarar.",
    en: "The account is open: the agents, the workspace and the public chat respond."
  },
  kontotPausat: {
    sv: "Kontot är pausat: nycklarna avvisas och inget svarar, men allt står orört och väntar. Att öppna igen är ett klick.",
    en: "The account is paused: keys are rejected and nothing responds, but everything stays untouched and waiting. Reopening is one click."
  },
  kontotAvslutat: {
    sv: "Kontot är avslutat: nycklarna avvisas och inget svarar. Ingenting är raderat, så en återaktivering öppnar allt igen.",
    en: "The account is closed: keys are rejected and nothing responds. Nothing is deleted, so reactivating opens everything again."
  },
  pausenLaser: {
    sv: "Pausen låser ute alla agenter, arbetsytan, portalen och chatten i samma ögonblick. Ingenting raderas, och kontot öppnas igen med ett klick här.",
    en: "The pause locks out all agents, the workspace, the portal and the chat at once. Nothing is deleted, and the account reopens with one click here."
  },
  avslutetLaser: {
    sv: "Avslutet låser ute alla agenter, arbetsytan, portalen och chatten i samma ögonblick. Ingenting raderas, men läget är tänkt som ett avslut, inte en paus.",
    en: "Closing locks out all agents, the workspace, the portal and the chat at once. Nothing is deleted, but this state is meant as an ending, not a pause."
  },
  orsakHandelseloggen: { sv: "Orsak, hamnar i händelseloggen", en: "Reason, goes into the event log" },
  platsPausa: { sv: "Kunden vill pausa över sommaren.", en: "The customer wants to pause over the summer." },
  platsAvsluta: { sv: "Kunden har sagt upp avtalet.", en: "The customer has terminated the contract." },
  pausar: { sv: "Pausar …", en: "Pausing …" },
  avslutar: { sv: "Avslutar …", en: "Closing …" },
  pausa: { sv: "Pausa", en: "Pause" },
  avsluta: { sv: "Avsluta", en: "Close" },
  pausaKontot: { sv: "Pausa kontot …", en: "Pause the account …" },
  avslutaKontot: { sv: "Avsluta kontot …", en: "Close the account …" },
  oppnar: { sv: "Öppnar …", en: "Opening …" },
  oppnaKontotIgen: { sv: "Öppna kontot igen", en: "Reopen the account" },

  /* -------------------------------------------------- Insyn: underlag och flöde (Fas 7) */
  insynRubrik: { sv: "Underlag och flöde", en: "Inputs and flow" },
  insynKundtjanst: { sv: "Kundtjänst", en: "Customer service" },
  insynIris: { sv: "Iris", en: "Iris" },
  insynKedja: { sv: "Kedja i miljön", en: "Chain in this environment" },
  insynKarta: { sv: "Flödeskarta", en: "Flow map" },
  insynKartaAria: { sv: "Flödeskarta, banor och steg i körordning", en: "Flow map, lanes and steps in run order" },
  insynStapel: { sv: "Lagerstapel", en: "Layer stack" },
  insynMatris: { sv: "Källmatris", en: "Source matrix" },
  insynMatrisAria: { sv: "Underlag mot steg", en: "Inputs against steps" },
  insynValjSteg: { sv: "Välj ett steg i kartan för att se prompten lager för lager.", en: "Pick a step on the map to see the prompt layer by layer." },
  insynLaddar: { sv: "Hämtar …", en: "Loading …" },
  insynFel: { sv: "Kunde inte hämta insynen.", en: "Could not load the inputs view." },
  bana_iris: { sv: "Iris: från bolag till kö", en: "Iris: from company to queue" },
  bana_grundning: { sv: "Grundningsreparation", en: "Grounding repair" },
  bana_svar: { sv: "Svar på prospektsvar", en: "Reply to a prospect reply" },
  bana_uppfoljning: { sv: "Uppföljning", en: "Follow-up" },
  bana_support: { sv: "Kundtjänst: ett ärende", en: "Customer service: one ticket" },
  banaVillkor_faktagrind: { sv: "Körs bara när faktagrinden fäller, högst en runda.", en: "Runs only when the fact gate fails, at most one round." },
  grind_kalla: { sv: "Källa", en: "Source" },
  grind_forfilter: { sv: "Förfilter", en: "Pre-filter" },
  grind_existens: { sv: "Existensgrind", en: "Existence gate" },
  grind_jev: { sv: "Jev", en: "Jev" },
  grind_bedomning: { sv: "Bedömning i kod", en: "Scoring in code" },
  grind_kontakt: { sv: "Kontaktkontroll", en: "Contact check" },
  grind_faktagrind: { sv: "Faktagrind", en: "Fact gate" },
  grind_ko: { sv: "Kö", en: "Queue" },
  grind_pahopp: { sv: "Påhoppsgrind", en: "Abuse gate" },
  kodgrind: { sv: "Kodgrind", en: "Code gate" },
  insynSkill: { sv: "Skill", en: "Skill" },
  insynHel: { sv: "hela skillen", en: "whole skill" },
  insynSkopa: { sv: "skopa", en: "scope" },
  insynMotivering: { sv: "Playbookens motivering", en: "Playbook rationale" },
  insynExtra: { sv: "Fler skills i steget", en: "More skills in the step" },
  insynRadandringar: { sv: "Radändringar", en: "Line edits" },
  insynOverlays: { sv: "Overlays", en: "Overlays" },
  insynKraver: { sv: "Kräver", en: "Requires" },
  insynVillkor: { sv: "Villkor", en: "Condition" },
  insynModell: { sv: "Modell", en: "Model" },
  insynTemperatur: { sv: "Temperatur", en: "Temperature" },
  insynSkal: { sv: "Skäl", en: "Reason" },
  insynErsatts: { sv: "ersätts med", en: "replaced by" },
  insynStryks: { sv: "stryks", en: "removed" },
  lager_gemensamt: { sv: "Gemensamt", en: "Shared" },
  lager_agent: { sv: "Agentlager", en: "Agent layer" },
  lager_skill: { sv: "Skill", en: "Skill" },
  lager_overlay: { sv: "Overlay", en: "Overlay" },
  lager_kund: { sv: "Kundlager", en: "Customer layer" },
  lager_kontrakt: { sv: "Kontrakt", en: "Contract" },
  insynSystem: { sv: "Systemposition", en: "System position" },
  insynAnvandare: { sv: "Användarmeddelande", en: "User message" },
  insynFranKorning: { sv: "Ur senaste körningen", en: "From the latest run" },
  insynIngenKorning: { sv: "Ingen körning än för det här steget. Användarmeddelandet syns när steget har körts.", en: "No run yet for this step. The user message appears once the step has run." },
  insynKapatSpar: { sv: "Körningen är äldre än lagerlagringen: användarmeddelandet kan vara kapat vid 8 000 tecken.", en: "The run predates layer storage: the user message may be cut at 8,000 characters." },
  insynVem: { sv: "Ändras av", en: "Edited by" },
  insynTecken: { sv: "Tecken", en: "Characters" },
  insynHash: { sv: "Hash", en: "Hash" },
  insynRedigera: { sv: "Redigera", en: "Edit" },
  insynVisaText: { sv: "Visa texten", en: "Show the text" },
  insynFiler: { sv: "Filer och sektioner", en: "Files and sections" },
  insynOrord: { sv: "orörd", en: "untouched" },
  insynAndrad: { sv: "avviker från manifestet", en: "differs from the manifest" },
  insynLasHela: { sv: "Läs hela filen", en: "Read the whole file" },
  insynStang: { sv: "Stäng", en: "Close" },
  underlag_gemensamt: { sv: "Gemensamma regler", en: "Shared rules" },
  underlag_agentdokument: { sv: "Agentdokument", en: "Agent document" },
  underlag_kundinstruktion: { sv: "Kundinstruktion", en: "Customer instruction" },
  underlag_affarskontext: { sv: "Affärskontext", en: "Business context" },
  underlag_kundresearch: { sv: "Kundresearch", en: "Customer research" },
  underlag_malgrupp: { sv: "Målgrupp", en: "Target group" },
  underlag_produkter: { sv: "Vad ni säljer: produkter", en: "What you sell: products" },
  underlag_profil: { sv: "Iris-profil", en: "Iris profile" },
  underlag_rost: { sv: "Röstdokument", en: "Voice document" },
  underlag_kunskapsbas: { sv: "Kunskapsbas", en: "Knowledge base" },
  underlag_onskemal: { sv: "Kundens egna önskemål", en: "The customer's own wishes" },
  insynUnderlag: { sv: "Underlag", en: "Input" },
  insynTomt: { sv: "tomt", en: "empty" },
  insynDott: { sv: "Ifyllt men når inget steg", en: "Filled in but reaches no step" },
  insynSaknas: { sv: "Steget kräver underlaget, som är tomt", en: "The step requires this input, which is empty" },
  insynOkant: { sv: "Okänt tills en körning finns", en: "Unknown until a run exists" },
  posSystem: { sv: "S", en: "S" },
  posUser: { sv: "A", en: "U" },
  insynForklaring: { sv: "S = systemposition, A = användarmeddelandet, talet = tecken.", en: "S = system position, U = user message, the number = characters." },
  insynKorning: { sv: "Körning", en: "Run" },
  insynValjKorning: { sv: "Färga kartan efter en körning", en: "Colour the map by a run" },
  insynIngenVald: { sv: "Ingen körning vald", en: "No run selected" },
  insynFiltrera: { sv: "Filtrera på bolag eller ärende", en: "Filter by company or ticket" },
  insynStannade: { sv: "Kedjan stannade vid", en: "The chain stopped at" },
  insynSkillsIKorningen: { sv: "Skills i den här körningen", en: "Skills in this run" },
  insynIndata: { sv: "Indata", en: "Input" },
  insynUtdata: { sv: "Utdata", en: "Output" },
  insynOppnaSpar: { sv: "Öppna spåret", en: "Open the trace" },
  insynSidoanrop: { sv: "Anrop utanför stegmotorn", en: "Calls outside the step engine" },
  insynKallor: { sv: "Källadresser", en: "Source addresses" },
  utfall_kord: { sv: "kördes", en: "ran" },
  utfall_slappt: { sv: "släppt", en: "passed" },
  utfall_falld: { sv: "fälld", en: "rejected" },
  utfall_stoppad: { sv: "stoppad", en: "stopped" },
  utfall_hoppad: { sv: "hoppades över", en: "skipped" },
  utfall_ej_nadd: { sv: "nåddes inte", en: "not reached" },
  utfall_okant: { sv: "okänt", en: "unknown" },
  skal_kallmaterial_tomt: { sv: "Källmaterial: {n} tecken", en: "Source material: {n} characters" },
  skal_ingen_korning: { sv: "Ingen körning ännu", en: "No run yet" },
  skal_jev_av: { sv: "Jev är avstängd", en: "Jev is turned off" },
  skal_tillagd_utanfor_sokningen: { sv: "Bolaget lades till utanför sökningen", en: "The company was added outside the search" },
  skal_ej_kvalificerad: { sv: "Uppfyller inte profilens krav", en: "Does not meet the profile's requirements" },
  skal_kontakt_saknas: { sv: "Ingen kontakt som kan styrkas", en: "No contact that can be verified" },
  skal_ostodda_pastaenden: { sv: "Påståenden utan stöd i underlaget", en: "Claims without support in the inputs" },
  skal_ej_koad: { sv: "Utkastet köades inte", en: "The draft was not queued" },
  skal_inget_steg_i_sparet: { sv: "Körningen finns men steget saknas i spåret", en: "The run exists but the step is missing from the trace" },
  insynKbRubrik: { sv: "Prova en fråga", en: "Try a question" },
  insynKbFraga: { sv: "Fråga till kunskapsbasen", en: "Question for the knowledge base" },
  insynKbKnapp: { sv: "Visa vilka artiklar som hämtas", en: "Show which articles are retrieved" },
  insynKbIngen: { sv: "Inga artiklar hade hämtats för den frågan.", en: "No articles would be retrieved for that question." },
  insynKbUtan: { sv: "Utan modellanrop: triagestegets svenska omformulering av frågan ingår inte.", en: "No model call: the triage step's Swedish rephrasing of the question is not included." },
  insynKbForsok: { sv: "Sökningar", en: "Searches" },
  sparKapat: { sv: "Spåret är kapat: körningen är äldre än lagerlagringen, och varje fält är kortat till 8 000 tecken.", en: "The trace is cut: the run predates layer storage, and each field is cut at 8,000 characters." },
  stegGrind: { sv: "Kodgrind", en: "Code gate" },
  stegAnrop: { sv: "Anrop", en: "Call" },

  /* -------------------------------------------------- Felrapporter (Hjälprutan, planens del 5) */
  // Lägena med plattformsadminens ord. Kundens ord (Mottaget, Vi undersöker …)
  // står i Hjälprutan; här syns också de interna stegen.
  frRubrik: { sv: "Felrapporter", en: "Bug reports" },
  frOppna: { sv: "Felrapporter, öppna", en: "Bug reports, open" },
  frStatus_mottagen: { sv: "Mottaget", en: "Received" },
  frStatus_undersoks: { sv: "Vi undersöker", en: "Looking into it" },
  frStatus_rattning_pagar: { sv: "Rättning på gång", en: "Fix in progress" },
  frStatus_redo_att_testa: { sv: "Redo att testa", en: "Ready to test" },
  frStatus_kund_godkand: { sv: "Kunden godkände", en: "Customer approved" },
  frStatus_i_development: { sv: "I development", en: "In development" },
  frStatus_i_main: { sv: "Ute i Snajp", en: "Live in Snajp" },
  frStatus_behover_mer: { sv: "Väntar på kundens svar", en: "Waiting for the customer" },
  frStatus_stangd: { sv: "Stängd", en: "Closed" },
  frFilter: { sv: "Visa felrapporter", en: "Show bug reports" },
  frFilter_oppna: { sv: "Öppna", en: "Open" },
  frFilter_hos_oss: { sv: "Väntar på oss", en: "Waiting on us" },
  frFilter_hos_kunden: { sv: "Väntar på kunden", en: "Waiting on the customer" },
  frFilter_klara: { sv: "Klara", en: "Done" },
  frFilter_alla: { sv: "Alla", en: "All" },
  frAtgard_undersok: { sv: "Vi undersöker", en: "Looking into it" },
  frAtgard_rattning: { sv: "Rättning på gång", en: "Fix in progress" },
  frAtgard_redo: { sv: "Redo att testa", en: "Ready to test" },
  frAtgard_fraga: { sv: "Fråga kunden", en: "Ask the customer" },
  frAtgard_stang: { sv: "Stäng med förklaring", en: "Close with an explanation" },
  frAtgard_development: { sv: "I development", en: "In development" },
  frAtgard_ute: { sv: "Ute i Snajp", en: "Live in Snajp" },
  frGjorde: { sv: "Vad kunden gjorde", en: "What the customer did" },
  frHande: { sv: "Vad som hände", en: "What happened" },
  frVantade: { sv: "Vad kunden väntade sig", en: "What the customer expected" },
  frRapportor: { sv: "Rapportör", en: "Reporter" },
  frArbetsyta: { sv: "Arbetsyta", en: "Workspace" },
  frSida: { sv: "Sida", en: "Page" },
  frVy: { sv: "Vy", en: "View" },
  frRoll: { sv: "Roll", en: "Role" },
  frBesokAvAdmin: { sv: "Besökande admin", en: "Visiting admin" },
  frBild: { sv: "Bild", en: "Image" },
  frVisaBild: { sv: "Visa bilden", en: "Show the image" },
  frHamtarBild: { sv: "Hämtar bilden …", en: "Loading the image …" },
  frBildKundeInteHamta: { sv: "Bilden gick inte att hämta.", en: "The image could not be loaded." },
  frBildFormat: { sv: "Bilden har ett format som inte visas här.", en: "The image has a format that is not shown here." },
  frBildAlt: { sv: "Kundens bild till felrapporten", en: "The customer's image for the bug report" },
  /* Granskarens bilder (planen 2026-12-13, uppgift 2.6, lib/crm/granskning.ts). */
  frBilder: { sv: "Bilder", en: "Images" },
  frBildKunden: { sv: "Kundens bild", en: "The customer's image" },
  frBildGranskare_bred: { sv: "Granskaren, bred skärm", en: "The reviewer, wide screen" },
  frBildGranskare_telefon: { sv: "Granskaren, telefon", en: "The reviewer, phone" },
  frBildGranskareAlt_bred: { sv: "Granskarens bild av kundens sida på bred skärm", en: "The reviewer's image of the customer's page on a wide screen" },
  frBildGranskareAlt_telefon: { sv: "Granskarens bild av kundens sida på telefon", en: "The reviewer's image of the customer's page on a phone" },
  frBildGallrad: {
    sv: "Granskarens bilder är borttagna. De sparas i 30 dagar, och rapporten står kvar.",
    en: "The reviewer's images have been removed. They are kept for 30 days, and the report remains."
  },
  frHandelser: { sv: "Händelser", en: "Events" },
  frKundenSer: { sv: "Kunden ser", en: "Customer sees" },
  frBaraSnajp: { sv: "Bara Snajp", en: "Snajp only" },
  frTestversion: { sv: "Öppna testversionen", en: "Open the test version" },
  frBytLage: { sv: "Byt läge", en: "Change status" },
  frValjLage: { sv: "Nytt läge", en: "New status" },
  frMeddelande: { sv: "Meddelande till kunden", en: "Message to the customer" },
  frMeddelandeValfritt: { sv: "Meddelande till kunden, valfritt", en: "Message to the customer, optional" },
  frTestadress: { sv: "Adress till testversionen", en: "Test version address" },
  frSparar: { sv: "Sparar …", en: "Saving …" },
  frMeddelandeKravs: { sv: "Skriv ett meddelande till kunden: det här bytet visas för kunden med dina ord.", en: "Write a message to the customer: this change is shown to them in your words." },
  frAdressKravs: { sv: "Ange adressen kunden ska öppna testversionen på.", en: "Enter the address where the customer opens the test version." },
  frAdressOgiltig: { sv: "Adressen ska börja med https://.", en: "The address must start with https://." },
  frKundeInteHamta: { sv: "Felrapporterna gick inte att hämta.", en: "The bug reports could not be loaded." },
  frKundeInteSpara: { sv: "Läget sparades inte. Försök igen.", en: "The status was not saved. Try again." },
  frForsokIgen: { sv: "Försök igen", en: "Try again" },
  frHamtar: { sv: "Hämtar felrapporter …", en: "Loading bug reports …" },
  frTomt: { sv: "Inga felrapporter än.", en: "No bug reports yet." },
  frTomtFilter: { sv: "Inga felrapporter med det läget.", en: "No bug reports with that status." },
  frVy_egen: { sv: "Kundens egen yta", en: "Customer's own workspace" },
  frVy_admin: { sv: "Adminytan", en: "Admin area" },
  frVy_demo: { sv: "Demoläget", en: "Demo mode" },
  frVy_kund: { sv: "Adminbesök hos kunden", en: "Admin visiting the customer" },
  frVy_crm: { sv: "Snajp CRM", en: "Snajp CRM" },
  frRoll_owner: { sv: "Ägare", en: "Owner" },
  frRoll_member: { sv: "Medlem", en: "Member" },
  frRoll_viewer: { sv: "Läsbehörighet", en: "Read-only" },
  frRoll_system: { sv: "Systemet, ingen användare", en: "The system, no user" },
  frTyp_skapad: { sv: "Rapporten skickades", en: "Report submitted" },
  frTyp_status: { sv: "Läget ändrades", en: "Status changed" },
  frTyp_kundsvar: { sv: "Kunden svarade", en: "Customer replied" },
  frTyp_utslag: { sv: "Kunden testade", en: "Customer tested" },
  frTyp_utslag_samre: { sv: "Kunden: det blev sämre", en: "Customer: it got worse" },
  frTyp_anteckning: { sv: "Intern anteckning", en: "Internal note" },
  frTyp_synk: { sv: "Synken föll igen", en: "The sync failed again" },
  frAktor_kund: { sv: "Kunden", en: "The customer" },
  frAktor_system: { sv: "Systemet", en: "The system" },
  frAktor_admin: { sv: "Plattformsadmin", en: "Platform admin" },
  frAktor_plattformsadmin: { sv: "Plattformsadmin", en: "Platform admin" },
  /* Den kodande agenten (planen 2026-12-04 del L4). */
  frKa: { sv: "Kodande agenten", en: "Coding agent" },
  frKaIngen: {
    sv: "Agenten har inte tagit ärendet. Den är avstängd tills flödet slås på.",
    en: "The agent has not taken the report. It is switched off until the flow is turned on."
  },
  /* När agenten är påslagen säger statusraden längre ner läget, och tomläget bara det som är sant för ärendet. */
  frKaIngenPa: { sv: "Agenten har inte tagit ärendet.", en: "The agent has not taken the report." },
  frKaSystem: {
    sv: "Systemets egna ärenden tas aldrig av agenten.",
    en: "The system's own reports are never taken by the agent."
  },
  frKaVarv: { sv: "Varv", en: "Round" },
  frKaAterstallning: { sv: "Återställning", en: "Revert" },
  frKaGranskarvarv: { sv: "Underkänd av kodgranskaren", en: "Rejected by the code reviewer" },
  frKaAndring: { sv: "Ändringsbegäran", en: "Pull request" },
  frKaGrindOk: { sv: "Grinden godkände", en: "The gate passed it" },
  frKaGrindNej: { sv: "Grinden fällde", en: "The gate failed it" },
  // Kodgranskaren läser ändringen. Granskaren (frOvRapport) är den som såg kundens sida: två olika, två ord.
  frKaGranskare: { sv: "Kodgranskaren", en: "The code reviewer" },
  frKaBilder: { sv: "Bilder", en: "Screenshots" },
  frKaForhandsvisning: { sv: "Förhandsvisningen", en: "The preview" },
  frKaEskalering: { sv: "Eskalerad", en: "Escalated" },
  frKaStoppa: { sv: "Stoppa agenten", en: "Stop the agent" },
  frKaStoppar: { sv: "Stoppar…", en: "Stopping…" },
  frKaStoppaForklaring: {
    sv: "Agenten tar aldrig ärendet igen. Kundens läge står kvar tills du byter det.",
    en: "The agent never takes the report again. The customer's status stays until you change it."
  },
  frKaStoppFel: { sv: "Agenten stoppades inte. Försök igen.", en: "The agent was not stopped. Try again." },
  /* Pausen, spärren och kostnaden (planen 2026-12-13, uppgift 1.9). */
  frKaKostnad: { sv: "Kostnad", en: "Cost" },
  frKaForsok: { sv: "Nya försök", en: "Retries" },
  frKaPausa: { sv: "Pausa agenten", en: "Pause the agent" },
  frKaPausar: { sv: "Pausar…", en: "Pausing…" },
  frKaAteruppta: { sv: "Återuppta agenten", en: "Resume the agent" },
  frKaAtertar: { sv: "Återupptar…", en: "Resuming…" },
  frKaPausFel: { sv: "Pausen ändrades inte. Försök igen.", en: "The pause was not changed. Try again." },
  frKaLageFel: { sv: "Agentens läge gick inte att läsa.", en: "The agent's status could not be read." },
  frKaManad: { sv: "Månadens kostnad", en: "This month's cost" },
  frKaBackend: { sv: "Backendändringar i månaden", en: "Backend changes this month" },
  frKaBackendVarde: { sv: "{k} av {n} ihopslagna utan en människas ändring", en: "{k} of {n} merged without human edits" },
  frKaBackendInga: { sv: "inga ihopslagna än", en: "none merged yet" },
  /* Kunskapsfilen (planen 2026-12-13, uppgift 5.5): räknaren bredvid backendens, med samma mall. */
  frKaKunskapRaknare: { sv: "Kunskapsfiler i månaden", en: "Knowledge files this month" },
  frKaPausForklaring: {
    sv: "Knappen gäller alla ärenden, inte bara det här.",
    en: "The button applies to every report, not only this one."
  },
  frKaStatus_igang: { sv: "Agenten tar nya ärenden.", en: "The agent takes new reports." },
  frKaStatus_pausad: {
    sv: "Agenten är pausad. Den tar inga nya ärenden och startar inga nya körningar. Det som redan körs får gå klart.",
    en: "The agent is paused. It takes no new reports and starts no new runs. Runs already in progress finish."
  },
  frKaStatus_sakringen: {
    sv: "Agenten har stannat: flera ärenden i rad gick fel. Den tar inga nya ärenden förrän du återupptar.",
    en: "The agent has stopped: several reports in a row failed. It takes no new reports until you resume."
  },
  frKaStatus_manadstaket: {
    sv: "Månadens tak är nått. Agenten tar inga nya ärenden förrän månaden byts eller taket höjs.",
    en: "This month's limit is reached. The agent takes no new reports until the month changes or the limit is raised."
  },
  frKaStatus_av: {
    sv: "Agenten är avstängd i den här miljön.",
    en: "The agent is switched off in this environment."
  },
  frKaLage_underlag: { sv: "Underlaget skrivs", en: "Writing the brief" },
  frKaLage_kodar: { sv: "Agenten kodar", en: "The agent is coding" },
  frKaLage_grind: { sv: "Grinden prövar", en: "The gate is checking" },
  frKaLage_granskas: { sv: "Granskas", en: "In review" },
  frKaLage_publiceras: { sv: "Ändringen publiceras", en: "Publishing the change" },
  frKaLage_forhandsvisning: { sv: "Förhandsvisningen byggs", en: "Building the preview" },
  frKaLage_merge: { sv: "Slås ihop", en: "Merging" },
  frKaLage_vantar_manniska: { sv: "Väntar på dig", en: "Waiting for you" },
  // Slutkontrollen (uppgift 8.1b): granskaren ser kundens sida med rättningen innan kunden får testa.
  frKaLage_slutkontroll: { sv: "Slutkontroll i kundens vy", en: "Final check in the customer's view" },
  frKaLage_hos_kunden: { sv: "Hos kunden", en: "With the customer" },
  // Kontrollen i main (uppgift 8.2b): kunden har sagt ja, och mergen mot main är ditt tryck.
  frKaLage_vantar_main: { sv: "Väntar på din merge i main", en: "Waiting for your merge to main" },
  frKaLage_kontroll_main: { sv: "Kontrolleras i main", en: "Being checked in main" },
  frKaLage_lost: { sv: "Löst", en: "Solved" },
  frKaLage_nytt_varv: { sv: "Nytt varv", en: "New round" },
  frKaLage_aterstalls: { sv: "Återställs", en: "Being reverted" },
  frKaLage_aterstalld: { sv: "Återställd", en: "Reverted" },
  frKaLage_eskalerad: { sv: "Eskalerad", en: "Escalated" },
  frKaLage_stoppad: { sv: "Stoppad", en: "Stopped" },
  frKaLage_utgangen: { sv: "Inget svar på sju dagar", en: "No answer in seven days" },
  // Skuggläget (uppgift 6.1): flödet gick till granskarens utslag, och kunden såg ingenting.
  frKaLage_skuggad: { sv: "Skuggläge, inget publicerat", en: "Shadow mode, nothing published" },
  frKaSkugga: { sv: "Skuggläge", en: "Shadow mode" },
  frKaSkugga_hade_publicerats: { sv: "Hade publicerats", en: "Would have been published" },
  frKaSkugga_publiceringen_hade_fallit: { sv: "Publiceringen hade fallit", en: "Publishing would have failed" },
  frKaSkugga_andringen_kunde_inte_lasas: { sv: "Ändringen gick inte att läsa", en: "The change could not be read" },
  frKaSkugga_kontrollfraga: { sv: "Kontrollfrågan hade ställts", en: "The check question would have been asked" },
  frKaSkuggansForm: { sv: "{filer} filer, +{tillagda} −{borttagna} rader", en: "{filer} files, +{tillagda} −{borttagna} lines" },
  frKaEsk_underlaget_bar_personuppgifter: {
    sv: "Underlaget bar personuppgifter eller ett styrförsök",
    en: "The brief carried personal data or an attempt to steer the agent"
  },
  frKaEsk_kodningen_foll: { sv: "Kodningen föll", en: "The coding failed" },
  frKaEsk_grinden_fallde: { sv: "Grinden fällde ändringen", en: "The gate failed the change" },
  frKaEsk_granskartaket: { sv: "Kodgranskaren underkände två gånger", en: "The code reviewer rejected it twice" },
  frKaEsk_forhandsvisningen_foll: { sv: "Förhandsvisningen gick inte att bygga", en: "The preview could not be built" },
  frKaEsk_mergen_foll: { sv: "Ändringen gick inte att slå ihop", en: "The change could not be merged" },
  frKaEsk_kundtaket: { sv: "Tre försök hos kunden", en: "Three attempts with the customer" },
  frKaEsk_aterstalld: { sv: "Ändringen återställdes", en: "The change was reverted" },
  frKaEsk_alltid_eskaleras: {
    sv: "Säkerhet, behörighet, betalning, data, en annan kund eller oklart",
    en: "Security, access rights, payment, data, another customer or unclear"
  },
  frKaEsk_kraver_backenden: { sv: "Kräver en ändring i backenden", en: "Needs a backend change" },
  frKaEsk_tidsgransen: { sv: "Steget tog längre tid än sin gräns", en: "The step took longer than its time limit" },
  frKaEsk_taket: { sv: "Agenten nådde sitt tak för steg eller kostnad", en: "The agent reached its step or cost limit" },
  frKaEsk_utanfor_uppdraget: { sv: "Ärendet låg utanför agentens uppdrag", en: "The case was outside the agent's assignment" },
  frKaEsk_kunde_inte_aterskapa: { sv: "Felet gick inte att återskapa", en: "The fault could not be reproduced" },
  frKaEsk_styrforsok: { sv: "Underlaget försökte styra agenten", en: "The brief tried to steer the agent" },
  frKaEsk_publiceringen_foll: { sv: "Ändringen gick inte att publicera", en: "The change could not be published" },
  frKaEsk_spar_sakerhet: { sv: "Rör säkerhet eller behörighet", en: "Concerns security or access rights" },
  frKaEsk_spar_data: { sv: "Kräver en ändring i kundens data", en: "Needs a change to customer data" },
  frKaEsk_spar_miljo: { sv: "Ett lås eller en tjänst i miljön", en: "A lock or a service in the environment" },
  frKaEsk_spar_beslut: { sv: "Kräver ett beslut av Snajp", en: "Needs a decision by Snajp" },
  frKaEsk_spar_oklart: { sv: "Granskningen gav inget säkert spår", en: "The review gave no certain track" },
  frKaEsk_spar_svar: { sv: "Ett svar till kunden, inte en rättning", en: "An answer to the customer, not a fix" },
  frKaEsk_samma_lage: {
    sv: "Samma läge hos flera kunder: ett systemärende",
    en: "The same state for several customers: one system report"
  },
  frKaEsk_andringsbegaran_stangd: {
    sv: "Ändringsbegäran stängdes utan att slås ihop",
    en: "The pull request was closed without being merged"
  },
  frKaEsk_vantade_for_lange: {
    sv: "Ingen slog ihop eller stängde ändringsbegäran på sju dagar",
    en: "Nobody merged or closed the pull request in seven days"
  },
  frKaEsk_main_stangd: {
    sv: "Ändringsbegäran mot main stängdes utan att slås ihop",
    en: "The pull request to main was closed without being merged"
  },
  frKaEsk_main_vantade_for_lange: {
    sv: "Ingen slog ihop ändringsbegäran mot main på sju dagar",
    en: "Nobody merged the pull request to main in seven days"
  },
  frKaEsk_kontroll_main_foll: {
    sv: "Kontrollen i main höll inte, eller hann inte göras på 45 minuter",
    en: "The check in main did not hold, or could not be done within 45 minutes"
  },
  frKaEsk_main_publicering_foll: {
    sv: "Ändringsbegäran mot main gick inte att öppna för rättningen som slogs ihop i development",
    en: "The pull request to main could not be opened for the fix that was merged into development"
  },
  frKaEsk_slutkontrollen_foll: {
    sv: "Granskaren kunde inte se kundens sida med rättningen, eller inte avgöra om felet var borta. Kunden har inte fått något att testa",
    en: "The reviewer could not see the customer's page with the fix, or could not tell whether the fault was gone. The customer has not been given anything to test"
  },
  frKaEsk_slutkontrollen_hollt_inte: {
    sv: "Felet syntes fortfarande i kundens vy efter tre varv. Kunden har inte fått något att testa",
    en: "The fault was still visible in the customer's view after three rounds. The customer has not been given anything to test"
  },
  frKaEsk_starten_avvisad: {
    sv: "GitHub tog inte emot starten av körningen, till exempel för att nyckeln saknar behörighet eller för att arbetsflödet inte finns. Ingen körning startades",
    en: "GitHub did not accept the start of the run, for example because the key lacks permission or the workflow does not exist. No run was started"
  },
  frKaEsk_granskningen_foll: {
    sv: "Kodgranskningens körning föll, eller gav inget utslag som gick att läsa",
    en: "The code review run failed, or gave no verdict that could be read"
  },
  /* Backendspåret (planen 2026-12-13, uppgift 5.3): raden "väntar på dig" i panelen. */
  frKaVantar: {
    sv: "Ändringen rör backenden, och agenten slår aldrig ihop den själv. Läs ändringsbegäran. Slår du ihop den går rättningen vidare till kunden som vanligt. Stänger du den lämnas ärendet över till dig. Kunden ser Rättning på gång så länge.",
    en: "The change touches the backend, and the agent never merges it itself. Read the pull request. If you merge it, the fix goes on to the customer as usual. If you close it, the report is handed over to you. Meanwhile the customer sees Fix in progress."
  },
  frKaVantarLank: { sv: "Öppna ändringsbegäran", en: "Open the pull request" },
  /* Kunskapsfilen (planen 2026-12-13, uppgift 5.5): hjälpartiklarnas ändring, en egen ändringsbegäran på varvets rad. */
  frKaKunskap: { sv: "Kunskapsfil", en: "Knowledge file" },
  frKaKunskapLage_falld: { sv: "fälld av grinden", en: "failed by the gate" },
  frKaKunskapLage_godkand: { sv: "godkänd av grinden", en: "passed by the gate" },
  frKaKunskapLage_publiceras: { sv: "publiceras", en: "being published" },
  frKaKunskapLage_vantar_manniska: { sv: "väntar på dig", en: "waiting for you" },
  frKaKunskapLage_ihopslagen: { sv: "ihopslagen", en: "merged" },
  frKaKunskapLage_stangd: { sv: "stängd utan att slås ihop", en: "closed without merging" },
  frKaKunskapLage_publicering_fel: { sv: "publiceringen föll", en: "publishing failed" },
  frKaKunskapLage_avbruten: { sv: "avbruten innan kodgranskaren sa ja", en: "cancelled before the code reviewer said yes" },
  frKaKunskapVantar: {
    sv: "Agenten föreslår en ändring i hjälpartiklarna, och den slås aldrig ihop av sig själv. Läs ändringsbegäran och slå ihop den eller stäng den. Rättningen går vidare till kunden oavsett.",
    en: "The agent proposes a change to the help articles, and it is never merged by itself. Read the pull request and merge or close it. The fix goes on to the customer either way."
  },
  frKaKunskapLank: { sv: "Öppna kunskapsfilen", en: "Open the knowledge file" },
  /* Överlämningskortet (planen 2026-12-13, uppgift 2.9, lib/crm/overlamning.ts). */
  frOv: { sv: "Överlämningen", en: "The handover" },
  frOvFragaRubrik: { sv: "Ditt ja behövs", en: "Your yes is needed" },
  frOvFraga_fraga_miljo: {
    sv: "Får låset slås på, eller tjänsten startas om, i produktionen?",
    en: "May the lock be switched on, or the service restarted, in production?"
  },
  frOvFraga_fraga_data: { sv: "Får kundens data ändras i produktionen?", en: "May the customer's data be changed in production?" },
  frOvFraga_fraga_beslut: { sv: "Ska Snajp göra det ärendet ber om?", en: "Should Snajp do what the report asks for?" },
  frOvSkal: { sv: "Skäl", en: "Reason" },
  frOvRapport: { sv: "Granskaren såg", en: "The reviewer saw" },
  frOvIngenGranskning: { sv: "Kundens sida är inte granskad.", en: "The customer's page has not been reviewed." },
  frOvGranskningOlast: { sv: "Granskningen gick inte att läsa just nu.", en: "The review could not be read just now." },
  frOvGranskningLamnade: { sv: "Granskningen lämnade över", en: "The review handed over" },
  frOvGrSkal_fangsten_foll: { sv: "sidan gick inte att fånga", en: "the page could not be captured" },
  frOvGrSkal_styrforsok: { sv: "sidan bar text som försökte styra granskaren", en: "the page carried text that tried to steer the reviewer" },
  frOvGrSkal_modellen_vagrad: { sv: "bilderna får bara gå till Vertex i EU, som inte är inställt här", en: "the screenshots may only go to Vertex in the EU, which is not set up here" },
  frOvGrSkal_modellen_foll: { sv: "modellen svarade inte", en: "the model did not answer" },
  frOvGrSkal_fel_form: { sv: "svaret låg utanför den fasta formen", en: "the answer was outside the fixed form" },
  frOvStammer_ja: { sv: "Stämmer med kundens ord", en: "Matches the customer's words" },
  frOvStammer_nej: { sv: "Stämmer inte med kundens ord", en: "Does not match the customer's words" },
  frOvStammer_oklart: { sv: "Oklart om det stämmer med kundens ord", en: "Unclear whether it matches the customer's words" },
  frOvVisshet_hog: { sv: "Granskaren är säker.", en: "The reviewer is certain." },
  frOvVisshet_lag: { sv: "Granskaren är osäker.", en: "The reviewer is uncertain." },
  frOvSlag_fel: { sv: "Fel", en: "Fault" },
  frOvSlag_fraga: { sv: "Fråga", en: "Question" },
  frOvSlag_onskemal: { sv: "Önskemål", en: "Request" },
  frOvKat_granssnitt: { sv: "gränssnittet", en: "the interface" },
  frOvKat_backend: { sv: "backenden", en: "the backend" },
  frOvKat_sakerhet: { sv: "säkerhet", en: "security" },
  frOvKat_betalning: { sv: "betalning", en: "payment" },
  frOvKat_data: { sv: "kundens data", en: "customer data" },
  frOvKat_annan_kund: { sv: "en annan kunds data", en: "another customer's data" },
  frOvKat_oklart: { sv: "oklart", en: "unclear" },
  frOvKat_behorighet: { sv: "en behörighet", en: "an access right" },
  frOvKat_miljo: { sv: "miljön", en: "the environment" },
  frOvKat_kundens_atgard: { sv: "något bara kunden kan göra", en: "something only the customer can do" },
  frOvKat_beslut: { sv: "ett beslut av Snajp", en: "a decision by Snajp" },
  frOvKat_juridik: { sv: "juridik", en: "law" },
  frOvBesked: {
    sv: "Ett besked på sidan säger inte vad kunden ska göra.",
    en: "A message on the page does not say what the customer should do."
  },
  frOvBedomning: { sv: "Bedömning", en: "Assessment" },
  frOvSpar_svar: { sv: "Svar", en: "Answer" },
  frOvSpar_kundens_atgard: { sv: "Kundens åtgärd", en: "Customer's action" },
  frOvSpar_rattning: { sv: "Rättning i gränssnittet", en: "Interface fix" },
  frOvSpar_backend: { sv: "Backend", en: "Backend" },
  frOvSpar_miljo: { sv: "Miljö", en: "Environment" },
  frOvSpar_data: { sv: "Data", en: "Data" },
  frOvSpar_sakerhet: { sv: "Säkerhet", en: "Security" },
  frOvSpar_beslut: { sv: "Beslut", en: "Decision" },
  frOvTillSnajp: {
    sv: "Felet ligger i produkten och blir ett ärende till Snajp.",
    en: "The fault is in the product and becomes a report to Snajp."
  },
  frOvIngetSpar: { sv: "Sorteringen valde inget spår.", en: "The triage chose no track." },
  frOvOlast: { sv: "Gick inte att läsa, och räknas inte som ett fynd", en: "Could not be read, and does not count as a finding" },
  frOvOlast_kunden: { sv: "kundens rad", en: "the customer's record" },
  frOvOlast_konto: { sv: "kontots sort", en: "the account type" },
  frOvOlast_leadsinstallningar: { sv: "kundens inställningar för Leads", en: "the customer's Leads settings" },
  frOvOlast_avsandare: { sv: "avsändarna", en: "the senders" },
  frOvOlast_inkorgar: { sv: "inkorgarna", en: "the inboxes" },
  frOvOlast_utskickskon: { sv: "utskickskön", en: "the send queue" },
  frOvOlast_las: { sv: "miljöns lås", en: "the environment's switches" },
  frOvOlast_inloggning: { sv: "inloggningen hos leverantören", en: "the provider sign-in" },
  frOvOlast_nycklar: { sv: "nycklarna", en: "the keys" },
  frOvOlast_tidigare: { sv: "kundens tidigare ärenden", en: "the customer's earlier reports" },
  /* Kodgranskarens skäl för ett nej (app/ka/motparter.py:GRANSKARENS_SKAL). */
  frOvKodNej_test_rott: { sv: "ett prov är rött eller kördes inte", en: "a test is red or did not run" },
  frOvKodNej_bild_visar_fel: { sv: "en bild visar felet kvar, eller ett nytt fel", en: "a screenshot still shows the fault, or a new one" },
  frOvKodNej_konsolfel: { sv: "konsolen har fel", en: "the console has errors" },
  frOvKodNej_spill_i_sidled: { sv: "något spiller över i sidled på telefon", en: "something overflows sideways on a phone" },
  frOvKodNej_fel_vy: { sv: "bilderna täcker inte varje vy ändringen rör", en: "the screenshots do not cover every view the change touches" },
  frOvKodNej_oklar_andring: { sv: "ändringen gör mer än rubriken säger", en: "the change does more than its title says" },
  frOvKodNej_tillganglighet: { sv: "ändringen försämrar tillgängligheten", en: "the change worsens accessibility" },
  frOvKodNej_text_saknar_oversattning: { sv: "en synlig text saknar svenska eller engelska", en: "a visible text lacks Swedish or English" },
  frOvKodNej_utanfor_uppdraget: { sv: "ändringen rör något utanför gränssnittet", en: "the change touches something outside the interface" },
  frOvKodNej_text_ovanpa_felvag: { sv: "en hjälptext lagd ovanpå ett flöde som leder fel", en: "a help text laid over a flow that leads wrong" },
  frOvKodNej_fel_lage: { sv: "kundens läge saknas bland bilderna", en: "the customer's state is missing from the screenshots" },
  frOvKodNej_prov_faller_inte_forst: {
    sv: "inget nytt prov föll före rättningen och gick efter den",
    en: "no new test failed before the fix and passed after it"
  },
  frOvKodNej_kunskap_saknas: {
    sv: "hjälpartikeln saknas eller stämmer inte med ändringen",
    en: "the help article is missing or does not match the change"
  },
  frOvKodNej_sparr_utan_ifyllnad: {
    sv: "en ny spärr saknar ifyllnad för de kunder som redan finns",
    en: "a new block lacks a backfill for the customers who already exist"
  },
  frOvIngenBedomning: {
    sv: "Agenten lämnade över medan den arbetade, inte i sorteringen.",
    en: "The agent handed over while working, not in the triage."
  },
  frOvProvat: { sv: "Provat", en: "Tried" },
  frOvIngetProvat: {
    sv: "Ingenting: sorteringen lämnade över innan agenten började.",
    en: "Nothing: the triage handed over before the agent started."
  },
  /* Agenten hade ärendet men ingen körning hann starta (till exempel skälet starten_avvisad). */
  frOvIngetStartat: {
    sv: "Ingenting: ingen körning hann starta.",
    en: "Nothing: no run had started."
  },
  frOvLagen: { sv: "Hur långt det nått", en: "How far it got" },
  frOvLage_byggt_i_development: { sv: "Byggt i development", en: "Built in development" },
  frOvLage_slappt_i_main: { sv: "Släppt i main", en: "Released in main" },
  frOvLage_sett_i_kundens_vy: { sv: "Sett i kundens vy", en: "Seen in the customer's view" },
  frOvJa: { sv: "Ja", en: "Yes" },
  frOvInteAn: { sv: "Inte än", en: "Not yet" },
  /* Kontrollen i main (uppgift 8.2b): villkoren för "Ute i Snajp", ett i taget. */
  frOvMain: { sv: "Kontrollen i main", en: "The check in main" },
  frOvMain_driftsatt: { sv: "Rättningen är driftsatt i main", en: "The fix is deployed in main" },
  frOvMain_sett: {
    sv: "Granskaren såg kundens sida i main, utan felet",
    en: "The reviewer saw the customer's page in main, without the fault"
  },
  frOvMain_las: { sv: "Låsen rättningen beror på är på i main", en: "The switches the fix depends on are on in main" },
  frOvMain_andra_kunder: { sv: "Ingen annan kund har samma läge", en: "No other customer has the same state" },
  frOvMain_svaret: {
    sv: "Svaret kan ges: ingen fråga väntar, och klickvägen finns",
    en: "The answer can be given: no question is waiting, and the click path exists"
  },
  frOvMain_kunskapen: {
    sv: "Beskedet säger nästa steg, och artikeln är uppdaterad",
    en: "The message says the next step, and the article is updated"
  },
  frOvMainDelas: { sv: "{n} kunder har samma läge", en: "{n} customers have the same state" },
  frOvMainHoll: { sv: "Höll", en: "Held" },
  frOvMainHollInte: { sv: "Höll inte", en: "Did not hold" },
  frOvRegel: { sv: "Kravet", en: "The requirement" },
  frOvGrund_lag: { sv: "Lag", en: "Law" },
  frOvGrund_snajps_val: { sv: "Snajps eget val", en: "Snajp's own choice" },
  frOvGrund_lag_och_snajps_val: { sv: "Lag, och Snajps val av hur", en: "Law, and Snajp's choice of how" },
  frOvKrav_foretagsnamn: { sv: "Företagsnamnet", en: "The company name" },
  frOvKrav_fot: { sv: "Foten", en: "The footer" },
  frOvKrav_policylank: { sv: "Länken till integritetspolicyn", en: "The privacy policy link" },
  frOvKrav_mejlval: { sv: "Hur kunden skickar mejl", en: "How the customer sends email" },
  frOvKrav_avsandare: { sv: "Avsändaren", en: "The sender" },
  frOvKrav_svarsvag: { sv: "Vart svaren går", en: "Where replies go" },
  frOvKrav_testlage: { sv: "Testläget", en: "Test mode" },
  frOvRegelText_foretagsnamn: {
    sv: "Behövs. Det ska framgå vem som svarar för marknadsföringen, också i mejl till bolag. Källa: marknadsföringslagen (2008:486) 9 §.",
    en: "Needed. It must be clear who is responsible for the marketing, in emails to companies too. Source: the Swedish Marketing Act (2008:486), section 9."
  },
  frOvRegelText_fot: {
    sv: "Behövs. Foten bär företagsnamnet och avregistreringslänken, som krävs i alla mejl, också till bolag. Källa: marknadsföringslagen (2008:486) 9 och 20 §§.",
    en: "Needed. The footer carries the company name and the unsubscribe link, which are required in every email, to companies too. Source: the Swedish Marketing Act (2008:486), sections 9 and 20."
  },
  frOvRegelText_policylank: {
    sv: "Lagen kräver informationen, inte länken: en namngiven person ska senast i första mejlet få veta vem som behandlar uppgiften, varför, varifrån den kommer och vilka rättigheter hen har (dataskyddsförordningen artikel 14.1, 14.2 och 14.3 b). Att resten bärs av en länk till kundens policy är Snajps val, och information i lager godtas (WP260 rev.01, punkt 35 och 36). Gäller bara mejl till namngivna personer.",
    en: "The law requires the information, not the link: a named person must be told, in the first email at the latest, who processes the data, why, where it comes from and what rights they have (GDPR Article 14(1), 14(2) and 14(3)(b)). That the rest is carried by a link to the customer's policy is Snajp's choice, and layered information is accepted (WP260 rev.01, paragraphs 35 and 36). Only applies to emails to named people."
  },
  frOvRegelText_mejlval: {
    sv: "Ingen lag kräver det. Behövs ändå: utan valet vet Snajp inte från vilken adress kundens mejl ska gå, och ett kundutskick går aldrig från Snajps adress.",
    en: "No law requires it. Still needed: without the choice Snajp does not know which address the customer's email should go from, and customer outreach never goes from Snajp's address."
  },
  frOvRegelText_avsandare: {
    sv: "Ingen lag kräver det. Behövs ändå: ett kundutskick går aldrig från Snajps adress, så utan en klar avsändare går inget ut.",
    en: "No law requires it. Still needed: customer outreach never goes from Snajp's address, so nothing goes out without a ready sender."
  },
  frOvRegelText_svarsvag: {
    sv: "Ingen lag kräver det. Behövs ändå: utan en brevlåda hade mottagarens svar försvunnit.",
    en: "No law requires it. Still needed: without a mailbox the recipient's reply would have disappeared."
  },
  frOvRegelText_testlage: {
    sv: "Ingen lag kräver det. Testläget skyddar mot riktiga utskick innan provperioden har startat, och kunden lyfter det själv genom att starta den.",
    en: "No law requires it. Test mode protects against real outreach before the trial has started, and the customer lifts it by starting the trial."
  },
  frOvNasta: { sv: "Nästa steg", en: "Next step" },
  frOvKlickvag: { sv: "Klickväg", en: "Click path" },
  frOvSteg_ta_rattningen: {
    sv: "Ta rättningen själv och sätt läget Rättning på gång, så att kunden ser att någon arbetar med det.",
    en: "Take the fix yourself and set the status Fix in progress, so the customer sees that someone is working on it."
  },
  frOvSteg_los_konflikten: {
    sv: "Ändringen krockar med development. Lös konflikten i ändringsbegäran och sätt sedan läget Rättning på gång.",
    en: "The change conflicts with development. Resolve the conflict in the pull request, then set the status Fix in progress."
  },
  frOvSteg_fraga_kunden: {
    sv: "Fråga kunden vad som skiljer sig, en fråga i taget och den viktigaste först.",
    en: "Ask the customer what differs, one question at a time and the most important first."
  },
  frOvSteg_las_kundens_svar: {
    sv: "Kunden sa att det blev sämre, och ändringen är återställd. Läs kundens svar under Händelser och ta rättningen själv.",
    en: "The customer said it got worse, and the change is reverted. Read the customer's reply under Events and take the fix yourself."
  },
  frOvSteg_svara_kunden: {
    sv: "Det här är ett svar, inte en rättning. Svara kunden med Stäng med förklaring, eller Fråga kunden om något saknas.",
    en: "This is an answer, not a fix. Answer the customer with Close with an explanation, or Ask the customer if something is missing."
  },
  frOvSteg_valj_spar: {
    sv: "Läs granskarens bild och kundens rapport, och välj spår: rätta själv, fråga kunden eller stäng med förklaring.",
    en: "Read the reviewer's view and the customer's report, and choose a track: fix it yourself, ask the customer or close with an explanation."
  },
  frOvSteg_las_sjalv: {
    sv: "Läs ärendet själv innan något görs. Rör det en behörighet eller en annan kunds data rättas ingenting i kundens arbetsyta förrän orsaken är känd.",
    en: "Read the report yourself before anything is done. If it concerns an access right or another customer's data, nothing is fixed in the customer's workspace until the cause is known."
  },
  frOvSteg_miljon: {
    sv: "Låset eller tjänsten sitter i Railway, utanför Snajp, och ett lås gäller först när tjänsten driftsatts om. Kundens läge ser du här:",
    en: "The lock or the service is in Railway, outside Snajp, and a lock only applies once the service has been redeployed. You see the customer's state here:"
  },
  frOvSteg_data: {
    sv: "Datan ändras med ett skript mot produktionen, torrkörning först. Kunden ser du här:",
    en: "The data is changed with a script against production, dry run first. You see the customer here:"
  },
  frOvSteg_beslut: {
    sv: "Skriv beslutet i docs/BESLUT.md med ditt resonemang, och svara sedan kunden.",
    en: "Write the decision in docs/BESLUT.md with your reasoning, then answer the customer."
  },
  frOvSteg_systemarendet: {
    sv: "Samma läge finns hos flera kunder. Rätta det en gång i systemärendet.",
    en: "The same state exists for several customers. Fix it once in the system report."
  },
  frAndradDoljs: {
    sv: "Ändrad nyss. Raden står kvar tills du byter filter eller laddar om sidan.",
    en: "Changed just now. The row stays until you change the filter or reload the page."
  }
};

/** `ADMIN`-uppslagning för ett känt språk. Kortare än `text(ADMIN.x)` i JSX. */
export function a(nyckel: keyof typeof ADMIN, locale: Locale): string {
  return ADMIN[nyckel][locale];
}

/**
 * Ett besked som redan är färdig text (backendens felmeddelande, en
 * anmärkning från servern) i samma form som en översatt text. Felstate i
 * adminkomponenterna bär `Localized`, så att fallbacktexterna byter språk;
 * backendens egna ord har bara ett språk och visas som de kom.
 */
export function ordagrant(text: string): Localized {
  return { sv: text, en: text };
}

/**
 * TIDSZONEN ÄR SPIKAD, och det är inte en detalj.
 *
 * Vyerna som kallar de här funktionerna är klientkomponenter, och en
 * klientkomponent renderas TVÅ gånger: en gång på servern (SSR) och en gång i
 * webbläsaren (hydrering). Servern kör i UTC, webbläsaren i besökarens zon. En
 * tidsstämpel som `2026-08-26T23:30:00Z` blir då 26 augusti på servern och 27
 * augusti i Stockholm — olika text på samma rad, alltså en hydreringskrock.
 *
 * `Europe/Stockholm` och inte besökarens zon: det ÄR besökarens zon här (en
 * intern driftvy för ett svenskt bolag), och en fast zon är det enda som gör
 * de två renderingarna identiska. Bonus: raderna visar numera lokal tid i
 * stället för den råa UTC-strängen den gamla vyn skrev ut.
 */
const TIDSZON = "Europe/Stockholm";

/**
 * Datum enligt språkvalet.
 *
 * `sv-SE` ger 2026-08-29 och `en-GB` ger 29/08/2026 — INTE `en-US`, som hade
 * gett 8/29/2026. En intern driftvy läses av folk som skriver datum bakifrån,
 * och den amerikanska ordningen är den enda som går att missläsa som en annan
 * giltig dag.
 */
export function datum(varde: string | null | undefined, locale: Locale): string {
  if (!varde) return "—";
  const d = new Date(varde);
  return Number.isNaN(d.getTime())
    ? "—"
    : d.toLocaleDateString(locale === "sv" ? "sv-SE" : "en-GB", { timeZone: TIDSZON });
}

/** Tidsstämpel i listor: datum och klockslag, utan sekunder och utan T. */
export function tidpunkt(varde: string, locale: Locale): string {
  const d = new Date(varde);
  if (Number.isNaN(d.getTime())) return varde.slice(0, 19).replace("T", " ");
  return d.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", {
    timeZone: TIDSZON,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  });
}

/** Tusentalsavgränsat heltal enligt språkvalet. */
export function antal(varde: number, locale: Locale): string {
  return varde.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
}
