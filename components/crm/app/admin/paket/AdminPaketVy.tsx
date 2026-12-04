"use client";

/**
 * Paket och avtal i Snajp CRM (steg 5.16, `/admin/paket`, AD-100 till AD-105, IN-094,
 * IN-095, KV-171): alla kunders paket, tillägg och kontoläge på en sida, byggd som de
 * andra adminsidorna: en rad om fyra nyckeltal, två kort i bredd och tabellen i ett kort.
 * Kunden öppnas i en panel från höger (`?kund=<id>`), där paketet, Kvittohanteraren,
 * tilläggen och kontoläget ändras.
 *
 * Beteendet är dagens (app/admin/paket/page.tsx, components/admin/PaketOversikt.tsx och
 * PaketHantering.tsx): samma lista (`GET /api/admin/tenants` genom adminproxyn) utan
 * testkunderna, samma tal och samma skrivningar (lib/crm/adminpaketkalla.ts). Efter en
 * skrivning läses listan om, så att raden visar det som står i databasen.
 *
 * SEKRETESS: bara plattformsadmin. Grinden sitter i servern (`app/(app)/admin/layout.tsx`),
 * i adminproxyn och i varje action. Importera aldrig vyn i en vy en kund ser.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Building2, CalendarClock, Package, Wallet, Activity, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { KONTOLAGE, usePris } from "@/components/crm/app/admin/paket/delar";
import { PaketPanel } from "@/components/crm/app/admin/paket/PaketPanel";
import { Ringdiagram } from "@/components/crm/app/diagram";
import { Kolumnrubrik, Nyckeltalskort, Panelkort, Postchip, Tabellskelett, useSmal, type Ton } from "@/components/crm/app/kit";
import { Kortrad, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { a } from "@/lib/admin/sprak";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { avtal, kontolage, paketcell, sammanfattaPaket, sorteraPaNamn, utanTestkunder, type Kontolage, type Paketkalla } from "@/lib/crm/adminpaket";
import { PAKETKALLA } from "@/lib/crm/adminpaketkalla";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";
import { paketForProdukter } from "@/lib/paket";
import { formateraPris } from "@/lib/pricing";

const PAKETFARG: { farg: string; ton: Ton }[] = [
  { farg: "oklch(var(--chart-blue))", ton: "bla" },
  { farg: "oklch(var(--moss))", ton: "mossa" },
  { farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { farg: "oklch(var(--seal))", ton: "sigill" }
];

type Rad = TenantRow & Record<string, unknown>;

export function AdminPaketVy({ kalla = PAKETKALLA }: Readonly<{ bas?: string; kalla?: Paketkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const pris = usePris();
  const lista = useSvar(() => adminAnrop<TenantRow[]>("/tenants", "tenants"));

  // Panelen följer adressen (`?kund=`), och hålls i eget läge så att den byts direkt.
  const params = useSearchParams();
  const adressens = params?.get("kund") ?? null;
  const [kundId, setKundId] = useState<string | null>(adressens);
  useEffect(() => setKundId(adressens), [adressens]);
  const oppna = useCallback((id: string | null) => {
    setKundId(id);
    const q = new URLSearchParams(window.location.search);
    if (id) q.set("kund", id);
    else q.delete("kund");
    const s = q.toString();
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
  }, []);

  const kunder = useMemo(() => (lista.data ? sorteraPaNamn(utanTestkunder(Array.isArray(lista.data) ? lista.data : [])) : null), [lista.data]);
  const s = kunder ? sammanfattaPaket(kunder, paketForProdukter) : null;
  const vald = kunder?.find((k) => k.id === kundId) ?? null;
  const kr = (n: number) => formateraPris(Math.round(n), locale === "sv" ? "sv-SE" : "en-GB");

  const paketText = (rad: TenantRow) => {
    const c = paketcell(rad, paketForProdukter);
    if (c.typ === "paket") return `${c.paket.namn}${c.kvitto ? text({ sv: " + Kvitto", en: " + Receipts" }) : ""}`;
    if (c.typ === "eget") return `${a("egetUrval", locale)} ${c.produkter.join(", ")}`;
    if (rad.arbetsytans_kund) return text({ sv: `Kopia, arbetsytan ligger under ${rad.arbetsytans_kund.namn}`, en: `Copy, the workspace is under ${rad.arbetsytans_kund.namn}` });
    return a("ingenArbetsyta", locale);
  };
  const avtalText = (rad: TenantRow) => {
    const x = avtal(rad);
    if (x.typ === "avtal") return text({ sv: `Avtal ${x.datum}`, en: `Contract ${x.datum}` });
    if (x.typ === "trial") return `${a("trialTill", locale)} ${x.datum}`;
    return a("ingetAvtal", locale);
  };
  const lageEtikett = (rad: TenantRow) => {
    const l = KONTOLAGE[kontolage(rad)];
    return <Badge variant={l.badge} label={text(l.namn)} />;
  };

  const kolumner: TableColumn<Rad>[] = [
    {
      key: "kund",
      header: <Kolumnrubrik ikon={Building2}>{a("kolKund", locale)}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 240 }),
      renderCell: (rad) => (
        <span className="flex min-w-0 flex-col items-start gap-0.5 py-1">
          <Postchip namn={rad.name} onClick={() => oppna(rad.id)} label={text({ sv: `Hantera ${rad.name}`, en: `Manage ${rad.name}` })} />
          {rad.slug ? (
            <span className="truncate pl-8 text-[0.8125rem] text-ink-muted">
              {rad.arbetsyta && rad.arbetsyta !== rad.name ? text({ sv: `${rad.slug} · arbetsytan ${rad.arbetsyta}`, en: `${rad.slug} · workspace ${rad.arbetsyta}` }) : rad.slug}
            </span>
          ) : null}
        </span>
      )
    },
    {
      key: "paket",
      header: <Kolumnrubrik ikon={Package}>{a("paketEtt", locale)}</Kolumnrubrik>,
      width: pixel(210),
      renderCell: (rad) => {
        const c = paketcell(rad, paketForProdukter);
        return <span className={c.typ === "paket" ? "truncate text-[0.875rem] text-ink2" : "truncate text-[0.875rem] text-ink-muted"}>{paketText(rad)}</span>;
      }
    },
    {
      key: "pris",
      align: "end",
      header: <Kolumnrubrik ikon={Wallet}>{a("pris", locale)}</Kolumnrubrik>,
      width: pixel(150),
      renderCell: (rad) => {
        const p = paketForProdukter(rad.products);
        return <span className="text-[0.875rem] tabular-nums text-ink2">{pris(p?.prisPerManad, Boolean(p))}</span>;
      }
    },
    { key: "status", header: <Kolumnrubrik ikon={Activity}>{a("status", locale)}</Kolumnrubrik>, width: pixel(120), renderCell: (rad) => lageEtikett(rad) },
    {
      key: "avtal",
      header: <Kolumnrubrik ikon={CalendarClock}>{a("kolAvtal", locale)}</Kolumnrubrik>,
      width: pixel(240),
      renderCell: (rad) => <span className={avtal(rad).typ === "avtal" ? "text-[0.875rem] tabular-nums text-ink2" : "text-[0.875rem] tabular-nums text-ink-muted"}>{avtalText(rad)}</span>
    },
    {
      key: "hantera",
      align: "end",
      header: <span className="sr-only">{a("hantera", locale)}</span>,
      width: pixel(112),
      renderCell: (rad) => <Button size="sm" variant="secondary" label={a("hantera", locale)} onClick={() => oppna(rad.id)} />
    }
  ];

  return (
    <Sida objekt="paket" rubrik={text({ sv: "Paket och avtal", en: "Plans and contracts" })} antal={kunder ? tal(kunder.length) : undefined} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-2">
        {lista.fel && !lista.data ? (
          <Felruta fel={lista.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={lista.igen} />} />
        ) : (
          <>
            <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort etikett={a("aktivaKunder", locale)} varde={s ? s.aktiva : null} rad={s ? text({ sv: `av ${tal(s.totalt)} kunder`, en: `of ${tal(s.totalt)} customers` }) : undefined} />
                <Nyckeltalskort etikett={a("pausade", locale)} varde={s ? s.pausade : null} rad={text({ sv: "Fakturering och agenter pausade", en: "Billing and agents paused" })} />
              </Grid>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort etikett={a("avslutade", locale)} varde={s ? s.avslutade : null} rad={text({ sv: "Kontot avslutat", en: "Account closed" })} />
                <Nyckeltalskort etikett={a("paketvardePerManad", locale)} varde={s ? kr(s.manadsvarde) : null} rad={a("aktivaMedExaktPaket", locale)} />
              </Grid>
            </Grid>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Panelkort id="paket-fordelning" titel={text({ sv: "Paket bland aktiva kunder", en: "Plans among active customers" })} fot={text({ sv: "Eget urval är produkter som inte bildar ett paket.", en: "Custom selection is products that do not make up a plan." })}>
                {!s ? (
                  <Skeleton width="100%" height={180} radius={3} />
                ) : s.aktiva === 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Package} size="lg" color="secondary" />} title={text({ sv: "Ingen aktiv kund har ett paket.", en: "No active customer has a plan." })} />
                ) : (
                  <Ringdiagram
                    delar={s.perPaket.map((p, i) => ({
                      nyckel: p.nyckel,
                      namn: p.paket ? { sv: p.paket.namn, en: p.paket.namn } : { sv: "Eget urval", en: "Custom selection" },
                      antal: p.antal,
                      farg: p.paket ? PAKETFARG[i % PAKETFARG.length].farg : "oklch(var(--ink) / 0.3)",
                      ton: p.paket ? PAKETFARG[i % PAKETFARG.length].ton : null
                    }))}
                    enhet={{ sv: "aktiva kunder", en: "active customers" }}
                    enhetEtt={{ sv: "aktiv kund", en: "active customer" }}
                    etikett={{ sv: "Kunder per paket", en: "Customers per plan" }}
                    storlek={180}
                  />
                )}
              </Panelkort>
              <Panelkort id="paket-lage" titel={a("kontolage", locale)} fot={text({ sv: "Testkunderna står inte med: de har inget paket att fakturera.", en: "Test customers are not included: they have no plan to bill." })}>
                {!s ? (
                  <Skeleton width="100%" height={180} radius={3} />
                ) : s.totalt === 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Users} size="lg" color="secondary" />} title={text({ sv: "Inga kunder än.", en: "No customers yet." })} />
                ) : (
                  <Ringdiagram
                    delar={(["aktiv", "pausad", "avstangd"] as Kontolage[]).map((l) => ({
                      nyckel: l,
                      namn: KONTOLAGE[l].namn,
                      antal: l === "aktiv" ? s.aktiva : l === "pausad" ? s.pausade : s.avslutade,
                      farg: KONTOLAGE[l].farg,
                      ton: KONTOLAGE[l].ton
                    }))}
                    enhet={{ sv: "kunder", en: "customers" }}
                    enhetEtt={{ sv: "kund", en: "customer" }}
                    etikett={{ sv: "Kunder per läge", en: "Customers per status" }}
                    storlek={180}
                  />
                )}
              </Panelkort>
            </div>

            <Panelkort
              id="paket-kunder"
              titel={a("kundernasPaket", locale)}
              hoger={kunder ? <Badge variant="neutral" label={<span className="tabular-nums">{tal(kunder.length)}</span>} /> : null}
              fot={kunder && kunder.length > 0 ? text({ sv: "Hantera öppnar kunden: paketet, tilläggen och kontoläget. Ett byte gäller direkt.", en: "Manage opens the customer: the plan, the add-ons and the account status. A change applies immediately." }) : undefined}
            >
              {!kunder ? (
                <Tabellskelett rader={5} kolumner={5} markering={false} />
              ) : kunder.length === 0 ? (
                <EmptyState isCompact icon={<Icon icon={Users} size="lg" color="secondary" />} title={text({ sv: "Inga kunder att visa.", en: "No customers to show." })} description={text({ sv: "Testkunderna står inte med här.", en: "Test customers are not listed here." })} />
              ) : smal ? (
                <ul className="-mx-2 flex flex-col">
                  {kunder.map((rad) => (
                    <Kortrad
                      key={rad.id}
                      rubrik={rad.name}
                      under={`${paketText(rad)} · ${text(KONTOLAGE[kontolage(rad)].namn)} · ${avtalText(rad)}`}
                      ton={KONTOLAGE[kontolage(rad)].ton}
                      slut={<Button size="sm" variant="secondary" label={a("hantera", locale)} onClick={() => oppna(rad.id)} />}
                    />
                  ))}
                </ul>
              ) : (
                <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
                  <Table<Rad> data={kunder as Rad[]} columns={kolumner} idKey="id" density="balanced" dividers="rows" textOverflow="truncate" />
                </div>
              )}
            </Panelkort>
          </>
        )}
      </div>

      <PaketPanel kund={vald} oppen={kundId != null} stang={() => oppna(null)} oppnaKund={oppna} kalla={kalla} andrad={lista.igen} laddar={!kunder && !lista.fel} />
    </Sida>
  );
}
