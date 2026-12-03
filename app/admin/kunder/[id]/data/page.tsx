import type { Metadata } from "next";
import Link from "next/link";

import { AdminNav, AdminText } from "@/components/admin/AdminText";
import { Kunddata } from "@/components/admin/Kunddata";
import { KundHuvud } from "@/components/admin/KundHuvud";
import { Sidhuvud, meta, radLank } from "@/components/ui";
import { hamtaKunddata } from "@/lib/actions/kunddata";
import { listTenants, unwrap } from "@/lib/data/admin";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export const metadata: Metadata = { title: "Snajp - Kunder&Data" };

/**
 * En enskild kunds registeruppgifter — fliken Kunder & Data:s detaljvy.
 *
 * Egen sida bredvid agentprofilen (`/admin/kunder/[id]`), inte en sektion i
 * den: profilen ändrar hur agenten BETER sig, det här är fakturering och
 * kontaktvägar. Två skrivytor med olika blastradie i samma formulär är hur
 * fel uppgift hamnar i fel ruta. Korslänkarna binder ihop dem i stället.
 *
 * Sedan 2026-09-27 är länken till agentprofilen en åtgärd i sidhuvudet. Den
 * bodde förut i en ingress som beskrev sidan (F-016), och "Kunder" ovanför
 * rubriken upprepade railens aktiva post.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ id: string }>; searchParams: Promise<Sokparametrar> }>) {
  const { id } = await params;
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm(`/admin/kunder/${encodeURIComponent(id)}/data`, await searchParams);
  // Kundlistan hämtas parallellt för bläddringen föregående/nästa — samma
  // sortering som listsidan (namn, sv), så ordningen man bläddrar i är
  // ordningen man kom ifrån.
  const [kunddataSvar, tenantsSvar] = await Promise.all([hamtaKunddata(id), listTenants()]);
  const { kunddata, error } = kunddataSvar;
  const alla = [...(unwrap(tenantsSvar).data ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name, "sv")
  );
  const position = alla.findIndex((t) => String(t.id) === id);
  const forra = position > 0 ? alla[position - 1] : null;
  const nasta = position >= 0 && position < alla.length - 1 ? alla[position + 1] : null;

  if (error || !kunddata) {
    return (
      <div>
        <Sidhuvud title={<AdminText n="kunddataRubrik" />} />
        <p role="alert" className="mt-8 max-w-[70ch] break-words text-[0.9375rem] text-danger">
          {error ?? <AdminText n="kundSaknas" />}
        </p>
      </div>
    );
  }

  return (
    <div>
      <KundHuvud id={kunddata.tenant.id} namn={kunddata.tenant.name} slug={kunddata.tenant.slug} />

      {/* Bläddringen: samma ordning som kundlistan. Namnen står utskrivna —
          en pil utan namn säger inte vart den leder. Egen rad och inte i
          sidhuvudets åtgärder: två kundnamn bredvid rubriken bröt inte rad på
          smala skärmar. */}
      {position >= 0 && alla.length > 1 ? (
        <AdminNav aria="bladdraKunder" className="mt-5 flex flex-wrap items-center gap-2">
          {forra ? (
            <Link href={`/admin/kunder/${forra.id}/data`} className={`${radLank} max-w-[16rem]`}>
              {/* Ord i stället för pilglyfer (gate 97): riktningen står i texten. */}
              <span className="min-w-0 truncate">
                <AdminText n="forra" /> {forra.name}
              </span>
            </Link>
          ) : null}
          <span className={`${meta} num whitespace-nowrap px-2`}>
            {position + 1} <AdminText n="av" /> {alla.length}
          </span>
          {nasta ? (
            <Link href={`/admin/kunder/${nasta.id}/data`} className={`${radLank} max-w-[16rem]`}>
              <span className="min-w-0 truncate">
                <AdminText n="nasta" /> {nasta.name}
              </span>
            </Link>
          ) : null}
        </AdminNav>
      ) : null}

      <div className="mt-8">
        <Kunddata data={kunddata} />
      </div>
    </div>
  );
}
