"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { BookOpen, CalendarClock, CalendarPlus, CalendarX2, Globe, Plus, SearchX, Tag, Upload } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Kolumnrubrik, Tabellskelett, Vyval, grannfokus, useMedel, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd } from "@/components/crm/app/installningar/Osparat";
import { ArtikelPanel, harGattUt } from "@/components/crm/app/installningar/kunskapsbas/ArtikelPanel";
import { NyArtikel } from "@/components/crm/app/installningar/kunskapsbas/NyArtikel";
import { Uppladdning, type Uppladdningsutfall } from "@/components/crm/app/installningar/kunskapsbas/Uppladdning";
import { Webbplatsforslag, useSkanning } from "@/components/crm/app/installningar/kunskapsbas/Webbplatsforslag";
import { KATEGORI, vard } from "@/components/settings/WebbplatsForslag";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel, dagtext } from "@/lib/crm/api";
import { kb, kbFeltext, type Artikel, type Sparsvar } from "@/lib/crm/foretaget";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-uppgiftstitel och .crm-tabellram, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Kunskapsbasen (steg 5.2, IN-030 till IN-037, SU-120 till SU-130): dokumenten
 * agenterna svarar ur. Facit för beteendet: components/settings/Kunskapsbas.tsx
 * (`KunskapsbasPanel`) och WebbplatsForslag.tsx.
 *
 * Sektionen har två flikar (`?flik=`), som Iris inställningar:
 * - Artiklar: listan i Bolags form (tabell på bred skärm, rader på telefon,
 *   räknefot, tomläge med väg vidare). En artikel öppnas i en panel från höger
 *   (`?artikel=<id>`) med hela texten och Ta bort. Ny artikel (dialog med
 *   fältfel) och Ladda upp filer (importguiden) står i sektionens huvud.
 * - Förslag: webbplatsskanningen och förslagen ur den (Webbplatsforslag.tsx).
 *   Läget hämtas här, så att antalet står i vyvalet och förloppet följs medan
 *   man står på Artiklar.
 *
 * Det som inte finns: att ändra en artikel. Backenden har bara lägg till och ta
 * bort (`POST /kb`, `DELETE /kb/{id}`).
 */

type Flik = "artiklar" | "forslag";

const UPPLADDNING_NYCKEL = "snajp.crm.kb.uppladdning";

function lasUppladdning(nyckel: string): Uppladdningsutfall | null {
  try {
    const ra = window.localStorage.getItem(nyckel);
    return ra ? (JSON.parse(ra) as Uppladdningsutfall) : null;
  } catch {
    return null;
  }
}

function sparaUppladdning(nyckel: string, ut: Uppladdningsutfall) {
  try {
    window.localStorage.setItem(nyckel, JSON.stringify(ut));
  } catch {
    // Utan lagring står utfallet kvar tills sidan laddas om.
  }
}

export function KunskapsbasSektion() {
  return (
    <OsparatSkydd>
      <Innehall />
    </OsparatSkydd>
  );
}

function Innehall() {
  const { text, locale } = useLocale();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const medel = useMedel();
  const skriv = useSkrivratt("stangt");
  const { impersonation, workspaceName } = useDashboard();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [artiklar, setArtiklar] = useState<Artikel[] | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [sok, setSok] = useState("");
  const [dialog, setDialog] = useState<"ny" | "ladda" | "senaste" | null>(null);
  const [tasBort, setTasBort] = useState<Artikel | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);
  const uppladdningsnyckel = `${UPPLADDNING_NYCKEL}:${impersonation?.slug ?? workspaceName ?? ""}`;
  const [senaste, setSenaste] = useState<Uppladdningsutfall | null>(null);
  useEffect(() => setSenaste(lasUppladdning(uppladdningsnyckel)), [uppladdningsnyckel]);

  const { lage: skanning, fel: skanningsfel, ladda: laddaSkanning } = useSkanning();

  const flik: Flik = params?.get("flik") === "forslag" ? "forslag" : "artiklar";
  const artikelId = params?.get("artikel") ?? null;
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
    setLaddfel(null);
    try {
      const svar = await kb.lista();
      // Nyast först: det man just lagt till står överst.
      setArtiklar([...(svar.articles ?? [])].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")));
    } catch (orsak) {
      setLaddfel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const oppen = useMemo(() => (artikelId ? (artiklar?.find((a) => a.id === artikelId) ?? null) : null), [artikelId, artiklar]);

  const fraga = sok.trim().toLocaleLowerCase(locale === "sv" ? "sv-SE" : "en-GB");
  const rader = useMemo(
    () => (artiklar ?? []).filter((a) => !fraga || a.title.toLocaleLowerCase().includes(fraga) || a.content.toLocaleLowerCase().includes(fraga)),
    [artiklar, fraga]
  );
  const exempel = (artiklar ?? []).filter((a) => a.is_placeholder).length;
  const harKalla = rader.some((a) => a.source_url);
  const harSlutdag = rader.some((a) => a.giltig_till);
  const antalForslag = skanning?.forslag.length ?? 0;

  function sparad(svar: Sparsvar, titel: string) {
    const utan = svar.utan_vektor ?? 0;
    setBesked({
      text: utan
        ? {
            sv: `${titel} är sparad, utan sökvektor. Agenterna hittar den på orden i stället för på innebörden.`,
            en: `${titel} is saved, without a search vector. The agents find it by its words instead of its meaning.`
          }
        : { sv: `${titel} är sparad. Agenterna svarar ur den från nästa fråga.`, en: `${titel} is saved. The agents answer from it from the next question.` },
      fel: false
    });
    void hamta();
  }

  /** Raden lämnar listan: panelen stängs och fokus går till grannraden, sökfältet eller tomlägets första knapp. */
  function lamna(a: Artikel) {
    const kvar = (artiklar?.length ?? 0) - 1;
    const fokusVidare = grannfokus(document.querySelector(`[data-kb-artikel="${CSS.escape(a.id)}"]`), "button", kvar > 0 ? ".crm-sokfalt input, input.crm-sokfalt" : "#kb-tomt button");
    setArtiklar((x) => (x ? x.filter((r) => r.id !== a.id) : x));
    setTasBort(null);
    if (artikelId === a.id) satt({ artikel: null });
    fokusVidare();
  }

  async function taBort() {
    const a = tasBort;
    if (!a || !skriv.far) return;
    setTarBort(true);
    try {
      await kb.taBort(a.id);
      lamna(a);
      setBesked({ text: { sv: `${a.title} är borttagen ur kunskapsbasen.`, en: `${a.title} has been removed from the knowledge base.` }, fel: false });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        // Redan borttagen (i portalen eller en annan flik): raden lämnar listan, och listan hämtas om.
        lamna(a);
        setBesked({
          text: { sv: `${a.title} fanns inte längre i kunskapsbasen och är borttagen ur listan.`, en: `${a.title} was no longer in the knowledge base and has been removed from the list.` },
          fel: false
        });
        void hamta();
        return;
      }
      setTasBort(null);
      setBesked({ text: { sv: `${a.title} togs inte bort: ${kbFeltext(orsak).sv}`, en: `${a.title} was not removed: ${kbFeltext(orsak).en}` }, fel: true });
    } finally {
      setTarBort(false);
    }
  }

  const titelcell = (a: Artikel) => (
    <span className="flex min-w-0 flex-col gap-0.5 py-1">
      <span className="flex min-w-0 items-center gap-2">
        <button type="button" data-kb-artikel={a.id} className="crm-uppgiftstitel min-w-0 truncate text-left text-[0.875rem] font-semibold text-ink" title={text({ sv: "Visa artikeln", en: "Show the article" })} onClick={() => satt({ artikel: a.id })}>
          {a.title}
        </button>
        {a.is_placeholder ? (
          <span className="shrink-0">
            <Badge variant="yellow" label={text({ sv: "Exempel", en: "Example" })} />
          </span>
        ) : null}
      </span>
      <span className="truncate text-[0.8125rem] text-ink-muted">{a.content}</span>
    </span>
  );

  const kolumner: TableColumn<Artikel>[] = [
    { key: "title", header: <Kolumnrubrik ikon={BookOpen}>{text({ sv: "Artikel", en: "Article" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 220 }), renderCell: titelcell },
    {
      key: "category",
      header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Kategori", en: "Category" })}</Kolumnrubrik>,
      width: pixel(204),
      renderCell: (a) => (a.category && KATEGORI[a.category] ? <Badge variant="neutral" label={text(KATEGORI[a.category])} /> : null)
    },
    ...(harKalla
      ? [
          {
            key: "source_url",
            header: <Kolumnrubrik ikon={Globe}>{text({ sv: "Källa", en: "Source" })}</Kolumnrubrik>,
            width: pixel(160),
            renderCell: (a: Artikel) => (a.source_url ? <span className="block truncate text-ink2">{vard(a.source_url)}</span> : null)
          }
        ]
      : []),
    ...(harSlutdag
      ? [
          {
            key: "giltig_till",
            header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Gäller till", en: "Valid until" })}</Kolumnrubrik>,
            width: pixel(112),
            renderCell: (a: Artikel) =>
              a.giltig_till ? (
                harGattUt(a) ? (
                  <span className="inline-flex items-center gap-1.5 tabular-nums text-danger" title={text({ sv: "Har slutat gälla. Agenterna svarar inte längre ur den.", en: "No longer valid. The agents no longer answer from it." })}>
                    <Icon icon={CalendarX2} size="xsm" color="inherit" />
                    {dagtext(a.giltig_till.slice(0, 10), locale, true)}
                    <span className="sr-only">{text({ sv: ", har slutat gälla", en: ", no longer valid" })}</span>
                  </span>
                ) : (
                  <span className="tabular-nums text-ink2">{dagtext(a.giltig_till.slice(0, 10), locale, true)}</span>
                )
              ) : null
          }
        ]
      : []),
    {
      key: "created_at",
      header: <Kolumnrubrik ikon={CalendarPlus}>{text({ sv: "Tillagd", en: "Added" })}</Kolumnrubrik>,
      width: pixel(152),
      renderCell: (a) => (a.created_at ? <span className="text-ink2"><Timestamp value={a.created_at} format="relative" /></span> : null)
    }
  ];

  const laddaUpp = (
    <Button
      variant="secondary"
      label={text({ sv: "Ladda upp filer", en: "Upload files" })}
      icon={<Icon icon={Upload} size="sm" />}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
      onClick={() => setDialog("ladda")}
    />
  );
  const nyArtikel = (
    <Button
      variant="primary"
      label={text({ sv: "Ny artikel", en: "New article" })}
      icon={<Icon icon={Plus} size="sm" />}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
      onClick={() => setDialog("ny")}
    />
  );

  const flikar: { v: Flik; namn: string; antal?: string }[] = [
    { v: "artiklar", namn: text({ sv: "Artiklar", en: "Articles" }), antal: artiklar ? tal(artiklar.length) : undefined },
    { v: "forslag", namn: text({ sv: "Förslag", en: "Suggestions" }), antal: antalForslag ? tal(antalForslag) : undefined }
  ];
  const byt = (ny: Flik) => satt({ flik: ny === "artiklar" ? null : ny, artikel: null });

  const vyrad = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      {smal ? (
        <Selector
          label={text({ sv: "Visa", en: "Show" })}
          isLabelHidden
          variant="secondary"
          size="md"
          value={flik}
          onChange={(v) => v && byt(v as Flik)}
          options={flikar.map((f) => ({ value: f.v, label: f.antal ? `${f.namn} (${f.antal})` : f.namn }))}
        />
      ) : (
        <Vyval value={flik} onChange={byt} label={text({ sv: "Visa", en: "Show" })} val={flikar} />
      )}
      {flik === "artiklar" && artiklar && artiklar.length > 0 ? (
        <div className="min-w-0 flex-1 sm:w-[260px] sm:flex-none">
          <TextInput
            type="search"
            label={text({ sv: "Sök i kunskapsbasen", en: "Search the knowledge base" })}
            isLabelHidden
            placeholder={smal ? text({ sv: "Sök", en: "Search" }) : text({ sv: "Sök rubrik eller text", en: "Search title or text" })}
            startIcon="search"
            hasClear
            value={sok}
            onChange={(v) => setSok(v)}
            width="100%"
            controlClassName="crm-sokfalt"
          />
        </div>
      ) : null}
    </div>
  );

  const fot = (
    <div className="crm-raknefot">
      <span>
        {fraga ? (
          <>
            <span className="crm-raknefot-etikett">{text({ sv: "Visar ", en: "Showing " })}</span>
            <span className="crm-raknefot-tal">{tal(rader.length)}</span>
            <span className="crm-raknefot-etikett">{text({ sv: " av ", en: " of " })}</span>
            <span className="crm-raknefot-tal">{tal(artiklar?.length ?? 0)}</span>
          </>
        ) : (
          <>
            <span className="crm-raknefot-tal">{tal(artiklar?.length ?? 0)}</span>
            <span className="crm-raknefot-etikett">{artiklar?.length === 1 ? text({ sv: " artikel", en: " article" }) : text({ sv: " artiklar", en: " articles" })}</span>
          </>
        )}
        {exempel ? (
          <span className="crm-raknefot-etikett">
            {exempel === 1 ? text({ sv: ", 1 är exempel", en: ", 1 is an example" }) : text({ sv: `, ${tal(exempel)} är exempel`, en: `, ${tal(exempel)} are examples` })}
          </span>
        ) : null}
      </span>
      <span className="crm-raknefot-etikett">
        {text({
          sv: "Agenterna svarar ur artiklarna. Hittar supportagenten inget i ärendets kategori eskalerar den i stället för att gissa.",
          en: "The agents answer from the articles. If the support agent finds nothing in the case's category, it escalates instead of guessing."
        })}
      </span>
      {senaste ? (
        <button type="button" className="crm-raknefot-etikett py-2 underline decoration-dotted underline-offset-4 hover:decoration-solid sm:py-0" onClick={() => setDialog("senaste")}>
          {text({ sv: "Senaste uppladdningen: ", en: "Latest upload: " })}
          <span className="crm-raknefot-tal">{tal(senaste.sparade)}</span>
          {senaste.sparade === 1 ? text({ sv: " sparad", en: " saved" }) : text({ sv: " sparade", en: " saved" })}
          {senaste.hoppade.length + senaste.ejSparade.length > 0 ? (
            <>
              {", "}
              <span className="crm-raknefot-tal">{tal(senaste.hoppade.length + senaste.ejSparade.length)}</span>
              {text({ sv: " inte", en: " not" })}
            </>
          ) : null}
        </button>
      ) : null}
    </div>
  );

  const tomt = fraga ? (
    <EmptyState
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={text({ sv: `Ingen artikel matchar ”${sok.trim()}”`, en: `No article matches “${sok.trim()}”` })}
      description={text({ sv: "Sökningen gäller rubrikerna och texterna i kunskapsbasen.", en: "The search covers the titles and texts in the knowledge base." })}
    />
  ) : (
    <EmptyState
      icon={<Icon icon={BookOpen} size="lg" color="secondary" />}
      title={text({ sv: "Kunskapsbasen är tom", en: "The knowledge base is empty" })}
      description={text({
        sv: "Agenterna svarar ur artiklarna här. Utan dem eskalerar supportagenten frågorna i stället för att gissa. Börja med er webbplats, ladda upp textfiler eller skriv en artikel.",
        en: "The agents answer from the articles here. Without them the support agent escalates questions instead of guessing. Start with your website, upload text files or write an article."
      })}
      actions={
        <HStack gap={2} wrap="wrap" justify="center">
          <Button variant="secondary" label={text({ sv: "Läs in webbplatsen", en: "Read the website" })} icon={<Icon icon={Globe} size="sm" />} onClick={() => byt("forslag")} />
          {laddaUpp}
          {nyArtikel}
        </HStack>
      }
    />
  );

  const artikelvy = laddfel && !artiklar ? (
    <div className="pt-2">
      <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
    </div>
  ) : !artiklar ? (
    <div className="crm-tabellram mt-2">
      <Tabellskelett rader={6} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar kunskapsbasen", en: "Loading the knowledge base" })} />
    </div>
  ) : rader.length === 0 ? (
    <div id="kb-tomt" className="py-10">
      {tomt}
    </div>
  ) : smal ? (
    <div className="crm-tabellram mt-2">
      <List hasDividers density="balanced" edge="padded">
        {rader.map((a) => (
          <ListItem
            key={a.id}
            label={
              <span data-kb-artikel={a.id} className="font-semibold text-ink">
                {a.title}
              </span>
            }
            description={[a.category && KATEGORI[a.category] ? text(KATEGORI[a.category]) : null, a.is_placeholder ? text({ sv: "Exempel", en: "Example" }) : null, harGattUt(a) ? text({ sv: "Har slutat gälla", en: "No longer valid" }) : null].filter(Boolean).join(" · ") || undefined}
            onClick={() => satt({ artikel: a.id })}
          />
        ))}
      </List>
      {fot}
    </div>
  ) : (
    <div className="crm-tabellram mt-2">
      <div className="crm-tabell crm-tabell-utan-val">
        <Table<Artikel> data={rader} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
        {fot}
      </div>
    </div>
  );

  return (
    <Sektion
      atgarder={
        <>
          {medel && !smal ? null : laddaUpp}
          {medel && !smal ? (
            <Button
              variant="secondary"
              label={text({ sv: "Ladda upp", en: "Upload" })}
              aria-label={text({ sv: "Ladda upp filer", en: "Upload files" })}
              icon={<Icon icon={Upload} size="sm" />}
              isDisabled={!skriv.far}
              tooltip={skriv.skal ?? undefined}
              onClick={() => setDialog("ladda")}
            />
          ) : null}
          {nyArtikel}
        </>
      }
      vyrad={vyrad}
    >
      {/* Utfallen av det man gjort i listan, i en region som finns hela tiden och bara byter text. */}
      <p role="status" className={besked ? `pb-1 pt-2 text-[0.8125rem] leading-5 ${besked.fel ? "text-danger" : "text-ink-muted"}` : "sr-only"}>
        {besked ? text(besked.text) : ""}
      </p>
      {flik === "artiklar" ? (
        artikelvy
      ) : (
        <Webbplatsforslag skanning={skanning} skanningsfel={skanningsfel} laddaOm={laddaSkanning} skriv={skriv} tillagt={() => void hamta()} />
      )}

      <ArtikelPanel artikel={oppen} stang={() => satt({ artikel: null })} taBort={(a) => setTasBort(a)} skriv={skriv} />
      <NyArtikel oppen={dialog === "ny"} stang={() => setDialog(null)} sparad={sparad} skriv={skriv} />
      <Uppladdning
        oppen={dialog === "ladda" || dialog === "senaste"}
        visa={dialog === "senaste" ? senaste : null}
        stang={() => setDialog(null)}
        skriv={skriv}
        klar={(ut) => {
          sparaUppladdning(uppladdningsnyckel, ut);
          setSenaste(ut);
          if (ut.sparade > 0) void hamta();
          setBesked({
            text:
              ut.sparade === 0
                ? { sv: "Ingen av filerna sparades. Kvittot står under Senaste uppladdningen.", en: "None of the files was saved. The receipt is under Latest upload." }
                : ut.sparade === 1
                  ? { sv: "1 artikel är sparad ur filerna.", en: "1 article has been saved from the files." }
                  : { sv: `${ut.sparade} artiklar är sparade ur filerna.`, en: `${ut.sparade} articles have been saved from the files.` },
            fel: ut.sparade === 0
          });
        }}
      />
      <Bekraftelse
        oppen={tasBort != null}
        titel={text({ sv: "Ta bort artikeln?", en: "Delete the article?" })}
        poster={tasBort ? [{ id: tasBort.id, namn: tasBort.title, under: tasBort.category && KATEGORI[tasBort.category] ? text(KATEGORI[tasBort.category]) : null }] : []}
        forklaring={text({
          sv: "Artikeln tas bort ur kunskapsbasen, och agenterna slutar svara ur den från nästa fråga. Det går inte att ångra.",
          en: "The article is removed from the knowledge base, and the agents stop answering from it from the next question. It cannot be undone."
        })}
        handling={text({ sv: "Ta bort artikeln", en: "Delete the article" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void taBort()}
        stang={() => setTasBort(null)}
      />
    </Sektion>
  );
}
