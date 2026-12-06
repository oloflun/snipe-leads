"use client";

import { usePathname } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Icon } from "@astryxdesign/core/Icon";
import { Kallank, kallrad } from "@/components/crm/app/installningar/kunskapsbas/Belagg";
import type { Hamtutfall as Utfall } from "@/lib/crm/foretaget";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { jsLagetext, kasseradText, lastMedJs, nyaOchAndrade, orsakText, perSlagText, slagnamn } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Vad en klar hämtning gjorde (P7, `skanning.utfall`), i webbplatsens kort:
 * sidorna, JavaScript-reserven, säljfaktan och det kontrollen kasserade.
 *
 * Det kunden måste veta står öppet: att säljfakta lades till direkt och är
 * ogranskade, att sidor inte gick att läsa (p7.md: "Visa dem ärligt"), att
 * fakta inte längre står på sidan, och tjänster som inte är bland kundens
 * produkter. Listorna (sidorna som föll, det kasserade) står bakom en
 * utfällning i samma form som stegspåret (`Utfallning` i admin/logg/Stegspar).
 */

function Utfallning({ titel, children }: Readonly<{ titel: string; children: React.ReactNode }>) {
  return (
    <Collapsible defaultIsOpen={false} chevronPosition="start" trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{titel}</span>}>
      <div className="pb-1 pl-6 pt-2">{children}</div>
    </Collapsible>
  );
}

const rad = "max-w-[75ch] text-[0.875rem] leading-6";

export function Hamtutfall({
  utfall,
  visaArtiklar,
  forslagPa = "nedanfor"
}: Readonly<{
  utfall: Utfall;
  visaArtiklar: () => void;
  /** Var förslagen står: under utfallet (fliken Förslag) eller på fliken Förslag (från Säljfakta). */
  forslagPa?: "nedanfor" | "flik";
}>) {
  const { text } = useLocale();
  const { isPlatformAdmin } = useDashboard();
  const vag = usePathname();
  const produktvag = `${(vag ?? "").replace(/\/kunskapsbas$/, "/iris")}?flik=saljer`;
  const sidor = utfall.sidor ?? null;
  const lasta = sidor?.lasta ?? [];
  const medJs = lasta.filter((s) => lastMedJs(s.via)).length;
  const olasbara = lasta.filter((s) => s.lasbar === false);
  const fallna = sidor?.fel ?? [];
  const ejLasta = [...(sidor?.blockerade ?? []), ...(sidor?.over_sidtaket ?? []), ...(sidor?.tiden_ute ?? []), ...(sidor?.over_anropstaket ?? [])];
  const js = utfall.js ?? null;
  const ejJs = js?.ej_hamtade ?? [];
  const salj = utfall.salj ?? null;
  const kasserade = salj?.kasserade ?? [];
  const foraldrade = salj?.foraldrade ?? [];
  const tjanster = salj?.foreslagna_produkter ?? [];
  const n = (x: number | undefined) => x ?? 0;

  // Sidorna: lästa, varav med JavaScript, och det som inte lästes.
  const sidtext: Localized =
    lasta.length === 1
      ? { sv: "1 sida lästes", en: "1 page was read" }
      : { sv: `${lasta.length} sidor lästes`, en: `${lasta.length} pages were read` };
  const delar: Localized[] = [sidtext];
  if (medJs) delar.push(medJs === 1 ? { sv: "1 med JavaScript", en: "1 with JavaScript" } : { sv: `${medJs} med JavaScript`, en: `${medJs} with JavaScript` });
  if (fallna.length) delar.push(fallna.length === 1 ? { sv: "1 gick inte att hämta", en: "1 could not be fetched" } : { sv: `${fallna.length} gick inte att hämta`, en: `${fallna.length} could not be fetched` });
  if (ejLasta.length) delar.push(ejLasta.length === 1 ? { sv: "1 lästes inte", en: "1 was not read" } : { sv: `${ejLasta.length} lästes inte`, en: `${ejLasta.length} were not read` });
  const sidmening = `${delar.map((d) => text(d)).join(", ")}.`;

  return (
    <div className="flex flex-col gap-2 border-t border-ink/[0.07] pt-3">
      <p className={`${rad} text-ink2`}>{sidmening}</p>

      {/* JavaScript-reserven: läget sägs när det betyder något, och sidorna den inte nådde visas ärligt. */}
      {ejJs.length > 0 ? (
        <div className="flex flex-col gap-1">
          <p className={`${rad} text-warning`}>
            {ejJs.length === 1
              ? text({ sv: "1 sida behövde JavaScript och gick inte att läsa. ", en: "1 page needed JavaScript and could not be read. " })
              : text({ sv: `${ejJs.length} sidor behövde JavaScript och gick inte att läsa. `, en: `${ejJs.length} pages needed JavaScript and could not be read. ` })}
            {js?.lage && js.lage !== "oppet" ? text(jsLagetext(js.lage, isPlatformAdmin)!) : null}
            {isPlatformAdmin && js?.lage === "fel" && n(js.misslyckade) > 0 ? text({ sv: ` ${n(js.misslyckade)} av ${n(js.anrop)} anrop gav inget svar.`, en: ` ${n(js.misslyckade)} of ${n(js.anrop)} requests gave no answer.` }) : null}
          </p>
          <Utfallning titel={text({ sv: "De här sidorna gick inte att läsa", en: "These pages could not be read" })}>
            <ul className="flex flex-col gap-1">
              {ejJs.map((u) => (
                <li key={u}>
                  <Kallank url={u} prefix={false} />
                </li>
              ))}
            </ul>
          </Utfallning>
        </div>
      ) : null}

      {fallna.length + ejLasta.length + olasbara.length > 0 ? (
        <Utfallning titel={text({ sv: "Sidor som inte gav någon text", en: "Pages that gave no text" })}>
          <ul className="flex flex-col gap-1 text-[0.8125rem] text-ink-muted">
            {fallna.map((s) => (
              <li key={`f-${s.url}`}>
                {kallrad(s.url)}
                {`: ${text(orsakText(s))}`}
              </li>
            ))}
            {olasbara.map((s) => (
              <li key={`o-${s.url}`}>
                {kallrad(s.url)}
                {text({ sv: ": ingen läsbar text", en: ": no readable text" })}
              </li>
            ))}
            {(sidor?.blockerade ?? []).map((u) => (
              <li key={`b-${u}`}>
                {kallrad(u)}
                {text({ sv: ": stängd för sökrobotar (robots.txt)", en: ": closed to crawlers (robots.txt)" })}
              </li>
            ))}
            {(sidor?.over_sidtaket ?? []).map((u) => (
              <li key={`s-${u}`}>
                {kallrad(u)}
                {text({ sv: ": rymdes inte inom sidtaket", en: ": did not fit within the page limit" })}
              </li>
            ))}
            {(sidor?.tiden_ute ?? []).map((u) => (
              <li key={`t-${u}`}>
                {kallrad(u)}
                {text({ sv: ": hanns inte med innan tiden tog slut", en: ": not reached before time ran out" })}
              </li>
            ))}
            {(sidor?.over_anropstaket ?? []).map((u) => (
              <li key={`a-${u}`}>
                {kallrad(u)}
                {text({ sv: ": lästes men rymdes inte i uttaget", en: ": read but did not fit in the extraction" })}
              </li>
            ))}
          </ul>
        </Utfallning>
      ) : null}

      {salj ? (
        <>
          <p className={`${rad} text-ink2`}>
            {n(salj.fakta) === 1
              ? text({ sv: "1 säljfaktum togs ut", en: "1 sales fact was extracted" })
              : text({ sv: `${n(salj.fakta)} säljfakta togs ut`, en: `${n(salj.fakta)} sales facts were extracted` })}
            {perSlagText(salj.per_slag, text) ? ` (${perSlagText(salj.per_slag, text)})` : ""}
            {". "}
            {salj.direkt && n(salj.tillagda) > 0
              ? n(salj.tillagda) === 1
                ? text({
                    sv: "1 lades till direkt i kunskapsbasen och är märkt Från webbplatsen tills ni granskat det.",
                    en: "1 was added directly to the knowledge base and is marked From the website until you have reviewed it."
                  })
                : text({
                    sv: `${n(salj.tillagda)} lades till direkt i kunskapsbasen och är märkta Från webbplatsen tills ni granskat dem.`,
                    en: `${n(salj.tillagda)} were added directly to the knowledge base and are marked From the website until you have reviewed them.`
                  })
              : n(salj.forslag) + n(salj.andrade) > 0
                ? text(nyaOchAndrade(n(salj.forslag), n(salj.andrade), forslagPa))
                : text({ sv: "Inget nytt jämfört med det som redan finns.", en: "Nothing new compared with what already exists." })}
            {salj.direkt && n(salj.tillagda) > 0 ? (
              <>
                {" "}
                <button type="button" className="crm-krocklank inline-flex items-center gap-1" onClick={visaArtiklar}>
                  {text({ sv: "Granska dem", en: "Review them" })}
                  <Icon icon={ArrowRight} size="xsm" color="inherit" />
                </button>
              </>
            ) : null}
          </p>
          {n(salj.kasserade_antal) > 0 ? (
            <Utfallning
              titel={
                n(salj.kasserade_antal) === 1
                  ? text({ sv: "1 faktum kasserades i kontrollen mot sidan", en: "1 fact was discarded in the check against the page" })
                  : text({ sv: `${n(salj.kasserade_antal)} fakta kasserades i kontrollen mot sidan`, en: `${n(salj.kasserade_antal)} facts were discarded in the check against the page` })
              }
            >
              <ul className="flex flex-col gap-2">
                {kasserade.map((k, i) => (
                  <li key={`${i}-${k.text}`} className="flex flex-col gap-0.5 text-[0.8125rem] leading-5">
                    <span className="text-ink2">{k.text}</span>
                    <span className="text-ink-muted">
                      {text(kasseradText(k.kod, k.skal))}
                      {k.slag && slagnamn(k.slag) ? ` ${text(slagnamn(k.slag)!)}.` : ""}
                    </span>
                  </li>
                ))}
                {n(salj.kasserade_antal) > kasserade.length ? (
                  <li className="text-[0.8125rem] text-ink-muted">
                    {text({ sv: `Och ${n(salj.kasserade_antal) - kasserade.length} till.`, en: `And ${n(salj.kasserade_antal) - kasserade.length} more.` })}
                  </li>
                ) : null}
              </ul>
            </Utfallning>
          ) : null}
          {foraldrade.length > 0 ? (
            <div className="flex flex-col gap-1">
              <p className={`${rad} text-warning`}>
                {foraldrade.length === 1
                  ? text({ sv: "1 faktum står inte kvar på sidan. Det är inte borttaget: läs det och ta bort det om det inte gäller längre.", en: "1 fact is no longer on the page. It has not been removed: read it and delete it if it no longer applies." })
                  : text({ sv: `${foraldrade.length} fakta står inte kvar på sidan. De är inte borttagna: läs dem och ta bort det som inte gäller längre.`, en: `${foraldrade.length} facts are no longer on the page. They have not been removed: read them and delete what no longer applies.` })}
              </p>
              <Utfallning titel={text({ sv: "Står inte kvar på sidan", en: "No longer on the page" })}>
                <ul className="flex flex-col gap-2">
                  {foraldrade.map((f, i) => (
                    <li key={`${i}-${f.citat}`} className="flex flex-col gap-0.5 text-[0.8125rem] leading-5">
                      <span className="text-ink2">{f.title ? `${f.title}: ${f.text ?? ""}` : f.text}</span>
                      {f.source_url ? <Kallank url={f.source_url} /> : null}
                    </li>
                  ))}
                </ul>
              </Utfallning>
            </div>
          ) : null}
          {tjanster.length > 0 ? (
            <p className={`${rad} text-ink2`}>
              {tjanster.length === 1
                ? text({ sv: `Webbplatsen tar upp en tjänst som inte är bland era produkter: ${tjanster[0].namn}. `, en: `The website mentions a service that is not among your products: ${tjanster[0].namn}. ` })
                : text({ sv: `Webbplatsen tar upp tjänster som inte är bland era produkter: ${tjanster.map((t) => t.namn).join(", ")}. `, en: `The website mentions services that are not among your products: ${tjanster.map((t) => t.namn).join(", ")}. ` })}
              {text({ sv: "Iris använder deras fakta först när de är produkter. ", en: "Iris uses their facts only once they are products. " })}
              <a href={produktvag} className="crm-krocklank inline-flex items-center gap-1">
                {text({ sv: "Till era produkter", en: "To your products" })}
                <Icon icon={ArrowRight} size="xsm" color="inherit" />
              </a>
            </p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
