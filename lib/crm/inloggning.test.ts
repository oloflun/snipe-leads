/**
 * Inloggningen och återställningen i CRM:ets form (steg 5.17, SK-023 till SK-036, SK-130 till SK-137).
 * Kör: node --test lib/crm/inloggning.test.ts
 *
 * Facit för beteendet: components/auth/LoginForm.tsx, ResetPasswordForm.tsx och lib/actions/auth.ts.
 * Inga riktiga lösenord här: fälten prövas med korta, uppenbart påhittade ord.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  ADRESSFEL,
  ATGARDSFEL,
  MINSTA_LOSENORD,
  adressbesked,
  aterstallningsbesked,
  efterBytet,
  inloggningsfel,
  losenordsbytesfel,
  nyttLosenordsfel,
  serverbesked,
  svarsbesked
} from "./inloggning.ts";

test("lösenordets krav är dagens: minst 8 tecken", () => {
  assert.equal(MINSTA_LOSENORD, 8);
});

test("inloggning: adress krävs i formen x@y.z, lösenordet får inte vara tomt", () => {
  assert.deepEqual(Object.keys(inloggningsfel({ lage: "login", namn: "", epost: "", losenord: "" })), ["epost", "losenord"]);
  assert.deepEqual(Object.keys(inloggningsfel({ lage: "login", namn: "", epost: "kim@exempel", losenord: "x" })), ["epost"]);
  assert.deepEqual(inloggningsfel({ lage: "login", namn: "", epost: " kim@exempel.test ", losenord: "x" }), {});
  // Vid inloggning prövas inte längden: ett gammalt kort lösenord ska gå att använda.
  assert.deepEqual(inloggningsfel({ lage: "login", namn: "", epost: "kim@exempel.test", losenord: "kort" }), {});
});

test("skapa konto: namn krävs och lösenordet ska ha minst 8 tecken", () => {
  const fel = inloggningsfel({ lage: "signup", namn: " ", epost: "kim@exempel.test", losenord: "kort" });
  assert.deepEqual(Object.keys(fel), ["namn", "losenord"]);
  assert.match(fel.losenord!.sv, /minst 8 tecken/);
  assert.match(fel.losenord!.en, /at least 8 characters/);
  assert.deepEqual(inloggningsfel({ lage: "signup", namn: "Kim", epost: "kim@exempel.test", losenord: "tolvtecken12" }), {});
});

test("återställning: bara adressen prövas", () => {
  assert.deepEqual(Object.keys(inloggningsfel({ lage: "reset", namn: "", epost: "", losenord: "" })), ["epost"]);
  assert.deepEqual(inloggningsfel({ lage: "reset", namn: "", epost: "kim@exempel.test", losenord: "" }), {});
});

test("felen kommer i fältens ordning, så att det första får fokus", () => {
  assert.deepEqual(Object.keys(inloggningsfel({ lage: "signup", namn: "", epost: "", losenord: "" })), ["namn", "epost", "losenord"]);
});

test("tvåstegskoden: tom kod ger fel, annars inget", () => {
  assert.equal(inloggningsfel({ lage: "kod", namn: "", epost: "", losenord: "", kod: "  " }).kod?.sv, "Fyll i koden.");
  assert.deepEqual(inloggningsfel({ lage: "kod", namn: "", epost: "", losenord: "", kod: "123456" }), {});
});

test("nytt lösenord: minst 8 tecken och lika i båda fälten", () => {
  assert.deepEqual(Object.keys(nyttLosenordsfel("kort", "kort")), ["nytt"]);
  assert.deepEqual(Object.keys(nyttLosenordsfel("tolvtecken12", "tolvtecken13")), ["upprepat"]);
  assert.equal(nyttLosenordsfel("tolvtecken12", "tolvtecken13").upprepat?.sv, "Lösenorden är inte lika.");
  assert.deepEqual(nyttLosenordsfel("tolvtecken12", "tolvtecken12"), {});
  assert.deepEqual(Object.keys(nyttLosenordsfel("", "")), ["nytt"]);
});

test("spärren och tvåstegskoderna sägs på sidans språk, aldrig om kontot finns", () => {
  const sparr = svarsbesked({ success: false, kod: "for_manga_forsok" });
  assert.equal(sparr.sv, "För många försök. Vänta några minuter och försök igen.");
  assert.equal(sparr.en, "Too many attempts. Wait a few minutes and try again.");
  assert.match(svarsbesked({ success: false, kod: "tvafaktor_fel" }).sv, /Koden stämmer inte/);
});

test("fel uppgifter: samma besked oavsett om adressen eller lösenordet var fel", () => {
  const ett = svarsbesked({ success: false, error: "Fel e-postadress eller lösenord." });
  const tva = svarsbesked({ success: false, error: "Fel e-postadress eller lösenord. Har du glömt det? Välj ”Glömt lösenordet?” ovan." });
  assert.equal(ett.sv, "Fel e-postadress eller lösenord.");
  assert.equal(ett.en, "Wrong email address or password.");
  // Varianten med hänvisningen säger inget mer om kontot, bara vägen ut.
  assert.match(tva.sv, /^Fel e-postadress eller lösenord\./);
  assert.doesNotMatch(tva.sv + tva.en, /finns inte|does not exist|no account/i);
});

test("obekräftat konto och serverfel får besked på båda språken utan tankstreck", () => {
  const obekraftad = serverbesked("Adressen är inte verifierad än. Klicka på länken i mailet vi skickade — kolla skräpposten om det inte kommit fram.");
  assert.match(obekraftad.sv, /inte verifierad/);
  assert.match(obekraftad.en, /not verified/);
  const okant = serverbesked("Det gick inte just nu. Försök igen om en stund, och hör av dig om det upprepas.");
  assert.match(okant.en, /did not work right now/);
  const konfig = serverbesked("Inloggningen är inte konfigurerad i den här miljön (AUTH_SECRET saknas). Kontakta support.");
  assert.match(konfig.sv, /AUTH_SECRET/);
  assert.match(konfig.en, /AUTH_SECRET/);
  for (const b of [obekraftad, okant, konfig]) assert.doesNotMatch(b.sv + b.en, /—/);
});

test("upptagen adress nämner inte magic link, som inte finns", () => {
  const b = serverbesked("Det finns redan ett konto med den adressen. Logga in, eller använd magic link om du glömt lösenordet.");
  assert.match(b.sv, /redan ett konto/);
  assert.doesNotMatch(b.sv + b.en, /magic link/i);
});

test("ett okänt serverbesked visas ordagrant i båda halvorna", () => {
  assert.deepEqual(serverbesked("Något helt annat."), { sv: "Något helt annat.", en: "Något helt annat." });
  assert.deepEqual(svarsbesked({ success: false }), { sv: "Inloggningen misslyckades.", en: "Sign-in failed." });
});

test("återställningens svar: samma besked med och utan konto", () => {
  const skickat = aterstallningsbesked({ success: true });
  assert.match(skickat.sv, /^Om adressen har ett konto hos oss/);
  assert.equal(aterstallningsbesked({ success: false, kod: "for_manga_forsok" }).sv, "För många försök. Vänta några minuter och försök igen.");
  assert.match(aterstallningsbesked({ success: false, error: "Mailet kunde inte skickas just nu. Vänta en stund och försök igen, eller kontakta support." }).en, /could not be sent/);
});

test("lösenordsbytet: utgången länk och det lyckade beskedet på båda språken", () => {
  assert.match(losenordsbytesfel({ success: false, error: "Återställningslänken är inte längre giltig. Begär en ny nedan." }).en, /no longer valid/);
  assert.match(losenordsbytesfel({ success: false, error: "Lösenordet är för kort." }).en, /too short/);
  assert.equal(losenordsbytesfel({ success: false }).sv, "Lösenordet gick inte att byta.");
  assert.match(serverbesked("Lösenordet är bytt. Du är inloggad.").en, /signed in/);
  assert.match(serverbesked("Lösenordet är bytt. Logga in med det nya lösenordet.").en, /Sign in with the new password/);
});

test("besked ur adressfältet: förbrukad länk och spärren", () => {
  assert.equal(adressbesked({ error: "auth_callback_failed" }), ADRESSFEL.lank);
  assert.equal(adressbesked({ code: "for_manga_forsok" })?.sv, "För många försök. Vänta några minuter och försök igen.");
  assert.equal(adressbesked({}), null);
  assert.equal(adressbesked({ error: "annat" }), null);
});

test("efter bytet: beskedet står kvar, och knappen leder dit servern säger", () => {
  const inne = efterBytet({ success: true, message: "Lösenordet är bytt. Du är inloggad." });
  assert.equal(inne.mal, "arbetsyta");
  assert.equal(inne.besked.en, "Your password has been changed. You are signed in.");
  const ute = efterBytet({ success: true, message: "Lösenordet är bytt. Logga in med det nya lösenordet." });
  assert.equal(ute.mal, "inloggning");
  assert.equal(ute.besked.en, "Your password has been changed. Sign in with the new password.");
  assert.equal(efterBytet({ success: true }).mal, "arbetsyta");
});

test("en åtgärd som kastar ger ett besked på båda språken, utan tankstreck", () => {
  assert.equal(ATGARDSFEL.sv, "Det gick inte just nu. Försök igen om en stund.");
  assert.equal(ATGARDSFEL.en, "It did not work right now. Try again in a while.");
  assert.ok(!/[—–]/.test(ATGARDSFEL.sv + ATGARDSFEL.en));
});
