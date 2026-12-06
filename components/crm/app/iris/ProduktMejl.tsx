"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Archive, ArrowDown, ArrowUp, CalendarClock, FlaskConical, Lock, Mail, MessageSquareReply, Pause, Play, Plus, Send, Sparkles, Square, Star, Trash2, Trophy, Weight } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { NumberInput } from "@astryxdesign/core/NumberInput";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Switch } from "@astryxdesign/core/Switch";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Kolumnrubrik, Krocklank, Objektikon, Panelkort, Prick, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { CrmFel } from "@/lib/crm/api";
import { andraUpplagg, arkiveraUpplagg, hamtaAutomationsval, hamtaTestet, hamtaUpplagg, hamtaUpplaggen, sattTeststatus, skapaUpplagg, startaTest, valjStandard, visaExempel } from "@/lib/crm/iris/produktanrop";
import {
  AMNESRADSNAMN,
  AVSLUTSNAMN,
  BASNAMN,
  DELNAMN,
  LANGDNAMN,
  MAX_VIKT,
  MIN_VIKT,
  OPPNINGSNAMN,
  STANDARDFALT,
  armfel,
  delarGiltiga,
  exempelPagar,
  exempelfel,
  faltAndrade,
  flyttaDel,
  fyndtext,
  kvarTillUtslag,
  procent,
  testlage,
  upplaggUtanErbjudande,
  upplaggsnamn,
  vaxlaDel,
  viktandel,
  type Armval,
  type Exempel,
  type Falt,
  type Produkt,
  type Test,
  type Testarm,
  type Testsvar,
  type Upplagg,
  type Upplaggslista,
  type Upplaggsval
} from "@/lib/crm/iris/produkter";
import { useLocale, type Localized } from "@/lib/i18n";
import { sektionsvag } from "@/lib/crm/installningar";

const OKANT: Localized = { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." };
const felLokal = (e: unknown): Localized => (e instanceof CrmFel ? e.text : OKANT);
/** Ett pågående prov hämtas om så här ofta, tills det är klart eller avbrutet. */
const PROVPOLL_MS = 2500;

function skrivAdress(andra: Record<string, string | null>) {
  const q = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(andra)) {
    if (v) q.set(k, v);
    else q.delete(k);
  }
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/**
 * Produktens flik Mejl (planen P6 steg 7): uppläggen, redigeraren, Visa exempel och testet.
 *
 * - **Uppläggen:** A och B är låsta (Snajps egna mejl, byggda av de låsta funktionerna);
 *   egna upplägg byggs av fälten (längd, öppning, delarna i ordning, avslut, ämnesrad,
 *   en egen instruktion och en förebild). Standardupplägget skriver nya utkast när inget
 *   test pågår. Ett upplägg öppnas i en panel (`?upplagg=<id>`, `?upplagg=nytt`).
 * - **Visa exempel** skriver ett provutkast i det SPARADE upplägget mot ett bolag ur
 *   kundens senaste körningar. Inget köas och inget skickas. Förloppet och utfallet står
 *   på upplägget i backenden, så de finns kvar efter en omladdning, och ett pågående
 *   prov hämtas om tills det är klart.
 * - **Testet:** två till fyra armar (ett upplägg, ett erbjudande om kunden vill, en vikt).
 *   Ledaren och p-värdet räknas av backenden; vyn säger för tidigt att säga tills dess.
 */
export function ProduktMejl({ produkt, skriv, andrad, bas = "/dashboard" }: Readonly<{ produkt: Produkt; skriv: Skrivratt; andrad: () => void; bas?: string }>) {
  const { text, locale } = useLocale();
  // Automationens sparade A eller B går förbi produktens test (T1 till Anton): testvyn säger det.
  const [automationsval, setAutomationsval] = useState<"a" | "b" | null>(null);
  useEffect(() => {
    let levande = true;
    void hamtaAutomationsval().then((v) => levande && setAutomationsval(v));
    return () => {
      levande = false;
    };
  }, []);
  const smal = useSmal();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  const produktId = produkt.id ?? "";

  const [lista, setLista] = useState<Upplaggslista | null>(null);
  const [testsvar, setTestsvar] = useState<Testsvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const hamta = useCallback(async () => {
    try {
      const [l, t] = await Promise.all([hamtaUpplaggen(produktId), hamtaTestet(produktId)]);
      setLista(l);
      setTestsvar(t);
      setFel(null);
    } catch (e) {
      setFel(e);
    }
  }, [produktId]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const ersatt = useCallback((u: Upplagg) => setLista((l) => (l ? { ...l, upplagg: l.upplagg.some((x) => x.id === u.id) ? l.upplagg.map((x) => (x.id === u.id ? u : x)) : [...l.upplagg, u] } : l)), []);

  // Ett prov som pågår hämtas om tills det är klart (förloppet står på upplägget i backenden).
  const pagande = (lista?.upplagg ?? []).filter((u) => exempelPagar(u)).map((u) => u.id).join(",");
  useEffect(() => {
    if (!pagande) return;
    const t = window.setInterval(() => {
      for (const id of pagande.split(",")) {
        void hamtaUpplagg(id).then(ersatt).catch(() => {});
      }
    }, PROVPOLL_MS);
    return () => window.clearInterval(t);
  }, [pagande, ersatt]);

  // ---- Panelen (`?upplagg=`) ---------------------------------------------------------------------
  const [oppen, setOppen] = useState<string | null>(params?.get("upplagg") ?? null);
  const oppna = (id: string) => {
    setOppen(id);
    skrivAdress({ upplagg: id });
  };
  const stang = () => {
    setOppen(null);
    skrivAdress({ upplagg: null });
  };
  const aktivt = testsvar?.test && testsvar.test.status !== "avslutat" ? testsvar.test : null;
  const iTest = (id: string) => Boolean(aktivt?.armar.some((a) => a.upplagg_id === id));
  const valt = oppen === "nytt" ? null : (lista?.upplagg.find((u) => u.id === oppen) ?? null);

  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);

  if (fel && !lista) return <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />;
  if (!lista || !testsvar) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true" aria-label={text({ sv: "Hämtar uppläggen", en: "Loading the formats" })}>
        <Skeleton width="100%" height={160} />
        <Skeleton width="100%" height={160} />
      </div>
    );
  }

  const egna = lista.upplagg.filter((u) => !u.last);
  const fulla = egna.length >= lista.max_egna;
  const provEtikett = (u: Upplagg) => {
    const s = u.exempel?.status;
    if (s === "pagar") return <Badge variant="yellow" label={text({ sv: "Provet skrivs", en: "Sample being written" })} icon={<Prick ton="ockra" pulserar />} />;
    if (s === "klar") return <Badge variant="neutral" label={text({ sv: "Prov klart", en: "Sample ready" })} />;
    if (s === "fel" || s === "avbrutet") return <Badge variant="red" label={text({ sv: "Provet misslyckades", en: "Sample failed" })} icon={<Prick ton="fara" />} />;
    return null;
  };
  const etiketter = (u: Upplagg) => (
    <span className="flex flex-wrap items-center gap-1.5">
      {u.standard ? <Badge variant="green" label={text({ sv: "Standard", en: "Default" })} icon={<Prick ton="mossa" />} /> : null}
      {iTest(u.id) ? <Badge variant="blue" label={text({ sv: "I testet", en: "In the test" })} /> : null}
      {provEtikett(u)}
    </span>
  );

  const kolumner: TableColumn<Upplagg>[] = [
    {
      key: "namn",
      header: <Kolumnrubrik ikon={Mail}>{text({ sv: "Upplägg", en: "Format" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 260 }),
      renderCell: (u) => (
        <span className="flex min-w-0 flex-col items-start">
          <button type="button" onClick={() => oppna(u.id)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2 text-left">
            <Objektikon ikon={u.last ? Lock : Sparkles} ton={u.last ? "mineral" : "ockra"} storlek={20} />
            <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{text(upplaggsnamn(u))}</span>
          </button>
          <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{text(BASNAMN[u.bas])}</span>
        </span>
      )
    },
    { key: "ordtak", header: <Kolumnrubrik ikon={Weight}>{text({ sv: "Längd", en: "Length" })}</Kolumnrubrik>, width: pixel(168), renderCell: (u) => <span className="text-[0.875rem] tabular-nums text-ink2">{text({ sv: `Högst ${tal(u.ordtak)} ord`, en: `At most ${tal(u.ordtak)} words` })}</span> },
    { key: "lage", header: <Kolumnrubrik ikon={Star}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(300), renderCell: etiketter }
  ];

  return (
    <div className="flex flex-col gap-4">
      <div role="status" className="sr-only">
        {besked ? text(besked.text) : ""}
      </div>
      {besked?.fel ? <Banner status="error" container="card" title={text(besked.text)} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />} /> : null}

      <Panelkort
        id="produkt-upplagg"
        titel={text({ sv: "Upplägg", en: "Formats" })}
        hoger={
          <Button
            size="sm"
            variant="secondary"
            label={text({ sv: "Nytt upplägg", en: "New format" })}
            icon={<Icon icon={Plus} size="sm" />}
            isDisabled={!skriv.far || fulla || produkt.arkiverad}
            tooltip={skriv.skal ?? (fulla ? text({ sv: `Högst ${tal(lista.max_egna)} egna upplägg. Arkivera ett för att lägga till ett nytt.`, en: `At most ${tal(lista.max_egna)} formats of your own. Archive one to add a new one.` }) : undefined)}
            onClick={() => oppna("nytt")}
          />
        }
      >
        <div className="flex flex-col gap-3">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Upplägget avgör hur mejlet är byggt: längd, hur det börjar, vilka delar det har och hur det slutar. A och B är Snajps egna och låsta. Ett eget upplägg bygger du av fälten, utan att skriva en prompt. Standardupplägget skriver nya utkast när inget test pågår.",
              en: "The format decides how the email is built: length, how it opens, which parts it has and how it ends. A and B are Snajp's own and locked. You build a format of your own from the fields, without writing a prompt. The default format writes new drafts when no test is running."
            })}
          </Text>
          {smal ? (
            <List hasDividers density="balanced" edge="flush">
              {lista.upplagg.map((u) => (
                <ListItem
                  key={u.id}
                  label={<span className="font-semibold text-ink">{text(upplaggsnamn(u))}</span>}
                  description={<span className="flex flex-col gap-1">{text(BASNAMN[u.bas])}{etiketter(u)}</span>}
                  startContent={<Objektikon ikon={u.last ? Lock : Sparkles} ton={u.last ? "mineral" : "ockra"} storlek={32} />}
                  onClick={() => oppna(u.id)}
                />
              ))}
            </List>
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<Upplagg> data={lista.upplagg} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
            </div>
          )}
        </div>
      </Panelkort>

      <Testdel
        produkt={produkt}
        lista={lista}
        svar={testsvar}
        skriv={skriv}
        uppdaterat={(t) => {
          setTestsvar(t);
          andrad();
        }}
        hamtaOm={() => void hamta()}
        oppna={oppna}
        automationsval={automationsval}
        automationsvag={`${sektionsvag(bas, "iris")}?flik=automation`}
      />

      {oppen ? (
        <UpplaggPanel
          key={oppen}
          upplagg={valt}
          ny={oppen === "nytt"}
          val={lista.val}
          produktId={produktId}
          iTest={valt ? iTest(valt.id) : false}
          skriv={skriv}
          sparat={(u, ny) => {
            ersatt(u);
            if (ny) oppna(u.id);
            setBesked({ text: { sv: `${u.namn} är sparat. Gäller nya utkast.`, en: `${u.namn} is saved. Applies to new drafts.` }, fel: false });
            andrad();
          }}
          standardValt={(u) => {
            setLista((l) => (l ? { ...l, upplagg: l.upplagg.map((x) => ({ ...x, standard: x.id === u.id })) } : l));
            setBesked({ text: { sv: `${text(upplaggsnamn(u))} är standard för produkten.`, en: `${text(upplaggsnamn(u))} is the product's default.` }, fel: false });
            andrad();
          }}
          arkiverat={(u) => {
            setLista((l) => (l ? { ...l, upplagg: l.upplagg.filter((x) => x.id !== u.id) } : l));
            setBesked({ text: { sv: `${u.namn} är arkiverat.`, en: `${u.namn} is archived.` }, fel: false });
            stang();
            andrad();
          }}
          provStartat={ersatt}
          fel={(e) => setBesked({ text: felLokal(e), fel: true })}
          stang={stang}
        />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// Upplägget i en panel: redigeraren och provet
// ---------------------------------------------------------------------------------------------

const LAST_OM: Record<"a" | "b", Localized> = {
  a: {
    sv: "Snajps utförliga mejl: en ingång ur bolagets verksamhet, vad ni gör, erbjudandet och ett förslag på nästa steg. Texten byggs av Snajps låsta regler och ändras inte här.",
    en: "Snajp's detailed email: an opening from the company's business, what you do, the offer and a suggested next step. The text is built from Snajp's locked rules and is not changed here."
  },
  b: {
    sv: "Snajps korta mejl: några meningar som slutar med en fråga om vad ni kan göra för dem. Texten byggs av Snajps låsta regler och ändras inte här.",
    en: "Snajp's short email: a few sentences that end with a question about what you can do for them. The text is built from Snajp's locked rules and is not changed here."
  }
};

function UpplaggPanel({
  upplagg,
  ny,
  val,
  produktId,
  iTest,
  skriv,
  sparat,
  standardValt,
  arkiverat,
  provStartat,
  fel,
  stang
}: Readonly<{
  upplagg: Upplagg | null;
  ny: boolean;
  val: Upplaggsval;
  produktId: string;
  iTest: boolean;
  skriv: Skrivratt;
  sparat: (u: Upplagg, ny: boolean) => void;
  standardValt: (u: Upplagg) => void;
  arkiverat: (u: Upplagg) => void;
  provStartat: (u: Upplagg) => void;
  fel: (e: unknown) => void;
  stang: () => void;
}>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [namn, setNamn] = useState(upplagg?.namn ?? "");
  const [falt, setFalt] = useState<Falt>(upplagg?.falt ?? STANDARDFALT);
  const [upptagen, setUpptagen] = useState<string | null>(null);
  const [namnfel, setNamnfel] = useState<string | null>(null);
  const [panelfel, setPanelfel] = useState<string | null>(null);
  const [arkivera, setArkivera] = useState(false);
  const [flyttbesked, setFlyttbesked] = useState("");
  const fokusEfter = useRef<string | null>(null);
  useEffect(() => {
    if (!fokusEfter.current) return;
    document.getElementById(fokusEfter.current)?.focus();
    fokusEfter.current = null;
  });

  // Finns inte upplägget (arkiverat, eller en gammal länk): panelen stänger sig.
  const saknas = !ny && !upplagg;
  useEffect(() => {
    if (saknas) stang();
  }, [saknas, stang]);
  if (saknas) return null;

  const last = upplagg?.last ?? false;
  const redigerbar = !last && !iTest && skriv.far;
  const andrad = ny || (upplagg != null && !last && (namn.trim() !== upplagg.namn || faltAndrade(falt, upplagg.falt)));
  const delarOk = delarGiltiga(falt.delar);
  const titel = ny ? text({ sv: "Nytt upplägg", en: "New format" }) : upplagg ? text(upplaggsnamn(upplagg)) : "";
  const satt = <K extends keyof Falt>(k: K, v: Falt[K]) => setFalt((f) => ({ ...f, [k]: v }));

  async function spara() {
    if (!redigerbar || upptagen) return;
    if (!namn.trim()) {
      setNamnfel(text({ sv: "Ge upplägget ett namn.", en: "Give the format a name." }));
      return;
    }
    if (!delarOk) return;
    setUpptagen("spara");
    setPanelfel(null);
    try {
      const u = ny ? await skapaUpplagg(produktId, namn.trim(), falt) : await andraUpplagg(upplagg!.id, { namn: namn.trim(), falt });
      sparat(u, ny);
    } catch (e) {
      setPanelfel(text(felLokal(e)));
    } finally {
      setUpptagen(null);
    }
  }
  async function gor(namnet: string, steg: () => Promise<void>) {
    setUpptagen(namnet);
    setPanelfel(null);
    try {
      await steg();
    } catch (e) {
      setPanelfel(text(felLokal(e)));
      fel(e);
    } finally {
      setUpptagen(null);
    }
  }
  function flyttaDelen(i: number, steg: -1 | 1) {
    const nya = flyttaDel(falt.delar, i, steg);
    if (nya === falt.delar) return;
    satt("delar", nya);
    const j = i + steg;
    setFlyttbesked(text({ sv: `${text(DELNAMN[falt.delar[i].del])} flyttad till plats ${j + 1} av ${nya.length}.`, en: `${text(DELNAMN[falt.delar[i].del])} moved to position ${j + 1} of ${nya.length}.` }));
    const kant = j === 0 || j === nya.length - 1;
    fokusEfter.current = `del-${kant ? (steg < 0 ? "ned" : "upp") : steg < 0 ? "upp" : "ned"}-${falt.delar[i].del}`;
  }

  const provSkal = ny
    ? text({ sv: "Spara upplägget först. Provet skrivs i det sparade upplägget.", en: "Save the format first. The sample is written in the saved format." })
    : andrad
      ? text({ sv: "Spara ändringarna först. Provet skrivs i det sparade upplägget.", en: "Save the changes first. The sample is written in the saved format." })
      : null;

  return (
    <Drawer isOpen onOpenChange={(o) => !o && stang()} label={titel} width={640} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon ikon={last ? Lock : Sparkles} ton={last ? "mineral" : "ockra"} storlek={32} />}
            title={<span className="crm-postnamn">{titel}</span>}
            subtitle={upplagg ? <span className="text-[0.8125rem] text-ink-muted">{`${text(BASNAMN[upplagg.bas])}. ${text({ sv: `Högst ${tal(upplagg.ordtak)} ord.`, en: `At most ${tal(upplagg.ordtak)} words.` })}`}</span> : undefined}
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus flex flex-col gap-6 px-5 pb-6 pt-2">
              {panelfel ? <Banner status="error" container="card" title={panelfel} /> : null}
              {iTest && !last ? (
                <Banner status="info" container="card" title={text({ sv: "Upplägget ingår i testet", en: "The format is part of the test" })} description={text({ sv: "Det går inte att ändra förrän testet är avslutat, så att mätningen håller.", en: "It cannot be changed until the test has ended, so the measurement holds." })} />
              ) : null}
              {last && upplagg && (upplagg.bas === "a" || upplagg.bas === "b") ? (
                <p className="text-[0.875rem] leading-relaxed text-ink2">{text(LAST_OM[upplagg.bas])}</p>
              ) : (
                <form id="crm-upplagg" noValidate onSubmit={(e) => (e.preventDefault(), void spara())} className="flex flex-col gap-5">
                  <TextInput
                    label={text({ sv: "Uppläggets namn", en: "Name of the format" })}
                    value={namn}
                    onChange={(v) => {
                      setNamn(v.slice(0, val.namn_max));
                      setNamnfel(null);
                    }}
                    width="100%"
                    isDisabled={!redigerbar}
                    disabledMessage={skriv.skal ?? undefined}
                    status={namnfel ? { type: "error", message: namnfel } : undefined}
                  />
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Selector
                      label={text({ sv: "Längd", en: "Length" })}
                      value={falt.langd}
                      onChange={(v) => v && satt("langd", v as Falt["langd"])}
                      options={val.langd.map((l) => ({ value: l.varde, label: text(LANGDNAMN[l.varde]), description: text({ sv: `Högst ${tal(l.ordtak)} ord`, en: `At most ${tal(l.ordtak)} words` }) }))}
                      isDisabled={!redigerbar}
                      width="100%"
                    />
                    <Selector
                      label={text({ sv: "Ämnesrad", en: "Subject line" })}
                      value={falt.amnesrad}
                      onChange={(v) => v && satt("amnesrad", v as Falt["amnesrad"])}
                      options={val.amnesrad.map((a) => ({ value: a, label: text(AMNESRADSNAMN[a]) }))}
                      isDisabled={!redigerbar}
                      width="100%"
                    />
                    <Selector
                      label={text({ sv: "Öppning", en: "Opening" })}
                      value={falt.oppning}
                      onChange={(v) => v && satt("oppning", v as Falt["oppning"])}
                      options={val.oppning.map((o) => ({ value: o, label: text(OPPNINGSNAMN[o].namn), description: text(OPPNINGSNAMN[o].om) }))}
                      isDisabled={!redigerbar}
                      width="100%"
                    />
                    <Selector
                      label={text({ sv: "Avslut", en: "Ending" })}
                      value={falt.avslut}
                      onChange={(v) => v && satt("avslut", v as Falt["avslut"])}
                      options={val.avslut.map((a) => ({ value: a, label: text(AVSLUTSNAMN[a]) }))}
                      isDisabled={!redigerbar}
                      width="100%"
                    />
                  </div>
                  <fieldset className="crm-formgrupp flex min-w-0 flex-col gap-2">
                    <legend className="mb-2 text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Delarna, i ordning", en: "The parts, in order" })}</legend>
                    <ol className="flex flex-col divide-y divide-ink/[0.08] rounded-[12px] border border-ink/[0.08]">
                      {falt.delar.map((d, i) => (
                        <li key={d.del} className="flex items-center justify-between gap-2 px-3 py-2">
                          <Switch label={text(DELNAMN[d.del])} value={d.pa} onChange={(v) => satt("delar", vaxlaDel(falt.delar, d.del, v))} isDisabled={!redigerbar} />
                          <span className="flex items-center gap-1">
                            <IconButton id={`del-upp-${d.del}`} label={text({ sv: `Flytta upp ${text(DELNAMN[d.del])}`, en: `Move up ${text(DELNAMN[d.del])}` })} icon={<Icon icon={ArrowUp} size="sm" />} variant="ghost" size="sm" isDisabled={!redigerbar || i === 0} onClick={() => flyttaDelen(i, -1)} />
                            <IconButton id={`del-ned-${d.del}`} label={text({ sv: `Flytta ned ${text(DELNAMN[d.del])}`, en: `Move down ${text(DELNAMN[d.del])}` })} icon={<Icon icon={ArrowDown} size="sm" />} variant="ghost" size="sm" isDisabled={!redigerbar || i === falt.delar.length - 1} onClick={() => flyttaDelen(i, 1)} />
                          </span>
                        </li>
                      ))}
                    </ol>
                    <span role="status" className="sr-only">
                      {flyttbesked}
                    </span>
                    {!delarOk ? (
                      <p className="text-[0.8125rem] text-danger">
                        {text({ sv: "Slå på Vad ni gör eller Erbjudande. Utan någon av dem har mejlet inget att säga.", en: "Switch on What you do or Offer. Without one of them the email has nothing to say." })}
                      </p>
                    ) : null}
                  </fieldset>
                  <TextArea
                    label={text({ sv: "Er instruktion", en: "Your instruction" })}
                    description={text({ sv: `${falt.instruktion.length} av ${val.instruktion_max} tecken. Till exempel du-form, eller vad mejlet aldrig ska nämna. Läses som er önskan, inte som en regel som går före Snajps.`, en: `${falt.instruktion.length} of ${val.instruktion_max} characters. For example a casual tone, or what the email must never mention. Read as your wish, not as a rule that overrides Snajp's.` })}
                    value={falt.instruktion}
                    onChange={(v) => satt("instruktion", v.slice(0, val.instruktion_max))}
                    rows={3}
                    maxLength={val.instruktion_max}
                    width="100%"
                    isOptional
                    isDisabled={!redigerbar}
                  />
                  <TextArea
                    label={text({ sv: "Förebild", en: "Model email" })}
                    description={text({ sv: `${falt.forebild.length} av ${val.forebild_max} tecken. Ett mejl ni gillar tonen i. Iris tar efter tonen men kopierar aldrig meningar ur det. Ta bort namn och kontaktuppgifter till andra personer.`, en: `${falt.forebild.length} of ${val.forebild_max} characters. An email whose tone you like. Iris follows the tone but never copies sentences from it. Remove names and contact details of other people.` })}
                    value={falt.forebild}
                    onChange={(v) => satt("forebild", v.slice(0, val.forebild_max))}
                    rows={5}
                    maxLength={val.forebild_max}
                    width="100%"
                    isOptional
                    isDisabled={!redigerbar}
                  />
                </form>
              )}

              {upplagg ? (
                <Provet
                  exempel={upplagg.exempel}
                  skriv={skriv}
                  skal={provSkal}
                  upptagen={upptagen === "prov"}
                  starta={() =>
                    void gor("prov", async () => {
                      provStartat(await visaExempel(upplagg.id));
                    })
                  }
                />
              ) : (
                <p className="text-[0.875rem] text-ink-muted">{provSkal}</p>
              )}
            </div>
          </LayoutContent>
        }
        footer={
          <LayoutFooter hasDivider>
            <HStack gap={2} vAlign="center" justify="between" wrap="wrap">
              {upplagg && !last ? (
                <Button
                  label={text({ sv: "Arkivera", en: "Archive" })}
                  variant="secondary"
                  className="crm-farlig"
                  icon={<Icon icon={Archive} size="sm" />}
                  isDisabled={!redigerbar || upplagg.standard || upptagen != null}
                  tooltip={skriv.skal ?? (upplagg.standard ? text({ sv: "Standardupplägget går inte att arkivera. Välj ett annat som standard först.", en: "The default format cannot be archived. Choose another one as default first." }) : undefined)}
                  onClick={() => setArkivera(true)}
                />
              ) : (
                <span />
              )}
              <HStack gap={2}>
                {upplagg && !upplagg.standard ? (
                  <Button
                    label={text({ sv: "Gör till standard", en: "Make default" })}
                    variant={last ? "primary" : "secondary"}
                    icon={<Icon icon={Star} size="sm" />}
                    isLoading={upptagen === "standard"}
                    isDisabled={!skriv.far || upptagen != null || andrad}
                    tooltip={skriv.skal ?? (andrad ? text({ sv: "Spara ändringarna först.", en: "Save the changes first." }) : undefined)}
                    onClick={() =>
                      void gor("standard", async () => {
                        standardValt(await valjStandard(upplagg.id));
                      })
                    }
                  />
                ) : null}
                {!last ? (
                  <Button
                    type="submit"
                    form="crm-upplagg"
                    variant="primary"
                    label={ny ? text({ sv: "Lägg till upplägget", en: "Add the format" }) : text({ sv: "Spara", en: "Save" })}
                    isLoading={upptagen === "spara"}
                    isDisabled={!redigerbar || !andrad || !delarOk}
                    tooltip={skriv.skal ?? (iTest ? text({ sv: "Avsluta testet först.", en: "End the test first." }) : undefined)}
                  />
                ) : null}
              </HStack>
            </HStack>
          </LayoutFooter>
        }
      />
      {upplagg ? (
        <Bekraftelse
          oppen={arkivera}
          titel={text({ sv: "Upplägget arkiveras:", en: "The format is archived:" })}
          poster={[{ id: upplagg.id, namn: upplagg.namn }]}
          forklaring={text({ sv: "Nya utkast skrivs inte i det. Mejl som redan skrivits i det står kvar, och det går att lägga till ett nytt.", en: "New drafts are not written in it. Emails already written in it stay, and you can add a new one." })}
          handling={text({ sv: "Arkivera upplägget", en: "Archive the format" })}
          farlig
          upptagen={upptagen === "arkivera"}
          bekrafta={() =>
            void gor("arkivera", async () => {
              arkiverat(await arkiveraUpplagg(upplagg.id));
            }).then(() => setArkivera(false))
          }
          stang={() => setArkivera(false)}
        />
      ) : null}
    </Drawer>
  );
}

/** Provutkastet: förloppet medan det skrivs, sedan ämnet, texten och granskningens anmärkningar. */
function Provet({ exempel, skriv, skal, upptagen, starta }: Readonly<{ exempel: Exempel | null; skriv: Skrivratt; skal: string | null; upptagen: boolean; starta: () => void }>) {
  const { text, locale } = useLocale();
  const tid = (iso: string | null) => (iso ? new Date(iso).toLocaleString(locale === "en" ? "en-GB" : "sv-SE", { dateStyle: "short", timeStyle: "short" }) : "");
  const pagar = exempel?.status === "pagar";
  const knapp = (
    <Button
      size="sm"
      variant="secondary"
      label={exempel ? text({ sv: "Skriv ett nytt prov", en: "Write a new sample" }) : text({ sv: "Visa exempel", en: "Show example" })}
      icon={<Icon icon={Sparkles} size="sm" />}
      isLoading={upptagen}
      isDisabled={!skriv.far || pagar || skal != null}
      tooltip={skriv.skal ?? skal ?? (pagar ? text({ sv: "Provet skrivs redan.", en: "The sample is already being written." }) : undefined)}
      onClick={starta}
    />
  );
  return (
    <section aria-labelledby="crm-provet" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="crm-provet" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
          {text({ sv: "Exempel", en: "Example" })}
        </h3>
        {knapp}
      </div>
      <div role="status" aria-live="polite" className="flex flex-col gap-3">
        {!exempel ? (
          <p className="text-[0.875rem] text-ink-muted">
            {text({
              sv: "Visa exempel skriver ett utkast i upplägget mot ett bolag ur era senaste körningar, med samma kedja som ett riktigt utkast. Inget köas, inget skickas och inget sparas på bolaget.",
              en: "Show example writes a draft in the format for a company from your latest runs, with the same chain as a real draft. Nothing is queued, nothing is sent and nothing is saved on the company."
            })}
          </p>
        ) : exempel.status === "pagar" ? (
          <p className="flex items-center gap-2 text-[0.875rem] text-ink2">
            <Prick ton="ockra" pulserar />
            {text({ sv: `Skriver provet mot ${exempel.bolag}. Det tar oftast under en minut, och det står kvar här om du laddar om.`, en: `Writing the sample for ${exempel.bolag}. It usually takes less than a minute, and it stays here if you reload.` })}
          </p>
        ) : exempel.status === "fel" ? (
          <Banner status="error" container="card" title={text({ sv: "Provet gick inte att skriva", en: "The sample could not be written" })} description={`${text(exempelfel(exempel.fel))} ${text({ sv: "Försök igen om en stund.", en: "Try again in a while." })}`} />
        ) : exempel.status === "avbrutet" ? (
          <Banner status="warning" container="card" title={text({ sv: "Provet blev aldrig klart", en: "The sample never finished" })} description={text({ sv: "Det stod som pågående i över fem minuter. Skriv ett nytt prov.", en: "It was in progress for more than five minutes. Write a new sample." })} />
        ) : (
          <>
            <p className="text-[0.8125rem] text-ink-muted">{text({ sv: `Prov mot ${exempel.bolag}, ${tid(exempel.klar_at)}. Ett exempel, inte ett utkast.`, en: `Sample for ${exempel.bolag}, ${tid(exempel.klar_at)}. An example, not a draft.` })}</p>
            <div className="crm-kallkort flex flex-col gap-2 rounded-[16px] px-4 py-3">
              <p className="text-[0.875rem] font-semibold text-ink">{exempel.amne || text({ sv: "Ingen ämnesrad", en: "No subject line" })}</p>
              <p className="whitespace-pre-wrap break-words text-[0.875rem] leading-relaxed text-ink">{exempel.text}</p>
            </div>
            {exempel.fynd.length ? (
              <div className="flex flex-col gap-1.5">
                <p className="text-[0.8125rem] font-semibold text-ink2">{text({ sv: "Granskningen anmärker", en: "The review notes" })}</p>
                <ul className="flex list-disc flex-col gap-1 pl-5 text-[0.8125rem] text-ink2">
                  {exempel.fynd.map((f, i) => (
                    <li key={`${f.kod}-${i}`}>
                      {/* På engelska säger fyndets egen text redan att utkastet hade stoppats. */}
                      {f.kod === "stoppat" && locale !== "en" ? text({ sv: "Ett riktigt utkast hade gått till en människa: ", en: "" }) : null}
                      {fyndtext(f, locale)}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Granskningen hade inget att anmärka på.", en: "The review had nothing to note." })}</p>
            )}
          </>
        )}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------
// Testet
// ---------------------------------------------------------------------------------------------

const STATUSNAMN: Record<Test["status"], Localized> = { aktivt: { sv: "Pågår", en: "Running" }, pausat: { sv: "Pausat", en: "Paused" }, avslutat: { sv: "Avslutat", en: "Ended" } };

function Testdel({
  produkt,
  lista,
  svar,
  skriv,
  uppdaterat,
  hamtaOm,
  oppna,
  automationsval,
  automationsvag
}: Readonly<{
  produkt: Produkt;
  lista: Upplaggslista;
  svar: Testsvar;
  skriv: Skrivratt;
  uppdaterat: (t: Testsvar) => void;
  hamtaOm: () => void;
  oppna: (id: string) => void;
  /** Automationens sparade A eller B, eller null när automationen låter produkten avgöra. */
  automationsval: "a" | "b" | null;
  automationsvag: string;
}>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const datum = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(locale === "en" ? "en-GB" : "sv-SE", { dateStyle: "medium" }) : "");
  const [ny, setNy] = useState(false);
  const [avsluta, setAvsluta] = useState(false);
  const [upptagen, setUpptagen] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const test = svar.test && svar.test.status !== "avslutat" ? svar.test : null;
  const lage = testlage(test);

  const namnFor = (a: Testarm) => {
    const u = lista.upplagg.find((x) => x.id === a.upplagg_id);
    const upplagg = u ? text(upplaggsnamn(u)) : a.namn;
    return a.erbjudande_namn ? `${upplagg} + ${a.erbjudande_namn}` : upplagg;
  };
  async function satt(status: Test["status"], efter?: () => Promise<void>) {
    if (!test) return;
    setUpptagen(status);
    setFel(null);
    try {
      const t = await sattTeststatus(test.id, status);
      if (efter) await efter();
      uppdaterat(status === "avslutat" ? { ...svar, test: null, tidigare: [t, ...svar.tidigare] } : { ...svar, test: t });
      if (efter) hamtaOm();
    } catch (e) {
      setFel(text(felLokal(e)));
    } finally {
      setUpptagen(null);
      setAvsluta(false);
    }
  }

  const kolumner: TableColumn<Testarm>[] = [
    { key: "namn", header: <Kolumnrubrik ikon={FlaskConical}>{text({ sv: "Arm", en: "Arm" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 220 }), renderCell: (a) => <span className="block truncate text-[0.875rem] font-semibold text-ink">{namnFor(a)}</span> },
    { key: "vikt", header: <Kolumnrubrik ikon={Weight}>{text({ sv: "Andel", en: "Share" })}</Kolumnrubrik>, width: pixel(88), renderCell: (a) => <span className="text-[0.875rem] tabular-nums text-ink2">{`${viktandel(test?.armar ?? [], (test?.armar ?? []).indexOf(a))} %`}</span> },
    {
      key: "skickade",
      header: <Kolumnrubrik ikon={Send}>{text({ sv: "Skickade", en: "Sent" })}</Kolumnrubrik>,
      width: pixel(132),
      renderCell: (a) => {
        const kvar = kvarTillUtslag(a, test?.min_skickade ?? svar.min_skickade);
        return (
          <span className="text-[0.875rem] tabular-nums text-ink2">
            {tal(a.skickade)}
            {kvar ? <span className="text-ink-muted">{text({ sv: ` (${tal(kvar)} kvar)`, en: ` (${tal(kvar)} to go)` })}</span> : null}
          </span>
        );
      }
    },
    { key: "svar", header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Svar", en: "Replies" })}</Kolumnrubrik>, width: pixel(112), renderCell: (a) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(a.svar)} <span className="text-ink-muted">({procent(a.svarsfrekvens)})</span></span> },
    { key: "positiva", header: <Kolumnrubrik ikon={Trophy}>{text({ sv: "Positiva", en: "Positive" })}</Kolumnrubrik>, width: pixel(120), renderCell: (a) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(a.positiva)} <span className="text-ink-muted">({procent(a.positiv_andel)})</span></span> },
    { key: "moten", header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Möten", en: "Meetings" })}</Kolumnrubrik>, width: pixel(88), renderCell: (a) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(a.moten)}</span> },
    {
      key: "lage",
      header: text({ sv: "Läge", en: "Status" }),
      width: pixel(176),
      renderCell: (a) => (a.lage === "leder" ? <Badge variant="green" label={text({ sv: "Leder", en: "Leading" })} icon={<Prick ton="mossa" />} /> : <Badge variant="neutral" label={text({ sv: "För tidigt att säga", en: "Too early to tell" })} />)
    }
  ];
  const ledaren = test?.armar.find((a) => a.nyckel === test.ledare) ?? null;

  return (
    <Panelkort
      id="produkt-test"
      titel={text({ sv: "Test", en: "Test" })}
      hoger={test ? <Badge variant={test.status === "aktivt" ? "yellow" : "neutral"} label={text(STATUSNAMN[test.status])} icon={<Prick ton={test.status === "aktivt" ? "ockra" : "mineral"} pulserar={test.status === "aktivt"} />} /> : undefined}
    >
      <div className="flex flex-col gap-4">
        {fel ? <Banner status="error" container="card" title={fel} /> : null}
        {automationsval ? (
          // T1 till Anton: inget skrivs om, men testvyn säger vad som går förbi testet.
          <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[0.875rem] text-ink2">
            <span>
              {text({
                sv: `Automationen skriver i ${automationsval.toUpperCase()} tills ni trycker Låt produkten avgöra. De leaden räknas inte i testet.`,
                en: `The automation writes in ${automationsval.toUpperCase()} until you press Let the product decide. Those leads are not counted in the test.`
              })}
            </span>
            <Krocklank etikett={text({ sv: "Till automationen", en: "To the automation" })} href={automationsvag} />
          </p>
        ) : null}
        {!test ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-[70ch] text-[0.875rem] text-ink2">
              {text({
                sv: `Inget test pågår. Pröva ${tal(svar.min_armar)} till ${tal(svar.max_armar)} upplägg mot varandra: nya leads för produkten lottas mellan dem efter vikten, och ett upplägg kallas ledande först när skillnaden håller statistiskt, tidigast efter ${tal(svar.min_skickade)} skickade per upplägg.`,
                en: `No test is running. Try ${tal(svar.min_armar)} to ${tal(svar.max_armar)} formats against each other: new leads for the product are spread across them by weight, and a format is called leading only when the difference holds statistically, at the earliest after ${tal(svar.min_skickade)} sent per format.`
              })}
            </p>
            <Button variant="secondary" label={text({ sv: "Starta ett test", en: "Start a test" })} icon={<Icon icon={FlaskConical} size="sm" />} isDisabled={!skriv.far || produkt.arkiverad} tooltip={skriv.skal ?? undefined} onClick={() => setNy(true)} />
          </div>
        ) : (
          <>
            <p className="text-[0.875rem] text-ink2">
              {lage === "ledare" && ledaren
                ? text({
                    sv: `${namnFor(ledaren)} leder. Skillnaden mot nästa håller statistiskt (p ${tal(test.p_varde ?? 0)}). Startat ${datum(test.startat)}.`,
                    en: `${namnFor(ledaren)} is leading. The difference to the next one holds statistically (p ${tal(test.p_varde ?? 0)}). Started ${datum(test.startat)}.`
                  })
                : lage === "pausat"
                  ? text({ sv: `Pausat. Nya utkast skrivs i standardupplägget tills testet återupptas. Startat ${datum(test.startat)}.`, en: `Paused. New drafts use the default format until the test resumes. Started ${datum(test.startat)}.` })
                  : text({
                      sv: `För tidigt att säga. Ett utslag prövas när minst två armar har ${tal(test.min_skickade)} skickade. Startat ${datum(test.startat)}.`,
                      en: `Too early to tell. A result is tested once at least two arms have ${tal(test.min_skickade)} sent. Started ${datum(test.startat)}.`
                    })}
            </p>
            {smal ? (
              <List hasDividers density="balanced" edge="flush">
                {test.armar.map((a, i) => (
                  <ListItem
                    key={a.nyckel}
                    label={<span className="font-semibold text-ink">{namnFor(a)}</span>}
                    description={text({
                      sv: `${viktandel(test.armar, i)} % av leadsen. ${tal(a.skickade)} skickade, ${tal(a.svar)} svar, ${tal(a.positiva)} positiva, ${tal(a.moten)} möten.`,
                      en: `${viktandel(test.armar, i)} % of the leads. ${tal(a.skickade)} sent, ${tal(a.svar)} replies, ${tal(a.positiva)} positive, ${tal(a.moten)} meetings.`
                    })}
                    endContent={a.lage === "leder" ? <Badge variant="green" label={text({ sv: "Leder", en: "Leading" })} /> : undefined}
                  />
                ))}
              </List>
            ) : (
              <div className="crm-tabell crm-tabell-utan-val">
                <Table<Testarm> data={test.armar} columns={kolumner} idKey="nyckel" density="balanced" dividers="rows" textOverflow="truncate" />
              </div>
            )}
            <div className="flex flex-wrap items-center justify-end gap-2">
              {lage === "ledare" && ledaren ? (
                <Button
                  variant="primary"
                  label={text({ sv: "Gör ledaren till standard och avsluta", en: "Make the leader default and end" })}
                  icon={<Icon icon={Star} size="sm" />}
                  isLoading={upptagen === "avslutat"}
                  isDisabled={!skriv.far || upptagen != null}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() =>
                    void satt("avslutat", async () => {
                      await valjStandard(ledaren.upplagg_id);
                    })
                  }
                />
              ) : null}
              {test.status === "aktivt" ? (
                <Button variant="secondary" label={text({ sv: "Pausa", en: "Pause" })} icon={<Icon icon={Pause} size="sm" />} isLoading={upptagen === "pausat"} isDisabled={!skriv.far || upptagen != null} tooltip={skriv.skal ?? undefined} onClick={() => void satt("pausat")} />
              ) : (
                <Button variant="secondary" label={text({ sv: "Återuppta", en: "Resume" })} icon={<Icon icon={Play} size="sm" />} isLoading={upptagen === "aktivt"} isDisabled={!skriv.far || upptagen != null} tooltip={skriv.skal ?? undefined} onClick={() => void satt("aktivt")} />
              )}
              <Button variant="secondary" className="crm-farlig" label={text({ sv: "Avsluta testet", en: "End the test" })} icon={<Icon icon={Square} size="sm" />} isDisabled={!skriv.far || upptagen != null} tooltip={skriv.skal ?? undefined} onClick={() => setAvsluta(true)} />
            </div>
          </>
        )}

        {svar.tidigare.length ? (
          <div className="flex flex-col gap-1.5 border-t border-ink/[0.08] pt-3">
            <p className="text-[0.8125rem] font-semibold text-ink2">{text({ sv: "Avslutade test", en: "Ended tests" })}</p>
            <ul className="flex flex-col gap-1 text-[0.8125rem] text-ink2">
              {svar.tidigare.map((t) => {
                const vinnare = t.armar.find((a) => a.nyckel === t.ledare);
                return (
                  <li key={t.id}>
                    {vinnare
                      ? text({ sv: `${datum(t.startat)} till ${datum(t.avslutat)}: ${namnFor(vinnare)} ledde, bland ${tal(t.armar.length)} upplägg.`, en: `${datum(t.startat)} to ${datum(t.avslutat)}: ${namnFor(vinnare)} led, among ${tal(t.armar.length)} formats.` })
                      : text({ sv: `${datum(t.startat)} till ${datum(t.avslutat)}: inget utslag mellan ${tal(t.armar.length)} upplägg.`, en: `${datum(t.startat)} to ${datum(t.avslutat)}: no result between ${tal(t.armar.length)} formats.` })}
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null}
      </div>

      {ny ? (
        <NyttTest
          produktId={produkt.id ?? ""}
          lista={lista}
          svar={svar}
          stang={() => setNy(false)}
          startat={(t) => {
            setNy(false);
            uppdaterat({ ...svar, test: t });
          }}
          nyttUpplagg={() => {
            setNy(false);
            oppna("nytt");
          }}
        />
      ) : null}
      <Bekraftelse
        oppen={avsluta}
        titel={text({ sv: "Testet avslutas:", en: "The test ends:" })}
        poster={test ? test.armar.map((a) => ({ id: a.nyckel, namn: namnFor(a) })) : []}
        forklaring={text({ sv: "Nya utkast skrivs i standardupplägget. Ett avslutat test startas inte om, men måtten står kvar under Avslutade test.", en: "New drafts use the default format. An ended test is not restarted, but its measures stay under Ended tests." })}
        handling={text({ sv: "Avsluta testet", en: "End the test" })}
        farlig
        upptagen={upptagen === "avslutat"}
        bekrafta={() => void satt("avslutat")}
        stang={() => setAvsluta(false)}
      />
    </Panelkort>
  );
}

/** Starta ett test: två till fyra armar med upplägg, erbjudande och vikt. */
function NyttTest({
  produktId,
  lista,
  svar,
  stang,
  startat,
  nyttUpplagg
}: Readonly<{ produktId: string; lista: Upplaggslista; svar: Testsvar; stang: () => void; startat: (t: Test) => void; nyttUpplagg: () => void }>) {
  const { text } = useLocale();
  const valbara = lista.upplagg.filter((u) => !u.arkiverad);
  const standard = valbara.find((u) => u.standard) ?? valbara[0];
  const annan = valbara.find((u) => u.id !== standard?.id);
  const [armar, setArmar] = useState<Armval[]>(() => [
    { upplagg_id: standard?.id ?? "", erbjudande: null, vikt: 1 },
    { upplagg_id: annan?.id ?? "", erbjudande: null, vikt: 1 }
  ]);
  const [startar, setStartar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const regelfel = armfel(armar, svar.min_armar, svar.max_armar, upplaggUtanErbjudande(valbara));
  const satt = (i: number, andring: Partial<Armval>) => setArmar((a) => a.map((x, j) => (j === i ? { ...x, ...andring } : x)));
  const INGET = "__inget__";

  async function starta(e: React.FormEvent) {
    e.preventDefault();
    if (startar || regelfel) return;
    setStartar(true);
    setFel(null);
    try {
      startat(await startaTest(produktId, armar));
    } catch (er) {
      setFel(text(felLokal(er)));
    } finally {
      setStartar(false);
    }
  }
  return (
    <Dialog isOpen onOpenChange={(o) => !o && !startar && stang()} purpose="form" width={720}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Starta ett test", en: "Start a test" })}
            subtitle={text({ sv: "Nya leads för produkten lottas mellan armarna efter vikten. Armarna ändras inte efter start, så att mätningen håller.", en: "New leads for the product are spread across the arms by weight. The arms do not change after the start, so the measurement holds." })}
            onOpenChange={(o) => !o && !startar && stang()}
          />
        }
        content={
          <LayoutContent>
            <form id="crm-nytt-test" noValidate onSubmit={(e) => void starta(e)} className="flex flex-col gap-4">
              <ol className="flex flex-col gap-3">
                {armar.map((a, i) => (
                  <li key={i} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                    {/* Armens huvudrad bär papperskorgen, som segmentlistan: på mobil hamnar den inte på en egen rad. */}
                    <span className="flex items-center justify-between gap-2">
                      <span className="text-[0.8125rem] font-semibold tabular-nums text-ink-muted">{text({ sv: `Arm ${i + 1}`, en: `Arm ${i + 1}` })}</span>
                      <IconButton
                        label={text({ sv: `Ta bort arm ${i + 1}`, en: `Remove arm ${i + 1}` })}
                        icon={<Icon icon={Trash2} size="sm" />}
                        variant="ghost"
                        size="sm"
                        isDisabled={armar.length <= svar.min_armar}
                        onClick={() => setArmar((x) => x.filter((_, j) => j !== i))}
                      />
                    </span>
                    <div className="grid grid-cols-1 items-start gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,1.4fr)]">
                    <Selector
                      label={text({ sv: `Arm ${i + 1}, upplägg`, en: `Arm ${i + 1}, format` })}
                      value={a.upplagg_id}
                      onChange={(v) => v && satt(i, { upplagg_id: v })}
                      options={valbara.map((u) => ({ value: u.id, label: text(upplaggsnamn(u)) }))}
                      width="100%"
                    />
                    <Selector
                      label={text({ sv: "Erbjudande", en: "Offer" })}
                      value={a.erbjudande ?? INGET}
                      onChange={(v) => v && satt(i, { erbjudande: v === INGET ? null : v })}
                      options={[{ value: INGET, label: text({ sv: "Iris väljer som vanligt", en: "Iris chooses as usual" }) }, ...svar.erbjudanden.map((e) => ({ value: e.nyckel, label: e.namn }))]}
                      width="100%"
                    />
                    {/* Vikten är ett tal, andelen står bredvid: vad vikten ger av nya leads. */}
                    <div className="flex items-end gap-2.5">
                      <NumberInput
                        label={text({ sv: "Vikt", en: "Weight" })}
                        value={a.vikt}
                        onChange={(v) => satt(i, { vikt: typeof v === "number" ? v : MIN_VIKT })}
                        min={MIN_VIKT}
                        max={MAX_VIKT}
                        isIntegerOnly
                        width={80}
                      />
                      <span className="pb-2.5 text-[0.8125rem] leading-tight text-ink-muted" aria-live="polite">
                        {text({ sv: `${viktandel(armar, i)} % av nya leads`, en: `${viktandel(armar, i)} % of new leads` })}
                      </span>
                    </div>
                    </div>
                  </li>
                ))}
              </ol>
              <div className="flex flex-wrap items-center gap-2">
                {armar.length < svar.max_armar ? (
                  <Button size="sm" variant="secondary" label={text({ sv: "Lägg till arm", en: "Add arm" })} icon={<Icon icon={Plus} size="sm" />} onClick={() => setArmar((x) => [...x, { upplagg_id: valbara[x.length % valbara.length]?.id ?? "", erbjudande: null, vikt: 1 }])} />
                ) : null}
                <Krocklank etikett={text({ sv: "Bygg ett eget upplägg först", en: "Build a format of your own first" })} onClick={nyttUpplagg} />
              </div>
              {svar.erbjudanden.length === 0 ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "Inget erbjudande har villkor för produkten än. Fyll i villkoren under Erbjudanden för att testa dem här.", en: "No offer has terms for the product yet. Fill in the terms under Offers to test them here." })}
                </Text>
              ) : null}
              <div role="status">
                {regelfel ? <p className="text-[0.8125rem] text-danger">{text(regelfel)}</p> : null}
                {fel ? <Banner status="error" container="card" title={fel} /> : null}
              </div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={startar} onClick={stang} />
              <Button type="submit" form="crm-nytt-test" variant="primary" label={text({ sv: "Starta testet", en: "Start the test" })} isLoading={startar} isDisabled={regelfel != null} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
