"use client";

import { useRef, useState, useTransition } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { KontoRam } from "@/components/crm/app/konto/KontoRam";
import {
  KONTOTEXT,
  forstaFel,
  ordagrant,
  valideraNyttLosenord,
  type Faltfel,
  type Kontosvar,
  type Losenordsfalt,
  type Text as Tvasprakig
} from "@/lib/crm/inloggning";
import { useLocale } from "@/lib/i18n";
import type { Tema } from "@/lib/tema";

/**
 * Återställningen i CRM:ets form (steg 5.17, SK-035, SK-036, SK-137).
 *
 * Facit för beteendet är dagens `components/auth/ResetPasswordForm.tsx` och
 * `app/auth/reset/page.tsx`. Sidan prövar länken INNAN formuläret visas och ger
 * komponenten `giltig`: en död länk (utgången, förbrukad eller aldrig riktig) visar
 * beskedet och vägen till inloggningen i stället för ett formulär som hade fallit
 * först vid sparningen. Utan `token` byter en inloggad användare lösenord på sin
 * session (SK-036), och en utloggad får samma besked som för en död länk.
 *
 * `spara` är `updatePassword(losenord, token)` och `vidare` det som händer efter
 * ett bytt lösenord (i dag `router.push("/dashboard")`). Formen är skalets: ett
 * blad på den marinblå tvätten (`KontoRam`), rubriken i Fraunces, Astryx fält och
 * felen vid fälten.
 */

/** Startläget, för förhandsvisningen. Växlingens sida sätter inget här. */
export type Aterstallningsstart = {
  faltfel?: Faltfel<Losenordsfalt>;
  fel?: Tvasprakig;
  besked?: Tvasprakig;
  upptagen?: boolean;
};

const T = {
  rubrik: { sv: "Nytt lösenord", en: "New password" },
  ingress: { sv: "Välj ett nytt lösenord. Du loggas in direkt efteråt.", en: "Choose a new password. You will be signed in right after." },
  losenord: { sv: "Nytt lösenord", en: "New password" },
  losenordHint: { sv: "Minst 8 tecken.", en: "At least 8 characters." },
  upprepa: { sv: "Upprepa lösenordet", en: "Repeat the password" },
  upprepaHint: {
    sv: "Länken går bara att använda en gång, så skriv lösenordet två gånger.",
    en: "The link can only be used once, so type the password twice."
  },
  spara: { sv: "Spara lösenordet", en: "Save password" },
  sparar: { sv: "Sparar…", en: "Saving…" },
  ogiltigRubrik: { sv: "Länken gäller inte längre", en: "This link is no longer valid" },
  ogiltigText: {
    sv: "Återställningslänkar går ut efter en timme, och de kan bara användas en gång. Begär en ny via Glömt lösenordet? på inloggningssidan.",
    en: "Reset links expire after one hour and can only be used once. Request a new one via Forgot your password? on the sign-in page."
  },
  tillInloggningen: { sv: "Till inloggningen", en: "To the sign-in page" }
} satisfies Record<string, Tvasprakig>;

const ORDNING: readonly Losenordsfalt[] = ["losenord", "upprepa"];

export function Aterstallning({
  tema,
  giltig,
  token,
  spara,
  vidare,
  inloggningen = "/login",
  startsida = "/",
  start
}: Readonly<{
  tema: Tema;
  /** Länken prövad på servern (eller, utan token, en inloggad session). */
  giltig: boolean;
  token?: string;
  spara: (losenord: string, token?: string) => Promise<Kontosvar>;
  /** Efter ett bytt lösenord. */
  vidare: () => void;
  inloggningen?: string;
  startsida?: string;
  start?: Aterstallningsstart;
}>) {
  const { text } = useLocale();
  const [losenord, setLosenord] = useState("");
  const [upprepa, setUpprepa] = useState("");
  const [faltfel, setFaltfel] = useState<Faltfel<Losenordsfalt>>(start?.faltfel ?? {});
  const [fel, setFel] = useState<Tvasprakig | null>(start?.fel ?? null);
  const [besked, setBesked] = useState<Tvasprakig | null>(start?.besked ?? null);
  const [pagar, startTransition] = useTransition();
  const upptagen = pagar || Boolean(start?.upptagen);
  const yta = useRef<HTMLFormElement>(null);

  const andra = (falt: Losenordsfalt, satt: (v: string) => void) => (v: string) => {
    satt(v);
    if (faltfel[falt]) setFaltfel(({ [falt]: _borta, ...kvar }) => kvar);
  };

  function skicka(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (upptagen || besked) return;
    setFel(null);
    const nya = valideraNyttLosenord(losenord, upprepa);
    setFaltfel(nya);
    const forsta = forstaFel(nya, ORDNING);
    if (forsta) {
      yta.current?.querySelector<HTMLInputElement>(`[data-falt="${forsta}"] input`)?.focus();
      return;
    }
    startTransition(async () => {
      const svar = await spara(losenord, token);
      if (!svar.success) {
        setFel(ordagrant(svar.error, KONTOTEXT.bytFel));
        return;
      }
      setBesked(ordagrant(svar.message, KONTOTEXT.bytt));
      vidare();
    });
  }

  if (!giltig) {
    return (
      <KontoRam tema={tema} startsida={startsida}>
        <div className="flex flex-col gap-4">
          <Heading level={1}>{text(T.ogiltigRubrik)}</Heading>
          <Text color="secondary">{text(T.ogiltigText)}</Text>
          <div className="pt-2">
            <Button variant="primary" size="lg" href={inloggningen} label={text(T.tillInloggningen)} />
          </div>
        </div>
      </KontoRam>
    );
  }

  const status = (falt: Losenordsfalt) => (faltfel[falt] ? { type: "error" as const, message: text(faltfel[falt]!) } : undefined);

  return (
    <KontoRam tema={tema} startsida={startsida}>
      <form ref={yta} onSubmit={skicka} noValidate className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Heading level={1}>{text(T.rubrik)}</Heading>
          <Text color="secondary">{text(T.ingress)}</Text>
        </div>
        <div className="flex flex-col gap-4">
          <div data-falt="losenord">
            <TextInput
              label={text(T.losenord)}
              type="password"
              value={losenord}
              onChange={andra("losenord", setLosenord)}
              description={text(T.losenordHint)}
              autoComplete="new-password"
              size="lg"
              width="100%"
              isDisabled={Boolean(besked)}
              status={status("losenord")}
            />
          </div>
          <div data-falt="upprepa">
            <TextInput
              label={text(T.upprepa)}
              type="password"
              value={upprepa}
              onChange={andra("upprepa", setUpprepa)}
              description={text(T.upprepaHint)}
              autoComplete="new-password"
              size="lg"
              width="100%"
              isDisabled={Boolean(besked)}
              status={status("upprepa")}
            />
          </div>
        </div>
        <div className="flex flex-col">
          {/* Utfallet och felet i en region som finns hela tiden; tom har den ingen höjd. */}
          <p role="status" className={`break-words text-[0.9375rem] font-medium ${fel ? "mb-4 text-danger" : besked ? "mb-4 text-moss" : ""}`}>
            {fel ? text(fel) : besked ? text(besked) : ""}
          </p>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            width="100%"
            label={text(upptagen ? T.sparar : T.spara)}
            isLoading={upptagen}
            isDisabled={Boolean(besked)}
          />
        </div>
      </form>
    </KontoRam>
  );
}
