"use client";

/**
 * Demolänkens data: vilka som klickat på demolänken i Iris första mejl och vilka som besökt demon
 * (LU-174). Datan har ingen kundväg (SEC-08): den läses genom adminproxyn,
 * `GET /api/admin/tenants/{id}/demolank?limit=` (admin.py:tenant_demolank), för den kund
 * Admin-översikten valt (`tenantId`).
 *
 * Antons beslut 2026-11-29: "Demolänkdatan är jättebra, men det får ENDAST vara synligt från
 * Admin-översikten." Komponenterna flyttades därför hit ur Leads-översikten och Erbjudanden.
 * Admin-översikten (steg 5.14, `/admin`) visar `DemolankKort` bland sina kort och `DemoBesokare`
 * (hela listan) under dem. Importera dem aldrig i en vy som en kund ser.
 *
 * Sebbes beställning 2026-12-04: kortet är en låg ruta med tre tal (länkklick, besökt sidan och
 * skapat konto) i stället för ringen och de fyra senaste, och både kortet och listan uppdaterar
 * sig själva medan sidan är öppen.
 */

import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { MousePointerClick, Sparkles, Tag, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Avsnittsrubrik } from "@/components/crm/app/iris/Erbjudanden";
import { Kolumnrubrik, Panelkort, Postchip, Prick, useSmal } from "@/components/crm/app/kit";
import { Kortfel, Kortlank } from "@/components/crm/app/oversiktdelar";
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
 * Kortet och listan står på samma sida och läser SAMMA svar: frågan är backendens tyngsta på
 * Admin-översikten (5 till 7 sekunder i development 2026-12-03). Ett lager per kund håller det
 * senaste svaret och den fråga som pågår, och säger till sina lyssnare när ett nytt svar kommit.
 *
 * Uppdateringen sker av sig själv (Sebbes beställning 2026-12-04): en gång i minuten medan fliken
 * syns, och direkt när man kommer tillbaka till fliken. En fråga i taget, och ett svar som är
 * yngre än tio sekunder återanvänds. Faller en uppdatering står de förra talen kvar: felet visas
 * bara när det inte finns något svar alls.
 */
const DELAD_MS = 10_000;
const UPPDATERA_MS = 60_000;
type Lager = { svar: Besokssvar | null; fel: unknown; nar: number; pagar: Promise<void> | null; lyssnare: Set<() => void> };
const lager = new Map<string, Lager>();
function lagerFor(tenantId: string): Lager {
  let l = lager.get(tenantId);
  if (!l) {
    l = { svar: null, fel: null, nar: 0, pagar: null, lyssnare: new Set() };
    lager.set(tenantId, l);
  }
  return l;
}
function uppdatera(tenantId: string, tvinga = false): Promise<void> {
  const l = lagerFor(tenantId);
  if (l.pagar) return l.pagar;
  if (!tvinga && l.svar && Date.now() - l.nar < DELAD_MS) return Promise.resolve();
  l.pagar = hamtaDemolank(tenantId)
    .then(
      (svar) => {
        l.svar = svar;
        l.fel = null;
        l.nar = Date.now();
      },
      (fel) => {
        l.fel = fel;
      }
    )
    .finally(() => {
      l.pagar = null;
      l.lyssnare.forEach((f) => f());
    });
  return l.pagar;
}

/** Kundens demolänk, hållen aktuell. `data` är null tills det första svaret kommit. */
function useDemolank(tenantId: string | null | undefined): { data: Besokssvar | null; fel: unknown; igen: () => void } {
  const [, rita] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    if (!tenantId) return;
    const l = lagerFor(tenantId);
    l.lyssnare.add(rita);
    const varv = () => {
      if (document.visibilityState === "visible") void uppdatera(tenantId);
    };
    varv();
    const id = window.setInterval(varv, UPPDATERA_MS);
    document.addEventListener("visibilitychange", varv);
    return () => {
      l.lyssnare.delete(rita);
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", varv);
    };
  }, [tenantId]);
  const l = tenantId ? lager.get(tenantId) : undefined;
  const igen = useCallback(() => {
    if (tenantId) void uppdatera(tenantId, true);
  }, [tenantId]);
  return { data: l?.svar ?? null, fel: l?.fel ?? null, igen };
}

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
 * Demolänkens tre tal i en låg ruta: hur många länkar som klickats, hur många mottagare som varit
 * inne på sidan och hur många som skapat konto. "Alla besök" leder till listan under.
 * `kundrad` säger vilken kunds arbetsyta rutan visar (den kund som valts i Byt kund) och står i foten.
 *
 * Skapat konto räknas utan ny spårning: mottagarens adress jämförs med de registrerade kontona, och
 * kontot ska vara skapat efter länken (leads.py:demolankslage). Går det inte att räkna står ett streck.
 */
export function DemolankKort({ kundrad, tenantId }: Readonly<{ kundrad?: string } & Kund>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const demo = useDemolank(tenantId);
  const t = demo.data?.totalt;
  const rutor = t
    ? [
        {
          id: "klick",
          namn: text({ sv: "Länkklick", en: "Link clicks" }),
          varde: tal(t.klickade),
          under: t.lankar === 1 ? text({ sv: "av 1 skickad länk", en: "of 1 link sent" }) : text({ sv: `av ${tal(t.lankar)} skickade länkar`, en: `of ${tal(t.lankar)} links sent` })
        },
        { id: "besok", namn: text({ sv: "Besökt sidan", en: "Visited the page" }), varde: tal(t.besokta), under: text({ sv: "har klickat eller skrivit i demon", en: "clicked or typed in the demo" }) },
        {
          id: "konto",
          namn: text({ sv: "Skapat konto", en: "Created an account" }),
          varde: t.konton == null ? "–" : tal(t.konton),
          under: t.konton == null ? text({ sv: "går inte att räkna just nu", en: "cannot be counted right now" }) : text({ sv: "med adressen som fick länken", en: "with the address that got the link" })
        }
      ]
    : [];
  const live = (
    <span className="inline-flex items-center gap-1.5">
      <Prick ton="mossa" pulserar />
      {text({ sv: "Uppdateras automatiskt.", en: "Updates automatically." })}
    </span>
  );
  return (
    <Panelkort
      id="iris-demolanken"
      titel={text({ sv: "Demolänken", en: "The demo link" })}
      hoger={<Kortlank label={text({ sv: "Alla besök", en: "All visits" })} href="#demobesok" />}
      fot={
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.8125rem] text-ink-muted">
          {tenantId ? live : null}
          {kundrad ? <span>{kundrad}</span> : null}
        </p>
      }
    >
      {tenantId === null ? (
        <UtanTenant />
      ) : demo.fel && !demo.data ? (
        <Kortfel igen={demo.igen} />
      ) : !demo.data ? (
        <Skeleton width="100%" height={56} radius={3} />
      ) : (
        <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-3" aria-live="polite">
          {rutor.map((r) => (
            <div key={r.id} className="min-w-0">
              <dt className="text-[0.8125rem] text-ink-muted">{r.namn}</dt>
              <dd className="crm-tal mt-1 text-[1.5rem] font-semibold leading-none tabular-nums text-ink">{r.varde}</dd>
              <dd className="mt-1.5 text-[0.8125rem] text-ink-muted">{r.under}</dd>
            </div>
          ))}
        </dl>
      )}
    </Panelkort>
  );
}

/** Vilka som klickat demolänken och vilka som besökt demon (LU-174), hela listan. Översikten visar de senaste. */
export function DemoBesokare({ bas, ovanforKlar = true, tenantId }: Readonly<{ bas: string; ovanforKlar?: boolean } & Kund>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  // Samma svar som kortet ovanför, och samma uppdatering av sig själv (useDemolank).
  const { data: svar, fel, igen: hamta } = useDemolank(tenantId);
  const [alla, setAlla] = useState(false);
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
    b.besok > 0 || b.konto ? (
      <span className="inline-flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[0.875rem] font-semibold text-ink">
        {b.besok > 0 ? (
          <span>
            {b.besok > 1 ? text({ sv: `Besökt ${tal(b.besok)} gånger, senast `, en: `Visited ${tal(b.besok)} times, last ` }) : text({ sv: "Besökt ", en: "Visited " })}
            {b.senaste_besok ? <Timestamp timezoneID={TIDSZON} value={b.senaste_besok} format="date_time" /> : null}
          </span>
        ) : null}
        {b.konto ? <Badge variant="green" label={text({ sv: "Skapat konto", en: "Created an account" })} /> : null}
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
            {svar.totalt.konton != null ? (
              <span>
                <span className="crm-raknefot-etikett">{text({ sv: "Skapat konto", en: "Created an account" })}</span> <span className="crm-raknefot-tal">{tal(svar.totalt.konton)}</span>
              </span>
            ) : null}
            {!alla && besokare.length > SYNLIGA_BESOKARE ? <Button size="sm" variant="ghost" label={text({ sv: `Visa alla ${tal(besokare.length)}`, en: `Show all ${tal(besokare.length)}` })} onClick={() => setAlla(true)} /> : null}
          </div>
        </>
      )}
    </section>
  );
}
