"use client";

/**
 * Fliken Flytt till main på kundens sida (steg 5.15, AD-053, AD-055 och AD-139b): välj
 * kundens supportmejl, leadskörningar och leadslistor i development och flytta dem till
 * produktionen. Det flyttade blir skarpt i main, med bedömning och väntande utkast
 * (AD-055, backendens `admin_flytt.py`); webbplatsbedömningen följer bara med inom samma
 * kund och lämnar den aldrig.
 *
 * Beteendet är dagens (components/admin/FlyttTillMain.tsx, som i dag står i Byt kund-rutan
 * under ett kundbesök): fliken hämtar och visar ingenting utan ett kundbesök hos just den här
 * kunden, och knappen Öppna startar besöket; samma server actions (`hamtaFlyttbart`, `flyttaTillMain`), som
 * svarar `null` utanför development eller när databasen inte är en spegel. Synkens läge
 * visas som i dag. Varje flytt går genom `Bekraftelse` med raderna som flyttas, och
 * kvittot per rad står kvar i kortet där flytten startades. Rader som redan flyttats bär
 * märket Flyttad också efter en omladdning (`kandidater.flyttade`).
 *
 * Markerade leads flyttas ur leadslistan (`/dashboard/leads/alla`, AD-054), som i dag.
 */
import { useEffect, useMemo, useState } from "react";
import { ArrowUpRight, Eye, Inbox, List, Radar, RefreshCw, ServerOff } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { OppnaKund } from "@/components/crm/app/admin/kunder/OppnaKund";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Panelkort } from "@/components/crm/app/kit";
import { Radskelett, useTal } from "@/components/crm/app/oversiktdelar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import type { FlyttKandidater, FlyttStatus } from "@/lib/actions/flytt";
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { redanFlyttade, sedan, summaAntal, synkutfallOk, tolkaSynkutfall } from "@/lib/crm/adminkunder";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";

type Typ = "mejl" | "korning" | "lista";
type Rad = { id: string; namn: string; under: string; test: boolean };
type Kvittorad = { ref_id: string; resultat: string; fel?: string };

const RESULTAT: Record<string, Localized> = {
  importerad: { sv: "flyttad", en: "moved" },
  redan_flyttad: { sv: "redan flyttad", en: "already moved" },
  kompletterad: { sv: "kompletterad, det som saknades följde med", en: "backfilled, the missing parts moved" },
  fel: { sv: "fel", en: "error" }
};

export function FlyttFlik({ rad, laddar, kalla }: Readonly<{ rad: TenantRow | undefined; laddar: boolean; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const { impersonation } = useDashboard();
  if (laddar) {
    return (
      <Panelkort id="flytt-laddar" titel={text({ sv: "Flytt till main", en: "Move to main" })}>
        <Radskelett antal={3} />
      </Panelkort>
    );
  }
  if (!rad?.slug) {
    return (
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={ServerOff} size="lg" color="secondary" />}
          title={rad ? text({ sv: "Kunden saknar slug", en: "The customer has no slug" }) : text({ sv: "Kunden finns inte i kundlistan", en: "The customer is not in the customer list" })}
          description={text({ sv: "Flytten väljer kundens rader på sluggen, så utan den finns inget att flytta.", en: "The move picks the customer's rows by the slug, so without it there is nothing to move." })}
        />
      </div>
    );
  }
  // Samma krav som i dag (components/admin/BytKund.tsx): flytten visas bara under ett loggat kundbesök
  // hos just den här kunden (`admin.impersonation`). Utan besöket hämtas ingenting, inte ens flyttvägen.
  if (impersonation?.slug !== rad.slug) {
    return (
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={Eye} size="lg" color="secondary" />}
          title={text({ sv: "Flytten kräver ett kundbesök", en: "The move needs a customer visit" })}
          description={text({
            sv: `Kundens mejl, körningar och listor visas först när du besöker ${rad.name}. Besöket loggas, som när du byter kund.`,
            en: `The customer's email, runs and lists only show once you visit ${rad.name}. The visit is logged, as when you switch customer.`
          })}
          actions={<OppnaKund slug={rad.slug} namn={rad.name} variant="secondary" />}
        />
      </div>
    );
  }
  return <Flytt slug={rad.slug} kalla={kalla} />;
}

function Flytt({ slug, kalla }: Readonly<{ slug: string; kalla: Adminkundkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const [lage, setLage] = useState<{ status: FlyttStatus; kandidater: FlyttKandidater } | null | "laddar">("laddar");
  const [fel, setFel] = useState<string | null>(null);
  const [forsok, setForsok] = useState(0);

  useEffect(() => {
    let avbruten = false;
    kalla
      .flyttbart(slug)
      .then((svar) => {
        if (avbruten) return;
        if (svar && "error" in svar) {
          setFel(svar.error);
          setLage(null);
          return;
        }
        setFel(null);
        setLage(svar);
      })
      .catch(() => {
        if (avbruten) return;
        setFel(text({ sv: "Flyttvägen gick inte att läsa.", en: "The move path could not be read." }));
        setLage(null);
      });
    return () => {
      avbruten = true;
    };
    // `text` byter bara språk.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, kalla, forsok]);

  const nar = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { timeZone: "Europe/Stockholm", dateStyle: "short", timeStyle: "short" }) : "–");

  if (lage === "laddar") {
    return (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {[0, 1].map((i) => (
          <Panelkort key={i} id={`flytt-skelett-${i}`} titel={i ? text({ sv: "Supportmejl", en: "Support email" }) : text({ sv: "Synken från main", en: "Sync from main" })}>
            <Radskelett antal={3} />
          </Panelkort>
        ))}
      </div>
    );
  }
  if (fel) {
    return (
      <Banner
        status="error"
        container="section"
        title={text({ sv: "Flytten gick inte att läsa", en: "The move could not be read" })}
        description={fel}
        endContent={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => setForsok((f) => f + 1)} />}
      />
    );
  }
  if (!lage) {
    return (
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={ServerOff} size="lg" color="secondary" />}
          title={text({ sv: "Flytt till main finns bara i development", en: "Move to main only exists in development" })}
          description={text({ sv: "Fliken används när databasen är en spegel av produktionen. Här är den inte det, så inget flyttas härifrån.", en: "The tab is used when the database is a mirror of production. Here it is not, so nothing moves from here." })}
        />
      </div>
    );
  }

  const { status, kandidater } = lage;
  const konfigurerad = status.mal_konfigurerat && status.nyckel_konfigurerad;
  const flyttade = redanFlyttade(kandidater.flyttade);
  const lasOm = () => setForsok((f) => f + 1);

  const mejl: Rad[] = kandidater.mejl.map((m) => ({ id: m.id, namn: m.subject || m.from_email, under: nar(m.received_at), test: m.is_test }));
  const korningar: Rad[] = kandidater.korningar.map((k) => ({
    id: k.job_id,
    namn: `${nar(k.created_at)} · ${k.scope}`,
    under: text({ sv: `${k.levererade ?? "–"} av ${k.mal ?? "–"} leads · ${k.status}`, en: `${k.levererade ?? "–"} of ${k.mal ?? "–"} leads · ${k.status}` }),
    test: k.is_test
  }));
  const listor: Rad[] = (kandidater.listor ?? []).map((l) => ({
    id: l.id,
    namn: l.titel ?? l.id,
    under: (l.rader ?? 0) === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(l.rader ?? 0)} rader`, en: `${tal(l.rader ?? 0)} rows` }),
    test: Boolean(l.is_test)
  }));

  return (
    <div className="flex flex-col gap-4">
      {!konfigurerad ? (
        <Banner
          status="error"
          container="section"
          title={text({ sv: "Flyttvägen är inte konfigurerad", en: "The move path is not configured" })}
          description={text({ sv: "FLYTT_MAL_URL och FLYTT_NYCKEL saknas i miljön. Inget går att flytta förrän de finns.", en: "FLYTT_MAL_URL and FLYTT_NYCKEL are missing in the environment. Nothing can be moved until they exist." })}
        />
      ) : null}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Synken status={status} nar={nar} lasOm={lasOm} flyttadeAntal={flyttade.size} />
        <Lista
          typ="mejl"
          titel={text({ sv: "Supportmejl", en: "Support email" })}
          ikon={Inbox}
          forklaring={text({ sv: "De 30 senaste. Klassningen följer med.", en: "The 30 latest. The classification moves along." })}
          rader={mejl}
          flyttade={flyttade}
          slug={slug}
          kalla={kalla}
          konfigurerad={konfigurerad}
          klart={lasOm}
        />
        <Lista
          typ="korning"
          titel={text({ sv: "Leadskörningar", en: "Lead runs" })}
          ikon={Radar}
          forklaring={text({ sv: "Prospekt och väntande utkast följer med körningen.", en: "Prospects and pending drafts move with the run." })}
          rader={korningar}
          flyttade={flyttade}
          slug={slug}
          kalla={kalla}
          konfigurerad={konfigurerad}
          klart={lasOm}
        />
        <Lista
          typ="lista"
          titel={text({ sv: "Leadslistor", en: "Lead lists" })}
          ikon={List}
          forklaring={text({ sv: "Flyttade listor blir skarpa i main, också de som skapades i testläge.", en: "Moved lists become live in main, including those created in test mode." })}
          rader={listor}
          flyttade={flyttade}
          slug={slug}
          kalla={kalla}
          konfigurerad={konfigurerad}
          klart={lasOm}
        />
      </div>
    </div>
  );
}

/** Synkens läge (AD-053): när spegeln skapades, senaste lyckade synk och senaste försöket. */
function Synken({ status, nar, lasOm, flyttadeAntal }: Readonly<{ status: FlyttStatus; nar: (iso: string | null | undefined) => string; lasOm: () => void; flyttadeAntal: number }>) {
  const { text } = useLocale();
  const tal = useTal();
  const spegel = status.spegel;
  const alder = status.synk_alder_min ?? null;
  const forsenad = Boolean(status.synk_forsenad);
  const utfall = spegel?.senaste_utfall ? tolkaSynkutfall(spegel.senaste_utfall) : null;
  const andrade = summaAntal(spegel?.senaste_antal);
  const sedanText = (min: number) => {
    const s = sedan(min);
    if (s.enhet === "min") return text({ sv: `${tal(s.antal)} min sedan`, en: `${tal(s.antal)} min ago` });
    if (s.enhet === "timmar") return text({ sv: `${tal(s.antal)} timmar sedan`, en: `${tal(s.antal)} hours ago` });
    return text({ sv: `${tal(s.antal)} dagar sedan`, en: `${tal(s.antal)} days ago` });
  };
  const utfallText = !utfall
    ? "–"
    : utfall.slag === "ok"
      ? text({ sv: "lyckad", en: "succeeded" })
      : utfall.slag === "hoppade"
        ? text({ sv: `${tal(utfall.antal)} rader hoppades över`, en: `${tal(utfall.antal)} rows skipped` })
        : utfall.slag === "avbruten"
          ? text({ sv: `avbruten: ${utfall.skal}`, en: `aborted: ${utfall.skal}` })
          : utfall.slag === "fel"
            ? text({ sv: `fel: ${utfall.skal}`, en: `error: ${utfall.skal}` })
            : utfall.text;

  return (
    <Panelkort
      id="flytt-synk"
      titel={text({ sv: "Synken från main", en: "Sync from main" })}
      hoger={<Button size="sm" variant="ghost" icon={<Icon icon={RefreshCw} size="sm" />} label={text({ sv: "Läs om", en: "Reload" })} onClick={lasOm} />}
      fot={text({
        sv: "Synken kopierar mains rader hit löpande, och mains version vinner när samma rad ändrats på båda håll. Det som skapats här når aldrig main av sig självt: flytta det som ska finnas i den riktiga miljön.",
        en: "The sync copies rows from main here continuously, and main's version wins when the same row changed in both. What you create here never reaches main by itself: move what should exist in the live environment."
      })}
    >
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="min-w-0">
          <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Senaste lyckade synk", en: "Last successful sync" })}</dt>
          <dd className={forsenad ? "text-[0.875rem] font-semibold text-danger" : "text-[0.875rem] text-ink"}>
            {alder == null ? text({ sv: "Ingen lyckad synk registrerad", en: "No successful sync recorded" }) : forsenad ? text({ sv: `Försenad: ${sedanText(alder)}`, en: `Delayed: ${sedanText(alder)}` }) : sedanText(alder)}
          </dd>
        </div>
        <div className="min-w-0">
          <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Senaste försök", en: "Last attempt" })}</dt>
          <dd className={utfall && !synkutfallOk(utfall) ? "text-[0.875rem] text-warning" : "text-[0.875rem] text-ink"}>
            {`${nar(spegel?.senaste_forsok_at)}: ${utfallText}`}
            {andrade > 0 ? text({ sv: `, ${tal(andrade)} rader ändrade`, en: `, ${tal(andrade)} rows changed` }) : ""}
          </dd>
        </div>
        <div className="min-w-0">
          <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Spegeln skapad", en: "Mirror created" })}</dt>
          <dd className="text-[0.875rem] text-ink">{nar(spegel?.seeded_at)}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Flyttat från den här kunden", en: "Moved from this customer" })}</dt>
          <dd className="text-[0.875rem] tabular-nums text-ink">{tal(flyttadeAntal)}</dd>
        </div>
      </dl>
    </Panelkort>
  );
}

function Lista({
  typ,
  titel,
  ikon,
  forklaring,
  rader,
  flyttade,
  slug,
  kalla,
  konfigurerad,
  klart
}: Readonly<{ typ: Typ; titel: string; ikon: typeof Inbox; forklaring: string; rader: Rad[]; flyttade: Set<string>; slug: string; kalla: Adminkundkalla; konfigurerad: boolean; klart: () => void }>) {
  const { text } = useLocale();
  const tal = useTal();
  const [valda, setValda] = useState<Set<string>>(new Set());
  const [bekraftar, setBekraftar] = useState(false);
  const [flyttar, setFlyttar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const [kvitto, setKvitto] = useState<Kvittorad[] | null>(null);
  const namn = useMemo(() => new Map(rader.map((r) => [r.id, r.namn])), [rader]);
  const n = valda.size;

  const knapptext =
    typ === "mejl"
      ? n === 1
        ? text({ sv: "Flytta 1 mejl till main", en: "Move 1 email to main" })
        : text({ sv: `Flytta ${tal(n)} mejl till main`, en: `Move ${tal(n)} emails to main` })
      : typ === "korning"
        ? n === 1
          ? text({ sv: "Flytta 1 körning till main", en: "Move 1 run to main" })
          : text({ sv: `Flytta ${tal(n)} körningar till main`, en: `Move ${tal(n)} runs to main` })
        : n === 1
          ? text({ sv: "Flytta 1 lista till main", en: "Move 1 list to main" })
          : text({ sv: `Flytta ${tal(n)} listor till main`, en: `Move ${tal(n)} lists to main` });

  function vaxla(id: string) {
    setValda((v) => {
      const ny = new Set(v);
      if (ny.has(id)) ny.delete(id);
      else ny.add(id);
      return ny;
    });
  }

  async function flytta() {
    if (flyttar) return;
    setFlyttar(true);
    setFel(null);
    const svar = await kalla.flytta(slug, typ, [...valda]).catch(() => ({ error: text({ sv: "Flytten nådde inte fram. Inget flyttades.", en: "The move did not go through. Nothing was moved." }), rader: undefined }));
    setFlyttar(false);
    setBekraftar(false);
    if (svar.error) {
      setFel(svar.error);
      return;
    }
    setKvitto(svar.rader ?? []);
    setValda(new Set());
    klart();
  }

  return (
    <Panelkort
      id={`flytt-${typ}`}
      titel={titel}
      hoger={<Badge variant="neutral" label={<span className="tabular-nums">{tal(rader.length)}</span>} />}
      fot={forklaring}
    >
      <div className="flex flex-col gap-3">
        {rader.length === 0 ? (
          <EmptyState isCompact icon={<Icon icon={ikon} size="lg" color="secondary" />} title={text({ sv: "Inget att flytta.", en: "Nothing to move." })} />
        ) : (
          <ul className="flex max-h-[18rem] flex-col divide-y divide-ink/[0.07] overflow-y-auto pr-1" aria-label={titel}>
            {rader.map((r) => (
              <li key={r.id} className="flex min-w-0 items-start justify-between gap-3 py-2">
                <span className="min-w-0 flex-1">
                  <CheckboxInput label={r.namn} description={r.under} value={valda.has(r.id)} onChange={() => vaxla(r.id)} />
                </span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1 pt-0.5">
                  {r.test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
                  {flyttade.has(r.id) ? <Badge variant="green" label={text({ sv: "Flyttad", en: "Moved" })} /> : null}
                </span>
              </li>
            ))}
          </ul>
        )}
        {rader.length > 0 ? (
          <div>
            <Button
              variant="primary"
              size="sm"
              icon={<Icon icon={ArrowUpRight} size="sm" />}
              label={n ? knapptext : text({ sv: "Markera det som ska flyttas", en: "Select what to move" })}
              isDisabled={n === 0 || !konfigurerad}
              tooltip={!konfigurerad ? text({ sv: "Flyttvägen är inte konfigurerad i miljön.", en: "The move path is not configured in the environment." }) : undefined}
              onClick={() => setBekraftar(true)}
            />
          </div>
        ) : null}
        {fel ? <Banner status="error" container="card" title={text({ sv: "Flytten gick inte", en: "The move failed" })} description={fel} /> : null}
        <div role="status">
          {kvitto ? (
            <ul className="flex flex-col gap-0.5 text-[0.8125rem]">
              {kvitto.length === 0 ? <li className="text-ink-muted">{text({ sv: "Main svarade utan rader.", en: "Main answered without rows." })}</li> : null}
              {kvitto.map((k) => (
                <li key={k.ref_id} className={k.resultat === "fel" ? "text-danger" : "text-ink-muted"}>
                  {`${namn.get(k.ref_id) ?? `${k.ref_id.slice(0, 8)}…`}: ${RESULTAT[k.resultat] ? text(RESULTAT[k.resultat]) : k.resultat}${k.fel ? `, ${k.fel}` : ""}`}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
      <Bekraftelse
        oppen={bekraftar}
        titel={knapptext}
        poster={[...valda].map((id) => ({ id, namn: namn.get(id) ?? id, under: flyttade.has(id) ? text({ sv: "redan flyttad, kompletteras", en: "already moved, gets backfilled" }) : null }))}
        forklaring={text({
          sv: "Raderna skickas signerade till main och blir skarpa där, med bedömning och väntande utkast. En rad som redan finns i main flyttas inte två gånger. Det går inte att ångra härifrån.",
          en: "The rows are sent signed to main and become live there, with assessment and pending drafts. A row that already exists in main is not moved twice. It cannot be undone from here."
        })}
        handling={text({ sv: "Flytta till main", en: "Move to main" })}
        farlig
        upptagen={flyttar}
        bekrafta={() => void flytta()}
        stang={() => setBekraftar(false)}
      />
    </Panelkort>
  );
}
