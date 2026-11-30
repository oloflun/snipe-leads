import type { Tenant } from "./types";

/**
 * Livrustning AB / Nice To Be Alive — utbildning i HLR, första hjälpen och brand.
 *
 * Kunden behåller sin egen sajt. Vi levererar supportchatten: som widget
 * inbäddad på sajten (docs/WIDGET.md) och som länk (/chat/livrustning).
 *
 * Sajten bär sedan 2026-11-22 varumärket Nice To Be Alive (logga och namn),
 * och bolagsuppgifterna nedan följer kundens underlag 2026-11-19, samma som
 * i sajtens sidfot. `name` är däremot orört: det skickas till backenden när
 * en plattformsadmin öppnar kunden (lib/snajp/tenant.ts) och ska stämma med
 * `ss_tenants.name` (snajp-support/app/tenants/__init__.py). Namnet
 * besökaren ser står i `visningsnamn`.
 *
 * Paletten FÖLJER kundens sajt (Sebbes besked 2026-11-30, docs/BESLUT.md:
 * widgeten ska se ut som en del av sajten, inte som en främmande sak):
 * monitorsvart, ljusrosa EKG-papper och loggans magenta, som på sajten
 * betyder handling. Fel (--danger) ligger därför i tegelrött, tydligt skilt
 * från magentan i både ton och ljushet, och bekräftelse (--moss) är grön.
 * Före 2026-11-30 bar chatten Snajps formspråk med petrol som accent.
 */
export const livrustning: Tenant = {
  slug: "livrustning",
  name: "Livrustning AB",
  visningsnamn: "Nice To Be Alive",
  tagline: "Utbildning i HLR, första hjälpen och brand",
  website: "https://livrustning.se",
  supportKeyEnv: "SNAJP_KEY_LIVRUSTNING",

  // Widgetens publika nyckel — står i snippet:et på kundens sajt, ger ingen
  // åtkomst (se types.ts). Domänlistan är skyddet om den sprids: widgeten
  // renderas bara i ramar på Livrustnings egna domäner (+ 'self' för vår
  // testsida, läggs till automatiskt i frameAncestors).
  publicKey: "pk_livrustning_b16ab0bdad5130c90d8996b8",
  embedOrigins: [
    "https://livrustning.se",
    "https://www.livrustning.se",
    "https://livrustning.vercel.app"
  ],

  logo: {
    // Samma fil som sajtens sidhuvud (logga-ntba-mork-botten.webp): hjärtat
    // i magenta och vit ordbild, gjord för mörk botten.
    src: "/tenants/livrustning/logo-ntba-mork.webp",
    width: 900,
    height: 320,
    alt: "Nice To Be Alive",
    background: "dark"
  },

  // Sajtens färger (kunder/livrustning/src/app/globals.css i Umeå Webbdesigns
  // repo), omräknade till OKLCH: monitor #141116, monitor-linje #2c2630,
  // papper #fdf3f5, papper-djup #fae6ec, grafit #4b4550, magenta #e30646.
  palette: {
    ink: "0.184 0.011 312",
    ink2: "0.279 0.020 312",
    paper: "0.972 0.011 3",
    paper2: "0.943 0.023 357",
    mineral: "0.527 0.019 314",
    seal: "0.400 0.020 310",
    ochre: "0.582 0.231 17",
    moss: "0.45 0.075 145",
    danger: "0.47 0.150 40"
  },
  // Vitt på magenta: 4,79:1.
  accentText: "1 0 0",
  // Familjen Grotesk, sajtens typsnitt.
  typsnitt: "familjen-grotesk",

  company: {
    legalName: "Nice To Be Alive AB",
    orgNumber: "559408-6547",
    addresses: ["Katarina Bangata 26, 116 39 Stockholm"],
    phones: ["070-733 32 54"],
    email: "info@nicetobealive.se"
  },

  // Sökvägar på kundens sajt: räknas från den sida widgeten ligger på, så
  // att de följer med när sajten flyttar från livrustning.vercel.app till
  // livrustning.se.
  integritetspolicy: "/integritetspolicy",
  kontaktsida: "/kontakt",

  // Bubblan som frågar först. "Dygnet runt" är ett påstående om AGENTEN,
  // som svarar när som helst — når frågan en människa säger chatten det
  // själv i samma stund, så de två beskeden kan inte säga emot varandra.
  widgetInbjudan: {
    rubrik: "Frågor om utbildningar?",
    text: "Jag svarar dygnet runt."
  },

  supportIntro: "Fråga om utbildningar, bokning, offert eller intyg.",
  supportPrompts: [
    "Vi är 15 personer på kontoret — hur bokar vi en HLR-kurs?",
    "Vad ingår i en Säkerhetsdag?",
    "Hur många kan vara med på ett eHLR-Event?",
    "Hur får deltagarna sitt intyg?",
    "Hur blir vi en Hjärtsäker zon?"
  ]
};
