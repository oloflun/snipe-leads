"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { CrmFel, dagtext } from "@/lib/crm/api";
import { lagesbild, undantagsval } from "@/lib/crm/admintestlage";
import { lasTestlage, sattUndantag } from "@/lib/crm/admintestlageanrop";
import type { Testlage } from "@/lib/snajp/testlage";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Kundens testläge i kortet Kontot på kundens sida (steg 7, punkt 8, docs/crm/TESTLAGE.md § 2.3).
 * Ingen ny flik och inget nytt kort: läget hör till kontot, bredvid provperioden och avstängningen.
 *
 * - Läget läses ur backenden (`GET /api/admin/tenants/{id}/testlage`) och visas som ett märke
 *   och en mening: testläge med körningar kvar i dag, undantagen, eller provperiod till datumet.
 *   En kund som inte skapades som testkund visar ingenting.
 * - Plattformsadmin undantar kunden och tar tillbaka det (`PUT /api/admin/testlage/{id}`),
 *   alltid genom en bekräftelse som säger vad som händer. Förloppet står på knappen och i
 *   dialogen, utfallet i en statusrad under. Läget efter skrivningen är backendens svar, så
 *   samma sak står kvar efter en omladdning.
 */
export function Testlagesrad({ id, namn }: Readonly<{ id: string; namn: string }>) {
  const { text, locale } = useLocale();
  const [lage, setLage] = useState<Testlage | null>(null);
  const [lasfel, setLasfel] = useState<Localized | null>(null);
  const [dialog, setDialog] = useState<"undanta" | "ta_tillbaka" | null>(null);
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<Localized | null>(null);
  const [besked, setBesked] = useState<Localized | null>(null);

  const hamta = useCallback(() => {
    let avbruten = false;
    setLasfel(null);
    lasTestlage(id)
      .then((t) => !avbruten && setLage(t))
      .catch((e) => !avbruten && setLasfel(e instanceof CrmFel ? e.text : { sv: "Testläget gick inte att läsa.", en: "The test mode could not be read." }));
    return () => {
      avbruten = true;
    };
  }, [id]);
  useEffect(() => hamta(), [hamta]);

  async function skriv(undantag: boolean) {
    if (arbetar) return;
    setArbetar(true);
    setFel(null);
    setBesked(null);
    try {
      const svar = await sattUndantag(id, undantag);
      setLage(svar);
      setDialog(null);
      setBesked(
        undantag
          ? { sv: `${namn} är undantagen från testläget. Utskick och kopplingar fungerar som för en vanlig kund.`, en: `${namn} is exempt from test mode. Sending and connections work as for a regular customer.` }
          : svar.testlage
            ? { sv: `Undantaget är borttaget. ${namn} är i testläge igen.`, en: `The exemption is removed. ${namn} is in test mode again.` }
            : { sv: `Undantaget är borttaget. Provperioden gäller fortfarande för ${namn}.`, en: `The exemption is removed. The trial still applies to ${namn}.` }
      );
    } catch (e) {
      setFel(e instanceof CrmFel ? e.text : { sv: "Undantaget gick inte att spara. Försök igen.", en: "The exemption could not be saved. Try again." });
    } finally {
      setArbetar(false);
    }
  }

  if (lasfel) {
    return (
      <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-3">
        <Text color="secondary">{text({ sv: "Testläget gick inte att läsa.", en: "The test mode could not be read." })} {text(lasfel)}</Text>
        <div>
          <Button size="sm" variant="secondary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => hamta()} />
        </div>
      </div>
    );
  }
  if (!lage) {
    return (
      <div className="border-t border-ink/[0.08] pt-3" role="status" aria-busy="true" aria-label={text({ sv: "Läser testläget", en: "Reading the test mode" })}>
        <Skeleton width="55%" height={12} radius="rounded" />
      </div>
    );
  }

  const bild = lagesbild(lage);
  if (bild.slag === "vanlig") return null;
  const val = undantagsval(lage);
  // Provperiodens sista dag som text, uträknad före meningarna (INV-COPY-001: inga anrop inuti sv).
  const slut = bild.slag === "provperiod" && bild.slut ? dagtext(bild.slut, locale) : text({ sv: "okänt datum", en: "an unknown date" });

  const marke =
    bild.slag === "testlage" ? (
      <Badge variant="yellow" label={text({ sv: "Testläge", en: "Test mode" })} />
    ) : bild.slag === "undantag" ? (
      <Badge variant="blue" label={text({ sv: "Undantagen", en: "Exempt" })} />
    ) : (
      <Badge variant="green" label={text({ sv: `Provperiod till ${slut}`, en: `Trial until ${slut}` })} />
    );

  const kvar = bild.slag === "testlage" ? bild.kvar : null;
  const arendenKvar = bild.slag === "testlage" ? bild.arendenKvar : null;
  const mening =
    bild.slag === "testlage"
      ? kvar === null || arendenKvar === null
        ? text({
            sv: `Kunden är i testläge: inget skickas, inga riktiga kopplingar görs och högst ${bild.perDygn} körningar och ${bild.arendenPerDygn} supportärenden per dygn.`,
            en: `The customer is in test mode: nothing is sent, no real connections are made and at most ${bild.perDygn} runs and ${bild.arendenPerDygn} support cases per day.`
          })
        : text({
            sv: `Kunden är i testläge: inget skickas, inga riktiga kopplingar görs och högst ${bild.perDygn} körningar och ${bild.arendenPerDygn} supportärenden per dygn. ${kvar} körningar och ${arendenKvar} ärenden kvar i dag.`,
            en: `The customer is in test mode: nothing is sent, no real connections are made and at most ${bild.perDygn} runs and ${bild.arendenPerDygn} support cases per day. ${kvar} runs and ${arendenKvar} cases left today.`
          })
      : bild.slag === "undantag"
        ? text({ sv: "Kunden är undantagen från testläget och kan använda allt, utan provperiod.", en: "The customer is exempt from test mode and can use everything, without a trial." })
        : bild.undantag
          ? text({
              sv: `Kunden startade provperioden, som gäller till ${slut}. Kunden är också undantagen.`,
              en: `The customer started the trial, which runs until ${slut}. The customer is also exempt.`
            })
          : text({ sv: `Kunden startade provperioden, som gäller till ${slut}.`, en: `The customer started the trial, which runs until ${slut}.` });

  return (
    <div className="flex flex-col gap-3 border-t border-ink/[0.08] pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Testläget", en: "Test mode" })}</span>
        {marke}
      </div>
      <Text color="secondary">{mening}</Text>
      {val ? (
        <div>
          <Button
            variant="secondary"
            isLoading={arbetar}
            label={val === "undanta" ? text({ sv: `Undanta ${namn} från testläget`, en: `Exempt ${namn} from test mode` }) : text({ sv: `Ta tillbaka undantaget för ${namn}`, en: `Remove the exemption for ${namn}` })}
            onClick={() => {
              setFel(null);
              setDialog(val);
            }}
          >
            {val === "undanta" ? text({ sv: "Undanta från testläget", en: "Exempt from test mode" }) : text({ sv: "Ta tillbaka undantaget", en: "Remove the exemption" })}
          </Button>
        </div>
      ) : null}
      <p role="status" className="text-[0.8125rem] text-ink-muted">
        {besked ? text(besked) : ""}
      </p>
      <Bekraftelse
        oppen={dialog !== null}
        titel={dialog === "ta_tillbaka" ? text({ sv: `Ta tillbaka undantaget för ${namn}`, en: `Remove the exemption for ${namn}` }) : text({ sv: `Undanta ${namn} från testläget`, en: `Exempt ${namn} from test mode` })}
        poster={[{ id, namn }]}
        kanBekrafta
        tillagg={fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte", en: "That did not work" })} description={text(fel)} /> : undefined}
        forklaring={
          dialog === "ta_tillbaka"
            ? text({
                sv: `Har kunden inte startat provperioden gäller testläget igen direkt: inget skickas, inga kopplingar görs och taket på ${lage.korningar_per_dygn} körningar och ${lage.arenden_per_dygn ?? 10} supportärenden per dygn gäller. Det som redan skickats påverkas inte.`,
                en: `If the customer has not started the trial, test mode applies again at once: nothing is sent, no connections are made and the limit of ${lage.korningar_per_dygn} runs and ${lage.arenden_per_dygn ?? 10} support cases per day applies. What has already been sent is not affected.`
              })
            : text({
                sv: "Kunden kan då skicka på riktigt, koppla brevlådor, kanaler och integrationer och köra utan taket, utan att starta provperioden. Undantaget skrivs i plattformsloggen.",
                en: "The customer can then send for real, connect mailboxes, channels and integrations and run without the limit, without starting the trial. The exemption is written to the platform log."
              })
        }
        handling={dialog === "ta_tillbaka" ? text({ sv: "Ta tillbaka undantaget", en: "Remove the exemption" }) : text({ sv: "Undanta kunden", en: "Exempt the customer" })}
        farlig={dialog === "ta_tillbaka"}
        upptagen={arbetar}
        bekrafta={() => void skriv(dialog === "undanta")}
        stang={() => setDialog(null)}
      />
    </div>
  );
}
