/**
 * Iris kampanjer och erbjudanden i CRM:et (steg 4.10): typerna och anropen mot
 * samma ändpunkter som dagens Leads › Erbjudanden (components/leads/Kampanjer.tsx,
 * IrisErbjudanden.tsx). Backend: snajp-support/app/api/leads_kampanjer.py och
 * leads.py (`/leads/erbjudanden`).
 *
 * - `GET  /leads/kampanjer` → `{ kampanjer, listor, korningar }`
 * - `GET  /leads/kampanjer/{id}` → kampanjen med `utfall` och `poster` (en rad per mottagare)
 * - `POST /leads/kampanjer` `{ namn, amne, text, list_id | job_id }` → 202, köningen går i bakgrunden
 * - `POST /leads/kampanjer/{id}/skicka-jobb` → 202 `{ job_id }`, förloppet med `GET /leads/jobb/{id}`
 * - `GET|PUT /leads/erbjudanden`
 *
 * Demolänkens klick och besök har ingen kundväg (SEC-08, Antons beslut 2026-11-29): de läses
 * bara av Admin-översikten, genom adminproxyn (`GET /api/admin/tenants/{id}/demolank`,
 * components/crm/app/admin/Demolank.tsx). Typerna står här för att formen är densamma.
 *
 * Ingen affärslogik här: talen räknas av servern, klienten visar dem.
 */
import { CrmFel } from "@/lib/crm/api";
import type { Kravsvar } from "@/lib/crm/beredskap";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Localized } from "@/lib/i18n";

export type Kampanjutfall = { koade: number; vantar: number; skickade: number; svar: number; stoppade: number };
export type Kampanjstatus = "pagar" | "klar" | "fel" | "avbruten";
export type Kampanj = {
  id: string;
  namn: string;
  amne: string;
  text: string;
  kalla: { namn: string; list_id?: string | null; job_id?: string | null };
  skapad: string;
  status: Kampanjstatus;
  totalt: number;
  hoppade?: Record<string, number>;
  fel?: string;
  utfall: Kampanjutfall | null;
};
export type Kampanjkalla = { id: string; titel: string | null; kalla: string | null; antal: number };
export type Kampanjkorning = { job_id: string; datum: string; levererade: number | null };
export type Kampanjsvar = { kampanjer: Kampanj[]; listor: Kampanjkalla[]; korningar: Kampanjkorning[] };
/** En mottagare (storage.kampanjens_poster). */
export type Kampanjpost = {
  queue_item_id: string | null;
  prospect_id?: string | null;
  status: string | null;
  company_name: string | null;
  email: string | null;
  sent_at?: string | null;
  svar?: boolean | null;
};
export type Kampanjdetalj = Kampanj & { utfall: Kampanjutfall; poster: Kampanjpost[] };

export const KAMPANJSTATUS: Record<Kampanjstatus, Localized> = {
  pagar: { sv: "Köar utkast", en: "Queuing drafts" },
  klar: { sv: "Klar", en: "Done" },
  fel: { sv: "Avbröts av ett fel", en: "Stopped by an error" },
  avbruten: { sv: "Avbröts innan alla köats", en: "Stopped before all were queued" }
};

/** En mottagares läge i klartext (queue-statusen ur kampanjens poster). */
export function postlage(p: Kampanjpost): Localized {
  if (p.svar) return { sv: "Har svarat", en: "Has replied" };
  if (p.sent_at) return { sv: "Skickat", en: "Sent" };
  if (p.status === "awaiting_review") return { sv: "Väntar på dig", en: "Waiting for you" };
  if (p.status === "blocked") return { sv: "Stoppat", en: "Stopped" };
  if (p.status === "approved" || p.status === "queued") return { sv: "Godkänt, i kön", en: "Approved, in the queue" };
  if (p.status === "rejected") return { sv: "Avvisat", en: "Rejected" };
  return { sv: "Köat", en: "Queued" };
}

export const hamtaKampanjer = () => irisAnrop<Kampanjsvar>("/leads/kampanjer");
export const hamtaKampanj = (id: string) => irisAnrop<Kampanjdetalj>(`/leads/kampanjer/${encodeURIComponent(id)}`);
export const skapaKampanj = (k: { namn: string; amne: string; text: string; list_id?: string; job_id?: string }) =>
  irisAnrop<Kampanj>("/leads/kampanjer", { method: "POST", body: JSON.stringify(k) });

/** Varför kampanjen hoppade över bolag, i serverns ord (leads_kampanjer.py: hoppa), på båda språken. */
export const HOPPSKAL: Record<string, Localized> = {
  "ingen mejladress": { sv: "ingen mejladress", en: "no email address" },
  "har redan ett utkast som väntar": { sv: "har redan ett utkast som väntar", en: "already has a draft waiting" }
};

// ---------------------------------------------------------------------------
// Utskicket (LU-162): ett serverjobb med förlopp
// ---------------------------------------------------------------------------

export type Utskicksforlopp = { klara: number; totalt: number };
/** `krav` på ett stoppat bolag: kravet bakom stoppet (mejlvalet, företagsnamnet), med vägen till fältet. */
export type Utskicksutfall = { skickade: number; vantar_pa_fonstret: number; stoppade: { company_name: string | null; skal: string | null; krav?: Kravsvar | null }[] };
type Jobbsvar = { status?: string; forlopp?: Utskicksforlopp | null; result?: Partial<Utskicksutfall> | null; error?: string | null };

/** Startar utskicket av kampanjens väntande utkast. 202 med jobbets id. */
export const startaKampanjutskick = (id: string) =>
  irisAnrop<{ job_id: string }>(`/leads/kampanjer/${encodeURIComponent(id)}/skicka-jobb`, { method: "POST" });

const vila = (ms: number, signal: AbortSignal) =>
  new Promise<void>((klar) => {
    const t = window.setTimeout(klar, ms);
    signal.addEventListener(
      "abort",
      () => {
        window.clearTimeout(t);
        klar();
      },
      { once: true }
    );
  });

/**
 * Följer utskicket (`GET /leads/jobb/{id}`) varje sekund tills det är klart, som
 * dagens `lib/leads/utskicksjobb.ts:foljUtskick`, men `signal` avbryter följningen
 * (vyn lämnas). Jobbet går vidare på servern ändå. Fem hämtningar i rad som faller
 * ger ett fel; en enstaka hoppas över (`taligHamtning`). Felen är `CrmFel`, så att
 * vyn visar dem på ett språk.
 */
export async function foljKampanjutskick(jobb: string, vidForlopp: (f: Utskicksforlopp) => void, signal: AbortSignal): Promise<Utskicksutfall | null> {
  let felIRad = 0;
  // En timme: ett utskick på flera hundra mejl ryms med marginal.
  for (let varv = 0; varv < 3600 && !signal.aborted; varv += 1) {
    let svar: Jobbsvar | null = null;
    try {
      svar = await irisAnrop<Jobbsvar>(`/leads/jobb/${encodeURIComponent(jobb)}`, { signal });
      felIRad = 0;
    } catch (e) {
      if (signal.aborted) return null;
      felIRad += 1;
      if (felIRad >= 5) throw e;
    }
    if (svar?.forlopp) vidForlopp(svar.forlopp);
    if (svar?.status === "completed") {
      return { skickade: svar.result?.skickade ?? 0, vantar_pa_fonstret: svar.result?.vantar_pa_fonstret ?? 0, stoppade: svar.result?.stoppade ?? [] };
    }
    if (svar?.status === "failed") {
      throw new CrmFel(
        svar.error
          ? { sv: svar.error, en: svar.error }
          : { sv: "Utskicket gick inte att slutföra. Det som hann skickas är skickat.", en: "The send could not be completed. What was already sent stays sent." },
        500,
        null
      );
    }
    await vila(1000, signal);
  }
  if (signal.aborted) return null;
  throw new CrmFel({ sv: "Utskicket pågår fortfarande. Ladda om sidan för att se läget.", en: "The send is still running. Reload the page to see where it stands." }, 0, null);
}

// ---------------------------------------------------------------------------
// Erbjudanden (LU-174 och erbjudandenas A/B)
// ---------------------------------------------------------------------------

export type Form = "rak" | "fraga";
export type Arm = {
  nyckel: string;
  namn: string;
  utkast: number;
  skickade: number;
  svar: number;
  positiva: number;
  moten: number;
  ja?: number;
  nej?: number;
  kanske?: number;
  klick?: number;
  besok?: number;
  svarsfrekvens: number | null;
  positiv_andel: number | null;
  ja_andel?: number | null;
  nej_andel?: number | null;
  kanske_andel?: number | null;
  klick_andel?: number | null;
  besok_andel?: number | null;
  lage: "leder" | "for_tidigt";
};
export type Demo = string | Record<string, string> | null;
export type Erbjudandesvar = {
  katalog: { nyckel: string; namn: string; form: Form; egen: boolean }[];
  produkter: string[];
  aktiva: { nyckel: string; vikt: number }[];
  villkor: Record<string, string | Record<string, string>>;
  egna: Record<string, { namn: string; form: Form }>;
  demo?: Demo;
  /** Länken till kundens egen sajt (tillägget webblank), samma form som demo. */
  webbplats?: Demo;
  resultat: { armar: Arm[]; ledare: string | null; min_skickade: number; strukturer?: Arm[]; struktur_ledare?: string | null; struktur_p_varde?: number | null };
};
export type Erbjudanderad = { nyckel: string; namn: string; form: Form; egen: boolean; pa: boolean; vikt: number; villkor: Record<string, string> };

export const VILLKOR_MAX = 600;
export const URL_MAX = 300;
export const NAMN_MAX = 60;
/** Fältnyckeln när kunden saknar produkter: en text för alla. */
export const ALLA = "";

/** Fälten per erbjudande: ett per produkt, eller ett för alla när produkter saknas. */
export const faltnycklar = (s: Erbjudandesvar) => (s.produkter.length ? s.produkter : [ALLA]);

const perNyckel = (sparat: string | Record<string, string> | null | undefined, p: string) => {
  if (typeof sparat === "string") return sparat;
  return Object.entries(sparat ?? {}).find(([n]) => n.toLowerCase() === p.toLowerCase())?.[1] ?? "";
};

/** Raderna ur svaret, som dagens vy (IrisErbjudanden.radernaAv). */
export function radernaAv(s: Erbjudandesvar): Erbjudanderad[] {
  const vikter = new Map(s.aktiva.map((a) => [a.nyckel, a.vikt]));
  return s.katalog.map(({ nyckel, namn, form, egen }) => ({
    nyckel,
    namn,
    form,
    egen,
    pa: (vikter.get(nyckel) ?? 0) > 0,
    vikt: vikter.get(nyckel) ?? 1,
    villkor: Object.fromEntries(faltnycklar(s).map((p) => [p, perNyckel(s.villkor[nyckel], p)]))
  }));
}

export function demofaltAv(s: Erbjudandesvar): Record<string, string> {
  return Object.fromEntries(faltnycklar(s).map((p) => [p, perNyckel(s.demo ?? null, p)]));
}

/** Hela inställningen att spara, i PUT-ändpunktens form (ErbjudandenRequest). */
export function sparkropp(s: Erbjudandesvar, rader: Erbjudanderad[], demofalt: Record<string, string>) {
  return {
    aktiva: rader.filter((r) => r.pa).map((r) => ({ nyckel: r.nyckel, vikt: Math.min(10, Math.max(0, Math.round(r.vikt))) })),
    villkor: Object.fromEntries(rader.map((r) => [r.nyckel, s.produkter.length ? r.villkor : (r.villkor[ALLA] ?? "")])),
    egna: Object.fromEntries(rader.filter((r) => r.egen).map((r) => [r.nyckel, { namn: r.namn.trim(), form: r.form }])),
    demo: s.produkter.length
      ? Object.fromEntries(Object.entries(demofalt).map(([p, v]) => [p, v.trim()] as const).filter(([, v]) => v))
      : (demofalt[ALLA] ?? "").trim()
  };
}

export const hamtaErbjudanden = () => irisAnrop<Erbjudandesvar>("/leads/erbjudanden");
/** `webbplats`: länken till kundens egen sajt (tillägget webblank, lib/crm/iris/webblank.ts). Utelämnad behåller backenden den sparade. */
export const sparaErbjudanden = (kropp: ReturnType<typeof sparkropp> & { webbplats?: string | Record<string, string> }) =>
  irisAnrop<Erbjudandesvar>("/leads/erbjudanden", { method: "PUT", body: JSON.stringify(kropp) });

/** Katalogens tre erbjudanden med namn och förklaring. Egna erbjudanden bär kundens namn. */
export const KATALOG: Record<string, { namn: Localized; om: Localized; exempel: Localized }> = {
  gratis_prov: {
    namn: { sv: "Testa gratis", en: "Try it free" },
    om: { sv: "Mottagaren får ett färdigt resultat innan något är bestämt.", en: "The recipient gets a finished result before anything is decided." },
    exempel: {
      sv: "Till exempel: Fem kvalificerade leads med färdiga första mejl, utan kostnad. Handling: vill de ha dem räcker ett svar på mejlet.",
      en: "For example: Five qualified leads with ready first emails, free of charge. Action: if they want them, a reply to the email is enough."
    }
  },
  garanti: {
    namn: { sv: "Garanti", en: "Guarantee" },
    om: { sv: "Ni tar risken: nås inte resultatet får de mer tid utan kostnad.", en: "You carry the risk: if the result is not reached, they get more time free of charge." },
    exempel: {
      sv: "Till exempel: Minst 10 nya kunddialoger inom 90 dagar, annars förlänger vi provperioden utan kostnad.",
      en: "For example: At least 10 new customer conversations within 90 days, or we extend the trial free of charge."
    }
  },
  pilot: {
    namn: { sv: "Begränsad pilot", en: "Limited pilot" },
    om: { sv: "Ett fåtal platser och ett pris som inte erbjuds igen, med ett ärligt skäl.", en: "A few places and a price that will not be offered again, with an honest reason." },
    exempel: {
      sv: "Till exempel: 20 företag i en pilot, två månader utan kostnad, sedan 50 % rabatt för den som stannar.",
      en: "For example: 20 companies in a pilot, two months free of charge, then 50% off for those who stay."
    }
  }
};

export const FORMER: Record<Form, { namn: Localized; om: Localized }> = {
  rak: {
    namn: { sv: "Form A, rakt på", en: "Form A, straight to the point" },
    om: { sv: "Utmaningen i deras arbete, vad agenten gör, erbjudandet och en inbjudan.", en: "The challenge in their work, what the agent does, the offer and an invitation." }
  },
  fraga: {
    namn: { sv: "Form B, med en fråga", en: "Form B, with a question" },
    om: { sv: "Som A, men efter ingången en fråga om vilket av två moment som tar mest tid för dem.", en: "Like A, but after the opening a question about which of two tasks takes them the most time." }
  }
};

/** Andel som heltalsprocent, eller streck när den inte är räknad. */
export const procent = (andel: number | null | undefined) => (andel == null ? "-" : `${Math.round(andel * 100)} %`);

// ---------------------------------------------------------------------------
// Demobesöken (LU-174)
// ---------------------------------------------------------------------------

export type Besokare = {
  prospect_id: string | null;
  foretag: string;
  kontakt: string | null;
  /** Mottagarens adress: prospektets, som tråden och därmed tokenen går till (2026-12-03). */
  epost?: string | null;
  erbjudande: string | null;
  struktur: "a" | "b" | null;
  klick: number;
  forsta_klick?: string | null;
  senaste_klick: string | null;
  besok: number;
  forsta_besok?: string | null;
  senaste_besok: string | null;
  skanner_misstankt: boolean;
  /** Mottagarens adress har ett konto skapat efter länken. Null när frågan inte gick att ställa. */
  konto?: boolean | null;
};
/** Demolänkens mått per erbjudande (`armar`) och utkaststruktur (`strukturer`), leads.py:demolankslage. */
export type Demolanksarm = { nyckel: string; namn: string; skickade: number; klick: number; besok: number; klick_andel: number | null; besok_andel: number | null };
/**
 * Svaret från `GET /api/admin/tenants/{id}/demolank?limit=` (admin.py:tenant_demolank → leads.py:demolankslage).
 * Kundens väg `GET /leads/demobesok` är borttagen (SEC-08): anropet görs i components/crm/app/admin/Demolank.tsx.
 */
export type Besokssvar = {
  besokare: Besokare[];
  /** `konton`: mottagare som skapat konto efter länken (leads.py:demolankslage). Null eller saknas när talet är okänt. */
  totalt: { lankar: number; klickade: number; besokta: number; konton?: number | null };
  resultat?: { armar: Demolanksarm[]; strukturer: Demolanksarm[] };
};
