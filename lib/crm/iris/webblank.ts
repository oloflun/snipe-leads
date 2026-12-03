/**
 * Tillägget Spårad webbplatslänk (`webblank`) i gränssnittet: typer, anrop och de rena reglerna
 * som Erbjudanden och leadets historik läser. Grinden som räknas sitter i backenden
 * (app/leads/webblank.py, app/api/leads.py: `webblankslage`, `webblank_grind`): utan tillägget
 * svarar `GET /leads/webblank` bara `{ tillagg: false }`. Hela kedjan: docs/crm/SPARAD-LANK.md.
 */

import type { Localized } from "../../i18n.tsx";

/** Samma som kampanjer.ts: fältnyckeln när kunden saknar produkter, och adressens längd. Utan import, så att filen går att testa med node. */
const ALLA = "";
const URL_MAX = 300;

export type Webbbesokare = {
  prospect_id: string | null;
  foretag: string | null;
  kontakt: string | null;
  /** Mottagarens adress: prospektets, som tråden och därmed länken gick till. */
  epost: string | null;
  erbjudande: string | null;
  klick: number;
  besok: number;
  forsta_klick: string | null;
  senaste_klick: string | null;
  forsta_besok: string | null;
  senaste_besok: string | null;
  skanner_misstankt: boolean;
};

export type Webblanksvar =
  | { tillagg: false }
  | {
      tillagg: true;
      webbplats?: string | Record<string, string> | null;
      produkter: string[];
      /** Raden kunden klistrar in på sin sajt, eller null när den publika adressen saknas. */
      skriptrad: string | null;
      /** När skriptet senast hördes av (provlänken eller en mottagare), eller null. */
      skript_hort: string | null;
      besokare: Webbbesokare[];
      totalt: { lankar: number; klickade: number; besokta: number };
    };

/** Vägarna (anropen görs med `irisAnrop` i komponenten). */
export const WEBBLANK_VAG = "/leads/webblank";
export const PROVLANK_VAG = "/leads/webblank/prov";

/** Fälten i dialogen: ett per produkt, eller ett för alla när produkter saknas. */
export function webbfaltAv(produkter: readonly string[], sparat: string | Record<string, string> | null | undefined): Record<string, string> {
  const nycklar = produkter.length ? produkter : [ALLA];
  return Object.fromEntries(
    nycklar.map((p) => [
      p,
      typeof sparat === "string" ? sparat : (Object.entries(sparat ?? {}).find(([n]) => n.toLowerCase() === p.toLowerCase())?.[1] ?? "")
    ])
  );
}

/** Fälten i PUT /leads/erbjudanden:s form (`webbplats`): en adress, eller {produkt: adress}. Tomt tar bort. */
export function webbkropp(produkter: readonly string[], falt: Record<string, string>): string | Record<string, string> {
  if (!produkter.length) return (falt[ALLA] ?? "").trim().slice(0, URL_MAX);
  return Object.fromEntries(
    Object.entries(falt)
      .map(([p, v]) => [p, v.trim().slice(0, URL_MAX)] as const)
      .filter(([, v]) => v)
  );
}

/** Har kunden angett någon adress? */
export function harAdress(sparat: string | Record<string, string> | null | undefined): boolean {
  return typeof sparat === "string" ? sparat.trim() !== "" : Object.values(sparat ?? {}).some((v) => v.trim() !== "");
}

/** Skriptets läge, för texten i dialogen. */
export type Skriptlage = "hort" | "inte_hort";
export const skriptlage = (s: { skript_hort: string | null }): Skriptlage => (s.skript_hort ? "hort" : "inte_hort");

/**
 * Hur en besökare står i listan. Ett klick visas aldrig som ett besök: utan skriptets besök står
 * raden som "öppnade länken", och ett klick som bara kan vara ett e-postskydd säger det.
 */
export type Besoksrad = "besokt" | "oppnad" | "skanner";
export function besoksrad(b: Pick<Webbbesokare, "besok" | "klick" | "skanner_misstankt">): Besoksrad {
  if (b.besok > 0) return "besokt";
  return b.skanner_misstankt ? "skanner" : "oppnad";
}

export const BESOKSRAD: Record<Besoksrad, Localized> = {
  besokt: { sv: "Besökte er webbplats", en: "Visited your website" },
  oppnad: { sv: "Öppnade länken, utan att röra sidan", en: "Opened the link, without touching the page" },
  skanner: { sv: "Bara öppnad, troligen e-postskydd", en: "Only opened, likely email security" }
};

/** Leadets historik: händelsen `webbesok` bär "besok" eller "klick" som rubrik. */
export function webbhandelse(rubrik: string): Localized {
  return rubrik === "besok"
    ? { sv: "Besökte er webbplats", en: "Visited your website" }
    : { sv: "Öppnade länken till er webbplats", en: "Opened the link to your website" };
}
