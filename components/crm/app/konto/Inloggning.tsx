"use client";

import { useRef, useState, useTransition } from "react";
import { useSearchParams } from "next/navigation";
import { Button } from "@astryxdesign/core/Button";
import { Divider } from "@astryxdesign/core/Divider";
import { Link } from "@astryxdesign/core/Link";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { BegarLank, type BegarAtgard } from "@/components/crm/app/konto/Aterstallning";
import { Beskedsregion, Kontorubrik, Losenordsfalt, UTAN_HANTERARE, fokuseraForsta, medAtgardsfel } from "@/components/crm/app/konto/delar";
import { Kontoram } from "@/components/crm/app/konto/Kontoram";
import { ATGARDSFEL, TVAFAKTOR_KRAVS, adressbesked, inloggningsfel, svarsbesked, type Falt, type Text as Tvasprakig } from "@/lib/crm/inloggning";
import { VAG_PARAM, lasVag, medVag } from "@/lib/crm/registrering";
import { useLocale } from "@/lib/i18n";
import type { signInWithOAuth, signInWithPassword, signUpWithPassword } from "@/lib/actions/auth";
import type { Tema } from "@/lib/tema";

/**
 * Inloggningen i CRM:ets form (steg 5.17, SK-023 till SK-031, SK-130 till SK-136).
 * Facit för beteendet: components/auth/LoginForm.tsx och app/login/page.tsx; formen är
 * ny (Kontoram, Astryx-fält, SegmentedControl) och dagens sida rörs inte.
 *
 * Tre lägen som i dag: Logga in, Skapa konto (`?mode=signup`) och Återställ
 * (Glömt lösenordet, `BegarLank`), plus kodsteget när kontot har
 * tvåstegsverifiering. Byte av läge nollställer fel, besked och kodsteget.
 *
 * ## Åtgärderna är props, med dagens signaturer (lib/actions/auth.ts)
 *
 * `loggaIn` = `signInWithPassword`, `skapaKonto` = `signUpWithPassword`,
 * `begarAterstallning` = `requestPasswordReset`, `oauthInloggning` =
 * `signInWithOAuth`. Komponenten importerar ingen serveråtgärd. Den navigerar inte
 * heller själv: ett lyckat svar bär `url` (servern har räknat ut målet: `?next=`
 * genom `sakerNasta`, plattformsadmin till /admin, kunden till /dashboard), och komponenten anropar `oppna(url, slag)`. I appen är
 * det `oppnaEfterIdentitetsbyte` för en inloggning (INV-SEC-014: en hård
 * navigering, inget kvar av förra kontot) och `window.location.assign` för en
 * OAuth-leverantör.
 *
 * ## Vad felen säger
 *
 * Exakt det dagens formulär säger, på sidans språk (lib/crm/inloggning.ts): fel
 * uppgifter är samma besked oavsett om adressen eller lösenordet var fel, spärren
 * säger "vänta några minuter", och ingenting avslöjar om en adress har ett konto.
 * Lösenordet skrivs aldrig någon annanstans än i fältet: inte i en logg, ett
 * besked eller adressen. Kastar en åtgärd (nätet, en felsida) står `ATGARDSFEL`
 * vid formuläret och det ifyllda står kvar (`medAtgardsfel`).
 *
 * `forhandsvisning` sätts BARA av förhandsvisningen: ramen märks som
 * förhandsvisning och fälten bjuder inte in lösenordshanteraren. Utan den har
 * fälten de riktiga `autocomplete`-värdena.
 */

export type OAuthUtbud = Readonly<{ google: boolean; microsoft: boolean }>;
/** Exakt dagens signaturer: växlingen skickar in serveråtgärderna som de är. */
export type Inloggningsatgard = typeof signInWithPassword;
export type Registreringsatgard = typeof signUpWithPassword;
export type OAuthAtgard = typeof signInWithOAuth;
/** `identitet`: efter inloggning eller registrering. `leverantor`: till Google eller Microsoft. */
export type Oppna = (url: string, slag: "identitet" | "leverantor") => void;

type Lage = "login" | "signup" | "reset";

export function Inloggning({
  tema,
  oauth,
  loggaIn,
  skapaKonto,
  begarAterstallning,
  oauthInloggning,
  oppna,
  demo = "/demo",
  forhandsvisning = false
}: Readonly<{
  tema: Tema;
  oauth: OAuthUtbud;
  loggaIn: Inloggningsatgard;
  skapaKonto: Registreringsatgard;
  begarAterstallning: BegarAtgard;
  oauthInloggning: OAuthAtgard;
  oppna: Oppna;
  /** Länken Öppna demon (SK-131). */
  demo?: string;
  /** Bara förhandsvisningen: märkningen överst och inga sparade lösenord. */
  forhandsvisning?: boolean;
}>) {
  const { text } = useLocale();
  const utanHanterare = forhandsvisning;
  const fraga = useSearchParams();
  // `/dashboard` och inte en av dess flikar, som i dag. Servern prövar värdet (sakerNasta).
  const nasta = fraga.get("next") ?? "/dashboard";
  // Valet från demons banderoll (`?vag=testa`, lib/crm/registrering.ts): följer med till onboardingen.
  const vag = lasVag(fraga.get(VAG_PARAM));
  const [lage, setLage] = useState<Lage>(fraga.get("mode") === "signup" ? "signup" : "login");
  const [namn, setNamn] = useState("");
  const [epost, setEpost] = useState("");
  const [losenord, setLosenord] = useState("");
  // Andra steget: lösenordet stämde och kontot har tvåstegsverifiering. Adress och
  // lösenord står kvar i formulärets minne och skickas om tillsammans med koden.
  const [kodsteg, setKodsteg] = useState(false);
  const [kod, setKod] = useState("");
  const [aterstallningskod, setAterstallningskod] = useState(false);
  const [faltfel, setFaltfel] = useState<Partial<Record<Falt, Tvasprakig>>>({});
  const [fel, setFel] = useState<Tvasprakig | null>(() => adressbesked({ error: fraga.get("error"), code: fraga.get("code") }));
  const [pagar, starta] = useTransition();
  const yta = useRef<HTMLFormElement>(null);

  function bytLage(nytt: Lage) {
    setLage(nytt);
    setFel(null);
    setFaltfel({});
    setKodsteg(false);
    setKod("");
    setAterstallningskod(false);
  }

  const andra = (falt: Falt, satt: (v: string) => void) => (v: string) => {
    satt(v);
    if (faltfel[falt]) setFaltfel(({ [falt]: _bort, ...kvar }) => kvar);
  };

  function skicka(e: React.FormEvent) {
    e.preventDefault();
    setFel(null);
    const f = inloggningsfel({ lage: kodsteg ? "kod" : lage, namn, epost, losenord, kod });
    setFaltfel(f);
    const nycklar = Object.keys(f);
    if (nycklar.length) {
      fokuseraForsta(yta.current, nycklar);
      return;
    }
    starta(() =>
      medAtgardsfel(async () => {
        if (kodsteg) {
          const svar = await loggaIn(epost.trim(), losenord, nasta, kod.trim());
          if (svar.success && svar.url) return oppna(svar.url, "identitet");
          if (!svar.success) {
            // Fel eller använd kod: fältet töms, som i dag.
            setKod("");
            setFel(svarsbesked(svar));
          }
          return;
        }
        if (lage === "signup") {
          // Lyckas det svarar servern med /onboarding, som öppnas hårt.
          const svar = await skapaKonto(epost.trim(), losenord, namn.trim());
          if (svar.success && svar.url) oppna(medVag(svar.url, vag), "identitet");
          else if (!svar.success) setFel(svarsbesked(svar, { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." }));
          return;
        }
        const svar = await loggaIn(epost.trim(), losenord, nasta);
        if (svar.success && svar.url) return oppna(svar.url, "identitet");
        if (svar.kod === TVAFAKTOR_KRAVS) {
          setKodsteg(true);
          // Fältet finns först efter nästa rendering.
          window.setTimeout(() => fokuseraForsta(yta.current, ["kod"]), 0);
          return;
        }
        if (!svar.success) setFel(svarsbesked(svar));
      }, () => setFel(ATGARDSFEL))
    );
  }

  function viaLeverantor(provider: "google" | "azure") {
    setFel(null);
    starta(() =>
      medAtgardsfel(async () => {
        // Skapa konto med ett val: leverantören leder tillbaka till onboardingen med valet. Ett konto
        // som redan är klart skickas därifrån till startsidan (redirectIfOnboarded).
        const svar = await oauthInloggning(provider, lage === "signup" && vag ? medVag("/onboarding", vag) : nasta);
        if (svar.success && svar.url) return oppna(svar.url, "leverantor");
        setFel(svarsbesked(svar, { sv: "Inloggningen kunde inte startas.", en: "Sign-in could not be started." }));
      }, () => setFel(ATGARDSFEL))
    );
  }

  if (lage === "reset") {
    return (
      <Kontoram tema={tema} fot={<Demolank demo={demo} />} forhandsvisning={forhandsvisning}>
        <BegarLank begar={begarAterstallning} epost={epost} onEpost={setEpost} tillbaka={() => bytLage("login")} utanHanterare={utanHanterare} />
      </Kontoram>
    );
  }

  const leverantorer = (
    [
      ["google", text({ sv: "Fortsätt med Google", en: "Continue with Google" }), oauth.google],
      ["azure", text({ sv: "Fortsätt med Microsoft", en: "Continue with Microsoft" }), oauth.microsoft]
    ] as const
  ).filter(([, , pa]) => pa);

  const rubrik = kodsteg
    ? text({ sv: "Tvåstegsverifiering", en: "Two-step verification" })
    : lage === "signup"
      ? text({ sv: "Skapa konto", en: "Create account" })
      : text({ sv: "Välkommen tillbaka", en: "Welcome back" });
  const rad = kodsteg
    ? text({ sv: "Ange koden ur din autentiseringsapp för att slutföra inloggningen.", en: "Enter the code from your authenticator app to finish signing in." })
    : lage === "signup"
      ? text({ sv: "Två månader gratis. Inget kort och ingen bindningstid.", en: "Two months free. No card and no minimum term." })
      : text({ sv: "Logga in för att fortsätta där ni slutade.", en: "Sign in to continue where you left off." });
  const knapp = pagar
    ? text({ sv: "Ett ögonblick", en: "One moment" })
    : kodsteg
      ? text({ sv: "Verifiera och logga in", en: "Verify and sign in" })
      : lage === "signup"
        ? text({ sv: "Skapa konto", en: "Create account" })
        : text({ sv: "Logga in", en: "Sign in" });
  const ff = (f: Falt) => (faltfel[f] ? { type: "error" as const, message: text(faltfel[f]!) } : undefined);

  return (
    <Kontoram tema={tema} fot={<Demolank demo={demo} />} forhandsvisning={forhandsvisning}>
      <form ref={yta} onSubmit={skicka} noValidate autoComplete={utanHanterare ? "off" : undefined} className="flex flex-col gap-6">
        <Kontorubrik rubrik={rubrik} rad={rad} />

        {kodsteg ? null : (
          <SegmentedControl value={lage} onChange={(v) => bytLage(v as Lage)} label={text({ sv: "Logga in eller skapa konto", en: "Sign in or create an account" })} layout="fill" isDisabled={pagar}>
            <SegmentedControlItem value="login" label={text({ sv: "Logga in", en: "Sign in" })} />
            <SegmentedControlItem value="signup" label={text({ sv: "Skapa konto", en: "Create account" })} />
          </SegmentedControl>
        )}

        {kodsteg ? (
          <div data-falt="kod" className="flex flex-col gap-2">
            <TextInput
              label={text({ sv: "Kod", en: "Code" })}
              description={text({ sv: "Sex siffror ur appen, eller en av dina återställningskoder.", en: "Six digits from the app, or one of your recovery codes." })}
              value={kod}
              onChange={andra("kod", setKod)}
              placeholder={aterstallningskod ? "ABCDE-FGHJK" : "123456"}
              autoComplete={aterstallningskod ? "off" : "one-time-code"}
              // Siffertangentbordet för koden ur appen. En återställningskod har bokstäver:
              // knappen under byter till det vanliga tangentbordet.
              inputMode={aterstallningskod ? "text" : "numeric"}
              autoCapitalize={aterstallningskod ? "characters" : "none"}
              hasAutoCorrect={false}
              hasSpellCheck={false}
              status={ff("kod")}
              isDisabled={pagar}
              width="100%"
              size="lg"
            />
            <span>
              <Link
                onClick={() => {
                  setAterstallningskod((v) => !v);
                  setKod("");
                }}
                isDisabled={pagar}
              >
                {aterstallningskod ? text({ sv: "Använd koden ur appen", en: "Use the code from the app" }) : text({ sv: "Jag har en återställningskod", en: "I have a recovery code" })}
              </Link>
            </span>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {lage === "signup" ? (
              <div data-falt="namn">
                <TextInput
                  label={text({ sv: "Namn", en: "Name" })}
                  value={namn}
                  onChange={andra("namn", setNamn)}
                  placeholder={text({ sv: "Ditt namn", en: "Your name" })}
                  autoComplete={utanHanterare ? "off" : "name"}
                  status={ff("namn")}
                  isDisabled={pagar}
                  width="100%"
                  size="lg"
                />
              </div>
            ) : null}
            <div data-falt="epost">
              <TextInput
                type="email"
                label={text({ sv: "E-post", en: "Email" })}
                value={epost}
                onChange={andra("epost", setEpost)}
                placeholder={text({ sv: "du@bolag.se", en: "you@company.com" })}
                // `username`: lösenordshanteraren kopplar adressen till lösenordet bredvid.
                autoComplete={utanHanterare ? "off" : "username"}
                {...(utanHanterare ? UTAN_HANTERARE : {})}
                inputMode="email"
                autoCapitalize="none"
                hasAutoCorrect={false}
                hasSpellCheck={false}
                status={ff("epost")}
                isDisabled={pagar}
                width="100%"
                size="lg"
              />
            </div>
            <Losenordsfalt
              falt="losenord"
              label={text({ sv: "Lösenord", en: "Password" })}
              description={lage === "signup" ? text({ sv: "Minst 8 tecken.", en: "At least 8 characters." }) : undefined}
              value={losenord}
              onChange={andra("losenord", setLosenord)}
              autoComplete={lage === "signup" ? "new-password" : "current-password"}
              fel={faltfel.losenord ? text(faltfel.losenord) : null}
              isDisabled={pagar}
              utanLosenordshanterare={utanHanterare}
            />
            {lage === "login" ? (
              <span className="-mt-1">
                <Link onClick={() => bytLage("reset")} isDisabled={pagar}>
                  {text({ sv: "Glömt lösenordet?", en: "Forgot your password?" })}
                </Link>
              </span>
            ) : null}
          </div>
        )}

        <Beskedsregion fel={fel ? text(fel) : null} />

        <Button type="submit" variant="primary" size="lg" width="100%" label={knapp} isLoading={pagar} />

        {!kodsteg && leverantorer.length > 0 ? (
          <>
            <div className="flex items-center gap-3" aria-hidden>
              <span className="flex-1">
                <Divider />
              </span>
              <Text type="supporting" color="secondary">
                {text({ sv: "eller", en: "or" })}
              </Text>
              <span className="flex-1">
                <Divider />
              </span>
            </div>
            <div className="flex flex-col gap-3">
              {leverantorer.map(([provider, etikett]) => (
                <Button key={provider} variant="secondary" size="lg" width="100%" label={etikett} onClick={() => viaLeverantor(provider)} isDisabled={pagar} />
              ))}
            </div>
          </>
        ) : null}

        <div className="border-t border-ink/[0.08] pt-4">
          {kodsteg ? (
            <Link onClick={() => bytLage("login")} isDisabled={pagar}>
              {text({ sv: "Tillbaka till inloggningen", en: "Back to sign-in" })}
            </Link>
          ) : (
            <Text type="body" color="secondary">
              {lage === "login" ? text({ sv: "Inget konto än?", en: "No account yet?" }) : text({ sv: "Har ni redan ett konto?", en: "Already have an account?" })}{" "}
              <Link onClick={() => bytLage(lage === "login" ? "signup" : "login")}>
                {lage === "login" ? text({ sv: "Skapa konto", en: "Create account" }) : text({ sv: "Logga in", en: "Sign in" })}
              </Link>
            </Text>
          )}
        </div>
      </form>
    </Kontoram>
  );
}

/** Raden under bladet, i alla lägen (SK-131): vägen till den öppna demon. */
function Demolank({ demo }: Readonly<{ demo: string }>) {
  const { text } = useLocale();
  return (
    <p>
      {text({ sv: "Vill ni se agenterna först?", en: "Want to see the agents first?" })} <a href={demo}>{text({ sv: "Öppna demon", en: "Open the demo" })}</a>
    </p>
  );
}
