"use client";

/**
 * Logg › Testkörningar › Sök bolag (AD-092, FLIKJAMFORELSE-2026-12-03 punkt 3): dagens
 * snabbsök (`components/leads/LeadsSnabbsok.tsx` med `isTest`) som ett kort bredvid Iris.
 * Dagens komponent är facit för beteendet, logiken står i `lib/crm/adminloggsnabbsok.ts`:
 * en rad, `POST /leads/runs/batch` med `scope: "sok"` (en sökning, inga researchjobb,
 * inga utkast) och `is_test`, och `GET /leads/jobb/{id}` tills jobbet är klart. Båda går
 * genom `/api/snajp-support`, som bär kundens nyckel och märker kundbesök som test.
 *
 * Förloppet står i kortet medan sökningen pågår, och utfallet står kvar efter en
 * omladdning: jobbet sparas i webbläsaren och läses om ur backenden (som har det en timme),
 * bara i den arbetsyta det startades i.
 *
 * Svaret bär bolagsnivå och kontaktväg, inget ur webbplatsbedömningen. Adminytan är bara
 * för plattformsadmin (grinden i `app/(app)/admin/layout.tsx`).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { Search, SearchX } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Lankpiller, Panelkort, Prick, useSkrivratt } from "@/components/crm/app/kit";
import {
  BORTA,
  FOR_LANG,
  SNABBSOK_FORSOK,
  SNABBSOK_MAXTECKEN,
  kontaktetikett,
  lasSparad,
  startkropp,
  tolkaJobb,
  tolkaStart,
  traffText,
  utanKontaktText,
  vantetid,
  type SnabbLead
} from "@/lib/crm/adminloggsnabbsok";
import { useLocale, type Localized } from "@/lib/i18n";

/** Den senaste sökningen, så att utfallet står kvar efter en omladdning. */
const SPARAD = "snajp.crm.admin.snabbsok";

type Lage = { lage: "vila" } | { lage: "soker" } | { lage: "klar"; leads: SnabbLead[]; utanKontakt: number } | { lage: "fel"; fel: Localized };

/** Ett fel som inte kom från servern: nätverket (fetch kastar TypeError) eller något oväntat. */
function okantFel(e: unknown): Localized {
  if (e instanceof TypeError) return { sv: "Kunde inte nå servern. Kontrollera din uppkoppling och försök igen.", en: "Could not reach the server. Check your connection and try again." };
  const m = e instanceof Error && e.message ? e.message : null;
  return m ? { sv: m, en: m } : { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." };
}

function spara(varde: string | null) {
  try {
    if (varde) window.localStorage.setItem(SPARAD, varde);
    else window.localStorage.removeItem(SPARAD);
  } catch {
    // Utan lagring står utfallet kvar tills sidan laddas om.
  }
}

export function Snabbsok({ yta }: Readonly<{ yta: string }>) {
  const { text } = useLocale();
  const { impersonation } = useDashboard();
  // Sökningen märks test: under ett kundbesök får den köras, läsrollen startar inget.
  const skriv = useSkrivratt("test");
  const ytaNyckel = impersonation?.slug ?? "egen";
  const [fraga, setFraga] = useState("");
  const [lage, setLage] = useState<Lage>({ lage: "vila" });
  // Varje sökning (och varje ny visning av kortet) får ett nummer; en äldre hämtning slutar tyst.
  const nr = useRef(0);

  const polla = useCallback(async (jobbId: string, mitt: number, levande: boolean) => {
    try {
      for (let forsok = 0; forsok < SNABBSOK_FORSOK; forsok += 1) {
        await new Promise((r) => setTimeout(r, vantetid(forsok)));
        if (mitt !== nr.current) return;
        const svar = await fetch(`/api/snajp-support/leads/jobb/${encodeURIComponent(jobbId)}`, { cache: "no-store" });
        const kropp: unknown = await svar.json().catch(() => null);
        if (mitt !== nr.current) return;
        const j = tolkaJobb(svar.status, kropp);
        if (j.lage === "pagar") continue;
        if (j.lage === "klar") {
          setLage({ lage: "klar", leads: j.resultat.prospects ?? [], utanKontakt: j.resultat.utan_kontakt ?? 0 });
          // Bolagsregistret lyssnar på samma händelse som efter en körning: de nya raderna finns där också.
          if (levande) window.dispatchEvent(new Event("snipra:leads-korning-klar"));
          return;
        }
        if (j.lage === "borta") {
          spara(null);
          // En sparad sökning som backenden städat bort är ingen nyhet: kortet står tomt igen.
          setLage(levande ? { lage: "fel", fel: BORTA } : { lage: "vila" });
          return;
        }
        setLage({ lage: "fel", fel: j.fel });
        return;
      }
      setLage({ lage: "fel", fel: FOR_LANG });
    } catch (e) {
      if (mitt === nr.current) setLage({ lage: "fel", fel: okantFel(e) });
    }
  }, []);

  // Den sparade sökningen i den här arbetsytan läses om när kortet visas.
  useEffect(() => {
    let radata: string | null = null;
    try {
      radata = window.localStorage.getItem(SPARAD);
    } catch {
      radata = null;
    }
    const sparad = lasSparad(radata, ytaNyckel, Date.now());
    const mitt = ++nr.current;
    if (sparad) {
      setFraga(sparad.fraga);
      setLage({ lage: "soker" });
      void polla(sparad.jobbId, mitt, false);
    } else {
      setLage({ lage: "vila" });
    }
    return () => {
      nr.current += 1;
    };
  }, [ytaNyckel, polla]);

  async function sok() {
    const rad = fraga.slice(0, SNABBSOK_MAXTECKEN).trim();
    if (!rad || lage.lage === "soker" || !skriv.far) return;
    const mitt = ++nr.current;
    setLage({ lage: "soker" });
    try {
      const svar = await fetch("/api/snajp-support/leads/runs/batch", {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(startkropp(rad, true))
      });
      const kropp: unknown = await svar.json().catch(() => null);
      if (mitt !== nr.current) return;
      const start = tolkaStart(svar.status, svar.ok, kropp);
      if ("fel" in start) {
        setLage({ lage: "fel", fel: start.fel });
        return;
      }
      spara(JSON.stringify({ jobbId: start.jobbId, fraga: rad, yta: ytaNyckel, startad: Date.now() }));
      await polla(start.jobbId, mitt, true);
    } catch (e) {
      if (mitt === nr.current) setLage({ lage: "fel", fel: okantFel(e) });
    }
  }

  const soker = lage.lage === "soker";
  const status = soker
    ? text({ sv: "Söker bolag mot målgruppen. Det tar vanligen under en minut.", en: "Searching for companies in the target group. It usually takes under a minute." })
    : lage.lage === "klar"
      ? text(traffText(lage.leads.length))
      : "";

  return (
    <Panelkort
      id="testkorningar-sok"
      titel={text({ sv: "Sök bolag", en: "Search companies" })}
      fot={`${text({ sv: "Sökningen letar inom arbetsytans sparade målgrupp och märks som test.", en: "The search looks within the workspace's saved target group and is marked as test." })} ${yta}`}
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-2">
          {/* Ett golv för fältet: på en smal skärm radbryts knappen i stället för att fältet krymper till en springa. */}
          <div className="min-w-[180px] flex-1">
            <TextInput
              label={text({ sv: "Vilka kunder behöver du, och till vilken produkt?", en: "Which customers do you need, and for which product?" })}
              isLabelHidden
              value={fraga}
              // Backendens tak (200 tecken): en längre inklistring kapas här, synligt, och inte tyst på servern.
              onChange={(v) => setFraga(v.slice(0, SNABBSOK_MAXTECKEN))}
              onEnter={() => void sok()}
              placeholder={text({ sv: "T.ex. byggbolag i Skåne som saknar chattsupport", en: "E.g. construction firms in Skåne without chat support" })}
              enterKeyHint="search"
              width="100%"
            />
          </div>
          <Button
            variant="primary"
            icon={<Icon icon={Search} size="sm" />}
            label={soker ? text({ sv: "Söker", en: "Searching" }) : text({ sv: "Sök", en: "Search" })}
            isLoading={soker}
            isDisabled={!fraga.trim() || !skriv.far}
            tooltip={skriv.skal ?? undefined}
            onClick={() => void sok()}
          />
        </div>

        {/* Regionen finns hela tiden och byter bara text, så att förloppet och utfallet sägs upp. */}
        <p role="status" aria-live="polite" className={status ? "flex items-center gap-2 text-[0.8125rem] text-ink-muted" : "sr-only"}>
          {soker ? <Prick ton="ockra" pulserar /> : null}
          <span>{status}</span>
        </p>

        {lage.lage === "fel" ? (
          <p role="alert" className="break-words text-[0.875rem] text-danger">
            {text(lage.fel)}
          </p>
        ) : null}

        {lage.lage === "klar" && lage.leads.length === 0 ? (
          <EmptyState
            isCompact
            icon={<Icon icon={SearchX} size="lg" color="secondary" />}
            title={text({ sv: "Inga bolag med kontaktväg hittades.", en: "No companies with a contact route were found." })}
            description={text({ sv: "Prova en bredare beskrivning, eller starta en testkörning av Iris.", en: "Try a broader description, or start a test run of Iris." })}
          />
        ) : null}

        {lage.lage === "klar" && lage.leads.length > 0 ? (
          <ul className="-mx-2 flex flex-col">
            {lage.leads.map((lead) => {
              const niva = kontaktetikett(lead.contact_level);
              const person = lead.contact_name ? [lead.contact_name, lead.contact_role].filter(Boolean).join(", ") : null;
              return (
                <li key={lead.prospect_id} className="flex min-w-0 flex-col gap-1 rounded-[10px] px-2 py-2.5">
                  <span className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1">
                    <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{lead.company_name}</span>
                    {niva ? <Badge variant="neutral" label={text(niva)} /> : null}
                  </span>
                  {person || (!lead.contact_email && lead.contact_form_url) || lead.ort ? (
                    <span className="break-words text-[0.8125rem] text-ink-muted">
                      {[person, !person && !lead.contact_email && lead.contact_form_url ? text({ sv: "Kontaktformulär på bolagets webbplats", en: "Contact form on the company website" }) : null, lead.ort]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  ) : null}
                  {lead.contact_email || lead.website ? (
                    <span className="flex min-w-0 flex-wrap gap-1.5">
                      {lead.contact_email ? <Lankpiller slag="epost" varde={lead.contact_email} /> : null}
                      {lead.website ? <Lankpiller slag="webb" varde={lead.website} /> : null}
                    </span>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : null}

        {lage.lage === "klar" && lage.utanKontakt > 0 ? <p className="text-[0.8125rem] text-ink-muted">{text(utanKontaktText(lage.utanKontakt))}</p> : null}
      </div>
    </Panelkort>
  );
}
