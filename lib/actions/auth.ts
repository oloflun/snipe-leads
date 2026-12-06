"use server";

import { AuthError, CredentialsSignin } from "next-auth";

import { randomBytes, randomUUID } from "node:crypto";

import { cookies, headers } from "next/headers";

import { auth, ensureWorkspace, signIn, signOut as authSignOut } from "@/lib/auth";
import { arSparrad, registreraForsok } from "@/lib/auth/inloggningsforsok";
import { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS } from "@/lib/auth/sparrkod";
import { sql, sqlAsUser } from "@/lib/db";
import { hashPassword } from "@/lib/password";
import { INBJUDNINGSKAKA, arInbjudningstoken, inbjudningshash } from "@/lib/inbjudan";
import { sakerNasta } from "@/lib/auth/nasta";
import { VY_COOKIE } from "@/lib/vy";

export type AuthActionResult = {
  success: boolean;
  error?: string;
  message?: string;
  /**
   * Maskinläsbar orsak, för besked som formuläret visar på sidans språk.
   * `for_manga_forsok`: spärren mot upprepade försök (lib/auth/inloggningsregler.ts).
   * `tvafaktor_kravs` / `tvafaktor_fel`: andra steget (lib/auth/tvafaktor.ts).
   */
  kod?: typeof SPARRKOD | typeof TVAFAKTOR_KRAVS | typeof TVAFAKTOR_FEL;
  /**
   * Vart klienten ska efter en lyckad inloggning, eller providerns adress för
   * OAuth. Klienten öppnar den med window.location (INV-SEC-014): ingen
   * server-redirect, som hade varit en mjuk navigering med förra kontots state.
   */
  url?: string;
};

const KANDA_KODER = new Set<string>([SPARRKOD, TVAFAKTOR_KRAVS, TVAFAKTOR_FEL]);

// De svenska felmeddelandena är skrivna FÖR ANVÄNDAREN och överlever bytet av
// auth-leverantör med flit. Supabase svarade på engelska med utvecklartexter;
// Auth.js svarar med feltyper. Nycklarna nedan är därför både de gamla
// Supabase-strängarna (så inget tappas om något fortfarande kastar dem) och
// Auth.js egna typnamn. Okända fel loggas på servern och användaren får en
// mening den kan göra något med (authErrorMessage).
const errorMessages: Record<string, string> = {
  // Meddelandet säger medvetet INTE om det var adressen eller lösenordet som
  // var fel. Att skilja dem åt hade gjort inloggningen till ett verktyg för
  // att ta reda på vilka adresser som har konton hos oss.
  //
  // Men "fel e-postadress eller lösenord" ensamt är en återvändsgränd för den
  // som glömt sitt lösenord — och det är det vanligaste skälet till att man
  // ser meddelandet. Uppmätt i produktionens auth-loggar 2026-08-17: fyra
  // misslyckade inloggningar i rad mot ett konto som fanns, med ett lösenord
  // satt två månader tidigare. Vägen ut fanns på sidan hela tiden, i en flik
  // användaren inte tittade i.
  "credentialssignin": "Fel e-postadress eller lösenord.",
  "invalid login credentials":
    "Fel e-postadress eller lösenord. Har du glömt det? Välj ”Glömt lösenordet?” ovan.",
  "email not confirmed":
    "Adressen är inte verifierad än. Klicka på länken i mailet vi skickade — kolla skräpposten om det inte kommit fram.",
  "user already registered":
    "Det finns redan ett konto med den adressen. Logga in, eller använd magic link om du glömt lösenordet.",
  "password should be at least 6 characters": "Lösenordet är för kort.",
  "unable to validate email address: invalid format": "Kontrollera e-postadressen — formatet ser fel ut.",
  "email rate limit exceeded":
    "För många mail har skickats till den adressen den senaste timmen. Vänta en stund och försök igen.",
  "over_email_send_rate_limit":
    "För många mail har skickats till den adressen den senaste timmen. Vänta en stund och försök igen.",
  "signups not allowed for this instance":
    "Registrering är avstängd för den här sajten. Be om en inbjudan istället.",
  "oauthaccountnotlinked":
    "Adressen finns redan med ett annat inloggningssätt. Logga in på det sätt du använde första gången."
};

const OKANT_AUTHFEL = "Det gick inte just nu. Försök igen om en stund, och hör av dig om det upprepas.";

/**
 * Ett fel som användaren kan läsa. Okända fel gick förut fram i original:
 * Auth.js typnamn ("CallbackRouteError") och Postgres engelska feltext
 * ("duplicate key value violates unique constraint ...") stod då i rött under
 * formuläret. De hör hemma i loggen.
 */
function authErrorMessage(message: string): string {
  const kand = errorMessages[message.trim().toLowerCase()];
  if (kand) return kand;
  console.error("auth: okänt fel visades som allmänt besked:", message);
  return OKANT_AUTHFEL;
}

// Minimilängden står här nu, inte i Supabase. Åtta i stället för sex: när talet
// ändå flyttar in i kodbasen finns ingen anledning att ärva den svagare gränsen.
const MIN_PASSWORD_LENGTH = 8;

export async function signInWithPassword(
  email: string,
  password: string,
  nextPath = "/dashboard",
  /** Andra steget: en TOTP-kod eller en återställningskod. Bara när kontot kräver det. */
  totp?: string
): Promise<AuthActionResult> {
  // Utan databas finns ingen att logga in. Det här är en tydlig konfig-felsträng
  // i stället för en generisk 500 "This page couldn't load" som inte säger något
  // om orsaken — den slog till i varje deploy där DATABASE_URL saknades.
  const { hasDatabase } = await import("@/lib/db");
  if (!hasDatabase()) {
    return {
      success: false,
      error: "Inloggningen är inte konfigurerad i den här miljön (DATABASE_URL saknas). Kontakta support."
    };
  }

  try {
    await signIn("credentials", { email, password, totp: totp ?? "", redirect: false });
  } catch (error) {
    // Spärren och andra steget (lib/auth.ts:authorize). Beskedet skrivs i
    // formuläret på sidans språk; servern skickar bara koden.
    if (error instanceof CredentialsSignin && KANDA_KODER.has(error.code)) {
      return { success: false, kod: error.code as AuthActionResult["kod"] };
    }
    if (error instanceof AuthError) {
      return { success: false, error: authErrorMessage(error.type) };
    }
    // Saknad AUTH_SECRET kastar inte AuthError. Samma princip som ovan: en
    // tydlig sträng i stället för en generisk 500.
    if (!process.env.AUTH_SECRET) {
      return {
        success: false,
        error: "Inloggningen är inte konfigurerad i den här miljön (AUTH_SECRET saknas). Kontakta support."
      };
    }
    throw error;
  }

  // Identiteten hämtas ur auth.users på adressen, INTE ur auth().
  //
  // `auth()` läser sessionscookien från den INKOMMANDE requesten. Cookien som
  // signIn() precis satte finns i SVARET och syns därför inte här — `auth()`
  // returnerade null, varje gång. Följden var att self-healing-anropet nedan
  // aldrig kördes: raderna såg ut att skydda mot loopen mellan /dashboard och
  // /onboarding, och gjorde det inte. (Grinden höll ändå, eftersom jwt-
  // callbacken i lib/auth.ts anropar samma funktion med rätt id.)
  //
  // Uppmätt genom att logga värdet i drift, inte antaget.
  const userId = await anvandarId(email);
  if (userId) {
    await ensureWorkspace(userId);
  }

  // Förra kontots vy (Demo, ett kundbesök) följer aldrig med in i nästa
  // inloggning i samma webbläsare.
  (await cookies()).delete(VY_COOKIE);

  return { success: true, url: await startsidaFor(userId, sakerNasta(nextPath)) };
}

async function anvandarId(email: string): Promise<string | null> {
  try {
    const rows = await sql<{ id: string }>(
      "select id from auth.users where lower(email) = lower($1)",
      [email]
    );
    return rows[0]?.id ?? null;
  } catch (error) {
    console.error("anvandarId:", (error as Error).message);
    return null;
  }
}

/**
 * Vart en lyckad inloggning ska landa.
 *
 * En plattformsadmin hör hemma på /admin. Dirigeringen fanns redan, men i
 * `app/dashboard/layout.tsx` — alltså ETT steg för sent: inloggningen skickade
 * först till arbetsytan, som renderade och därefter redirectade. Det gav ett
 * synligt mellansteg i adressfältet och en extra rendering av en vy admin inte
 * skulle se. Layout-redirecten är kvar som skyddsnät för direktnavigering till
 * /dashboard; den här tar bort studsen vid inloggning.
 *
 * Ett UTTRYCKLIGT `?next=` respekteras alltid. Den som klickat på en länk till
 * en skyddad sida ska tillbaka dit efter inloggningen, även som admin — annars
 * blir varje delad länk till arbetsytan värdelös för just den personen.
 *
 * Undantaget är ett `next` under /admin för den som inte är admin
 * (kunddemon 2026-11-24): bakåt efter en utloggning gav
 * /login?next=/admin/arbetsyta, och en kund som loggade in där landade på
 * adminytan. Kunden går till /dashboard, och en admin som stoppas av
 * tvåfaktorn till inrullningen.
 */
async function startsidaFor(userId: string | null, nextPath: string): Promise<string> {
  const tillAdmin = /^\/admin(?:[/?#]|$)/.test(nextPath);
  if (!userId || (nextPath !== "/dashboard" && !tillAdmin)) {
    return nextPath;
  }
  const { isPlatformAdmin, saknarKravdTvafaktor } = await import("@/lib/auth/admin");
  if (!(await isPlatformAdmin(userId))) {
    // `/dashboard` leder till översikten i det nya gränssnittet (steg 7), och till
    // dagens arbetsyta med nödbromsen dragen (lib/crm/omdirigering.ts).
    return "/dashboard";
  }
  // Med tvånget påslaget (TVAFAKTOR_KRAVS_FOR_PLATTFORMSADMIN) har en admin
  // utan tvåfaktor ingen adminrätt förrän inrullningen är gjord.
  if (await saknarKravdTvafaktor(userId)) {
    return "/settings/tvafaktor";
  }
  // Adminens startsida är Admin-översikten på /admin (steg 7: det nya gränssnittet,
  // med nödbromsen dagens adminyta). Ett uttryckligt `next` under /admin står kvar.
  return tillAdmin ? nextPath : "/admin";
}

export async function signUpWithPassword(
  email: string,
  password: string,
  fullName: string
): Promise<AuthActionResult> {
  if (password.length < MIN_PASSWORD_LENGTH) {
    return { success: false, error: "Lösenordet är för kort." };
  }

  // Direkt SQL (scrypt).
  const existing = await sql<{ id: string }>(
    "select id from auth.users where lower(email) = lower($1)",
    [email]
  );
  if (existing.length > 0) {
    return { success: false, error: authErrorMessage("user already registered") };
  }

  // Insert i auth.users fyrar triggern on_auth_user_created, som skapar
  // workspace + profil och löser in en eventuell inbjudan (006_auth_selfheal).
  // Hela inbjudningsmodellen håller alltså oförändrad genom leverantörsbytet.
  //
  // email_confirmed_at sätts direkt: det finns ingen utgående mailväg i den här
  // kodlinjen, så ett overifierat konto hade varit permanent utelåst. Att låtsas
  // om en verifiering som ingen kan slutföra är värre än att inte ha någon.
  //
  // Därför löser adressen ensam aldrig in en inbjudan (granskningen S3): bara
  // hashen av token ur mejlets länk, som länken lade i en kaka, gör det.
  const inbjudan = await inbjudanUrKakan();
  try {
    await sql(
      `insert into auth.users (email, encrypted_password, raw_user_meta_data, email_confirmed_at)
       values ($1, $2, jsonb_strip_nulls(jsonb_build_object('full_name', $3::text, 'inbjudan', $4::text)), now())`,
      [email, await hashPassword(password), fullName, inbjudan]
    );
  } catch (error) {
    // Två samtidiga registreringar på samma adress: den andra faller på det
    // unika indexet (23505), och det är samma besked som kontrollen ovan ger.
    if ((error as { code?: string }).code === "23505") {
      return { success: false, error: authErrorMessage("user already registered") };
    }
    return { success: false, error: authErrorMessage((error as Error).message) };
  }

  return signInWithPassword(email, password, "/onboarding");
}

/**
 * Hashen av inbjudans token ur kakan som länken lade (app/inbjudan/[token]),
 * eller null. Kakan töms: en token används en gång.
 */
async function inbjudanUrKakan(): Promise<string | null> {
  try {
    const burk = await cookies();
    const token = burk.get(INBJUDNINGSKAKA)?.value;
    if (!token) return null;
    burk.delete(INBJUDNINGSKAKA);
    return arInbjudningstoken(token) ? inbjudningshash(token) : null;
  } catch {
    return null;
  }
}

/**
 * Starta en demo — en isolerad workspace UTAN förladdad data, där besökaren
 * får testa mot sitt eget bolag med begränsat antal körningar.
 *
 * En demo behöver ingen riktig mail eller ett lösenord användaren känner till:
 * identiteten skapas med slumpade värden, triggern on_auth_user_created skapar
 * workspacen, och vi märker den `is_demo` så löptaket och uppgraderingsvägen
 * kan skilja den från ett fullt konto. Användaren skickas till /onboarding för
 * att lägga in sina egna uppgifter.
 */
export async function startDemo(): Promise<AuthActionResult> {
  const email = `demo-${randomUUID()}@snajp.se`;
  const password = randomBytes(24).toString("base64url");

  try {
    const rows = await sql<{ id: string }>(
      `insert into auth.users (email, encrypted_password, raw_user_meta_data, email_confirmed_at)
       values ($1, $2, jsonb_build_object('full_name', 'Demo'), now()) returning id`,
      [email, await hashPassword(password)]
    );
    // Triggern skapade workspacen med is_demo=false; markera den här.
    //
    // Med användarens identitet och genom funktionen (migration 127), inte
    // med en UPDATE via `sql()`: workspaces saknar update-policy med flit, och
    // utan identitet träffade satsen noll rader utan att kasta. Varje demo
    // fick då fullt löptak. Funktionen svarar false om inget markerades, och
    // då startar ingen demo: en omärkt demo är ett fullt konto.
    const demoId = rows[0].id;
    const markerad = await sqlAsUser<{ ok: boolean }>(demoId, "select public.markera_demoarbetsyta() as ok");
    if (!markerad[0]?.ok) {
      console.error("startDemo: arbetsytan gick inte att märka is_demo");
      return { success: false, error: "Demo kunde inte startas. Försök igen." };
    }
  } catch (error) {
    console.error("startDemo:", (error as Error).message);
    return { success: false, error: "Demo kunde inte startas. Försök igen." };
  }

  return signInWithPassword(email, password, "/onboarding");
}

/**
 * Demo-åtkomst: besökaren lämnar sin mejl, vi skickar en åtkomstlänk.
 *
 * Ingen auto-inloggning och ingen magic link som ger full åtkomst — bara en
 * ruta där de fyller i sin mejl. Sändvägen (email_pipeline/sender.py) är inte
 * kopplad, så det svarar ärligt i stället för att låtsas skicka en länk.
 */
export async function requestDemoAccess(
  email: string,
  // Behålls i signaturen: anropsstället skickar den, och att ta bort parametern
  // hade dolt att vägen ska tillbaka så snart en sändväg finns.
  _nextPath = "/dashboard/leads"
): Promise<AuthActionResult> {
  return {
    success: false,
    error: "Åtkomstlänken kan inte skickas än — den utgående mailvägen är inte kopplad. Mejla kontakt@snajp.se så ordnar vi en demo direkt."
  };
}

/**
 * Glömt lösenord, steg 1: skapa en engångstoken och mejla länken.
 *
 * Svaret är ALLTID detsamma för en adress med och utan konto — annars är
 * formuläret en kontolista för vem som helst att fråga (samma princip som
 * felmeddelandet vid inloggning). Mail går bara till adresser som redan HAR
 * ett konto: utan rad i auth.users skapas ingen token och inget mail, och
 * länken kan aldrig bli en väg att registrera sig.
 *
 * Saknar miljön en mailväg svarar formuläret ärligt med ett konfigurationsfel
 * i stället för att låtsas skicka — det beskedet avslöjar inget om adressen,
 * eftersom det ges innan någon användaruppslagning gjorts.
 */
export async function requestPasswordReset(email: string): Promise<AuthActionResult> {
  const { harMailvag, skickaTransaktionsmail, appBasUrl } = await import("@/lib/mail");
  if (!harMailvag()) {
    return {
      success: false,
      error:
        "Återställning via mail är inte konfigurerad i den här miljön. Kontakta support så återställs lösenordet manuellt."
    };
  }

  // Spärren mot upprepade begäranden (lib/auth/inloggningsregler.ts): varje
  // begäran räknas, före uppslaget, och likadant för en adress utan konto. Ett
  // spärrat besked avslöjar alltså inte om adressen finns, och ingen token och
  // inget mejl skapas.
  const inkommande = await headers();
  if (
    (await arSparrad("aterstallning", email, inkommande)) ||
    (await registreraForsok("aterstallning", email, inkommande))
  ) {
    return { success: false, kod: SPARRKOD };
  }

  const userId = await anvandarId(email);
  if (!userId) {
    // Neutralt "skickat" — se blockkommentaren. Inget mail och ingen token.
    return { success: true };
  }

  const { nyResetToken, RESET_TOKEN_GILTIG_MINUTER } = await import("@/lib/reset-token");
  const { token, hash } = nyResetToken();

  // En aktiv länk per konto: en ny begäran ogiltigförklarar den gamla. Det
  // håller tabellen ren och gör "jag tryckte tre gånger" förutsägbart — den
  // senaste länken gäller, punkt.
  await sql("delete from public.password_reset_tokens where user_id = $1", [userId]);
  await sql(
    `insert into public.password_reset_tokens (user_id, token_hash, expires_at)
     values ($1, $2, now() + make_interval(mins => $3))`,
    [userId, hash, RESET_TOKEN_GILTIG_MINUTER]
  );

  const lank = `${appBasUrl()}/auth/reset?token=${token}`;
  try {
    await skickaTransaktionsmail({
      till: email,
      amne: "Återställ ditt lösenord hos Snajp / Reset your Snajp password",
      brodtext: [
        "Hej!",
        "",
        "Du (eller någon annan) har begärt en lösenordsåterställning för det här kontot hos Snajp.",
        `Klicka på länken för att välja ett nytt lösenord — den gäller i ${RESET_TOKEN_GILTIG_MINUTER} minuter och kan bara användas en gång:`,
        "",
        lank,
        "",
        "Har du inte begärt någon återställning kan du ignorera det här mailet — lösenordet är oförändrat.",
        "",
        "— — —",
        "",
        "Hi!",
        "",
        "A password reset was requested for this Snajp account.",
        `Click the link to choose a new password — it is valid for ${RESET_TOKEN_GILTIG_MINUTER} minutes and can only be used once:`,
        "",
        lank,
        "",
        "If you did not request a reset you can ignore this email — your password is unchanged.",
        "",
        "Snajp — snajp.se"
      ].join("\n")
    });
  } catch (fel) {
    // Sändfelet (Resend-status, kvot, domän) hör hemma i loggen, inte hos
    // användaren — men beskedet måste vara ärligt: inget mail gick iväg.
    console.error("requestPasswordReset:", (fel as Error).message);
    await sql("delete from public.password_reset_tokens where token_hash = $1", [hash]);
    return {
      success: false,
      error: "Mailet kunde inte skickas just nu. Vänta en stund och försök igen, eller kontakta support."
    };
  }

  return { success: true };
}

/**
 * Glömt lösenord, steg 2: sätt det nya.
 *
 * Två giltiga vägar in, aldrig noll:
 *  - En TOKEN från återställningsmailet. Den förbrukas atomiskt — used_at
 *    sätts i samma UPDATE som validerar den — så en länk ger exakt ett byte
 *    även om två flikar postar samtidigt. Token kan bara peka på en rad som
 *    redan finns i auth.users: flödet kan byta ett lösenord, aldrig skapa
 *    ett konto.
 *  - En inloggad session (lösenordsbyte inifrån appen).
 *
 * Utan någon av dem vägrar den, och det är rätt — annars hade en oinloggad
 * kunnat posta hit och byta lösenord på vem som helst.
 */
export async function updatePassword(password: string, token?: string): Promise<AuthActionResult> {
  if (password.length < MIN_PASSWORD_LENGTH) {
    return { success: false, error: "Lösenordet är för kort." };
  }

  const ogiltig: AuthActionResult = {
    success: false,
    error: "Återställningslänken är inte längre giltig. Begär en ny nedan."
  };

  if (token !== undefined) {
    const { hashaResetToken, serUtSomResetToken } = await import("@/lib/reset-token");
    if (!serUtSomResetToken(token)) {
      return ogiltig;
    }
    const rader = await sql<{ user_id: string }>(
      `update public.password_reset_tokens
          set used_at = now()
        where token_hash = $1 and used_at is null and expires_at > now()
        returning user_id`,
      [hashaResetToken(token)]
    );
    const userId = rader[0]?.user_id;
    if (!userId) {
      return ogiltig;
    }

    const konto = await sql<{ email: string }>("select email from auth.users where id = $1", [
      userId
    ]);
    const email = konto[0]?.email;
    if (!email) {
      return ogiltig;
    }

    await sql("update auth.users set encrypted_password = $2, updated_at = now() where id = $1", [
      userId,
      await hashPassword(password)
    ]);

    // Logga in med det nyss satta lösenordet så användaren landar direkt i
    // appen — samma väg som en vanlig inloggning, inga specialfall.
    try {
      await signIn("credentials", { email, password, redirect: false });
    } catch (fel) {
      if (fel instanceof AuthError) {
        // Lösenordet ÄR bytt; bara auto-inloggningen föll. Säg det, i stället
        // för att få bytet att se misslyckat ut.
        return { success: true, message: "Lösenordet är bytt. Logga in med det nya lösenordet." };
      }
      throw fel;
    }
    return { success: true, message: "Lösenordet är bytt. Du är inloggad." };
  }

  const session = await auth();
  if (!session?.user?.id) {
    return ogiltig;
  }

  await sql("update auth.users set encrypted_password = $2, updated_at = now() where id = $1", [
    session.user.id,
    await hashPassword(password)
  ]);

  return { success: true, message: "Lösenordet är bytt. Du är inloggad." };
}

/**
 * Google och Microsoft 365.
 *
 * Auth.js har providers för båda. Samma OAuth-appar som förut, ny callback-URL:
 * `/api/auth/callback/google` respektive `/api/auth/callback/microsoft-entra-id`
 * i stället för Supabases. Inbjudningsmodellen håller automatiskt — triggern
 * on_auth_user_created fyrar på insert i auth.users oavsett inloggningssätt.
 */
export async function signInWithOAuth(
  provider: "google" | "azure",
  nextPath = "/dashboard"
): Promise<AuthActionResult & { url?: string }> {
  const providerId = provider === "google" ? "google" : "microsoft-entra-id";
  const configured =
    provider === "google" ? process.env.AUTH_GOOGLE_ID : process.env.AUTH_MICROSOFT_ENTRA_ID_ID;

  if (!configured) {
    return {
      success: false,
      error: `${provider === "google" ? "Google" : "Microsoft"}-inloggning är inte konfigurerad än. Kontakta support.`
    };
  }

  // Servern får aldrig följa redirecten själv — klienten ska navigera dit,
  // annars hamnar användaren hos providern i en fetch utan webbläsare.
  //
  // Adressen räknas ut av Auth.js själv (`signIn` med `redirect: false`), som
  // gör POST-anropet internt, sätter state- och PKCE-kakorna och svarar med
  // leverantörens inloggningsadress. Förut svarade åtgärden med
  // `/api/auth/signin/<provider>` som klienten öppnade med GET, och Auth.js
  // 5 tar inte emot en leverantörsinloggning med GET: den gick till
  // `/login?error=Configuration` och kunden kom aldrig till Google eller
  // Microsoft (verifieringen 2026-12-03, lib/auth/oauth-inloggning.test.ts).
  try {
    const url = await signIn(providerId, { redirectTo: sakerNasta(nextPath), redirect: false });
    return typeof url === "string" && url ? { success: true, url } : { success: false };
  } catch (fel) {
    // Leverantören svarar inte (discovery) eller konfigurationen är fel. Klienten
    // visar sin egen tvåspråkiga mening när `error` saknas.
    console.error("OAuth-inloggningen kunde inte startas", fel instanceof Error ? fel.name : typeof fel);
    return { success: false };
  }
}

/**
 * Utloggning. Ingen server-redirect sedan kunddemon 2026-11-24 (INV-SEC-014):
 * klienten öppnar adressen med window.location.replace
 * (DashboardContext.tsx:loggaUtOchOppna), som tömmer flikens state och
 * routercache, och säger till de andra flikarna. Vy-cookien rensas, så att
 * ett admintillstånd aldrig följer med till nästa inloggning.
 */
export async function signOut(): Promise<{ url: string }> {
  (await cookies()).delete(VY_COOKIE);
  await authSignOut({ redirect: false });
  return { url: "/login" };
}
