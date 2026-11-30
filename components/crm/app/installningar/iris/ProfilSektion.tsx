"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Building2, Globe2, MapPin, RefreshCw, ShoppingBag, Target, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Icon } from "@astryxdesign/core/Icon";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { MultiSelector } from "@astryxdesign/core/MultiSelector";
import { NumberInput } from "@astryxdesign/core/NumberInput";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSmal } from "@/components/crm/app/kit";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import {
  AUTONOMI_NAMN,
  BEHOV_MAX,
  ICP_LISTFALT,
  SYNLIGA_MALGRUPPSFALT,
  feltext,
  icpFalt,
  installningsAnrop,
  somLista,
  type Autonomi,
  type Forbedomning,
  type Icp,
  type Malgruppsfalt,
  type Profil
} from "@/lib/crm/iris/installningar";
import { icpEtiketter, type IcpNyckel } from "@/lib/leads/icpLabels";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Profil och målgrupp (LK-060 till LK-068, LK-137): hur Iris tolkat kunden,
 * hur långt agenterna får gå, målgruppen och, för plattformsadmin, kundvalen.
 * Facit för beteendet: components/leads/IrisProfil.tsx och LeadsControls.tsx.
 */
export function ProfilSektion() {
  const { isPlatformAdmin } = useDashboard();
  return (
    <div className="flex flex-col gap-4 pt-2">
      <ProfilKort />
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        <MalgruppKort />
        <div className="flex flex-col gap-4">
          <AutonomiKort />
          {isPlatformAdmin ? <KundvalKort /> : null}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Iris-profilen (LK-060 till LK-063)
// ---------------------------------------------------------------------------

/** Var kriteriet kommer ifrån: kundens filter (backendens "Kundens filter: ...") eller en mening i kundens text. */
function kalla(kallmening: string): Localized {
  const filter = /^Kundens filter:\s*/i;
  if (filter.test(kallmening)) {
    const rest = kallmening.replace(filter, "").toLowerCase();
    return { sv: `Från era filter: ${rest}`, en: `From your filters: ${rest}` };
  }
  return { sv: `Ur er text: ”${kallmening}”`, en: `From your text: “${kallmening}”` };
}

const ikon = (i: typeof Building2) => <Icon icon={i} size="sm" color="inherit" />;

function ProfilKort() {
  const { text } = useLocale();
  const { skriv } = useIrisKonfig();
  const smal = useSmal();
  const [profil, setProfil] = useState<Profil | null>(null);
  const [forbedomning, setForbedomning] = useState<Forbedomning | null>(null);
  const [laddfel, setLaddfel] = useState<Localized | null>(null);
  const { sparar: tolkar, utfall, kor } = useKortsparning();

  const hamta = useCallback(async () => {
    setLaddfel(null);
    try {
      const [p, f] = await Promise.all([
        installningsAnrop<{ profil: Profil }>("/leads/profil"),
        // Ett fel i statistiken döljer bara förbedömningens rader.
        installningsAnrop<Forbedomning>("/leads/jev/statistik").catch(() => null)
      ]);
      setProfil(p.profil);
      setForbedomning(f);
    } catch (orsak) {
      setLaddfel(feltext(orsak));
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  async function tolkaOm() {
    await kor(async () => {
      const p = await installningsAnrop<{ profil: Profil }>("/leads/profil/tolka-om", { method: "POST" });
      setProfil(p.profil);
    }, { sv: "Profilen är tolkad på nytt.", en: "The profile has been reinterpreted." });
  }

  const etikett = { position: smal ? ("top" as const) : ("start" as const), width: 140 };
  const lo = profil?.anstallda_min ?? null;
  const hi = profil?.anstallda_max ?? null;
  const storlek =
    lo == null && hi == null
      ? text({ sv: "Alla storlekar", en: "All sizes" })
      : lo != null && hi != null
        ? text({ sv: `${lo} till ${hi} anställda`, en: `${lo} to ${hi} employees` })
        : lo != null
          ? text({ sv: `Minst ${lo} anställda`, en: `At least ${lo} employees` })
          : text({ sv: `Högst ${hi} anställda`, en: `At most ${hi} employees` });
  const ovrigt = profil?.otolkat ?? [];
  const visaForbedomning = forbedomning != null && forbedomning.lage !== "off";

  return (
    <Panelkort
      id="iris-profil"
      titel={text({ sv: "Iris-profilen", en: "The Iris profile" })}
      hoger={
        <Button
          size="sm"
          variant="secondary"
          label={text({ sv: "Tolka om", en: "Reinterpret" })}
          icon={<Icon icon={RefreshCw} size="sm" />}
          isLoading={tolkar}
          isDisabled={!skriv.far || !profil}
          tooltip={skriv.skal ?? text({ sv: "Tolkar er text på nytt. Räknas mot dygnets budget.", en: "Interprets your text again. Counts against the daily budget." })}
          onClick={() => void tolkaOm()}
        />
      }
      fot={text({
        sv: "Ändra målgruppen nedan eller affärskontexten, så tolkas profilen om inför nästa körning.",
        en: "Change the target group below or the business context, and the profile is reinterpreted before the next run."
      })}
    >
      {laddfel && !profil ? (
        <Banner
          status="error"
          container="card"
          title={text({ sv: "Profilen kunde inte hämtas", en: "The profile could not be loaded" })}
          description={text(laddfel)}
          endContent={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />}
        />
      ) : !profil ? (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2" aria-busy="true">
          {[0, 1].map((k) => (
            <div key={k} className="flex flex-col gap-3">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} width={`${60 + ((i * 13) % 35)}%`} height={12} radius="rounded" index={i + k} />
              ))}
            </div>
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-5">
          <p className="text-[0.875rem] leading-6 text-ink2">
            {text({
              sv: "Så har Iris förstått er. Sökningen, förbedömningen, kvalificeringen och utkasten läser profilen, så en feltolkning syns här innan den kostar en körning.",
              en: "This is how Iris has understood you. The search, the pre-assessment, the qualification and the drafts read the profile, so a misreading shows here before it costs a run."
            })}
          </p>
          {profil.kalla !== "ai" ? (
            <Banner
              status="warning"
              container="card"
              title={text({ sv: "Fritexten är inte tolkad än", en: "The free text has not been interpreted yet" })}
              description={`${profil.anmarkning ? `${profil.anmarkning}. ` : ""}${text({ sv: "Iris använder bara de ifyllda filtren tills tolkningen lyckas.", en: "Iris only uses the filled-in filters until the interpretation succeeds." })}`}
            />
          ) : null}
          <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
            <MetadataList title={text({ sv: "Vad Iris utgår från", en: "What Iris starts from" })} label={etikett}>
              <MetadataListItem label={text({ sv: "Ni säljer", en: "You sell" })} icon={ikon(ShoppingBag)}>
                {profil.erbjudande || <span className="text-ink-muted">{text({ sv: "Inte angivet", en: "Not specified" })}</span>}
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Målgrupp", en: "Target group" })} icon={ikon(Target)}>
                {profil.malgrupp || <span className="text-ink-muted">{text({ sv: "Inte angiven", en: "Not specified" })}</span>}
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Branscher", en: "Industries" })} icon={ikon(Building2)}>
                <span className="flex flex-col gap-0.5">
                  <span>{profil.branscher.length ? profil.branscher.join(", ") : text({ sv: "Alla branscher", en: "All industries" })}</span>
                  {profil.egen_bransch ? (
                    <span className="text-[0.8125rem] text-ink-muted">
                      {text({ sv: `Er egen bransch (${profil.egen_bransch}) används inte som filter.`, en: `Your own industry (${profil.egen_bransch}) is not used as a filter.` })}
                    </span>
                  ) : null}
                </span>
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Område", en: "Area" })} icon={ikon(MapPin)}>
                <span className="flex flex-col gap-0.5">
                  <span>{[...profil.kommuner, ...(profil.omraden ?? [])].join(", ") || text({ sv: "Hela Sverige", en: "All of Sweden" })}</span>
                  {profil.geo_prioritet.length ? (
                    <span className="text-[0.8125rem] text-ink-muted">
                      {text({
                        sv: `Börjar i ${profil.geo_prioritet.map((r) => r.etikett).join(", sedan ")}`,
                        en: `Starts in ${profil.geo_prioritet.map((r) => r.etikett).join(", then ")}`
                      })}
                    </span>
                  ) : null}
                </span>
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Storlek", en: "Size" })} icon={ikon(Users)}>
                {storlek}
              </MetadataListItem>
              <MetadataListItem label={text({ sv: "Utan webbplats", en: "Without a website" })} icon={ikon(Globe2)}>
                {profil.utan_webbplats ? text({ sv: "Ingår i målgruppen", en: "Part of the target group" }) : text({ sv: "Nej", en: "No" })}
              </MetadataListItem>
            </MetadataList>

            <div className="flex min-w-0 flex-col gap-5">
              <section aria-labelledby="iris-kriterier" className="flex flex-col gap-2">
                <h3 id="iris-kriterier" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                  {text({ sv: "Kriterier för varje bolag", en: "Criteria for each company" })}
                </h3>
                {profil.kriterier.length ? (
                  <ul className="flex flex-col">
                    {profil.kriterier.map((k) => (
                      <li key={k.id} className="flex flex-col gap-0.5 border-b border-ink/[0.07] py-2 last:border-b-0">
                        <span className="flex items-start justify-between gap-3">
                          <span className="min-w-0 text-[0.875rem] font-semibold text-ink">{k.text}</span>
                          <span className="shrink-0">
                            <Badge variant={k.krav === "maste" ? "yellow" : "neutral"} label={k.krav === "maste" ? text({ sv: "Måste", en: "Must" }) : text({ sv: "Bör", en: "Should" })} />
                          </span>
                        </span>
                        {k.kallmening ? <span className="text-[0.8125rem] leading-5 text-ink-muted">{text(kalla(k.kallmening))}</span> : null}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Text type="supporting" color="secondary">
                    {text({ sv: "Inga kriterier ännu. Beskriv i affärskontexten vilka bolag som passar er bäst.", en: "No criteria yet. Describe in the business context which companies suit you best." })}
                  </Text>
                )}
              </section>
              {profil.uteslut.length ? (
                <section aria-labelledby="iris-utesluts" className="flex flex-col gap-2">
                  <h3 id="iris-utesluts" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                    {text({ sv: "Utesluts", en: "Excluded" })}
                  </h3>
                  <ul className="flex flex-wrap gap-1.5">
                    {profil.uteslut.map((u) => (
                      <li key={u.text}>
                        <Badge variant="neutral" label={u.text} />
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
              {ovrigt.length ? (
                <section aria-labelledby="iris-otolkat" className="crm-kallkort flex flex-col gap-1.5 rounded-[12px] px-3.5 py-3">
                  <h3 id="iris-otolkat" className="font-sans text-[0.875rem] font-semibold tracking-normal text-warning">
                    {text({ sv: "Kunde inte tolkas", en: "Could not be interpreted" })}
                  </h3>
                  <ul className="flex flex-col gap-1 text-[0.8125rem] leading-5 text-ink2">
                    {ovrigt.map((m) => (
                      <li key={m}>”{m}”</li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </div>
          </div>

          {visaForbedomning && forbedomning ? (
            <section aria-labelledby="iris-forbedomning" className="flex flex-col gap-1 border-t border-ink/[0.07] pt-4">
              <h3 id="iris-forbedomning" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                {forbedomning.lage === "pa" ? text({ sv: "Förbedömningen väljer bort", en: "The pre-assessment rules out" }) : text({ sv: "Förbedömningen i skuggläge", en: "The pre-assessment in shadow mode" })}
              </h3>
              <p className="max-w-[80ch] text-[0.875rem] leading-6 text-ink2">
                {text({
                  sv: `${forbedomning.triagerade} bolag förbedömda, ${forbedomning.jev_skulle_falla} hade valts bort, ${forbedomning.falska_bortval} av dem kvalificerade ändå`,
                  en: `${forbedomning.triagerade} companies pre-assessed, ${forbedomning.jev_skulle_falla} would have been ruled out, ${forbedomning.falska_bortval} of them qualified anyway`
                })}
                {forbedomning.falska_bortval_andel != null ? ` (${Math.round(forbedomning.falska_bortval_andel * 100)} %)` : ""}
                {forbedomning.klassning_overens_med_niva != null
                  ? text({
                      sv: `. Klassningen stämmer med Iris bedömning i ${Math.round(forbedomning.klassning_overens_med_niva * 100)} % av fallen.`,
                      en: `. The classification matches the Iris assessment in ${Math.round(forbedomning.klassning_overens_med_niva * 100)} % of cases.`
                    })
                  : "."}
              </p>
            </section>
          ) : null}
          <Utfallsrad utfall={utfall} />
        </div>
      )}
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Hur långt agenterna får gå (LK-064)
// ---------------------------------------------------------------------------

function AutonomiKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const nivaer = konfig.autonomy_levels.length ? konfig.autonomy_levels : [{ value: konfig.autonomy, description: konfig.autonomy_description }];
  // Valet är lokalt tills det sparas: en piltangent i listan byter bara markeringen, den sparar ingenting.
  const [vald, setVald] = useState<Autonomi>(konfig.autonomy);
  const [bekraftar, setBekraftar] = useState(false);
  const sparad = useRef(konfig.autonomy);
  useEffect(() => {
    // Bara när den sparade nivån faktiskt ändrats (en sparning här, eller ett svar som säger annat).
    if (sparad.current === konfig.autonomy) return;
    sparad.current = konfig.autonomy;
    setVald(konfig.autonomy);
  }, [konfig.autonomy]);
  const andrad = vald !== konfig.autonomy;
  useOsparat("iris-autonomi", { sv: "hur långt agenterna får gå", en: "how far the agents may go" }, andrad);
  const namn = (v: string): Localized => AUTONOMI_NAMN[v as Autonomi] ?? { sv: v, en: v };

  async function sparaNiva() {
    const niva = nivaer.find((n) => n.value === vald);
    if (!niva || !andrad || sparar) return;
    const n = namn(niva.value);
    const ok = await kor(() => spara({ autonomy: niva.value }, { autonomy: niva.value, autonomy_description: niva.description }), {
      sv: `Sparat: ${n.sv}.`,
      en: `Saved: ${n.en}.`
    });
    setBekraftar(false);
    if (!ok) setVald(konfig.autonomy);
  }

  const nu = namn(konfig.autonomy);
  return (
    <Panelkort id="iris-autonomi" titel={text({ sv: "Hur långt agenterna får gå", en: "How far the agents may go" })}>
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!andrad || sparar) return;
          // Att släppa iväg mejl utan granskning bekräftas först; de andra nivåerna sparas direkt.
          if (vald === "auto_send") setBekraftar(true);
          else void sparaNiva();
        }}
      >
        <RadioList
          label={text({ sv: "Hur långt agenterna får gå", en: "How far the agents may go" })}
          isLabelHidden
          value={vald}
          onChange={(v) => {
            setVald(v as Autonomi);
            if (utfall) setUtfall(null);
          }}
          isDisabled={!skriv.far || sparar}
          disabledMessage={skriv.skal ?? undefined}
        >
          {nivaer.map((n) => (
            <RadioListItem key={n.value} value={n.value} label={text(namn(n.value))} description={n.description} />
          ))}
        </RadioList>
        <Utfallsrad utfall={utfall}>
          <Button
            type="submit"
            variant="primary"
            label={text({ sv: "Spara nivån", en: "Save the level" })}
            isLoading={sparar && !bekraftar}
            isDisabled={!skriv.far || !andrad}
            tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
          />
        </Utfallsrad>
      </form>
      <Bekraftelse
        oppen={bekraftar}
        titel={text({ sv: "Låta agenterna skicka automatiskt?", en: "Let the agents send automatically?" })}
        poster={[]}
        kanBekrafta
        forklaring={text({
          sv: `Med Skickar automatiskt går mejlen till bolagen utan att någon hos er läser dem först. Det gäller från nästa utskick, tills ni väljer en annan nivå. Nu gäller ${nu.sv}.`,
          en: `With Sends automatically, the emails go to the companies without anyone on your side reading them first. It applies from the next sending, until you choose another level. Now: ${nu.en}.`
        })}
        handling={text({ sv: "Skicka automatiskt", en: "Send automatically" })}
        upptagen={sparar}
        bekrafta={() => void sparaNiva()}
        stang={() => setBekraftar(false)}
      />
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Målgruppen (LK-065, LK-066, LK-137)
// ---------------------------------------------------------------------------

type Malgrupp = Record<IcpNyckel, string> & { geo: string[]; sni_codes: string[]; min: number | null; max: number | null };

function fran(icp: Icp): Malgrupp {
  return {
    ...(Object.fromEntries(ICP_LISTFALT.map((k) => [k, (icp[k] ?? []).join(", ")])) as Record<IcpNyckel, string>),
    geo: [...(icp.geo ?? [])],
    sni_codes: [...(icp.sni_codes ?? [])],
    min: icp.size?.anstallda_min ?? icp.company_size?.min ?? null,
    max: icp.size?.anstallda_max ?? icp.company_size?.max ?? null
  };
}

const lika = (a: Malgrupp, b: Malgrupp) => JSON.stringify(a) === JSON.stringify(b);

function MalgruppKort() {
  const { locale, text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const etiketter = icpEtiketter(locale);
  const start = useMemo(() => fran(konfig.icp), [konfig.icp]);
  const [v, setV] = useState<Malgrupp>(start);
  const [falt, setFalt] = useState<Partial<Record<Malgruppsfalt, string>>>({});
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  // Varje lyckad PUT svarar med en ny `icp`, också när ett annat kort sparar. Formuläret tar bara in det
  // sparade när det faktiskt ändrats, eller efter kortets egen sparning, så att osparad text står kvar.
  const sparatNu = useRef(JSON.stringify(start));
  const egenSparning = useRef(false);
  useEffect(() => {
    const nyckel = JSON.stringify(start);
    if (!egenSparning.current && nyckel === sparatNu.current) return;
    egenSparning.current = false;
    sparatNu.current = nyckel;
    setV(start);
  }, [start]);
  const andrad = !lika(v, start);
  useOsparat("iris-malgrupp", { sv: "målgruppen", en: "the target group" }, andrad);

  const satt = <K extends keyof Malgrupp>(k: K, varde: Malgrupp[K]) => {
    setV((f) => ({ ...f, [k]: varde }));
    const faltnyckel = (k === "min" || k === "max" ? "anstallda" : k) as Malgruppsfalt;
    if (falt[faltnyckel]) setFalt((f) => ({ ...f, [faltnyckel]: undefined }));
  };
  const status = (k: Malgruppsfalt) => (falt[k] ? { type: "error" as const, message: falt[k]! } : undefined);
  const [smaMin, smaMax] = konfig.options.smaforetag_anstallda ?? [1, 49];

  async function sparaMalgrupp(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !andrad) return;
    if (v.min != null && v.max != null && v.min > v.max) {
      setFalt({ anstallda: text({ sv: "Den undre gränsen är högre än den övre.", en: "The lower limit is higher than the upper." }) });
      setUtfall({ text: { sv: "Ett fält behöver rättas innan målgruppen kan sparas.", en: "One field needs fixing before the target group can be saved." }, fel: true });
      return;
    }
    setFalt({});
    // Hela målgruppen skickas: PUT ersätter `icp` i sin helhet, och fälten som inte står här (domäner,
    // omsättning, taket) ska stå kvar. `size` och `company_size` säger samma sak, annars vinner `size`.
    const icp: Partial<Icp> = {
      ...konfig.icp,
      ...(Object.fromEntries(ICP_LISTFALT.map((k) => [k, somLista(v[k])])) as Record<IcpNyckel, string[]>),
      geo: v.geo,
      sni_codes: v.sni_codes,
      company_size: { min: v.min, max: v.max },
      size: { ...konfig.icp.size, anstallda_min: v.min, anstallda_max: v.max }
    };
    let faltfel: Malgruppsfalt | null = null;
    const ok = await kor(
      async () => {
        egenSparning.current = true;
        try {
          await spara({ icp });
        } catch (orsak) {
          egenSparning.current = false;
          // LK-137: backendens mening står vid fältet den gäller, när fältet står i formuläret.
          // Annars (taket per körning, en mening utan fält) står backendens mening i utfallet.
          if (orsak instanceof CrmFel && orsak.status === 422) {
            const f = icpFalt(orsak.text.sv);
            faltfel = f && SYNLIGA_MALGRUPPSFALT.includes(f) ? f : null;
            if (faltfel) setFalt({ [faltfel]: text(orsak.text) });
          }
          throw orsak;
        }
      },
      { sv: "Målgruppen är sparad. Profilen tolkas om inför nästa körning.", en: "The target group is saved. The profile is reinterpreted before the next run." }
    );
    if (!ok && faltfel) setUtfall({ text: { sv: "Ett fält behöver rättas innan målgruppen kan sparas.", en: "One field needs fixing before the target group can be saved." }, fel: true });
  }

  const textfalt = (k: IcpNyckel, hel = false) => (
    <div className={hel ? "sm:col-span-2" : undefined} data-falt={k}>
      <TextInput
        label={etiketter[k].label}
        placeholder={etiketter[k].hint}
        value={v[k]}
        onChange={(x) => satt(k, x)}
        width="100%"
        isOptional
        status={status(k)}
        isDisabled={!skriv.far}
        disabledMessage={skriv.skal ?? undefined}
      />
    </div>
  );

  return (
    <Panelkort id="iris-malgrupp" titel={text({ sv: "Målgrupp", en: "Target group" })}>
      <form onSubmit={sparaMalgrupp} noValidate className="flex flex-col gap-5">
        <Text type="supporting" color="secondary">
          {text({ sv: "Styr urvalet, inte tonen. Separera med komma.", en: "Steers the selection, not the tone. Separate with commas." })}
        </Text>
        <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
          {textfalt("industries")}
          {textfalt("exclude_industries")}
          {textfalt("geography")}
          {textfalt("roles")}
          {textfalt("must_have")}
          {textfalt("deal_breakers")}
          <div className="sm:col-span-2" data-falt="geo">
            <MultiSelector
              label={text({ sv: "Regioner", en: "Regions" })}
              options={konfig.options.geo}
              value={v.geo}
              onChange={(x) => satt("geo", x)}
              hasSearch
              hasClear
              isOptional
              placeholder={text({ sv: "Hela Sverige", en: "All of Sweden" })}
              formatValue={(valda) => valda.map((x) => x.label.split(" (")[0]).join(", ")}
              width="100%"
              status={status("geo")}
              isDisabled={!skriv.far}
              disabledMessage={skriv.skal ?? undefined}
            />
          </div>
          <div className="sm:col-span-2" data-falt="sni_codes">
            <MultiSelector
              label={text({ sv: "SNI-koder", en: "SNI codes" })}
              options={konfig.options.sni}
              value={v.sni_codes}
              onChange={(x) => satt("sni_codes", x)}
              hasSearch
              hasClear
              isOptional
              placeholder={text({ sv: "Alla branschkoder", en: "All industry codes" })}
              formatValue={(valda) => valda.map((x) => x.value).join(", ")}
              width="100%"
              status={status("sni_codes")}
              isDisabled={!skriv.far}
              disabledMessage={skriv.skal ?? undefined}
            />
          </div>
          <div data-falt="anstallda">
            <NumberInput
              label={text({ sv: "Anställda från", en: "Employees from" })}
              value={v.min}
              onChange={(x) => satt("min", x)}
              hasClear
              isIntegerOnly
              min={0}
              hasNumberSteppers={false}
              isOptional
              width="100%"
              status={status("anstallda")}
              isDisabled={!skriv.far}
              disabledMessage={skriv.skal ?? undefined}
            />
          </div>
          <div>
            <NumberInput
              label={text({ sv: "Anställda till", en: "Employees to" })}
              value={v.max}
              onChange={(x) => satt("max", x)}
              hasClear
              isIntegerOnly
              min={0}
              hasNumberSteppers={false}
              isOptional
              width="100%"
              isDisabled={!skriv.far}
              disabledMessage={skriv.skal ?? undefined}
            />
          </div>
        </div>
        <Utfallsrad utfall={utfall}>
          <Button
            variant="ghost"
            label={text({ sv: `Småföretag, ${smaMin} till ${smaMax}`, en: `Small companies, ${smaMin} to ${smaMax}` })}
            isDisabled={!skriv.far || (v.min === smaMin && v.max === smaMax)}
            tooltip={skriv.skal ?? undefined}
            onClick={() => {
              satt("min", smaMin);
              satt("max", smaMax);
            }}
          />
          <Button
            type="submit"
            variant="primary"
            label={text({ sv: "Spara målgruppen", en: "Save the target group" })}
            isLoading={sparar}
            isDisabled={!skriv.far || !andrad}
            tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
          />
        </Utfallsrad>
      </form>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Kundvalen (LK-067, IN-111): bara plattformsadmin
// ---------------------------------------------------------------------------

function KundvalKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const start = useMemo(() => ({ webbplats_kravs: konfig.webbplats_kravs, behov: konfig.behov }), [konfig.webbplats_kravs, konfig.behov]);
  const [v, setV] = useState(start);
  const { sparar, utfall, kor } = useKortsparning();
  useEffect(() => setV(start), [start]);
  const andrad = v.webbplats_kravs !== start.webbplats_kravs || v.behov.trim() !== start.behov.trim();
  useOsparat("iris-kundval", { sv: "kundvalen", en: "the customer choices" }, andrad);

  return (
    <Panelkort
      id="iris-kundval"
      titel={text({ sv: "Kundval", en: "Customer choices" })}
      fot={text({ sv: "Bara plattformsadmin ser och ändrar kundvalen.", en: "Only platform admins see and change the customer choices." })}
    >
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!andrad || sparar) return;
          void kor(() => spara({ webbplats_kravs: v.webbplats_kravs, behov: v.behov.trim() }), {
            sv: "Kundvalen är sparade. Profilen tolkas om inför nästa körning.",
            en: "The customer choices are saved. The profile is reinterpreted before the next run."
          });
        }}
      >
        <CheckboxInput
          label={text({ sv: "Bolaget måste ha en webbplats", en: "The company must have a website" })}
          description={text({
            sv: "Utan krav räcker registrets e-post till bolaget för Iris, och researchen läser registrets bolagsfakta.",
            en: "Without the requirement, the registry's company email is enough for Iris, and the research reads the registry's company facts."
          })}
          value={v.webbplats_kravs}
          onChange={(x) => setV((f) => ({ ...f, webbplats_kravs: x }))}
          isDisabled={!skriv.far}
        />
        <TextInput
          label={text({ sv: "Behovskrav", en: "Need requirement" })}
          description={text({
            sv: "Ersätter produktmatchningens fråga om ett belagt behov av det ni säljer. Tomt: standardfrågan.",
            en: "Replaces the product match question about a documented need for what you sell. Empty: the standard question."
          })}
          value={v.behov}
          onChange={(x) => setV((f) => ({ ...f, behov: x.slice(0, BEHOV_MAX) }))}
          width="100%"
          isOptional
          isDisabled={!skriv.far}
          disabledMessage={skriv.skal ?? undefined}
        />
        <Utfallsrad utfall={utfall}>
          <Button type="submit" variant="primary" label={text({ sv: "Spara kundvalen", en: "Save the customer choices" })} isLoading={sparar} isDisabled={!skriv.far || !andrad} tooltip={skriv.skal ?? undefined} />
        </Utfallsrad>
      </form>
    </Panelkort>
  );
}
