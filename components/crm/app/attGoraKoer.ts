"use client";

import { useCallback, useEffect, useState } from "react";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import {
  inkorgsrader,
  kandSumma,
  kolage,
  koerFor,
  kovag,
  kvittorader,
  samtalsantal,
  utkastrader,
  type Inkorgsrad,
  type Ko,
  type Kolage,
  type Korad,
  type Kvittopost,
  type Utkastpost
} from "@/lib/crm/attgora";

/**
 * Att görs köer (steg 5.10), lästa genom proxyn (`/api/snajp-support/...`) med
 * samma ändpunkter som dagens Att göra. Delas av vyn (AttGoraVy.tsx) och räknaren
 * på menyposten, så att de räknar likadant.
 */
export async function hamtaKo(ko: Ko): Promise<{ rader: Korad[]; lage: NonNullable<Kolage> }> {
  const vag = kovag(ko);
  if (ko === "samtal") {
    const s = await arendeAnrop<{ aterkoppling?: number; ring?: number }>(vag);
    return { rader: [], lage: kolage("samtal", [], samtalsantal(s)) as NonNullable<Kolage> };
  }
  if (ko === "utkast") {
    const s = await arendeAnrop<{ items?: Utkastpost[] }>(vag);
    const rader = utkastrader(Array.isArray(s?.items) ? s.items : []);
    return { rader, lage: kolage(ko, rader) as NonNullable<Kolage> };
  }
  if (ko === "kvitton") {
    const s = await arendeAnrop<{ kvitton?: Kvittopost[] }>(vag);
    const rader = kvittorader(Array.isArray(s?.kvitton) ? s.kvitton : []);
    return { rader, lage: kolage(ko, rader) as NonNullable<Kolage> };
  }
  const s = await arendeAnrop<{ emails?: Inkorgsrad[] }>(vag);
  const rader = inkorgsrader(ko, Array.isArray(s?.emails) ? s.emails : []);
  return { rader, lage: kolage(ko, rader) as NonNullable<Kolage> };
}

const RAKNARE_MS = 60_000;
const HANDELSE = "snajp:attgora";

/** Vyn säger vad den räknat, varje gång en kö lästs om, så att menypostens tal följer med. */
export function meddelaAttGora(antal: number) {
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent<number>(HANDELSE, { detail: antal }));
}

/**
 * Räknaren på menyposten Att göra (registret: `raknare: "attgora"`): summan av det
 * som är känt i köerna arbetsytan har. Hämtar bara när `aktiv` (posten står i
 * menyn, inloggad och inte demo), vid start och varje minut när fliken syns.
 * En kö som inte går att läsa bidrar inte, i stället för att ta talet med sig.
 */
export function useAttGoraRaknare(aktiv: boolean): number {
  const { products } = useDashboard();
  const koer = koerFor(products).join(",");
  const [antal, setAntal] = useState(0);
  const hamta = useCallback(async () => {
    const lista = koer ? (koer.split(",") as Ko[]) : [];
    const svar = await Promise.allSettled(lista.map((k) => hamtaKo(k)));
    const lage: Partial<Record<Ko, Kolage>> = {};
    svar.forEach((s, i) => {
      lage[lista[i]] = s.status === "fulfilled" ? s.value.lage : null;
    });
    setAntal(kandSumma(lage, lista));
  }, [koer]);
  useEffect(() => {
    if (!aktiv) return;
    void hamta();
    const franVyn = (e: Event) => {
      const d = (e as CustomEvent<number>).detail;
      if (typeof d === "number") setAntal(d);
    };
    window.addEventListener(HANDELSE, franVyn);
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void hamta();
    }, RAKNARE_MS);
    return () => {
      window.removeEventListener(HANDELSE, franVyn);
      window.clearInterval(id);
    };
  }, [aktiv, hamta]);
  return aktiv ? antal : 0;
}
