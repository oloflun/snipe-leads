"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CircleDot, Lock, Fingerprint, FlaskConical, MessagesSquare, Plus, PlugZap, RefreshCw } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Kolumnrubrik, Objektikon, Prick, Tabellskelett, grannfokus, useMedel, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd } from "@/components/crm/app/installningar/Osparat";
import { Provrad, useProvnyckel, useSenasteProv } from "@/components/crm/app/installningar/Provutfall";
import { AnslutKanal } from "@/components/crm/app/installningar/kanaler/AnslutKanal";
import { AndraKanal } from "@/components/crm/app/installningar/kanaler/AndraKanal";
import { KanalPanel } from "@/components/crm/app/installningar/kanaler/KanalPanel";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useNotiser } from "@/components/crm/app/Notiser";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { CrmFel } from "@/lib/crm/api";
import { kanalfel, kanalnamn, lage as lageFor, provbesked, ratt, type Anslutning, type Kanallage, type Kanalsvar, type Skal } from "@/lib/crm/kanaler";
import { felText, kanalanrop } from "@/lib/crm/kopplingar";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-uppgiftstitel och .crm-tabellram, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Kanaler (steg 5.4, `/dashboard/installningar/kanaler`, SU-105, SU-212):
 * supportagenten svarar kunder i WhatsApp, Messenger, Slack och Teams. Facit för
 * beteendet: supportportalens support-webb/components/integrationer/Kanaler.tsx.
 * SU-106 (ta emot meddelanden från kanalerna, webhookändpunkten) är backend och
 * byggs inte här: ytan visar bara adressen kanalen ska skicka till.
 *
 * Listan i Bolags form: tabell på bred skärm (kanalen med namnet, anslutningens id,
 * läget med prick, senaste provet och Prova), rader på telefon, räknefot, tomläge
 * med vägen vidare. En anslutning öppnas i en panel från höger (`?kanal=<id>`) med
 * webhookadressen att kopiera, kanalens instruktion, nycklarnas läge, provet, och
 * i foten Ändra, Stäng av eller Aktivera och Ta bort. Anslut kanal är en stegguide
 * (kanaler/AnslutKanal.tsx) som slutar med webhookadressen och provet.
 *
 * Nycklarna visas aldrig: `GET /kanaler` bär bara namnen (`[hemlighet]`). Provets
 * utfall sparar backenden inte, så det sparas i webbläsaren (Provutfall.tsx).
 * Läsrollen, kundbesöket och demon stänger av allt som skriver eller provar, med
 * skälet (se `ratt` i lib/crm/kanaler.ts).
 */
export function KanalerSektion() {
  return (
    <OsparatSkydd>
      <Innehall />
    </OsparatSkydd>
  );
}

/** Skälen när något är avstängt. Läsrollens text är kitets (`useSkrivratt`). */
export const KANALSKAL: Record<Exclude<Skal, "lasare">, Localized> = {
  besok: {
    sv: "Du tittar som kunden. Under ett kundbesök ändras inte kundens kanaler och inget prov skickas: anslutningarna är kundens riktiga, och provet anropar kanalen med kundens nycklar.",
    en: "You are viewing as the customer. During a customer visit the customer's channels do not change and no test is sent: the connections are the customer's real ones, and the test calls the channel with the customer's keys."
  },
  demo: { sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }
};

export const LAGEN: Record<Kanallage, { etikett: Localized; ton: "mossa" | "ockra" | null }> = {
  aktiv: { etikett: { sv: "Aktiv", en: "Active" }, ton: "mossa" },
  saknar_nycklar: { etikett: { sv: "Saknar nycklar", en: "Missing keys" }, ton: "ockra" },
  avstangd: { etikett: { sv: "Avstängd", en: "Turned off" }, ton: null }
};

function Innehall() {
  const { text, locale } = useLocale();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const medel = useMedel();
  const lasratt = useSkrivratt("stangt");
  // Testläget (docs/crm/TESTLAGE.md § 1.3): kanalerna går inte att koppla, ändra eller prova. Skalets bas leder till provperioden.
  const { last } = useTestlage();
  const { bas } = useNotiser();
  const { arLasare, impersonation, vy } = useDashboard();
  // Demon är adminens demovy; en testarbetsyta (isDemo) är ett konto med egna kanaler, som i dagens app
  // (jfr LeadslistorView.tsx vid hamtaListor). Testläget låser den ändå, genom LastITestlage nedan.
  const r = ratt({ lasare: arLasare, besok: Boolean(impersonation), demo: vy === "demo" });
  const skal = r.skal === "lasare" ? lasratt.skal : r.skal ? text(KANALSKAL[r.skal]) : null;
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [svar, setSvar] = useState<Kanalsvar | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(false);
  const [guide, setGuide] = useState(false);
  const [guideForsta, setGuideForsta] = useState(false);
  const [andras, setAndras] = useState<Anslutning | null>(null);
  const [tasBort, setTasBort] = useState<Anslutning | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [vaxlar, setVaxlar] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);
  const prov = useSenasteProv(useProvnyckel("kanaler"));
  /** Anslutningen som just lämnat listan med ett eget besked; det allmänna beskedet om ett okänt id ska inte skriva över det. */
  const lamnad = useRef<string | null>(null);

  const kanalId = params?.get("kanal") ?? null;
  const satt = useCallback(
    (andra: Record<string, string | null>) => {
      const fraga = new URLSearchParams(params?.toString() ?? "");
      for (const [k, v] of Object.entries(andra)) {
        if (v == null) fraga.delete(k);
        else fraga.set(k, v);
      }
      const q = fraga.toString();
      router.replace(q ? `${vag}?${q}` : (vag ?? ""), { scroll: false });
    },
    [params, router, vag]
  );

  const hamta = useCallback(async () => {
    setLaddar(true);
    setLaddfel(null);
    try {
      const ut = await kanalanrop.lista();
      setSvar(ut);
      prov.behall(ut.anslutningar.map((a) => a.id));
    } catch (orsak) {
      setLaddfel(orsak);
    } finally {
      setLaddar(false);
    }
  }, [prov.behall]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const lista = svar?.anslutningar ?? null;
  const oppen = useMemo(() => (kanalId ? (lista?.find((a) => a.id === kanalId) ?? null) : null), [kanalId, lista]);

  // Ett id i adressen som inte finns i listan (en gammal länk, en anslutning som
  // tagits bort någon annanstans): säg det och rensa parametern, i stället för en
  // tom sida utan panel.
  useEffect(() => {
    if (!kanalId || !lista || laddar || lista.some((a) => a.id === kanalId)) return;
    if (lamnad.current !== kanalId) {
      setBesked({ text: { sv: "Anslutningen i länken finns inte längre.", en: "The connection in the link no longer exists." }, fel: false });
    }
    satt({ kanal: null });
  }, [kanalId, lista, laddar, satt]);
  const aktiva = (lista ?? []).filter((a) => a.aktiv).length;

  const namnFor = (a: Anslutning) => {
    const k = text(kanalnamn(a.kanal));
    return a.namn ? `${k} ${a.namn}` : k;
  };

  async function prova(a: Anslutning) {
    if (!r.prova) return;
    prov.borja(a.id);
    try {
      const ut = provbesked(await kanalanrop.prova(a.id));
      prov.klart(a.id, { ok: ut.ok, text: ut.text, tid: new Date().toISOString() });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        borta(a);
        return;
      }
      prov.klart(a.id, { ok: false, text: felText(orsak, kanalfel), tid: new Date().toISOString() });
    }
  }

  async function vaxla(a: Anslutning) {
    if (!r.skriva) return;
    setVaxlar(a.id);
    try {
      const ny = await kanalanrop.andra(a.id, { aktiv: !a.aktiv });
      setSvar((s) => (s ? { ...s, anslutningar: s.anslutningar.map((x) => (x.id === a.id ? { ...x, ...ny } : x)) } : s));
      setBesked({
        text: ny.aktiv
          ? { sv: `${namnFor(a)} är aktiverad. Agenten svarar i kanalen igen.`, en: `${namnFor(a)} is turned on. The agent answers in the channel again.` }
          : { sv: `${namnFor(a)} är avstängd. Agenten svarar inte i kanalen förrän den aktiveras.`, en: `${namnFor(a)} is turned off. The agent does not answer in the channel until it is turned on.` },
        fel: false
      });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        borta(a);
        return;
      }
      const f = felText(orsak, kanalfel);
      setBesked({ text: { sv: `${namnFor(a)} ändrades inte: ${f.sv}`, en: `${namnFor(a)} was not changed: ${f.en}` }, fel: true });
    } finally {
      setVaxlar(null);
    }
  }

  /** Raden lämnar listan: panelen stängs och fokus går till grannraden, eller till tomlägets knapp. */
  function lamna(a: Anslutning) {
    lamnad.current = a.id;
    const kvar = (lista?.length ?? 0) - 1;
    const fokusVidare = grannfokus(document.querySelector(`[data-kanal="${CSS.escape(a.id)}"]`), "button", kvar > 0 ? "#kanaler-anslut button" : "#kanaler-tomt button");
    setSvar((s) => (s ? { ...s, anslutningar: s.anslutningar.filter((x) => x.id !== a.id) } : s));
    setTasBort(null);
    prov.glom(a.id);
    if (kanalId === a.id) satt({ kanal: null });
    fokusVidare();
  }

  /** Backenden svarade 404: anslutningen är borta. Den lämnar listan (och panelen), med ett besked, och listan läses om. */
  function borta(a: Anslutning) {
    lamna(a);
    setBesked({ text: { sv: `${namnFor(a)} fanns inte längre och är borttagen ur listan.`, en: `${namnFor(a)} no longer existed and has been removed from the list.` }, fel: false });
    void hamta();
  }

  async function taBort() {
    const a = tasBort;
    if (!a || !r.skriva) return;
    setTarBort(true);
    try {
      await kanalanrop.taBort(a.id);
      lamna(a);
      setBesked({ text: { sv: `${namnFor(a)} är bortkopplad. Agenten svarar inte längre i kanalen.`, en: `${namnFor(a)} is disconnected. The agent no longer answers in the channel.` }, fel: false });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        borta(a);
        return;
      }
      setTasBort(null);
      const f = felText(orsak, kanalfel);
      setBesked({ text: { sv: `${namnFor(a)} kopplades inte bort: ${f.sv}`, en: `${namnFor(a)} was not disconnected: ${f.en}` }, fel: true });
    } finally {
      setTarBort(false);
    }
  }

  const lageCell = (a: Anslutning) => {
    const l = LAGEN[lageFor(a)];
    return (
      <span className="inline-flex items-center gap-2 whitespace-nowrap text-[0.8125rem] text-ink2">
        <Prick ton={l.ton} />
        {text(l.etikett)}
      </span>
    );
  };

  const namncell = (a: Anslutning) => (
    <span className="flex min-w-0 items-center gap-2.5 py-1">
      <Objektikon ikon={MessagesSquare} ton="mineral" storlek={28} />
      <span className="flex min-w-0 flex-col gap-0.5">
        <button
          type="button"
          data-kanal={a.id}
          className="crm-uppgiftstitel min-w-0 truncate text-left text-[0.875rem] font-semibold text-ink"
          title={text({ sv: "Visa anslutningen", en: "Show the connection" })}
          onClick={() => satt({ kanal: a.id })}
        >
          {text(kanalnamn(a.kanal))}
        </button>
        {a.namn ? <span className="truncate text-[0.8125rem] text-ink-muted">{a.namn}</span> : null}
      </span>
    </span>
  );

  const provknapp = (a: Anslutning) => (
    <Button
      variant="ghost"
      size="sm"
      isIconOnly
      label={text({ sv: `Prova ${namnFor(a)}`, en: `Test ${namnFor(a)}` })}
      icon={<Icon icon={PlugZap} size="sm" />}
      isLoading={prov.lage[a.id]?.pagar === true}
      isDisabled={!r.prova}
      tooltip={skal ?? text({ sv: "Prova anslutningen", en: "Test the connection" })}
      onClick={() => void prova(a)}
    />
  );

  const kolumner: TableColumn<Anslutning>[] = [
    { key: "kanal", header: <Kolumnrubrik ikon={MessagesSquare}>{text({ sv: "Kanal", en: "Channel" })}</Kolumnrubrik>, width: proportional(1.2, { minWidth: 220 }), renderCell: namncell },
    {
      key: "extern_id",
      header: <Kolumnrubrik ikon={Fingerprint}>{text({ sv: "Anslutningens id", en: "Connection id" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 180 }),
      renderCell: (a) => <code className="crm-kod inline-block max-w-full truncate align-middle">{a.extern_id}</code>
    },
    { key: "aktiv", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(170), renderCell: lageCell },
    {
      key: "updated_at",
      header: <Kolumnrubrik ikon={FlaskConical}>{text({ sv: "Senaste provet", en: "Latest test" })}</Kolumnrubrik>,
      width: pixel(200),
      renderCell: (a) => <Provrad pagar={prov.lage[a.id]?.pagar === true} prov={prov.lage[a.id]?.prov ?? null} kort />
    },
    { key: "id", header: <span className="sr-only">{text({ sv: "Prova", en: "Test" })}</span>, width: pixel(64), renderCell: provknapp }
  ];

  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-tal">{tal(lista?.length ?? 0)}</span>
        <span className="crm-raknefot-etikett">{lista?.length === 1 ? text({ sv: " anslutning", en: " connection" }) : text({ sv: " anslutningar", en: " connections" })}</span>
        <span className="crm-raknefot-etikett">{text({ sv: ", ", en: ", " })}</span>
        <span className="crm-raknefot-tal">{tal(aktiva)}</span>
        <span className="crm-raknefot-etikett">{aktiva === 1 ? text({ sv: " aktiv", en: " active" }) : text({ sv: " aktiva", en: " active" })}</span>
      </span>
      <span className="crm-raknefot-etikett">
        {text({
          sv: "Varje anslutning har en egen webhookadress, och varje meddelande prövas mot kanalens signatur innan agenten svarar.",
          en: "Each connection has its own webhook address, and each message is checked against the channel's signature before the agent answers."
        })}
      </span>
    </div>
  );

  const anslutKnapp = (
    <Button
      variant="primary"
      label={text({ sv: "Anslut kanal", en: "Connect channel" })}
      icon={<Icon icon={Plus} size="sm" />}
      isDisabled={!r.skriva || !svar}
      tooltip={skal ?? undefined}
      onClick={() => {
        setGuideForsta((lista?.length ?? 0) === 0);
        setGuide(true);
      }}
    />
  );

  const innehall =
    laddfel && !svar ? (
      <div className="pt-2">
        <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !lista ? (
      <div className="crm-tabellram mt-2">
        <Tabellskelett rader={2} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar kanalerna", en: "Loading the channels" })} />
      </div>
    ) : lista.length === 0 ? (
      <div id="kanaler-tomt" className="py-10">
        <EmptyState
          icon={<Icon icon={MessagesSquare} size="lg" color="secondary" />}
          title={text({ sv: "Ingen kanal är ansluten ännu", en: "No channel is connected yet" })}
          description={text({
            sv: "Anslut WhatsApp, Messenger, Slack eller Teams, så svarar supportagenten kunderna där de redan skriver.",
            en: "Connect WhatsApp, Messenger, Slack or Teams and the support agent answers customers where they already write."
          })}
          actions={<HStack justify="center">{anslutKnapp}</HStack>}
        />
      </div>
    ) : smal ? (
      <div className="crm-tabellram mt-2">
        <List hasDividers density="balanced" edge="padded">
          {lista.map((a) => (
            <ListItem
              key={a.id}
              label={
                <button type="button" data-kanal={a.id} className="crm-uppgiftstitel text-left font-semibold text-ink" onClick={() => satt({ kanal: a.id })}>
                  {namnFor(a)}
                </button>
              }
              description={
                <span className="flex flex-col gap-1">
                  <span className="break-all text-[0.8125rem] text-ink-muted">{a.extern_id}</span>
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    {lageCell(a)}
                    <Provrad pagar={prov.lage[a.id]?.pagar === true} prov={prov.lage[a.id]?.prov ?? null} kort />
                  </span>
                </span>
              }
              endContent={provknapp(a)}
            />
          ))}
        </List>
        {fot}
      </div>
    ) : (
      <div className="crm-tabellram mt-2">
        <div className="crm-tabell crm-tabell-utan-val">
          <Table<Anslutning> data={lista} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover />
          {fot}
        </div>
      </div>
    );

  return (
    <Sektion
      // I testläget står inga knappar i sektionens huvud: allt under är låst med skälet.
      atgarder={
        last ? null : (
        <>
          <Button
            variant="ghost"
            label={text({ sv: "Uppdatera", en: "Refresh" })}
            isIconOnly={medel && !smal}
            icon={<Icon icon={RefreshCw} size="sm" />}
            isLoading={laddar && svar != null}
            onClick={() => void hamta()}
          />
          {lista && lista.length > 0 ? <span id="kanaler-anslut">{anslutKnapp}</span> : null}
        </>
        )
      }
    >
      <LastITestlage
        bas={bas}
        vad={{
          sv: "I testläget kopplas inga kanaler, och agenten svarar inte i Slack, Teams, Messenger eller WhatsApp. Testchatten fungerar som vanligt.",
          en: "In test mode no channels are connected, and the agent does not answer in Slack, Teams, Messenger or WhatsApp. The test chat works as usual."
        }}
      >
      <p role="status" className={besked ? `pb-1 pt-2 text-[0.8125rem] leading-5 ${besked.fel ? "text-danger" : "text-ink-muted"}` : "sr-only"}>
        {besked ? text(besked.text) : ""}
      </p>
      {/* Varför knapparna är avstängda, utskrivet (läsroll, kundbesök, demo), som i Överlämnade. */}
      {skal ? (
        <p className="flex items-start gap-2 pb-1 pt-2 text-[0.8125rem] leading-5 text-ink-muted">
          <span className="mt-0.5 shrink-0">
            <Icon icon={Lock} size="sm" color="inherit" />
          </span>
          <span>{skal}</span>
        </p>
      ) : null}
      {svar && !svar.webhook_bas && lista && lista.length > 0 ? (
        <div className="pb-2 pt-1">
          <Banner
            status="warning"
            container="section"
            title={text({ sv: "Webhookadresserna är inte klara", en: "The webhook addresses are not ready" })}
            description={text({
              sv: "Miljön har ingen publik adress än, så kanalerna kan inte nå agenten. Anslutningarna är sparade och får sina adresser så fort den finns.",
              en: "The environment has no public address yet, so the channels cannot reach the agent. The connections are saved and get their addresses as soon as it exists."
            })}
          />
        </div>
      ) : null}
      {innehall}

      <AnslutKanal
        oppen={guide}
        stang={() => setGuide(false)}
        forsta={guideForsta}
        kanaler={svar?.kanaler ?? {}}
        far={r}
        skal={skal}
        prov={prov}
        ansluten={(a) => {
          setSvar((s) => (s ? { ...s, anslutningar: [...s.anslutningar.filter((x) => x.id !== a.id), a] } : s));
          setBesked({ text: { sv: `${namnFor(a)} är ansluten.`, en: `${namnFor(a)} is connected.` }, fel: false });
        }}
      />
      <AndraKanal
        anslutning={andras}
        kanaler={svar?.kanaler ?? {}}
        skal={r.skriva ? null : skal}
        stang={() => setAndras(null)}
        sparad={(ny) => {
          setSvar((s) => (s ? { ...s, anslutningar: s.anslutningar.map((x) => (x.id === ny.id ? ny : x)) } : s));
          setAndras(null);
          setBesked({ text: { sv: `${namnFor(ny)} är sparad.`, en: `${namnFor(ny)} is saved.` }, fel: false });
        }}
      />
      <KanalPanel
        anslutning={oppen}
        kanaler={svar?.kanaler ?? {}}
        far={r}
        skal={skal}
        prov={oppen ? (prov.lage[oppen.id] ?? { pagar: false, prov: null }) : { pagar: false, prov: null }}
        vaxlar={oppen != null && vaxlar === oppen.id}
        stang={() => satt({ kanal: null })}
        prova={(a) => void prova(a)}
        andra={(a) => setAndras(a)}
        vaxla={(a) => void vaxla(a)}
        taBort={(a) => setTasBort(a)}
      />
      <Bekraftelse
        oppen={tasBort != null}
        titel={text({ sv: "Koppla bort kanalen?", en: "Disconnect the channel?" })}
        poster={tasBort ? [{ id: tasBort.id, namn: namnFor(tasBort), under: tasBort.extern_id }] : []}
        forklaring={text({
          sv: "Agenten slutar svara i kanalen direkt, och nycklarna raderas. Pågående samtal ligger kvar. För att ansluta igen behövs nycklarna på nytt.",
          en: "The agent stops answering in the channel right away, and the keys are deleted. Ongoing conversations stay. Connecting again needs the keys anew."
        })}
        handling={text({ sv: "Koppla bort", en: "Disconnect" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void taBort()}
        stang={() => setTasBort(null)}
      />
      </LastITestlage>
    </Sektion>
  );
}
