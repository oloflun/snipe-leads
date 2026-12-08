/**
 * Inställningar › Mejl och rutan Välj hur ni skickar (planen 2026-12-04, P2 och
 * tillägg A). Backenden räknar fram översikten (`GET /api/mejl`,
 * snajp-support/app/leads/avsandare.py: `oversikt`); den här filen är typerna,
 * texterna och logiken utan gränssnitt, prövad i mejl.test.ts.
 *
 * Tre sätt att skicka: egen domän, kopplad inkorg och Snajp-adress. Tills det
 * valda sättet är klart går mejlen från kundens Snajp-adress (tillägg A punkt 4),
 * och utan val går inget utskick alls (kravet `mejlval` i beredskapen).
 *
 * Ren fil utan beroenden utöver typer.
 */
import type { Localized } from "@/lib/i18n";
import { far, rollUr, type Roll } from "../auth/roller.ts";
import { ADMIN_VALJER } from "./beredskap.ts";

export type Mejlval = "egen_doman" | "inkorg" | "snajp_adress";

export const MEJLVAL: readonly Mejlval[] = ["snajp_adress", "inkorg", "egen_doman"];

/** Varför inget utskick går just nu, eller null. */
export type Mejlhinder = "mejlval" | "saknas" | "svarsvag" | null;

export type Avsandare = {
  id: string;
  namn: string;
  adress: string;
  slag: "egen" | "inkorg" | "snajp";
  svarslage: "via_snajp" | "direkt";
  vidare_till: string | null;
  standard: boolean;
  /** Adressen mejlen går från med den här raden, eller null när den inte kan skicka. */
  skickar_fran: string | null;
};

export type Mejloversikt = {
  mejlval: Mejlval | null;
  idag: {
    hinder: Mejlhinder;
    fran_adress: string | null;
    fran_namn: string | null;
    svar_till: string | null;
    /** inkorg, via_snajp, vidare, egen_doman eller null. */
    svarsvag: string | null;
    svar_syns: boolean;
    slag: string | null;
    /** Avsändaren som skickar i dag (raden i `avsandare`), eller null. */
    avsandare_id: string | null;
  };
  avsandare: Avsandare[];
  satt: {
    egen_doman: { tillganglig: boolean; klar: boolean; doman: string | null; status: string | null };
    inkorg: {
      tillganglig: boolean;
      klar: boolean;
      inkorgar: string[];
      fran_inkorgen: boolean;
      microsoft365: string;
      /** Leverantörerna kunden kan logga in hos (inkorg_oauth.py). Saknas hos en äldre backend. */
      inloggning?: ("google" | "microsoft")[];
      /** En inkorg med app-lösenord skickar från sin egen adress (SMTP). */
      smtp?: boolean;
    };
    snajp_adress: { tillganglig: boolean; skal: string | null; adress: string | null; klar: boolean };
  };
  /** Snajp-adressen har ingen brevlåda: utan kopplad inkorg behövs en adress dit svaren går. */
  behover_svarsadress: boolean;
  /** Snajp tar emot svaren (brevlådan för svarsadresserna är inställd). */
  mottagning: boolean;
};

/** Händelsen när valet eller en avsändare ändrats: sidan och rutan läser om översikten. */
export const MEJL_ANDRAT = "snajp:mejl-andrat";

// ---------------------------------------------------------------------------
// De tre sätten
// ---------------------------------------------------------------------------

/** Ett sätt i guiden och i rutan: namnet, en mening om vad det innebär och hur lång tid det tar. */
export const SATT: Record<Mejlval, { namn: Localized; mening: Localized; tid: Localized }> = {
  snajp_adress: {
    namn: { sv: "Snajp-adress", en: "Snajp address" },
    mening: {
      sv: "Mejlen går från en adress hos Snajp med ert företagsnamn. Svaren skickas vidare till er.",
      en: "The emails go from an address at Snajp with your company name. Replies are forwarded to you."
    },
    tid: { sv: "Klart direkt.", en: "Ready at once." }
  },
  inkorg: {
    namn: { sv: "Kopplad inkorg", en: "Connected mailbox" },
    mening: {
      sv: "Svaren kommer till er egen inkorg och syns i Snajp.",
      en: "Replies come to your own mailbox and show in Snajp."
    },
    tid: { sv: "Ungefär två minuter med inloggning, fem med ett app-lösenord.", en: "About two minutes with sign-in, five with an app password." }
  },
  egen_doman: {
    namn: { sv: "Egen domän", en: "Your own domain" },
    mening: {
      sv: "Mejlen går från en adress på er egen domän, till exempel hej@bolaget.se.",
      en: "The emails go from an address on your own domain, for example hello@company.com."
    },
    tid: {
      sv: "Kräver några rader hos den som sköter er domän. Brukar vara klart inom ett dygn.",
      en: "Needs a few records with whoever runs your domain. Usually ready within a day."
    }
  }
};

/**
 * Vilka brevlådor valet Kopplad inkorg gäller, och var mejlen går från: med
 * inloggningen hos Google eller Microsoft från inkorgens egen adress, med
 * app-lösenord från Snajp-adressen (utom när plattformen släpper ut SMTP).
 */
export function inkorgsrad(o: Mejloversikt): Localized {
  const lev = o.satt.inkorg.inloggning ?? [];
  const google = lev.includes("google");
  const microsoft = lev.includes("microsoft");
  if (google && microsoft) {
    return {
      sv: "Logga in med Google eller Microsoft (Gmail, Google Workspace, Outlook och Microsoft 365), så går mejlen från er egen adress. iCloud och andra brevlådor kopplas med app-lösenord.",
      en: "Sign in with Google or Microsoft (Gmail, Google Workspace, Outlook and Microsoft 365), and the emails go from your own address. iCloud and other mailboxes connect with an app password."
    };
  }
  if (google) {
    return {
      sv: "Logga in med Google (Gmail och Google Workspace), så går mejlen från er egen adress. iCloud och andra brevlådor kopplas med app-lösenord. Microsoft 365 och Outlook kommer snart.",
      en: "Sign in with Google (Gmail and Google Workspace), and the emails go from your own address. iCloud and other mailboxes connect with an app password. Microsoft 365 and Outlook are coming soon."
    };
  }
  if (microsoft) {
    return {
      sv: "Logga in med Microsoft (Outlook och Microsoft 365), så går mejlen från er egen adress. Gmail, iCloud och andra brevlådor kopplas med app-lösenord.",
      en: "Sign in with Microsoft (Outlook and Microsoft 365), and the emails go from your own address. Gmail, iCloud and other mailboxes connect with an app password."
    };
  }
  return o.satt.inkorg.smtp
    ? {
        sv: "Gmail, iCloud och andra brevlådor med IMAP, med ett app-lösenord. Microsoft 365 och Outlook kommer snart.",
        en: "Gmail, iCloud and other mailboxes with IMAP, with an app password. Microsoft 365 and Outlook are coming soon."
      }
    : {
        sv: "Gmail, iCloud och andra brevlådor med IMAP, med ett app-lösenord. Mejlen går då från er Snajp-adress och svaren till inkorgen. Microsoft 365 och Outlook kommer snart.",
        en: "Gmail, iCloud and other mailboxes with IMAP, with an app password. The emails then go from your Snajp address and replies to the mailbox. Microsoft 365 and Outlook are coming soon."
      };
}

/** Valet i löpande text ("Ni har valt er Snajp-adress"), samma ord som beredskapens krav (beredskap.py: `_VALETS_NAMN`). */
export const VALT: Record<Mejlval, Localized> = {
  snajp_adress: { sv: "er Snajp-adress", en: "your Snajp address" },
  inkorg: { sv: "er kopplade inkorg", en: "your connected mailbox" },
  egen_doman: { sv: "er egen domän", en: "your own domain" }
};

export type Ton = "klar" | "vantar" | "inte";

/**
 * Läget för ett sätt, som en kort rad: klart, vad som återstår, eller varför det
 * inte går att välja. `valbart` är falskt bara när sättet inte finns alls.
 */
export function sattlage(o: Mejloversikt, val: Mejlval): { ton: Ton; text: Localized; valbart: boolean } {
  if (val === "snajp_adress") {
    const s = o.satt.snajp_adress;
    if (!s.tillganglig || !s.adress) {
      return {
        ton: "inte",
        valbart: false,
        text: {
          sv: "Går inte att välja än: Snajp har inte ställt in adresserna. Välj egen domän eller kopplad inkorg.",
          en: "Cannot be chosen yet: Snajp has not set the addresses up. Choose your own domain or a connected mailbox."
        }
      };
    }
    return { ton: "klar", valbart: true, text: { sv: `Er adress: ${s.adress}`, en: `Your address: ${s.adress}` } };
  }
  if (val === "inkorg") {
    const s = o.satt.inkorg;
    if (!s.klar) {
      return { ton: "vantar", valbart: true, text: { sv: "Ingen inkorg är kopplad än.", en: "No mailbox is connected yet." } };
    }
    const adresser = s.inkorgar.join(", ");
    return {
      ton: "klar",
      valbart: true,
      text: s.fran_inkorgen
        ? { sv: `Kopplad: ${adresser}. Mejlen går från inkorgens adress.`, en: `Connected: ${adresser}. The emails go from the mailbox address.` }
        : { sv: `Kopplad: ${adresser}`, en: `Connected: ${adresser}` }
    };
  }
  const s = o.satt.egen_doman;
  if (!s.doman) return { ton: "vantar", valbart: true, text: { sv: "Ingen domän är tillagd än.", en: "No domain has been added yet." } };
  if (s.klar) return { ton: "klar", valbart: true, text: { sv: `${s.doman} är kontrollerad och klar.`, en: `${s.doman} is checked and ready.` } };
  return {
    ton: "vantar",
    valbart: true,
    text: { sv: `${s.doman} väntar på raderna hos er domänleverantör.`, en: `${s.doman} is waiting for the records at your domain provider.` }
  };
}

/** Skickar det valda sättet redan, eller går mejlen från Snajp-adressen så länge? */
export function valetArKlart(o: Mejloversikt, val: Mejlval): boolean {
  if (val === "snajp_adress") return o.satt.snajp_adress.klar;
  return val === "inkorg" ? o.satt.inkorg.klar : o.satt.egen_doman.klar;
}

/**
 * Raden under valet när det valda sättet inte är klart än: vad som gäller så
 * länge. Null när sättet är klart eller när inget går att säga.
 */
export function salange(o: Mejloversikt, val: Mejlval): Localized | null {
  if (val === "snajp_adress" || valetArKlart(o, val)) return null;
  const snajp = o.satt.snajp_adress.adress;
  if (!snajp) {
    return {
      sv: "Inget mejl går ut förrän det här är klart: Snajp-adresser går inte att använda än.",
      en: "No email goes out until this is ready: Snajp addresses cannot be used yet."
    };
  }
  return val === "inkorg"
    ? { sv: `Tills inkorgen är kopplad går mejlen från ${snajp}.`, en: `Until the mailbox is connected the emails go from ${snajp}.` }
    : { sv: `Tills domänen är klar går mejlen från ${snajp}.`, en: `Until the domain is ready the emails go from ${snajp}.` };
}

// ---------------------------------------------------------------------------
// Hur mejlen går i dag
// ---------------------------------------------------------------------------

/** Varför inget utskick går, i klartext. */
export const HINDERTEXT: Record<Exclude<Mejlhinder, null>, { rubrik: Localized; text: Localized }> = {
  mejlval: {
    rubrik: { sv: "Inget utskick går än", en: "No email goes out yet" },
    text: {
      sv: "Ni har inte valt hur ni skickar. Körningar och utkast fungerar som vanligt, men inget mejl går ut förrän valet är gjort.",
      en: "You have not chosen how you send. Runs and drafts work as usual, but no email goes out until the choice is made."
    }
  },
  saknas: {
    rubrik: { sv: "Avsändare saknas", en: "No sender" },
    text: {
      sv: "Sättet ni valt är inte klart än, och Snajp-adresser går inte att använda just nu. Inget mejl går ut förrän en avsändare finns.",
      en: "The way you chose is not ready yet, and Snajp addresses cannot be used right now. No email goes out until there is a sender."
    }
  },
  svarsvag: {
    rubrik: { sv: "Svaren har ingenstans att ta vägen", en: "Replies have nowhere to go" },
    text: {
      sv: "Snajp-adressen har ingen egen inkorg. Ange en adress som svaren skickas till, eller koppla en inkorg. Inget mejl går ut förrän det är gjort.",
      en: "The Snajp address has no mailbox of its own. Give an address the replies are sent to, or connect a mailbox. No email goes out until that is done."
    }
  }
};

/**
 * Hindrets väg för den som inte får välja hur kunden skickar (säljare): ingen
 * länk till de låsta valen, bara vem som gör det. Samma ord som kravet på
 * Godkänn (bildfynd B6 och B7, granskningen av P2 2026-12-05).
 */
export const BE_AGAREN: Record<Exclude<Mejlhinder, null>, Localized> = {
  mejlval: { sv: "Be arbetsytans ägare eller en admin välja hur ni skickar.", en: "Ask the workspace owner or an admin to choose how you send." },
  saknas: { sv: "Be arbetsytans ägare eller en admin göra klart avsändaren.", en: "Ask the workspace owner or an admin to finish setting up the sender." },
  svarsvag: { sv: "Be arbetsytans ägare eller en admin ange vart svaren går.", en: "Ask the workspace owner or an admin to set where replies go." }
};

/** Raden vid valen för den som inte får ändra dem (bildfynd B6). */
export const BARA_AGAREN_ANDRAR: Localized = {
  sv: "Bara arbetsytans ägare och admin kan ändra hur ni skickar.",
  en: "Only the workspace owner and admins can change how you send."
};

/** Vart svaren går i dag, som en mening. */
export function svarstext(o: Mejloversikt): Localized {
  const i = o.idag;
  if (i.hinder === "mejlval") return { sv: "Bestäms när ni valt hur ni skickar.", en: "Set once you have chosen how you send." };
  if (i.hinder === "saknas") return { sv: "Bestäms när avsändaren finns.", en: "Set once there is a sender." };
  if (i.hinder === "svarsvag") return { sv: "Ingenstans än.", en: "Nowhere yet." };
  if (i.svarsvag === "inkorg") {
    const till = i.svar_till ? ` ${i.svar_till}` : "";
    return { sv: `Till er inkorg${till}. De syns i Snajp.`, en: `To your mailbox${till}. They show in Snajp.` };
  }
  if (i.svarsvag === "via_snajp") {
    const vidare = o.avsandare.find((a) => a.id === i.avsandare_id)?.vidare_till;
    return vidare
      ? { sv: `Snajp tar emot dem, visar dem i Snajp och skickar en kopia till ${vidare}.`, en: `Snajp receives them, shows them in Snajp and sends a copy to ${vidare}.` }
      : { sv: "Snajp tar emot dem och visar dem i Snajp.", en: "Snajp receives them and shows them in Snajp." };
  }
  const vart = i.svar_till ?? i.fran_adress ?? "";
  return {
    sv: `Till ${vart}. De syns inte i Snajp förrän en inkorg är kopplad.`,
    en: `To ${vart}. They do not show in Snajp until a mailbox is connected.`
  };
}

/** Avsändaren som den står i mottagarens inkorg: `Namn <adress>`, eller bara adressen. */
export function franrad(namn: string | null | undefined, adress: string | null | undefined): string {
  const a = (adress ?? "").trim();
  const n = (namn ?? "").trim();
  if (!a) return "";
  return n ? `${n} <${a}>` : a;
}

/**
 * En adress i delar som får brytas mellan sig: före `<` och före `@`. Ytan
 * ritar en `<wbr>` mellan delarna, så att en smal skärm bryter där och aldrig
 * mitt i domänen (bildfynd B3, granskningen av P2 2026-12-05).
 */
export function adressdelar(text: string): string[] {
  return text ? text.split(/(?=[<@])/) : [];
}

/**
 * Avsändaren ett skickat mejl gick med, som leadets historik bär den
 * (`GET /leads/prospects/{id}/tidslinje`, snajp-support/app/leads/avsandare.py:
 * `skickat_fran`). Sparad på mejlet när det gick, inte läst ur dagens inställningar.
 */
export type SkickatFran = { adress: string; namn: string | null; svar_till: string | null; svar_via_snajp: boolean };

/** Raden Skickat från under ett utgående mejl, eller null när ingen avsändare är sparad (mejl från före P2). */
export function skickatFran(f: SkickatFran | null | undefined): Localized | null {
  const fran = f ? franrad(f.namn, f.adress) : "";
  if (!f || !fran) return null;
  const svar: Localized | null = f.svar_via_snajp
    ? { sv: " Svaret tas emot av Snajp.", en: " The reply is received by Snajp." }
    : f.svar_till
      ? { sv: ` Svar till ${f.svar_till}.`, en: ` Replies to ${f.svar_till}.` }
      : null;
  return { sv: `Skickat från ${fran}.${svar?.sv ?? ""}`, en: `Sent from ${fran}.${svar?.en ?? ""}` };
}

/** Avsändaren som skickar i dag, eller Snajp-adressens rad när inget skickar än. */
export function aktivAvsandare(o: Mejloversikt): Avsandare | null {
  return (
    o.avsandare.find((a) => a.id === o.idag.avsandare_id) ??
    o.avsandare.find((a) => a.standard) ??
    o.avsandare.find((a) => a.slag === "snajp") ??
    null
  );
}

// ---------------------------------------------------------------------------
// Svarsadressen
// ---------------------------------------------------------------------------

const ADRESS = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export const SVARSADRESS_FEL: Localized = {
  sv: "Ange en mejladress dit svaren ska gå, till exempel namn@bolaget.se.",
  en: "Enter an email address for the replies, for example name@company.com."
};

/** Felet för svarsadressen, eller null. `kravs`: fältet får inte vara tomt. */
export function svarsadressfel(varde: string, kravs: boolean): Localized | null {
  const v = varde.trim();
  if (!v) return kravs ? SVARSADRESS_FEL : null;
  return ADRESS.test(v) && v.length <= 320 ? null : SVARSADRESS_FEL;
}

// ---------------------------------------------------------------------------
// Egen domän
// ---------------------------------------------------------------------------

/** Mejlleverantörens domänrad (`GET /api/sending-domain`): bara det sidan visar. */
export type Domankonfig = {
  sending_domain: string;
  from_local_part: string;
  from_name: string | null;
  reply_to: string | null;
  status: string | null;
  dns_records: unknown;
};

export type Dnsrad = { typ: string; namn: string; varde: string; prioritet: string | null; klar: boolean };

/**
 * DNS-raderna som kunden lägger in hos sin domänleverantör, i en form tabellen
 * kan visa. Leverantörens rader bär `type`, `name`, `value`, ibland `priority`
 * och `status`; en rad utan typ eller värde tas inte med. `dns_records` kan
 * komma som JSON-text (jsonb ur databasen).
 */
export function dnsrader(dns: unknown): Dnsrad[] {
  let rader: unknown = dns;
  if (typeof rader === "string") {
    try {
      rader = JSON.parse(rader);
    } catch {
      return [];
    }
  }
  if (!Array.isArray(rader)) return [];
  const ut: Dnsrad[] = [];
  for (const r of rader) {
    if (!r || typeof r !== "object") continue;
    const p = r as Record<string, unknown>;
    const typ = String(p.type ?? "").trim().toUpperCase();
    const varde = String(p.value ?? "").trim();
    if (!typ || !varde) continue;
    const prio = p.priority;
    ut.push({
      typ,
      namn: String(p.name ?? "").trim() || "@",
      varde,
      prioritet: prio == null || prio === "" ? null : String(prio),
      klar: String(p.status ?? "").toLowerCase() === "verified"
    });
  }
  return ut;
}

/** Domänens läge hos mejlleverantören, i klartext. */
export function domanlage(status: string | null | undefined): { ton: Ton; text: Localized } {
  const s = String(status ?? "").toLowerCase();
  if (s === "verified") return { ton: "klar", text: { sv: "Kontrollerad och klar", en: "Checked and ready" } };
  if (s === "failed" || s === "temporary_failure") {
    return {
      ton: "inte",
      text: {
        sv: "Raderna hittades inte. Kontrollera att de står exakt som här och försök igen.",
        en: "The records were not found. Check that they match exactly and try again."
      }
    };
  }
  if (s === "pending") {
    return {
      ton: "vantar",
      text: {
        sv: "Kontrollen pågår. Det kan ta upp till ett dygn innan raderna syns.",
        en: "The check is running. It can take up to a day before the records show."
      }
    };
  }
  return { ton: "vantar", text: { sv: "Väntar på att raderna läggs in", en: "Waiting for the records to be added" } };
}

/** Fälten i Namn och svar som de står i formuläret. */
export type Svarsfalt = { namn: string; vidare: string; viaSnajp: boolean };

/**
 * Det som ändrats i Namn och svar, som kroppen till `PUT /mejl/avsandare/{id}`.
 * Bara fält som syns räknas: med en kopplad inkorg döljs svarsadressen och
 * växeln, och utan mottagning döljs växeln. Förut räknades ett ändrat men dolt
 * fält som en ändring, och Spara skickade ett tomt PUT och sa "Sparat"
 * (granskningen av P2 2026-12-05, fynd 16).
 */
export function avsandarandring(
  v: Svarsfalt,
  start: Svarsfalt,
  syns: { medInkorg: boolean; mottagning: boolean }
): { namn?: string; vidare_till?: string; svarslage?: "via_snajp" | "direkt" } {
  const falt: { namn?: string; vidare_till?: string; svarslage?: "via_snajp" | "direkt" } = {};
  if (v.namn.trim() !== start.namn.trim()) falt.namn = v.namn.trim();
  if (!syns.medInkorg && v.vidare.trim() !== start.vidare.trim()) falt.vidare_till = v.vidare.trim();
  if (!syns.medInkorg && syns.mottagning && v.viaSnajp !== start.viaSnajp) falt.svarslage = v.viaSnajp ? "via_snajp" : "direkt";
  return falt;
}

/**
 * Ordningen mellan översiktens läsningar och skrivningar. Bara den senast
 * startade läsningen får sätta läget, och en skrivning (vars svar är det nya
 * läget) gör varje pågående läsning inaktuell. Förut kunde en GET som startade
 * före en sparning komma tillbaka efter den och skriva över det nya läget med
 * det gamla (granskningen av P2 2026-12-05, fynd 14).
 */
export class Svarsordning {
  private nr = 0;

  /** En läsning startar: numret den ska visa upp när svaret kommer. */
  start(): number {
    this.nr += 1;
    return this.nr;
  }

  /** Får svaret på läsning `nr` sättas? */
  galler(nr: number): boolean {
    return nr === this.nr;
  }

  /** Ett nyare läge kom från en skrivning: pågående läsningar kastas. */
  skrivet(): void {
    this.nr += 1;
  }
}

/**
 * Raden vid Kontrollera efter kontrollen, ur domänens status som den läses om
 * (granskningen av P2 2026-12-05, fynd 8). Förut stod "Kontrollen är startad"
 * oavsett vad leverantören svarade.
 */
export function kontrollutfall(status: string | null | undefined): { text: Localized; fel: boolean } {
  const s = String(status ?? "").toLowerCase();
  if (s === "verified") {
    return { text: { sv: "Domänen är kontrollerad. Mejlen går från den.", en: "The domain is verified. The emails go from it." }, fel: false };
  }
  if (s === "failed" || s === "temporary_failure") {
    return {
      text: {
        sv: "Leverantören hittade inte raderna. Kontrollera att de står exakt som här och försök igen.",
        en: "The provider did not find the records. Check that they match exactly and try again."
      },
      fel: true
    };
  }
  return {
    text: { sv: "Kontrollen är startad. Läget uppdateras här när raderna hittats.", en: "The check has started. The status updates here once the records are found." },
    fel: false
  };
}

const DOMAN = /^[a-z0-9][a-z0-9.-]+\.[a-z]{2,}$/;
const LOKALDEL = /^[a-z0-9._+-]+$/;

export type Domanfalt = "doman" | "lokaldel" | "svar";

/** Felen i formuläret för en ny domän, per fält. Samma regler som backendens `DomainCreate`. */
export function domanfel(v: { doman: string; lokaldel: string; svar: string }): Partial<Record<Domanfalt, Localized>> {
  const fel: Partial<Record<Domanfalt, Localized>> = {};
  if (!DOMAN.test(rensadDoman(v.doman))) fel.doman = { sv: "Skriv domänen utan https och utan @, till exempel bolaget.se.", en: "Enter the domain without https and without @, for example company.com." };
  if (!LOKALDEL.test(v.lokaldel.trim().toLowerCase())) fel.lokaldel = { sv: "Skriv det som står före @, till exempel hej.", en: "Enter what comes before the @, for example hello." };
  const svar = svarsadressfel(v.svar, true);
  if (svar) fel.svar = svar;
  return fel;
}

/**
 * Domänen som kunden menade: utan protokoll, `www.`, snedstreck och @, och med
 * å, ä och ö i den form DNS och leverantören läser (punycode, `xn--`). Förut
 * fick en sådan domän beskedet "utan https och utan @", som inte var felet
 * (granskningen av P2 2026-12-05, småsak).
 */
export function rensadDoman(text: string): string {
  const ren = text
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, "")
    .replace(/^www\./, "")
    .replace(/^@/, "")
    .replace(/\/.*$/, "");
  if (![...ren].some((t) => t.charCodeAt(0) > 127)) return ren;
  try {
    return new URL(`http://${ren}`).hostname;
  } catch {
    return ren;
  }
}

// ---------------------------------------------------------------------------
// Vem som får välja
// ---------------------------------------------------------------------------

/** Det som behövs ur `useDashboard()` för att avgöra vem som väljer. */
export type Valjarlage = {
  signedIn: boolean;
  arLasare: boolean;
  /** Rolltabellens roll (lib/auth/roller.ts). Utelämnad (förhandsvisningen, testläget): ingen begränsning härifrån. */
  roll?: Roll;
  impersonation?: unknown;
  isDemo: boolean;
  /**
   * Testkunden (`testkund-<…>`, DashboardState.arTestkund) bär `isDemo` tills provperioden
   * startar (migration 040 och 172), men är en riktig kund som ska välja vid inloggningen.
   */
  arTestkund?: boolean;
  vy: "admin" | "demo" | "kund";
  products: readonly string[];
};

/** Sluggen för en testkund, samma regel som DashboardState.arTestkund och backendens `testlage.ar_testkund_slug`. */
export function arTestkundSlug(slug: string | null | undefined): boolean {
  return slug === "testkund" || Boolean(slug?.startsWith("testkund-"));
}

/**
 * Är arbetsytan en demo i mejlvalets mening? Demokontot och demovyn, men inte en testkund:
 * en testkund som valde Testkund i onboardingen bär `isDemo` tills provperioden startar,
 * och fick därför aldrig rutan Välj hur ni skickar (Antons fynd i development 2026-12-06).
 * I testläget skickas ändå ingenting (docs/crm/TESTLAGE.md § 1.2); valet gäller när läget lyfts.
 */
export function arMejldemo(l: Pick<Valjarlage, "isDemo" | "arTestkund" | "vy">): boolean {
  return (l.isDemo && !l.arTestkund) || l.vy === "demo";
}

/**
 * Får den som tittar välja hur kunden skickar (tillägg A punkt 2)? Rolltabellens
 * handling `mejl`: ägare och admin (P11; orkestratörens beslut 2026-12-06,
 * docs/BESLUT.md). Aldrig läsrollen, en säljare, ett kundbesök eller en demo (en testkund är ingen demo här).
 * Hövlighet i gränssnittet: spärren sitter i proxyn
 * (app/api/snajp-support/mejl/[[...path]]/route.ts, `mejlsparr` nedan) och i backenden.
 */
export function farValjaMejlvag(l: Valjarlage): boolean {
  const rollen = l.roll === undefined || far(l.roll, "mejl");
  return l.signedIn && !l.arLasare && rollen && !l.impersonation && !arMejldemo(l);
}

/** Ska rutan Välj hur ni skickar visas? Bara för den som får välja, med Leads, och bara när valet är tomt. */
export function visaMejlrutan(l: Valjarlage, o: Mejloversikt | null): boolean {
  return o != null && o.mejlval == null && l.products.includes("leads") && farValjaMejlvag(l);
}

/**
 * Rutans läge för ramen: `okand` medan översikten inte är läst (eller läsningen
 * föll), `oppen` när rutan visas och `stangd` när den inte ska visas. Frågan om
 * autopiloten ritas bara vid `stangd`, så att de två aldrig är öppna samtidigt
 * och valet går före (granskningen av P2 2026-12-05, fynd 17). Den som inte får
 * välja läser aldrig översikten och väntar därför aldrig.
 */
export type Mejlrutelage = "okand" | "oppen" | "stangd";

export function mejlrutansLage(l: Valjarlage, o: Mejloversikt | null): Mejlrutelage {
  if (!(l.products.includes("leads") && farValjaMejlvag(l))) return "stangd";
  if (o == null) return "okand";
  return visaMejlrutan(l, o) ? "oppen" : "stangd";
}

/** Hur länge rutan väntar innan den läser översikten igen efter ett fel. */
export const MEJLRUTAN_OMFORSOK_MS = 30_000;

/** Samma mening som kravet på Godkänn bär för den som inte får välja (lib/crm/beredskap.ts). */
export const BARA_AGARE_TEXT: Localized = ADMIN_VALJER;

export const DEMO_TEXT: Localized = { sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." };

export type Mejlsparr = { status: 403; kropp: Record<string, unknown> } | null;

/**
 * Proxyns spärr för mejlinställningarna: läsningar går igenom för alla, men bara
 * ägare och admin (handlingen `mejl`, `member` räknas som admin) ändrar valet och
 * avsändarna, och aldrig i en demo. Läsrollen och
 * kundbesöket släpps vidare härifrån: kundproxyn svarar läsrollen 403 `lasroll`,
 * och backenden svarar kundbesöket 403 `kundbesok`, med sina egna texter.
 */
export function mejlsparr(metod: string, vem: { roll: string; impersonerar: boolean; demo?: boolean; testkund?: boolean }): Mejlsparr {
  const m = metod.toUpperCase();
  if (m === "GET" || m === "HEAD") return null;
  if (vem.impersonerar || vem.roll === "viewer") return null;
  // En demo väljer ingen riktig avsändare: gränssnittet visar valen låsta. En testkund väljer
  // (Antons fynd 2026-12-06): i testläget skickas ändå ingenting, och valet gäller när läget lyfts.
  if (vem.demo && !vem.testkund) {
    return {
      status: 403,
      kropp: {
        error: DEMO_TEXT.sv,
        kod: "demo",
        detail: { kod: "demo", code: "demo", message: DEMO_TEXT.en, message_en: DEMO_TEXT.en, meddelande: DEMO_TEXT.sv }
      }
    };
  }
  if (far(rollUr(vem.roll), "mejl")) return null;
  return {
    status: 403,
    kropp: {
      error: BARA_AGARE_TEXT.sv,
      kod: "bara_agare",
      detail: { kod: "bara_agare", code: "bara_agare", message: BARA_AGARE_TEXT.en, message_en: BARA_AGARE_TEXT.en, meddelande: BARA_AGARE_TEXT.sv }
    }
  };
}
