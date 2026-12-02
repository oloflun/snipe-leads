"use client";

import { useCallback, useEffect, useState } from "react";
import { CircleCheck, CircleX } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { behallProv, fastText, glomProv, lasProv, skrivProv, sparbart, type Provutfall } from "@/lib/crm/provutfall";
import { useLocale } from "@/lib/i18n";

/**
 * Senaste provet per rad (steg 5.4), för Kanaler och Integrationer. Backenden
 * sparar inte provets utfall (`POST /kanaler/{id}/prova` och
 * `POST /integrationer/{id}/prova` svarar bara), så utfallet sparas i den här
 * webbläsaren per arbetsyta och står kvar på raden efter en omladdning.
 *
 * Bara det fasta sparas (lyckat eller inte, tiden, statusklassen): aldrig provets
 * besked, som kan bära kunddata ur kundens system (se lib/crm/provutfall.ts).
 * Beskedet (`text`) finns bara i minnet medan sidan står öppen. Nyckeln bygger på
 * arbetsytans identitet (`useProvnyckel`), inte på namnet, och poster för rader
 * som inte längre finns rensas när listan lästs (`behall`).
 */
export type Prov = Provutfall;
export type Provlage = Record<string, { pagar: boolean; prov: Prov | null }>;

const lagring = () => {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
};

/**
 * Nyckeln för `omrade` ("kanaler", "integrationer") i den här arbetsytan. Sidans
 * identitet (DashboardContext, en hash av användaren, vyn och arbetsytans slug)
 * skiljer två arbetsytor med samma namn åt; utan identitet (förhandsvisningen)
 * används kundbesökets slug och sist namnet.
 */
export function useProvnyckel(omrade: string): string {
  const { identitet, impersonation, workspaceName } = useDashboard();
  return `snajp.crm.${omrade}.prov:${identitet ?? impersonation?.slug ?? workspaceName ?? ""}`;
}

export function useSenasteProv(nyckel: string) {
  const [lage, setLage] = useState<Provlage>({});
  useEffect(() => {
    const sparat = lasProv(lagring(), nyckel);
    setLage(Object.fromEntries(Object.entries(sparat).map(([id, prov]) => [id, { pagar: false, prov }])));
  }, [nyckel]);

  const borja = useCallback((id: string) => setLage((l) => ({ ...l, [id]: { pagar: true, prov: l[id]?.prov ?? null } })), []);
  /** Provet är klart. `prov.text` står kvar i minnet; till lagringen går bara det fasta. */
  const klart = useCallback(
    (id: string, prov: Prov | null) => {
      setLage((l) => ({ ...l, [id]: { pagar: false, prov: prov ?? l[id]?.prov ?? null } }));
      if (prov) skrivProv(lagring(), nyckel, id, prov);
    },
    [nyckel]
  );
  const glom = useCallback(
    (id: string) => {
      setLage((l) => {
        const kvar = { ...l };
        delete kvar[id];
        return kvar;
      });
      glomProv(lagring(), nyckel, id);
    },
    [nyckel]
  );
  /** Listan är läst: poster för rader som inte längre finns glöms. */
  const behall = useCallback(
    (ids: readonly string[]) => {
      behallProv(lagring(), nyckel, ids);
      setLage((l) => {
        const borta = Object.keys(l).filter((id) => !ids.includes(id) && !l[id].pagar);
        if (borta.length === 0) return l;
        const kvar = { ...l };
        for (const id of borta) delete kvar[id];
        return kvar;
      });
    },
    [nyckel]
  );
  return { lage, borja, klart, glom, behall };
}

/** Provets läge i en rad eller panel: pågår, lyckat eller fel, med tiden. Utan besked i minnet står den fasta meningen. */
export function Provrad({ pagar, prov, kort = false }: Readonly<{ pagar: boolean; prov: Prov | null; kort?: boolean }>) {
  const { text } = useLocale();
  if (pagar) {
    return (
      <span className="inline-flex items-center gap-2 text-[0.8125rem] text-ink-muted">
        <Spinner size="sm" label={text({ sv: "Provar", en: "Testing" })} />
        {text({ sv: "Provar …", en: "Testing …" })}
      </span>
    );
  }
  const fast = prov ? sparbart(prov) : null;
  if (!prov || !fast) return <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inte provad", en: "Not tested" })}</span>;
  return (
    <span className={`inline-flex min-w-0 items-start gap-1.5 text-[0.8125rem] leading-5 ${prov.ok ? "text-ink2" : "text-danger"}`}>
      <span className={`mt-0.5 shrink-0 ${prov.ok ? "text-moss" : "text-danger"}`}>
        <Icon icon={prov.ok ? CircleCheck : CircleX} size="sm" color="inherit" />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className={kort ? "truncate" : "break-words"}>{kort ? (prov.ok ? text({ sv: "Fungerade", en: "Worked" }) : text({ sv: "Fungerade inte", en: "Did not work" })) : text(prov.text ?? fastText(fast))}</span>
        <span className="text-ink-muted">
          <Timestamp value={prov.tid} format="relative" />
        </span>
      </span>
    </span>
  );
}
