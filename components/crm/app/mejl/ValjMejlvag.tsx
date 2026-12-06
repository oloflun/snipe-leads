"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { useToast } from "@astryxdesign/core/Toast";
import { useSkaletsAtgarder } from "@/components/crm/app/Skalet";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { sektionsvag } from "@/lib/crm/installningar";
import { MEJLRUTAN_OMFORSOK_MS, farValjaMejlvag, mejlrutansLage, type Mejloversikt, type Mejlrutelage } from "@/lib/crm/mejl";
import { useLocale } from "@/lib/i18n";
import { Mejlval, useMejlval } from "./Mejlval";
import { useMejloversikt } from "./kalla";

/**
 * Rutan Välj hur ni skickar (tillägg A till planen, Antons besked 2026-12-04).
 *
 * Ramen bär den, som frågan om autopiloten (iris/AutopilotForslag.tsx), så att
 * den kommer på vilken sida ägaren än står när hen loggar in. Den visas när
 * kunden har Leads och ännu inte valt hur mejlen skickas, och den går inte att
 * stänga utan ett val: ingen stängknapp, inget Escape och inget klick utanför
 * (`purpose="required"`). Utan valet går inget utskick, och det ska ägaren veta
 * innan hen godkänner sitt första utkast, inte efter.
 *
 * Bara den som får välja ser rutan (lib/crm/mejl.ts: `visaMejlrutan`): inte
 * säljare och läsare, som i stället ser kravet på Godkänn med texten att en
 * admin behöver välja, inte plattformsadmin under ett kundbesök eller i
 * demovyn, och aldrig den publika demon. Den som inte får välja läser inte ens
 * översikten.
 *
 * Valet är samma som på sidan Inställningar › Mejl (`Mejlval`). Tills en egen
 * domän eller en inkorg är klar går mejlen från kundens Snajp-adress, och valet
 * säger det. Den som valt inkorg eller egen domän förs till sidan Mejl, där
 * nästa steg står.
 *
 * Föll läsningen av översikten prövar rutan igen efter en stund och vid varje
 * sidbyte; förut visades den aldrig den sessionen. Läget går till ramen
 * (`onLage`), som ritar frågan om autopiloten först när rutan är stängd
 * (granskningen av P2 2026-12-05, fynd 17).
 */
export function ValjMejlvag({ bas, onLage }: Readonly<{ bas: string; onLage?: (l: Mejlrutelage) => void }>) {
  const lage = useDashboard();
  const far = lage.products.includes("leads") && farValjaMejlvag(lage);
  const { oversikt, fel, hamta, satt } = useMejloversikt(far);
  const sidan = usePathname();
  const rutelage = mejlrutansLage(lage, oversikt);

  useEffect(() => {
    onLage?.(rutelage);
  }, [rutelage, onLage]);

  // Efter ett fel: en ny läsning efter en stund. Sidbytet nedan läser också om.
  useEffect(() => {
    if (!fel || oversikt) return;
    const t = window.setTimeout(() => void hamta(), MEJLRUTAN_OMFORSOK_MS);
    return () => window.clearTimeout(t);
  }, [fel, oversikt, hamta]);

  useEffect(() => {
    if (fel && !oversikt) void hamta();
    // Bara sidbytet ska trigga: felet och läsningen har sin egen effekt ovan.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sidan]);

  if (rutelage !== "oppen" || !oversikt) return null;
  return <Ruta o={oversikt} satt={satt} bas={bas} />;
}

function Ruta({ o, satt, bas }: Readonly<{ o: Mejloversikt; satt: (o: Mejloversikt) => void; bas: string }>) {
  const { text } = useLocale();
  const visaToast = useToast();
  const router = useRouter();
  const { userEmail } = useDashboard();
  const { loggaUt } = useSkaletsAtgarder();
  const lage = useMejlval(o, userEmail);

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    const val = lage.val;
    const ny = await lage.spara();
    if (!ny) return;
    // Rutan försvinner när översikten bär valet (`visaMejlrutan`).
    satt(ny);
    const fran = ny.idag.fran_adress;
    visaToast({
      body: fran
        ? text({ sv: `Sparat. Era mejl går från ${fran}.`, en: `Saved. Your emails go from ${fran}.` })
        : text({ sv: "Sparat. Gör klart sättet under Inställningar, Mejl, så går mejlen ut.", en: "Saved. Finish setting it up under Settings, Email, and the emails will go out." }),
      uniqueID: "crm-mejlval-sparat"
    });
    // Nästa steg för inkorgen och domänen står på sidan Mejl. Snajp-adressen är klar direkt.
    if (val === "inkorg" && !ny.satt.inkorg.klar) router.push(`${sektionsvag(bas, "mejl")}#mejl-inkorgar`);
    else if (val === "egen_doman" && !ny.satt.egen_doman.klar) router.push(`${sektionsvag(bas, "mejl")}#mejl-satt`);
  }

  return (
    <Dialog isOpen purpose="required" onOpenChange={() => undefined} width={600} className="crm-mejlvalsruta">
      <form onSubmit={spara} noValidate>
        <Layout
          header={
            <DialogHeader
              title={text({ sv: "Välj hur ni skickar", en: "Choose how you send" })}
              subtitle={text({
                sv: "Inget mejl går ut förrän ni valt. Körningar och utkast fungerar som vanligt, och valet går att byta när som helst under Inställningar, Mejl.",
                en: "No email goes out until you have chosen. Runs and drafts work as usual, and you can change the choice at any time under Settings, Email."
              })}
            />
          }
          content={
            <LayoutContent>
              <div className="flex flex-col gap-4">
                <Mejlval
                  oversikt={o}
                  lage={lage}
                  skriv={{ far: true, skal: null }}
                  etikett={text({ sv: "Välj hur ni skickar", en: "Choose how you send" })}
                />
                {lage.fel ? (
                  <Banner
                    status="error"
                    container="card"
                    title={text({ sv: "Valet gick inte att spara", en: "The choice could not be saved" })}
                    description={text(lage.fel)}
                  />
                ) : null}
              </div>
            </LayoutContent>
          }
          footer={
            <LayoutFooter>
              <div className="flex w-full flex-wrap items-center gap-2">
                {/* Rutan stängs inte utan ett val, men den som hamnat fel ska kunna lämna kontot. */}
                <button
                  type="button"
                  className="mr-auto text-[0.8125rem] text-ink-muted underline underline-offset-2 hover:text-ink disabled:opacity-60"
                  onClick={() => void loggaUt()}
                  disabled={lage.sparar}
                >
                  {text({ sv: "Logga ut", en: "Sign out" })}
                </button>
                <Button type="submit" variant="primary" label={text({ sv: "Spara valet", en: "Save the choice" })} isLoading={lage.sparar} />
              </div>
            </LayoutFooter>
          }
        />
      </form>
    </Dialog>
  );
}
