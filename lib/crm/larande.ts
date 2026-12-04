/**
 * Lärande i CRM:et (steg 5.11, `/dashboard/larande`, OV-080 till OV-091, SU-061 och
 * SU-132): logiken utan gränssnitt, prövad i larande.test.ts. Ren fil utan
 * beroenden, så att nodens testkörare läser den som den är.
 *
 * Agenterna skriver aldrig själva i underlaget (INV-LEARN-001): supportagenten
 * föreslår kunskapsartiklar ur frågor den inte kunde svara på, Iris
 * marknadsinsikter ur researchvarven. Vyn är människan i loopen. Beteendet är
 * dagens `components/leads/AgentLarande.tsx`; svarens form backendens
 * (`snajp-support/app/api/leads.py`: list_forslag, godkann_forslag, avfard_forslag,
 * list_agent_feedback).
 *
 * Förslagstypen och tolkningen delas med testchatten (lib/crm/chatt.ts), som
 * visar samma förslag i sitt flöde.
 *
 * Sekretess: ett förslag läses bara på sina kända fält (`title`, `content`,
 * `category`, `gap`, `icp_adjustment`, `evidence` som text). Allt annat i
 * `content`, också sådant ur webbplatsbedömningen, ritas aldrig, och en sort
 * vyn inte känner igen visar bara sin rubrik.
 */
import { forslagsinnehall, tolkaJson, type RaForslag } from "./chatt.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Forslag = RaForslag;

/** En dom från teamet (`GET /agent/feedback`, agent_feedback). */
export type Dom = {
  id: string;
  run_id?: string;
  verdict: string;
  comment?: string | null;
  corrected_output?: string | null;
  created_at: string;
};

export type Agentval = "alla" | "support" | "leads";

/** Backendens tak för en lista (`list_agent_suggestions`: 1 till 200). */
export const TAK = 200;

const SLAG: Record<string, Text> = {
  kb_article: { sv: "Kunskapsartikel", en: "Knowledge article" },
  marknadsinsikt: { sv: "Marknadsinsikt", en: "Market insight" }
};

/** Känner vyn igen förslagets sort. Bara då ritas innehållet. */
export const kandSort = (kind: string) => kind in SLAG;

export const slagNamn = (kind: string): Text => SLAG[kind] ?? { sv: "Förslag", en: "Suggestion" };

/** Vem som föreslog: aldrig det råa `support`/`leads` (OV-083 visade det rått). */
export function agentNamn(agent: string | undefined): Text {
  if (agent === "support") return { sv: "Supportagenten", en: "Support agent" };
  if (agent === "leads") return { sv: "Iris", en: "Iris" };
  return { sv: "En agent", en: "An agent" };
}

export function statusNamn(status: string): Text {
  if (status === "godkand") return { sv: "Godkänt", en: "Approved" };
  if (status === "avfard") return { sv: "Avfärdat", en: "Dismissed" };
  return { sv: "Väntar", en: "Waiting" };
}

/** Domens namn (OV-086). En okänd dom står som den heter. */
export function domNamn(verdict: string): Text {
  if (verdict === "good") return { sv: "Bra", en: "Good" };
  if (verdict === "bad") return { sv: "Fel", en: "Wrong" };
  if (verdict === "needs_review") return { sv: "Granska", en: "Review" };
  return { sv: verdict, en: verdict };
}

function innehallet(f: Forslag): Record<string, unknown> {
  return typeof f.content === "string" ? tolkaJson(f.content) : ((f.content ?? {}) as Record<string, unknown>);
}

const text = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);

/**
 * Det förslaget visar. `kand` är falskt för en sort vyn inte känner igen: då
 * står bara rubriken. Beläggen är insiktens citat, bara de som är text.
 */
export function delar(f: Forslag): { kand: boolean; rubrik: string; brodtext: string; belagg: string[]; kategori: string | null } {
  if (!kandSort(f.kind)) return { kand: false, rubrik: f.title, brodtext: "", belagg: [], kategori: null };
  const c = innehallet(f);
  const { rubrik, brodtext } = forslagsinnehall({ ...f, content: c as RaForslag["content"] });
  if (f.kind === "kb_article") return { kand: true, rubrik, brodtext, belagg: [], kategori: text(c.category) };
  const belagg = Array.isArray(c.evidence) ? c.evidence.map(text).filter((b): b is string => b != null) : [];
  return { kand: true, rubrik, brodtext, belagg, kategori: null };
}

/**
 * Det som ändras när förslaget godkänns, som `godkann_forslag` gör det: en
 * kunskapsartikel skapas med artikelns rubrik (annars förslagets), texten och
 * facket (annars Övrigt). En marknadsinsikt ändrar ingenting av sig själv, och en
 * okänd sort lovas ingenting.
 */
export function andring(f: Forslag): { typ: "lagg_till"; rubrik: string; text: string; kategori: string } | null {
  if (f.kind !== "kb_article") return null;
  const c = innehallet(f);
  return { typ: "lagg_till", rubrik: text(c.title) ?? f.title, text: typeof c.content === "string" ? c.content : "", kategori: text(c.category) ?? "ovrigt" };
}

/** Hur många gånger kunderna ställt frågan (del 3). Äldre förslag saknar talet: en gång. */
export function antalFragor(f: Forslag): number {
  const n = innehallet(f).antal;
  return f.kind === "kb_article" && typeof n === "number" && n > 1 ? Math.floor(n) : 1;
}

/** Det kunderna frågar oftast står överst, annars i backendens ordning (nyast först). */
export const oftastForst = (rader: readonly Forslag[]): Forslag[] => [...rader].sort((a, b) => antalFragor(b) - antalFragor(a));

/** Agenten skriver `[fyll i: ...]` där underlaget saknar uppgiften. Backenden tar inte emot artikeln med den kvar. */
export const kvarAttFyllaI = (t: string): boolean => t.toLowerCase().includes("[fyll i");

/**
 * Bara ett väntande förslag går att avgöra. Backenden godkänner bara ur `ny`, så
 * två klick ger en artikel (del 3; förut OV-084).
 */
export const kanAvgoras = (f: Pick<Forslag, "status">) => f.status === "ny";

const efterTid = (a: Forslag, b: Forslag) => (b.created_at ?? "").localeCompare(a.created_at ?? "");

/** Historiken: de godkända och de avfärdade, nyast först. Backenden bär ingen beslutstid, bara när förslaget kom. */
export function historik(godkanda: readonly Forslag[], avfardade: readonly Forslag[]): Forslag[] {
  const sett = new Set<string>();
  return [...godkanda, ...avfardade]
    .filter((f) => {
      if (sett.has(f.id)) return false;
      sett.add(f.id);
      return true;
    })
    .sort(efterTid);
}

export function filtrera<T extends Pick<Forslag, "agent_type">>(rader: readonly T[], agent: Agentval): T[] {
  return agent === "alla" ? [...rader] : rader.filter((f) => f.agent_type === agent);
}

/** Utfallet efter ett beslut, i listans statusrad och kvar efter en omladdning. */
export function beslutsutfall(f: Forslag, handling: "godkann" | "avfard"): Text {
  if (handling === "avfard") return { sv: "Förslaget är avfärdat.", en: "The suggestion is dismissed." };
  const a = andring(f);
  if (a) return { sv: `Artikeln ”${a.rubrik}” finns nu i kunskapsbasen.`, en: `The article “${a.rubrik}” is now in the knowledge base.` };
  if (f.kind === "marknadsinsikt") {
    return {
      sv: "Insikten är godkänd. Målgruppen ändrar ni själva under Inställningar, Iris.",
      en: "The insight is approved. You change the target group yourselves under Settings, Iris."
    };
  }
  return { sv: "Förslaget är godkänt.", en: "The suggestion is approved." };
}

/** Var förslaget står i de lästa listorna: väntar, avgjort, eller finns inte bland de 200 senaste. */
export type Forslagslage = "ny" | "godkand" | "avfard" | "okand";

export function forslagslage(id: string, vantar: readonly Forslag[], avgjorda: readonly Forslag[]): Forslagslage {
  if (vantar.some((f) => f.id === id)) return "ny";
  const a = avgjorda.find((f) => f.id === id);
  if (a?.status === "godkand" || a?.status === "avfard") return a.status;
  return "okand";
}

/**
 * Beslutet så som vyn vet det, i historiken. Backenden sätter `godkand` FÖRE
 * inbäddningen och `add_kb_article` (`leads.py:godkann_forslag`), så ett fel där
 * ger ett godkänt förslag utan artikel: vyn lovar inte att artikeln skapades.
 */
export function beslutstext(f: Pick<Forslag, "status" | "kind">): Text {
  if (f.status === "avfard") return { sv: "Avfärdat. Samma lucka kan föreslås igen.", en: "Dismissed. The same gap can be suggested again." };
  if (f.kind === "kb_article") {
    return {
      sv: "Godkänt. Med godkännandet ska artikeln ha lagts i kunskapsbasen. Syns den inte där, lägg in den själv.",
      en: "Approved. With the approval, the article should have been added to the knowledge base. If it is not there, add it yourself."
    };
  }
  if (f.kind === "marknadsinsikt") return { sv: "Godkänt. Målgruppen ändras i Inställningar, Iris.", en: "Approved. The target group is changed in Settings, Iris." };
  return { sv: "Godkänt.", en: "Approved." };
}

/** Förslaget avgjordes någon annanstans (en annan flik, ett svar som tappades): inget nytt beslut skickas. */
export function redanAvgjort(lage: "godkand" | "avfard"): Text {
  return lage === "godkand"
    ? { sv: "Förslaget är redan godkänt, så inget nytt beslut skickades. Beslutet står nedan.", en: "The suggestion is already approved, so no new decision was sent. The decision is shown below." }
    : { sv: "Förslaget är redan avfärdat, så inget nytt beslut skickades. Beslutet står nedan.", en: "The suggestion is already dismissed, so no new decision was sent. The decision is shown below." };
}

/**
 * Efter ett fel vid beslutet läses listorna om. Står förslaget då som avgjort
 * registrerades beslutet trots felet: ett godkänt kunskapsförslag kan sakna sin
 * artikel (statusen sätts före artikeln). `null`: beslutet registrerades inte.
 */
export function efterFel(f: Pick<Forslag, "kind">, handling: "godkann" | "avfard", lage: Forslagslage): { text: Text; ton: "varning" | "ok" } | null {
  if (lage === "godkand" && handling === "godkann" && f.kind === "kb_article") {
    return {
      text: {
        sv: "Godkännandet registrerades, men något gick fel efteråt, så artikeln kan saknas. Kontrollera den i kunskapsbasen.",
        en: "The approval was registered, but something went wrong afterwards, so the article may be missing. Check it in the knowledge base."
      },
      ton: "varning"
    };
  }
  if (lage === "godkand") return { text: { sv: "Godkännandet registrerades.", en: "The approval was registered." }, ton: "ok" };
  if (lage === "avfard") return { text: { sv: "Förslaget står som avfärdat.", en: "The suggestion is dismissed." }, ton: "ok" };
  return null;
}

/** `?forslag=` pekar på något som inte står i listorna. */
export const OKANT_FORSLAG: Text = {
  sv: "Förslaget finns inte, eller ligger utanför de 200 senaste.",
  en: "The suggestion does not exist, or is outside the latest 200."
};

/** Laddningsfelet (OV-089): 5xx som att tjänsten inte svarar, annars med statusen. */
export function laddfel(status: number): Text {
  if (status >= 500) return { sv: "Tjänsten svarar inte. Försök igen om en minut.", en: "The service is not responding. Try again in a minute." };
  return { sv: `Kunde inte hämta förslagen (status ${status}).`, en: `Could not fetch the suggestions (status ${status}).` };
}
