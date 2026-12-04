/**
 * Fält och listor som bara förhandsvisningen bär, aldrig den publika demon (steg 5.22).
 *
 * Registret är tomt tills Forhandsvisning.tsx hämtar modulen som fyller det, med en
 * dynamisk import som bara görs när sidan INTE är den publika demon (/demo). Så
 * följer varken datan eller reglerna för den hemliga bedömningen med i demons kod
 * (CLAUDE.md, Antons beslut 2026-10-08): svarsfilerna här frågar bara registret, och
 * i demon svarar det ingenting. Modulen bor i svar/webbforhand.ts.
 */
import type { Lista } from "@/lib/crm/iris/listor";

export type Forhandstillagg = {
  /** Extra fält på ett Iris-leads listrad (svar/iris.ts), eller null. */
  listrad?: (id: string) => Record<string, unknown> | null;
  /** Extra fält på hela prospektet (svar/iris.ts), eller null. */
  prospekt?: (id: string) => Record<string, unknown> | null;
  /** Listraden utan de extra fälten (dölj-läget och kopian till säljlistan, svar/listor.ts). */
  rensa?: <T extends object>(rad: T) => T;
  /** Ska listornas rader visas utan de extra fälten just nu? */
  dold?: () => boolean;
  /** Syns listan för den som tittar? Saknas svaret syns den. */
  listaSyns?: (lista: Lista) => boolean;
};

export const FORHANDSTILLAGG: Forhandstillagg = {};
