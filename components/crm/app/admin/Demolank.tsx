"use client";

/**
 * Demolänkens data: vilka som klickat på demolänken i Iris första mejl och vilka som besökt demon
 * (LU-174). Datan har ingen kundväg (SEC-08): den läses genom adminproxyn,
 * `GET /api/admin/tenants/{id}/demolank?limit=` (admin.py:tenant_demolank), för den kund
 * Admin-översikten valt (`tenantId`).
 *
 * Antons beslut 2026-11-29: "Demolänkdatan är jättebra, men det får ENDAST vara synligt från
 * Admin-översikten." Komponenterna flyttades därför hit ur Leads-översikten och Erbjudanden, i samma
 * form som han såg dem. Admin-översikten (steg 5.14, `/admin`) ska visa `DemolankKort` bland sina
 * kort och `DemoBesokare` (hela listan) under dem. Importera dem aldrig i en vy som en kund ser.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { MousePointerClick, Sparkles, Tag, Users } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Ringdiagram } from "@/components/crm/app/diagram";
import { Avsnittsrubrik } from "@/components/crm/app/iris/Erbjudanden";
import { Kolumnrubrik, Panelkort, Postchip, useSmal } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, useSvar } from "@/components/crm/app/oversiktdelar";
import { Felruta } from "@/components/crm/app/Sida";
import { TIDSZON } from "@/components/crm/app/Tradvy";
import { demolankVag } from "@/lib/crm/admin";
import { adminAnrop } from "@/lib/crm/adminanrop";
import type { Besokssvar } from "@/lib/crm/iris/kampanjer";
import { useLocale } from "@/lib/i18n";

const SYNLIGA_BESOKARE = 25;

/** Kundens demolänk genom adminproxyn. `limit` är backendens tak (högst 500). */
const hamtaDemolank = (tenantId: string, limit = 200) => adminAnrop<Besokssvar>(demolankVag(tenantId, limit));

/**
 * Kortet och listan står på samma sida och frågade var för sig (4 och 200 rader): frågan är backendens
 * tyngsta på Admin-översikten (5 till 7 sekunder i development 2026-12-03) och kördes då två gånger.
 * De delar nu ett anrop per kund: det som redan pågår eller är högst tio sekunder gammalt återanvänds,
 * och ett misslyckat glöms direkt så att Försök igen frågar på nytt.
 */
const DELAD_MS = 10_000;
const delade = new Map<string, { nar: number; svar: Promise<Besokssvar> }>();
function hamtaDelad(tenantId: string): Promise<Besokssvar> {
  const finns = delade.get(tenantId);
  if (finns && Date.now() - finns.nar < DELAD_MS) return finns.svar;
  const svar = hamtaDemolank(tenantId);
  delade.set(tenantId, { nar: Date.now(), svar });
  svar.catch(() => {
    if (delade.get(tenantId)?.svar === svar) delade.delete(tenantId);
  });
  return svar;
}
/** Kortets fyra senaste, ur det delade svaret. */
const KORTETS_RADER = 4;
const hamtaSenaste = (tenantId: string) => hamtaDelad(tenantId).then((s) => ({ ...s, besokare: s.besokare.slice(0, KORTETS_RADER) }));

/**
 * `tenantId`: kunden vars arbetsyta visas. `undefined` medan Admin-översikten slår upp den
 * (skelettet står kvar), `null` när kunden inte har någon tenant att läsa ur.
 */
type Kund = { tenantId: string | null | undefined };

/** Kunden har ingen tenant att läsa demolänken ur (ingen backend-koppling än). */
function UtanTenant() {
  const { text } = useLocale();
  return (
    <EmptyState
      isCompact
      icon={<Icon icon={MousePointerClick} size="lg" color="secondary" />}
      title={text({ sv: "Kunden har ingen demolänk att visa.", en: "The customer has no demo link to show." })}
      description={text({ sv: "Arbetsytan är inte kopplad till agenterna än.", en: "The workspace is not connected to the agents yet." })}
    />
  );
}

/**
 * Kortet ur Leads-översikten (ringen och de fyra senaste), oförändrat. "Alla besök" leder till listan under.
 * `kundrad` säger vilken kunds arbetsyta kortet visar (Admin-översikten: den kund som valts i Byt kund)
 * och står först i foten.
 */
export function DemolankKort({ bas, kundrad, tenantId }: Readonly<{ bas: string; kundrad?: string } & Kund>) {
  const { text } = useLocale();
  const demo = useSvar(tenantId ? () => hamtaSenaste(tenantId) : null);
  const skydd = text({ sv: "Bara klick kan vara mottagarens e-postskydd, som öppnar länkar innan mejlet visas.", en: "A click alone may be the recipient's email security, which opens links before the email is shown." });
  return (
    <Panelkort
      id="iris-demolanken"
      titel={text({ sv: "Demolänken", en: "The demo link" })}
      hoger={<Kortlank label={text({ sv: "Alla besök", en: "All visits" })} href="#demobesok" />}
      fot={kundrad ? `${kundrad} ${skydd}` : skydd}
    >
      {tenantId === null ? (
        <UtanTenant />
      ) : demo.fel && !demo.data ? (
        <Kortfel igen={demo.igen} />
      ) : !demo.data ? (
        <Skeleton width="100%" height={200} radius={3} />
      ) : demo.data.totalt.lankar === 0 && demo.data.besokare.length === 0 ? (
        <EmptyState
          isCompact
          icon={<Icon icon={MousePointerClick} size="lg" color="secondary" />}
          title={text({ sv: "Ingen har klickat på en demolänk än.", en: "Nobody has clicked a demo link yet." })}
          description={text({ sv: "Demolänken läggs i varje första mejl när ni angett en demo under Erbjudanden.", en: "The demo link goes into every first email once you have set a demo under Offers." })}
        />
      ) : (
        <div className="flex flex-col gap-4">
          {/* Länkarna delas i tre som inte överlappar: besökta, bara klick och inte klickade. */}
          <Ringdiagram
            delar={[
              { nyckel: "besokt", namn: { sv: "Besökte demon", en: "Visited the demo" }, antal: demo.data.totalt.besokta, farg: "oklch(var(--moss))", ton: "mossa" },
              { nyckel: "klick", namn: { sv: "Bara klick", en: "Click only" }, antal: Math.max(0, demo.data.totalt.klickade - demo.data.totalt.besokta), farg: "oklch(var(--chart-ochre))", ton: "ockra" },
              { nyckel: "inget", namn: { sv: "Inte klickad än", en: "Not clicked yet" }, antal: Math.max(0, demo.data.totalt.lankar - demo.data.totalt.klickade), farg: "oklch(var(--ink) / 0.3)", ton: null }
            ]}
            enhet={{ sv: "länkar", en: "links" }}
            enhetEtt={{ sv: "länk", en: "link" }}
            etikett={{ sv: "Spårade demolänkar", en: "Tracked demo links" }}
            storlek={140}
          />
          {demo.data.besokare.length ? (
            <ul className="-mx-2 flex flex-col border-t border-ink/[0.08] pt-2">
              {demo.data.besokare.slice(0, 4).map((b, i) => (
                <Kortrad
                  key={`${b.prospect_id ?? b.foretag}-${i}`}
                  href={b.prospect_id ? `${bas}/leads/alla?lead=${encodeURIComponent(b.prospect_id)}` : `${bas}/leads/kampanjer?vy=erbjudanden`}
                  rubrik={b.foretag}
                  under={
                    b.besok > 0
                      ? text({ sv: "Besökte demon", en: "Visited the demo" })
                      : b.skanner_misstankt
                        ? text({ sv: "Bara klick, troligen e-postskydd", en: "Click only, likely email security" })
                        : text({ sv: "Bara klick", en: "Click only" })
                  }
                  ton={b.besok > 0 ? "mossa" : "ockra"}
                  tid={b.senaste_besok ?? b.senaste_klick}
                />
              ))}
            </ul>
          ) : null}
        </div>
      )}
    </Panelkort>
  );
}

/** Vilka som klickat demolänken och vilka som besökt demon (LU-174), hela listan. Översikten visar de senaste. */
export function DemoBesokare({ bas, ovanforKlar = true, tenantId }: Readonly<{ bas: string; ovanforKlar?: boolean } & Kund>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [svar, setSvar] = useState<Besokssvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [alla, setAlla] = useState(false);
  const hamta = useCallback(() => {
    if (!tenantId) return;
    setFel(null);
    setSvar(null);
    hamtaDelad(tenantId).then(setSvar, setFel);
  }, [tenantId]);
  useEffect(() => hamta(), [hamta]);
  // Översiktens länk "Alla besök" pekar hit (`#demobesok`). Bladet rullas dit en gång, när både
  // erbjudandena ovanför och besöken laddats, så att avsnittet inte flyttas undan efteråt.
  const rullat = useRef(false);
  useEffect(() => {
    if (rullat.current || !ovanforKlar || (!svar && !fel) || window.location.hash !== "#demobesok") return;
    rullat.current = true;
    window.requestAnimationFrame(() => document.getElementById("demobesok")?.scrollIntoView({ block: "start" }));
  }, [ovanforKlar, svar, fel]);

  const besokare = svar?.besokare ?? [];
  const synliga = alla ? besokare : besokare.slice(0, SYNLIGA_BESOKARE);
  type B = (typeof besokare)[number];
  const lage = (b: B) =>
    b.besok > 0 ? (
      <span className="text-[0.875rem] font-semibold text-ink">
        {b.besok > 1 ? text({ sv: `Besökt ${tal(b.besok)} gånger, senast `, en: `Visited ${tal(b.besok)} times, last ` }) : text({ sv: "Besökt ", en: "Visited " })}
        {b.senaste_besok ? <Timestamp timezoneID={TIDSZON} value={b.senaste_besok} format="date_time" /> : null}
      </span>
    ) : (
      <span className="text-[0.8125rem] text-ink-muted">
        {b.skanner_misstankt
          ? text({ sv: "Bara klick, troligen e-postskydd", en: "Click only, likely email security" })
          : text({ sv: "Bara klick (kan vara e-postskydd)", en: "Click only (may be email security)" })}
      </span>
    );
  const kolumner: TableColumn<B & { nyckel: string }>[] = [
    {
      key: "foretag",
      header: <Kolumnrubrik ikon={Users}>{text({ sv: "Bolag", en: "Company" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 220 }),
      renderCell: (b) => (
        <span className="flex min-w-0 flex-col items-start">
          <Postchip namn={b.foretag} href={b.prospect_id ? `${bas}/leads/alla?lead=${encodeURIComponent(b.prospect_id)}` : undefined} />
          {b.kontakt || b.epost ? <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{[b.kontakt, b.epost].filter(Boolean).join(", ")}</span> : null}
        </span>
      )
    },
    {
      key: "erbjudande",
      header: <Kolumnrubrik ikon={Sparkles}>{text({ sv: "Struktur och erbjudande", en: "Structure and offer" })}</Kolumnrubrik>,
      width: pixel(232),
      renderCell: (b) => <span className="text-[0.875rem] text-ink2">{[b.struktur ? b.struktur.toUpperCase() : null, b.erbjudande].filter(Boolean).join(" / ") || "-"}</span>
    },
    {
      key: "klick",
      header: <Kolumnrubrik ikon={MousePointerClick}>{text({ sv: "Senaste klick", en: "Latest click" })}</Kolumnrubrik>,
      width: pixel(220),
      renderCell: (b) => (
        <span className="text-[0.875rem] tabular-nums text-ink2">
          {b.senaste_klick ? <Timestamp timezoneID={TIDSZON} value={b.senaste_klick} format="date_time" /> : "-"}
          <span className="text-ink-muted"> ({tal(b.klick)})</span>
        </span>
      )
    },
    { key: "lage", header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(300), renderCell: lage }
  ];
  return (
    <section aria-labelledby="demobesok">
      <Avsnittsrubrik
        id="demobesok"
        titel={text({ sv: "Vilka har besökt demon", en: "Who has visited the demo" })}
        om={text({
          sv: "Besökt betyder att någon klickat, skrivit eller skrollat med mus eller finger i demon. Bara klick kan vara mottagarens e-postskydd, som öppnar länkar innan mejlet visas. Den som fått mejlet vidarebefordrat räknas som mottagaren.",
          en: "Visited means someone clicked, typed or scrolled with a mouse or finger in the demo. A click alone may be the recipient's email security, which opens links before the email is shown. Someone the email was forwarded to counts as the recipient."
        })}
      />
      {tenantId === null ? (
        <div className="py-8">
          <UtanTenant />
        </div>
      ) : fel && !svar ? (
        <div className="px-4 pb-4 sm:px-6">
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={hamta} />} />
        </div>
      ) : !svar ? (
        <div className="px-4 pb-4 sm:px-6">
          <Skeleton width="100%" height={96} radius={3} />
        </div>
      ) : besokare.length === 0 ? (
        <div className="py-8">
          <EmptyState isCompact icon={<Icon icon={MousePointerClick} size="lg" color="secondary" />} title={text({ sv: "Ingen har klickat på en demolänk än.", en: "Nobody has clicked a demo link yet." })} />
        </div>
      ) : (
        <>
          {smal ? (
            <div className="px-2">
              <List hasDividers density="balanced" edge="padded">
                {synliga.map((b, i) => (
                  <ListItem key={`${b.prospect_id ?? b.foretag}-${i}`} label={<span className="font-semibold text-ink">{b.foretag}</span>} description={<span className="flex flex-col gap-0.5">{b.kontakt || b.epost ? <span>{[b.kontakt, b.epost].filter(Boolean).join(", ")}</span> : null}{lage(b)}</span>} />
                ))}
              </List>
            </div>
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<B & { nyckel: string }> data={synliga.map((b, i) => ({ ...b, nyckel: `${b.prospect_id ?? b.foretag}-${i}` }))} columns={kolumner} idKey="nyckel" density="balanced" dividers="rows" textOverflow="truncate" />
            </div>
          )}
          <div className="crm-raknefot">
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Spårade länkar", en: "Tracked links" })}</span> <span className="crm-raknefot-tal">{tal(svar.totalt.lankar)}</span>
            </span>
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Klickade", en: "Clicked" })}</span> <span className="crm-raknefot-tal">{tal(svar.totalt.klickade)}</span>
            </span>
            <span>
              <span className="crm-raknefot-etikett">{text({ sv: "Besökta", en: "Visited" })}</span> <span className="crm-raknefot-tal">{tal(svar.totalt.besokta)}</span>
            </span>
            {!alla && besokare.length > SYNLIGA_BESOKARE ? <Button size="sm" variant="ghost" label={text({ sv: `Visa alla ${tal(besokare.length)}`, en: `Show all ${tal(besokare.length)}` })} onClick={() => setAlla(true)} /> : null}
          </div>
        </>
      )}
    </section>
  );
}
