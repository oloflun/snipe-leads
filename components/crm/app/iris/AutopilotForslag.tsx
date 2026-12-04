"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Slider } from "@astryxdesign/core/Slider";
import { useToast } from "@astryxdesign/core/Toast";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import {
  FORSLAGSNIVAER,
  NIVATEXT,
  fulltBesked,
  fulltReglage,
  nivaindex,
  potttext,
  uppfoljningstext,
  type Autopilotforslag
} from "@/lib/crm/iris/autopilotforslag";
import { AUTONOMI_NAMN } from "@/lib/crm/iris/installningar";
import { sektionsvag } from "@/lib/crm/installningar";
import { useLocale } from "@/lib/i18n";

/** Sänds av `irisAnrop` när ett utkast har godkänts: frågan prövas igen direkt efter det tredje. */
export const UTKAST_GODKANT = "snipra:utkast-godkant";

/**
 * Frågan om autopiloten efter de tre första godkända utkasten (Antons
 * specifikation 2026-11-30, handoffen § 4.2).
 *
 * Ramen bär den, så att den kommer på vilken CRM-sida kunden än står, och
 * direkt efter det tredje godkännandet (`UTKAST_GODKANT`). Backenden avgör om
 * frågan ska ställas (snajp-support/app/leads/autopilotforslag.py): efter tre
 * godkända utkast, inte efter "Påminn mig senare" förrän dagen är inne, och
 * aldrig när påminnelsen är avstängd eller kunden redan valt mer än utkast.
 *
 * Bara den som får ändra kundens inställningar får frågan: inte läsrollen,
 * inte plattformsadmin i ett kundbesök eller i demovyn, och inte demoytor.
 *
 * Två reglage: hur långt Iris får gå (utkast, första kontakten, möte) och antal
 * leads per dag (1 till dagsbudgeten). Vid fullt reglage rödmarkeras antalet.
 * Spara slår på autopiloten med valen. Allt går att ändra under Inställningar.
 */
export function AutopilotForslag({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const visaToast = useToast();
  const { products, arLasare, impersonation, isDemo, vy, signedIn } = useDashboard();
  const farFragan = signedIn && products.includes("leads") && !arLasare && !impersonation && !isDemo && vy !== "demo";

  const [svar, setSvar] = useState<Autopilotforslag | null>(null);
  const [oppen, setOppen] = useState(false);
  const [niva, setNiva] = useState(0);
  const [antal, setAntal] = useState(10);
  const [arbetar, setArbetar] = useState<"spara" | "senare" | "av" | null>(null);
  const [fel, setFel] = useState(false);
  // En dialog som kunden just stängt eller svarat på öppnas inte igen av nästa hämtning samma sidvisning.
  const avklarad = useRef(false);

  const hamta = useCallback(async () => {
    if (!farFragan || avklarad.current) return;
    try {
      const s = await irisAnrop<Autopilotforslag>("/leads/autopilot/forslag");
      if (!s || avklarad.current) return;
      setSvar(s);
      if (s.visa) {
        // Reglagen börjar på kundens nuvarande val. Nivån höjs aldrig av ett förslag: den som bara trycker
        // Starta autopiloten ska inte ha gett Iris rätt att skicka mejl utan ett ja.
        setNiva(nivaindex(s.niva));
        setAntal(Math.min(s.autopilot.leads_per_dag, s.dagstak ?? s.autopilot.max));
        setOppen(true);
      }
    } catch {
      // Frågan är ett erbjudande, inte en funktion kunden väntar på: går läget inte att läsa ställs den inte.
    }
  }, [farFragan]);

  useEffect(() => {
    void hamta();
    const vidGodkant = () => window.setTimeout(() => void hamta(), 600);
    window.addEventListener(UTKAST_GODKANT, vidGodkant);
    return () => window.removeEventListener(UTKAST_GODKANT, vidGodkant);
  }, [hamta]);

  if (!farFragan || !svar) return null;

  const tak = svar.dagstak ?? svar.autopilot.max;
  const valdNiva = FORSLAGSNIVAER[niva] ?? "draft";
  const fullt = fulltReglage(antal, svar);
  // Autopilotens kort står under avsnittet Automation (IrisInstallningarVy: `?flik=automation`).
  const installningar = `${sektionsvag(bas, "iris")}?flik=automation`;

  const skicka = async (val: "spara" | "senare" | "av") => {
    setArbetar(val);
    setFel(false);
    try {
      await irisAnrop<Autopilotforslag>("/leads/autopilot/forslag", {
        method: "POST",
        body: JSON.stringify(val === "spara" ? { val, niva: valdNiva, leads_per_dag: antal } : { val })
      });
      avklarad.current = true;
      setOppen(false);
      if (val === "spara") {
        const start = `${String(svar.autopilot.starttimme).padStart(2, "0")}:00`;
        visaToast({
          body: svar.autopilot.aktiv
            ? text({
                sv: `Autopiloten är på: ${antal} per dag, från nästa vardag klockan ${start}. Utfallet står under Körningar.`,
                en: `The autopilot is on: ${antal} per day, from the next working day at ${start}. The outcome shows under Runs.`
              })
            : text({ sv: "Ditt val är sparat och gäller när Snajp slår på autopiloten.", en: "Your choice is saved and applies when Snajp switches the autopilot on." }),
          uniqueID: "crm-autopilot-sparad"
        });
      } else if (val === "av") {
        visaToast({
          body: text({
            sv: "Påminnelsen är avstängd. Den slås på igen under Inställningar, Målgrupp och automation.",
            en: "The reminder is switched off. Switch it on again under Settings, Audience and automation."
          }),
          uniqueID: "crm-autopilot-paminnelse-av"
        });
      }
    } catch {
      setFel(true);
    } finally {
      setArbetar(null);
    }
  };

  // Stängd med krysset eller Escape räknas som "senare": frågan kommer tillbaka, men inte samma dag.
  const stang = () => {
    if (arbetar) return;
    void skicka("senare");
  };

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stang()} width={560} className="crm-autopilotfraga">
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Ska Iris gå på autopilot?", en: "Should Iris run on autopilot?" })}
            subtitle={text({
              sv: `Du har godkänt ${svar.godkanda} utkast. Iris kan ta fram leads åt dig varje vardag, så långt du själv bestämmer.`,
              en: `You have approved ${svar.godkanda} drafts. Iris can produce leads for you every working day, as far as you decide.`
            })}
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent>
            <div className="flex flex-col gap-6">
              <div className="flex flex-col gap-2">
                <Slider
                  label={text({ sv: "Hur långt Iris får gå", en: "How far Iris may go" })}
                  value={niva}
                  onChange={setNiva}
                  min={0}
                  max={FORSLAGSNIVAER.length - 1}
                  step={1}
                  valueDisplay="none"
                  formatValue={(v) => text(AUTONOMI_NAMN[FORSLAGSNIVAER[v] ?? "draft"])}
                  marks={FORSLAGSNIVAER.map((_, i) => ({ value: i }))}
                  width="100%"
                  isDisabled={arbetar != null}
                />
                {/* Stegens namn under reglaget. Reglagets egna etiketter centreras på sina lägen, så de yttersta
                    klipptes av dialogens kant. Här står de vänster, mitt och höger. Reglaget är kontrollen för
                    tangentbord och skärmläsare (aria-valuetext); namnen är en genväg för musen. */}
                <div className="flex justify-between gap-3" aria-hidden>
                  {FORSLAGSNIVAER.map((n, i) => (
                    <button
                      key={n}
                      type="button"
                      tabIndex={-1}
                      disabled={arbetar != null}
                      onClick={() => setNiva(i)}
                      className={`text-[0.8125rem] leading-tight ${i === 0 ? "text-left" : i === FORSLAGSNIVAER.length - 1 ? "text-right" : "text-center"} ${
                        i === niva ? "font-semibold text-ink" : "text-ink-muted hover:text-ink"
                      }`}
                    >
                      {text(AUTONOMI_NAMN[n])}
                    </button>
                  ))}
                </div>
                <p className="text-[0.875rem] leading-relaxed text-ink2" aria-live="polite">
                  <span className="font-semibold text-ink">{text(AUTONOMI_NAMN[valdNiva])}.</span> {text(NIVATEXT[valdNiva])}
                </p>
              </div>

              <div className="flex flex-col gap-2">
                <Slider
                  label={text({ sv: "Leads per dag", en: "Leads per day" })}
                  description={text({ sv: `Dagsbudgeten är ${tak} leads.`, en: `The daily budget is ${tak} leads.` })}
                  value={antal}
                  onChange={setAntal}
                  min={1}
                  max={tak}
                  step={1}
                  valueDisplay="text"
                  formatValue={(v) => text({ sv: `${v} per dag`, en: `${v} per day` })}
                  status={fullt ? { type: "error", message: text(fulltBesked(svar)) } : undefined}
                  width="100%"
                  isDisabled={arbetar != null}
                />
              </div>

              {svar.pott ? <p className="text-[0.875rem] leading-relaxed text-ink2">{text(potttext(svar.pott))}</p> : null}

              {!svar.autopilot.aktiv ? (
                <Banner
                  status="warning"
                  container="card"
                  title={text({ sv: "Autopiloten startar inga körningar just nu", en: "The autopilot starts no runs right now" })}
                  description={text({
                    sv: "Den är avstängd hos Snajp. Ditt val sparas och gäller från den dag den slås på.",
                    en: "It is switched off at Snajp. Your choice is saved and applies from the day it is switched on."
                  })}
                />
              ) : null}

              {fel ? (
                <Banner
                  status="error"
                  container="card"
                  title={text({ sv: "Valet gick inte att spara", en: "The choice could not be saved" })}
                  description={text({ sv: "Försök igen om en stund.", en: "Try again in a moment." })}
                />
              ) : null}

              <p className="text-[0.8125rem] leading-relaxed text-ink-muted">
                {text(uppfoljningstext(svar.uppfoljningar))}{" "}
                {text({ sv: "Allt går att ändra senare under ", en: "Everything can be changed later under " })}
                <a href={installningar} className="underline underline-offset-2">
                  {text({ sv: "Inställningar, Målgrupp och automation", en: "Settings, Audience and automation" })}
                </a>
                .
              </p>
            </div>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <div className="flex w-full flex-wrap items-center gap-2">
              {/* Den lite gömda avstängningen: en lågmäld länk, inte en knapp bland de andra. */}
              <button
                type="button"
                className="mr-auto text-[0.8125rem] text-ink-muted underline underline-offset-2 hover:text-ink disabled:opacity-60"
                onClick={() => void skicka("av")}
                disabled={arbetar != null}
              >
                {text({ sv: "Fråga inte igen", en: "Do not ask again" })}
              </button>
              <Button
                label={text({ sv: "Påminn mig senare", en: "Remind me later" })}
                variant="ghost"
                onClick={() => void skicka("senare")}
                isLoading={arbetar === "senare"}
                isDisabled={arbetar != null && arbetar !== "senare"}
              />
              <Button
                label={text({ sv: "Starta autopiloten", en: "Start the autopilot" })}
                variant="primary"
                onClick={() => void skicka("spara")}
                isLoading={arbetar === "spara"}
                isDisabled={arbetar != null && arbetar !== "spara"}
              />
            </div>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
