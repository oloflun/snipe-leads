"use client";

import { useCallback, useEffect, useState } from "react";
import { CircleCheck, CircleX } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Senaste provet per rad (steg 5.4), för Kanaler och Integrationer. Backenden
 * sparar inte provets utfall (`POST /kanaler/{id}/prova` och
 * `POST /integrationer/{id}/prova` svarar bara), så utfallet sparas i den här
 * webbläsaren per arbetsyta, som kunskapsbasens senaste uppladdning
 * (KunskapsbasSektion.tsx), och står kvar på raden efter en omladdning. Bara
 * beskedet och tiden sparas: aldrig svarsdatan, aldrig en nyckel.
 */
export type Prov = { ok: boolean; text: Localized; tid: string };
export type Provlage = Record<string, { pagar: boolean; prov: Prov | null }>;

function las(nyckel: string): Record<string, Prov> {
  try {
    const ra = window.localStorage.getItem(nyckel);
    const v = ra ? (JSON.parse(ra) as unknown) : null;
    return v && typeof v === "object" ? (v as Record<string, Prov>) : {};
  } catch {
    return {};
  }
}

export function useSenasteProv(nyckel: string) {
  const [lage, setLage] = useState<Provlage>({});
  useEffect(() => {
    const sparat = las(nyckel);
    setLage(Object.fromEntries(Object.entries(sparat).map(([id, prov]) => [id, { pagar: false, prov }])));
  }, [nyckel]);

  const borja = useCallback((id: string) => setLage((l) => ({ ...l, [id]: { pagar: true, prov: l[id]?.prov ?? null } })), []);
  const klart = useCallback(
    (id: string, prov: Prov | null) => {
      setLage((l) => ({ ...l, [id]: { pagar: false, prov: prov ?? l[id]?.prov ?? null } }));
      if (!prov) return;
      try {
        window.localStorage.setItem(nyckel, JSON.stringify({ ...las(nyckel), [id]: prov }));
      } catch {
        // Utan lagring står utfallet kvar tills sidan laddas om.
      }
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
      try {
        const sparat = las(nyckel);
        delete sparat[id];
        window.localStorage.setItem(nyckel, JSON.stringify(sparat));
      } catch {
        // ingenting att städa
      }
    },
    [nyckel]
  );
  return { lage, borja, klart, glom };
}

/** Provets läge i en rad eller panel: pågår, lyckat eller fel, med tiden. */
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
  if (!prov) return <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inte provad", en: "Not tested" })}</span>;
  return (
    <span className={`inline-flex min-w-0 items-start gap-1.5 text-[0.8125rem] leading-5 ${prov.ok ? "text-ink2" : "text-danger"}`}>
      <span className={`mt-0.5 shrink-0 ${prov.ok ? "text-moss" : "text-danger"}`}>
        <Icon icon={prov.ok ? CircleCheck : CircleX} size="sm" color="inherit" />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className={kort ? "truncate" : "break-words"}>{kort ? (prov.ok ? text({ sv: "Fungerade", en: "Worked" }) : text({ sv: "Fungerade inte", en: "Did not work" })) : text(prov.text)}</span>
        <span className="text-ink-muted">
          <Timestamp value={prov.tid} format="relative" />
        </span>
      </span>
    </span>
  );
}
