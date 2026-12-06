/**
 * Inbjudan till en arbetsyta som mejl (planen P11 steg 7).
 *
 * Mejlet byggs av en ren funktion, så att texten går att pröva utan nät, och
 * skickas genom en sändare som anroparen ger (`skickaTransaktionsmail` i
 * lib/mail.ts i appen, en stubbe i testerna). Inga `@/`-importer: nodens
 * testkörare läser filen som den är (lib/inbjudan.test.ts).
 *
 * Mejlet går från plattformens adress (`SMTP_FROM`), samma väg som
 * lösenordsåterställningen: det är Snajps mejl till en ny användare, inte ett
 * utskick för kunden (fråga 6 till Anton i docs/plan-buddy/p11.md). Den
 * inbjudnas språk är okänt, så mejlet står på svenska och engelska.
 *
 * Länken bär en token men ingen adress (granskningen S3). Kontot skapas utan
 * att adressen bekräftas, så adressen ensam räcker inte: länken
 * (`app/inbjudan/[token]/route.ts`) lägger token i en kaka, registreringen
 * sätter dess hash på kontot, och databasens trigger löser in inbjudan bara
 * när hashen och adressen stämmer (migration 196, punkt 8). Databasen sparar
 * bara hashen, aldrig token.
 */

import { createHash, randomBytes } from "node:crypto";

/** Kakan som bär token från länken till registreringen. */
export const INBJUDNINGSKAKA = "snajp_inbjudan";

/** 32 slumpade byte, base64url utan utfyllnad: 43 tecken. */
export function nyInbjudningstoken(): { token: string; hash: string } {
  const token = randomBytes(32).toString("base64url");
  return { token, hash: inbjudningshash(token) };
}

/** Det databasen sparar och jämför: sha256 av token, hex. */
export function inbjudningshash(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}

/** Har värdet en tokens form? Allt annat läggs aldrig i kakan eller på kontot. */
export function arInbjudningstoken(varde: string | null | undefined): varde is string {
  return typeof varde === "string" && /^[A-Za-z0-9_-]{43}$/.test(varde);
}

export type Inbjudningsroll = "admin" | "saljare" | "viewer";

const ROLLNAMN: Record<Inbjudningsroll, { sv: string; en: string }> = {
  admin: { sv: "admin", en: "admin" },
  saljare: { sv: "säljare", en: "sales" },
  viewer: { sv: "läsare", en: "read only" }
};

export type Inbjudningsuppgifter = {
  /** Arbetsytans namn. */
  arbetsyta: string;
  /** Den som bjuder in, som namnet står i profilen. Saknas namnet sägs bara arbetsytan. */
  inbjudare: string | null;
  roll: Inbjudningsroll;
  /** Appens bas-URL (`appBasUrl()`), utan avslutande snedstreck. */
  bas: string;
  /** Inbjudans token (`nyInbjudningstoken`). Står bara i mejlets länk. */
  token: string;
};

export type Inbjudningsmejl = { amne: string; brodtext: string; lank: string };

/** Ett namn som går att sätta i en mening: inga radbrytningar, högst 80 tecken. */
function rent(s: string | null | undefined): string {
  return (s ?? "").replace(/[\r\n\t]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 80);
}

export function inbjudningsmejl(u: Inbjudningsuppgifter): Inbjudningsmejl {
  const arbetsyta = rent(u.arbetsyta) || "Snajp";
  const inbjudare = rent(u.inbjudare);
  const roll = ROLLNAMN[u.roll];
  const lank = `${u.bas.replace(/\/+$/, "")}/inbjudan/${u.token}`;
  const avSv = inbjudare ? `${inbjudare} har bjudit in dig` : "Du är inbjuden";
  const avEn = inbjudare ? `${inbjudare} has invited you` : "You are invited";
  return {
    lank,
    amne: `Inbjudan till ${arbetsyta} i Snajp / Invitation to ${arbetsyta} on Snajp`,
    brodtext: [
      "Hej!",
      "",
      `${avSv} till arbetsytan ${arbetsyta} i Snajp, som ${roll.sv}.`,
      "Skapa ditt konto med den här adressen genom länken, så läggs du till i arbetsytan när kontot är klart:",
      "",
      lank,
      "",
      "Har du redan ett konto i Snajp läggs du inte till av inbjudan. Svara då den som bjöd in dig.",
      "Väntade du dig inte inbjudan kan du låta bli att göra något.",
      "",
      "* * *",
      "",
      "Hi!",
      "",
      `${avEn} to the workspace ${arbetsyta} on Snajp, as ${roll.en}.`,
      "Create your account with this address through the link, and you are added to the workspace when the account is ready:",
      "",
      lank,
      "",
      "If you already have a Snajp account, the invitation does not add you. Reply to the person who invited you instead.",
      "If you did not expect the invitation, you do not need to do anything."
    ].join("\n")
  };
}

export type Sandare = (args: { till: string; amne: string; brodtext: string }) => Promise<void>;

/**
 * Skickar inbjudan. Kastar aldrig: svaret säger om mejlet gick, så att
 * inbjudan (som redan är sparad) aldrig rapporteras som misslyckad för att
 * mejlet inte gick, och aldrig som mejlad när den inte blev det.
 */
export async function skickaInbjudan(
  till: string,
  uppgifter: Inbjudningsuppgifter,
  skicka: Sandare | null
): Promise<"skickad" | "utan_mailvag" | "fel"> {
  if (!skicka) return "utan_mailvag";
  const mejl = inbjudningsmejl(uppgifter);
  try {
    await skicka({ till, amne: mejl.amne, brodtext: mejl.brodtext });
    return "skickad";
  } catch {
    return "fel";
  }
}
