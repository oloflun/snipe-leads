"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, CircleDot, KeyRound, Lock, FlaskConical, Plug, Plus, RefreshCw, Shapes, Wrench } from "lucide-react";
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
import { IntegrationGuide } from "@/components/crm/app/installningar/integrationer/IntegrationGuide";
import { IntegrationPanel } from "@/components/crm/app/installningar/integrationer/IntegrationPanel";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useNotiser } from "@/components/crm/app/Notiser";
import { useNarCrm } from "@/components/crm/app/Tillagg";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { CrmFel } from "@/lib/crm/api";
import { KONTEXTNAMN, integrationsfel, ratt, type Integration, type Integrationssvar, type Skal } from "@/lib/crm/integrationer";
import { felText, integrationsanrop } from "@/lib/crm/kopplingar";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-uppgiftstitel och .crm-tabellram, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Integrationer (steg 5.4, `/dashboard/installningar/integrationer`, SU-107, SU-213,
 * IN-160 till IN-165): kundens egna system som supportagenten får som verktyg,
 * HTTP-anrop och MCP-servrar. IN-166 (agenten använder integrationerna under ett
 * ärende) är backend och byggs inte här. Facit för beteendet: supportportalens
 * support-webb/components/integrationer/System.tsx. Samma lista läser CRM-synkens
 * val i Iris (IN-109), som hänvisar hit.
 *
 * Listan i Bolags form: tabell på bred skärm (namnet med beskrivningen, typen,
 * verktygen, läget och senaste provet), rader på telefon, räknefot, tomläge med
 * vägen vidare. Ett system öppnas i en panel från höger (`?integration=<id>`) med
 * verktygen agenten ser och provet; Lägg till och Ändra är en stegguide
 * (integrationer/IntegrationGuide.tsx).
 *
 * Nycklarna visas aldrig: `GET /integrationer` bär bara namnen (`[hemlighet]`).
 * Provets utfall sparar backenden inte, så beskedet sparas i webbläsaren
 * (Provutfall.tsx). Läsrollen, kundbesöket och demon stänger av det som skriver
 * eller provar, och kundbesöket frågar inte en MCP-server (se `ratt` i
 * lib/crm/integrationer.ts).
 */
export function IntegrationerSektion() {
  return (
    <OsparatSkydd>
      <Innehall />
    </OsparatSkydd>
  );
}

const SKAL: Record<Exclude<Skal, "lasare">, Localized> = {
  besok: {
    sv: "Du tittar som kunden. Under ett kundbesök ändras inte kundens system och inget prov körs: integrationerna är kundens riktiga, och provet anropar kundens system.",
    en: "You are viewing as the customer. During a customer visit the customer's systems do not change and no test runs: the integrations are the customer's real ones, and the test calls the customer's system."
  },
  demo: { sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }
};

const typnamn = (i: Integration): Localized => (i.typ === "http" ? { sv: "HTTP-anrop", en: "HTTP calls" } : { sv: "MCP-server", en: "MCP server" });

function Innehall() {
  const { text, locale } = useLocale();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const medel = useMedel();
  const lasratt = useSkrivratt("stangt");
  // Testläget (docs/crm/TESTLAGE.md § 1.3): integrationerna går inte att skapa, ändra eller prova. Skalets bas leder till provperioden.
  const { last } = useTestlage();
  const { bas } = useNotiser();
  const { arLasare, impersonation, vy } = useDashboard();
  // Demon är adminens demovy; en testarbetsyta (isDemo) är ett konto med egna integrationer, som i dagens
  // app (jfr LeadslistorView.tsx vid hamtaListor). Testläget låser den ändå, genom LastITestlage nedan.
  const r = ratt({ lasare: arLasare, besok: Boolean(impersonation), demo: vy === "demo" });
  const skal = r.skal === "lasare" ? lasratt.skal : r.skal ? text(SKAL[r.skal]) : null;
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [svar, setSvar] = useState<Integrationssvar | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(false);
  const [guide, setGuide] = useState<{ befintlig: Integration | null } | null>(null);
  const [tasBort, setTasBort] = useState<Integration | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [vaxlar, setVaxlar] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);
  const prov = useSenasteProv(useProvnyckel("integrationer"));
  /** Systemet som just lämnat listan med ett eget besked; det allmänna beskedet om ett okänt id ska inte skriva över det. */
  const lamnad = useRef<string | null>(null);

  const integrationId = params?.get("integration") ?? null;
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
      const ut = await integrationsanrop.lista();
      setSvar(ut);
      prov.behall(ut.integrationer.map((i) => i.id));
    } catch (orsak) {
      setLaddfel(orsak);
    } finally {
      setLaddar(false);
    }
  }, [prov.behall]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const lista = svar?.integrationer ?? null;
  const oppen = useMemo(() => (integrationId ? (lista?.find((i) => i.id === integrationId) ?? null) : null), [integrationId, lista]);
  const aktiva = (lista ?? []).filter((i) => i.aktiv).length;
  const kontextvarden = svar?.kontextvarden?.length ? svar.kontextvarden : KONTEXTNAMN;

  // Ett id i adressen som inte finns i listan (en gammal länk, ett system som tagits
  // bort någon annanstans): säg det och rensa parametern, i stället för en tom sida.
  useEffect(() => {
    if (!integrationId || !lista || laddar || lista.some((i) => i.id === integrationId)) return;
    if (lamnad.current !== integrationId) {
      setBesked({ text: { sv: "Systemet i länken finns inte längre.", en: "The system in the link no longer exists." }, fel: false });
    }
    satt({ integration: null });
  }, [integrationId, lista, laddar, satt]);

  async function vaxla(i: Integration) {
    if (!r.skriva) return;
    setVaxlar(i.id);
    try {
      const ny = await integrationsanrop.andra(i.id, { aktiv: !i.aktiv });
      setSvar((s) => (s ? { ...s, integrationer: s.integrationer.map((x) => (x.id === i.id ? ny : x)) } : s));
      setBesked({
        text: ny.aktiv
          ? { sv: `${i.namn} är aktiverat. Agenten kan använda systemet igen.`, en: `${i.namn} is turned on. The agent can use the system again.` }
          : { sv: `${i.namn} är avstängt. Agenten använder inte systemet förrän det aktiveras.`, en: `${i.namn} is turned off. The agent does not use the system until it is turned on.` },
        fel: false
      });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        borta(i);
        return;
      }
      const f = felText(orsak, integrationsfel);
      setBesked({ text: { sv: `${i.namn} ändrades inte: ${f.sv}`, en: `${i.namn} was not changed: ${f.en}` }, fel: true });
    } finally {
      setVaxlar(null);
    }
  }

  function lamna(i: Integration) {
    lamnad.current = i.id;
    const kvar = (lista?.length ?? 0) - 1;
    const fokusVidare = grannfokus(document.querySelector(`[data-integration="${CSS.escape(i.id)}"]`), "button", kvar > 0 ? "#integrationer-ny button" : "#integrationer-tomt button");
    setSvar((s) => (s ? { ...s, integrationer: s.integrationer.filter((x) => x.id !== i.id) } : s));
    setTasBort(null);
    prov.glom(i.id);
    if (integrationId === i.id) satt({ integration: null });
    fokusVidare();
  }

  /** Backenden svarade 404 (växlingen, provet): systemet är borta. Det lämnar listan och panelen, med ett besked. */
  function borta(i: Integration) {
    lamna(i);
    setBesked({ text: { sv: `${i.namn} fanns inte längre och är borttaget ur listan.`, en: `${i.namn} no longer existed and has been removed from the list.` }, fel: false });
    void hamta();
  }

  async function taBort() {
    const i = tasBort;
    if (!i || !r.skriva) return;
    setTarBort(true);
    try {
      await integrationsanrop.taBort(i.id);
      lamna(i);
      setBesked({ text: { sv: `${i.namn} är borttaget, med sina nycklar.`, en: `${i.namn} has been removed, with its keys.` }, fel: false });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        borta(i);
        return;
      }
      setTasBort(null);
      const f = felText(orsak, integrationsfel);
      setBesked({ text: { sv: `${i.namn} togs inte bort: ${f.sv}`, en: `${i.namn} was not removed: ${f.en}` }, fel: true });
    } finally {
      setTarBort(false);
    }
  }

  const verktygstext = (i: Integration) => {
    if (i.typ === "mcp") return text({ sv: "Frågas live", en: "Asked live" });
    const n = Array.isArray(i.konfig.requests) ? i.konfig.requests.length : 0;
    return n === 1 ? text({ sv: "1 förfrågan", en: "1 request" }) : text({ sv: `${n} förfrågningar`, en: `${n} requests` });
  };

  const lageCell = (i: Integration) => (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-[0.8125rem] text-ink2">
      <Prick ton={i.aktiv ? "mossa" : null} />
      {i.aktiv ? text({ sv: "Aktiv", en: "Active" }) : text({ sv: "Avstängd", en: "Turned off" })}
    </span>
  );

  const namncell = (i: Integration) => (
    <span className="flex min-w-0 items-center gap-2.5 py-1">
      <Objektikon ikon={Plug} ton="bla" storlek={28} />
      <span className="flex min-w-0 flex-col gap-0.5">
        <button
          type="button"
          data-integration={i.id}
          className="crm-uppgiftstitel min-w-0 truncate text-left text-[0.875rem] font-semibold text-ink"
          title={text({ sv: "Visa systemet", en: "Show the system" })}
          onClick={() => satt({ integration: i.id })}
        >
          {i.namn}
        </button>
        {i.beskrivning ? <span className="truncate text-[0.8125rem] text-ink-muted">{i.beskrivning}</span> : null}
      </span>
    </span>
  );

  const kolumner: TableColumn<Integration>[] = [
    { key: "namn", header: <Kolumnrubrik ikon={Plug}>{text({ sv: "System", en: "System" })}</Kolumnrubrik>, width: proportional(1.4, { minWidth: 220 }), renderCell: namncell },
    { key: "typ", header: <Kolumnrubrik ikon={Shapes}>{text({ sv: "Typ", en: "Type" })}</Kolumnrubrik>, width: pixel(130), renderCell: (i) => <span className="whitespace-nowrap text-ink2">{text(typnamn(i))}</span> },
    { key: "konfig", header: <Kolumnrubrik ikon={Wrench}>{text({ sv: "Verktyg", en: "Tools" })}</Kolumnrubrik>, width: pixel(140), renderCell: (i) => <span className="whitespace-nowrap text-ink2">{verktygstext(i)}</span> },
    { key: "aktiv", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(124), renderCell: lageCell },
    {
      key: "updated_at",
      header: <Kolumnrubrik ikon={FlaskConical}>{text({ sv: "Senaste provet", en: "Latest test" })}</Kolumnrubrik>,
      width: pixel(180),
      renderCell: (i) => <Provrad pagar={prov.lage[i.id]?.pagar === true} prov={prov.lage[i.id]?.prov ?? null} kort />
    }
  ];

  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-tal">{tal(lista?.length ?? 0)}</span>
        <span className="crm-raknefot-etikett">{lista?.length === 1 ? text({ sv: " system", en: " system" }) : text({ sv: " system", en: " systems" })}</span>
        <span className="crm-raknefot-etikett">{text({ sv: ", ", en: ", " })}</span>
        <span className="crm-raknefot-tal">{tal(aktiva)}</span>
        <span className="crm-raknefot-etikett">{aktiva === 1 ? text({ sv: " aktivt", en: " active" }) : text({ sv: " aktiva", en: " active" })}</span>
      </span>
      <span className="crm-raknefot-etikett">
        {text({
          sv: "Agenten väljer ett verktyg när ett ärende behöver uppgifter som inte står i kunskapsbasen, och ändrar data högst en gång per ärende.",
          en: "The agent picks a tool when a case needs details that are not in the knowledge base, and changes data at most once per case."
        })}
      </span>
    </div>
  );

  const nyKnapp = (
    <Button
      variant="primary"
      label={text({ sv: "Lägg till system", en: "Add system" })}
      icon={<Icon icon={Plus} size="sm" />}
      isDisabled={!r.skriva || !svar}
      tooltip={skal ?? undefined}
      onClick={() => setGuide({ befintlig: null })}
    />
  );

  const innehall =
    laddfel && !svar ? (
      <div className="pt-2">
        <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !lista ? (
      <div className="crm-tabellram mt-2">
        <Tabellskelett rader={2} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar systemen", en: "Loading the systems" })} />
      </div>
    ) : lista.length === 0 ? (
      <div id="integrationer-tomt" className="py-10">
        <EmptyState
          icon={<Icon icon={Plug} size="lg" color="secondary" />}
          title={text({ sv: "Inga system är kopplade ännu", en: "No systems are connected yet" })}
          description={text({
            sv: "Koppla ert ordersystem, CRM eller ärendesystem, så kan supportagenten slå upp en order eller skapa ett ärende när kunskapsbasen inte räcker.",
            en: "Connect your order system, CRM or ticket system, and the support agent can look up an order or create a case when the knowledge base is not enough."
          })}
          actions={<HStack justify="center">{nyKnapp}</HStack>}
        />
      </div>
    ) : smal ? (
      <div className="crm-tabellram mt-2">
        <List hasDividers density="balanced" edge="padded">
          {lista.map((i) => (
            <ListItem
              key={i.id}
              label={
                <button type="button" data-integration={i.id} className="crm-uppgiftstitel text-left font-semibold text-ink" onClick={() => satt({ integration: i.id })}>
                  {i.namn}
                </button>
              }
              description={
                <span className="flex flex-col gap-1">
                  <span className="text-[0.8125rem] text-ink-muted">{[text(typnamn(i)), verktygstext(i)].join(" · ")}</span>
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    {lageCell(i)}
                    <Provrad pagar={prov.lage[i.id]?.pagar === true} prov={prov.lage[i.id]?.prov ?? null} kort />
                  </span>
                </span>
              }
            />
          ))}
        </List>
        {fot}
      </div>
    ) : (
      <div className="crm-tabellram mt-2">
        <div className="crm-tabell crm-tabell-utan-val">
          <Table<Integration> data={lista} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover />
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
          {lista && lista.length > 0 ? <span id="integrationer-ny">{nyKnapp}</span> : null}
        </>
        )
      }
    >
      <LastITestlage
        bas={bas}
        vad={{
          sv: "I testläget kopplas inga integrationer mot era system, och agenten anropar dem inte.",
          en: "In test mode no integrations are connected to your systems, and the agent does not call them."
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
      {innehall}

      <IntegrationGuide
        oppen={guide != null}
        befintlig={guide?.befintlig ?? null}
        andraNamn={(lista ?? []).filter((x) => x.id !== guide?.befintlig?.id).map((x) => x.namn)}
        kontextvarden={kontextvarden}
        handelser={svar?.handelser ?? {}}
        skal={r.skriva ? null : skal}
        stang={() => setGuide(null)}
        sparad={(i, ny) => {
          setSvar((s) => (s ? { ...s, integrationer: ny ? [...s.integrationer, i] : s.integrationer.map((x) => (x.id === i.id ? i : x)) } : s));
          setGuide(null);
          setBesked({
            text: ny
              ? { sv: `${i.namn} är tillagt. Agenten kan använda det från nästa ärende. Prova det i panelen.`, en: `${i.namn} has been added. The agent can use it from the next case. Test it in the panel.` }
              : { sv: `${i.namn} är sparat.`, en: `${i.namn} is saved.` },
            fel: false
          });
          satt({ integration: i.id });
        }}
      />
      <IntegrationPanel
        integration={oppen}
        kontextvarden={kontextvarden}
        far={r}
        skal={skal}
        prov={oppen ? (prov.lage[oppen.id] ?? { pagar: false, prov: null }) : { pagar: false, prov: null }}
        vaxlar={oppen != null && vaxlar === oppen.id}
        stang={() => satt({ integration: null })}
        provBorjar={prov.borja}
        provat={prov.klart}
        finnsInte={(i) => borta(i)}
        andra={(i) => setGuide({ befintlig: i })}
        vaxla={(i) => void vaxla(i)}
        taBort={(i) => setTasBort(i)}
      />
      <Bekraftelse
        oppen={tasBort != null}
        titel={text({ sv: "Ta bort systemet?", en: "Remove the system?" })}
        poster={tasBort ? [{ id: tasBort.id, namn: tasBort.namn, under: text(typnamn(tasBort)) }] : []}
        forklaring={text({
          sv: "Agenten slutar använda systemet direkt, och nycklarna raderas och går inte att få tillbaka. Använder Iris CRM-synk systemet slutar den också fungera.",
          en: "The agent stops using the system right away, and the keys are deleted and cannot be recovered. If Iris's CRM sync uses the system, it stops working too."
        })}
        handling={text({ sv: "Ta bort", en: "Remove" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void taBort()}
        stang={() => setTasBort(null)}
      />
      </LastITestlage>
      <CrmApiRad bas={bas} />
    </Sektion>
  );
}

/**
 * Snajp CRM:s API bland inställningarna (Anton 2026-12-04: nycklarna ska kunden hitta "bland sina
 * inställningar"). Nycklarna, adressen och webhooks bor i Synk › API och nycklar; raden här pekar dit
 * och står bara när arbetsytan når CRM:et.
 */
function CrmApiRad({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  if (!useNarCrm()) return null;
  return (
    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-ink/[0.08] pt-5 md:flex-nowrap">
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <Objektikon ikon={KeyRound} ton="sigill" storlek={32} />
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="text-[0.9375rem] font-semibold text-ink">{text({ sv: "API-nycklar till Snajp CRM", en: "API keys for Snajp CRM" })}</span>
          <span className="text-[0.875rem] text-ink2">
            {text({
              sv: "Låt ert eget CRM eller ett skript skicka och hämta bolag och personer. Nycklarna, adressen och webhooks finns under Synk.",
              en: "Let your own CRM or a script send and fetch companies and people. The keys, the address and webhooks are under Sync."
            })}
          </span>
        </div>
      </div>
      <Button variant="secondary" label={text({ sv: "Till API och nycklar", en: "Go to API and keys" })} icon={<Icon icon={ArrowRight} size="sm" />} href={`${bas}/synk#api`} />
    </div>
  );
}
