"use client";

/**
 * Logg › Testkörningar (steg 5.16, AD-092, LK-134): starta Iris som test från adminytan.
 * Körningen startas med samma dialog som Kör Iris (KorIris med `test`), märks `is_test`,
 * räknas aldrig som kundvolym och rör inte arbetsytans sparade målgrupp. Den körs i den
 * arbetsyta admin står i: den egna, eller kundens under ett kundbesök.
 *
 * Förloppet och utfallet står här, där körningen startades: testkörningarna ur liggaren
 * (`GET /leads/korningar`), som läses om medan någon arbetar. Utfallet står kvar efter en
 * omladdning, eftersom det är backendens liggare. Raden öppnar körningens egen sida.
 *
 * Facit för beteendet: app/admin/testkorningar/page.tsx och components/admin/Testkorningar.tsx.
 * Snabbsöket (LeadsSnabbsok isTest) står som kortet Sök bolag bredvid Iris (Snabbsok.tsx),
 * i två kolumner på bred skärm som i dagens app.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import NextLink from "next/link";
import { FlaskConical, Play } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Snabbsok } from "@/components/crm/app/admin/logg/Snabbsok";
import { KorIris } from "@/components/crm/app/iris/KorIris";
import { Panelkort, Prick, useSkrivratt } from "@/components/crm/app/kit";
import { Kortfel, Radskelett, useTal } from "@/components/crm/app/oversiktdelar";
import { adress } from "@/lib/crm/adress";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { LAGE, arbetar, korningsTyp, lage, utfallText, type KorningsRad, type Startad } from "@/lib/crm/iris/korning";
import { useLocale } from "@/lib/i18n";

/** Var tredje sekund medan något arbetar, som Körningar. */
const PULS = 3000;
/** Körningarna som startats härifrån, så att de syns i listan medan de söker. */
const STARTADE = "snajp.crm.admin.testkorningar";

function lasStartade(): string[] {
  try {
    const v = JSON.parse(window.localStorage.getItem(STARTADE) ?? "[]") as unknown;
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string").slice(0, 30) : [];
  } catch {
    return [];
  }
}

function sparaStartade(ids: string[]) {
  try {
    window.localStorage.setItem(STARTADE, JSON.stringify(ids.slice(0, 30)));
  } catch {
    // Utan lagring syns körningen ändå så snart liggaren märkt den som test.
  }
}

export function TestkorningarFlik({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const tal = useTal();
  const { impersonation, workspaceName } = useDashboard();
  // Testkörningar märks test: under ett kundbesök får de köras, läsrollen startar inget.
  const skriv = useSkrivratt("test");
  const [rader, setRader] = useState<KorningsRad[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [startade, setStartade] = useState<string[]>([]);
  const [ny, setNy] = useState(false);
  const [besked, setBesked] = useState("");
  const nr = useRef(0);

  useEffect(() => setStartade(lasStartade()), []);

  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const s = await irisAnrop<{ korningar?: KorningsRad[] }>("/leads/korningar?limit=30");
      if (mitt !== nr.current) return;
      setRader(s?.korningar ?? []);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const tester = (rader ?? []).filter((r) => r.is_test || startade.includes(r.job_id));
  const nagotArbetar = tester.some(arbetar);
  useEffect(() => {
    if (!nagotArbetar) return;
    let aktiv = true;
    let timer = 0;
    const varv = async () => {
      if (document.visibilityState === "visible") await hamta();
      if (aktiv) timer = window.setTimeout(() => void varv(), PULS);
    };
    timer = window.setTimeout(() => void varv(), PULS);
    return () => {
      aktiv = false;
      window.clearTimeout(timer);
    };
  }, [nagotArbetar, hamta]);

  function startad(s: Startad) {
    setNy(false);
    const ids = [...new Set([s.jobbId, ...(s.barn ?? []), ...startade])];
    setStartade(ids);
    sparaStartade(ids);
    setBesked(text({ sv: "Testkörningen är startad. Förloppet står överst i listan.", en: "The test run has started. The progress is shown at the top of the list." }));
    void hamta();
  }

  const yta = impersonation
    ? text({ sv: `Körs i ${impersonation.namn}, kunden du besöker.`, en: `Runs in ${impersonation.namn}, the customer you are visiting.` })
    : text({ sv: `Körs i din egen arbetsyta${workspaceName ? `, ${workspaceName}` : ""}.`, en: `Runs in your own workspace${workspaceName ? `, ${workspaceName}` : ""}.` });

  return (
    <>
      <p className="max-w-[78ch] text-[0.875rem] leading-relaxed text-ink2">
        {text({
          sv: "Körningar startade härifrån märks som test och räknas aldrig som kundvolym i översikterna. Inställningarna gäller bara den enskilda körningen: arbetsytans sparade målgrupp rörs inte.",
          en: "Runs started from here are marked as test and never count as customer volume in the overviews. The settings apply to this run only: the workspace's saved target group is not touched."
        })}
      </p>

      {/* Två kolumner på bred skärm (Iris till vänster, Sök bolag till höger), staplade under xl, som i dagens app. */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2 xl:items-start">
      <Panelkort
        id="testkorningar-iris"
        titel={text({ sv: "Iris, leadsagenten", en: "Iris, the leads agent" })}
        hoger={
          <Button
            size="sm"
            variant="primary"
            icon={<Icon icon={Play} size="sm" />}
            label={text({ sv: "Starta testkörning", en: "Start test run" })}
            isDisabled={!skriv.far}
            tooltip={skriv.skal ?? undefined}
            onClick={() => setNy(true)}
          />
        }
        fot={`${yta} ${text({ sv: "Raden öppnar körningens sida med leads och tratt.", en: "The row opens the run's page with leads and funnel." })}`}
      >
        <div role="status" aria-live="polite" className="sr-only">
          {besked}
        </div>
        {fel && !rader ? (
          <Kortfel igen={() => void hamta()} />
        ) : !rader ? (
          <Radskelett antal={3} />
        ) : tester.length === 0 ? (
          <EmptyState
            isCompact
            icon={<Icon icon={FlaskConical} size="lg" color="secondary" />}
            title={text({ sv: "Inga testkörningar än.", en: "No test runs yet." })}
            description={text({ sv: "Starta en för att se att Iris letar, researchar och skriver utkast.", en: "Start one to see Iris search, research and write drafts." })}
          />
        ) : (
          <ul className="-mx-2 flex flex-col">
            {tester.map((r) => {
              const l = LAGE[lage(r)];
              const k = r.korning;
              return (
                <li key={r.job_id}>
                  <NextLink href={adress(bas, `leads/korningar/${encodeURIComponent(r.job_id)}`)} className="crm-synkrad flex min-h-11 items-start gap-3 rounded-[10px] px-2 py-2.5 no-underline">
                    <span className="mt-1.5">
                      <Prick ton={l.prick} pulserar={arbetar(r)} />
                    </span>
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="flex min-w-0 flex-wrap items-center gap-2">
                        <span className="truncate text-[0.875rem] font-semibold text-ink">{text(korningsTyp(r))}</span>
                        <Badge variant={l.badge} label={text(l.namn)} />
                      </span>
                      <span className="line-clamp-2 text-[0.8125rem] text-ink-muted">
                        {arbetar(r) && !k ? text({ sv: "Iris letar bolag som matchar målgruppen.", en: "Iris is looking for companies that match the target group." }) : utfallText(r, text)}
                      </span>
                      {k && arbetar(r) ? (
                        <span className="flex items-center gap-3">
                          <span className="min-w-0 flex-1">
                            <ProgressBar label={text({ sv: "Leads klara i testkörningen", en: "Leads done in the test run" })} isLabelHidden value={k.levererade} max={Math.max(k.mal, 1)} />
                          </span>
                          <span className="shrink-0 text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${tal(k.levererade)} av ${tal(k.mal)}`, en: `${tal(k.levererade)} of ${tal(k.mal)}` })}</span>
                        </span>
                      ) : null}
                    </span>
                    {r.created_at ? (
                      <span className="hidden shrink-0 whitespace-nowrap pt-0.5 text-right text-[0.8125rem] text-ink-muted sm:inline">
                        <Timestamp value={r.created_at} format="relative" />
                      </span>
                    ) : null}
                  </NextLink>
                </li>
              );
            })}
          </ul>
        )}
        {nagotArbetar ? <p className="mt-3 text-[0.8125rem] text-ink-muted">{text({ sv: "Följer förloppet, uppdateras var tredje sekund.", en: "Following the progress, updated every three seconds." })}</p> : null}
      </Panelkort>
      <Snabbsok yta={yta} />
      </div>

      <KorIris oppen={ny} stang={() => setNy(false)} startad={startad} test bas={bas} />
    </>
  );
}
