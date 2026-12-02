"use client";

import { useRef, useState, useTransition } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Link } from "@astryxdesign/core/Link";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Beskedsregion, Kontorubrik, Losenordsfalt, UTAN_HANTERARE, fokuseraForsta, medAtgardsfel } from "@/components/crm/app/konto/delar";
import { Kontoram } from "@/components/crm/app/konto/Kontoram";
import { ATGARDSFEL, aterstallningsbesked, efterBytet, inloggningsfel, losenordsbytesfel, nyttLosenordsfel, type Text as Tvasprakig } from "@/lib/crm/inloggning";
import { useLocale } from "@/lib/i18n";
import type { requestPasswordReset, updatePassword } from "@/lib/actions/auth";
import type { Tema } from "@/lib/tema";

/**
 * Återställningen i CRM:ets form (steg 5.17, SK-034 till SK-036, SK-136, SK-137).
 * Facit för beteendet: components/auth/ResetPasswordForm.tsx, app/auth/reset/page.tsx
 * och lägesbytet i components/auth/LoginForm.tsx. Formen är ny; dagens sidor rörs inte.
 *
 * Tre delar:
 * - `BegarLank`: steg 1, adressen in och samma besked oavsett om kontot finns.
 *   Står i inloggningen (Glömt lösenordet) som i dag.
 * - `NyttLosenord`: steg 2, det nya lösenordet två gånger (minst 8 tecken).
 * - `LankenGallerInte`: länken har gått ut, är använd eller aldrig var riktig.
 *   Sidan avgör det INNAN formuläret visas, som dagens sida gör på servern.
 *
 * Åtgärderna kommer som props med dagens signaturer (lib/actions/auth.ts:
 * `requestPasswordReset`, `updatePassword`), så att växlingen är ett byte av
 * komponent. Komponenterna importerar ingen serveråtgärd och navigerar inte själva.
 * Efter ett lyckat byte står beskedet kvar med en knapp: Till arbetsytan anropar
 * `oppna("/dashboard")`, dagens mål, och växlingen (lib/vaxling.ts) leder en kund i
 * Snajp CRM vidare därifrån; säger servern att man ska logga in med det nya
 * lösenordet anropar knappen `oppna(inloggning)`. Dagens formulär går vidare direkt,
 * innan beskedet hunnit läsas.
 *
 * Kastar en åtgärd (nätet, en felsida) står `ATGARDSFEL` vid formuläret och det
 * ifyllda står kvar (`medAtgardsfel`); lösenordsfälten töms då.
 */

/** Exakt dagens signaturer (`requestPasswordReset`, `updatePassword`). */
export type BegarAtgard = typeof requestPasswordReset;
export type SparaAtgard = typeof updatePassword;

/** Steg 1 (SK-034, SK-136). `epost` delas med inloggningen, så att adressen står kvar vid bytet. */
export function BegarLank({
  begar,
  epost,
  onEpost,
  tillbaka,
  utanHanterare = false
}: Readonly<{
  begar: BegarAtgard;
  epost: string;
  onEpost: (v: string) => void;
  tillbaka: () => void;
  /** Bara förhandsvisningen: inga ifyllda eller sparade uppgifter. */
  utanHanterare?: boolean;
}>) {
  const { text } = useLocale();
  const yta = useRef<HTMLFormElement>(null);
  const [fel, setFel] = useState<Tvasprakig | null>(null);
  const [faltfel, setFaltfel] = useState<Tvasprakig | null>(null);
  const [besked, setBesked] = useState<Tvasprakig | null>(null);
  const [pagar, starta] = useTransition();

  function skicka(e: React.FormEvent) {
    e.preventDefault();
    setFel(null);
    setBesked(null);
    const f = inloggningsfel({ lage: "reset", namn: "", epost, losenord: "" });
    setFaltfel(f.epost ?? null);
    if (f.epost) {
      fokuseraForsta(yta.current, ["epost"]);
      return;
    }
    starta(() =>
      medAtgardsfel(async () => {
        const svar = await begar(epost.trim());
        if (svar.success) setBesked(aterstallningsbesked(svar));
        else setFel(aterstallningsbesked(svar));
      }, () => setFel(ATGARDSFEL))
    );
  }

  return (
    <form ref={yta} onSubmit={skicka} noValidate autoComplete={utanHanterare ? "off" : undefined} className="flex flex-col gap-6">
      <Kontorubrik
        rubrik={text({ sv: "Återställ lösenordet", en: "Reset your password" })}
        rad={text({
          sv: "Skriv adressen du registrerade dig med, så skickar vi en länk som låter dig välja ett nytt lösenord.",
          en: "Enter the address you signed up with, and we will send a link that lets you choose a new password."
        })}
      />
      <div data-falt="epost">
        <TextInput
          type="email"
          label={text({ sv: "E-post", en: "Email" })}
          value={epost}
          onChange={(v) => {
            onEpost(v);
            setFaltfel(null);
          }}
          placeholder={text({ sv: "du@bolag.se", en: "you@company.com" })}
          autoComplete={utanHanterare ? "off" : "email"}
          {...(utanHanterare ? UTAN_HANTERARE : {})}
          inputMode="email"
          autoCapitalize="none"
          hasAutoCorrect={false}
          hasSpellCheck={false}
          status={faltfel ? { type: "error", message: text(faltfel) } : undefined}
          isDisabled={pagar}
          width="100%"
          size="lg"
        />
      </div>
      <Beskedsregion fel={fel ? text(fel) : null} besked={besked ? text(besked) : null} />
      <Button type="submit" variant="primary" size="lg" width="100%" label={pagar ? text({ sv: "Ett ögonblick", en: "One moment" }) : text({ sv: "Skicka återställningslänk", en: "Send reset link" })} isLoading={pagar} />
      <div className="border-t border-ink/[0.08] pt-4">
        <Link onClick={tillbaka} isDisabled={pagar}>
          {text({ sv: "Tillbaka till inloggningen", en: "Back to sign-in" })}
        </Link>
      </div>
    </form>
  );
}

/**
 * Steg 2 (SK-035, SK-036, SK-137): det nya lösenordet två gånger. Med `token`
 * förbrukar servern länken i samma anrop som lösenordet sätts; utan token gäller
 * den inloggade sessionen (byte inifrån appen). Upprepningen finns för att länken
 * är förbrukad när sparningen gått igenom: ett felstavat lösenord låser annars ute.
 */
export function NyttLosenord({
  token,
  spara,
  oppna,
  inloggning = "/login",
  utanHanterare = false
}: Readonly<{
  token?: string;
  spara: SparaAtgard;
  oppna: (url: string) => void;
  /** Dit knappen leder när servern säger att man ska logga in med det nya lösenordet. */
  inloggning?: string;
  /** Bara förhandsvisningen: lösenordsfälten bjuder inte in lösenordshanteraren. */
  utanHanterare?: boolean;
}>) {
  const { text } = useLocale();
  const yta = useRef<HTMLFormElement>(null);
  const [nytt, setNytt] = useState("");
  const [upprepat, setUpprepat] = useState("");
  const [faltfel, setFaltfel] = useState<Partial<Record<"nytt" | "upprepat", Tvasprakig>>>({});
  const [fel, setFel] = useState<Tvasprakig | null>(null);
  const [klart, setKlart] = useState<ReturnType<typeof efterBytet> | null>(null);
  const [pagar, starta] = useTransition();

  function skicka(e: React.FormEvent) {
    e.preventDefault();
    setFel(null);
    const f = nyttLosenordsfel(nytt, upprepat);
    setFaltfel(f);
    const nycklar = Object.keys(f);
    if (nycklar.length) {
      fokuseraForsta(yta.current, nycklar);
      return;
    }
    starta(() =>
      medAtgardsfel(
        async () => {
          const svar = await spara(nytt, token);
          if (!svar.success) {
            setFel(losenordsbytesfel(svar));
            return;
          }
          // Fälten töms: lösenordet ska inte ligga kvar i sidans minne efter bytet.
          setNytt("");
          setUpprepat("");
          // Beskedet står kvar; användaren går vidare med knappen.
          setKlart(efterBytet(svar));
        },
        () => {
          setNytt("");
          setUpprepat("");
          setFel(ATGARDSFEL);
        }
      )
    );
  }

  if (klart) {
    return (
      <div className="flex flex-col gap-6">
        <Kontorubrik rubrik={text({ sv: "Lösenordet är bytt", en: "Your password has been changed" })} />
        <Beskedsregion besked={text(klart.besked)} />
        {klart.mal === "inloggning" ? (
          <Button variant="primary" size="lg" width="100%" label={text({ sv: "Till inloggningen", en: "To the sign-in page" })} onClick={() => oppna(inloggning)} />
        ) : (
          <Button variant="primary" size="lg" width="100%" label={text({ sv: "Till arbetsytan", en: "To the workspace" })} onClick={() => oppna("/dashboard")} />
        )}
      </div>
    );
  }

  return (
    <form ref={yta} onSubmit={skicka} noValidate autoComplete={utanHanterare ? "off" : undefined} className="flex flex-col gap-6">
      <Kontorubrik
        rubrik={text({ sv: "Nytt lösenord", en: "New password" })}
        rad={text({ sv: "Välj ett nytt lösenord. Du loggas in direkt efteråt.", en: "Choose a new password. You will be signed in right after." })}
      />
      <Losenordsfalt
        falt="nytt"
        label={text({ sv: "Nytt lösenord", en: "New password" })}
        description={text({ sv: "Minst 8 tecken.", en: "At least 8 characters." })}
        value={nytt}
        onChange={(v) => {
          setNytt(v);
          setFaltfel((x) => ({ ...x, nytt: undefined }));
        }}
        autoComplete="new-password"
        fel={faltfel.nytt ? text(faltfel.nytt) : null}
        isDisabled={pagar}
        utanLosenordshanterare={utanHanterare}
      />
      <Losenordsfalt
        falt="upprepat"
        label={text({ sv: "Upprepa lösenordet", en: "Repeat the password" })}
        value={upprepat}
        onChange={(v) => {
          setUpprepat(v);
          setFaltfel((x) => ({ ...x, upprepat: undefined }));
        }}
        autoComplete="new-password"
        fel={faltfel.upprepat ? text(faltfel.upprepat) : null}
        isDisabled={pagar}
        utanLosenordshanterare={utanHanterare}
      />
      <Beskedsregion fel={fel ? text(fel) : null} />
      <Button type="submit" variant="primary" size="lg" width="100%" label={pagar ? text({ sv: "Sparar", en: "Saving" }) : text({ sv: "Spara lösenordet", en: "Save password" })} isLoading={pagar} />
    </form>
  );
}

/** Länken gäller inte längre (SK-035, SK-137): visas i stället för formuläret. */
export function LankenGallerInte({ inloggning = "/login" }: Readonly<{ inloggning?: string }>) {
  const { text } = useLocale();
  return (
    <div className="flex flex-col gap-6">
      <Kontorubrik
        rubrik={text({ sv: "Länken gäller inte längre", en: "This link is no longer valid" })}
        rad={text({
          sv: "Återställningslänkar går ut efter en timme, och de kan bara användas en gång. Begär en ny via Glömt lösenordet på inloggningssidan.",
          en: "Reset links expire after one hour and can only be used once. Request a new one via Forgot your password on the sign-in page."
        })}
      />
      <Button variant="primary" size="lg" width="100%" label={text({ sv: "Till inloggningen", en: "To the sign-in page" })} href={inloggning} />
    </div>
  );
}

/**
 * Hela sidan, som dagens /auth/reset: med en giltig länk (eller inloggad utan
 * länk) formuläret, annars beskedet om länken. `giltig` avgörs av sidan på servern.
 */
export function Aterstallning({
  tema,
  token,
  giltig,
  spara,
  oppna,
  inloggning = "/login",
  forhandsvisning = false
}: Readonly<{
  tema: Tema;
  token?: string;
  giltig: boolean;
  spara: SparaAtgard;
  oppna: (url: string) => void;
  inloggning?: string;
  /** Bara förhandsvisningen: märkningen överst och inga sparade lösenord. */
  forhandsvisning?: boolean;
}>) {
  return (
    <Kontoram tema={tema} forhandsvisning={forhandsvisning}>
      {giltig ? <NyttLosenord token={token} spara={spara} oppna={oppna} inloggning={inloggning} utanHanterare={forhandsvisning} /> : <LankenGallerInte inloggning={inloggning} />}
    </Kontoram>
  );
}
