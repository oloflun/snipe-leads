"use client";

import { useState } from "react";

import { Vaxel } from "@/components/settings/Vaxel";
import { Sektion } from "@/components/ui";
import { sattYta } from "@/lib/actions/yta";
import { useLocale } from "@/lib/i18n";
import type { Yta } from "@/lib/vaxling";

/**
 * Kundens gränssnitt: dagens arbetsyta eller Snajp CRM (steg 6.1, punkt X-13).
 *
 * Renderas bara när CRM_FOR_KUNDER=1 (app/admin/kunder/[id]/page.tsx), så att main
 * med flaggan av ser ut exakt som i dag. Samma form som Tillaggsvaljare: en växel
 * som sparar direkt och säger vad som hände, och som läser tillbaka det databasen
 * skrev. Växeln går åt båda hållen, så att en kund som fastnar i det nya kan
 * flyttas tillbaka utan att andra påverkas.
 */
export function Ytavaljare({
  tenantId,
  initial,
  lasfel
}: Readonly<{ tenantId: string; initial: Yta; lasfel?: string }>) {
  const { text } = useLocale();
  const [yta, setYta] = useState<Yta>(initial);
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<string | null>(lasfel ?? null);
  const [kvitto, setKvitto] = useState<string | null>(null);

  async function vaxla(pa: boolean) {
    if (sparar) return;
    const fore = yta;
    const nytt: Yta = pa ? "crm" : "klassisk";
    setYta(nytt);
    setSparar(true);
    setFel(null);
    setKvitto(null);
    const svar = await sattYta(tenantId, nytt);
    setSparar(false);
    if (!svar.yta) {
      setYta(fore);
      setFel(svar.error ?? text({ sv: "Läget kunde inte sparas.", en: "The mode could not be saved." }));
      return;
    }
    setYta(svar.yta);
    setKvitto(
      svar.yta === "crm"
        ? text({ sv: "Kunden möter Snajp CRM vid nästa sidladdning.", en: "The customer meets Snajp CRM on the next page load." })
        : text({ sv: "Kunden är tillbaka i dagens arbetsyta vid nästa sidladdning.", en: "The customer is back in today's workspace on the next page load." })
    );
  }

  const etikett = text({ sv: "Snajp CRM som arbetsyta", en: "Snajp CRM as the workspace" });

  return (
    <Sektion title={text({ sv: "Gränssnitt", en: "Interface" })}>
      <div className="border-y border-ink/15 py-5">
        <Vaxel
          etikett={sparar ? `${etikett} (${text({ sv: "sparar…", en: "saving…" })})` : etikett}
          beskrivning={text({
            sv: "Påslaget leder inloggningen, onboardingen och dagens adresser till det nya gränssnittet. Avslaget är kunden i dagens arbetsyta.",
            en: "When on, sign-in, onboarding and today's addresses lead to the new interface. When off, the customer is in today's workspace."
          })}
          pa={yta === "crm"}
          onChange={(nytt) => void vaxla(nytt)}
        />
      </div>
      {fel ? (
        <p role="alert" className="mt-5 max-w-[70ch] break-words text-[0.9375rem] text-danger">
          {fel}
        </p>
      ) : null}
      {kvitto && !fel ? (
        <p role="status" className="mt-5 text-[0.9375rem] text-moss">
          {kvitto}
        </p>
      ) : null}
    </Sektion>
  );
}
