"use client";

/**
 * Kundens gränssnitt på kundens sida i Snajp CRM (steg 6.1, punkt X-13): dagens arbetsyta
 * eller Snajp CRM, per arbetsyta, utan deploy och utan att andra kunder påverkas. Samma
 * server actions som dagens växel i Admin › kunden (lib/actions/yta.ts:
 * `hamtaYta`, `sattYta`), och samma form som tilläggen bredvid: en växel som sparar direkt
 * och läser tillbaka det databasen skrev.
 *
 * Med CRM_FOR_KUNDER av svarar `hamtaYta` `avstangd`, och kortet ritas inte alls: läget
 * gör ingenting förrän flaggan är på. Grinden sitter i varje action (`getPlatformAdmin`)
 * och i databasfunktionerna ur migration 169, inte här.
 */
import { useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Switch } from "@astryxdesign/core/Switch";
import { Panelkort } from "@/components/crm/app/kit";
import { Radskelett } from "@/components/crm/app/oversiktdelar";
import type { Ytafel, Ytalage } from "@/lib/actions/yta";
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { useLocale, type Localized } from "@/lib/i18n";
import type { Yta } from "@/lib/vaxling";

/** Serverns felkoder (lib/actions/yta.ts) på båda språken. `avstangd` ritar inget kort. */
const YTAFEL: Record<Exclude<Ytafel, "avstangd">, Localized> = {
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

export function Ytakort({ id, kalla }: Readonly<{ id: string; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [lage, setLage] = useState<Ytalage | null>(null);
  const [yta, setYta] = useState<Yta>("klassisk");
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<Ytafel | null>(null);
  const [kvitto, setKvitto] = useState<string | null>(null);

  useEffect(() => {
    let avbruten = false;
    setLage(null);
    kalla
      .hamtaYta(id)
      .then((svar) => {
        if (avbruten) return;
        setLage(svar);
        setYta(svar.yta ?? "klassisk");
        setFel(svar.fel ?? null);
      })
      .catch(() => {
        if (avbruten) return;
        setLage({ fel: "okant" });
        setFel("okant");
      });
    return () => {
      avbruten = true;
    };
  }, [id, kalla]);

  // Flaggan av i miljön: växlingen finns inte, och kortet står inte här.
  if (lage?.fel === "avstangd") return null;

  async function vaxla(pa: boolean) {
    if (sparar || !lage?.yta) return;
    const fore = yta;
    const nytt: Yta = pa ? "crm" : "klassisk";
    setYta(nytt);
    setSparar(true);
    setFel(null);
    setKvitto(null);
    const svar = await kalla.sattYta(id, nytt).catch((): Ytalage => ({ fel: "okant" }));
    setSparar(false);
    if (!svar.yta) {
      // En växel som står kvar påslagen efter ett misslyckat anrop vore en lögn om var kunden är.
      setYta(fore);
      setFel(svar.fel && svar.fel !== "avstangd" ? svar.fel : "okant");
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

  const lasbar = Boolean(lage?.yta);

  return (
    <Panelkort
      id="kund-granssnitt"
      titel={text({ sv: "Gränssnitt", en: "Interface" })}
      fot={text({ sv: "Växeln sparar direkt och går åt båda hållen. Andra kunder påverkas inte.", en: "The switch saves right away and works both ways. Other customers are not affected." })}
    >
      <div className="flex flex-col gap-3">
        {fel && fel !== "avstangd" ? (
          <Banner
            status={fel === "migrationSaknas" ? "warning" : "error"}
            container="card"
            title={text({ sv: "Det gick inte", en: "That did not work" })}
            description={text(YTAFEL[fel])}
          />
        ) : null}
        {!lage ? (
          <Radskelett antal={1} />
        ) : (
          <Switch
            label={text({ sv: "Snajp CRM som arbetsyta", en: "Snajp CRM as the workspace" })}
            description={text({
              sv: "Påslaget leder inloggningen, onboardingen och dagens adresser till det nya gränssnittet. Avslaget är kunden i dagens arbetsyta.",
              en: "When on, sign-in, onboarding and today's addresses lead to the new interface. When off, the customer is in today's workspace."
            })}
            value={yta === "crm"}
            onChange={(v) => void vaxla(v)}
            isLoading={sparar}
            isDisabled={!lasbar}
            disabledMessage={!lasbar ? text({ sv: "Läget gick inte att läsa.", en: "The mode could not be read." }) : undefined}
            labelPosition="start"
            labelSpacing="spread"
            width="100%"
          />
        )}
        {/* Utfallet sägs upp i en region som finns hela tiden och bara byter text. */}
        <p role="status" className="text-[0.8125rem] text-ink-muted">
          {kvitto && !fel ? kvitto : ""}
        </p>
      </div>
    </Panelkort>
  );
}
