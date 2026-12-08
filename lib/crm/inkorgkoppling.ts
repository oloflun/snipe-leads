import type { Localized } from "@/lib/i18n";

/**
 * Inkorgen med inloggning hos Google eller Microsoft (Buddy 2026-12-08,
 * snajp-support/app/email_pipeline/inkorg_oauth.py). Kunden loggar in i stället
 * för att skapa ett app-lösenord, och utskicken går från inkorgens egen adress.
 *
 * - `POST /inbox/oauth/{leverantör}/start` svarar med adressen hos leverantören.
 * - Leverantören skickar tillbaka till `/api/inkorg/aterkomst/{leverantör}`
 *   (app/api/inkorg/aterkomst/[leverantor]/route.ts), som lämnar koden till
 *   backenden och går tillbaka till Inställningar › Mejl med utfallet i
 *   `?inkorg=`, så att det står kvar efter omladdningen.
 */

export const INKORG_LEVERANTORER = ["google", "microsoft"] as const;
export type Inkorgsleverantor = (typeof INKORG_LEVERANTORER)[number];

export const INKORG_LEVERANTOR_NAMN: Record<Inkorgsleverantor, string> = { google: "Google", microsoft: "Microsoft" };

export function arInkorgsleverantor(varde: unknown): varde is Inkorgsleverantor {
  return typeof varde === "string" && (INKORG_LEVERANTORER as readonly string[]).includes(varde);
}

/** Dit återanropet går efteråt: sidan Mejl, med utfallet i adressen. */
export function inkorgAterkomstMal(utfall: string): string {
  const rent = /^[a-z_]{1,40}$/.test(utfall) ? utfall : "ogiltigt_tillstand";
  return `/dashboard/installningar/mejl?inkorg=${rent}#mejl-satt`;
}

/** Utfallet efter återanropet (`?inkorg=`), som sidan säger det. */
export const INKORG_ATERKOMST_UTFALL: Record<string, { text: Localized; fel: boolean }> = {
  kopplad: {
    text: {
      sv: "Inkorgen är kopplad. Mejlen går nu från er egen adress, och svaren kommer till inkorgen.",
      en: "The mailbox is connected. Emails now go from your own address, and replies arrive in the mailbox."
    },
    fel: false
  },
  ej_tillganglig: {
    text: { sv: "Inloggningen går inte att använda här ännu. Koppla med app-lösenord så länge.", en: "Sign-in is not available here yet. Connect with an app password for now." },
    fel: true
  },
  ogiltigt_tillstand: {
    text: { sv: "Kopplingen gick inte att slutföra. Börja om.", en: "The connection could not be completed. Start again." },
    fel: true
  },
  fel_anvandare: {
    text: { sv: "Kopplingen startades av någon annan. Börja om från era egna inställningar.", en: "The connection was started by someone else. Start again from your own settings." },
    fel: true
  },
  tillstandet_har_gatt_ut: { text: { sv: "Det tog för lång tid. Börja om.", en: "It took too long. Start again." }, fel: true },
  nekad_av_leverantoren: {
    text: {
      sv: "Inloggningen godkändes inte. Försök igen och godkänn åtkomsten till mejlen.",
      en: "The sign-in was not approved. Try again and allow access to the mailbox."
    },
    fel: true
  },
  ingen_fornyelsenyckel: {
    text: { sv: "Leverantören lämnade ingen bestående åtkomst. Försök igen.", en: "The provider did not grant lasting access. Try again." },
    fel: true
  },
  ingen_adress: {
    text: {
      sv: "Kontots mejladress gick inte att läsa. Försök igen, eller koppla med app-lösenord.",
      en: "The account's email address could not be read. Try again, or connect with an app password."
    },
    fel: true
  },
  reserverad_doman: {
    text: {
      sv: "Adressen ligger på en domän som Snajp skickar från och kan inte kopplas som inkorg.",
      en: "The address is on a domain Snajp sends from and cannot be connected as a mailbox."
    },
    fel: true
  },
  imap_nekad: {
    text: {
      sv: "Inloggningen lyckades men mejlservern släppte inte in oss. Kontrollera att IMAP är påslaget för kontot, eller be er IT-ansvariga slå på det.",
      en: "The sign-in worked but the mail server did not let us in. Check that IMAP is enabled for the account, or ask your IT admin to enable it."
    },
    fel: true
  },
  kundbesok: {
    text: { sv: "Under ett kundbesök kopplas ingen inkorg: det hade varit din egen.", en: "No mailbox is connected during a customer visit: it would have been your own." },
    fel: true
  },
  nyckel_saknas: {
    text: { sv: "Inkorgen kan inte kopplas i den här miljön ännu. Hör av er till oss.", en: "The mailbox cannot be connected in this environment yet. Contact us." },
    fel: true
  }
};

export function inkorgAterkomstUtfall(varde: string | null): { text: Localized; fel: boolean } | null {
  if (!varde) return null;
  return INKORG_ATERKOMST_UTFALL[varde] ?? INKORG_ATERKOMST_UTFALL.ogiltigt_tillstand;
}
