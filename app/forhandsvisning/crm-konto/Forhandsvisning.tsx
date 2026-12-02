"use client";

import { useState } from "react";
import { Text } from "@astryxdesign/core/Text";
import { Aterstallning, type Aterstallningsstart } from "@/components/crm/app/konto/Aterstallning";
import { Inloggning, type Inloggningsatgarder, type Inloggningsstart } from "@/components/crm/app/konto/Inloggning";
import { Installationsruta } from "@/components/crm/app/konto/Installationsruta";
import { KontoRam } from "@/components/crm/app/konto/KontoRam";
import { Offline } from "@/components/crm/app/konto/Offline";
import { Onboarding, type Onboardingsstart } from "@/components/crm/app/konto/Onboarding";
import { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS } from "@/lib/auth/sparrkod";
import { KONTOTEXT, type Kontosvar } from "@/lib/crm/inloggning";
import type { Onboardingvarden, PaketId } from "@/lib/crm/onboarding";
import { useLocale } from "@/lib/i18n";
import type { Tema } from "@/lib/tema";

/**
 * Förhandsvisningen av sidorna utanför skalet (steg 5.17 och 5.18): inloggningen,
 * återställningen, onboardingen, offlinebeskedet och installationsrutan, med
 * påhittade svar. Ingen session, ingen databas och inget riktigt auth-anrop: serverns
 * åtgärder byts mot funktioner här som svarar efter en kort stund, i samma form som
 * `lib/actions/auth.ts` och `lib/actions/onboarding.ts`. Lägena väljs i adressen
 * (sidorna under den här mappen läser dem), så att varje läge går att se utan att
 * någon skriver i fälten. Inga lösenord finns här, och inga riktiga adresser.
 */

const FORHAND = "/forhandsvisning";
const vanta = (ms: number) => new Promise<void>((klar) => window.setTimeout(klar, ms));
/** Serverns egna besked kommer på svenska; som i appen visas de ordagrant. */
const ordagrant = (sv: string) => ({ sv, en: sv });

// ---------------------------------------------------------------------------
// Inloggningen
// ---------------------------------------------------------------------------

/**
 * Det påhittade svaret styrs av adressen man skriver: `tvasteg@…` kräver koden
 * 123456, `sparrad@…` är spärrad, `fel@…` har fel lösenord och `finns@…` har redan
 * ett konto. Allt annat lyckas och öppnar CRM:ets förhandsvisning.
 */
const INLOGGNING: Inloggningsatgarder = {
  async loggaIn(epost, _losenord, _nasta, kod): Promise<Kontosvar> {
    await vanta(900);
    if (epost.startsWith("sparrad@")) return { success: false, kod: SPARRKOD };
    if (epost.startsWith("fel@")) return { success: false, error: "Fel e-postadress eller lösenord." };
    if (epost.startsWith("tvasteg@")) {
      if (!kod) return { success: false, kod: TVAFAKTOR_KRAVS };
      if (kod.replace(/\s/g, "") !== "123456") return { success: false, kod: TVAFAKTOR_FEL };
    }
    return { success: true, url: `${FORHAND}/crm/oversikt` };
  },
  async skapaKonto(epost): Promise<Kontosvar> {
    await vanta(900);
    if (epost.startsWith("finns@")) {
      return { success: false, error: "Det finns redan ett konto med den adressen. Logga in, eller använd magic link om du glömt lösenordet." };
    }
    return { success: true, url: `${FORHAND}/crm-konto/onboarding` };
  },
  async begarAterstallning(): Promise<Kontosvar> {
    await vanta(900);
    return { success: true };
  },
  async oauth(): Promise<Kontosvar> {
    await vanta(600);
    return { success: true, url: `${FORHAND}/crm/oversikt` };
  },
  oppna: (url) => window.location.assign(url),
  oppnaLeverantor: (url) => window.location.assign(url)
};

const EXEMPELADRESS = "kim@exempelbolaget.test";

/** `?lage=` på inloggningens adress. */
function inloggningsstart(lage: string | undefined, mode: string | undefined): Inloggningsstart | undefined {
  const signup = mode === "signup";
  switch (lage) {
    case "aterstall":
      return { lage: "reset" };
    case "faltfel":
      return { lage: signup ? "signup" : "login", faltfel: true };
    case "fel":
      return { epost: EXEMPELADRESS, fel: ordagrant("Fel e-postadress eller lösenord.") };
    case "okant":
      return { epost: EXEMPELADRESS, fel: ordagrant("Det gick inte just nu. Försök igen om en stund, och hör av dig om det upprepas.") };
    case "sparr":
      return { epost: EXEMPELADRESS, fel: KONTOTEXT.forMangaForsok };
    case "tvasteg":
      return { epost: EXEMPELADRESS, tvasteg: true };
    case "tvasteg-tomt":
      return { epost: EXEMPELADRESS, tvasteg: true, faltfel: true };
    case "tvasteg-fel":
      return { epost: EXEMPELADRESS, tvasteg: true, fel: KONTOTEXT.tvaFel };
    case "laddar":
      return { lage: signup ? "signup" : "login", epost: EXEMPELADRESS, namn: signup ? "Kim Exempel" : undefined, upptagen: true };
    case "skickad":
      return { lage: "reset", epost: EXEMPELADRESS, besked: KONTOTEXT.aterstallSkickad };
    case "konto-finns":
      return {
        lage: "signup",
        namn: "Kim Exempel",
        epost: EXEMPELADRESS,
        fel: ordagrant("Det finns redan ett konto med den adressen. Logga in, eller använd magic link om du glömt lösenordet.")
      };
    default:
      return undefined;
  }
}

export function InloggningForhand({
  tema,
  lage,
  mode,
  error,
  code,
  oauth
}: Readonly<{ tema: Tema; lage?: string; mode?: string; error?: string; code?: string; oauth: boolean }>) {
  return (
    <Inloggning
      tema={tema}
      atgarder={INLOGGNING}
      oauth={{ google: oauth, microsoft: oauth }}
      mode={mode}
      error={error}
      code={code}
      demo="/demo"
      startsida={`${FORHAND}/crm-konto`}
      start={inloggningsstart(lage, mode)}
    />
  );
}

// ---------------------------------------------------------------------------
// Återställningen
// ---------------------------------------------------------------------------

function aterstallningsstart(lage: string | undefined): Aterstallningsstart | undefined {
  switch (lage) {
    case "faltfel":
      return { faltfel: { losenord: KONTOTEXT.felLosenordKort } };
    case "olika":
      return { faltfel: { upprepa: KONTOTEXT.felOlika } };
    case "fel":
      return { fel: ordagrant("Återställningslänken är inte längre giltig. Begär en ny nedan.") };
    case "sparar":
      return { upptagen: true };
    case "klart":
      return { besked: ordagrant("Lösenordet är bytt. Du är inloggad.") };
    default:
      return undefined;
  }
}

export function AterstallningForhand({ tema, lage }: Readonly<{ tema: Tema; lage?: string }>) {
  return (
    <Aterstallning
      tema={tema}
      giltig={lage !== "ogiltig"}
      token={lage === "inloggad" ? undefined : "exempeltoken"}
      spara={async () => {
        await vanta(1200);
        return { success: true, message: "Lösenordet är bytt. Du är inloggad." };
      }}
      vidare={() => window.setTimeout(() => window.location.assign(`${FORHAND}/crm/oversikt`), 1500)}
      inloggningen={`${FORHAND}/crm-konto/inloggning`}
      startsida={`${FORHAND}/crm-konto`}
      start={aterstallningsstart(lage)}
    />
  );
}

// ---------------------------------------------------------------------------
// Onboardingen
// ---------------------------------------------------------------------------

/** Ett ifyllt formulär med påhittade uppgifter (domänen .test, telefonserien 070-174 06 xx). */
const IFYLLT: Partial<Onboardingvarden> = {
  foretag: "Exempelbolaget AB",
  orgnr: "556824-9022",
  webbplats: "https://exempelbolaget.test",
  produkt: "Utbildning i första hjälpen för arbetsplatser",
  faktGata: "Exempelgatan 1",
  faktPostnr: "111 22",
  faktOrt: "Exempelstad",
  bransch: "Utbildning",
  kontaktNamn: "Kim Exempel",
  kontaktRoll: "VD",
  kontaktMejl: "kim@exempelbolaget.test",
  kontaktTelefon: "070-174 06 01",
  branscher: "Bygg, Fastighet",
  orter: "Exempelstad",
  fokus: "Arbetsplatser som köpt hjärtstartare men saknar utbildning.",
  erbjudanden: "Första utbildningstillfället utan kostnad för arbetsplatser med upp till 20 anställda."
};

export function OnboardingForhand({
  tema,
  steg,
  fel,
  ifyllt,
  test,
  lage,
  paket,
  standardMalgrupp,
  standardRost
}: Readonly<{
  tema: Tema;
  steg?: string;
  fel?: boolean;
  ifyllt?: boolean;
  test?: boolean;
  lage?: string;
  paket?: string;
  standardMalgrupp: { roller: string[]; anstallda: [number, number] };
  standardRost: string;
}>) {
  const sista = lage === "sparar" || lage === "serverfel";
  const index = sista ? 5 : Math.min(Math.max(Number(steg ?? "1") - 1 || 0, 0), 5);
  const varden: Partial<Onboardingvarden> = {
    ...(ifyllt || sista ? IFYLLT : {}),
    ...(test ? { testkund: true, orgnr: "" } : {}),
    ...(sista ? { villkor: true } : {}),
    // Målgruppen har bara fel när antalen är fel: minst större än högst.
    ...(index === 3 && fel ? { anstMin: "50", anstMax: "10" } : {}),
    ...(paket === "support" || paket === "leads" || paket === "duo" ? { paket: paket as PaketId } : {})
  };
  const start: Onboardingsstart = {
    steg: index,
    varden,
    faltfel: fel,
    upptagen: lage === "sparar",
    fel: lage === "serverfel" ? ordagrant("Uppgifterna gick inte att spara just nu. Det du fyllt i ligger kvar.") : undefined
  };
  return (
    <Onboarding
      // En ny nyckel per läge: startläget läses bara när komponenten monteras.
      key={`${index}-${fel}-${ifyllt}-${test}-${lage}-${paket}`}
      tema={tema}
      epost="kim@exempelbolaget.test"
      namn="Kim Exempel"
      standardMalgrupp={standardMalgrupp}
      standardRost={standardRost}
      demo="/demo"
      startsida={`${FORHAND}/crm-konto`}
      start={start}
      spara={async (svar) => {
        await vanta(4000);
        if (svar.foretag.toLowerCase().includes("fel")) {
          return { success: false, error: "Uppgifterna gick inte att spara just nu. Det du fyllt i ligger kvar." };
        }
        // Servern skickar vidare själv; här öppnas CRM:ets förhandsvisning.
        window.location.assign(`${FORHAND}/crm/oversikt`);
        return new Promise(() => {});
      }}
      loggaUt={async () => {
        await vanta(600);
        window.location.assign(`${FORHAND}/crm-konto/inloggning`);
      }}
    />
  );
}

// ---------------------------------------------------------------------------
// Offline och installationen
// ---------------------------------------------------------------------------

export function OfflineForhand({ tema }: Readonly<{ tema: Tema }>) {
  return <Offline tema={tema} />;
}

export function InstallationForhand({ tema, plattform }: Readonly<{ tema: Tema; plattform: "kan-installera" | "ios" }>) {
  const { text } = useLocale();
  const [synlig, setSynlig] = useState(true);
  return (
    <KontoRam tema={tema} startsida={`${FORHAND}/crm-konto`}>
      <div className="flex flex-col gap-2 pb-24">
        <Text weight="semibold">{text({ sv: "Installationsrutan", en: "The install bar" })}</Text>
        <Text color="secondary">
          {synlig
            ? text({
                sv: "Rutan står längst ned på sidan. I förhandsvisningen öppnar Installera ingen dialog: webbläsaren har inte erbjudit någon.",
                en: "The bar sits at the bottom of the page. In the preview, Install opens no dialog: the browser has not offered one."
              })
            : text({ sv: "Rutan är stängd. Ladda om sidan för att se den igen.", en: "The bar is closed. Reload the page to see it again." })}
        </Text>
      </div>
      {synlig ? <Installationsruta plattform={plattform} installera={() => setSynlig(false)} stang={() => setSynlig(false)} /> : null}
    </KontoRam>
  );
}

// ---------------------------------------------------------------------------
// Innehållet: varje läge på en adress
// ---------------------------------------------------------------------------

type Par = { sv: string; en: string };

const ADRESSER: { rubrik: Par; vagar: [string, Par][] }[] = [
  {
    rubrik: { sv: "Inloggningen", en: "Sign-in" },
    vagar: [
      ["inloggning", { sv: "Logga in, tomt", en: "Sign in, empty" }],
      ["inloggning?mode=signup", { sv: "Skapa konto", en: "Create account" }],
      ["inloggning?lage=aterstall", { sv: "Glömt lösenordet", en: "Forgot password" }],
      ["inloggning?lage=faltfel", { sv: "Fältfel, logga in", en: "Field errors, sign in" }],
      ["inloggning?mode=signup&lage=faltfel", { sv: "Fältfel, skapa konto", en: "Field errors, create account" }],
      ["inloggning?lage=fel", { sv: "Fel adress eller lösenord", en: "Wrong address or password" }],
      ["inloggning?lage=okant", { sv: "Okänt fel", en: "Unknown error" }],
      ["inloggning?lage=sparr", { sv: "Spärrad efter för många försök", en: "Locked after too many attempts" }],
      ["inloggning?lage=tvasteg", { sv: "Kodsteget", en: "Code step" }],
      ["inloggning?lage=tvasteg-tomt", { sv: "Kodsteget, tomt fält", en: "Code step, empty field" }],
      ["inloggning?lage=tvasteg-fel", { sv: "Kodsteget, fel kod", en: "Code step, wrong code" }],
      ["inloggning?lage=laddar", { sv: "Medan det pågår", en: "While in progress" }],
      ["inloggning?lage=skickad", { sv: "Återställningslänken skickad", en: "Reset link sent" }],
      ["inloggning?lage=konto-finns", { sv: "Kontot finns redan", en: "Account already exists" }],
      ["inloggning?error=auth_callback_failed", { sv: "Länken gick inte att använda", en: "Link could not be used" }],
      ["inloggning?code=for_manga_forsok", { sv: "Spärr ur adressen", en: "Lock from the address" }],
      ["inloggning?oauth=1", { sv: "Med Google och Microsoft", en: "With Google and Microsoft" }]
    ]
  },
  {
    rubrik: { sv: "Återställningen", en: "Password reset" },
    vagar: [
      ["aterstallning", { sv: "Nytt lösenord", en: "New password" }],
      ["aterstallning?lage=faltfel", { sv: "För kort", en: "Too short" }],
      ["aterstallning?lage=olika", { sv: "Lösenorden är olika", en: "Passwords differ" }],
      ["aterstallning?lage=fel", { sv: "Serverns fel", en: "Server error" }],
      ["aterstallning?lage=sparar", { sv: "Sparar", en: "Saving" }],
      ["aterstallning?lage=klart", { sv: "Bytt", en: "Changed" }],
      ["aterstallning?lage=ogiltig", { sv: "Länken gäller inte längre", en: "Link no longer valid" }]
    ]
  },
  {
    rubrik: { sv: "Onboardingen", en: "Onboarding" },
    vagar: [
      ["onboarding", { sv: "Steg 1, tomt", en: "Step 1, empty" }],
      ["onboarding?steg=1&fel=1", { sv: "Steg 1, alla fel", en: "Step 1, all errors" }],
      ["onboarding?steg=1&ifyllt=1", { sv: "Steg 1, ifyllt", en: "Step 1, filled in" }],
      ["onboarding?steg=1&test=1", { sv: "Steg 1, testarbetsyta", en: "Step 1, test workspace" }],
      ["onboarding?steg=2", { sv: "Steg 2, bransch", en: "Step 2, industry" }],
      ["onboarding?steg=2&fel=1", { sv: "Steg 2, inget valt", en: "Step 2, nothing chosen" }],
      ["onboarding?steg=3&ifyllt=1", { sv: "Steg 3, kontaktperson", en: "Step 3, contact person" }],
      ["onboarding?steg=3&fel=1", { sv: "Steg 3, fel", en: "Step 3, errors" }],
      ["onboarding?steg=4", { sv: "Steg 4, målgrupp", en: "Step 4, target group" }],
      ["onboarding?steg=4&fel=1&ifyllt=1", { sv: "Steg 4, fel i antalen", en: "Step 4, errors in the numbers" }],
      ["onboarding?steg=5", { sv: "Steg 5, röst och ton", en: "Step 5, voice and tone" }],
      ["onboarding?steg=6", { sv: "Steg 6, paket", en: "Step 6, plan" }],
      ["onboarding?steg=6&fel=1", { sv: "Steg 6, villkoren saknas", en: "Step 6, terms missing" }],
      ["onboarding?steg=6&paket=support", { sv: "Steg 6, Support valt", en: "Step 6, Support chosen" }],
      ["onboarding?lage=sparar", { sv: "Lägger upp arbetsytan", en: "Setting up the workspace" }],
      ["onboarding?lage=serverfel", { sv: "Serverns fel", en: "Server error" }]
    ]
  },
  {
    rubrik: { sv: "Installera som app och offline", en: "Install as an app and offline" },
    vagar: [
      ["installera", { sv: "Installationsrutan, Chrome och Edge", en: "Install bar, Chrome and Edge" }],
      ["installera?plattform=ios", { sv: "Installationsrutan, iOS", en: "Install bar, iOS" }],
      ["offline", { sv: "Ingen uppkoppling", en: "No connection" }]
    ]
  }
];

export function Innehall({ tema }: Readonly<{ tema: Tema }>) {
  const { text } = useLocale();
  return (
    <KontoRam tema={tema} bredd="bred" startsida={`${FORHAND}/crm-konto`}>
      <div className="flex flex-col gap-6">
        <Text color="secondary">
          {text({
            sv: "Sidorna utanför skalet i CRM:ets form, med påhittade svar. Lägg till tema=morkt i adressen för mörkt läge.",
            en: "The pages outside the shell in the form of the CRM, with made-up responses. Add tema=morkt to the address for dark mode."
          })}
        </Text>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          {ADRESSER.map((grupp) => (
            <section key={grupp.rubrik.en} className="flex flex-col gap-2">
              <Text as="h2" weight="semibold">
                {text(grupp.rubrik)}
              </Text>
              <ul className="flex flex-col gap-1 text-[0.875rem]">
                {grupp.vagar.map(([vag, namn]) => (
                  <li key={vag}>
                    <a className="text-ink underline underline-offset-4 hover:text-warning" href={`${FORHAND}/crm-konto/${vag}`}>
                      {text(namn)}
                    </a>{" "}
                    <span className="break-all text-ink-muted">/{vag}</span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </KontoRam>
  );
}
