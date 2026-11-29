"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CalendarClock, Clock, FilePen, Globe, Hash, Link2, MessageSquareReply, MessageSquareX, MousePointerClick, Plus, Send, Shapes, Sparkles, Tag, Trash2, Trophy, Users, Weight } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { NumberInput } from "@astryxdesign/core/NumberInput";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Switch } from "@astryxdesign/core/Switch";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useToast } from "@astryxdesign/core/Toast";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Kolumnrubrik, Objektikon, Postchip, Prick, Tabellskelett, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { TIDSZON } from "@/components/crm/app/Tradvy";
import { CrmFel } from "@/lib/crm/api";
import {
  ALLA,
  FORMER,
  KATALOG,
  NAMN_MAX,
  URL_MAX,
  VILLKOR_MAX,
  demofaltAv,
  faltnycklar,
  hamtaDemobesok,
  hamtaErbjudanden,
  procent,
  radernaAv,
  sparaErbjudanden,
  sparkropp,
  type Arm,
  type Besokssvar,
  type Erbjudanderad,
  type Erbjudandesvar,
  type Form
} from "@/lib/crm/iris/kampanjer";
import { useLocale, type Localized } from "@/lib/i18n";

const felText = (e: unknown, text: (v: Localized) => string) =>
  e instanceof CrmFel ? text(e.text) : text({ sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });

function skrivAdress(andra: Record<string, string | null>) {
  const q = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(andra)) {
    if (v) q.set(k, v);
    else q.delete(k);
  }
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

const STRUKTURNAMN: Record<string, Localized> = { a: { sv: "A, utförlig", en: "A, detailed" }, b: { sv: "B, kort fråga", en: "B, short question" } };
const LAGE: Record<Arm["lage"], Localized> = { leder: { sv: "Leder", en: "Leading" }, for_tidigt: { sv: "För tidigt att säga", en: "Too early to tell" } };
type Texta = (v: Localized) => string;
/** Ental och flertal för telefonradernas tal. */
const skickadeText = (n: number, tal: (n: number) => string, text: Texta) => (n === 1 ? text({ sv: "1 skickat", en: "1 sent" }) : text({ sv: `${tal(n)} skickade`, en: `${tal(n)} sent` }));
const svarText = (n: number, tal: (n: number) => string, text: Texta) => (n === 1 ? text({ sv: "1 svar", en: "1 reply" }) : text({ sv: `${tal(n)} svar`, en: `${tal(n)} replies` }));
const motenText = (n: number, tal: (n: number) => string, text: Texta) => (n === 1 ? text({ sv: "1 möte", en: "1 meeting" }) : text({ sv: `${tal(n)} möten`, en: `${tal(n)} meetings` }));

/** Antalet demobesökare som syns innan Visa alla (som dagens vy). */
const SYNLIGA_BESOKARE = 25;

/**
 * Iris › Kampanjer › Erbjudanden (steg 4.10, vyn `?vy=erbjudanden` i KampanjerVy):
 * erbjudandena Iris A/B-testar i de kalla mejlen, demolänken, utkastens struktur
 * A/B och vilka som besökt demon. Beteendet följer dagens
 * `components/leads/IrisErbjudanden.tsx`; formen är verktygslådans.
 *
 * - **Tabellen:** ett erbjudande per rad med växeln (sparas direkt), vikten och
 *   måtten ur servern. Raden öppnar erbjudandets panel (`?erbjudande=<nyckel>`)
 *   med villkoren och alla mått; Ändra öppnar formuläret i dialog.
 * - **Sparningen** skickar hela inställningen (`PUT /leads/erbjudanden`), som
 *   dagens vy. Ett erbjudande slås bara på när villkoren är ifyllda.
 * - **Demolänk** i sidhuvudet: adressen per produkt i en dialog.
 *
 * Inget här har ett testläge: sparningen ändrar kundens riktiga inställning och
 * är stängd under ett kundbesök och i läsrollen (`useSkrivratt()`).
 */
export function ErbjudandenSida({ vyval, antal, bas = "/crm" }: Readonly<{ vyval: React.ReactNode; antal?: string; bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const params = useSearchParams();
  const visa = useToast();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  const skriv = useSkrivratt();

  const [data, setData] = useState<Erbjudandesvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const hamta = useCallback(async () => {
    try {
      setData(await hamtaErbjudanden());
      setFel(null);
    } catch (e) {
      setFel(e);
    }
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);
  const rader = data ? radernaAv(data) : [];
  const armar = new Map((data?.resultat.armar ?? []).map((a) => [a.nyckel, a]));

  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  const sag = (t: string, arFel = false) => {
    setBesked({ text: t, fel: arFel });
    setStatusbesked(t);
    if (!arFel) visa({ body: t, uniqueID: "iris-erbjudanden" });
  };

  const visatNamn = useCallback(
    (r: Pick<Erbjudanderad, "nyckel" | "namn" | "egen">) => (r.egen ? r.namn || text({ sv: "Nytt erbjudande", en: "New offer" }) : KATALOG[r.nyckel] ? text(KATALOG[r.nyckel].namn) : r.namn),
    [text]
  );

  // Hela inställningen sparas på en gång, med raderna och demolänken som de står efter ändringen.
  const [sparar, setSparar] = useState<string | null>(null);
  async function spara(nya: Erbjudanderad[], demofalt: Record<string, string>, nyckel: string, klar: string): Promise<string | null> {
    if (!data || !skriv.far) return null;
    setSparar(nyckel);
    try {
      const svar = await sparaErbjudanden(sparkropp(data, nya, demofalt));
      setData(svar);
      sag(klar);
      return null;
    } catch (e) {
      const t = felText(e, text);
      sag(t, true);
      return t;
    } finally {
      setSparar(null);
    }
  }

  // ---- Panelen och dialogerna ------------------------------------------------------------------
  const [oppen, setOppen] = useState<string | null>(params?.get("erbjudande") ?? null);
  const oppna = (nyckel: string) => {
    setOppen(nyckel);
    skrivAdress({ erbjudande: nyckel });
  };
  const stang = () => {
    setOppen(null);
    skrivAdress({ erbjudande: null });
  };
  const [formular, setFormular] = useState<{ rad: Erbjudanderad; ny: boolean; slaPa?: boolean } | null>(null);
  const [demoOppen, setDemoOppen] = useState(false);
  const [taBort, setTaBort] = useState<Erbjudanderad | null>(null);

  function vaxla(r: Erbjudanderad, pa: boolean) {
    if (pa && !Object.values(r.villkor).some((v) => v.trim())) {
      // Utan villkor går det inte att slå på: formuläret öppnas med felet vid villkoren.
      setFormular({ rad: { ...r, pa: true }, ny: false, slaPa: true });
      return;
    }
    const nya = rader.map((x) => (x.nyckel === r.nyckel ? { ...x, pa } : x));
    void spara(nya, data ? demofaltAv(data) : {}, r.nyckel, pa ? text({ sv: `${visatNamn(r)} är påslaget. Gäller nya utkast.`, en: `${visatNamn(r)} is switched on. Applies to new drafts.` }) : text({ sv: `${visatNamn(r)} är avslaget. Gäller nya utkast.`, en: `${visatNamn(r)} is switched off. Applies to new drafts.` }));
  }

  function nyttErbjudande() {
    if (!data) return;
    setFormular({
      ny: true,
      // Nyckeln är bara ett id (a-z, 0-9, _ och -); kunden ser namnet.
      rad: { nyckel: `eget-${Date.now().toString(36)}`, namn: "", form: "rak", egen: true, pa: false, vikt: 1, villkor: Object.fromEntries(faltnycklar(data).map((p) => [p, ""])) }
    });
  }

  // ---- Tabellen ----------------------------------------------------------------------------------
  const lageEtikett = (a: Arm | undefined, pa: boolean) => {
    if (!a || a.utkast === 0) return <span className="text-[0.8125rem] text-ink-muted">{pa ? text({ sv: "Inga utkast än", en: "No drafts yet" }) : "-"}</span>;
    return a.lage === "leder" ? <Badge variant="green" label={text(LAGE.leder)} icon={<Prick ton="mossa" />} /> : <Badge variant="neutral" label={text(LAGE.for_tidigt)} />;
  };
  const kolumner: TableColumn<Erbjudanderad>[] = [
    {
      key: "namn",
      header: <Kolumnrubrik ikon={Sparkles}>{text({ sv: "Erbjudande", en: "Offer" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 300 }),
      renderCell: (r) => (
        <span className="flex min-w-0 flex-col items-start">
          <button type="button" onClick={() => oppna(r.nyckel)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2 text-left">
            <Objektikon ikon={Sparkles} ton={r.egen ? "bla" : "ockra"} storlek={20} />
            <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{visatNamn(r)}</span>
          </button>
          <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{KATALOG[r.nyckel] ? text(KATALOG[r.nyckel].om) : text(FORMER[r.form].namn)}</span>
        </span>
      )
    },
    {
      key: "pa",
      header: <Kolumnrubrik ikon={Tag}>{text({ sv: "I mejlen", en: "In emails" })}</Kolumnrubrik>,
      width: pixel(96),
      renderCell: (r) => (
        <Switch
          label={text({ sv: `${visatNamn(r)} i mejlen`, en: `${visatNamn(r)} in the emails` })}
          isLabelHidden
          value={r.pa}
          onChange={(v) => vaxla(r, v)}
          isDisabled={!skriv.far || sparar != null}
          disabledMessage={skriv.skal ?? undefined}
        />
      )
    },
    { key: "vikt", header: <Kolumnrubrik ikon={Weight}>{text({ sv: "Vikt", en: "Weight" })}</Kolumnrubrik>, width: pixel(72), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{r.pa ? tal(r.vikt) : "-"}</span> },
    { key: "skickade", header: <Kolumnrubrik ikon={Send}>{text({ sv: "Skickade", en: "Sent" })}</Kolumnrubrik>, width: pixel(104), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(armar.get(r.nyckel)?.skickade ?? 0)}</span> },
    {
      key: "svar",
      header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Svar", en: "Replies" })}</Kolumnrubrik>,
      width: pixel(124),
      renderCell: (r) => {
        const a = armar.get(r.nyckel);
        return (
          <span className="text-[0.875rem] tabular-nums text-ink2">
            {tal(a?.svar ?? 0)} <span className="text-ink-muted">({procent(a?.svarsfrekvens)})</span>
          </span>
        );
      }
    },
    { key: "moten", header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Möten", en: "Meetings" })}</Kolumnrubrik>, width: pixel(84), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(armar.get(r.nyckel)?.moten ?? 0)}</span> },
    { key: "lage", header: <Kolumnrubrik ikon={Trophy}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(160), renderCell: (r) => lageEtikett(armar.get(r.nyckel), r.pa) }
  ];

  const aktiva = rader.filter((r) => r.pa).length;
  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Erbjudanden", en: "Offers" })}</span> <span className="crm-raknefot-tal">{tal(rader.length)}</span>
      </span>
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Påslagna", en: "Switched on" })}</span> <span className="crm-raknefot-tal">{tal(aktiva)}</span>
      </span>
      {data ? (
        <span className="crm-raknefot-etikett">
          {text({ sv: `Ett erbjudande kallas ledande först när skillnaden håller statistiskt, tidigast efter ${tal(data.resultat.min_skickade)} skickade.`, en: `An offer is called leading only when the difference holds statistically, at the earliest after ${tal(data.resultat.min_skickade)} sent.` })}
        </span>
      ) : null}
    </div>
  );

  const valt = rader.find((r) => r.nyckel === oppen) ?? null;

  return (
    <>
      <Sida
        objekt="kampanjer"
        rubrik={text({ sv: "Kampanjer", en: "Campaigns" })}
        // Sidhuvudet räknar kampanjerna i båda vyerna; erbjudandena räknas i vyraden och räknefoten.
        antal={antal}
        atgarder={
          <>
            <Button label={text({ sv: "Demolänk", en: "Demo link" })} isIconOnly={smal} variant="secondary" icon={<Icon icon={Link2} size="sm" />} isDisabled={!data} onClick={() => setDemoOppen(true)} />
            <Button label={text({ sv: "Nytt erbjudande", en: "New offer" })} variant="primary" icon={<Icon icon={Plus} size="sm" />} isDisabled={!skriv.far || !data} tooltip={skriv.skal ?? undefined} onClick={nyttErbjudande} />
          </>
        }
        vyrad={vyval}
      >
        <div className="crm-bolag">
          <div role="status" className="sr-only">
            {statusbesked}
          </div>
          {besked ? (
            <div className="px-4 pt-3 sm:px-6">
              <Banner status={besked.fel ? "error" : "success"} container="card" title={besked.text} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />} />
            </div>
          ) : null}
          <p className="max-w-[90ch] px-4 pb-1 pt-3 text-[0.875rem] text-ink-muted sm:px-6">
            {text({
              sv: "Iris fördelar de påslagna erbjudandena mellan bolagen efter vikten och mäter vad som ger svar. Erbjudandet styr hela mejlet, och mejlet lovar bara det som står i villkoren. Ändringar gäller nya utkast.",
              en: "Iris spreads the offers that are switched on across companies by weight and measures what gets replies. The offer shapes the whole email, and the email only promises what the terms say. Changes apply to new drafts."
            })}
          </p>
          {fel && !data ? (
            <div className="p-4 sm:p-6">
              <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
            </div>
          ) : !data ? (
            <Tabellskelett rader={4} kolumner={smal ? 2 : 6} markering={false} label={text({ sv: "Hämtar erbjudandena", en: "Loading the offers" })} />
          ) : smal ? (
            <>
              <div className="px-2">
                <List hasDividers density="balanced" edge="padded">
                  {rader.map((r) => {
                    const a = armar.get(r.nyckel);
                    return (
                      <ListItem
                        key={r.nyckel}
                        label={<span className="font-semibold text-ink">{visatNamn(r)}</span>}
                        description={
                          r.pa
                            ? `${text({ sv: `Påslaget, vikt ${tal(r.vikt)}.`, en: `On, weight ${tal(r.vikt)}.` })} ${skickadeText(a?.skickade ?? 0, tal, text)}, ${svarText(a?.svar ?? 0, tal, text)}.`
                            : text({ sv: "Avslaget", en: "Off" })
                        }
                        startContent={<Objektikon ikon={Sparkles} ton={r.egen ? "bla" : "ockra"} storlek={32} />}
                        onClick={() => oppna(r.nyckel)}
                      />
                    );
                  })}
                </List>
              </div>
              {fot}
            </>
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<Erbjudanderad> data={rader} columns={kolumner} idKey="nyckel" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
              {fot}
            </div>
          )}

          {data ? <Strukturer data={data} /> : null}
          <DemoBesokare bas={bas} ovanforKlar={data != null || fel != null} />
        </div>
      </Sida>

      <ErbjudandePanel
        rad={valt}
        arm={valt ? armar.get(valt.nyckel) : undefined}
        produkter={data?.produkter ?? []}
        namn={valt ? visatNamn(valt) : ""}
        skriv={skriv}
        stang={stang}
        andra={() => valt && setFormular({ rad: valt, ny: false })}
        taBort={() => valt && setTaBort(valt)}
      />

      {formular && data ? (
        <ErbjudandeFormular
          rad={formular.rad}
          ny={formular.ny}
          slaPa={formular.slaPa ?? false}
          data={data}
          skriv={skriv}
          stang={() => setFormular(null)}
          spara={async (r) => {
            const nya = formular.ny ? [...rader, r] : rader.map((x) => (x.nyckel === r.nyckel ? r : x));
            const t = await spara(nya, demofaltAv(data), r.nyckel, text({ sv: `${visatNamn(r)} är sparat. Gäller nya utkast.`, en: `${visatNamn(r)} is saved. Applies to new drafts.` }));
            if (t == null) {
              setFormular(null);
              if (formular.ny) oppna(r.nyckel);
            }
            return t;
          }}
        />
      ) : null}

      {demoOppen && data ? (
        <DemoDialog
          data={data}
          skriv={skriv}
          stang={() => setDemoOppen(false)}
          spara={async (falt) => {
            const t = await spara(rader, falt, "demo", text({ sv: "Demolänken är sparad. Gäller nya utkast.", en: "The demo link is saved. Applies to new drafts." }));
            if (t == null) setDemoOppen(false);
            return t;
          }}
        />
      ) : null}

      <Bekraftelse
        oppen={taBort != null}
        titel={text({ sv: "Erbjudandet tas bort:", en: "The offer is removed:" })}
        poster={taBort ? [{ id: taBort.nyckel, namn: visatNamn(taBort) }] : []}
        forklaring={text({ sv: "Nya utkast använder det inte längre. Mejl som redan skickats med det räknas kvar i måtten.", en: "New drafts no longer use it. Emails already sent with it stay in the measures." })}
        handling={text({ sv: "Ta bort erbjudandet", en: "Remove the offer" })}
        farlig
        upptagen={sparar != null}
        bekrafta={() => {
          if (!taBort || !data) return;
          const namn = visatNamn(taBort);
          void spara(
            rader.filter((r) => r.nyckel !== taBort.nyckel),
            demofaltAv(data),
            taBort.nyckel,
            text({ sv: `${namn} är borttaget.`, en: `${namn} is removed.` })
          ).then((t) => {
            setTaBort(null);
            if (t == null) stang();
          });
        }}
        stang={() => setTaBort(null)}
      />
    </>
  );
}

// ---------------------------------------------------------------------------------------------
// Erbjudandets panel (?erbjudande=<nyckel>)
// ---------------------------------------------------------------------------------------------

const ETIKETT_BRED = { position: "start" as const, width: 176 };
const ETIKETT_SMAL = { position: "start" as const, width: 140 };

function ErbjudandePanel({
  rad,
  arm,
  produkter,
  namn,
  skriv,
  stang,
  andra,
  taBort
}: Readonly<{ rad: Erbjudanderad | null; arm: Arm | undefined; produkter: string[]; namn: string; skriv: Skrivratt; stang: () => void; andra: () => void; taBort: () => void }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const ikon = (i: typeof Hash) => <Icon icon={i} size="sm" color="inherit" />;
  const matt = (n: number | undefined, andel?: number | null, av?: Localized) => (
    <span className="tabular-nums">
      {tal(n ?? 0)}
      {andel !== undefined ? <span className="text-ink-muted">{` (${procent(andel)}${av ? ` ${text(av)}` : ""})`}</span> : null}
    </span>
  );
  const avSvar: Localized = { sv: "av svaren", en: "of replies" };
  const avSkickade: Localized = { sv: "av skickade", en: "of sent" };
  return (
    <Drawer isOpen={rad != null} onOpenChange={(o) => !o && stang()} label={namn || text({ sv: "Erbjudandet", en: "The offer" })} width={560} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon ikon={Sparkles} ton={rad?.egen ? "bla" : "ockra"} storlek={32} />}
            title={<span className="crm-postnamn">{namn}</span>}
            subtitle={rad ? <span className="text-[0.8125rem] text-ink-muted">{rad.pa ? text({ sv: `Påslaget, vikt ${tal(rad.vikt)}`, en: `On, weight ${tal(rad.vikt)}` }) : text({ sv: "Avslaget", en: "Off" })}</span> : undefined}
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            {rad ? (
              <div data-autofocus tabIndex={-1} className="crm-autofokus flex flex-col gap-6 px-5 pb-6 pt-2">
                <MetadataList title={text({ sv: "Erbjudande", en: "Offer" })} label={ETIKETT}>
                  <MetadataListItem label={text({ sv: "Vad det är", en: "What it is" })} icon={ikon(Sparkles)}>
                    {KATALOG[rad.nyckel] ? text(KATALOG[rad.nyckel].om) : text({ sv: "Ett eget erbjudande", en: "An offer of your own" })}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Mejlets form", en: "Email form" })} icon={ikon(Shapes)}>
                    {text(FORMER[rad.form].namn)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Vikt", en: "Weight" })} icon={ikon(Weight)}>
                    {rad.pa ? <span className="tabular-nums">{tal(rad.vikt)}</span> : text({ sv: "Avslaget", en: "Off" })}
                  </MetadataListItem>
                </MetadataList>

                <section aria-labelledby="crm-erbjudandets-villkor" className="flex flex-col gap-2">
                  <h3 id="crm-erbjudandets-villkor" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
                    {text({ sv: "Villkor, som mejlet får lova dem", en: "Terms, as the email may promise them" })}
                  </h3>
                  {(produkter.length ? produkter : [ALLA]).map((p) => (
                    <div key={p || "alla"} className="crm-kallkort rounded-[16px] px-4 py-3">
                      {p ? <p className="pb-1 text-[0.8125rem] font-semibold text-ink2">{p}</p> : null}
                      <p className="whitespace-pre-wrap break-words text-[0.875rem] leading-relaxed text-ink">
                        {rad.villkor[p]?.trim() || <span className="text-ink-muted">{p ? text({ sv: "Används inte för produkten.", en: "Not used for the product." }) : text({ sv: "Inga villkor än.", en: "No terms yet." })}</span>}
                      </p>
                    </div>
                  ))}
                </section>

                <MetadataList title={text({ sv: "Mått", en: "Measures" })} label={ETIKETT}>
                  <MetadataListItem label={text({ sv: "Utkast", en: "Drafts" })} icon={ikon(FilePen)}>
                    {matt(arm?.utkast)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Skickade", en: "Sent" })} icon={ikon(Send)}>
                    {matt(arm?.skickade)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Svar", en: "Replies" })} icon={ikon(MessageSquareReply)}>
                    {matt(arm?.svar, arm?.svarsfrekvens ?? null)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Ja", en: "Yes" })} icon={ikon(MessageSquareReply)}>
                    {matt(arm?.ja, arm?.ja_andel ?? null, avSvar)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Nej", en: "No" })} icon={ikon(MessageSquareX)}>
                    {matt(arm?.nej, arm?.nej_andel ?? null, avSvar)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Kanske/Återkom", en: "Maybe/Later" })} icon={ikon(Clock)}>
                    {matt(arm?.kanske, arm?.kanske_andel ?? null, avSvar)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Klickade demolänken", en: "Clicked the demo link" })} icon={ikon(MousePointerClick)}>
                    {matt(arm?.klick, arm?.klick_andel ?? null, avSkickade)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Besökte demon", en: "Visited the demo" })} icon={ikon(Globe)}>
                    {matt(arm?.besok, arm?.besok_andel ?? null, avSkickade)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Positiva", en: "Positive" })} icon={ikon(Trophy)}>
                    {matt(arm?.positiva, arm?.positiv_andel ?? null)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Möten", en: "Meetings" })} icon={ikon(CalendarClock)}>
                    {matt(arm?.moten)}
                  </MetadataListItem>
                  <MetadataListItem label={text({ sv: "Läge", en: "Status" })} icon={ikon(Tag)}>
                    {arm && arm.utkast > 0 ? text(LAGE[arm.lage]) : text({ sv: "Inga utkast med erbjudandet än.", en: "No drafts with this offer yet." })}
                  </MetadataListItem>
                </MetadataList>
              </div>
            ) : null}
          </LayoutContent>
        }
        footer={
          rad ? (
            <LayoutFooter hasDivider>
              <HStack gap={2} vAlign="center" justify="between" wrap="wrap">
                {rad.egen ? (
                  <Button label={text({ sv: "Ta bort", en: "Remove" })} variant="secondary" className="crm-farlig" icon={<Icon icon={Trash2} size="sm" />} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} onClick={taBort} />
                ) : (
                  <span />
                )}
                <Button label={text({ sv: "Ändra", en: "Edit" })} variant="primary" icon={<Icon icon={FilePen} size="sm" />} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} onClick={andra} />
              </HStack>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}

// ---------------------------------------------------------------------------------------------
// Erbjudandets formulär (nytt och ändra)
// ---------------------------------------------------------------------------------------------

function ErbjudandeFormular({
  rad: start,
  ny,
  slaPa,
  data,
  skriv,
  stang,
  spara
}: Readonly<{ rad: Erbjudanderad; ny: boolean; slaPa: boolean; data: Erbjudandesvar; skriv: Skrivratt; stang: () => void; spara: (r: Erbjudanderad) => Promise<string | null> }>) {
  const { text } = useLocale();
  const [rad, setRad] = useState<Erbjudanderad>(start);
  const [faltfel, setFaltfel] = useState<{ namn?: string; villkor?: string }>(() =>
    slaPa ? { villkor: text({ sv: "Fyll i villkoren för minst en produkt först.", en: "Fill in the terms for at least one product first." }) } : {}
  );
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  const produkter = faltnycklar(data);
  const info = KATALOG[rad.nyckel];
  const stangOmFri = () => {
    if (!sparar) stang();
  };

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !skriv.far) return;
    const f: { namn?: string; villkor?: string } = {};
    if (rad.egen && !rad.namn.trim()) f.namn = text({ sv: "Ge erbjudandet ett namn.", en: "Give the offer a name." });
    if (rad.pa && !Object.values(rad.villkor).some((v) => v.trim())) f.villkor = text({ sv: "Fyll i villkoren för minst en produkt först.", en: "Fill in the terms for at least one product first." });
    setFaltfel(f);
    if (Object.keys(f).length) return;
    setSparar(true);
    setFel(null);
    const t = await spara({ ...rad, namn: rad.namn.trim() });
    setSparar(false);
    if (t) setFel(t);
  }

  const titel = ny ? text({ sv: "Nytt erbjudande", en: "New offer" }) : info ? text(info.namn) : rad.namn || text({ sv: "Erbjudandet", en: "The offer" });
  return (
    <Dialog isOpen onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={640}>
      <Layout
        header={<DialogHeader title={titel} subtitle={info ? text(info.om) : undefined} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-erbjudande" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              {rad.egen ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  <TextInput
                    label={text({ sv: "Erbjudandets namn", en: "Name of the offer" })}
                    value={rad.namn}
                    onChange={(v) => {
                      setRad((r) => ({ ...r, namn: v.slice(0, NAMN_MAX) }));
                      setFaltfel((x) => ({ ...x, namn: undefined }));
                    }}
                    isDisabled={sparar || !skriv.far}
                    status={faltfel.namn ? { type: "error", message: faltfel.namn } : undefined}
                    width="100%"
                  />
                  <Selector
                    label={text({ sv: "Mejlets form", en: "Email form" })}
                    value={rad.form}
                    onChange={(v) => v && setRad((r) => ({ ...r, form: v as Form }))}
                    options={(Object.keys(FORMER) as Form[]).map((f) => ({ value: f, label: text(FORMER[f].namn), description: text(FORMER[f].om) }))}
                    isDisabled={sparar || !skriv.far}
                    width="100%"
                  />
                </div>
              ) : null}
              <div className="grid items-start gap-4 sm:grid-cols-[minmax(0,1fr)_140px]">
                <Switch
                  label={text({ sv: "Används i mejlen", en: "Used in the emails" })}
                  value={rad.pa}
                  onChange={(v) => setRad((r) => ({ ...r, pa: v }))}
                  isDisabled={sparar || !skriv.far}
                />
                <NumberInput
                  label={text({ sv: "Vikt, 0 till 10", en: "Weight, 0 to 10" })}
                  value={rad.vikt}
                  onChange={(v) => setRad((r) => ({ ...r, vikt: typeof v === "number" ? v : 0 }))}
                  min={0}
                  max={10}
                  isIntegerOnly
                  isDisabled={sparar || !skriv.far || !rad.pa}
                  width="100%"
                />
              </div>
              {data.produkter.length ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "Ett villkor per produkt. Tomt fält betyder att erbjudandet inte används för den produkten.", en: "One set of terms per product. An empty field means the offer is not used for that product." })}
                </Text>
              ) : null}
              {produkter.map((p, i) => (
                <TextArea
                  key={p || "alla"}
                  label={p ? text({ sv: `Villkor för ${p}`, en: `Terms for ${p}` }) : text({ sv: "Villkor, som mejlet får lova dem", en: "Terms, as the email may promise them" })}
                  description={text({ sv: `${(rad.villkor[p] ?? "").length} av ${VILLKOR_MAX} tecken.`, en: `${(rad.villkor[p] ?? "").length} of ${VILLKOR_MAX} characters.` })}
                  placeholder={info ? text(info.exempel) : text({ sv: "Vad de får, vad det kostar och vad de gör för att få det.", en: "What they get, what it costs and what they do to get it." })}
                  value={rad.villkor[p] ?? ""}
                  onChange={(v) => {
                    setRad((r) => ({ ...r, villkor: { ...r.villkor, [p]: v.slice(0, VILLKOR_MAX) } }));
                    setFaltfel((x) => ({ ...x, villkor: undefined }));
                  }}
                  rows={rad.egen ? 4 : 3}
                  maxLength={VILLKOR_MAX}
                  isDisabled={sparar || !skriv.far}
                  status={i === 0 && faltfel.villkor ? { type: "error", message: faltfel.villkor } : undefined}
                  width="100%"
                />
              ))}
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-erbjudande" variant="primary" label={ny ? text({ sv: "Lägg till erbjudandet", en: "Add the offer" }) : text({ sv: "Spara", en: "Save" })} isLoading={sparar} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------
// Demolänken
// ---------------------------------------------------------------------------------------------

function DemoDialog({ data, skriv, stang, spara }: Readonly<{ data: Erbjudandesvar; skriv: Skrivratt; stang: () => void; spara: (falt: Record<string, string>) => Promise<string | null> }>) {
  const { text } = useLocale();
  const [falt, setFalt] = useState<Record<string, string>>(() => demofaltAv(data));
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !skriv.far) return;
    setSparar(true);
    setFel(null);
    const t = await spara(falt);
    setSparar(false);
    if (t) setFel(t);
  }
  return (
    <Dialog isOpen onOpenChange={(o) => !o && !sparar && stang()} purpose="form" width={560}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Demolänk", en: "Demo link" })}
            subtitle={text({
              sv: "Läggs sist i varje första mejl, en rad under texten. Varje mottagare får en egen spårad länk, så att ni ser vilka som klickat och vilka som besökt demon. Tomt fält betyder ingen demolänk.",
              en: "Added last in every first email, one line below the text. Every recipient gets their own tracked link, so you can see who clicked and who visited the demo. An empty field means no demo link."
            })}
            onOpenChange={(o) => !o && !sparar && stang()}
          />
        }
        content={
          <LayoutContent>
            <form id="crm-demolank" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-4">
              {faltnycklar(data).map((p) => (
                <TextInput
                  key={p || "alla"}
                  type="url"
                  label={p ? text({ sv: `Demons adress för ${p}`, en: `Demo address for ${p}` }) : text({ sv: "Demons adress", en: "Demo address" })}
                  placeholder="https://exempelbolaget.test/demo"
                  value={falt[p] ?? ""}
                  onChange={(v) => setFalt((f) => ({ ...f, [p]: v.slice(0, URL_MAX) }))}
                  isDisabled={sparar || !skriv.far}
                  width="100%"
                />
              ))}
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-demolank" variant="primary" label={text({ sv: "Spara", en: "Save" })} isLoading={sparar} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------
// Utkastens struktur A/B och demobesöken, under erbjudandena i samma blad
// ---------------------------------------------------------------------------------------------

/** En rubrik för ett avsnitt i bladet, under tabellen ovanför. Geist, inte Fraunces: den står inte i sidhuvudet. */
function Avsnittsrubrik({ id, titel, om, hoger }: Readonly<{ id: string; titel: string; om: string; hoger?: React.ReactNode }>) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1 border-t border-ink/[0.08] px-4 pb-2 pt-6 sm:px-6">
      <div className="min-w-0">
        <h2 id={id} className="font-sans text-[1rem] font-semibold tracking-normal text-ink">
          {titel}
        </h2>
        <p className="mt-0.5 max-w-[90ch] text-[0.875rem] text-ink-muted">{om}</p>
      </div>
      {hoger}
    </div>
  );
}

function Strukturer({ data }: Readonly<{ data: Erbjudandesvar }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const strukturer = data.resultat.strukturer ?? [];
  const skickat = strukturer.some((s) => s.skickade > 0);
  const andel = (n: number | undefined, a: number | null | undefined) => (
    <span className="text-[0.875rem] tabular-nums text-ink2">
      {tal(n ?? 0)} <span className="text-ink-muted">({procent(a)})</span>
    </span>
  );
  // Tio kolumner i 1165 px: namnet tar det som blir över (minst 140), talen har fasta bredder som rymmer
  // "123 (45 %)" och rubriken på båda språken, och läget står som text i stället för en bricka.
  const kolumner: TableColumn<Arm>[] = [
    { key: "nyckel", header: <Kolumnrubrik ikon={Shapes}>{text({ sv: "Struktur", en: "Structure" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 140 }), renderCell: (s) => <span className="text-[0.875rem] font-semibold text-ink">{STRUKTURNAMN[s.nyckel] ? text(STRUKTURNAMN[s.nyckel]) : s.namn}</span> },
    { key: "skickade", header: <Kolumnrubrik ikon={Send}>{text({ sv: "Skickade", en: "Sent" })}</Kolumnrubrik>, width: pixel(112), renderCell: (s) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(s.skickade)}</span> },
    { key: "svar", header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Svar", en: "Replies" })}</Kolumnrubrik>, width: pixel(108), renderCell: (s) => andel(s.svar, s.svarsfrekvens) },
    { key: "ja", header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Ja", en: "Yes" })}</Kolumnrubrik>, width: pixel(92), renderCell: (s) => andel(s.ja, s.ja_andel) },
    { key: "nej", header: <Kolumnrubrik ikon={MessageSquareX}>{text({ sv: "Nej", en: "No" })}</Kolumnrubrik>, width: pixel(92), renderCell: (s) => andel(s.nej, s.nej_andel) },
    { key: "kanske", header: <Kolumnrubrik ikon={Clock}>{text({ sv: "Kanske/Återkom", en: "Maybe/Later" })}</Kolumnrubrik>, width: pixel(148), renderCell: (s) => andel(s.kanske, s.kanske_andel) },
    { key: "klick", header: <Kolumnrubrik ikon={MousePointerClick}>{text({ sv: "Klick", en: "Clicks" })}</Kolumnrubrik>, width: pixel(100), renderCell: (s) => andel(s.klick, s.klick_andel) },
    { key: "besok", header: <Kolumnrubrik ikon={Globe}>{text({ sv: "Besök", en: "Visits" })}</Kolumnrubrik>, width: pixel(100), renderCell: (s) => andel(s.besok, s.besok_andel) },
    { key: "moten", header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Möten", en: "Meetings" })}</Kolumnrubrik>, width: pixel(88), renderCell: (s) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(s.moten)}</span> },
    {
      key: "lage",
      header: <Kolumnrubrik ikon={Trophy}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>,
      width: pixel(164),
      renderCell: (s) => (s.lage === "leder" ? <span className="text-[0.875rem] font-semibold text-ink">{text(LAGE.leder)}</span> : <span className="text-[0.875rem] text-ink-muted">{text(LAGE.for_tidigt)}</span>)
    }
  ];
  return (
    <section aria-labelledby="crm-struktur-rubrik">
      <Avsnittsrubrik
        id="crm-struktur-rubrik"
        titel={text({ sv: "Utkastens struktur A/B", en: "Draft structure A/B" })}
        om={text({ sv: "Samma mått för de två strukturerna i första mejlet. Ledare utses först när skillnaden håller statistiskt.", en: "The same measures for the two structures of the first email. A leader is named only when the difference holds statistically." })}
      />
      {!skickat ? (
        <p className="px-4 pb-4 text-[0.875rem] text-ink-muted sm:px-6">{text({ sv: "Inga skickade mejl med känd struktur än.", en: "No sent emails with a known structure yet." })}</p>
      ) : smal ? (
        <div className="px-2">
          <List hasDividers density="balanced" edge="padded">
            {strukturer.map((s) => (
              <ListItem
                key={s.nyckel}
                label={<span className="font-semibold text-ink">{STRUKTURNAMN[s.nyckel] ? text(STRUKTURNAMN[s.nyckel]) : s.namn}</span>}
                description={`${skickadeText(s.skickade, tal, text)}, ${svarText(s.svar, tal, text)} (${procent(s.svarsfrekvens)}), ${motenText(s.moten, tal, text)}`}
                endContent={s.lage === "leder" ? <Badge variant="green" label={text(LAGE.leder)} /> : null}
              />
            ))}
          </List>
        </div>
      ) : (
        <div className="crm-tabell crm-tabell-utan-val">
          <Table<Arm> data={strukturer} columns={kolumner} idKey="nyckel" density="balanced" dividers="rows" textOverflow="truncate" />
          {typeof data.resultat.struktur_p_varde === "number" ? (
            <div className="crm-raknefot">
              <span>
                <span className="crm-raknefot-etikett">{text({ sv: "p-värde", en: "p-value" })}</span> <span className="crm-raknefot-tal">{tal(data.resultat.struktur_p_varde)}</span>
              </span>
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
}

/** Vilka som klickat demolänken och vilka som besökt demon (LU-174), hela listan. Översikten visar de senaste. */
function DemoBesokare({ bas, ovanforKlar }: Readonly<{ bas: string; ovanforKlar: boolean }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [svar, setSvar] = useState<Besokssvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [alla, setAlla] = useState(false);
  const hamta = useCallback(() => {
    setFel(null);
    hamtaDemobesok().then(setSvar, setFel);
  }, []);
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
        {text({ sv: "Besökt ", en: "Visited " })}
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
          <Postchip namn={b.foretag} href={b.prospect_id ? `${bas}/iris/leads?lead=${encodeURIComponent(b.prospect_id)}` : undefined} />
          {b.kontakt ? <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{b.kontakt}</span> : null}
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
          sv: "Besökt betyder att någon skrollat eller klickat i demon. Bara klick kan vara mottagarens e-postskydd, som öppnar länkar innan mejlet visas.",
          en: "Visited means someone scrolled or clicked in the demo. A click alone may be the recipient's email security, which opens links before the email is shown."
        })}
      />
      {fel && !svar ? (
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
                  <ListItem key={`${b.prospect_id ?? b.foretag}-${i}`} label={<span className="font-semibold text-ink">{b.foretag}</span>} description={<span className="flex flex-col gap-0.5">{b.kontakt ? <span>{b.kontakt}</span> : null}{lage(b)}</span>} />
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
