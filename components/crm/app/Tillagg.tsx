"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Blocks } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Icon } from "@astryxdesign/core/Icon";
import { Objektikon } from "@/components/crm/app/kit";
import { Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { TILLAGG_SAKNAS } from "@/lib/crm/api";
import type { Tillgangsbesked } from "@/lib/crm/tillgang";
import { useLocale } from "@/lib/i18n";

/**
 * Arbetsytans tillgång till CRM:et: okänd tills webbens väg `/api/snajp-support/crm/tillgang` svarat, sedan ja eller
 * saknas, eller `aktiveras` när arbetsytan inte är kopplad till en backend-kund än
 * (proxyns 409 `ej_aktiverad`, SK-157). `utanbesked`: svaret kom men var inget besked
 * (5xx, nätfel). Skalet beter sig då som vid ja (CRM:et stängs inte för att svaret
 * uteblev), men den som visar tilläggets läge (Inställningar, Tillägg) skiljer det från
 * ett riktigt ja och visar aldrig en provperiod på det (lib/crm/konto.ts: `crmbesked`).
 */
export type Tillgang = "okand" | "ja" | "saknas" | "aktiveras" | "utanbesked";

const Kontext = createContext<Tillgang>("okand");

/** Webbens väg som svarar på skalets fråga (app/api/snajp-support/crm/tillgang/route.ts). */
const TILLGANGSVAG = "/api/snajp-support/crm/tillgang";

/** Tillgången som skalet avgjort. Vyer som vill veta läser den här, de frågar inte själva. */
export const useTillgang = () => useContext(Kontext);

/**
 * Når arbetsytan tillägget Snajp CRM: ja, nej, eller okänt tills backenden svarat.
 * Backendens besked går först (provperioden räknas bara där). Innan det kommit
 * vet webben bara det som står i arbetsytans `addons`: står tillägget där är
 * svaret ja direkt, annars okänt, eftersom en pågående provperiod ger tillgång
 * utan att stå i `addons`. En yta som ritar olika med och utan tillägget ska
 * vänta ut det okända i stället för att gissa nej (granskningen 2026-11-29).
 */
export type Crmlage = "ja" | "nej" | "okant";

export function useCrmlage(): Crmlage {
  const tillgang = useTillgang();
  const { addons } = useDashboard();
  // Utan besked håller skalet CRM:et öppet, som förut.
  if (tillgang === "ja" || tillgang === "utanbesked") return "ja";
  if (tillgang === "saknas") return "nej";
  return addons.includes("crm") ? "ja" : "okant";
}

/**
 * Når arbetsytan tillägget, så långt man vet? Okänt räknas som nej. Menyn
 * (lib/crm/navigering.ts: `Navlage.crm`) och skalets hämtningar läser den här:
 * de visar och hämtar CRM:et först när tillgången är säker.
 */
export function useNarCrm(): boolean {
  return useCrmlage() === "ja";
}

/**
 * Avgör på ETT ställe om arbetsytan når CRM:et (snajp-support/app/crm/tillgang.py:
 * tillägget, eller en provperiod som inte gått ut). Skalet frågar webbens väg
 * `/api/snajp-support/crm/tillgang` en gång; dessutom svarar varje CRM-anrop 403 `addon_missing` om tillgången
 * upphör mitt i ett besök (provperioden tar slut), och `crmAnrop` säger då till
 * här. Utfallet delas genom en kontext.
 */
export function TillgangKalla({ children }: Readonly<{ children: React.ReactNode }>) {
  const [tillgang, setTillgang] = useState<Tillgang>("okand");

  useEffect(() => {
    let aktuell = true;
    // Webbens väg frågar backenden och svarar 200 med beskedet (lib/crm/tillgang.ts). Frågan gick
    // förut rakt till `/v1/me`, och det väntade svaret 403 stod som ett fel i konsolen på varje sida.
    fetch(TILLGANGSVAG, { cache: "no-store" })
      .then(async (svar) => (svar.ok ? ((await svar.json().catch(() => null)) as { tillgang?: Tillgangsbesked } | null) : null))
      .catch(() => null)
      .then((besked) => {
        if (!aktuell) return;
        // Bara beskedet om tillägget stänger CRM:et; andra fel visar varje vy själv.
        if (besked?.tillgang === "saknas") setTillgang("saknas");
        else if (besked?.tillgang === "aktiveras") setTillgang("aktiveras");
        else if (besked?.tillgang === "ja") setTillgang((t) => (t === "saknas" ? t : "ja"));
        else setTillgang((t) => (t === "saknas" ? t : "utanbesked"));
      });
    const saknas = () => setTillgang("saknas");
    window.addEventListener(TILLAGG_SAKNAS, saknas);
    return () => {
      aktuell = false;
      window.removeEventListener(TILLAGG_SAKNAS, saknas);
    };
  }, []);

  return <Kontext.Provider value={tillgang}>{children}</Kontext.Provider>;
}

/**
 * Vyerna som kräver tillägget Snajp CRM: Kunder (Bolag, Personer, Affärer,
 * Uppgifter) och Data (Synk, Spärrar, Utvecklare). Saknas tillägget står helsidan
 * i vyns ställe, och resten av CRM:et (Översikten, Leads, Support, Inställningar)
 * öppnas som vanligt (steg 6.1, UI-16). Fram till steg 6.1 stängde skalet allt.
 * En ny vy under Kunder eller Data läggs i den här, i appens sida och i
 * förhandsvisningen, och får `tillagg: "crm"` i lib/crm/navigering.ts.
 */
export function KraverTillagg({ bas = "/dashboard", children }: Readonly<{ bas?: string; children: React.ReactNode }>) {
  return useTillgang() === "saknas" ? <TillaggSaknas bas={bas} /> : children;
}

/**
 * Vyerna som syns med Leads ELLER tillägget (planen 2026-12-04, del H: Kalender). Helsidan om
 * tillägget står bara när arbetsytan varken har produkten Leads eller tillägget. Menyposten bär
 * samma regel (lib/crm/navigering.ts: `produktEllerTillagg`), och servern grindar likadant.
 */
export function KraverLeadsEllerTillagg({ bas = "/dashboard", children }: Readonly<{ bas?: string; children: React.ReactNode }>) {
  const { products } = useDashboard();
  const tillgang = useTillgang();
  return tillgang === "saknas" && !products.includes("leads") ? <TillaggSaknas bas={bas} /> : children;
}

/**
 * Helsidan i skalets form när tillägget saknas: vad Snajp CRM är, att det är ett
 * tillägg som ingår fritt under provperioden, och vägen vidare. Plattformsadmin
 * får veta var tillägget slås på; en kund att höra av sig till Snajp. Den andra
 * knappen leder till översikten, som öppnas utan tillägget. Översikten själv
 * visar helsidan utan den knappen (`tillOversikten={false}`) när arbetsytan
 * varken har tillägget, Leads eller Support: då finns inget annat att visa där.
 */
export function TillaggSaknas({ bas = "/dashboard", tillOversikten = true }: Readonly<{ bas?: string; tillOversikten?: boolean }>) {
  const { text } = useLocale();
  const admin = useDashboard().isPlatformAdmin;

  return (
    <Sida rubrik="Snajp CRM" utfyllnad="sida">
      <div className="pt-4">
        <Card padding={8} className="crm-kort">
          <section aria-labelledby="crm-tillagg-rubrik" className="mx-auto flex max-w-[36rem] flex-col items-center gap-4 py-6 text-center">
            <Objektikon ikon={Blocks} ton="ockra" storlek={32} />
            <h2 id="crm-tillagg-rubrik" className="font-sans text-[1.0625rem] font-semibold tracking-normal text-ink">
              {text({ sv: "Snajp CRM är inte påslaget för arbetsytan", en: "Snajp CRM is not turned on for this workspace" })}
            </h2>
            <div className="flex flex-col gap-3 text-[0.9375rem] leading-relaxed text-ink2">
                <p>
                  {text({
                    sv: "Snajp CRM samlar era bolag, kontaktpersoner och synken från ert CRM eller ekonomisystem på ett ställe. Det är ett tillägg till Snajp och ingår fritt under provperioden.",
                    en: "Snajp CRM gathers your companies, contacts and the sync from your CRM or accounting system in one place. It is an add-on to Snajp and is included free during the trial."
                  })}
                </p>
                <p>
                  {admin
                    ? text({
                        sv: "Arbetsytan har varken tillägget eller en pågående provperiod. Slå på tillägget under Admin, kunden, Tillägg.",
                        en: "The workspace has neither the add-on nor an ongoing trial. Turn the add-on on under Admin, the customer, Add-ons."
                      })
                    : text({
                        sv: "Arbetsytan har varken tillägget eller en pågående provperiod. Hör av er till Snajp på kontakt@snajp.se, så slår vi på det.",
                        en: "The workspace has neither the add-on nor an ongoing trial. Contact Snajp at kontakt@snajp.se and we will turn it on."
                      })}
                </p>
            </div>
            <div className="flex flex-wrap justify-center gap-2 pt-2">
              {admin ? (
                <Button variant="primary" label={text({ sv: "Till kunderna i Admin", en: "Go to customers in Admin" })} endContent={<Icon icon={ArrowRight} size="sm" />} href="/admin/kunder" />
              ) : (
                <Button variant="primary" label={text({ sv: "Mejla Snajp", en: "Email Snajp" })} href="mailto:kontakt@snajp.se" />
              )}
              {tillOversikten ? (
                <Button variant="secondary" label={text({ sv: "Till översikten", en: "Go to the overview" })} icon={<Icon icon={ArrowLeft} size="sm" />} href={`${bas}/oversikt`} />
              ) : null}
            </div>
          </section>
        </Card>
      </div>
    </Sida>
  );
}
