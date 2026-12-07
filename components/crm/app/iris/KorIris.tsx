"use client";

import { useEffect, useRef, useState } from "react";
import { ListFilter } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { Testlagesrad, useTaketText, useTestlagesgrans } from "@/components/crm/app/testlage/TestlageKalla";
import { PROXYKODER, TESTLAGE_TEXT, testlagetext } from "@/lib/crm/felkoder";
import { testlageKod } from "@/lib/snajp/testlage";
import { kundfelkod } from "@/lib/leads/felkoder";
import { lista, rader, type Overskrivningar, type Startad, type Startsvar } from "@/lib/crm/iris/korning";
import { useLocale, type Localized } from "@/lib/i18n";
import { icpEtiketter, type IcpNyckel } from "@/lib/leads/icpLabels";
import { hamtaProdukter } from "@/lib/crm/iris/produktanrop";
import type { Produkt } from "@/lib/crm/iris/produkter";

type Falt = "antal" | IcpNyckel | "min" | "max" | "egna";
type Omfattning = "research_and_draft" | "research";

const LISTFALT: IcpNyckel[] = ["industries", "exclude_industries", "geography", "roles", "must_have", "deal_breakers"];
/** Fältens ledtext utöver exemplet (LK-004): listorna delas på komma, nischen säger vad den är. */
const LEDTEXT: Partial<Record<IcpNyckel, Localized>> = {
  industries: { sv: "Komma emellan.", en: "Comma separated." },
  must_have: { sv: "Nischen: det varje bolag måste ha.", en: "The niche: what every company must have." }
};

/** Högst så här många egna bolag per körning (schemas.py:LeadsBatchRequest.company_names). */
const EGNA_TAK = 50;
/** Produktvalets värde för Iris val per bolag (ingen produkt i beställningen). */
const IRIS_VALJER = "__iris__";

/**
 * Pydantics 422 är en lista med `loc` per fel. Felet hamnar vid sitt fält när
 * platsen går att läsa, annars i rutan överst (LK-001: aldrig "[object Object]").
 */
function serverfel(detail: unknown): { falt: Partial<Record<Falt, string>>; ovrigt: string | null } {
  const falt: Partial<Record<Falt, string>> = {};
  const ovrigt: string[] = [];
  if (Array.isArray(detail)) {
    for (const d of detail) {
      const loc = Array.isArray((d as { loc?: unknown })?.loc) ? ((d as { loc: unknown[] }).loc.map(String) as string[]) : [];
      const msg = String((d as { msg?: unknown })?.msg ?? d);
      const sist = loc[loc.length - 1] ?? "";
      const mal: Falt | null =
        sist === "limit" ? "antal" : loc.includes("company_names") ? "egna" : sist === "anstallda_min" ? "min" : sist === "anstallda_max" ? "max" : (LISTFALT as string[]).includes(sist) ? (sist as Falt) : null;
      if (mal) falt[mal] = msg;
      else ovrigt.push(msg);
    }
    return { falt, ovrigt: ovrigt.length ? ovrigt.join(" ") : null };
  }
  if (typeof detail === "string") {
    // Serverns egen kontroll av storleken (LeadsRunOverrides): meningen står vid Anställda, högst.
    if (/anställda/i.test(detail) && /större än/i.test(detail)) return { falt: { max: detail }, ovrigt: null };
    return { falt, ovrigt: detail };
  }
  if (detail && typeof detail === "object" && typeof (detail as { message?: unknown }).message === "string") {
    return { falt, ovrigt: (detail as { message: string }).message };
  }
  return { falt, ovrigt: null };
}

/**
 * Kör Iris (LK-001 till LK-013, LK-135): dialogen som startar en körning, byggd
 * som BolagFormular. Samma fält, gränser och anrop som dagens formulär
 * (components/leads/LeadsRunForm.tsx): antal leverbara leads 1 till 200,
 * omfattning, produkten, och filtret som bara gäller den här körningen (aldrig
 * den sparade målgruppen), med egna bolag.
 *
 * Planen P6: valet av struktur A eller B är borta. Utkasten skrivs i produktens
 * upplägg (dess test, annars dess standard). Produkten väljs bara när kunden har
 * fler än en; "Iris väljer för varje bolag" är det som gällde före produkterna.
 * Öppnad från en produkt (`produktId`) är produkten förvald.
 *
 * `POST /leads/runs/batch` svarar 202 innan sökningen börjar. Dialogen stängs
 * när körningen är överlämnad, och vyn bakom (KorningarVy) följer sökningen och
 * körningen där den startades. Dialogen stängs inte medan den skickar.
 */
// `test` (steg 5.16, LK-134, AD-092): adminens Testkörningar startar samma körning märkt `is_test`, som dagens
// LeadsRunForm isTest. Den räknas aldrig som kundvolym, och arbetsytans sparade målgrupp rörs inte.
// Testläget (steg 7 C, docs/crm/TESTLAGE.md § 2.6): antalet går inte över `max_leads_per_korning`, en rad i
// dialogen säger gränsen, körningar kvar i dag och att utkasten inte skickas, och när taket är nått är
// starten stängd med skälet och tiden. Efter varje start läses läget om (`lasOm`), så att talet följer med.
export function KorIris({
  oppen,
  stang,
  startad,
  test = false,
  bas = "/dashboard",
  produktId = null
}: Readonly<{ oppen: boolean; stang: () => void; startad: (s: Startad) => void; test?: boolean; bas?: string; produktId?: string | null }>) {
  const { text, locale } = useLocale();
  const { impersonation } = useDashboard();
  const { lasOm } = useTestlage();
  const testgrans = useTestlagesgrans("iris");
  const taket = useTaketText();
  const maxAntal = testgrans.grans ?? 200;
  const etik = icpEtiketter(locale);
  const [antal, setAntal] = useState("3");
  // Utkast är standard: Iris levererar leads med utkast (Alunix 2026-09-29). Bara research är ett val.
  const [omfattning, setOmfattning] = useState<Omfattning>("research_and_draft");
  // Produkterna (planen P6). Valet visas bara när kunden har fler än en; "" är Iris val per bolag.
  const [produkter, setProdukter] = useState<Produkt[] | null>(null);
  const [produkt, setProdukt] = useState<string>(produktId ?? "");
  const [filterOppet, setFilterOppet] = useState(false);
  const [listor, setListor] = useState<Record<IcpNyckel, string>>({ industries: "", exclude_industries: "", geography: "", roles: "", must_have: "", deal_breakers: "" });
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [egna, setEgna] = useState("");
  const [fel, setFel] = useState<Partial<Record<Falt, string>>>({});
  const [allmant, setAllmant] = useState<string | null>(null);
  const [skickar, setSkickar] = useState(false);
  const rot = useRef<HTMLFormElement>(null);

  // Ett nytt öppnande börjar om felen men behåller det som fyllts i (LK-004: värdena överlever).
  useEffect(() => {
    if (!oppen) return;
    setFel({});
    setAllmant(null);
    setProdukt(produktId ?? "");
    let levande = true;
    void hamtaProdukter()
      .then((l) => levande && setProdukter(l.produkter.filter((p) => p.id && !p.arkiverad)))
      // Utan listan körs Iris som förut, med Iris val per bolag (eller den förvalda produkten).
      .catch(() => levande && setProdukter([]));
    const t = window.setTimeout(() => rot.current?.querySelector<HTMLElement>('[data-falt="antal"] input')?.focus(), 60);
    return () => {
      levande = false;
      window.clearTimeout(t);
    };
  }, [oppen, produktId]);
  const valdProdukt = produkt ? (produkter?.find((p) => p.id === produkt) ?? null) : null;
  const visaProduktval = (produkter?.length ?? 0) > 1;

  const egnaBolag = rader(egna);
  const tal = (v: string) => (v.trim() && Number.isFinite(Number(v.trim())) ? Number(v.trim()) : undefined);
  const aktivaFilter = LISTFALT.filter((k) => lista(listor[k])).length + (tal(min) != null ? 1 : 0) + (tal(max) != null ? 1 : 0) + (egnaBolag.length ? 1 : 0);
  const n = Number(antal);
  const antalOk = Number.isInteger(n) && n >= 1 && n <= maxAntal;

  function overskrivningar(): Overskrivningar | null {
    // Tomma fält skickas inte: null betyder "använd den sparade målgruppen", inte "inga branscher".
    const o: Overskrivningar = {};
    for (const k of LISTFALT) {
      const l = lista(listor[k]);
      if (l) o[k] = l;
    }
    if (tal(min) != null) o.anstallda_min = tal(min);
    if (tal(max) != null) o.anstallda_max = tal(max);
    return Object.keys(o).length ? o : null;
  }

  function kontrollera(): Partial<Record<Falt, string>> {
    const f: Partial<Record<Falt, string>> = {};
    if (!antalOk) {
      f.antal = testgrans.aktiv
        ? text({ sv: `Ange ett helt antal från 1 till ${maxAntal}. Det är gränsen i testläget.`, en: `Enter a whole number from 1 to ${maxAntal}. That is the limit in test mode.` })
        : text({ sv: "Ange ett helt antal från 1 till 200.", en: "Enter a whole number from 1 to 200." });
    }
    for (const [k, v] of [["min", min], ["max", max]] as const) {
      const x = tal(v);
      if (v.trim() && (x == null || !Number.isInteger(x) || x < 0)) f[k] = text({ sv: "Ange ett helt tal, 0 eller mer.", en: "Enter a whole number, 0 or more." });
    }
    const a = tal(min);
    const b = tal(max);
    if (!f.min && !f.max && a != null && b != null && a > b) {
      f.max = text({ sv: `Minsta antal anställda (${a}) är större än största (${b}).`, en: `The minimum number of employees (${a}) is larger than the maximum (${b}).` });
    }
    if (egnaBolag.length > EGNA_TAK) f.egna = text({ sv: `Högst ${EGNA_TAK} bolag per körning. Du har skrivit ${egnaBolag.length}.`, en: `At most ${EGNA_TAK} companies per run. You have entered ${egnaBolag.length}.` });
    return f;
  }

  function visaFel(f: Partial<Record<Falt, string>>) {
    setFel(f);
    if (f.min || f.max || f.egna || LISTFALT.some((k) => f[k])) setFilterOppet(true);
    window.setTimeout(() => {
      const forsta = [...(rot.current?.querySelectorAll<HTMLElement>("[data-falt]") ?? [])].find((el) => f[el.dataset.falt as Falt]);
      forsta?.querySelector<HTMLElement>("input, textarea, button")?.focus({ preventScroll: true });
      forsta?.scrollIntoView({ block: "center" });
    }, 30);
  }

  async function starta(e: React.FormEvent) {
    e.preventDefault();
    if (skickar || testgrans.slut) return;
    setAllmant(null);
    const lokala = kontrollera();
    if (Object.keys(lokala).length) {
      visaFel(lokala);
      return;
    }
    setFel({});
    setSkickar(true);
    const o = overskrivningar();
    try {
      const svar = await fetch("/api/snajp-support/leads/runs/batch", {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          limit: n,
          scope: omfattning,
          // Planen P6: ingen struktur skickas, produkten avgör upplägget. Utan produkt väljer Iris per bolag.
          ...(produkt ? { produkt_id: produkt } : {}),
          is_test: test,
          company_names: egnaBolag,
          ...(o ? { overrides: o } : {})
        })
      });
      const kropp = (await svar.json().catch(() => null)) as (Startsvar & { detail?: unknown; error?: string; kod?: string }) | null;
      if (!svar.ok) {
        // Testlägets spärrar (§ 2.4): gränsen per körning vid fältet, dagens tak överst. Läget läses om
        // i båda fallen, så att raden i dialogen och banderollen visar det backenden nu säger.
        const testkod = testlageKod(kropp?.detail);
        if (testkod) {
          lasOm();
          if (testkod === "testlage_max") {
            const grans = Number((kropp?.detail as { grans?: unknown } | undefined)?.grans) || maxAntal;
            visaFel({ antal: text({ sv: `I testläget ger en körning högst ${grans} leads. Beställ ${grans} eller färre.`, en: `In test mode a run gives at most ${grans} leads. Order ${grans} or fewer.` }) });
          } else {
            // Dagstaket (`tak` är namnet, talet står i `per_dygn`) och övriga koder: felkoder.ts egna texter.
            setAllmant(text(testlagetext(kropp?.detail) ?? TESTLAGE_TEXT));
          }
          return;
        }
        // En känd felkod (saknar_produkt, saknar_beskrivning) på kundens språk; serverns text är svensk.
        const kod = kundfelkod(kropp);
        if (kod) {
          setAllmant(text(kod));
          return;
        }
        const { falt, ovrigt } = serverfel(kropp?.detail);
        const proxy = kropp?.kod ? PROXYKODER[kropp.kod] : undefined;
        if (Object.keys(falt).length) visaFel(falt);
        setAllmant(ovrigt ?? (proxy ? text(proxy) : kropp?.error) ?? text({ sv: `Körningen startade inte (HTTP ${svar.status}). Försök igen.`, en: `The run did not start (HTTP ${svar.status}). Try again.` }));
        return;
      }
      const jobb = kropp?.jobs ?? [];
      if (!jobb.length) {
        setAllmant(text({ sv: "Körningen startade inte. Försök igen.", en: "The run did not start. Try again." }));
        return;
      }
      // En startad körning räknas mot testlägets tak: läs om läget (gör inget utanför testläget).
      lasOm();
      // `fase: soker`: ett sökjobb som vyn följer. Annars barnjobben direkt (äldre väg).
      startad(
        kropp?.fase === "soker"
          ? { jobbId: jobb[0].job_id, antal: egnaBolag.length ? Math.min(egnaBolag.length, n) : n, egna: egnaBolag.length > 0, scope: omfattning, produkt: valdProdukt?.namn ?? null }
          : { jobbId: jobb[0].job_id, antal: jobb.length, egna: true, scope: omfattning, produkt: valdProdukt?.namn ?? null, barn: jobb.map((j) => j.job_id) }
      );
    } catch {
      setAllmant(text({ sv: "Nätverksfel. Körningen startade inte. Försök igen.", en: "Network error. The run did not start. Try again." }));
    } finally {
      setSkickar(false);
    }
  }

  const status = (k: Falt) => (fel[k] ? { type: "error" as const, message: fel[k]! } : undefined);
  const antalFel = Object.values(fel).filter(Boolean).length;

  // Förhandsbeskedet: vad som händer när knappen trycks, i en mening (LK-013 innan start).
  const omf =
    omfattning === "research_and_draft"
      ? valdProdukt
        ? text({ sv: `research och utkast om ${valdProdukt.namn} i produktens upplägg`, en: `research and drafts about ${valdProdukt.namn} in the product's format` })
        : text({ sv: "research och utkast i varje produkts upplägg", en: "research and drafts in each product's format" })
      : text({ sv: "bara research, inga utkast", en: "research only, no drafts" });
  const malgrupp = overskrivningar()
    ? text({ sv: "med filtret nedan, bara för den här körningen", en: "with the filter below, for this run only" })
    : valdProdukt
      ? text({ sv: "i produktens målgrupp", en: "in the product's target group" })
      : text({ sv: "i den sparade målgruppen", en: "in the saved target group" });
  const besked = egnaBolag.length
    ? egnaBolag.length === 1
      ? text({ sv: `Iris researchar bolaget du skrivit in, ${omf}. Ingen sökning körs.`, en: `Iris researches the company you entered, ${omf}. No search runs.` })
      : text({ sv: `Iris researchar de ${Math.min(egnaBolag.length, antalOk ? n : egnaBolag.length)} första av bolagen du skrivit in, ${omf}. Ingen sökning körs.`, en: `Iris researches the first ${Math.min(egnaBolag.length, antalOk ? n : egnaBolag.length)} of the companies you entered, ${omf}. No search runs.` })
    : antalOk
      ? n === 1
        ? text({ sv: `Iris letar 1 leverbart lead ${malgrupp}, med ${omf}.`, en: `Iris looks for 1 deliverable lead ${malgrupp}, with ${omf}.` })
        : text({ sv: `Iris letar ${n} leverbara leads ${malgrupp}, med ${omf}.`, en: `Iris looks for ${n} deliverable leads ${malgrupp}, with ${omf}.` })
      : null;

  const listfalt = (k: IcpNyckel) => (
    <div key={k} data-falt={k}>
      <TextInput
        label={etik[k].label}
        description={LEDTEXT[k] ? text(LEDTEXT[k]!) : undefined}
        placeholder={etik[k].hint}
        value={listor[k]}
        onChange={(v) => {
          setListor((l) => ({ ...l, [k]: v }));
          if (fel[k]) setFel((f) => ({ ...f, [k]: undefined }));
        }}
        width="100%"
        isOptional
        status={status(k)}
      />
    </div>
  );

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && !skickar && stang()} purpose="form" width={640}>
      <Layout
        header={
          <DialogHeader
            title={test ? text({ sv: "Starta en testkörning", en: "Start a test run" }) : text({ sv: "Kör Iris", en: "Run Iris" })}
            subtitle={text({ sv: "Iris letar bolag, researchar dem och skriver utkast du granskar.", en: "Iris finds companies, researches them and writes drafts you review." })}
            onOpenChange={(o) => !o && !skickar && stang()}
          />
        }
        content={
          <LayoutContent>
            <form id="crm-kor-iris" ref={rot} onSubmit={(e) => void starta(e)} noValidate className="flex flex-col gap-6">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Körningen startade inte", en: "The run did not start" })} description={allmant} /> : null}
              {/* Statusregionen finns från början, så att skärmläsaren annonserar när den fylls. */}
              <div role="status" className="sr-only">
                {antalFel > 0
                  ? antalFel === 1
                    ? text({ sv: "Ett fält behöver rättas innan körningen kan starta.", en: "One field needs fixing before the run can start." })
                    : text({ sv: `${antalFel} fält behöver rättas innan körningen kan starta.`, en: `${antalFel} fields need fixing before the run can start.` })
                  : ""}
              </div>
              {impersonation ? (
                <Text color="secondary" type="supporting">
                  {text({ sv: "Du tittar som kunden. Körningen märks som test och syns som test i listan.", en: "You are viewing as the customer. The run is marked as a test and shows as a test in the list." })}
                </Text>
              ) : null}

              <fieldset className="crm-formgrupp">
                <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Körningen", en: "The run" })}</legend>
                <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
                  <div data-falt="antal" className="sm:col-start-1 sm:row-start-1">
                    <TextInput
                      label={text({ sv: "Antal leads", en: "Number of leads" })}
                      inputMode="numeric"
                      value={antal}
                      onChange={(v) => {
                        const siffror = v.replace(/[^\d]/g, "").slice(0, 3);
                        // I testläget går fältet inte över gränsen per körning.
                        setAntal(testgrans.aktiv && Number(siffror) > maxAntal ? String(maxAntal) : siffror);
                        if (fel.antal) setFel((f) => ({ ...f, antal: undefined }));
                      }}
                      width="100%"
                      isRequired
                      status={status("antal")}
                    />
                  </div>
                  {/* Förklaringen står under raden, så att de två fälten hamnar på samma höjd. */}
                  <p className="-mt-2 text-[0.8125rem] text-ink-muted sm:col-span-2 sm:row-start-2">
                    {testgrans.aktiv
                      ? text({ sv: `1 till ${maxAntal} i testläget. Räknar leverbara leads, inte bolag som prövas.`, en: `1 to ${maxAntal} in test mode. Counts deliverable leads, not companies tried.` })
                      : text({ sv: "1 till 200. Räknar leverbara leads, inte bolag som prövas.", en: "1 to 200. Counts deliverable leads, not companies tried." })}
                  </p>
                  <div data-falt="omfattning" className="sm:col-start-2 sm:row-start-1">
                    <Selector
                      label={text({ sv: "Omfattning", en: "Scope" })}
                      value={omfattning}
                      onChange={(v) => v && setOmfattning(v as Omfattning)}
                      options={[
                        { value: "research_and_draft", label: text({ sv: "Research och utkast", en: "Research and drafts" }), description: text({ sv: "Ett utkast till varje lead, att granska", en: "A draft for every lead, to review" }) },
                        { value: "research", label: text({ sv: "Bara research", en: "Research only" }), description: text({ sv: "Leads utan utkast", en: "Leads without drafts" }) }
                      ]}
                      width="100%"
                    />
                  </div>
                  {visaProduktval ? (
                    <div data-falt="produkt" className="sm:col-span-2">
                      {/* Planen P6: produkten bär målgruppen, erbjudandena och upplägget. */}
                      <Selector
                        label={text({ sv: "Produkt", en: "Product" })}
                        value={produkt || IRIS_VALJER}
                        onChange={(v) => v && setProdukt(v === IRIS_VALJER ? "" : v)}
                        options={[
                          { value: IRIS_VALJER, label: text({ sv: "Iris väljer för varje bolag", en: "Iris chooses for each company" }), description: text({ sv: "Den produkt som passar bolaget bäst, i den sparade målgruppen", en: "The product that fits the company best, in the saved target group" }) },
                          ...(produkter ?? []).map((p) => ({ value: p.id as string, label: p.namn, description: p.nytta || undefined }))
                        ]}
                        width="100%"
                      />
                    </div>
                  ) : null}
                </div>
              </fieldset>

              <div className="flex flex-col gap-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Text color="secondary" type="supporting">
                    {text({ sv: "Filtret gäller bara den här körningen och ändrar inte den sparade målgruppen.", en: "The filter applies to this run only and does not change the saved target group." })}
                  </Text>
                  <Button
                    variant={aktivaFilter ? "secondary" : "ghost"}
                    size="md"
                    icon={<Icon icon={ListFilter} size="sm" />}
                    label={filterOppet ? text({ sv: "Dölj filter", en: "Hide filters" }) : aktivaFilter ? text({ sv: `Filtrera ${aktivaFilter}`, en: `Filter ${aktivaFilter}` }) : text({ sv: "Filtrera", en: "Filter" })}
                    aria-expanded={filterOppet}
                    aria-controls="crm-kor-iris-filter"
                    onClick={() => setFilterOppet((v) => !v)}
                  />
                </div>
                {filterOppet ? (
                  <fieldset id="crm-kor-iris-filter" className="crm-formgrupp">
                    <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Filtrera körningen", en: "Filter the run" })}</legend>
                    <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
                      {LISTFALT.map(listfalt)}
                      <div data-falt="min">
                        <TextInput
                          label={text({ sv: "Anställda, minst", en: "Employees, at least" })}
                          inputMode="numeric"
                          value={min}
                          onChange={(v) => {
                            setMin(v);
                            if (fel.min) setFel((f) => ({ ...f, min: undefined }));
                          }}
                          width="100%"
                          isOptional
                          status={status("min")}
                        />
                      </div>
                      <div data-falt="max">
                        <TextInput
                          label={text({ sv: "Anställda, högst", en: "Employees, at most" })}
                          inputMode="numeric"
                          value={max}
                          onChange={(v) => {
                            setMax(v);
                            if (fel.max) setFel((f) => ({ ...f, max: undefined }));
                          }}
                          width="100%"
                          isOptional
                          status={status("max")}
                        />
                      </div>
                      <div data-falt="egna" className="sm:col-span-2">
                        <TextArea
                          label={text({ sv: "Egna bolag", en: "Own companies" })}
                          description={text({ sv: "Ett per rad, högst 50. Tomt: Iris letar själv.", en: "One per line, at most 50. Empty: Iris searches on its own." })}
                          placeholder={text({ sv: "Exempelbolaget AB", en: "Example Company Ltd" })}
                          rows={3}
                          value={egna}
                          onChange={(v) => {
                            setEgna(v);
                            if (fel.egna) setFel((f) => ({ ...f, egna: undefined }));
                          }}
                          width="100%"
                          isOptional
                          status={status("egna")}
                        />
                      </div>
                    </div>
                  </fieldset>
                ) : null}
              </div>

              {/* Testlägets rad står i samma sammanfattning, som en andra rad (taket nått: i stället för beskedet). */}
              {(besked && !testgrans.slut) || testgrans.aktiv ? (
                <div className="crm-kallkort flex flex-col gap-1.5 rounded-[12px] px-4 py-3 text-[0.875rem] leading-relaxed text-ink2" role="note">
                  {besked && !testgrans.slut ? <span className="block">{besked}</span> : null}
                  <Testlagesrad slag="iris" bas={bas} />
                </div>
              ) : null}
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" onClick={stang} isDisabled={skickar} />
              <Button
                type="submit"
                form="crm-kor-iris"
                variant="primary"
                label={test ? text({ sv: "Starta testkörning", en: "Start test run" }) : text({ sv: "Starta körningen", en: "Start the run" })}
                isLoading={skickar}
                isDisabled={testgrans.slut}
                tooltip={testgrans.slut ? taket(testgrans) : undefined}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
