"use client";

import { useEffect, useState } from "react";
import { Selector } from "@astryxdesign/core/Selector";
import { useRollratt } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale } from "@/lib/i18n";

/** En medlem i arbetsytan (`GET /api/snajp-support/leads/medlemmar`). */
export type Medlem = { id: string; label: string; role: string; sjalv?: boolean };

const INGEN = "__ingen";

/** Medlemmarna en gång per sidvisning: listan ändras sällan och panelen öppnas ofta. */
let medlemscache: Promise<Medlem[]> | null = null;
function hamtaMedlemmar(): Promise<Medlem[]> {
  medlemscache ??= irisAnrop<{ medlemmar: Medlem[] }>("/leads/medlemmar")
    .then((s) => s?.medlemmar ?? [])
    .catch(() => {
      medlemscache = null;
      return [];
    });
  return medlemscache;
}

/**
 * Leadets ansvariga (planen P11, migration 196). Den som lägger till leadet eller
 * startar körningen blir ansvarig; ägare och admin byter (rolltabellens
 * `ansvarig`), och backenden nekar alla andra (`roll_saknar_ratt`). En säljare
 * med bara tilldelade ser bara leads där hen är ansvarig.
 *
 * Ett provlead (`is_test`) och ett exempel byter inte ansvarig: backenden tar inte
 * `is_test` på vägen, så att ett kundbesök aldrig ändrar kundens lead.
 */
export function Ansvarig({
  leadId,
  ansvarig,
  lasbar,
  sparad
}: Readonly<{
  leadId: string;
  ansvarig: string | null | undefined;
  /** Leadet är ett prov eller ett exempel: värdet visas men ändras inte. */
  lasbar: boolean;
  sparad: (ansvarig: string | null) => void;
}>) {
  const { text } = useLocale();
  const ratt = useRollratt("ansvarig");
  const [medlemmar, setMedlemmar] = useState<Medlem[] | null>(null);
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);

  useEffect(() => {
    let aktuell = true;
    void hamtaMedlemmar().then((m) => aktuell && setMedlemmar(m));
    return () => {
      aktuell = false;
    };
  }, []);

  const namn = (id: string) => {
    const m = medlemmar?.find((x) => x.id === id);
    if (m) return m.sjalv ? text({ sv: `${m.label} (du)`, en: `${m.label} (you)` }) : m.label;
    return text({ sv: "En medlem som inte längre är med", en: "A member who has left" });
  };

  const visat = ansvarig ? (medlemmar ? namn(ansvarig) : "…") : text({ sv: "Ingen", en: "No one" });
  const kanByta = ratt.far && !lasbar && (medlemmar?.length ?? 0) > 0;

  if (!kanByta) {
    return (
      <span className="crm-varde inline-flex flex-col">
        <span>{visat}</span>
        {!ratt.far && ratt.skal && !lasbar ? <span className="mt-1 block text-[0.8125rem] text-ink-muted">{ratt.skal}</span> : null}
      </span>
    );
  }

  async function byt(varde: string) {
    const ny = varde === INGEN ? null : varde;
    if (ny === (ansvarig ?? null)) return;
    setSparar(true);
    setFel(null);
    try {
      await irisAnrop(`/leads/prospects/${encodeURIComponent(leadId)}/ansvarig`, {
        method: "PUT",
        body: JSON.stringify({ ansvarig_anvandare: ny })
      });
      sparad(ny);
    } catch (e) {
      setFel(e instanceof CrmFel ? text(e.text) : text({ sv: "Ansvarig gick inte att byta.", en: "The responsible person could not be changed." }));
    } finally {
      setSparar(false);
    }
  }

  const val = [
    { value: INGEN, label: text({ sv: "Ingen", en: "No one" }) },
    ...(medlemmar ?? []).map((m) => ({ value: m.id, label: m.sjalv ? text({ sv: `${m.label} (du)`, en: `${m.label} (you)` }) : m.label })),
    ...(ansvarig && !medlemmar?.some((m) => m.id === ansvarig) ? [{ value: ansvarig, label: namn(ansvarig) }] : [])
  ];

  return (
    <div className="w-full max-w-[220px]">
      <Selector
        label={text({ sv: "Ansvarig", en: "Responsible" })}
        isLabelHidden
        size="sm"
        value={ansvarig ?? INGEN}
        onChange={(v) => v && void byt(v)}
        options={val}
        isDisabled={sparar}
        width="100%"
      />
      {fel ? (
        <span role="alert" className="mt-1 block text-[0.8125rem] text-danger">
          {fel}
        </span>
      ) : null}
    </div>
  );
}
