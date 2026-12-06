"use client";

import { useMemo } from "react";
import { useRouter } from "next/navigation";
import { Ban, KeyRound, Lock, Plus, Radar, RefreshCw, Repeat, Upload, type LucideIcon } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { CommandPalette, CommandPaletteInput } from "@astryxdesign/core/CommandPalette";
import { useHotkeys } from "@astryxdesign/core/hooks";
import { Icon } from "@astryxdesign/core/Icon";
import { HStack, StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import type { SearchSource, SearchableItem } from "@astryxdesign/core/Typeahead";
import { Objektikon, tonFor, tonklass, useSkrivratt, utanBolagsform, type Ton } from "@/components/crm/app/kit";
import { lamnaSidan } from "@/components/crm/app/installningar/Osparat";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { crmAnrop, type Bolag, type Sida } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { STATUS_ETIKETT } from "@/lib/crm/iris/lead";
import { sektionsvag, synligaSektioner } from "@/lib/crm/installningar";
import { adress, type Navpost } from "@/lib/crm/navigering";
import { useLocale } from "@/lib/i18n";
import { useNarCrm } from "@/components/crm/app/Tillagg";

/** Varje träff bär sin grupp och vad ett val ska göra. */
type Traff = SearchableItem<{
  group: string;
  slag: "ga" | "skapa" | "bolag" | "lead" | "gor";
  mal: string;
  /** Gå till: postens ikon och ton ur navigeringsregistret. */
  ton?: Ton;
  ikon?: LucideIcon;
  /** Fler ord träffen hittas på än namnet: inställningarnas sektioner hittas också på "inställningar". */
  sok?: string;
  /** Gå till en agent arbetsytan saknar: leder till erbjudandet och bär låset, som i sidofältet (lib/crm/erbjudande.ts). */
  last?: boolean;
  ort?: string | null;
  /** Ett lead: läget i klartext ("Kontaktad", "Arkiverad") till höger. */
  lage?: string | null;
  /** Ett lead: raden under namnet, som dagens bolagssök (BolagsSok.tsx): ort · kontakt · org.nr, mejlen och svaret. */
  lead?: { under: string | null; skickade: number; senast: string | null; svarat: boolean };
}>;

/** En träff ur bolagssöket bland leads (`GET /leads/sok`, LR-081). Webbplatsbedömningen följer aldrig med. */
type Leadstraff = {
  id: string;
  company_name: string | null;
  ort: string | null;
  contact_name: string | null;
  contact_email: string | null;
  orgnr: string | null;
  status: string | null;
  arkiverad: boolean;
  skickade: number;
  senast_skickat: string | null;
  svarat: boolean;
};

/** Tiderna i svensk tid, som i resten av CRM:et (Tradvy.tsx: TIDSZON), utan att paletten laddar trådvyn. */
const TIDSZON = "Europe/Stockholm";

/** Gemener utan accenter, så att "oversikt" hittar Översikt. */
const enkel = (s: string) => s.toLocaleLowerCase("sv").normalize("NFD").replace(/[̀-ͯ]/g, "");

/**
 * Kommandopaletten (DESIGN-CRM.md § Skalet), Ctrl K och Cmd K: Gå till (samma
 * poster som sidofältet, ur navigeringsregistret), Inställningar (steg 5.1: de
 * sektioner skalets undermeny visar, ur lib/crm/installningar.ts), Skapa (nytt bolag, ny affär, ny
 * uppgift, ny anslutning, ny spärr, ny nyckel; bara när `useSkrivratt` släpper
 * fram skrivningar), för plattformsadmin Byt kund, och
 * Bolag, som söks mot `/v1/companies?q=` medan man skriver, och Leads (steg 4.12,
 * LR-080 till LR-082), som söks bland ALLA kundens leads mot `/leads/sok?q=` och
 * öppnar leadets panel (`leads/alla?lead=<id>`). Båda sökningarna går samtidigt.
 *
 * Skapa och bolagsträffar beställer av vyn genom adressen (`?ny=1`,
 * `?bolag=<id>`, se `useBestallning` i kit.tsx), så att det fungerar från vilken
 * vy som helst.
 */
export function Kommandopalett({
  oppen,
  setOppen,
  bas,
  poster,
  bytKund
}: Readonly<{
  oppen: boolean;
  setOppen: (oppen: boolean) => void;
  bas: string;
  /** Vyerna den som tittar ser (lib/crm/navigering.ts: synligaPoster). */
  poster: Navpost[];
  /** Öppnar Byt kund. Bara för plattformsadmin. */
  bytKund?: () => void;
}>) {
  const { text } = useLocale();
  const router = useRouter();
  // Läsroll och kundbesök: Skapa-gruppen erbjuds inte, formulären hade fallit på proxyns 403.
  const { far: farSkriva } = useSkrivratt();
  // Kör Iris är agenternas data: under ett kundbesök märks körningen som test och släpps igenom (steg 4.4).
  const { far: farKoraIris } = useSkrivratt("test");
  // Skapa-gruppen och bolagssöket hör till tillägget Snajp CRM: utan det leder de bara till sidan om
  // tillägget, och sökningen gav ett 403 mot CRM-API:t vid varje tangent (K2, 2026-11-29).
  const harCrm = useNarCrm();
  const harKorningar = poster.some((p) => p.nyckel === "leads/korningar");
  // Bolagssöket bland leads finns där Leads finns (produkten Leads).
  const harLeads = poster.some((p) => p.nyckel === "leads/alla");
  // Importera lista hör till tillägget Leadslistor (ListorVy visar annars tillvalet): bara med tillägget, eller i demon.
  const { addons, isDemo, vy, products, isPlatformAdmin, roll } = useDashboard();
  // Inställningarnas sektioner (steg 5.1): samma som skalets undermeny visar, ur registret.
  const sektioner = useMemo(() => synligaSektioner({ products, addons, isPlatformAdmin, vy, roll }), [products, addons, isPlatformAdmin, vy, roll]);
  const harListor = poster.some((p) => p.nyckel === "leads/listor") && (addons.includes("leadlists") || isDemo || vy === "demo");

  // Ctrl K överallt och Cmd K på Mac. Den första träffen vinner, så inget körs två gånger.
  useHotkeys([
    { keys: "mod+k", onPress: () => setOppen(!oppen), allowInInputs: true },
    { keys: "ctrl+k", onPress: () => setOppen(!oppen), allowInInputs: true }
  ]);

  const kommandon = useMemo<Traff[]>(() => {
    const ga = text({ sv: "Gå till", en: "Go to" });
    const ny = text({ sv: "Skapa", en: "Create" });
    const skapa: Traff[] = [
      { id: "skapa:bolag", label: text({ sv: "Nytt bolag", en: "New company" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/bolag?ny=1`, ikon: Plus } },
      { id: "skapa:affar", label: text({ sv: "Ny affär", en: "New deal" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/affarer?ny=1`, ikon: Plus } },
      { id: "skapa:uppgift", label: text({ sv: "Ny uppgift", en: "New task" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/uppgifter?ny=1`, ikon: Plus } },
      { id: "skapa:anslutning", label: text({ sv: "Ny anslutning", en: "New connection" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/synk?ny=1`, ikon: RefreshCw } },
      { id: "skapa:sparr", label: text({ sv: "Ny spärr", en: "New block" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/sparrar?ny=1`, ikon: Ban } },
      { id: "skapa:nyckel", label: text({ sv: "Ny nyckel", en: "New key" }), auxiliaryData: { group: ny, slag: "skapa", mal: `${bas}/synk?nyckel=1#api`, ikon: KeyRound } }
    ];
    return [
      ...poster.map<Traff>((p) => ({
        id: `ga:${p.nyckel}`,
        label: text(p.namn),
        auxiliaryData: { group: ga, slag: "ga", mal: adress(bas, p.nyckel), ikon: p.ikon, ton: p.ton, last: p.last === "erbjudande" }
      })),
      // Inställningar, med sektionerna som mål. Gruppens namn är sökbart, så "inställningar" hittar alla.
      ...sektioner.map<Traff>((sektion) => {
        const installningar = text({ sv: "Inställningar", en: "Settings" });
        return {
          id: `ga:installningar/${sektion.nyckel}`,
          label: text(sektion.namn),
          auxiliaryData: { group: installningar, slag: "ga", mal: sektionsvag(bas, sektion.nyckel), ikon: sektion.ikon, ton: "mineral", sok: installningar }
        };
      }),
      ...(farSkriva && harCrm ? skapa : []),
      ...(farKoraIris && harKorningar
        ? [{ id: "skapa:koriris", label: text({ sv: "Kör Iris", en: "Run Iris" }), auxiliaryData: { group: ny, slag: "skapa" as const, mal: `${bas}/leads/korningar?ny=1`, ikon: Radar } }]
        : []),
      // Importen har inget testläge (steg 4.9): som Skapa-gruppen bara när den som tittar får skriva.
      ...(farSkriva && harListor
        ? [{ id: "skapa:importera-lista", label: text({ sv: "Importera lista", en: "Import a list" }), auxiliaryData: { group: ny, slag: "skapa" as const, mal: `${bas}/leads/listor?importera=1`, ikon: Upload } }]
        : []),
      ...(bytKund
        ? [{ id: "gor:bytkund", label: text({ sv: "Byt kund", en: "Switch customer" }), auxiliaryData: { group: text({ sv: "Plattform", en: "Platform" }), slag: "gor" as const, mal: "", ikon: Repeat } }]
        : [])
    ];
  }, [text, bas, poster, sektioner, bytKund, farSkriva, harCrm, farKoraIris, harKorningar, harListor]);

  // Stabil källa: en ny källa medan paletten är öppen kör om sökningen.
  const kalla = useMemo<SearchSource<Traff>>(() => {
    let styrning: AbortController | null = null;
    const bolagsgrupp = text({ sv: "Bolag", en: "Companies" });
    const leadsgrupp = text({ sv: "Leads", en: "Leads" });
    return {
      bootstrap: () => kommandon,
      // Paletten anropar cancel() före varje ny sökning och när den stängs.
      cancel: () => styrning?.abort(),
      async search(fraga) {
        const q = enkel(fraga.trim());
        const lokala = kommandon.filter((k) => enkel(k.label).includes(q) || (k.auxiliaryData?.sok != null && enkel(k.auxiliaryData.sok).includes(q)));
        if (q.length < 2) return lokala;
        const denna = new AbortController();
        styrning = denna;
        // Paletten debouncar inte: vänta själv, och ge upp om nästa tangent hann före.
        await new Promise((klar) => window.setTimeout(klar, 180));
        if (denna.signal.aborted) return lokala;
        const fragan = fraga.trim();
        // Bolagen i registret och leadsen hämtas samtidigt; en sökning som faller ger bara ingen grupp.
        const [bolagen, leadsen] = await Promise.all([
          harCrm
            ? crmAnrop<Sida<Bolag>>(`/v1/companies?${new URLSearchParams({ q: fragan, limit: "8", sort: "name" })}`, { signal: denna.signal }).then(
              (sida) =>
                sida.data.map<Traff>((b) => ({
                  id: `bolag:${b.id}`,
                  label: b.name ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" }),
                  auxiliaryData: { group: bolagsgrupp, slag: "bolag", mal: `${bas}/bolag?bolag=${encodeURIComponent(b.id)}`, ort: b.address.city }
                })),
              () => [] as Traff[]
            )
            : Promise.resolve([] as Traff[]),
          harLeads && fragan.length <= 100
            ? irisAnrop<{ traffar?: Leadstraff[] }>(`/leads/sok?${new URLSearchParams({ q: fragan })}`, { signal: denna.signal }).then(
                (svar) =>
                  (svar?.traffar ?? []).map<Traff>((l) => ({
                    id: `lead:${l.id}`,
                    label: l.company_name ?? l.contact_email ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" }),
                    auxiliaryData: {
                      group: leadsgrupp,
                      slag: "lead",
                      mal: `${bas}/leads/alla?lead=${encodeURIComponent(l.id)}`,
                      // Läget är statusetiketten eller Arkiverad; att leadet svarat är ett tillägg på raden under.
                      lage: l.arkiverad ? text({ sv: "Arkiverad", en: "Archived" }) : l.status && STATUS_ETIKETT[l.status] ? text(STATUS_ETIKETT[l.status]) : null,
                      lead: { under: [l.ort, l.contact_name, l.orgnr].filter(Boolean).join(" · ") || null, skickade: l.skickade ?? 0, senast: l.senast_skickat ?? null, svarat: Boolean(l.svarat) }
                    }
                  })),
                () => [] as Traff[]
              )
            : Promise.resolve([] as Traff[])
        ]);
        if (denna.signal.aborted) return lokala;
        return [...lokala, ...bolagen, ...leadsen];
      }
    };
  }, [kommandon, text, bas, harLeads, harCrm]);

  return (
    <CommandPalette<Traff>
      isOpen={oppen}
      onOpenChange={setOppen}
      searchSource={kalla}
      label={text({ sv: "Kommandopalett", en: "Command palette" })}
      input={
        <CommandPaletteInput
          label={text({ sv: "Sök eller hoppa till", en: "Search or jump to" })}
          placeholder={
            harLeads
              ? text({ sv: "Sök bolag, kontakt eller org.nr, eller skriv vart du vill", en: "Search company, contact or org. no., or type where to go" })
              : text({ sv: "Sök bolag, eller skriv vart du vill", en: "Search companies, or type where to go" })
          }
        />
      }
      emptySearchText={text({ sv: "Inga träffar", en: "No results" })}
      emptyBootstrapText={text({ sv: "Skriv för att söka", en: "Type to search" })}
      renderItem={(item) => {
        const d = item.auxiliaryData;
        return (
          <HStack gap={3} vAlign="center">
            {d?.slag === "bolag" || d?.slag === "lead" ? (
              <Avatar
                name={utanBolagsform(item.label)}
                size={24}
                shape="rounded"
                tooltip={false}
                className={`crm-avatar ${tonklass(tonFor(utanBolagsform(item.label)))}`}
              />
            ) : d?.slag === "ga" && d.ikon ? (
              <Objektikon ikon={d.ikon} ton={d.ton} storlek={24} />
            ) : (
              <span aria-hidden className="inline-flex size-6 shrink-0 items-center justify-center rounded-[6px] bg-ink/[0.06] text-ink-muted">
                {d?.ikon ? <Icon icon={d.ikon} size="sm" color="inherit" /> : null}
              </span>
            )}
            <StackItem size="fill">
              <Text maxLines={1} weight={d?.slag === "bolag" || d?.slag === "lead" ? "semibold" : "normal"}>
                {item.label}
              </Text>
              {d?.lead && (d.lead.under || d.lead.skickade > 0 || d.lead.svarat) ? (
                // En rad som kapas sist: ort, kontakt och org.nr först, sedan mejlen och svaret om de ryms.
                <span className="block min-w-0 truncate text-[0.8125rem] text-ink-muted">
                  {d.lead.under}
                  {d.lead.skickade > 0 ? (
                    <>
                      {d.lead.under ? " · " : null}
                      {d.lead.skickade === 1 ? text({ sv: "1 mejl", en: "1 email" }) : text({ sv: `${d.lead.skickade} mejl`, en: `${d.lead.skickade} emails` })}
                      {d.lead.senast ? (
                        <>
                          {text({ sv: ", senast ", en: ", last " })}
                          <Timestamp timezoneID={TIDSZON} value={d.lead.senast} format="relative" />
                        </>
                      ) : null}
                    </>
                  ) : null}
                  {d.lead.svarat ? `${d.lead.under || d.lead.skickade > 0 ? " · " : ""}${text({ sv: "har svarat", en: "has replied" })}` : null}
                </span>
              ) : null}
            </StackItem>
            {d?.ort ? (
              <Text type="supporting" color="secondary" maxLines={1}>
                {d.ort}
              </Text>
            ) : null}
            {d?.lage ? <span className="shrink-0 text-[0.8125rem] text-ink2">{d.lage}</span> : null}
            {d?.last ? (
              <span className="inline-flex shrink-0 items-center gap-1.5 text-[0.8125rem] text-ink-muted">
                <Icon icon={Lock} size="sm" color="inherit" />
                {text({ sv: "Ingår inte i ert paket ännu", en: "Not in your plan yet" })}
              </span>
            ) : null}
          </HStack>
        );
      }}
      // Enter och klick landar båda här, och paletten stänger sig själv efteråt.
      onValueChange={(id) => {
        const vald = kommandon.find((k) => k.id === id);
        if (vald?.auxiliaryData?.slag === "gor") {
          if (id === "gor:bytkund") bytKund?.();
          return;
        }
        // En sida med osparade ändringar (inställningarna) frågar först, som för en länk (Osparat.tsx).
        const ga = (mal: string) => lamnaSidan(mal, () => router.push(mal));
        if (vald?.auxiliaryData) {
          ga(vald.auxiliaryData.mal);
          return;
        }
        if (id.startsWith("bolag:")) ga(`${bas}/bolag?bolag=${encodeURIComponent(id.slice("bolag:".length))}`);
        // Ett lead öppnas i sin panel i Leads (LR-082), var man än står.
        if (id.startsWith("lead:")) ga(`${bas}/leads/alla?lead=${encodeURIComponent(id.slice("lead:".length))}`);
      }}
    />
  );
}
