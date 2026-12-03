"use client";

import { useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Selector } from "@astryxdesign/core/Selector";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Forhandsgranskning } from "@/components/crm/app/Forhandsgranskning";
import { Vyval, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd, useLamna } from "@/components/crm/app/installningar/Osparat";
import { CrmFel } from "@/lib/crm/api";
import type { Forhandsgranskningsanrop } from "@/lib/crm/onskemal";
import { AGENTLAGER, FEEDBACK_MAX, instruktionsfel, lasesNu, tillDokumentlage, type Agentlager, type Instruktionskalla, type Instruktionslage } from "@/lib/crm/plattformen";
import { INSTRUKTIONSKALLA } from "@/lib/crm/plattformkalla";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Globala agentinstruktioner (steg 5.6, IN-135 till IN-137, AD-110 till AD-115):
 * reglerna varje agent läser först, för varje kund. Facit för beteendet:
 * components/admin/Agentinstruktioner.tsx med SAMMA server actions
 * (lib/crm/plattformkalla.ts), som var och en kräver plattformsadmin och
 * master-nyckeln. Inget går genom kundproxyn.
 *
 * Ett lager per flik (Gemensamt, Supportagenten, Iris), med `?lager=` i adressen.
 * Formen är `Forhandsgranskning` med plattformens granskning: feedbacken bakas in
 * av modellen utan att något sparas, ändringarna står med skäl, dokumentet efter
 * går att rätta för hand, stora borttagningar kräver kryssrutan, och sparningen
 * har ett andra steg som säger att den slår mot alla kunder. Det som gäller (tid,
 * källa, hash och den aktiva versionen) läses om efter varje sparning och står kvar
 * efter en omladdning, eftersom det är backendens läge.
 */
export function InstruktionerSektion({ kalla = INSTRUKTIONSKALLA }: Readonly<{ kalla?: Instruktionskalla }>) {
  return (
    <OsparatSkydd>
      <Innehall kalla={kalla} />
    </OsparatSkydd>
  );
}

const arLager = (v: string | null | undefined): v is Agentlager => v === "alla" || v === "support" || v === "leads";

/** Vad sparningen slår mot, per lager: det andra steget i förhandsgranskningen. */
const BEKRAFTELSE: Record<Agentlager, { titel: Localized; text: Localized }> = {
  alla: {
    titel: { sv: "Det här gäller alla kunder", en: "This applies to every customer" },
    text: {
      sv: "Texten blir det första varje agent läser, i varje steg, för varje kund, från nästa körning. Den sparade svarscachen gäller inte längre för någon kund.",
      en: "The text becomes the first thing every agent reads, in every step, for every customer, from the next run. The saved reply cache no longer applies to any customer."
    }
  },
  support: {
    titel: { sv: "Det här gäller alla kunder", en: "This applies to every customer" },
    text: {
      sv: "Texten blir supportagentens grundprompt hos varje kund, i chatten, mejlinkorgen och omskrivningarna, från nästa körning. Den sparade svarscachen gäller inte längre för någon kund.",
      en: "The text becomes the support agent's base prompt for every customer, in chat, the email inbox and rewrites, from the next run. The saved reply cache no longer applies to any customer."
    }
  },
  leads: {
    titel: { sv: "Det här gäller alla kunder", en: "This applies to every customer" },
    text: {
      sv: "Texten blir Iris grundprompt hos varje kund, i research och utkast, från nästa körning. Den sparade svarscachen gäller inte längre för någon kund.",
      en: "The text becomes Iris's base prompt for every customer, in research and drafts, from the next run. The saved reply cache no longer applies to any customer."
    }
  }
};

function Innehall({ kalla }: Readonly<{ kalla: Instruktionskalla }>) {
  const { text } = useLocale();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const lamna = useLamna();
  const skriv = useSkrivratt("stangt");
  const valt = params?.get("lager");
  const agent: Agentlager = arLager(valt) ? valt : "alla";
  const lager = AGENTLAGER.find((l) => l.id === agent) ?? AGENTLAGER[0];
  // Det backenden svarade senast för lagret: raden om vad agenten läser nu.
  const [info, setInfo] = useState<{ agent: Agentlager; lage: Instruktionslage } | null>(null);

  const byt = (ny: Agentlager) => {
    if (ny === agent) return;
    lamna(() => {
      const fraga = new URLSearchParams(params?.toString() ?? "");
      if (ny === "alla") fraga.delete("lager");
      else fraga.set("lager", ny);
      const q = fraga.toString();
      router.replace(q ? `${vag}?${q}` : (vag ?? ""), { scroll: false });
    });
  };

  // Serverns svar bär `error` i stället för att kasta: här blir det ett fel som förhandsgranskningen visar.
  const anrop = useMemo<Forhandsgranskningsanrop>(() => {
    const fel = (meddelande: string | undefined, reserv: Localized) => new CrmFel(meddelande ? instruktionsfel(meddelande) : reserv, 0, null);
    return {
      async hamta() {
        const { lage, error } = await kalla.hamta(agent);
        if (error || !lage) throw fel(error, { sv: "Läget kunde inte läsas.", en: "The state could not be read." });
        setInfo({ agent, lage });
        return tillDokumentlage(lage);
      },
      async forhandsgranska(feedback) {
        const { bakning, error } = await kalla.forhandsgranska(agent, feedback);
        if (error || !bakning) throw fel(error, { sv: "Kunde inte baka in feedbacken.", en: "Could not add the feedback." });
        return bakning;
      },
      async spara(feedback, dokument) {
        const svar = await kalla.spara({ agent, feedback, dokument });
        if (!svar.success) throw fel(svar.error, { sv: "Kunde inte spara.", en: "Could not save." });
        return svar;
      },
      async aterstall(id) {
        const svar = await kalla.aterstall(id);
        if (!svar.success) throw fel(svar.error, { sv: "Kunde inte återställa.", en: "Could not restore." });
        return svar;
      }
    };
  }, [kalla, agent]);

  const flikar = AGENTLAGER.map((l) => ({ v: l.id, namn: text(l.namn) }));
  const vyrad = smal ? (
    <Selector
      label={text({ sv: "Lager", en: "Layer" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={agent}
      onChange={(v) => arLager(v) && byt(v)}
      options={flikar.map((f) => ({ value: f.v, label: f.namn }))}
    />
  ) : (
    <Vyval value={agent} onChange={byt} label={text({ sv: "Lager", en: "Layer" })} val={flikar} />
  );

  const aktuell = info?.agent === agent ? info.lage : null;
  const nu = aktuell ? lasesNu(aktuell, lager.fil) : null;
  const nuMeta = nu ? (
    <>
      {nu.typ === "fil" ? (
        <>
          {text({ sv: "Ingen version är sparad. Agenten läser den incheckade filen", en: "No version is saved. The agent reads the checked-in file" })}{" "}
          <span className="font-mono text-[0.75rem] text-ink2">{nu.fil}</span>.
        </>
      ) : (
        <>
          {text({ sv: "Sparad", en: "Saved" })} {nu.uppdaterad ? <Timestamp value={nu.uppdaterad} format="auto" /> : text({ sv: "okänt datum", en: "unknown date" })}, {text(nu.kalla).toLowerCase()}.
        </>
      )}
      {nu.hash ? <span className="ml-2 font-mono text-[0.75rem] text-ink2">#{nu.hash}</span> : null}
    </>
  ) : null;

  const bekraftelse = BEKRAFTELSE[agent];

  return (
    <Sektion vyrad={vyrad}>
      <div className="pt-2">
        <Forhandsgranskning
          key={agent}
          anrop={anrop}
          id={`instruktioner-${agent}`}
          titel={text(lager.namn)}
          om={`${text(lager.om)} ${text({
            sv: "Texten går in i systemprompten, så den ska vara policy och säkerhet, inte ton.",
            en: "The text goes into the system prompt, so it should be policy and security, not tone."
          })}`}
          nuEtikett={text({ sv: "Vad agenten läser just nu", en: "What the agent reads right now" })}
          nuMeta={nuMeta}
          osparatNamn={{ sv: "feedbacken till agentinstruktionerna", en: "the feedback to the agent instructions" }}
          sparatText={{ sv: "Sparat. Gäller från nästa körning.", en: "Saved. Applies from the next run." }}
          aterstalldText={{ sv: "Återställd. Gäller från nästa körning.", en: "Restored. Applies from the next run." }}
          skrivratt={skriv}
          feedbackMax={FEEDBACK_MAX}
          falt={{
            etikett: text({ sv: "Din feedback", en: "Your feedback" }),
            beskrivning: text({
              sv: "Skriv vad agenten ska göra annorlunda. Modellen bakar in det i texten som gäller, och du ser varje ändring innan något sparas.",
              en: "Write what the agent should do differently. The model works it into the text that applies, and you see every change before anything is saved."
            }),
            platshallare: text({
              sv: "Utkasten öppnar för ofta med var bolaget ligger. Börja med något ur deras egna sidor.",
              en: "The drafts too often open with where the company is located. Start with something from their own pages."
            })
          }}
          granskning={{
            redigerbar: true,
            handling: text({ sv: "Spara och aktivera", en: "Save and activate" }),
            bekraftelse: { titel: text(bekraftelse.titel), text: text(bekraftelse.text), handling: text({ sv: "Spara för alla kunder", en: "Save for every customer" }) }
          }}
        />
      </div>
    </Sektion>
  );
}
