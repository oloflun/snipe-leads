"use client";

import { useEffect, useState } from "react";
import { NumberInput } from "@astryxdesign/core/NumberInput";
import { Selector } from "@astryxdesign/core/Selector";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { Krocklank, Panelkort } from "@/components/crm/app/kit";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import { Button } from "@astryxdesign/core/Button";
import { STRUKTURNAMN } from "@/components/crm/app/iris/StrukturVal";
import { Utfallsrad, Vaxelrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import {
  LEADS_PER_DAG,
  LEAD_TYPER,
  LEAD_TYP_NAMN,
  UPPFOLJNINGAR_MAX,
  UPPFOLJNING_DAGAR,
  installningsAnrop,
  type Automation,
  type CrmSynk,
  type Integration,
  type LeadTyp,
  type PerTyp
} from "@/lib/crm/iris/installningar";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Autopilotforslag } from "@/lib/crm/iris/autopilotforslag";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Automationen (LK-069 till LK-073, LK-138, LU-159): autopiloten med antal och
 * mejlens struktur, utkast och uppföljning per typ av lead, förbedömningens
 * bortval och synken till kundens CRM. Varje val sparas direkt, visas genast och
 * tas tillbaka om sparningen faller (fältvis `PUT /leads/config`). Facit för
 * beteendet: components/leads/IrisAutomation.tsx.
 */
export function AutomationSektion() {
  return (
    <div className="grid grid-cols-1 items-start gap-4 pt-2 lg:grid-cols-2">
      <div className="flex flex-col gap-4">
        <AutopilotKort />
        <ForbedomningKort />
      </div>
      <div className="flex flex-col gap-4">
        <PerTypKort />
        <CrmSynkKort />
      </div>
    </div>
  );
}

/** Automationen med en ändring, så som den visas medan den sparas. */
function med(a: Automation, andring: Partial<Omit<Automation, "per_typ" | "autopilot">> & { autopilot?: Partial<Automation["autopilot"]>; typ?: [LeadTyp, Partial<PerTyp>] }): Automation {
  const { autopilot, typ, ...rest } = andring;
  return {
    ...a,
    ...rest,
    autopilot: { ...a.autopilot, ...autopilot },
    per_typ: typ ? { ...a.per_typ, [typ[0]]: { ...a.per_typ[typ[0]], ...typ[1] } } : a.per_typ
  };
}

// ---------------------------------------------------------------------------
// Autopiloten (LK-069, LK-070, LK-138, LU-159)
// ---------------------------------------------------------------------------

/** Testläget (steg 7, TESTLAGE.md § 1.3 och 1.4): backenden startar ingen autopilot och synkar inget till kundens CRM. */
const AUTOMATION_TESTLAGE: Localized = {
  sv: "I testläget startar autopiloten inga körningar, och inget skickas till ert CRM.",
  en: "In test mode the autopilot starts no runs, and nothing is sent to your CRM."
};

function AutopilotKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv, bas } = useIrisKonfig();
  const a = konfig.automation;
  const { sparar, utfall, kor } = useKortsparning();

  return (
    <Panelkort
      id="iris-autopilot"
      titel={text({ sv: "Autopilot", en: "Autopilot" })}
      fot={text({
        sv: "Autopilotens körning har alltid research och utkast, och syns i Körningar som vilken Iris-körning som helst. Kör Iris har egna val för antal och produkt.",
        en: "The autopilot run always includes research and drafts, and shows in Runs like any Iris run. Run Iris has its own choices for number and product."
      })}
    >
      <LastITestlage bas={bas} vad={AUTOMATION_TESTLAGE}>
      <div className="flex flex-col gap-4">
        <Vaxelrad
          etikett={text({ sv: "En körning varje vardag", en: "One run every weekday" })}
          beskrivning={text({
            sv: "Iris startar en körning med research och utkast varje vardag från 06:00. Vad som skickas utan ert ja styrs av Hur långt agenterna får gå.",
            en: "Iris starts a run with research and drafts every weekday from 06:00. What is sent without your approval is set by How far the agents may go."
          })}
          varde={a.autopilot.pa}
          onByt={(pa) => void kor(() => spara({ automation: { autopilot: { pa } } }, { automation: med(a, { autopilot: { pa } }) }))}
          upptagen={sparar}
          skriv={skriv}
        />
        <NumberInput
          label={text({ sv: "Leads per vardag", en: "Leads per weekday" })}
          description={text({ sv: `${LEADS_PER_DAG.min} till ${LEADS_PER_DAG.max}. Uppföljningar räknas in: de skrivs först, och resten blir nya leads. Sparas när du lämnar fältet.`, en: `${LEADS_PER_DAG.min} to ${LEADS_PER_DAG.max}. Follow-ups count: they are written first, and the rest become new leads. Saved when you leave the field.` })}
          value={a.autopilot.leads_per_dag}
          onChange={(v) => {
            if (v === a.autopilot.leads_per_dag) return;
            void kor(() => spara({ automation: { autopilot: { leads_per_dag: v } } }, { automation: med(a, { autopilot: { leads_per_dag: v } }) }));
          }}
          min={LEADS_PER_DAG.min}
          max={LEADS_PER_DAG.max}
          isIntegerOnly
          hasNumberSteppers={false}
          width={300}
          isDisabled={!skriv.far || sparar}
          disabledMessage={skriv.skal ?? undefined}
        />
        {/* Planen P6: upplägget väljs per produkt. Ett äldre A- eller B-val står kvar tills kunden släpper det. */}
        <div className="flex flex-col gap-1.5">
          <span className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Mejlens upplägg i automatiska körningar", en: "Email format in automatic runs" })}</span>
          {a.struktur === "a" || a.struktur === "b" ? (
            <>
              <Text type="supporting" color="secondary">
                {text({
                  sv: `Autopiloten och bolag som flyttas till eller prövas mot Iris igen skrivs alltid i ${text(STRUKTURNAMN[a.struktur])}, oavsett produkt. Det valdes innan varje produkt fick sina egna upplägg.`,
                  en: `The autopilot and companies moved to or retried against Iris are always written in ${text(STRUKTURNAMN[a.struktur])}, whatever the product. It was chosen before each product got its own formats.`
                })}
              </Text>
              <div>
                <Button
                  size="sm"
                  variant="secondary"
                  label={text({ sv: "Låt produkten avgöra", en: "Let the product decide" })}
                  isLoading={sparar}
                  isDisabled={!skriv.far || sparar}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => void kor(() => spara({ automation: { struktur: "produkt" } }, { automation: med(a, { struktur: "produkt" }) }))}
                />
              </div>
            </>
          ) : (
            <Text type="supporting" color="secondary">
              {text({
                sv: "Autopiloten och bolag som flyttas till eller prövas mot Iris igen skrivs i varje produkts upplägg: testets, annars produktens standardupplägg.",
                en: "The autopilot and companies moved to or retried against Iris are written in each product's format: the test's, otherwise the product's default format."
              })}
            </Text>
          )}
          <span>
            <Krocklank etikett={text({ sv: "Uppläggen under Leads › Produkter", en: "The formats under Leads › Products" })} href={`${bas}/leads/produkter?flik=mejl`} />
          </span>
        </div>
        <Utfallsrad utfall={utfall}>
          <Krocklank etikett={text({ sv: "Till Körningar", en: "To Runs" })} href={`${bas}/leads/korningar`} />
        </Utfallsrad>
        <Paminnelserad />
      </div>
      </LastITestlage>
    </Panelkort>
  );
}

/**
 * Påminnelsen om autopiloten (Antons specifikation 2026-11-30, handoffen § 4.2):
 * frågan som kommer efter tre godkända utkast och sedan igen tills kunden valt
 * mer än utkast. Här stängs den av och slås på. En lågmäld rad sist i kortet,
 * med flit: inställningen ska finnas, inte synas. Raden visas först när läget
 * är läst, och inte alls om det inte gick att läsa.
 */
function Paminnelserad() {
  const { text } = useLocale();
  const { skriv } = useIrisKonfig();
  const [av, setAv] = useState<boolean | null>(null);
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState(false);

  useEffect(() => {
    let avbruten = false;
    void irisAnrop<Autopilotforslag>("/leads/autopilot/forslag")
      .then((s) => {
        if (!avbruten && s) setAv(s.paminnelse.av);
      })
      .catch(() => undefined);
    return () => {
      avbruten = true;
    };
  }, []);

  if (av == null) return null;
  const byt = async () => {
    setArbetar(true);
    setFel(false);
    try {
      const s = await irisAnrop<Autopilotforslag>("/leads/autopilot/forslag", { method: "POST", body: JSON.stringify({ val: av ? "pa" : "av" }) });
      setAv(s.paminnelse.av);
    } catch {
      setFel(true);
    } finally {
      setArbetar(false);
    }
  };
  return (
    <p className="text-[0.8125rem] leading-relaxed text-ink-muted" role="status">
      {av
        ? text({ sv: "Påminnelsen om autopiloten är avstängd.", en: "The reminder about the autopilot is switched off." })
        : text({ sv: "Så länge Iris bara skriver utkast påminner vi ibland om autopiloten.", en: "As long as Iris only writes drafts, we occasionally remind you about the autopilot." })}{" "}
      <button
        type="button"
        className="underline underline-offset-2 hover:text-ink disabled:opacity-60"
        onClick={() => void byt()}
        disabled={arbetar || !skriv.far}
        title={skriv.skal ?? undefined}
      >
        {av ? text({ sv: "Slå på den", en: "Switch it on" }) : text({ sv: "Stäng av påminnelsen", en: "Switch off the reminder" })}
      </button>
      {fel ? <span className="text-danger"> {text({ sv: "Det gick inte att spara. Försök igen.", en: "Could not save. Try again." })}</span> : null}
    </p>
  );
}

// ---------------------------------------------------------------------------
// Utkast och uppföljning per typ av lead (LK-071)
// ---------------------------------------------------------------------------

function PerTypKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const a = konfig.automation;
  const { sparar, utfall, kor } = useKortsparning();

  const andra = (typ: LeadTyp, andring: Partial<PerTyp>) =>
    void kor(() => spara({ automation: { per_typ: { [typ]: andring } } }, { automation: med(a, { typ: [typ, andring] }) }));

  return (
    <Panelkort id="iris-per-typ" titel={text({ sv: "Utkast och uppföljning per typ av lead", en: "Drafts and follow-up per type of lead" })}>
      <div className="flex flex-col gap-3">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Med automatiska utkast skriver Iris ett utkast så fort researchen är klar, och det väntar i Utkast på ert ja. Första uppföljningen skrivs efter så många vardagar utan svar; 0 betyder ingen uppföljning.",
            en: "With automatic drafts Iris writes a draft as soon as the research is done, and it waits in Drafts for your approval. The first follow-up is written after this many weekdays without a reply; 0 means no follow-up."
          })}
        </Text>
        <NumberInput
          label={text({ sv: "Uppföljningar per bolag, högst", en: "Follow-ups per company, at most" })}
          description={text({
            sv: `${UPPFOLJNINGAR_MAX.min} till ${UPPFOLJNINGAR_MAX.max}. Sedan hör Iris inte av sig mer, och bolaget står under Uppföljningar, Inget svar.`,
            en: `${UPPFOLJNINGAR_MAX.min} to ${UPPFOLJNINGAR_MAX.max}. After that Iris does not get in touch again, and the company shows under Follow-ups, No reply.`
          })}
          value={a.max_uppfoljningar ?? UPPFOLJNINGAR_MAX.standard}
          onChange={(v) => {
            if (v === (a.max_uppfoljningar ?? UPPFOLJNINGAR_MAX.standard)) return;
            void kor(() => spara({ automation: { max_uppfoljningar: v } }, { automation: med(a, { max_uppfoljningar: v }) }));
          }}
          min={UPPFOLJNINGAR_MAX.min}
          max={UPPFOLJNINGAR_MAX.max}
          isIntegerOnly
          hasNumberSteppers={false}
          width={300}
          isDisabled={!skriv.far || sparar}
          disabledMessage={skriv.skal ?? undefined}
        />
        <ul className="flex flex-col">
          {LEAD_TYPER.map((typ) => {
            const regel = a.per_typ[typ] ?? { utkast_auto: false, uppfoljning_dagar: 0 };
            const namn = text(LEAD_TYP_NAMN[typ]);
            return (
              <li key={typ} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 border-b border-ink/[0.07] py-3 last:border-b-0 sm:grid-cols-[minmax(0,1fr)_auto_9.5rem]">
                <span className="text-[0.875rem] font-semibold text-ink">{namn}</span>
                <Switch
                  label={text({ sv: `${namn}: skriv utkast automatiskt`, en: `${namn}: write drafts automatically` })}
                  isLabelHidden
                  value={regel.utkast_auto}
                  onChange={(v) => andra(typ, { utkast_auto: v })}
                  isDisabled={!skriv.far || sparar}
                  disabledMessage={skriv.skal ?? undefined}
                />
                <div className="col-span-2 sm:col-span-1">
                  <NumberInput
                    label={text({ sv: `${namn}: uppföljning efter vardagar`, en: `${namn}: follow up after weekdays` })}
                    isLabelHidden
                    value={regel.uppfoljning_dagar}
                    onChange={(v) => v !== regel.uppfoljning_dagar && andra(typ, { uppfoljning_dagar: v })}
                    min={UPPFOLJNING_DAGAR.min}
                    max={UPPFOLJNING_DAGAR.max}
                    isIntegerOnly
                    hasNumberSteppers={false}
                    units={text({ sv: "vardagar", en: "weekdays" })}
                    width="100%"
                    isDisabled={!skriv.far || sparar}
                    disabledMessage={skriv.skal ?? undefined}
                  />
                </div>
              </li>
            );
          })}
        </ul>
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Förbedömningens bortval (LK-072)
// ---------------------------------------------------------------------------

function ForbedomningKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const a = konfig.automation;
  const { sparar, utfall, kor } = useKortsparning();
  return (
    <Panelkort id="iris-forbedomning-val" titel={text({ sv: "Förbedömning", en: "Pre-assessment" })}>
      <div className="flex flex-col gap-3">
        <Vaxelrad
          etikett={text({ sv: "Låt förbedömningen välja bort automatiskt", en: "Let the pre-assessment rule out automatically" })}
          beskrivning={text({
            sv: "Förbedömningen får fälla kandidater som inte passar innan Iris researchar dem. Av: den bedömer, men väljer aldrig bort.",
            en: "The pre-assessment may drop candidates that do not fit before Iris researches them. Off: it assesses, but never rules out."
          })}
          varde={a.jev_bortval}
          onByt={(jev_bortval) => void kor(() => spara({ automation: { jev_bortval } }, { automation: med(a, { jev_bortval }) }))}
          upptagen={sparar}
          skriv={skriv}
        />
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Synk till CRM (LK-073). Hemligheterna visas aldrig: bara om nyckeln finns.
// ---------------------------------------------------------------------------

function CrmSynkKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv, bas } = useIrisKonfig();
  const crm = konfig.crm_synk ?? { leverantor: null, integration_id: null };
  const [integrationer, setIntegrationer] = useState<Integration[] | null>(null);
  const { sparar, utfall, kor } = useKortsparning();

  useEffect(() => {
    // Listan är en bekvämlighet: faller den visas bara tomläget.
    installningsAnrop<{ integrationer?: Integration[] }>("/integrationer")
      .then((svar) => setIntegrationer(svar?.integrationer ?? []))
      .catch(() => setIntegrationer([]));
  }, []);

  function andra(andring: Partial<CrmSynk>) {
    const ny: CrmSynk = { ...crm, ...andring };
    if (ny.leverantor === null) ny.integration_id = null;
    void kor(() => spara({ crm_synk: ny }, { crm_synk: ny }));
  }

  const harNyckel = (i: Integration) => Object.prototype.hasOwnProperty.call(i.hemligheter ?? {}, "api_key");

  return (
    <Panelkort id="iris-crm-synk" titel={text({ sv: "Synk till ert CRM", en: "Sync to your CRM" })}>
      <LastITestlage bas={bas} vad={AUTOMATION_TESTLAGE}>
      <div className="flex flex-col gap-4">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Statusbyten och anteckningar skickas till ert CRM. Integrationen behöver en nyckel med namnet api_key.",
            en: "Status changes and notes are sent to your CRM. The integration needs a key named api_key."
          })}
        </Text>
        <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
          <Selector
            label={text({ sv: "Leverantör", en: "Provider" })}
            value={crm.leverantor ?? "ingen"}
            onChange={(v) => andra({ leverantor: v === "hubspot" || v === "pipedrive" ? v : null })}
            options={[
              { value: "ingen", label: text({ sv: "Ingen synk", en: "No sync" }) },
              { value: "hubspot", label: "HubSpot" },
              { value: "pipedrive", label: "Pipedrive" }
            ]}
            width="100%"
            isDisabled={!skriv.far || sparar}
            disabledMessage={skriv.skal ?? undefined}
          />
          {crm.leverantor ? (
            integrationer && integrationer.length ? (
              <Selector
                label={text({ sv: "Integration", en: "Integration" })}
                value={crm.integration_id ?? ""}
                onChange={(v) => andra({ integration_id: v || null })}
                placeholder={text({ sv: "Välj integration", en: "Choose integration" })}
                options={integrationer.map((i) => ({
                  value: i.id,
                  label: i.namn,
                  description: harNyckel(i) ? undefined : text({ sv: "Saknar nyckeln api_key", en: "Missing the api_key key" })
                }))}
                width="100%"
                isDisabled={!skriv.far || sparar}
                disabledMessage={skriv.skal ?? undefined}
              />
            ) : (
              <Text type="supporting" color="secondary">
                {integrationer == null
                  ? text({ sv: "Hämtar integrationerna.", en: "Loading the integrations." })
                  : text({ sv: "Inga integrationer ännu. Synken behöver en integration med nyckeln api_key.", en: "No integrations yet. The sync needs an integration with the api_key key." })}
              </Text>
            )
          ) : null}
        </div>
        <Utfallsrad utfall={utfall} />
      </div>
      </LastITestlage>
    </Panelkort>
  );
}
