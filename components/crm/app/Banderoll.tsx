"use client";

import { useState } from "react";
import { Eye, EyeOff, FlaskConical, Glasses } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Offlinerad } from "@/components/crm/app/Appen";
import { useSkaletsAtgarder } from "@/components/crm/app/Skalet";
import { mejlaOss } from "@/components/marketing/copy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { provperiodAdress, useArendegrans, useTestlagesgrans } from "@/components/crm/app/testlage/TestlageKalla";
import { registreringsadress } from "@/lib/crm/registrering";
import { harIngenInsyn } from "@/lib/snajp/omfangsrubriker";
import { useLocale } from "@/lib/i18n";

/**
 * Banderollen (NYTT MÖNSTER, SK-076 till SK-079, AD-009): en fast rad överst i
 * bladet som säger i vilket läge man tittar, på varje vy, eftersom skalet bär den.
 *
 * - **Kundbesök** (`impersonation`): "Du testar som <kund>", i ockra, med
 *   Avsluta besöket. Kundbesöket visar kundens riktiga uppgifter i exakt samma
 *   gränssnitt som den egna arbetsytan; utan banderollen går lägena inte att skilja.
 * - **Läsroll** (`arLasare`): lugn och neutral. Läsaren gör inget fel; raden
 *   förklarar varför knappar är avstängda.
 * - **Vybyte** (menyns Admin och Demo, `vybyte` i Skalet.tsx): förloppet, och
 *   felet med Försök igen när server actionen inte bytte.
 * - **Demo**: en demoarbetsyta (`isDemo`) får begränsningen och Kontakta oss,
 *   adminens demovy (`vy === "demo"`) bara märkningen.
 * - **Den publika demon** (`publikDemo`, /demo): att bolagen är påhittade och
 *   att inget sparas, med två vägar till ett eget konto: Starta provperioden
 *   (huvudvägen) och Skapa testkonto, båda till registreringen med valet
 *   förifyllt (lib/crm/registrering.ts). Ramen säger det, inte läget: demon har
 *   ingen session att läsa det ur.
 * - **Testläget** (steg 7 C, `useTestlage().last`): att inget skickas och inget
 *   kopplas, körningar kvar i dag och Starta provperioden (bara för den som får
 *   starta den). Går inte att stänga: läget är ett tillstånd, inte ett besked.
 *   Står i stället för demoarbetsytans rad, som en testkund annars hade fått
 *   (testkunden skapas med `is_demo`).
 *
 * Ritregel, inte grind: spärrarna sitter i proxyn och i `aktivVy()`. Nästa
 * läge som behöver en rad överst lägger en gren här, inte en egen ruta i vyn.
 * Formen: Astryx `Banner` som sektion, en rad på bred skärm (crm.css: .crm-banderoll).
 *
 * Offline (steg 5.18, SK-152) är inget läge man tittar i utan ett tillstånd hos
 * nätet, och kan gälla samtidigt som ett av lägena ovan: den raden står därför
 * överst, ovanför lägets rad, och bara när webbläsaren saknar nät (Appen.tsx). Den
 * har en egen ton (.crm-banderoll-offline), aldrig kundbesökets ockra.
 */
export function Banderoll(props: Readonly<{ publikDemo?: boolean; bas?: string }>) {
  return (
    <>
      <Offlinerad publikDemo={props.publikDemo === true} />
      <Lagesrad {...props} />
    </>
  );
}

function Lagesrad({ publikDemo = false, bas = "/dashboard" }: Readonly<{ publikDemo?: boolean; bas?: string }>) {
  const { text } = useLocale();
  const { impersonation, arLasare, isDemo, vy, products, roll, insyn } = useDashboard();
  const { bytVy, vybyte, bytVyMedBesked, glomVybyte } = useSkaletsAtgarder();
  const testlage = useTestlage();
  const grans = useTestlagesgrans("iris");
  const arenden = useArendegrans();
  const [avslutar, setAvslutar] = useState(false);
  const [fel, setFel] = useState(false);

  // Vyväxeln i menyn (Admin, Demo): förloppet och felet, före läget man lämnar.
  if (vybyte) {
    const mal = vybyte.varde === "demo" ? text({ sv: "Demo", en: "Demo" }) : text({ sv: "Admin", en: "Admin" });
    return (
      <div role="status" className="crm-banderoll">
        {vybyte.lage === "pagar" ? (
          <Banner
            status="info"
            container="section"
            icon={<Spinner size="sm" label={text({ sv: "Byter vy", en: "Switching view" })} />}
            title={text({ sv: `Byter till ${mal}.`, en: `Switching to ${mal}.` })}
          />
        ) : (
          <Banner
            status="error"
            container="section"
            title={text({ sv: `Vyn gick inte att byta till ${mal}.`, en: `The view could not be switched to ${mal}.` })}
            description={text({ sv: "Ladda om sidan och försök igen. Har du loggats ut, logga in igen.", en: "Reload the page and try again. If you have been signed out, sign in again." })}
            endContent={
              <>
                <Button size="sm" variant="secondary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => bytVyMedBesked(vybyte.varde)} />
                <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={glomVybyte} />
              </>
            }
          />
        )}
      </div>
    );
  }

  if (impersonation) {
    return (
      <div role="status" className="crm-banderoll crm-banderoll-besok">
        <Banner
          status="warning"
          container="section"
          icon={<Icon icon={Eye} size="sm" color="inherit" />}
          title={
            <>
              {text({ sv: "Du testar som ", en: "You are testing as " })}
              <strong className="font-semibold">{impersonation.namn}</strong>.
            </>
          }
          description={
            fel
              ? text({ sv: "Besöket gick inte att avsluta. Försök igen.", en: "The visit could not be ended. Try again." })
              : text({
                  sv: "Allt du kör här är test och syns inte på kundens riktiga profil. Inga skärmdumpar.",
                  en: "Everything you run here is a test and is not visible on the customer's real profile. No screenshots."
                })
          }
          endContent={
            <Button
              size="sm"
              variant="secondary"
              label={text({ sv: "Avsluta besöket", en: "End the visit" })}
              isLoading={avslutar}
              onClick={async () => {
                setAvslutar(true);
                setFel(false);
                const bytt = await bytVy("admin").catch(() => false);
                // Lyckat byte laddar om sidan; annars står knappen kvar med beskedet.
                if (!bytt) {
                  setAvslutar(false);
                  setFel(true);
                }
              }}
            />
          }
        />
      </div>
    );
  }

  // Säljaren eller läsaren utan insyn (planen P11, granskningen S1): listorna är tomma med flit.
  if (!impersonation && harIngenInsyn(roll, insyn)) {
    return (
      <div role="status" className="crm-banderoll crm-banderoll-lasroll">
        <Banner
          status="info"
          container="section"
          icon={<Icon icon={EyeOff} size="sm" color="inherit" />}
          title={text({ sv: "Du har ingen insyn ännu.", en: "You have no access to any products yet." })}
          description={text({
            sv: "Be ägaren eller en admin att välja produkter åt dig under Inställningar › Team. Tills dess är listorna tomma.",
            en: "Ask the owner or an admin to choose products for you under Settings › Team. Until then the lists are empty."
          })}
        />
      </div>
    );
  }

  if (arLasare) {
    return (
      <div role="status" className="crm-banderoll crm-banderoll-lasroll">
        <Banner
          status="info"
          container="section"
          icon={<Icon icon={Glasses} size="sm" color="inherit" />}
          title={text({ sv: "Du har läsbehörighet.", en: "You have read access." })}
          description={
            <>
              {text({
                sv: "Du ser arbetet inom din insyn, men kan inte ändra något.",
                en: "You see the work within your access, but cannot change anything."
              })}
              {/* Läsrollen går före testlägets rad, så att en läsare i en testarbetsyta också får veta läget (granskningens fynd 6). */}
              {testlage.last ? ` ${text({ sv: "Arbetsytan är i testläge: inget skickas och inget kopplas.", en: "The workspace is in test mode: nothing is sent and nothing is connected." })}` : null}
            </>
          }
        />
      </div>
    );
  }

  // Den publika demon (/demo): samma demomärkning som adminens demokonto (ockra, kolven), med
  // vad läget innebär och vägen till ett eget konto (Anton 2026-12-02). Besökaren ska veta att
  // allt är exempeldata och att inget skickas på riktigt.
  if (publikDemo) {
    return (
      <div role="status" className="crm-banderoll crm-banderoll-demo">
        <Banner
          status="warning"
          container="section"
          icon={<Icon icon={FlaskConical} size="sm" color="inherit" />}
          title={text({ sv: "Demoläge med exempeldata.", en: "Demo mode with example data." })}
          description={text({
            sv: "Prova fritt. Bolagen är påhittade och inget skickas på riktigt.",
            en: "Try it freely. The companies are made up and nothing is actually sent."
          })}
          endContent={
            <>
              <Button
                size="sm"
                variant="primary"
                label={text({ sv: "Starta provperioden", en: "Start the trial" })}
                href={registreringsadress("provperiod")}
              />
              <Button
                size="sm"
                variant="secondary"
                label={text({ sv: "Skapa testkonto", en: "Create a test account" })}
                href={registreringsadress("testa")}
              />
            </>
          }
        />
      </div>
    );
  }

  // Testläget (steg 7 C): testkunden kör med sina egna uppgifter, men inget skickas och inget kopplas.
  // Samma form och ton som demons rad. Ingen stängknapp: läget gäller tills provperioden startar.
  if (testlage.last) {
    // Kort med flit (orkestratören 2026-12-03): titeln, antalet körningar och vägen vidare. Under 640 px står
    // bara antalet kvar (`sm:inline`), så att banderollen ryms i tre rader plus knappen på telefon.
    const vidare = testlage.agare
      ? text({ sv: "Starta provperioden för att testa alla funktioner i två månader.", en: "Start the trial to try every feature for two months." })
      : text({ sv: "Arbetsytans ägare kan starta provperioden.", en: "The workspace owner can start the trial." });
    // Räkna det arbetsytan har (Anton 2026-12-03): körningarna för Leads, supportärendena för Support,
    // båda i en mening när arbetsytan har båda. Ett nått tak säger när det nollställs; det andra talet står kvar.
    const harSupport = products.includes("support");
    const harLeads = products.includes("leads") || !harSupport;
    const tid = grans.nollstalls ?? arenden.nollstalls;
    const kDel = text({ sv: `${grans.kvar ?? grans.perDygn} av ${grans.perDygn} körningar`, en: `${grans.kvar ?? grans.perDygn} of ${grans.perDygn} runs` });
    const aDel = text({ sv: `${arenden.kvar ?? arenden.perDygn} av ${arenden.perDygn} supportärenden`, en: `${arenden.kvar ?? arenden.perDygn} of ${arenden.perDygn} support cases` });
    const kvarIdag = text({ sv: " kvar i dag.", en: " left today." });
    const nyaTid = tid
      ? text({ sv: `Nya går att starta ${tid}.`, en: `New ones can start ${tid}.` })
      : text({ sv: "Nya går att starta efter midnatt.", en: "New ones can start after midnight." });
    const kSlut = harLeads && grans.slut;
    const aSlut = harSupport && arenden.slut;
    const raknat =
      kSlut && aSlut
        ? `${text({ sv: `Dagens ${grans.perDygn} körningar och ${arenden.perDygn} supportärenden är gjorda.`, en: `Today's ${grans.perDygn} runs and ${arenden.perDygn} support cases are used.` })} ${nyaTid}`
        : kSlut
          ? `${text({ sv: `Dagens ${grans.perDygn} körningar är gjorda.`, en: `Today's ${grans.perDygn} runs are used.` })} ${nyaTid}${harSupport ? ` ${aDel}${kvarIdag}` : ""}`
          : aSlut
            ? `${text({ sv: `Dagens ${arenden.perDygn} supportärenden är gjorda.`, en: `Today's ${arenden.perDygn} support cases are used.` })} ${nyaTid}${harLeads ? ` ${kDel}${kvarIdag}` : ""}`
            : harLeads && harSupport
              ? `${kDel}${text({ sv: " och ", en: " and " })}${aDel}${kvarIdag}`
              : `${harLeads ? kDel : aDel}${kvarIdag}`;
    // Innan svaret kommit: bara titeln.
    const lage: React.ReactNode = !testlage.laddat ? undefined : !testlage.testlage ? (
      text({ sv: "Läget gick inte att läsa just nu, så arbetsytan visas som i testläget. Ladda om sidan om en stund.", en: "The mode could not be read just now, so the workspace is shown as in test mode. Reload the page in a moment." })
    ) : kSlut || aSlut ? (
      raknat
    ) : (
      <>
        {raknat}
        <span className="hidden sm:inline"> {vidare}</span>
      </>
    );
    return (
      <div role="status" className="crm-banderoll crm-banderoll-demo">
        <Banner
          status="warning"
          container="section"
          icon={<Icon icon={FlaskConical} size="sm" color="inherit" />}
          title={text({ sv: "Testläge: inget skickas och inget kopplas.", en: "Test mode: nothing is sent and nothing is connected." })}
          description={lage}
          endContent={
            testlage.agare ? (
              <Button size="sm" variant="secondary" label={text({ sv: "Starta provperioden", en: "Start the trial" })} href={provperiodAdress(bas)} />
            ) : undefined
          }
        />
      </div>
    );
  }

  if (isDemo || vy === "demo") {
    // Adminens demovy bär bara märkningen; en demoarbetsyta också begränsningen och vägen ut.
    const arbetsyta = isDemo && vy !== "demo";
    return (
      <div role="status" className="crm-banderoll crm-banderoll-demo">
        <Banner
          status="warning"
          container="section"
          icon={<Icon icon={FlaskConical} size="sm" color="inherit" />}
          title={text({ sv: "Demo", en: "Demo" })}
          description={
            arbetsyta
              ? text({ sv: "Du testar Snajp med ett begränsat antal körningar.", en: "You are trying Snajp with a limited number of runs." })
              : undefined
          }
          endContent={arbetsyta ? <Button size="sm" variant="secondary" label={text({ sv: "Kontakta oss", en: "Contact us" })} href={mejlaOss()} /> : undefined}
        />
      </div>
    );
  }

  return null;
}
