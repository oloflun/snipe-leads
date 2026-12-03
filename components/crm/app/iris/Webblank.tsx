"use client";

/**
 * Tillägget Spårad webbplatslänk i Erbjudanden (docs/crm/SPARAD-LANK.md).
 *
 * Inget av det här är en ny ruta ovanpå sidan. Inställningen bor i samma dialog som demolänken
 * (knappen i sidhuvudet heter då "Länk i mejlen"), eftersom det är samma rad i mejlet och ett
 * mejl bär en länk. Besöken står i samma blad som erbjudandena och strukturen, under en
 * `Avsnittsrubrik` i samma röst, där listan över demobesök stod innan den flyttade till
 * Admin-översikten. Leadets historik visar samma händelser (LeadHistorik.tsx, `webbesok`).
 *
 * Grinden sitter i backenden: utan tillägget svarar `GET /leads/webblank` bara
 * `{ tillagg: false }`, och då ritas ingenting här.
 */

import { useCallback, useEffect, useState } from "react";
import { Globe, MousePointerClick, Sparkles, Tag, Users } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Avsnittsrubrik } from "@/components/crm/app/iris/Erbjudanden";
import { Kolumnrubrik, Kopierbar, Postchip, useSmal } from "@/components/crm/app/kit";
import { TIDSZON } from "@/components/crm/app/Tradvy";
import { CrmFel } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { BESOKSRAD, PROVLANK_VAG, WEBBLANK_VAG, besoksrad, harAdress, type Webbbesokare, type Webblanksvar } from "@/lib/crm/iris/webblank";
import { useLocale } from "@/lib/i18n";

const URL_MAX = 300;
const SYNLIGA = 25;

export type Webblankslage = Extract<Webblanksvar, { tillagg: true }>;

/** Tilläggets läge, hämtat en gång per sida. `null` medan det hämtas, eller när tillägget saknas eller svaret föll. */
export function useWebblank(): { lage: Webblankslage | null; hamta: () => Promise<void> } {
  const [lage, setLage] = useState<Webblankslage | null>(null);
  const hamta = useCallback(async () => {
    try {
      const svar = await irisAnrop<Webblanksvar>(WEBBLANK_VAG);
      setLage(svar && svar.tillagg ? svar : null);
    } catch {
      // Ett svar som faller visar sidan som utan tillägget: inget av det här ritas.
      setLage(null);
    }
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);
  return { lage, hamta };
}

/**
 * Webbplatsens del av dialogen: adressen (en för alla eller en per produkt), raden att lägga på
 * sajten, om raden hörts av, och en provlänk. Fälten ägs av dialogen, som sparar dem med demolänken.
 */
export function WebbplatsFalt({
  lage,
  nycklar,
  falt,
  setFalt,
  lasta,
  uppdatera
}: Readonly<{
  lage: Webblankslage;
  nycklar: string[];
  falt: Record<string, string>;
  setFalt: (f: (forra: Record<string, string>) => Record<string, string>) => void;
  lasta: boolean;
  uppdatera: () => Promise<void>;
}>) {
  const { text } = useLocale();
  const [provar, setProvar] = useState(false);
  const [provat, setProvat] = useState(false);
  const [provfel, setProvfel] = useState<string | null>(null);
  const sparad = harAdress(lage.webbplats);

  // Efter en provlänk: läget hämtas igen när kunden kommer tillbaka till fliken.
  useEffect(() => {
    if (!provat) return;
    const tillbaka = () => void uppdatera();
    window.addEventListener("focus", tillbaka);
    return () => window.removeEventListener("focus", tillbaka);
  }, [provat, uppdatera]);

  async function prova() {
    if (provar) return;
    setProvar(true);
    setProvfel(null);
    // Fliken öppnas i klicket, så att webbläsaren inte stoppar den; adressen sätts när den kommit.
    const flik = window.open("", "_blank");
    try {
      const { lank } = await irisAnrop<{ lank: string }>(PROVLANK_VAG, { method: "POST" });
      if (flik) {
        flik.opener = null;
        flik.location.href = lank;
      } else {
        window.open(lank, "_blank", "noopener");
      }
      setProvat(true);
    } catch (e) {
      flik?.close();
      setProvfel(text(e instanceof CrmFel ? e.text : { sv: "Provlänken gick inte att skapa.", en: "The test link could not be created." }));
    } finally {
      setProvar(false);
    }
  }

  return (
    <section aria-labelledby="crm-webbplatslank" className="flex flex-col gap-4 border-t border-ink/[0.08] pt-5">
      <div className="flex flex-col gap-1">
        <h3 id="crm-webbplatslank" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
          {text({ sv: "Er webbplats", en: "Your website" })}
        </h3>
        <Text type="supporting" color="secondary">
          {text({
            sv: "Mejlet kan länka direkt till er egen sajt i stället för till demon, och ni ser vilka mottagare som besökt den. Har en produkt en adress här står den i stället för demolänken: ett mejl bär en länk.",
            en: "The email can link straight to your own site instead of the demo, and you see which recipients visited it. When a product has an address here it replaces the demo link: an email carries one link."
          })}
        </Text>
      </div>
      {nycklar.map((p) => (
        <TextInput
          key={p || "alla"}
          type="url"
          label={p ? text({ sv: `Adress till er webbplats för ${p}`, en: `Address of your website for ${p}` }) : text({ sv: "Adress till er webbplats", en: "Address of your website" })}
          placeholder="https://exempelbolaget.test"
          value={falt[p] ?? ""}
          onChange={(v) => setFalt((f) => ({ ...f, [p]: v.slice(0, URL_MAX) }))}
          isDisabled={lasta}
          width="100%"
        />
      ))}
      {lage.skriptrad ? (
        <div className="flex flex-col gap-1.5">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Lägg den här raden på varje sida länken kan leda till, före </body>. Har ni redan Snajps chatt på sajten behövs den inte.",
              en: "Put this line on every page the link can lead to, before </body>. If you already have Snajp's chat on the site, it is not needed."
            })}
          </Text>
          <Kopierbar varde={lage.skriptrad} label={text({ sv: "Kopiera raden", en: "Copy the line" })} />
          <Text type="supporting" color="secondary">
            {text({
              sv: "Raden sätter inga kakor och sparar ingenting i besökarens webbläsare. Den gör bara något när sidan öppnas från en länk i ett av era mejl.",
              en: "The line sets no cookies and stores nothing in the visitor's browser. It only does something when the page is opened from a link in one of your emails."
            })}
          </Text>
        </div>
      ) : null}
      <div role="status" className="flex flex-col gap-2">
        <Banner
          status={lage.skript_hort ? "success" : "warning"}
          container="card"
          title={
            lage.skript_hort ? (
              <span>
                {text({ sv: "Raden på er sajt hördes senast av ", en: "The line on your site was last heard from " })}
                <Timestamp timezoneID={TIDSZON} value={lage.skript_hort} format="date_time" />.
              </span>
            ) : (
              text({ sv: "Raden på er sajt har inte hörts av än.", en: "The line on your site has not been heard from yet." })
            )
          }
          description={
            lage.skript_hort
              ? undefined
              : text({
                  sv: "Utan den ser ni inga besök, och inte heller att länken öppnats. Spara adressen, lägg raden på sajten och prova.",
                  en: "Without it you see no visits, and not even that the link was opened. Save the address, put the line on the site and try it."
                })
          }
        />
        {provat ? (
          <Text type="supporting" color="secondary">
            {text({
              sv: "Er sida öppnades i en ny flik. Klicka någonstans på den och kom sedan tillbaka hit. Provet räknas aldrig som en mottagares besök.",
              en: "Your page opened in a new tab. Click anywhere on it and then come back here. The test never counts as a recipient's visit."
            })}
          </Text>
        ) : null}
        {provat && !lage.skript_hort ? (
          // Provet gjordes men raden har inte hörts: de vanliga skälen, eftersom Snajp inte kan se vilket det är.
          <Text type="supporting" color="secondary">
            {text({
              sv: "Hörs raden inte av efter provet: kontrollera att den står på sidan, att sajtens säkerhetsinställningar (Content-Security-Policy) släpper in Snajps adress, och att inget tillägg i webbläsaren eller på sajten tar bort sidans adress (origin) ur anropet. Utan den kan besök inte tas emot.",
              en: "If the line is not heard after the test: check that it is on the page, that the site's security settings (Content-Security-Policy) let in Snajp's address, and that nothing in the browser or on the site strips the page's address (origin) from the request. Without it visits cannot be received."
            })}
          </Text>
        ) : null}
        {provfel ? <Banner status="error" container="card" title={provfel} /> : null}
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="secondary"
            icon={<Icon icon={Globe} size="sm" />}
            label={text({ sv: "Prova raden", en: "Test the line" })}
            isLoading={provar}
            isDisabled={lasta || !sparad}
            tooltip={!sparad ? text({ sv: "Spara adressen först.", en: "Save the address first." }) : undefined}
            onClick={() => void prova()}
          />
          {provat ? <Button size="sm" variant="ghost" label={text({ sv: "Kontrollera igen", en: "Check again" })} onClick={() => void uppdatera()} /> : null}
        </div>
      </div>
    </section>
  );
}

/** Vilka som öppnat länken till kundens webbplats och vilka som besökt den, i Erbjudandens blad. */
export function WebbBesokare({ lage, bas }: Readonly<{ lage: Webblankslage; bas: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [alla, setAlla] = useState(false);
  const besokare = lage.besokare;
  const synliga = alla ? besokare : besokare.slice(0, SYNLIGA);
  const leadHref = (b: Webbbesokare) => (b.prospect_id ? `${bas}/leads/alla?lead=${encodeURIComponent(b.prospect_id)}` : undefined);

  const lageText = (b: Webbbesokare) => {
    const rad = besoksrad(b);
    return rad === "besokt" ? (
      <span className="text-[0.875rem] font-semibold text-ink">
        {b.besok > 1
          ? text({ sv: `Besökt ${tal(b.besok)} gånger, senast `, en: `Visited ${tal(b.besok)} times, last ` })
          : text({ sv: "Besökt ", en: "Visited " })}
        {b.senaste_besok ? <Timestamp timezoneID={TIDSZON} value={b.senaste_besok} format="date_time" /> : null}
      </span>
    ) : (
      <span className="text-[0.8125rem] text-ink-muted">{text(BESOKSRAD[rad])}</span>
    );
  };
  const mottagare = (b: Webbbesokare) => [b.kontakt, b.epost].filter(Boolean).join(", ");

  const kolumner: TableColumn<Webbbesokare & { nyckel: string }>[] = [
    {
      key: "foretag",
      header: <Kolumnrubrik ikon={Users}>{text({ sv: "Bolag och mottagare", en: "Company and recipient" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 240 }),
      renderCell: (b) => (
        <span className="flex min-w-0 flex-col items-start">
          <Postchip namn={b.foretag ?? text({ sv: "Okänt bolag", en: "Unknown company" })} href={leadHref(b)} />
          {mottagare(b) ? <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{mottagare(b)}</span> : null}
        </span>
      )
    },
    {
      key: "erbjudande",
      header: <Kolumnrubrik ikon={Sparkles}>{text({ sv: "Erbjudande", en: "Offer" })}</Kolumnrubrik>,
      width: pixel(200),
      renderCell: (b) => <span className="text-[0.875rem] text-ink2">{b.erbjudande || "-"}</span>
    },
    {
      key: "klick",
      header: <Kolumnrubrik ikon={MousePointerClick}>{text({ sv: "Senast öppnad", en: "Last opened" })}</Kolumnrubrik>,
      width: pixel(220),
      renderCell: (b) => (
        <span className="text-[0.875rem] tabular-nums text-ink2">
          {b.senaste_klick ? <Timestamp timezoneID={TIDSZON} value={b.senaste_klick} format="date_time" /> : "-"}
          <span className="text-ink-muted"> ({tal(b.klick)})</span>
        </span>
      )
    },
    { key: "lage", header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(320), renderCell: lageText }
  ];

  return (
    <section aria-labelledby="webbesok">
      <Avsnittsrubrik
        id="webbesok"
        titel={text({ sv: "Vilka har besökt er webbplats", en: "Who has visited your website" })}
        om={text({
          sv: "Besökt betyder att någon klickat, skrivit eller skrollat på er sajt efter att ha öppnat länken i mejlet. Öppnad betyder bara att sidan laddats, och det kan vara mottagarens e-postskydd. Den som fått mejlet vidarebefordrat räknas som mottagaren.",
          en: "Visited means someone clicked, typed or scrolled on your site after opening the link in the email. Opened only means the page loaded, and that may be the recipient's email security. Someone the email was forwarded to counts as the recipient."
        })}
      />
      {besokare.length === 0 ? (
        <div className="py-8">
          <EmptyState
            isCompact
            icon={<Icon icon={Globe} size="lg" color="secondary" />}
            title={text({ sv: "Ingen har öppnat en länk till er webbplats än.", en: "Nobody has opened a link to your website yet." })}
            description={
              lage.skript_hort
                ? undefined
                : text({ sv: "Raden på er sajt har inte hörts av än, så inga besök kan synas. Den står under Länk i mejlen.", en: "The line on your site has not been heard from yet, so no visits can show. It is under Link in the emails." })
            }
          />
        </div>
      ) : (
        <>
          {smal ? (
            <div className="px-2">
              <List hasDividers density="balanced" edge="padded">
                {synliga.map((b, i) => (
                  <ListItem
                    key={`${b.prospect_id ?? b.foretag}-${i}`}
                    label={<span className="font-semibold text-ink">{b.foretag}</span>}
                    description={
                      <span className="flex flex-col gap-0.5">
                        {mottagare(b) ? <span>{mottagare(b)}</span> : null}
                        {lageText(b)}
                      </span>
                    }
                  />
                ))}
              </List>
            </div>
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<Webbbesokare & { nyckel: string }>
                data={synliga.map((b, i) => ({ ...b, nyckel: `${b.prospect_id ?? b.foretag}-${i}` }))}
                columns={kolumner}
                idKey="nyckel"
                density="balanced"
                dividers="rows"
                textOverflow="truncate"
              />
            </div>
          )}
          <div className="crm-raknefot">
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Spårade länkar", en: "Tracked links" })}</span> <span className="crm-raknefot-tal">{tal(lage.totalt.lankar)}</span>
            </span>
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Öppnade", en: "Opened" })}</span> <span className="crm-raknefot-tal">{tal(lage.totalt.klickade)}</span>
            </span>
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Besökta", en: "Visited" })}</span> <span className="crm-raknefot-tal">{tal(lage.totalt.besokta)}</span>
            </span>
            {!alla && besokare.length > SYNLIGA ? (
              <Button size="sm" variant="ghost" label={text({ sv: `Visa alla ${tal(besokare.length)}`, en: `Show all ${tal(besokare.length)}` })} onClick={() => setAlla(true)} />
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
