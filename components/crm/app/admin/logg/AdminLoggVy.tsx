"use client";

/**
 * Loggen i Snajp CRM (steg 5.16, `/admin/logg`, AD-080): ett objekt med fyra vyer i
 * vyraden, Körningar, Händelser, Testkörningar och Kostnad, i stället för dagens fyra
 * sidor under samma railpost. Vyn står i adressen (`?flik=`), och filtren likaså
 * (`?agent_type=`, som AD-081 och dagens app, `?niva=`, `?tenant_id=`, `?alla=1`), så att en länk till loggen öppnar
 * exakt samma urval. En körning öppnas på sin egen sida med stegspåret
 * (`/admin/logg/<id>`, KorningsparVy).
 *
 * SEKRETESS: bara plattformsadmin. Grinden sitter i servern (`app/(app)/admin/layout.tsx`)
 * och i adminproxyn. Importera aldrig vyn i en vy en kund ser.
 */

import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Bot, Filter } from "lucide-react";
import { Selector } from "@astryxdesign/core/Selector";
import { HandelserFlik } from "@/components/crm/app/admin/logg/HandelserFlik";
import { KorningarFlik } from "@/components/crm/app/admin/logg/KorningarFlik";
import { KostnadFlik } from "@/components/crm/app/admin/logg/KostnadFlik";
import { TestkorningarFlik } from "@/components/crm/app/admin/logg/TestkorningarFlik";
import { Vyval, useSmal } from "@/components/crm/app/kit";
import { Sida } from "@/components/crm/app/Sida";
import { KORNINGSTYPER } from "@/lib/admin/korningstyper";
import { ADMIN } from "@/lib/admin/sprak";
import { agenttypUrAdress, arLoggvy, nivaUrAdress, type Loggvy } from "@/lib/crm/adminlogg";
import { useLocale, type Localized } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

const VYNAMN: Record<Loggvy, Localized> = {
  korningar: { sv: "Körningar", en: "Runs" },
  handelser: { sv: "Händelser", en: "Events" },
  testkorningar: { sv: "Testkörningar", en: "Test runs" },
  kostnad: { sv: "Kostnad per agent", en: "Cost per agent" }
};

const KANDA_TYPER = KORNINGSTYPER.map(([typ]) => typ);

const NIVAVAL: { v: string; namn: Localized }[] = [
  { v: "", namn: ADMIN.filterAlla },
  { v: "error", namn: ADMIN.filterFel },
  { v: "warning", namn: ADMIN.filterVarningar },
  { v: "info", namn: ADMIN.filterInfo }
];

export function AdminLoggVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text } = useLocale();
  const smal = useSmal();
  const router = useRouter();
  const vag = usePathname() ?? adress(bas, `admin/logg`);
  const params = useSearchParams();
  const fliken = params?.get("flik");
  const flik: Loggvy = arLoggvy(fliken) ? fliken : "korningar";
  const agent = agenttypUrAdress(params?.get("agent_type"), KANDA_TYPER);
  const niva = nivaUrAdress(params?.get("niva"));
  const tenantId = params?.get("tenant_id") ?? null;
  const alla = params?.get("alla") === "1";

  /** Byter värden i adressen utan att rulla; null tar bort. */
  const satt = useCallback(
    (andra: Record<string, string | null>) => {
      const q = new URLSearchParams(window.location.search);
      for (const [k, v] of Object.entries(andra)) {
        if (v) q.set(k, v);
        else q.delete(k);
      }
      const s = q.toString();
      router.replace(`${vag}${s ? `?${s}` : ""}`, { scroll: false });
    },
    [router, vag]
  );

  // På telefon en väljare i stället för fyra kapade flikar, som kundens sida (admin/kunder/KundVy.tsx).
  const vyval = smal ? (
    <Selector
      label={text({ sv: "Loggens vyer", en: "Log views" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={flik}
      onChange={(v) => v && satt({ flik: v === "korningar" ? null : v, alla: null })}
      options={(["korningar", "handelser", "testkorningar", "kostnad"] as Loggvy[]).map((v) => ({ value: v, label: text(VYNAMN[v]) }))}
    />
  ) : (
    <Vyval<Loggvy>
      value={flik}
      onChange={(v) => satt({ flik: v === "korningar" ? null : v, alla: null })}
      label={text({ sv: "Loggens vyer", en: "Log views" })}
      val={(["korningar", "handelser", "testkorningar", "kostnad"] as Loggvy[]).map((v) => ({ v, namn: text(VYNAMN[v]) }))}
    />
  );

  const filter =
    flik === "korningar" ? (
      <Selector
        label={text({ sv: "Agent", en: "Agent" })}
        isLabelHidden
        variant="ghost"
        size="md"
        startIcon={Bot}
        value={agent || "alla"}
        onChange={(v) => satt({ agent_type: !v || v === "alla" ? null : v, alla: null })}
        options={KORNINGSTYPER.map(([typ, nyckel]) => ({ value: typ || "alla", label: typ ? text(ADMIN[nyckel]) : text({ sv: "Alla agenter", en: "All agents" }) }))}
      />
    ) : flik === "handelser" ? (
      <Selector
        label={text({ sv: "Nivå", en: "Level" })}
        isLabelHidden
        variant="ghost"
        size="md"
        startIcon={Filter}
        value={niva || "alla"}
        onChange={(v) => satt({ niva: !v || v === "alla" ? null : v })}
        options={NIVAVAL.map((n) => ({ value: n.v || "alla", label: n.v ? text(n.namn) : text({ sv: "Alla nivåer", en: "All levels" }) }))}
      />
    ) : null;

  return (
    <Sida objekt="logg" rubrik={text({ sv: "Logg", en: "Log" })} vyrad={vyval} vyradHoger={filter && !smal ? filter : undefined} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-2">
        {/* På telefon står filtret överst i innehållet, så att vyraden får plats på en rad. */}
        {filter && smal ? <div className="flex justify-end">{filter}</div> : null}
        {flik === "korningar" ? (
          <KorningarFlik
            key={`${tenantId ?? ""}:${agent}`}
            bas={bas}
            agent={agent}
            tenantId={tenantId}
            alla={alla}
            visaAlla={(pa) => satt({ alla: pa ? "1" : null })}
            utanKund={() => satt({ tenant_id: null, alla: null })}
            allaAgenter={() => satt({ agent_type: null, alla: null })}
          />
        ) : null}
        {flik === "handelser" ? <HandelserFlik key={niva} bas={bas} niva={niva} vag={vag} allaNivaer={() => satt({ niva: null })} /> : null}
        {flik === "testkorningar" ? <TestkorningarFlik bas={bas} /> : null}
        {flik === "kostnad" ? <KostnadFlik /> : null}
      </div>
    </Sida>
  );
}
