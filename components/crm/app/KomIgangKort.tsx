"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Text } from "@astryxdesign/core/Text";
import { Panelkort, type Skrivratt } from "@/components/crm/app/kit";
import { skanningsfel, vard } from "@/components/settings/WebbplatsForslag";
import { SKANNING_POLL_MS, kb, type Forslagslage } from "@/lib/crm/foretaget";
import { sektionsvag } from "@/lib/crm/installningar";
import { egnaArtiklar, komIgangSteg, skanningsrader, stegHref, type Komigangssteg } from "@/lib/crm/komigang";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Kom igång på översikten `/crm` (steg 5.12, OV-044, OV-045, OV-047, SU-190, SU-126).
 * Facit för beteendet: components/dashboard/KomIgang.tsx. Översikten avgör när
 * kortet visas (lib/crm/komigang.ts: `visaKomIgang`); kortet visar stegen för
 * arbetsytans produkter, i facits ordning, och leder till CRM:ets egna vyer.
 *
 * Utöver facit står kunskapsbasens läge på sitt steg (SU-126: "Tom." eller
 * "N dokument"), och steget bockas av när kundens egna artiklar finns. De övriga
 * stegen har ingen källa som säger att de är gjorda: kortet försvinner i stället
 * vid första körningen, som i dag.
 *
 * Läsrollen och kundbesöket ändrar ingenting: stegen står då som en beskrivning,
 * knapparna är spöken som leder till vyn att läsa (Kör Iris blir Körningarna), och
 * skälet står i ingressen och i skalets banderoll.
 * Ingen egen skrivning (inget "dölj kortet"), som facit.
 */

type Steg = { rubrik: Localized; text: Localized; knapp: Localized };

const STEG: Record<Komigangssteg, Steg> = {
  kunskapsbas: {
    rubrik: { sv: "Fyll kunskapsbasen", en: "Fill the knowledge base" },
    text: {
      sv: "Supportagenten svarar ur kunskapsbasen. Lägg in villkor, priser och era vanligaste frågor.",
      en: "The support agent answers from the knowledge base. Add terms, prices and your most common questions."
    },
    knapp: { sv: "Kunskapsbasen", en: "Knowledge base" }
  },
  testchatt: {
    rubrik: { sv: "Prova supportagenten", en: "Try the support agent" },
    text: {
      sv: "Ställ en fråga i testchatten och se hur agenten svarar innan någon kund gör det.",
      en: "Ask a question in the test chat and see how the agent answers before a customer does."
    },
    knapp: { sv: "Testchatten", en: "Test chat" }
  },
  malgrupp: {
    rubrik: { sv: "Granska målgruppen", en: "Review the target group" },
    text: {
      sv: "Det ni skrev i uppstarten ligger som utkast. Justera branscher, orter och storlek.",
      en: "What you entered during setup is saved as a draft. Adjust industries, towns and size."
    },
    knapp: { sv: "Målgruppen", en: "Target group" }
  },
  korning: {
    rubrik: { sv: "Starta första körningen", en: "Start the first run" },
    text: {
      sv: "Iris letar bolag i målgruppen och skriver utkast. Inget skickas förrän ni själva slår på utskicken.",
      en: "Iris looks for companies in the target group and writes drafts. Nothing is sent until you switch sending on yourselves."
    },
    knapp: { sv: "Kör Iris", en: "Run Iris" }
  },
  rost: {
    rubrik: { sv: "Bestäm hur agenterna ska låta", en: "Decide how the agents should sound" },
    text: {
      sv: "Ett utkast till röstdokument finns redan. Läs igenom det och ändra tonen så att den blir er.",
      en: "A draft voice document is already there. Read it through and change the tone until it is yours."
    },
    knapp: { sv: "Rösten", en: "Voice" }
  }
};

const fyll = (mall: string, varden: Record<string, string | number>) => mall.replace(/\{(\w+)\}/g, (_, k: string) => String(varden[k] ?? ""));

/**
 * Skanningens läge och de väntande förslagen, och kunskapsbasens artiklar. Bara
 * med Support. Skanningen hämtas om var fjärde sekund medan den pågår (OV-047);
 * ett hämtningsfel visas inte här, raden utelämnas.
 */
function useKunskapsbas(aktiv: boolean) {
  const [lage, setLage] = useState<Forslagslage | null>(null);
  const [artiklar, setArtiklar] = useState<number | null>(null);

  const laddaSkanning = useCallback(async () => {
    try {
      const svar = await kb.forslag();
      setLage({ skanning: svar.skanning ?? null, forslag: svar.forslag ?? [] });
    } catch {
      setLage(null);
    }
  }, []);

  useEffect(() => {
    if (!aktiv) return;
    void laddaSkanning();
    kb.lista()
      .then((s) => setArtiklar(egnaArtiklar(s.articles ?? [])))
      .catch(() => setArtiklar(null));
  }, [aktiv, laddaSkanning]);

  const pagar = lage?.skanning?.status === "pagar";
  useEffect(() => {
    if (!aktiv || !pagar) return;
    const tid = window.setInterval(() => void laddaSkanning(), SKANNING_POLL_MS);
    return () => window.clearInterval(tid);
  }, [aktiv, pagar, laddaSkanning]);

  // När skanningen blivit klar kan förslag ha blivit artiklar: läs om antalet.
  useEffect(() => {
    if (!aktiv || pagar || !lage) return;
    kb.lista()
      .then((s) => setArtiklar(egnaArtiklar(s.articles ?? [])))
      .catch(() => undefined);
  }, [aktiv, pagar, lage]);

  return { lage, artiklar };
}

export function KomIgangKort({
  bas,
  leads,
  support,
  skriv
}: Readonly<{ bas: string; leads: boolean; support: boolean; skriv: Skrivratt }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const { lage, artiklar } = useKunskapsbas(support);
  const steg = komIgangSteg({ leads, support });
  const skanning = lage?.skanning ?? null;
  const vantande = lage?.forslag.length ?? 0;
  const sajt = skanning ? vard(skanning.webbplats) : "";
  const kbKlar = (artiklar ?? 0) > 0;
  const klara = kbKlar && support ? 1 : 0;

  return (
    <Panelkort
      id="crm-komigang"
      titel={text({ sv: "Kom igång", en: "Get started" })}
      hoger={
        klara > 0 ? (
          <Text type="supporting" color="secondary">
            {text({ sv: `${klara} av ${steg.length} klart`, en: `${klara} of ${steg.length} done` })}
          </Text>
        ) : undefined
      }
    >
      <div className="flex flex-col gap-4">
        <Text color="secondary">
          {skriv.far
            ? text({
                sv: "Arbetsytan är upplagd. De här stegen tar er till det första svaret och det första leadet.",
                en: "Your workspace is set up. These steps take you to the first reply and the first lead."
              })
            : text({
                sv: "Arbetsytan är upplagd. Stegen nedan görs av den som får ändra arbetsytan, och du kan följa dem härifrån.",
                en: "Your workspace is set up. The steps below are done by someone who can change the workspace, and you can follow them from here."
              })}
        </Text>
        <ol className="flex flex-col">
          {steg.map((s, i) => {
            const d = STEG[s];
            const klar = s === "kunskapsbas" && kbKlar;
            const granska = s === "kunskapsbas" && vantande > 0;
            const href = stegHref(s, { bas, installning: (n) => sektionsvag(bas, n), skriv: skriv.far, forslagVantar: granska });
            const rader = s === "kunskapsbas" ? skanningsrader(skanning, vantande) : [];
            // Den som inte får skriva får vägen att läsa: knappen säger vyn, inte en uppmaning.
            const knapp =
              !skriv.far && s === "korning"
                ? text({ sv: "Körningarna", en: "Runs" })
                : skriv.far && granska
                  ? text({ sv: "Granska förslagen", en: "Review the suggestions" })
                  : text(d.knapp);
            return (
              <li
                key={s}
                data-komigang-steg={s}
                data-klar={klar ? "ja" : "nej"}
                className="flex flex-col gap-3 border-t border-ink/[0.07] py-4 last:pb-0 sm:flex-row sm:items-center sm:gap-4"
              >
                <span className="flex min-w-0 flex-1 items-start gap-3">
                  {klar ? (
                    <span aria-hidden className="crm-platta crm-ton-mossa inline-flex size-7 shrink-0 items-center justify-center rounded-[8px]">
                      <Icon icon={Check} size="sm" color="inherit" />
                    </span>
                  ) : (
                    <span aria-hidden className="crm-platta crm-ton-ockra inline-flex size-7 shrink-0 items-center justify-center rounded-[8px] text-[0.875rem] font-semibold tabular-nums">
                      {i + 1}
                    </span>
                  )}
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <Text as="h3" weight="semibold">
                      {text(d.rubrik)}
                      {klar ? <span className="sr-only">{text({ sv: ", klart", en: ", done" })}</span> : null}
                    </Text>
                    <Text type="supporting" color="secondary">
                      {text(d.text)}
                    </Text>
                    {s === "kunskapsbas" && artiklar != null ? (
                      <Text type="supporting" color="secondary">
                        {artiklar === 0
                          ? text({ sv: "Kunskapsbasen är tom.", en: "The knowledge base is empty." })
                          : artiklar === 1
                            ? text({ sv: "1 dokument i kunskapsbasen.", en: "1 document in the knowledge base." })
                            : text({ sv: `${tal(artiklar)} dokument i kunskapsbasen.`, en: `${tal(artiklar)} documents in the knowledge base.` })}
                      </Text>
                    ) : null}
                    {rader.includes("pagar") ? (
                      <span role="status" className="mt-1 flex items-center gap-2 text-[0.875rem] font-medium text-ink">
                        <span className="animate-spin text-ink-muted motion-reduce:animate-none">
                          <Icon icon={Loader2} size="sm" color="inherit" />
                        </span>
                        {fyll(text({ sv: "Vi läser {sajt} nu och skriver förslag till kunskapsbasen.", en: "We are reading {sajt} now and writing suggestions for the knowledge base." }), { sajt })}
                      </span>
                    ) : null}
                    {rader.includes("forslag") ? (
                      <span className="mt-1 text-[0.875rem] font-medium text-ink">
                        {vantande === 1
                          ? fyll(text({ sv: "1 förslag från {sajt} väntar på er.", en: "1 suggestion from {sajt} is waiting for you." }), { sajt })
                          : fyll(text({ sv: "{n} förslag från {sajt} väntar på er.", en: "{n} suggestions from {sajt} are waiting for you." }), { n: tal(vantande), sajt })}
                      </span>
                    ) : null}
                    {rader.includes("fel") && skanning ? (
                      <span className="mt-1 text-[0.875rem] font-medium text-danger">
                        {fyll(text({ sv: "{sajt} gick inte att läsa: {fel}", en: "{sajt} could not be read: {fel}" }), { sajt, fel: text(skanningsfel(skanning.fel)) })}
                      </span>
                    ) : null}
                  </span>
                </span>
                <span className="w-full shrink-0 pl-10 sm:w-auto sm:pl-0">
                  <Button
                    variant={!skriv.far ? "ghost" : granska ? "primary" : "secondary"}
                    size="sm"
                    label={knapp}
                    href={href}
                  />
                </span>
              </li>
            );
          })}
        </ol>
      </div>
    </Panelkort>
  );
}
