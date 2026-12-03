"use client";

import { useState } from "react";

import { Vaxel } from "@/components/settings/Vaxel";
import { Sektion } from "@/components/ui";
import { sattYta, type Ytafel } from "@/lib/actions/yta";
import { useLocale, type Localized } from "@/lib/i18n";
import type { Yta } from "@/lib/vaxling";

/** Serverns felkoder (lib/actions/yta.ts) på båda språken. */
const YTAFEL: Record<Ytafel, Localized> = {
  avstangd: {
    sv: "Växlingen till Snajp CRM är avstängd i den här miljön (CRM_FOR_KUNDER).",
    en: "Switching to Snajp CRM is turned off in this environment (CRM_FOR_KUNDER)."
  },
  behorighet: {
    sv: "Bara plattformsadmin kan se eller ändra läget.",
    en: "Only a platform admin can see or change the mode."
  },
  okantLage: {
    sv: "Läget är okänt. Det kan bara vara Snajp CRM eller dagens arbetsyta.",
    en: "The mode is unknown. It can only be Snajp CRM or today's workspace."
  },
  migrationSaknas: {
    sv: "Läget kan inte läsas eller sparas: databasfunktionerna från migration 169 finns inte i den här miljön.",
    en: "The mode cannot be read or saved: the database functions from migration 169 do not exist in this environment."
  },
  saknas: {
    sv: "Kunden har ingen arbetsyta kopplad till sig, eller så saknas behörighet.",
    en: "The customer has no workspace linked to it, or permission is missing."
  },
  okant: {
    sv: "Läget kunde inte sparas.",
    en: "The mode could not be saved."
  }
};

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
}: Readonly<{ tenantId: string; initial: Yta; lasfel?: Ytafel }>) {
  const { text } = useLocale();
  const [yta, setYta] = useState<Yta>(initial);
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<Ytafel | null>(lasfel ?? null);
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
      setFel(svar.fel ?? "okant");
      return;
    }
    setYta(svar.yta);
    setKvitto(
      svar.yta === "crm"
        ? text({ sv: "Kunden möter Snajp CRM nästa gång kunden öppnar en sida i arbetsytan.", en: "The customer meets Snajp CRM the next time they open a page in the workspace." })
        : text({
            sv: "Kunden är tillbaka i dagens arbetsyta när kunden laddar om sidan eller loggar in igen. Till dess kan kunden fortsätta klicka i Snajp CRM.",
            en: "The customer is back in today's workspace when they reload the page or sign in again. Until then they can keep clicking in Snajp CRM."
          })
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
      {/* Utfallet, kvittot eller felet, sägs upp i en region som finns hela tiden och
          bara byter text, så att en skärmläsare hör beskedet efter sparningen. */}
      <p
        role="status"
        className={`max-w-[70ch] break-words text-[0.9375rem] ${fel ? "mt-5 text-danger" : kvitto ? "mt-5 text-moss" : ""}`}
      >
        {fel ? text(YTAFEL[fel]) : (kvitto ?? "")}
      </p>
    </Sektion>
  );
}
