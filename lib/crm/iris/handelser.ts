/**
 * Bolagets händelser på ett lead (planen P9, migration 204).
 *
 * Det som hänt hos bolaget, var och en med källa: platsannonser på arbetsgivarens org.nr
 * (Platsbanken), pressmeddelanden ur bolagets eget pressrum, en nyhetssökning och (bakom en
 * avslagen brytare) inlägg på bolagets egen LinkedIn-sida. Backenden sparar bara poster med
 * adress (snajp-support/app/leads/sources/handelser.py); här blir bara http(s) en länk.
 */
import type { Localized } from "@/lib/i18n";

export type Handelsefalt = {
  handelser?: { typ?: string | null; rubrik?: string | null; datum?: string | null; adress?: string | null; kalla?: string | null }[] | null;
};

export type Handelse = {
  /** Typen som backenden sparat den (platsannons, pressmeddelande, nyhet, linkedin). */
  slag: string;
  typ: Localized;
  rubrik: string;
  datum: string | null;
  adress: string;
  kalla: Localized;
  /** Värdnamnet utan www., så att det syns vart länken går. */
  doman: string;
};

export const HANDELSETYP: Record<string, Localized> = {
  platsannons: { sv: "Platsannons", en: "Job ad" },
  pressmeddelande: { sv: "Pressmeddelande", en: "Press release" },
  nyhet: { sv: "Nyhet", en: "News" },
  linkedin: { sv: "LinkedIn-inlägg", en: "LinkedIn post" },
};

export const HANDELSEKALLA: Record<string, Localized> = {
  jobtech: { sv: "Platsbanken", en: "Platsbanken" },
  mynewsdesk: { sv: "Mynewsdesk", en: "Mynewsdesk" },
  nyhetssokning: { sv: "Nyhetssökning", en: "News search" },
  apify: { sv: "LinkedIn via Apify", en: "LinkedIn via Apify" },
};

/** Samma tak som backenden (handelser.MAX_PER_BOLAG). */
export const MAX_HANDELSER = 5;

const som = (v: string): Localized => ({ sv: v, en: v });

function sakerAdress(v: unknown): { adress: string; doman: string } | null {
  if (typeof v !== "string") return null;
  try {
    const url = new URL(v.trim());
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    return { adress: url.toString(), doman: url.hostname.replace(/^www\./, "") };
  } catch {
    return null;
  }
}

/** Händelserna som panelen visar, nyast först som backenden sparat dem. Tom lista = inget avsnitt. */
export function handelser(post: Handelsefalt): Handelse[] {
  if (!Array.isArray(post.handelser)) return [];
  const ut: Handelse[] = [];
  for (const h of post.handelser) {
    if (!h || typeof h !== "object") continue;
    const rubrik = typeof h.rubrik === "string" ? h.rubrik.trim() : "";
    const lank = sakerAdress(h.adress);
    if (!rubrik || !lank) continue;
    const typ = typeof h.typ === "string" ? h.typ : "";
    const kalla = typeof h.kalla === "string" ? h.kalla : "";
    ut.push({
      slag: typ,
      typ: HANDELSETYP[typ] ?? som(typ),
      rubrik,
      datum: typeof h.datum === "string" && h.datum ? h.datum : null,
      adress: lank.adress,
      kalla: HANDELSEKALLA[kalla] ?? som(kalla),
      doman: lank.doman,
    });
    if (ut.length >= MAX_HANDELSER) break;
  }
  return ut;
}
