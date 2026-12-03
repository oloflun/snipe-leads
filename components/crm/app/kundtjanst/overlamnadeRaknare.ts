"use client";

import { useCallback, useEffect, useState } from "react";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { antalVantar, type Chatt } from "@/lib/crm/overlamnade";

/**
 * Räknaren på menyposten Överlämnade och kategorin Support (registret:
 * `raknare: "overlamnade"`): samtal där kunden väntar på en människa (steg 5.9).
 *
 * Hämtas vid start och varje minut när fliken syns. Medan vyn Överlämnade är
 * monterad tar räknaren talet ur vyns egen lista (`meddelaOverlamnade`), som läses
 * om var 10:e sekund, och hämtar inte själv. Ett anrop som faller nollställer talet,
 * så att en arbetsyta som inte är aktiverad (eller ett nät som fallit) inte bär
 * ett gammalt tal.
 */
const RAKNARE_MS = 60_000;
const HANDELSE = "snajp:overlamnade";
let monteradeVyer = 0;

/**
 * Listan som senast lästs, för rutan Pågår (components/crm/app/pagar/): räknarens
 * hämtning, och medan vyn Överlämnade är monterad vyns egen (`meddelaOverlamnadeLista`),
 * så att listan aldrig blir gammal medan räknaren vilar. Inget eget anrop. Null innan
 * första läsningen. `LISTHANDELSE` sänds varje gång den byts.
 */
const LISTHANDELSE = "snajp:overlamnade-lista";
let senasteLista: Chatt[] | null = null;
export const overlamnadeLista = () => senasteLista;
/** Vyn lämnar in hela listan varje gång den lästs, i samma form som räknaren publicerar. */
export function meddelaOverlamnadeLista(lista: Chatt[]) {
  senasteLista = lista;
  if (typeof window !== "undefined") window.dispatchEvent(new Event(LISTHANDELSE));
}
export function foljOverlamnadeLista(lyssnare: () => void): () => void {
  window.addEventListener(LISTHANDELSE, lyssnare);
  return () => window.removeEventListener(LISTHANDELSE, lyssnare);
}

/** Vyn säger hur många som väntar, varje gång listan lästs. */
export function meddelaOverlamnade(antal: number) {
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent<number>(HANDELSE, { detail: antal }));
}

/** Vyn är monterad: räknaren hämtar inte själv under tiden. Returnerar avmonteringen. */
export function vynMonterad(): () => void {
  monteradeVyer += 1;
  return () => {
    monteradeVyer -= 1;
  };
}

export function useOverlamnade(aktiv: boolean): number {
  const [antal, setAntal] = useState(0);
  const hamta = useCallback(async () => {
    try {
      const s = await arendeAnrop<{ chattar?: Chatt[] }>("/chattar");
      const lista = Array.isArray(s?.chattar) ? s.chattar : [];
      setAntal(antalVantar(lista));
      meddelaOverlamnadeLista(lista);
    } catch {
      // En räknare som inte går att läsa visar ingenting, inte ett gammalt tal.
      setAntal(0);
    }
  }, []);
  useEffect(() => {
    if (!aktiv) return;
    if (monteradeVyer === 0) void hamta();
    const franVyn = (e: Event) => {
      const d = (e as CustomEvent<number>).detail;
      if (typeof d === "number") setAntal(d);
    };
    window.addEventListener(HANDELSE, franVyn);
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible" && monteradeVyer === 0) void hamta();
    }, RAKNARE_MS);
    return () => {
      window.removeEventListener(HANDELSE, franVyn);
      window.clearInterval(id);
    };
  }, [aktiv, hamta]);
  return aktiv ? antal : 0;
}
