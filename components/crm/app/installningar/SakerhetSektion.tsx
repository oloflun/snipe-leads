"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Clock, Eye, FileClock, User } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Kolumnrubrik, Panelkort, Tabellskelett, useSmal } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Skalrad, useKontolage } from "@/components/crm/app/installningar/Kontodelar";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { CrmFel } from "@/lib/crm/api";
import { installningsAnrop } from "@/lib/crm/iris/installningar";
import {
  PERIODER,
  SKAL,
  aktorText,
  atkomstlage,
  betydelse,
  kanalText,
  lageText,
  sakerhetsratt,
  tidText,
  vadText,
  type Atkomstrad,
  type Dagar,
  type Supportatkomst
} from "@/lib/crm/sakerhet";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Säkerhet (planen P10, steg 7): supportåtkomsten och kundens åtkomstlogg.
 *
 * Supportåtkomsten: kunden avgör om Snajps personal får öppna arbetsytan, och
 * hur länge (1, 7 eller 30 dagar, eller stängt). Alla i arbetsytan utom
 * läsrollen ändrar (proxyn nekar läsrollens skrivning; P11 gör det till ägare och admin). Under ett kundbesök står
 * knapparna avstängda med skälet: servern nekar ändå (snajp-support/app/api/
 * sakerhet.py), och Snajp ska inte kunna ge sig själv åtkomst. Om valet styr
 * något i dag avgörs av flaggan SUPPORTATKOMST_KRAVS; svaret bär `kravs`, och
 * texten säger rakt ut när tillståndet inte krävs ännu (INV-SEC-018).
 *
 * Åtkomstloggen: varje gång Snajps personal läst eller ändrat något hos kunden.
 * När, vem (bara "Snajp support" eller "Snajps system", aldrig ett namn), vad
 * och var (ruttens mall, aldrig ett id). Senaste 100 raderna. Supportagentens
 * besök (planen 2026-12-13, uppgift 2.6) står som en rad per ärende, med
 * ärendets nummer.
 */
export function SakerhetSektion() {
  return (
    <Sektion>
      <div className="grid grid-cols-1 gap-4 pt-2">
        <Supportatkomstpanel />
        <Atkomstloggpanel />
      </div>
    </Sektion>
  );
}

function felbesked(orsak: unknown): Localized {
  if (orsak instanceof CrmFel) return orsak.text;
  return { sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." };
}

function Supportatkomstpanel() {
  const { text, locale } = useLocale();
  const r = sakerhetsratt(useKontolage());
  const [lage, setLage] = useState<Supportatkomst | null>(null);
  const [hamtfel, setHamtfel] = useState<unknown>(null);
  const [sparar, setSparar] = useState<Dagar | null>(null);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);

  const hamta = useCallback(async () => {
    setHamtfel(null);
    try {
      setLage(await installningsAnrop<Supportatkomst>("/sakerhet/supportatkomst"));
    } catch (orsak) {
      setHamtfel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  async function valj(dagar: Dagar) {
    if (!r.far || sparar !== null) return;
    setSparar(dagar);
    setUtfall(null);
    try {
      const nytt = await installningsAnrop<Supportatkomst>("/sakerhet/supportatkomst", { method: "PUT", body: JSON.stringify({ dagar }) });
      // Inget besked med tiden bredvid knapparna: rubriken ovan säger den redan
      // (bildfynd B2). Märket och rubriken byts när svaret kommer.
      setLage(nytt);
    } catch (orsak) {
      setUtfall({ text: felbesked(orsak), fel: true });
    } finally {
      setSparar(null);
    }
  }

  const titel = text({ sv: "Supportåtkomst", en: "Support access" });

  if (hamtfel) {
    return <Felruta fel={hamtfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />;
  }

  if (!lage) {
    return (
      <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar supportåtkomsten", en: "Loading the support access" })}>
        <Panelkort titel={titel}>
          <div className="flex flex-col gap-3">
            <Skeleton width="38%" height={14} radius="rounded" index={0} />
            <Skeleton width="72%" height={12} radius="rounded" index={1} />
            <Skeleton width="56%" height={12} radius="rounded" index={2} />
          </div>
        </Panelkort>
      </div>
    );
  }

  const l = atkomstlage(lage);
  const skal = r.skal ? text(SKAL[r.skal]) : null;

  return (
    <Panelkort
      titel={titel}
      // Märket bara när åtkomsten är öppen: stängd står redan i rubrikraden.
      hoger={l === "oppen" ? <Badge variant="green" label={text({ sv: "Öppen", en: "Open" })} /> : undefined}
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <p className="text-[0.9375rem] font-semibold leading-6 text-ink">{text(lageText(lage, locale))}</p>
          <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">{text(betydelse(lage))}</p>
        </div>
        <Skalrad skal={skal} />
        <Utfallsrad utfall={utfall}>
          <div className="flex flex-wrap gap-2" role="group" aria-label={text({ sv: "Öppna supportåtkomsten", en: "Open the support access" })}>
            {PERIODER.map((p) => (
              <Button
                key={p.dagar}
                variant="secondary"
                size="sm"
                label={text(p.namn)}
                tooltip={skal ?? text({ sv: `Öppna för ${p.namn.sv}`, en: `Open for ${p.namn.en}` })}
                isLoading={sparar === p.dagar}
                isDisabled={!r.far || (sparar !== null && sparar !== p.dagar)}
                onClick={() => void valj(p.dagar)}
              />
            ))}
            <Button
              variant="ghost"
              size="sm"
              label={text({ sv: "Stäng", en: "Close" })}
              tooltip={skal ?? (l !== "oppen" ? text({ sv: "Åtkomsten är redan stängd.", en: "The access is already closed." }) : undefined)}
              isLoading={sparar === 0}
              isDisabled={!r.far || l !== "oppen" || (sparar !== null && sparar !== 0)}
              onClick={() => void valj(0)}
            />
          </div>
        </Utfallsrad>
      </div>
    </Panelkort>
  );
}

function Atkomstloggpanel() {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const [rader, setRader] = useState<Atkomstrad[] | null>(null);
  const [hamtfel, setHamtfel] = useState<unknown>(null);

  const hamta = useCallback(async () => {
    setHamtfel(null);
    try {
      const svar = await installningsAnrop<{ rader: Atkomstrad[] }>("/sakerhet/atkomstlogg?limit=100");
      setRader(svar?.rader ?? []);
    } catch (orsak) {
      setHamtfel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const titel = text({ sv: "Åtkomstlogg", en: "Access log" });
  // Supportagenten nämns bara när loggen bär ett av dess besök: med GRANSKARE_PA av ser
  // kunden samma text som i dag.
  const medAgenten = rader?.some((r) => r.kanal === "granskare") === true;
  const fot = medAgenten
    ? text({
        sv: "Varje gång Snajps personal läst eller ändrat något hos er, och en rad per ärende där Snajps supportagent tittat på er sida. Senaste 100. Loggen visar vad, aldrig innehållet och aldrig vem hos Snajp.",
        en: "Every time Snajp staff read or changed something of yours, and one row per ticket where Snajp's support agent looked at your page. Latest 100. The log shows what, never the content and never who at Snajp."
      })
    : text({
        sv: "Varje gång Snajps personal läst eller ändrat något hos er, senaste 100. Loggen visar vad, aldrig innehållet och aldrig vem hos Snajp.",
        en: "Every time Snajp staff read or changed something of yours, latest 100. The log shows what, never the content and never who at Snajp."
      });
  const vad = (r: Atkomstrad) => text(vadText(r));

  const kolumner: TableColumn<Atkomstrad & { id: string }>[] = [
    {
      key: "nar",
      header: <Kolumnrubrik ikon={Clock}>{text({ sv: "När", en: "When" })}</Kolumnrubrik>,
      width: pixel(150),
      renderCell: (r) => <span className="tabular-nums text-ink2">{tidText(r.nar, locale)}</span>
    },
    {
      key: "aktor",
      header: <Kolumnrubrik ikon={User}>{text({ sv: "Vem", en: "Who" })}</Kolumnrubrik>,
      width: pixel(150),
      renderCell: (r) => <span className="text-ink">{text(aktorText(r))}</span>
    },
    {
      key: "atgard",
      header: <Kolumnrubrik ikon={Eye}>{text({ sv: "Vad", en: "What" })}</Kolumnrubrik>,
      width: proportional(2, { minWidth: 200 }),
      renderCell: (r) => (
        <span className="flex min-w-0 flex-col">
          <span className="truncate text-ink">{vad(r)}</span>
          <span className="truncate text-[0.75rem] text-ink-muted">{text(kanalText(r))}</span>
        </span>
      )
    },
    // Ingen kolumn för sökvägen (bildfynd B1, granskningen 2026-12-06): "Vad" säger
    // det kunden behöver, och backendens adresser är inget kunden kan läsa.
  ];

  let innehall: ReactNode;
  if (hamtfel) {
    innehall = <Felruta fel={hamtfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />;
  } else if (!rader) {
    innehall = <Tabellskelett rader={3} kolumner={smal ? 2 : 3} markering={false} label={text({ sv: "Hämtar åtkomstloggen", en: "Loading the access log" })} />;
  } else if (rader.length === 0) {
    innehall = (
      <div className="py-6">
        <EmptyState
          icon={<Icon icon={FileClock} size="lg" color="secondary" />}
          title={text({ sv: "Ingen har varit här", en: "Nobody has been here" })}
          description={text({
            sv: "Snajps personal har inte läst eller ändrat något hos er. Gör de det står det här.",
            en: "Snajp staff have not read or changed anything of yours. If they do, it is listed here."
          })}
        />
      </div>
    );
  } else if (smal) {
    innehall = (
      <div className="-mx-2">
        <List hasDividers density="balanced">
          {rader.map((r, i) => (
            <ListItem key={i} label={vad(r)} description={`${tidText(r.nar, locale)} · ${text(aktorText(r))} · ${text(kanalText(r))}`} />
          ))}
        </List>
      </div>
    );
  } else {
    innehall = (
      <div className="-mx-2">
        <Table<Atkomstrad & { id: string }>
          data={rader.map((r, i) => ({ ...r, id: String(i) }))}
          columns={kolumner}
          idKey="id"
          density="balanced"
          dividers="rows"
        />
      </div>
    );
  }

  return (
    <Panelkort titel={titel} fot={fot}>
      {innehall}
    </Panelkort>
  );
}
