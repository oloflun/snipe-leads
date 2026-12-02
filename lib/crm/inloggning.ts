/**
 * Inloggningen och återställningen i CRM:ets form (steg 5.17, SK-023 till SK-036,
 * SK-130 till SK-137). Ren logik utan `@/`-importer, så att nodens testkörare läser
 * filen som den är (inloggning.test.ts).
 *
 * Facit för beteendet är dagens `components/auth/LoginForm.tsx` och
 * `ResetPasswordForm.tsx`. Inget här ersätter serverns kontroller: spärren,
 * tvåstegskoden och lösenordets längd prövas om i `lib/actions/auth.ts`. Det här
 * finns för att ett fel ska sägas vid fältet, på sidans språk, innan anropet görs.
 */
import { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS } from "../auth/sparrkod.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** Formulärets tre lägen (SK-131). Kodsteget är ett tillstånd i läget Logga in. */
export type Inloggningslage = "login" | "signup" | "reset";

export type Inloggningsfalt = "namn" | "epost" | "losenord" | "kod";

export type Faltfel<F extends string> = Partial<Record<F, Text>>;

/**
 * Svaret från serverns åtgärder (`AuthActionResult` i lib/actions/auth.ts), i den
 * form komponenterna läser det. `kod` är maskinläsbar och skrivs på sidans språk;
 * `error` och `message` är serverns egna svenska besked och visas ordagrant.
 */
export type Kontosvar = {
  success: boolean;
  error?: string;
  message?: string;
  kod?: string;
  url?: string;
};

export const MINSTA_LOSENORD = 8;

const EPOST = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Formkontrollen för en adress, samma som dagens formulär (`x@y.z`). */
export function arEpost(varde: string): boolean {
  return EPOST.test(varde.trim());
}

export const KONTOTEXT = {
  lankFel: {
    sv: "Länken gick inte att använda. Den kan ha gått ut eller redan vara förbrukad. Begär en ny nedan.",
    en: "The link could not be used. It may have expired or already been used. Request a new one below."
  },
  // Samma besked oavsett om adressen har ett konto: formuläret får inte fungera
  // som en kontolista (SK-034, SK-136).
  aterstallSkickad: {
    sv: "Om adressen har ett konto hos oss har vi skickat en återställningslänk. Titta i inkorgen, och i skräpposten.",
    en: "If the address has an account with us, we have sent a reset link. Check your inbox, and the spam folder."
  },
  nagotFel: { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." },
  forMangaForsok: {
    sv: "För många försök. Vänta några minuter och försök igen.",
    en: "Too many attempts. Wait a few minutes and try again."
  },
  inloggningFel: { sv: "Inloggningen misslyckades.", en: "Sign-in failed." },
  oauthFel: { sv: "Inloggningen kunde inte startas.", en: "Sign-in could not be started." },
  tvaFel: {
    sv: "Koden stämmer inte, eller har redan använts. Försök med nästa kod ur appen.",
    en: "The code is not correct, or has already been used. Try the next code from the app."
  },
  felNamn: { sv: "Fyll i ditt namn.", en: "Enter your name." },
  felEpost: {
    sv: "Fyll i en e-postadress, till exempel du@bolag.se.",
    en: "Enter an email address, for example you@company.com."
  },
  felLosenordTomt: { sv: "Fyll i lösenordet.", en: "Enter your password." },
  felLosenordKort: {
    sv: "Lösenordet ska ha minst 8 tecken.",
    en: "The password must have at least 8 characters."
  },
  felKodTom: { sv: "Fyll i koden.", en: "Enter the code." },
  felOlika: { sv: "Lösenorden är inte lika.", en: "The passwords do not match." },
  bytFel: { sv: "Lösenordet gick inte att byta.", en: "The password could not be changed." },
  bytt: { sv: "Lösenordet är bytt.", en: "Your password has been changed." }
} satisfies Record<string, Text>;

/** Serverns egna besked kommer på ett språk: samma text i båda halvorna. */
export function ordagrant(varde: string | undefined, reserv: Text): Text {
  return varde ? { sv: varde, en: varde } : reserv;
}

/** Ett serverbesked med en känd kod skrivs på sidans språk, annars ordagrant. */
export function svarsfel(svar: Pick<Kontosvar, "error" | "kod">, reserv: Text): Text {
  if (svar.kod === SPARRKOD) return KONTOTEXT.forMangaForsok;
  if (svar.kod === TVAFAKTOR_FEL) return KONTOTEXT.tvaFel;
  return ordagrant(svar.error, reserv);
}

/** Svarade servern att lösenordet stämde men att tvåstegskoden behövs (SK-134)? */
export function kraverKod(svar: Pick<Kontosvar, "kod">): boolean {
  return svar.kod === TVAFAKTOR_KRAVS;
}

/** `?mode=signup` öppnar Skapa konto; allt annat Logga in (SK-131). */
export function lageUrAdress(mode: string | null | undefined): Inloggningslage {
  return mode === "signup" ? "signup" : "login";
}

/**
 * Beskedet adressfältet bär (SK-135): en verifieringslänk som inte gick att växla
 * in, eller en direkt POST mot Auth.js som spärrats.
 */
export function adressbesked(error: string | null | undefined, code: string | null | undefined): Text | null {
  if (error === "auth_callback_failed") return KONTOTEXT.lankFel;
  if (code === SPARRKOD) return KONTOTEXT.forMangaForsok;
  return null;
}

/**
 * Alla fel i formuläret på en gång, i fältens ordning: det första får fokus
 * (SK-132). Lösenordet prövas inte i återställningsläget, och längden bara när
 * ett konto skapas.
 */
export function valideraInloggning(
  lage: Inloggningslage,
  varden: { namn: string; epost: string; losenord: string }
): Faltfel<Inloggningsfalt> {
  const fel: Faltfel<Inloggningsfalt> = {};
  if (lage === "signup" && !varden.namn.trim()) fel.namn = KONTOTEXT.felNamn;
  if (!arEpost(varden.epost)) fel.epost = KONTOTEXT.felEpost;
  if (lage !== "reset") {
    if (!varden.losenord) fel.losenord = KONTOTEXT.felLosenordTomt;
    else if (lage === "signup" && varden.losenord.length < MINSTA_LOSENORD) fel.losenord = KONTOTEXT.felLosenordKort;
  }
  return fel;
}

/** Kodsteget: ett tomt fält är det enda klienten säger något om. */
export function valideraKod(kod: string): Faltfel<Inloggningsfalt> {
  return kod.trim() ? {} : { kod: KONTOTEXT.felKodTom };
}

export type Losenordsfalt = "losenord" | "upprepa";

/**
 * Det nya lösenordet (SK-137). Dagens formulär lät webbläsaren säga till om
 * längden (`minLength`); här sägs det vid fältet på sidans språk, med serverns
 * gräns. Bekräftelsen finns för att länken förbrukas vid sparningen.
 */
export function valideraNyttLosenord(losenord: string, upprepa: string): Faltfel<Losenordsfalt> {
  if (losenord.length < MINSTA_LOSENORD) return { losenord: KONTOTEXT.felLosenordKort };
  if (losenord !== upprepa) return { upprepa: KONTOTEXT.felOlika };
  return {};
}

/** Första fältet med fel, i den ordning fälten står. */
export function forstaFel<F extends string>(fel: Faltfel<F>, ordning: readonly F[]): F | null {
  return ordning.find((f) => fel[f]) ?? null;
}
