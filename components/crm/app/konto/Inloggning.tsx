"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Link } from "@astryxdesign/core/Link";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { KontoRam } from "@/components/crm/app/konto/KontoRam";
import {
  KONTOTEXT,
  adressbesked,
  forstaFel,
  kraverKod,
  lageUrAdress,
  ordagrant,
  svarsfel,
  valideraInloggning,
  valideraKod,
  type Faltfel,
  type Inloggningsfalt,
  type Inloggningslage,
  type Kontosvar,
  type Text as Tvasprakig
} from "@/lib/crm/inloggning";
import { useLocale } from "@/lib/i18n";
import type { Tema } from "@/lib/tema";

/**
 * Inloggningen i CRM:ets form (steg 5.17, SK-023 till SK-034, SK-130 till SK-136).
 *
 * Facit för beteendet är dagens `components/auth/LoginForm.tsx`: tre lägen (Logga
 * in, Skapa konto, Återställ), kodsteget när kontot har tvåstegsverifiering, spärren
 * efter för många försök, beskeden ur adressfältet och SSO-knapparna bara när de är
 * konfigurerade. Formen är skalets (`KontoRam` med fotot): bladet till höger,
 * Astryx fält och knappar, felen vid fälten.
 *
 * Komponenten tar serverns åtgärder som props, så att växlingen (fas 6) blir att
 * byta komponent på `/login`: `loggaIn` är `signInWithPassword`, `skapaKonto`
 * `signUpWithPassword`, `begarAterstallning` `requestPasswordReset`, `oauth`
 * `signInWithOAuth` och `oppna` `oppnaEfterIdentitetsbyte` (INV-SEC-014: en lyckad
 * inloggning öppnas hårt, aldrig med en mjuk navigering).
 *
 * Lösenordet lämnar aldrig formulärets minne: det skrivs inte i adressen, inte i
 * loggen och inte i `start`, och fältet är `type="password"` tills man själv väljer
 * att visa det.
 */

export type Inloggningsatgarder = {
  loggaIn: (epost: string, losenord: string, nasta: string, kod?: string) => Promise<Kontosvar>;
  skapaKonto: (epost: string, losenord: string, namn: string) => Promise<Kontosvar>;
  begarAterstallning: (epost: string) => Promise<Kontosvar>;
  oauth: (leverantor: "google" | "azure", nasta: string) => Promise<Kontosvar>;
  /** Efter en lyckad inloggning eller ett nytt konto: öppnar adressen hårt. */
  oppna: (url: string) => void;
  /** Leverantörens inloggningssida (SSO). Standard: `window.location.assign`. */
  oppnaLeverantor?: (url: string) => void;
};

/**
 * Startläget. Växlingens sida sätter inget här (läget kommer ur `mode`, beskedet ur
 * `error` och `code`). Förhandsvisningen sätter det för att kunna visa varje läge på
 * en adress, utan att någon skriver i fälten. Inget lösenord, med flit.
 */
export type Inloggningsstart = {
  lage?: Inloggningslage;
  epost?: string;
  namn?: string;
  /** Kodsteget, som efter ett rätt lösenord på ett konto med tvåstegsverifiering. */
  tvasteg?: boolean;
  /** Visa fältfelen som efter ett tryck på knappen med tomma fält. */
  faltfel?: boolean;
  fel?: Tvasprakig;
  besked?: Tvasprakig;
  /** Visa knappen som när ett anrop pågår. */
  upptagen?: boolean;
};

const T = {
  valkommen: { sv: "Välkommen", en: "Welcome" },
  tillbakaOrd: { sv: "tillbaka", en: "back" },
  fotoKredit: { sv: "Foto: Aron Fjell, Unsplash", en: "Photo: Aron Fjell, Unsplash" },
  lagen: { sv: "Logga in eller skapa konto", en: "Sign in or create an account" },
  loggaIn: { sv: "Logga in", en: "Sign in" },
  skapaKonto: { sv: "Skapa konto", en: "Create account" },
  aterstall: { sv: "Återställ lösenordet", en: "Reset your password" },
  tvaRubrik: { sv: "Tvåstegsverifiering", en: "Two-step verification" },
  textLoggaIn: { sv: "Logga in för att fortsätta där ni slutade.", en: "Sign in to continue where you left off." },
  textSkapa: { sv: "Två månader gratis. Inget kort och ingen bindningstid.", en: "Two months free. No card and no minimum term." },
  textAterstall: {
    sv: "Skriv adressen du registrerade dig med, så skickar vi en länk som låter dig välja ett nytt lösenord.",
    en: "Enter the address you signed up with, and we will send a link that lets you choose a new password."
  },
  textTva: {
    sv: "Ange koden ur din autentiseringsapp för att slutföra inloggningen.",
    en: "Enter the code from your authenticator app to finish signing in."
  },
  namn: { sv: "Namn", en: "Name" },
  dittNamn: { sv: "Ditt namn", en: "Your name" },
  epost: { sv: "E-post", en: "Email" },
  epostExempel: { sv: "du@bolag.se", en: "you@company.com" },
  losenord: { sv: "Lösenord", en: "Password" },
  losenordHint: { sv: "Minst 8 tecken.", en: "At least 8 characters." },
  visaLosenord: { sv: "Visa lösenordet", en: "Show the password" },
  glomt: { sv: "Glömt lösenordet?", en: "Forgot your password?" },
  kod: { sv: "Kod", en: "Code" },
  kodHint: { sv: "Sex siffror ur appen, eller en av dina återställningskoder.", en: "Six digits from the app, or one of your recovery codes." },
  verifiera: { sv: "Verifiera och logga in", en: "Verify and sign in" },
  skickaAterstall: { sv: "Skicka återställningslänk", en: "Send reset link" },
  ettOgonblick: { sv: "Ett ögonblick", en: "One moment" },
  eller: { sv: "eller", en: "or" },
  google: { sv: "Fortsätt med Google", en: "Continue with Google" },
  microsoft: { sv: "Fortsätt med Microsoft", en: "Continue with Microsoft" },
  tillbaka: { sv: "Tillbaka till inloggningen", en: "Back to sign-in" },
  inteKonto: { sv: "Inget konto än?", en: "No account yet?" },
  harKonto: { sv: "Har ni redan ett konto?", en: "Already have an account?" },
  seForst: { sv: "Vill ni se agenterna först?", en: "Want to see the agents first?" },
  oppnaDemon: { sv: "Öppna demon", en: "Open the demo" }
} satisfies Record<string, Tvasprakig>;

const ORDNING: readonly Inloggningsfalt[] = ["namn", "epost", "losenord", "kod"];

export function Inloggning({
  tema,
  atgarder,
  oauth = { google: false, microsoft: false },
  nasta = "/dashboard",
  mode,
  error,
  code,
  demo = "/demo",
  startsida = "/",
  start
}: Readonly<{
  tema: Tema;
  atgarder: Inloggningsatgarder;
  /** Vilka SSO-leverantörer som är konfigurerade i miljön (SK-027). */
  oauth?: { google: boolean; microsoft: boolean };
  /** `?next=`. Servern prövar att den är en egen sökväg (`sakerNasta`, SK-028). */
  nasta?: string;
  /** `?mode=`: `signup` öppnar Skapa konto. */
  mode?: string | null;
  /** `?error=` och `?code=` (SK-135). */
  error?: string | null;
  code?: string | null;
  demo?: string;
  startsida?: string;
  start?: Inloggningsstart;
}>) {
  const { text } = useLocale();
  const [lage, setLage] = useState<Inloggningslage>(start?.lage ?? lageUrAdress(mode));
  const [namn, setNamn] = useState(start?.namn ?? "");
  const [epost, setEpost] = useState(start?.epost ?? "");
  const [losenord, setLosenord] = useState("");
  const [visaLosenord, setVisaLosenord] = useState(false);
  // Kodsteget: lösenordet stämde och kontot har tvåstegsverifiering. Adress och
  // lösenord står kvar i minnet och skickas om tillsammans med koden (SK-134).
  const [tvasteg, setTvasteg] = useState(start?.tvasteg ?? false);
  const [kod, setKod] = useState("");
  const [faltfel, setFaltfel] = useState<Faltfel<Inloggningsfalt>>(() =>
    start?.faltfel
      ? start.tvasteg
        ? valideraKod("")
        : valideraInloggning(start.lage ?? lageUrAdress(mode), { namn: start.namn ?? "", epost: start.epost ?? "", losenord: "" })
      : {}
  );
  const [fel, setFel] = useState<Tvasprakig | null>(start?.fel ?? adressbesked(error, code));
  const [besked, setBesked] = useState<Tvasprakig | null>(start?.besked ?? null);
  const [pagar, startTransition] = useTransition();
  const upptagen = pagar || Boolean(start?.upptagen);
  const yta = useRef<HTMLFormElement>(null);

  const fokusera = (falt: Inloggningsfalt) =>
    window.setTimeout(() => yta.current?.querySelector<HTMLInputElement>(`[data-falt="${falt}"] input`)?.focus(), 0);

  // Kodsteget får fokus direkt, också när det är startläget.
  useEffect(() => {
    if (tvasteg) fokusera("kod");
  }, [tvasteg]);

  function bytLage(nytt: Inloggningslage) {
    setLage(nytt);
    setFel(null);
    setBesked(null);
    setFaltfel({});
    setTvasteg(false);
    setKod("");
  }

  /** Sätter värdet och släcker fältets fel i samma tag. */
  const andra = (falt: Inloggningsfalt, satt: (v: string) => void) => (v: string) => {
    satt(v);
    if (faltfel[falt]) setFaltfel(({ [falt]: _borta, ...kvar }) => kvar);
  };

  function skicka(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (upptagen) return;
    setFel(null);
    setBesked(null);

    if (tvasteg) {
      const kodfel = valideraKod(kod);
      setFaltfel(kodfel);
      if (kodfel.kod) return void fokusera("kod");
      startTransition(async () => {
        const svar = await atgarder.loggaIn(epost.trim(), losenord, nasta, kod.trim());
        if (svar.success && svar.url) return atgarder.oppna(svar.url);
        if (!svar.success) {
          setKod("");
          setFel(svarsfel(svar, KONTOTEXT.inloggningFel));
          fokusera("kod");
        }
      });
      return;
    }

    const nya = valideraInloggning(lage, { namn, epost, losenord });
    setFaltfel(nya);
    const forsta = forstaFel(nya, ORDNING);
    if (forsta) return void fokusera(forsta);

    startTransition(async () => {
      if (lage === "reset") {
        const svar = await atgarder.begarAterstallning(epost.trim());
        if (svar.success) setBesked(ordagrant(svar.message, KONTOTEXT.aterstallSkickad));
        else setFel(svarsfel(svar, KONTOTEXT.nagotFel));
        return;
      }
      if (lage === "signup") {
        const svar = await atgarder.skapaKonto(epost.trim(), losenord, namn.trim());
        if (svar.success && svar.url) atgarder.oppna(svar.url);
        else if (!svar.success) setFel(ordagrant(svar.error, KONTOTEXT.nagotFel));
        return;
      }
      const svar = await atgarder.loggaIn(epost.trim(), losenord, nasta);
      if (svar.success && svar.url) return atgarder.oppna(svar.url);
      if (kraverKod(svar)) {
        setTvasteg(true);
        return;
      }
      if (!svar.success) setFel(svarsfel(svar, KONTOTEXT.inloggningFel));
    });
  }

  function medLeverantor(leverantor: "google" | "azure") {
    if (upptagen) return;
    setFel(null);
    setBesked(null);
    startTransition(async () => {
      const svar = await atgarder.oauth(leverantor, nasta);
      if (svar.success && svar.url) {
        // Klienten navigerar själv: en omdirigering på servern hade hamnat i en
        // fetch utan webbläsare att samtycka i.
        (atgarder.oppnaLeverantor ?? ((url: string) => window.location.assign(url)))(svar.url);
        return;
      }
      setFel(ordagrant(svar.error, KONTOTEXT.oauthFel));
    });
  }

  const status = (falt: Inloggningsfalt) => (faltfel[falt] ? { type: "error" as const, message: text(faltfel[falt]!) } : undefined);
  const lagestext = tvasteg ? T.textTva : lage === "signup" ? T.textSkapa : lage === "reset" ? T.textAterstall : T.textLoggaIn;
  const knapp = upptagen
    ? T.ettOgonblick
    : tvasteg
      ? T.verifiera
      : lage === "signup"
        ? T.skapaKonto
        : lage === "reset"
          ? T.skickaAterstall
          : T.loggaIn;
  const leverantorer = (
    [
      ["google", T.google, oauth.google],
      ["azure", T.microsoft, oauth.microsoft]
    ] as const
  ).filter(([, , pa]) => pa);
  const rubrik =
    lage === "login" && !tvasteg ? (
      <>
        <span className="block">{text(T.valkommen)}</span>
        {/* Det markerade ordet i railens ockra, utan kursiv (INV-UI-001). */}
        <span className="block text-rail-ochre">{text(T.tillbakaOrd)}</span>
      </>
    ) : (
      text(tvasteg ? T.tvaRubrik : lage === "signup" ? T.skapaKonto : T.aterstall)
    );
  const lanklik = "rounded-[6px] font-medium text-ink underline underline-offset-4 hover:text-warning";

  return (
    <KontoRam tema={tema} startsida={startsida} foto={{ rubrik, kredit: text(T.fotoKredit) }}>
      <form ref={yta} onSubmit={skicka} noValidate className="flex flex-col gap-6">
        {/* Flikarna döljs i återställningen och i kodsteget: de är sidospår, och vägen tillbaka står under knappen. */}
        {lage === "reset" || tvasteg ? null : (
          <SegmentedControl value={lage} onChange={(v) => bytLage(v as Inloggningslage)} label={text(T.lagen)} layout="fill" isDisabled={upptagen}>
            <SegmentedControlItem value="login" label={text(T.loggaIn)} />
            <SegmentedControlItem value="signup" label={text(T.skapaKonto)} />
          </SegmentedControl>
        )}

        <Text color="secondary">{text(lagestext)}</Text>

        {tvasteg ? (
          <div data-falt="kod">
            <TextInput
              label={text(T.kod)}
              value={kod}
              onChange={andra("kod", setKod)}
              description={text(T.kodHint)}
              placeholder="123456"
              autoComplete="one-time-code"
              inputMode="numeric"
              size="lg"
              width="100%"
              status={status("kod")}
            />
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {lage === "signup" ? (
              <div data-falt="namn">
                <TextInput
                  label={text(T.namn)}
                  value={namn}
                  onChange={andra("namn", setNamn)}
                  placeholder={text(T.dittNamn)}
                  autoComplete="name"
                  size="lg"
                  width="100%"
                  status={status("namn")}
                />
              </div>
            ) : null}
            <div data-falt="epost">
              <TextInput
                label={text(T.epost)}
                type="email"
                value={epost}
                onChange={andra("epost", setEpost)}
                placeholder={text(T.epostExempel)}
                autoComplete="email"
                inputMode="email"
                autoCapitalize="none"
                size="lg"
                width="100%"
                status={status("epost")}
              />
            </div>
            {lage === "reset" ? null : (
              <div data-falt="losenord" className="flex flex-col gap-2">
                <TextInput
                  label={text(T.losenord)}
                  type={visaLosenord ? "text" : "password"}
                  value={losenord}
                  onChange={andra("losenord", setLosenord)}
                  description={lage === "signup" ? text(T.losenordHint) : undefined}
                  autoComplete={lage === "signup" ? "new-password" : "current-password"}
                  autoCapitalize="none"
                  hasAutoCorrect={false}
                  hasSpellCheck={false}
                  size="lg"
                  width="100%"
                  status={status("losenord")}
                />
                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                  <CheckboxInput label={text(T.visaLosenord)} value={visaLosenord} onChange={setVisaLosenord} size="sm" />
                  {lage === "login" ? (
                    <button type="button" onClick={() => bytLage("reset")} className={`text-[0.875rem] text-ink-muted ${lanklik}`}>
                      {text(T.glomt)}
                    </button>
                  ) : null}
                </div>
              </div>
            )}
          </div>
        )}

        <div className="flex flex-col">
          {/* Utfallet och felet sägs i en region som finns hela tiden och bara byter text (SK-133). Tom har den ingen höjd. */}
          <p role="status" className={`break-words text-[0.9375rem] font-medium ${fel ? "mb-4 text-danger" : besked ? "mb-4 text-moss" : ""}`}>
            {fel ? text(fel) : besked ? text(besked) : ""}
          </p>
          <Button type="submit" variant="primary" size="lg" width="100%" label={text(knapp)} isLoading={upptagen} />
        </div>

        {lage !== "reset" && !tvasteg && leverantorer.length > 0 ? (
          <>
            <div className="flex items-center gap-4" aria-hidden>
              <span className="h-px flex-1 bg-ink/[0.12]" />
              <span className="text-[0.8125rem] text-ink-muted">{text(T.eller)}</span>
              <span className="h-px flex-1 bg-ink/[0.12]" />
            </div>
            <div className="flex flex-col gap-3">
              {leverantorer.map(([leverantor, etikett]) => (
                <Button
                  key={leverantor}
                  variant="secondary"
                  size="lg"
                  width="100%"
                  label={text(etikett)}
                  isDisabled={upptagen}
                  onClick={() => medLeverantor(leverantor)}
                />
              ))}
            </div>
          </>
        ) : null}

        <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-5 text-[0.875rem] text-ink-muted">
          {lage === "reset" || tvasteg ? (
            <button type="button" onClick={() => bytLage("login")} className={`self-start ${lanklik}`}>
              {text(T.tillbaka)}
            </button>
          ) : (
            <p>
              {text(lage === "login" ? T.inteKonto : T.harKonto)}{" "}
              <button type="button" onClick={() => bytLage(lage === "login" ? "signup" : "login")} className={lanklik}>
                {text(lage === "login" ? T.skapaKonto : T.loggaIn)}
              </button>
            </p>
          )}
          <p>
            {text(T.seForst)}{" "}
            <Link href={demo} type="inherit">
              {text(T.oppnaDemon)}
            </Link>
          </p>
        </div>
      </form>
    </KontoRam>
  );
}
