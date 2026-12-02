"use client";

import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Heading } from "@astryxdesign/core/Heading";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useLocale } from "@/lib/i18n";

/**
 * Delarna inloggningen, återställningen och onboardingen delar (steg 5.17).
 */

/** Rubriken överst i bladet: Fraunces, som sidhuvudet i skalet, och en dämpad rad under. */
export function Kontorubrik({ rubrik, rad, id }: Readonly<{ rubrik: string; rad?: string; id?: string }>) {
  return (
    <div className="flex flex-col gap-2">
      <Heading level={1} id={id} textWrap="balance">
        {rubrik}
      </Heading>
      {rad ? (
        <Text type="body" color="secondary">
          {rad}
        </Text>
      ) : null}
    </div>
  );
}

/**
 * Utfall och fel i en region som finns hela tiden och bara byter innehåll, så
 * att en skärmläsare läser beskedet när det kommer (ui-gemensamt.md § Formen).
 * Långa adresser bryts (`break-words`): ett besked kan bära användarens adress.
 */
export function Beskedsregion({ fel, besked }: Readonly<{ fel?: string | null; besked?: string | null }>) {
  return (
    <div role="status" aria-live="polite" className="break-words empty:hidden">
      {fel ? <Banner status="error" container="card" title={fel} /> : besked ? <Banner status="success" container="card" title={besked} /> : null}
    </div>
  );
}

/**
 * Ett lösenordsfält: alltid `type="password"` tills användaren själv väljer Visa,
 * med rätt `autocomplete` (`current-password` vid inloggning, `new-password` när
 * ett nytt väljs), så att lösenordshanteraren fyller i och föreslår rätt. Värdet
 * skrivs aldrig någon annanstans än i fältet.
 */
export function Losenordsfalt({
  label,
  value,
  onChange,
  autoComplete,
  description,
  fel,
  falt,
  isDisabled = false
}: Readonly<{
  label: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete: "current-password" | "new-password";
  description?: string;
  fel?: string | null;
  /** `data-falt`, så att första felet kan få fokus. */
  falt: string;
  isDisabled?: boolean;
}>) {
  const { text } = useLocale();
  const [visa, setVisa] = useState(false);
  return (
    // Visa och Dölj står i etikettraden, till höger: fältet behåller sin bredd och
    // knappen flyttar sig inte när ett fel eller en förklaring tillkommer under fältet.
    <div data-falt={falt} className="crm-konto-losenord">
      <TextInput
        type={visa ? "text" : "password"}
        label={label}
        value={value}
        onChange={(v) => onChange(v)}
        autoComplete={autoComplete}
        autoCapitalize="none"
        hasAutoCorrect={false}
        hasSpellCheck={false}
        description={description}
        status={fel ? { type: "error", message: fel } : undefined}
        isDisabled={isDisabled}
        width="100%"
        size="lg"
      />
      <span className="crm-konto-visa">
        <IconButton
          variant="ghost"
          size="sm"
          label={visa ? text({ sv: "Dölj lösenordet", en: "Hide the password" }) : text({ sv: "Visa lösenordet", en: "Show the password" })}
          tooltip={visa ? text({ sv: "Dölj", en: "Hide" }) : text({ sv: "Visa", en: "Show" })}
          icon={<Icon icon={visa ? EyeOff : Eye} size="sm" />}
          onClick={() => setVisa((v) => !v)}
          isDisabled={isDisabled}
        />
      </span>
    </div>
  );
}

/** Fokus på det första fältet med fel, i den ordning felen kom (`data-falt`). */
export function fokuseraForsta(yta: HTMLElement | null, falt: readonly string[]): void {
  const forsta = falt[0];
  if (!yta || !forsta) return;
  const el = yta.querySelector<HTMLElement>(`[data-falt="${forsta}"] input, [data-falt="${forsta}"] textarea, [data-falt="${forsta}"] [role="radio"]`);
  el?.focus({ preventScroll: true });
  el?.scrollIntoView({ block: "center" });
}
