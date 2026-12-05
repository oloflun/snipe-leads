"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Text } from "@astryxdesign/core/Text";
import { useFarValjaMejlvag } from "@/components/crm/app/Kravlankar";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { skanningsfel, vard } from "@/components/settings/WebbplatsForslag";
import { SKANNING_POLL_MS, kb, type Forslagslage } from "@/lib/crm/foretaget";
import { sektionsvag } from "@/lib/crm/installningar";
import { ADMIN_VALJER, komIgangKrav, type Beredskap } from "@/lib/crm/beredskap";
import { egnaArtiklar, komIgangIngress, komIgangSteg, skanningsrader, stegHref, stegetFar, type Komigangssteg, type Kravsteg } from "@/lib/crm/komigang";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Kom igång på översikten `/dashboard` (steg 5.12, OV-044, OV-045, OV-047, SU-190, SU-126).
 * Facit för beteendet: components/dashboard/KomIgang.tsx. Översikten avgör när
 * kortet visas (lib/crm/komigang.ts: `visaKomIgang`); kortet visar stegen för
 * arbetsytans produkter, i facits ordning, och leder till CRM:ets egna vyer.
 *
 * Utöver facit står kunskapsbasens läge på sitt steg (SU-126: "Tom." eller
 * "N dokument"), och steget bockas av när kundens egna artiklar finns.
 *
 * P1 Redo att skicka (planen 2026-12-04): med Leads står företagsnamnet och
 * policylänken som steg efter första körningen, ur utskicksberedskapen, och bockas
 * av när de är ifyllda (läget står under steget: "Foten länkar till …").
 * Kortet står kvar efter första körningen så länge någon av dem saknas
 * (lib/crm/komigang.ts: `visaKomIgang`); då är målgruppen och körningen avbockade.
 *
 * P2 Avsändare och svar: steget Välj hur ni skickar står först av uppgifterna och
 * leder till Inställningar › Mejl. Det bär mejlvalet, avsändaren och svarsvägen
 * (lib/crm/beredskap.ts: `mejlsteget`): är valet gjort men något ändå i vägen står
 * just det under steget, och knappen leder till det fältet. Bara den som får välja
 * får göra steget; en säljare läser att en admin behöver välja.
 *
 * Varje steg följer sin mottagares skrivrätt (lib/crm/komigang.ts: `stegetFar`):
 * testkörningen och testchatten släpper igenom kundbesöket som test, som
 * KorningarVy och TestchattVy gör, medan inställningarna är stängda under ett
 * kundbesök. Ett steg den som tittar inte får göra står som en beskrivning, med ett
 * spöke som leder till vyn att läsa (Kör Iris blir Körningarna), och ingressen
 * säger vad som gäller. Läsrollen får inga steg att göra.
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
  mejlval: {
    rubrik: { sv: "Välj hur ni skickar", en: "Choose how you send" },
    text: {
      sv: "Mejlen går från en Snajp-adress, med en kopplad inkorg eller från er egen domän. Inget mejl går ut förrän ni valt.",
      en: "The emails go from a Snajp address, with a connected mailbox or from your own domain. No email goes out until you have chosen."
    },
    knapp: { sv: "Mejl", en: "Email" }
  },
  foretagsnamn: {
    rubrik: { sv: "Fyll i företagsnamnet", en: "Fill in the company name" },
    text: {
      sv: "Foten under varje mejl visar vem som skriver. Utan namnet stoppas varje utskick.",
      en: "The footer below every email shows who is writing. Without the name every email is stopped."
    },
    knapp: { sv: "Företaget", en: "Company" }
  },
  policylank: {
    rubrik: { sv: "Länka till er integritetspolicy", en: "Link to your privacy policy" },
    text: {
      sv: "Mejl till en namngiven person går bara ut med länken i foten. Mejl till adresser som info@ går ut ändå.",
      en: "Emails to a named person only go out with the link in the footer. Emails to addresses like info@ go out anyway."
    },
    knapp: { sv: "Policylänken", en: "Policy link" }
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

/**
 * Ingressen: målet efter arbetsytans produkter, och läget efter vad den som tittar
 * får göra (lib/crm/komigang.ts: `komIgangIngress`).
 */
const INGRESS: Record<"alla" | "prova", Record<"svar" | "lead" | "bada", Localized>> & { las: Localized } = {
  alla: {
    svar: { sv: "Arbetsytan är upplagd. De här stegen tar er till det första svaret.", en: "Your workspace is set up. These steps take you to the first reply." },
    lead: { sv: "Arbetsytan är upplagd. De här stegen tar er till det första leadet.", en: "Your workspace is set up. These steps take you to the first lead." },
    bada: {
      sv: "Arbetsytan är upplagd. De här stegen tar er till det första svaret och det första leadet.",
      en: "Your workspace is set up. These steps take you to the first reply and the first lead."
    }
  },
  prova: {
    svar: {
      sv: "Arbetsytan är upplagd. Under kundbesöket går testchatten att prova härifrån, och inställningarna ändras inte.",
      en: "Your workspace is set up. During the customer visit you can try the test chat from here, and the settings do not change."
    },
    lead: {
      sv: "Arbetsytan är upplagd. Under kundbesöket går en testkörning att starta härifrån, och inställningarna ändras inte.",
      en: "Your workspace is set up. During the customer visit you can start a test run from here, and the settings do not change."
    },
    bada: {
      sv: "Arbetsytan är upplagd. Under kundbesöket går testchatten och en testkörning att prova härifrån, och inställningarna ändras inte.",
      en: "Your workspace is set up. During the customer visit you can try the test chat and a test run from here, and the settings do not change."
    }
  },
  las: {
    sv: "Arbetsytan är upplagd. Stegen nedan görs av den som får ändra arbetsytan, och du kan följa dem härifrån.",
    en: "Your workspace is set up. The steps below are done by someone who can change the workspace, and you can follow them from here."
  }
};

const fyll = (mall: string, varden: Record<string, string | number>) => mall.replace(/\{(\w+)\}/g, (_, k: string) => String(varden[k] ?? ""));

/**
 * Skanningens läge och de väntande förslagen, och kunskapsbasens artiklar. Bara
 * med Support. Skanningen hämtas om var fjärde sekund medan den pågår (OV-047),
 * bara när fliken syns, och en gång när fliken syns igen (som KorningarVy). Ett
 * hämtningsfel behåller förra läget och pollningen fortsätter, som facit
 * (`useWebbplatsskanning` i WebbplatsForslag.tsx); felet visas inte här.
 * Kunskapsbasen hämtas en gång, och igen bara när en pågående skanning blivit
 * klar (då kan förslag ha blivit artiklar).
 */
function useKunskapsbas(aktiv: boolean) {
  const [lage, setLage] = useState<Forslagslage | null>(null);
  const [artiklar, setArtiklar] = useState<number | null>(null);

  const laddaSkanning = useCallback(async () => {
    try {
      const svar = await kb.forslag();
      setLage({ skanning: svar.skanning ?? null, forslag: svar.forslag ?? [] });
    } catch {
      // Förra läget står kvar, och pollningen fortsätter (facit).
    }
  }, []);

  const laddaArtiklar = useCallback((forsta: boolean) => {
    kb.lista()
      .then((s) => setArtiklar(egnaArtiklar(s.articles ?? [])))
      .catch(() => {
        if (forsta) setArtiklar(null);
      });
  }, []);

  useEffect(() => {
    if (!aktiv) return;
    void laddaSkanning();
    laddaArtiklar(true);
  }, [aktiv, laddaSkanning, laddaArtiklar]);

  const pagar = lage?.skanning?.status === "pagar";
  useEffect(() => {
    if (!aktiv || !pagar) return;
    const tid = window.setInterval(() => {
      if (document.visibilityState === "visible") void laddaSkanning();
    }, SKANNING_POLL_MS);
    const synlig = () => {
      if (document.visibilityState === "visible") void laddaSkanning();
    };
    document.addEventListener("visibilitychange", synlig);
    return () => {
      window.clearInterval(tid);
      document.removeEventListener("visibilitychange", synlig);
    };
  }, [aktiv, pagar, laddaSkanning]);

  // Bara på övergången från pågående till klar: förslag kan ha blivit artiklar, läs om antalet.
  const pagadeNyss = useRef(false);
  useEffect(() => {
    if (!aktiv) return;
    if (pagadeNyss.current && !pagar) laddaArtiklar(false);
    pagadeNyss.current = pagar;
  }, [aktiv, pagar, laddaArtiklar]);

  return { lage, artiklar };
}

export function KomIgangKort({
  bas,
  leads,
  support,
  beredskap = null,
  korningar = 0
}: Readonly<{ bas: string; leads: boolean; support: boolean; beredskap?: Beredskap | null; korningar?: number }>) {
  const { text, locale } = useLocale();
  // Inställningarna: stängda under ett kundbesök. Testkörningen och testchatten: som mottagarna, som test.
  const andra = useSkrivratt("stangt");
  const prova = useSkrivratt("test");
  // Hur mejlen skickas väljer bara arbetsytans ägare (tillägg A punkt 6).
  const farValja = useFarValjaMejlvag();
  const ratt = { andra: andra.far, prova: prova.far, valjaMejl: farValja };
  const ingress = komIgangIngress({ leads, support }, ratt);
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const { lage, artiklar } = useKunskapsbas(support);
  // Beredskapens steg: bara de krav backenden svarat med, i dess ordning.
  const kravlista = leads ? komIgangKrav(beredskap) : [];
  const kravFor = (s: Komigangssteg) => kravlista.find((k) => k.nyckel === s) ?? null;
  const steg = komIgangSteg({ leads, support }, kravlista.map((k) => k.nyckel as Kravsteg));
  const skanning = lage?.skanning ?? null;
  const vantande = lage?.forslag.length ?? 0;
  const sajt = skanning ? vard(skanning.webbplats) : "";
  const kbKlar = (artiklar ?? 0) > 0;
  // Ett steg är klart när en källa säger det: kundens egna artiklar, en körning, ett ifyllt krav.
  const arKlar = (s: Komigangssteg) =>
    s === "kunskapsbas" ? kbKlar : s === "malgrupp" || s === "korning" ? korningar > 0 : kravFor(s)?.uppfyllt === true;
  const klara = steg.filter(arKlar).length;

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
        {ingress ? (
          <div data-komigang-ingress={`${ingress.lage}-${ingress.mal}`}>
            <Text color="secondary">{text(ingress.lage === "las" ? INGRESS.las : INGRESS[ingress.lage][ingress.mal])}</Text>
          </div>
        ) : null}
        <ol className="flex flex-col">
          {steg.map((s, i) => {
            const d = STEG[s];
            const klar = arKlar(s);
            const kravet = kravFor(s);
            const granska = s === "kunskapsbas" && vantande > 0;
            const far = stegetFar(s, ratt);
            const href = stegHref(s, { bas, installning: (n) => sektionsvag(bas, n), skriv: far, forslagVantar: granska, ankare: kravet?.atgard?.ankare });
            // Mejlsteget: valet är gjort men avsändaren eller svarsvägen är i vägen. Då står det hindret under steget.
            const hindret = s === "mejlval" && kravet && !kravet.uppfyllt && kravet.falt !== "mejlval" ? kravet.lage : null;
            // Säljaren får ändra inställningar men inte välja hur mejlen skickas.
            const adminValjer = s === "mejlval" && !klar && andra.far && !farValja;
            const rader = s === "kunskapsbas" ? skanningsrader(skanning, vantande) : [];
            // Den som inte får skriva får vägen att läsa: knappen säger vyn, inte en uppmaning.
            const knapp =
              !far && s === "korning"
                ? text({ sv: "Körningarna", en: "Runs" })
                : far && granska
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
                    {/* Mejlsteget med ett hinder efter valet: hindret står i stället för uppmaningen att välja. */}
                    {hindret ? null : (
                      <Text type="supporting" color="secondary">
                        {text(d.text)}
                      </Text>
                    )}
                    {kravet?.uppfyllt ? (
                      <span data-komigang-lage={s} className="mt-1 text-[0.875rem] font-medium text-ink [overflow-wrap:anywhere]">
                        {text(kravet.lage)}
                      </span>
                    ) : null}
                    {hindret ? (
                      <span data-komigang-hinder={s} className="mt-1 text-[0.875rem] font-medium text-ink [overflow-wrap:anywhere]">
                        {text(hindret)}
                      </span>
                    ) : null}
                    {adminValjer ? (
                      <span data-komigang-admin className="mt-1 text-[0.875rem] font-medium text-ink">
                        {text(ADMIN_VALJER)}
                      </span>
                    ) : null}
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
                    variant={!far ? "ghost" : granska ? "primary" : "secondary"}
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
