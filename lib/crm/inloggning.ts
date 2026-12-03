/**
 * Inloggningen och återställningen i CRM:ets form (steg 5.17): reglerna och
 * beskeden, utan gränssnitt. Ren logik utan `@/`-importer, så att nodens
 * testkörare läser filen som den är (inloggning.test.ts).
 *
 * Reglerna är dagens (components/auth/LoginForm.tsx, ResetPasswordForm.tsx och
 * lib/actions/auth.ts) och upprepas bara för att ett fel ska kunna sägas vid
 * fältet innan anropet görs. Det som skyddar är servern.
 *
 * ## Beskeden
 *
 * Servern svarar på svenska (`error`) eller med en kod (`kod`). Koden skrivs här
 * på sidans språk, som i dagens formulär. Servertexter som är kända får sitt
 * engelska par här; en okänd text visas ordagrant i båda halvorna, som i dag.
 * Inget besked säger mer än dagens: ett fel avslöjar aldrig om adressen har ett
 * konto (SK-024, SK-025, SK-034).
 */

import { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS } from "../auth/sparrkod.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** Dagens krav (lib/actions/auth.ts: MIN_PASSWORD_LENGTH). */
export const MINSTA_LOSENORD = 8;

/** Samma formkontroll som dagens formulär: något, ett @, något med en punkt. */
export const EPOST = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS };

/** Svaret från dagens server actions (lib/actions/auth.ts: AuthActionResult). */
export type Svar = { success: boolean; error?: string; message?: string; kod?: string; url?: string };

export type Lage = "login" | "signup" | "reset" | "kod";
export type Falt = "namn" | "epost" | "losenord" | "kod";

const T = {
  felNamn: { sv: "Fyll i ditt namn.", en: "Enter your name." },
  felEpost: { sv: "Fyll i en e-postadress, till exempel du@bolag.se.", en: "Enter an email address, for example you@company.com." },
  felLosenordTomt: { sv: "Fyll i lösenordet.", en: "Enter your password." },
  felLosenordKort: { sv: "Lösenordet ska ha minst 8 tecken.", en: "The password must have at least 8 characters." },
  felKodTom: { sv: "Fyll i koden.", en: "Enter the code." },
  olika: { sv: "Lösenorden är inte lika.", en: "The passwords do not match." },
  forMangaForsok: { sv: "För många försök. Vänta några minuter och försök igen.", en: "Too many attempts. Wait a few minutes and try again." },
  tvaFel: {
    sv: "Koden stämmer inte, eller har redan använts. Försök med nästa kod ur appen.",
    en: "The code is not correct, or has already been used. Try the next code from the app."
  },
  inloggningFel: { sv: "Inloggningen misslyckades.", en: "Sign-in failed." },
  nagotFel: { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." },
  aterstallSkickad: {
    sv: "Om adressen har ett konto hos oss har vi skickat en återställningslänk. Titta i inkorgen, och i skräpposten.",
    en: "If the address has an account with us, we have sent a reset link. Check your inbox, and the spam folder."
  },
  bytFel: { sv: "Lösenordet gick inte att byta.", en: "The password could not be changed." }
} satisfies Record<string, Text>;

/** Beskeden ur adressfältet (SK-135). */
export const ADRESSFEL = {
  lank: {
    sv: "Länken gick inte att använda. Den kan ha gått ut eller redan vara förbrukad. Begär en ny nedan.",
    en: "The link could not be used. It may have expired or already been used. Request a new one below."
  },
  sparr: T.forMangaForsok
} satisfies Record<string, Text>;

/**
 * Fälten som saknas eller inte håller, i fältens ordning (det första får fokus).
 * Vid inloggning prövas inte lösenordets längd: ett äldre, kortare lösenord ska
 * gå att använda, som i dag.
 */
export function inloggningsfel(v: { lage: Lage; namn: string; epost: string; losenord: string; kod?: string }): Partial<Record<Falt, Text>> {
  const fel: Partial<Record<Falt, Text>> = {};
  if (v.lage === "kod") {
    if (!(v.kod ?? "").trim()) fel.kod = T.felKodTom;
    return fel;
  }
  if (v.lage === "signup" && !v.namn.trim()) fel.namn = T.felNamn;
  if (!EPOST.test(v.epost.trim())) fel.epost = T.felEpost;
  if (v.lage !== "reset") {
    if (!v.losenord) fel.losenord = T.felLosenordTomt;
    else if (v.lage === "signup" && v.losenord.length < MINSTA_LOSENORD) fel.losenord = T.felLosenordKort;
  }
  return fel;
}

/**
 * Nytt lösenord med upprepning (SK-137). Upprepningen finns för att länken
 * förbrukas vid sparningen: ett felstavat lösenord låser annars ute.
 */
export function nyttLosenordsfel(nytt: string, upprepat: string): Partial<Record<"nytt" | "upprepat", Text>> {
  if (!nytt) return { nytt: T.felLosenordTomt };
  if (nytt.length < MINSTA_LOSENORD) return { nytt: T.felLosenordKort };
  if (nytt !== upprepat) return { upprepat: T.olika };
  return {};
}

/**
 * Kända servertexter (lib/actions/auth.ts och lib/actions/onboarding.ts) med sitt
 * engelska par. Nyckeln är början av den svenska texten, så att en text med en
 * variabel i slutet (miljövariabelns namn) också känns igen. Tankstrecken i två
 * av dagens servertexter skrivs som komma här: innehållet är detsamma.
 */
const KANDA: { borjan: string; text: (hel: string) => Text }[] = [
  {
    borjan: "Fel e-postadress eller lösenord. Har du glömt det?",
    text: () => ({
      sv: "Fel e-postadress eller lösenord. Har du glömt det? Välj Glömt lösenordet.",
      en: "Wrong email address or password. Forgotten it? Choose Forgot your password."
    })
  },
  { borjan: "Fel e-postadress eller lösenord.", text: () => ({ sv: "Fel e-postadress eller lösenord.", en: "Wrong email address or password." }) },
  {
    borjan: "Adressen är inte verifierad än.",
    text: () => ({
      sv: "Adressen är inte verifierad än. Klicka på länken i mejlet vi skickade, och titta i skräpposten om det inte kommit fram.",
      en: "The address is not verified yet. Click the link in the email we sent, and check the spam folder if it has not arrived."
    })
  },
  {
    // SK-185: dagens text nämner "magic link", som inte finns i appen. Samma besked, med den väg som finns.
    borjan: "Det finns redan ett konto med den adressen.",
    text: () => ({
      sv: "Det finns redan ett konto med den adressen. Logga in, eller välj Glömt lösenordet om du inte minns det.",
      en: "There is already an account with that address. Sign in, or choose Forgot your password if you do not remember it."
    })
  },
  { borjan: "Lösenordet är för kort.", text: () => ({ sv: "Lösenordet är för kort.", en: "The password is too short." }) },
  {
    borjan: "Det gick inte just nu.",
    text: () => ({
      sv: "Det gick inte just nu. Försök igen om en stund, och hör av dig om det upprepas.",
      en: "It did not work right now. Try again in a while, and get in touch if it happens again."
    })
  },
  {
    borjan: "Inloggningen är inte konfigurerad i den här miljön",
    text: (hel) => {
      const variabel = /\(([A-Z_]+) saknas\)/.exec(hel)?.[1];
      return variabel
        ? {
            sv: `Inloggningen är inte konfigurerad i den här miljön (${variabel} saknas). Kontakta support.`,
            en: `Sign-in is not configured in this environment (${variabel} is missing). Contact support.`
          }
        : { sv: "Inloggningen är inte konfigurerad i den här miljön. Kontakta support.", en: "Sign-in is not configured in this environment. Contact support." };
    }
  },
  {
    borjan: "Återställning via mail är inte konfigurerad",
    text: () => ({
      sv: "Återställning via mejl är inte konfigurerad i den här miljön. Kontakta support så återställs lösenordet manuellt.",
      en: "Reset by email is not configured in this environment. Contact support and the password will be reset manually."
    })
  },
  {
    borjan: "Mailet kunde inte skickas just nu.",
    text: () => ({
      sv: "Mejlet kunde inte skickas just nu. Vänta en stund och försök igen, eller kontakta support.",
      en: "The email could not be sent right now. Wait a while and try again, or contact support."
    })
  },
  {
    borjan: "Återställningslänken är inte längre giltig.",
    text: () => ({
      sv: "Återställningslänken är inte längre giltig. Begär en ny på inloggningssidan.",
      en: "The reset link is no longer valid. Request a new one on the sign-in page."
    })
  },
  { borjan: "Lösenordet är bytt. Du är inloggad.", text: () => ({ sv: "Lösenordet är bytt. Du är inloggad.", en: "Your password has been changed. You are signed in." }) },
  {
    borjan: "Lösenordet är bytt. Logga in med det nya lösenordet.",
    text: () => ({ sv: "Lösenordet är bytt. Logga in med det nya lösenordet.", en: "Your password has been changed. Sign in with the new password." })
  },
  {
    borjan: "Google-inloggning är inte konfigurerad",
    text: () => ({ sv: "Google-inloggning är inte konfigurerad än. Kontakta support.", en: "Google sign-in is not configured yet. Contact support." })
  },
  {
    borjan: "Microsoft-inloggning är inte konfigurerad",
    text: () => ({ sv: "Microsoft-inloggning är inte konfigurerad än. Kontakta support.", en: "Microsoft sign-in is not configured yet. Contact support." })
  },
  {
    borjan: "Adressen finns redan med ett annat inloggningssätt.",
    text: () => ({
      sv: "Adressen finns redan med ett annat inloggningssätt. Logga in på det sätt du använde första gången.",
      en: "The address already exists with another sign-in method. Sign in the way you did the first time."
    })
  }
];

/** En servertext på båda språken: känd text med sitt par, annars ordagrant i båda halvorna. */
export function serverbesked(varde: string): Text {
  const ren = varde.trim();
  const kand = KANDA.find((k) => ren.startsWith(k.borjan));
  return kand ? kand.text(ren) : { sv: varde, en: varde };
}

function medKod(svar: Svar): Text | null {
  if (svar.kod === SPARRKOD) return T.forMangaForsok;
  if (svar.kod === TVAFAKTOR_FEL) return T.tvaFel;
  return null;
}

/** Beskedet efter ett misslyckat inloggnings- eller registreringsförsök. */
export function svarsbesked(svar: Svar, reserv: Text = T.inloggningFel): Text {
  return medKod(svar) ?? (svar.error ? serverbesked(svar.error) : reserv);
}

/** Beskedet efter en begäran om återställningslänk (SK-034, SK-136). Lyckat: samma besked med och utan konto. */
export function aterstallningsbesked(svar: Svar): Text {
  if (svar.success) return svar.message ? serverbesked(svar.message) : T.aterstallSkickad;
  return svarsbesked(svar, T.nagotFel);
}

/**
 * Beskedet när en åtgärd kastar i stället för att svara (nätet föll, servern
 * svarade med en felsida). Visas vid formuläret med det ifyllda kvar; Nexts
 * omdirigering och notFound kastas vidare och visas aldrig så (unstable_rethrow).
 */
export const ATGARDSFEL: Text = {
  sv: "Det gick inte just nu. Försök igen om en stund.",
  en: "It did not work right now. Try again in a while."
};

/**
 * Efter ett lyckat lösenordsbyte (SK-035, SK-137): beskedet, och vart knappen
 * leder. Har servern loggat in användaren går knappen till arbetsytan; säger den
 * att man ska logga in med det nya lösenordet går knappen till inloggningen.
 * Beskedet står kvar tills användaren själv går vidare.
 */
export function efterBytet(svar: Svar): { besked: Text; mal: "arbetsyta" | "inloggning" } {
  const besked = svar.message ? serverbesked(svar.message) : { sv: "Lösenordet är bytt.", en: "Your password has been changed." };
  const loggaIn = (svar.message ?? "").trim().startsWith("Lösenordet är bytt. Logga in med det nya lösenordet.");
  return { besked, mal: loggaIn ? "inloggning" : "arbetsyta" };
}

/** Felet efter ett misslyckat lösenordsbyte (SK-035, SK-137). */
export function losenordsbytesfel(svar: Svar): Text {
  return svar.error ? serverbesked(svar.error) : T.bytFel;
}

/** `?error=auth_callback_failed` och `?code=for_manga_forsok` (SK-135). */
export function adressbesked(fraga: { error?: string | null; code?: string | null }): Text | null {
  if (fraga.error === "auth_callback_failed") return ADRESSFEL.lank;
  if (fraga.code === SPARRKOD) return ADRESSFEL.sparr;
  return null;
}
