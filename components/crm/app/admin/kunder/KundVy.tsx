"use client";

/**
 * En kunds sida i Snajp CRM (steg 5.15, `/admin/kunder/[id]`, AD-040 och AD-060):
 * sidhuvudet med kundens namn, Öppna (kundbesöket, AD-011) och vägen tillbaka, och fyra
 * flikar i vyraden (`?flik=`): Agentprofil och tillägg, Uppgifter och kontakter,
 * Underlag och flöde, och Flytt till main. Bläddringen mellan kunder i kundlistans
 * ordning står till höger i vyraden och behåller fliken.
 *
 * Dagens app har tre sidor (`/admin/kunder/{id}`, `/data`, `/insyn`) och flytten i Byt
 * kund-rutan; här är de flikar på samma sida, och adressen bär fliken och agenten
 * (`?agent=`), så att en omladdning visar samma sak.
 *
 * Adressen bär tenantens UUID, inte sluggen, som i dag: profilen och kundregistret
 * nycklas på tenant_id, och ett uppslag slug till id i en yta som skriver kan peka fel.
 *
 * SEKRETESS: bara plattformsadmin (grinden i `app/(app)/admin/layout.tsx`, adminproxyn och
 * varje server action). Kopiering av listor mellan kunder finns inte här (den står i
 * Listor och bär aldrig webbplatsbedömningen, `LISTRADSFALT`).
 */
import { useCallback, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { AgentprofilFlik } from "@/components/crm/app/admin/kunder/AgentprofilFlik";
import { FlyttFlik } from "@/components/crm/app/admin/kunder/FlyttFlik";
import { kundvag } from "@/components/crm/app/admin/kunder/KunderVy";
import { OppnaKund } from "@/components/crm/app/admin/kunder/OppnaKund";
import { UnderlagFlik } from "@/components/crm/app/admin/kunder/UnderlagFlik";
import { UppgifterFlik } from "@/components/crm/app/admin/kunder/UppgifterFlik";
import { Vyval, useSmal } from "@/components/crm/app/kit";
import { useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Sida } from "@/components/crm/app/Sida";
import { ADMINKUNDKALLA, type Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { FLIKAR, agentUr, bladdring, flikUr, type Agent, type Kundflik } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

const FLIKNAMN: Record<Kundflik, Localized> = {
  agentprofil: { sv: "Agentprofil och tillägg", en: "Agent profile and add-ons" },
  uppgifter: { sv: "Uppgifter och kontakter", en: "Details and contacts" },
  underlag: { sv: "Underlag och flöde", en: "Inputs and flow" },
  flytt: { sv: "Flytt till main", en: "Move to main" }
};

export function KundVy({ id, bas = "/dashboard", kalla = ADMINKUNDKALLA }: Readonly<{ id: string; bas?: string; kalla?: Adminkundkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const params = useSearchParams();

  // ---- Adressen: fliken (`?flik=`) och agenten (`?agent=`) ----------------------------------
  const skrivAdress = useCallback((andra: Record<string, string | null>) => {
    const q = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(andra)) {
      if (v) q.set(k, v);
      else q.delete(k);
    }
    const s = q.toString();
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
  }, []);
  const [flik, setFlikState] = useState<Kundflik>(flikUr(params?.get("flik")));
  const [agentParam, setAgentParam] = useState<string | null>(params?.get("agent") ?? null);
  const agent = agentUr(flik, agentParam);
  const setFlik = (f: Kundflik) => {
    setFlikState(f);
    // Agenten har olika standard på profilen och i insynen: ett byte av flik börjar om på flikens egen.
    setAgentParam(null);
    skrivAdress({ flik: f === "agentprofil" ? null : f, agent: null });
  };
  const valjAgent = (a: Agent) => {
    setAgentParam(a);
    skrivAdress({ agent: a });
  };

  // ---- Kundlistan: namnet, sluggen, kontots läge och bläddringen ---------------------------
  const tenants = useSvar(() => adminAnrop<TenantRow[]>("/tenants", "tenants"));
  const alla = Array.isArray(tenants.data) ? tenants.data : null;
  const rad = alla?.find((t) => String(t.id) === id);
  const b = alla ? bladdring(alla, id, locale) : null;
  const rubrik = rad?.name ?? text({ sv: "Kunden", en: "The customer" });

  const flikval = smal ? (
    <Selector
      label={text({ sv: "Visa", en: "Show" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={flik}
      onChange={(v) => v && setFlik(v as Kundflik)}
      options={FLIKAR.map((f) => ({ value: f, label: text(FLIKNAMN[f]) }))}
    />
  ) : (
    <Vyval value={flik} onChange={setFlik} label={text({ sv: "Visa", en: "Show" })} val={FLIKAR.map((f) => ({ v: f, namn: text(FLIKNAMN[f]) }))} />
  );

  // AD-060: förra och nästa kund i kundlistans namnordning, med namnen utskrivna. Fliken följer med.
  const flikdel = flik === "agentprofil" ? undefined : flik;
  const bladdra =
    b && b.position >= 0 && b.antal > 1 ? (
      <nav aria-label={text({ sv: "Bläddra mellan kunder", en: "Browse customers" })} className="flex min-w-0 items-center gap-1">
        {b.forra ? (
          <span className="flex min-w-0 max-w-[10rem] overflow-hidden">
            <Button size="sm" variant="ghost" href={kundvag(bas, b.forra.id, flikdel)} tooltip={b.forra.name} label={text({ sv: `Förra kunden, ${b.forra.name}`, en: `Previous customer, ${b.forra.name}` })}>
              <span className="block truncate">{text({ sv: `Förra: ${b.forra.name}`, en: `Previous: ${b.forra.name}` })}</span>
            </Button>
          </span>
        ) : null}
        <span className="whitespace-nowrap px-1 text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${tal(b.position + 1)} av ${tal(b.antal)}`, en: `${tal(b.position + 1)} of ${tal(b.antal)}` })}</span>
        {b.nasta ? (
          <span className="flex min-w-0 max-w-[10rem] overflow-hidden">
            <Button size="sm" variant="ghost" href={kundvag(bas, b.nasta.id, flikdel)} tooltip={b.nasta.name} label={text({ sv: `Nästa kund, ${b.nasta.name}`, en: `Next customer, ${b.nasta.name}` })}>
              <span className="block truncate">{text({ sv: `Nästa: ${b.nasta.name}`, en: `Next: ${b.nasta.name}` })}</span>
            </Button>
          </span>
        ) : null}
      </nav>
    ) : undefined;

  return (
    <Sida
      objekt="bolag"
      rubrik={rubrik}
      utfyllnad="sida"
      atgarder={
        <>
          {smal ? (
            <Button size="md" variant="ghost" href={adress(bas, `admin/kunder`)} icon={<Icon icon={ArrowLeft} size="sm" />} isIconOnly label={text({ sv: "Tillbaka till kundlistan", en: "Back to the customer list" })} />
          ) : (
            <Button size="md" variant="ghost" href={adress(bas, `admin/kunder`)} icon={<Icon icon={ArrowLeft} size="sm" />} label={text({ sv: "Tillbaka till kundlistan", en: "Back to the customer list" })}>
              {text({ sv: "Kunder", en: "Customers" })}
            </Button>
          )}
          {rad?.slug ? <OppnaKund slug={rad.slug} namn={rad.name} variant="secondary" ikon={smal} /> : null}
        </>
      }
      vyrad={flikval}
      vyradHoger={bladdra}
    >
      <div className="pt-2">
        {flik === "agentprofil" ? (
          <AgentprofilFlik id={id} rad={rad} alla={alla} agent={agent} valjAgent={valjAgent} kalla={kalla} />
        ) : flik === "uppgifter" ? (
          <UppgifterFlik id={id} kalla={kalla} />
        ) : flik === "underlag" ? (
          <UnderlagFlik id={id} agent={agent} valjAgent={valjAgent} kalla={kalla} bas={bas} />
        ) : (
          <FlyttFlik rad={rad} laddar={tenants.laddar && !alla} kalla={kalla} />
        )}
      </div>
    </Sida>
  );
}
