"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Box, FlaskConical, Mail, Plus, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Kolumnrubrik, Objektikon, Prick, Tabellskelett, Vyval, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { CrmFel } from "@/lib/crm/api";
import { hamtaProdukter, skapaProdukt } from "@/lib/crm/iris/produktanrop";
import { NYTTA_MAX, PRODUKT_NAMN_MAX, flikUr, landning, produktvag, testlage, upplaggsnamn, type Produkt, type Produktlista } from "@/lib/crm/iris/produkter";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale, type Localized } from "@/lib/i18n";

type Lista = "aktiva" | "arkiverade";
const LISTNAMN: Record<Lista, Localized> = { aktiva: { sv: "Produkter", en: "Products" }, arkiverade: { sv: "Arkiverade", en: "Archived" } };

const felText = (e: unknown, text: (v: Localized) => string) =>
  e instanceof CrmFel ? text(e.text) : text({ sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });

/** Det produkten skriver nya mejl i: testet när ett pågår, annars standardupplägget. */
export function iBrukText(p: Pick<Produkt, "upplagg" | "test">, text: (v: Localized) => string, tal: (n: number) => string): string {
  if (p.test && p.test.status !== "avslutat") {
    return p.test.status === "pausat"
      ? text({ sv: `Test med ${tal(p.test.armar)} upplägg, pausat`, en: `Test of ${tal(p.test.armar)} formats, paused` })
      : text({ sv: `Test med ${tal(p.test.armar)} upplägg`, en: `Test of ${tal(p.test.armar)} formats` });
  }
  const standard = p.upplagg.find((u) => u.standard);
  return standard ? text(upplaggsnamn({ ...standard, last: standard.bas !== "eget" })) : text({ sv: "A, utförlig", en: "A, detailed" });
}

/**
 * Leads › Produkter (planen P6 steg 7): kundens produkter som rader, med upplägget
 * nya mejl skrivs i och läget i testet. Varje produkt är ett projekt med egen
 * målgrupp, egna erbjudanden, egna mejlupplägg och egna körningar (ProduktVy.tsx).
 *
 * - En kund med EN aktiv produkt landar direkt på produkten, och `?flik=` följer
 *   med (en gammal länk till Erbjudanden når produktens flik). `?lista=1` visar
 *   listan ändå: dit leder produktens Tillbaka-knapp.
 * - Lägg till produkt öppnar en dialog med namnet och nyttan; resten fylls i på
 *   produktens sida. Varje produkt får de låsta uppläggen A och B av backenden.
 * - Arkiverade produkter står under Arkiverade och går att ta tillbaka därifrån.
 *
 * Skrivningen är stängd i läsrollen och under ett kundbesök (`useSkrivratt()`), och
 * backenden nekar demonyckeln och kundbesöket på samma sätt.
 */
export function ProdukterVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const router = useRouter();
  const params = useSearchParams();
  const skriv = useSkrivratt();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  const tvingaLista = params?.get("lista") === "1";
  const flik = flikUr(params?.get("flik"));

  const [lista, setLista] = useState<Lista>("aktiva");
  const [data, setData] = useState<Produktlista | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [leder, setLeder] = useState(false);
  const hamta = useCallback(async () => {
    try {
      const svar = lista === "aktiva" ? await hamtaProdukter() : await irisAnrop<Produktlista>("/leads/produkter?arkiverade=true");
      setFel(null);
      // En kund med en enda produkt öppnar den direkt (planen P6). Fliken följer med.
      const ensam = lista === "aktiva" && !tvingaLista ? landning(svar.produkter) : null;
      if (ensam) {
        setLeder(true);
        router.replace(produktvag(bas, ensam, flik));
        return;
      }
      setData(svar);
    } catch (e) {
      setFel(e);
    }
  }, [bas, flik, lista, router, tvingaLista]);
  useEffect(() => {
    setData(null);
    void hamta();
  }, [hamta]);

  const rader = (data?.produkter ?? []).filter((p) => (lista === "aktiva" ? !p.arkiverad : p.arkiverad) && p.id);
  const aktiva = lista === "aktiva" && data ? rader.length : null;
  const fullt = data != null && lista === "aktiva" && rader.length >= data.max;
  const [ny, setNy] = useState(false);
  const oppna = (p: Produkt) => p.id && router.push(produktvag(bas, p.id, flik === "oversikt" ? null : flik));

  const nyKnapp = (variant: "primary" | "secondary") => (
    <Button
      label={text({ sv: "Lägg till produkt", en: "Add product" })}
      variant={variant}
      icon={<Icon icon={Plus} size="sm" />}
      isIconOnly={smal && variant === "primary"}
      isDisabled={!skriv.far || data == null || fullt}
      tooltip={skriv.skal ?? (fullt ? text({ sv: `Högst ${tal(data?.max ?? 8)} produkter. Arkivera en för att lägga till en ny.`, en: `At most ${tal(data?.max ?? 8)} products. Archive one to add a new one.` }) : undefined)}
      onClick={() => setNy(true)}
    />
  );

  const testetikett = (p: Produkt) => {
    const l = testlage(p.test ? { status: p.test.status, ledare: null } : null);
    if (l === "inget") return <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inget test", en: "No test" })}</span>;
    if (l === "pausat") return <Badge variant="neutral" label={text({ sv: "Pausat", en: "Paused" })} icon={<Prick ton="mineral" />} />;
    return <Badge variant="yellow" label={text({ sv: "Pågår", en: "Running" })} icon={<Prick ton="ockra" pulserar />} />;
  };
  const segmentText = (p: Produkt) =>
    p.malgrupp.segment.length
      ? p.malgrupp.segment.map((s) => s.bransch).join(", ")
      : text({ sv: "Ingen egen målgrupp", en: "No audience of its own" });

  const kolumner: TableColumn<Produkt>[] = [
    {
      key: "namn",
      header: <Kolumnrubrik ikon={Box}>{text({ sv: "Produkt", en: "Product" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 280 }),
      renderCell: (p) => (
        <span className="flex min-w-0 flex-col items-start">
          <button type="button" onClick={() => oppna(p)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2 text-left">
            <Objektikon objekt="produkter" storlek={20} />
            <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{p.namn}</span>
          </button>
          <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{p.nytta || text({ sv: "Ingen nytta beskriven än", en: "No benefit described yet" })}</span>
        </span>
      )
    },
    { key: "malgrupp", header: <Kolumnrubrik ikon={Users}>{text({ sv: "Målgrupp", en: "Audience" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 180 }), renderCell: (p) => <span className="block truncate text-[0.875rem] text-ink2">{segmentText(p)}</span> },
    { key: "upplagg", header: <Kolumnrubrik ikon={Mail}>{text({ sv: "Mejlen skrivs i", en: "Emails are written in" })}</Kolumnrubrik>, width: pixel(232), renderCell: (p) => <span className="block truncate text-[0.875rem] text-ink2">{iBrukText(p, text, tal)}</span> },
    { key: "test", header: <Kolumnrubrik ikon={FlaskConical}>{text({ sv: "Test", en: "Test" })}</Kolumnrubrik>, width: pixel(140), renderCell: testetikett }
  ];

  const vyval = (
    <Vyval
      value={lista}
      onChange={(v) => setLista(v)}
      label={text({ sv: "Visa", en: "Show" })}
      val={(["aktiva", "arkiverade"] as const).map((v) => ({ v, namn: text(LISTNAMN[v]), antal: v === "aktiva" && aktiva != null ? tal(aktiva) : undefined }))}
    />
  );

  return (
    <Sida objekt="produkter" rubrik={text({ sv: "Produkter", en: "Products" })} antal={aktiva != null ? tal(aktiva) : undefined} atgarder={nyKnapp("primary")} vyrad={vyval}>
      <div className="crm-bolag">
        <p className="max-w-[90ch] px-4 pb-1 pt-3 text-[0.875rem] text-ink-muted sm:px-6">
          {text({
            sv: "Varje produkt är ett eget projekt: egen målgrupp, egna erbjudanden, egna mejlupplägg och egna körningar. Iris väljer produkt per bolag när en körning inte gäller en viss produkt.",
            en: "Each product is a project of its own: its own audience, offers, email formats and runs. Iris picks the product per company when a run is not for a particular product."
          })}
        </p>
        {fel && !data ? (
          <div className="p-4 sm:p-6">
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        ) : !data || leder ? (
          <Tabellskelett rader={3} kolumner={smal ? 2 : 4} markering={false} label={leder ? text({ sv: "Öppnar produkten", en: "Opening the product" }) : text({ sv: "Hämtar produkterna", en: "Loading the products" })} />
        ) : rader.length === 0 ? (
          <div className="p-4 sm:p-6">
            {lista === "arkiverade" ? (
              <EmptyState icon={<Icon icon={Box} size="lg" color="secondary" />} title={text({ sv: "Inga arkiverade produkter", en: "No archived products" })} description={text({ sv: "En produkt ni arkiverar står här och går att ta tillbaka.", en: "A product you archive is listed here and can be brought back." })} />
            ) : (
              <EmptyState
                icon={<Icon icon={Box} size="lg" color="secondary" />}
                title={text({ sv: "Inga produkter än", en: "No products yet" })}
                description={text({
                  sv: "Lägg till det ni säljer. Varje produkt får egen målgrupp, egna erbjudanden och egna mejlupplägg, och Iris skriver mejlen efter den.",
                  en: "Add what you sell. Each product gets its own audience, offers and email formats, and Iris writes the emails from it."
                })}
                actions={nyKnapp("secondary")}
              />
            )}
          </div>
        ) : smal ? (
          <div className="px-2">
            <List hasDividers density="balanced" edge="padded">
              {rader.map((p) => (
                <ListItem
                  key={p.id}
                  label={<span className="font-semibold text-ink">{p.namn}</span>}
                  description={`${iBrukText(p, text, tal)}. ${segmentText(p)}.`}
                  startContent={<Objektikon objekt="produkter" storlek={32} />}
                  onClick={() => oppna(p)}
                />
              ))}
            </List>
          </div>
        ) : (
          <div className="crm-tabell crm-tabell-utan-val">
            <Table<Produkt> data={rader} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
            <div className="crm-raknefot">
              <span>
                <span className="crm-raknefot-etikett">{text(LISTNAMN[lista])}</span> <span className="crm-raknefot-tal">{tal(rader.length)}</span>
              </span>
              {lista === "aktiva" ? <span className="crm-raknefot-etikett">{text({ sv: `Högst ${tal(data.max)} aktiva produkter.`, en: `At most ${tal(data.max)} active products.` })}</span> : null}
            </div>
          </div>
        )}
      </div>
      {ny ? (
        <NyProdukt
          stang={() => setNy(false)}
          skapad={(p) => {
            setNy(false);
            if (p.id) router.push(produktvag(bas, p.id));
          }}
          skrivFar={skriv.far}
        />
      ) : null}
    </Sida>
  );
}

/** Lägg till produkt: namnet och nyttan. Resten fylls i på produktens sida. */
function NyProdukt({ stang, skapad, skrivFar }: Readonly<{ stang: () => void; skapad: (p: Produkt) => void; skrivFar: boolean }>) {
  const { text } = useLocale();
  const [namn, setNamn] = useState("");
  const [nytta, setNytta] = useState("");
  const [namnfel, setNamnfel] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !skrivFar) return;
    if (!namn.trim()) {
      setNamnfel(text({ sv: "Ge produkten ett namn.", en: "Give the product a name." }));
      return;
    }
    setSparar(true);
    setFel(null);
    try {
      skapad(await skapaProdukt({ namn: namn.trim(), nytta: nytta.trim() }));
    } catch (er) {
      setFel(felText(er, text));
    } finally {
      setSparar(false);
    }
  }
  return (
    <Dialog isOpen onOpenChange={(o) => !o && !sparar && stang()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: "Lägg till produkt", en: "Add product" })} subtitle={text({ sv: "Produkten får de låsta uppläggen A och B. Målgrupp, erbjudanden och egna upplägg lägger du till på produktens sida.", en: "The product gets the locked formats A and B. You add the audience, offers and your own formats on the product's page." })} onOpenChange={(o) => !o && !sparar && stang()} />}
        content={
          <LayoutContent>
            <form id="crm-ny-produkt" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <TextInput
                label={text({ sv: "Produktens namn", en: "Name of the product" })}
                value={namn}
                onChange={(v) => {
                  setNamn(v.slice(0, PRODUKT_NAMN_MAX));
                  setNamnfel(null);
                }}
                isDisabled={sparar || !skrivFar}
                status={namnfel ? { type: "error", message: namnfel } : undefined}
                width="100%"
              />
              <TextArea
                label={text({ sv: "Nyttan för kunden", en: "The benefit for the customer" })}
                description={text({ sv: `${nytta.length} av ${NYTTA_MAX} tecken. Vad kunden får, i en eller två meningar.`, en: `${nytta.length} of ${NYTTA_MAX} characters. What the customer gets, in one or two sentences.` })}
                value={nytta}
                onChange={(v) => setNytta(v.slice(0, NYTTA_MAX))}
                rows={3}
                maxLength={NYTTA_MAX}
                isDisabled={sparar || !skrivFar}
                width="100%"
              />
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-ny-produkt" variant="primary" label={text({ sv: "Lägg till produkten", en: "Add the product" })} isLoading={sparar} isDisabled={!skrivFar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
