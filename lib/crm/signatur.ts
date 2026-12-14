/**
 * Inställningar › Mejl › Signatur (Sebbe 2026-12-10): typerna, anropen och
 * saneringen i webbläsaren.
 *
 * Backenden (snajp-support/app/api/leads_signatur.py) äger signaturen och
 * sanerar varje sparning med sin tillåtelselista (app/leads/signatur_html.py).
 * Saneringen här är samma lista, för det som klistras in i editorn och för
 * förhandsvisningen: det man ser ska vara det som sparas, inte en Word-stil
 * som försvinner vid sparningen.
 */
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Fotdelar } from "@/lib/crm/signaturfot";

export { FOT_MAX_LANKTEXT, FOT_MAX_RADER, byggEgenFot, fotensRader, fotexempel, likaFot, type Fotdelar, type Fotexempel } from "@/lib/crm/signaturfot";

/** Vilka mejl signaturen läggs under. */
export type Galler = "alla" | "nya" | "uppfoljningar";

/** En signatur som editorn läser den. */
export type Signaturvy = {
  aktiv: boolean;
  html: string;
  galler: Galler;
  /** En äldre fältsignatur, visad omgjord. Den sparas formaterad först när någon sparar. */
  fran_falt: boolean;
};

export type Signaturer = {
  standard: Signaturvy;
  /** Användarnas egna, per användar-id. En säljare får bara sin egen. */
  egna: Record<string, Signaturvy>;
  /** Den inloggades id, eller null för ett anrop utan användare. */
  jag: string | null;
  /** Ägare och admin: får ändra företagets och andras signaturer. */
  far_andra: boolean;
  /**
   * Foten som följer under signaturen i varje utskick, per språk, med provlänken
   * (leads_tools.provfot). Tom när kundregistret saknar underlaget.
   */
  fot?: { sv: string; en: string };
  /** Kunden har den minimala foten (bolaget, org.nr, policylänken, avregistreringen): samma fot till alla adresser. */
  fot_minimal?: boolean;
  /** Foten utan kundens egen: det som går ut när den egna stängs av. Till en namngiven person. */
  fot_standard?: { sv: string; en: string };
  /** Samma fot till en funktionsadress, som info@: utan stycket om personuppgifter. */
  fot_standard_funktion?: { sv: string; en: string };
  /** Snajps fot till en namngiven person i sin hela form, med stycket om personuppgifter, också när kunden har den korta foten. */
  fot_fullstandig?: { sv: string; en: string };
  /** Det fotens editor behöver, eller null när kundregistret saknar underlaget till en fot. */
  fotredigering?: Fotredigering | null;
};

export type Fotredigering = {
  /** Den sparade egna foten, också när den inte gäller just nu (`egen_ur_bruk`), eller null när kunden inte har någon. */
  egen: Fotdelar | null;
  /**
   * Skälet när den sparade egna foten inte gäller just nu och Snajps fot går ut i stället
   * (backendens egen_fot.gallande): namnet eller policylänken har bytts sedan den sparades.
   */
  egen_ur_bruk: "foretagsnamn" | "policylank" | "policytext" | null;
  /** Förvalet när kunden börjar skriva sin egen. */
  standard: Fotdelar;
  foretagsnamn: string;
  /** Tom när kunden saknar policylänk: då går ingen egen fot att spara. */
  policy_url: string;
  /** Avregistreringslänken i förhandsvisningen. Den avregistrerar ingen. */
  provlank: string;
};

export type Fotsvar = Required<Pick<Signaturer, "fot" | "fot_minimal" | "fot_standard" | "fot_standard_funktion" | "fot_fullstandig" | "fotredigering">> & { utkast_uppdaterade: number; policy_url_andrad?: boolean };

/**
 * Sparar foten: kundens egen (`egen: true` med delarna) eller Snajps (`egen: false`), och länken till
 * integritetspolicyn när den skickas med (samma fält i kundregistret som under Företaget).
 */
export const sparaFot = (kropp: { egen: boolean; policy_url?: string } & Partial<Fotdelar>) =>
  irisAnrop<Fotsvar>("/leads/signaturer/fot", { method: "PUT", body: JSON.stringify(kropp) });
export const aterstallFot = () => irisAnrop<Fotsvar>("/leads/signaturer/fot", { method: "DELETE" });

export type Medlem = { id: string; label: string; role: string; sjalv?: boolean };

export type Uppladdad = { id: string; url: string; filnamn: string; mime: string; storlek: number; bild: boolean };

export const TOM: Signaturvy = { aktiv: false, html: "", galler: "alla", fran_falt: false };

export const hamtaSignaturer = () => irisAnrop<Signaturer>("/leads/signaturer");

/** `vem`: "standard" eller en användares id. */
export function sparaSignatur(vem: string, s: { aktiv: boolean; html: string; galler: Galler }) {
  const vag = vem === "standard" ? "/leads/signaturer/standard" : `/leads/signaturer/anvandare/${encodeURIComponent(vem)}`;
  return irisAnrop<Signaturvy>(vag, { method: "PUT", body: JSON.stringify(s) });
}

export function laddaUpp(fil: { filnamn: string; mime: string; data: string }) {
  return irisAnrop<Uppladdad>("/leads/signaturer/filer", { method: "POST", body: JSON.stringify(fil) });
}

/** Testmejlet går till den inloggades egen adress, som servern läser ur sessionen. */
export function skickaTestmejl(s: { html: string; galler: Galler; sprak: "sv" | "en" }) {
  return irisAnrop<{ till: string; avsandare: string | null }>("/leads/signaturer/prov", { method: "POST", body: JSON.stringify(s) });
}

export async function hamtaMedlemmar(): Promise<Medlem[]> {
  const svar = await fetch("/api/snajp-support/leads/medlemmar", { cache: "no-store" });
  if (!svar.ok) return [];
  const kropp = (await svar.json().catch(() => null)) as { medlemmar?: Medlem[] } | null;
  return Array.isArray(kropp?.medlemmar) ? kropp.medlemmar : [];
}

/** Kryssrutorna (nya utskick, uppföljningar) som ett `galler`, eller null när ingen är ikryssad. */
export function gallerUr(nya: boolean, uppfoljningar: boolean): Galler | null {
  if (nya && uppfoljningar) return "alla";
  if (nya) return "nya";
  if (uppfoljningar) return "uppfoljningar";
  return null;
}

export const nyaIkryssad = (g: Galler) => g !== "uppfoljningar";
export const uppfoljningarIkryssad = (g: Galler) => g !== "nya";

// --- Saneringen: samma tillåtelselista som app/leads/signatur_html.py -------------------------

const TILLATNA = new Set(["p", "div", "br", "span", "b", "strong", "i", "em", "u", "s", "a", "img", "ul", "ol", "li", "hr"]);
const BORT_MED_INNEHALL = new Set(["script", "style", "head", "title", "iframe", "object", "embed", "svg", "math", "template", "noscript", "textarea", "select", "button", "meta", "link"]);
const STILAR = new Set([
  "color",
  "background-color",
  "font-size",
  "font-weight",
  "font-style",
  "font-family",
  "text-decoration",
  "text-align",
  "line-height",
  "width",
  "height",
  "max-width",
  "margin",
  "margin-top",
  "margin-bottom",
  "vertical-align"
]);
const STILVARDE = /^[#a-zA-Z0-9 .,%()'"-]{1,120}$/;
const EGEN_FIL = /^\/epost\/signatur\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export const MIN_BREDD = 16;
export const MAX_BREDD = 600;

function renHref(v: string): string | null {
  const t = v.trim();
  if (EGEN_FIL.test(t)) return t;
  if (/^(https?:|mailto:|tel:)/i.test(t) && !/["<>\s]/.test(t)) return t.slice(0, 500);
  return null;
}

function renSrc(v: string): string | null {
  const t = v.trim();
  if (EGEN_FIL.test(t)) return t;
  if (/^https:\/\//i.test(t) && !/["<>\s]/.test(t)) return t.slice(0, 500);
  return null;
}

function renStil(v: string): string {
  return v
    .split(";")
    .map((d) => {
      const i = d.indexOf(":");
      if (i < 0) return null;
      // Understrykningen heter text-decoration-line när webbläsaren skriver den; mejlklienterna läser text-decoration.
      const raa = d.slice(0, i).trim().toLowerCase();
      const namn = raa === "text-decoration-line" ? "text-decoration" : raa;
      const varde = d.slice(i + 1).trim();
      if (!STILAR.has(namn) || !STILVARDE.test(varde)) return null;
      if (varde.includes("(") && !/^rgba?\([0-9 ,.%]+\)$/i.test(varde)) return null;
      return `${namn}:${varde}`;
    })
    .filter(Boolean)
    .join(";");
}

export function klampaBredd(n: number): number {
  return Math.max(MIN_BREDD, Math.min(MAX_BREDD, Math.round(n)));
}

function bygg(nod: Node, dok: Document, ut: Node): void {
  for (const barn of Array.from(nod.childNodes)) {
    if (barn.nodeType === Node.TEXT_NODE) {
      ut.appendChild(dok.createTextNode(barn.textContent ?? ""));
      continue;
    }
    if (barn.nodeType !== Node.ELEMENT_NODE) continue;
    const el = barn as Element;
    const tag = el.tagName.toLowerCase();
    if (BORT_MED_INNEHALL.has(tag)) continue;
    if (!TILLATNA.has(tag)) {
      // Okänd tagg (Words <o:p>, <font>, <table>): innehållet stannar, taggen går.
      bygg(el, dok, ut);
      continue;
    }
    const ny = dok.createElement(tag);
    let stil = renStil(el.getAttribute("style") ?? "");
    if (tag === "a") {
      const href = renHref(el.getAttribute("href") ?? "");
      if (href) ny.setAttribute("href", href);
    }
    if (tag === "img") {
      const src = renSrc(el.getAttribute("src") ?? "");
      if (!src) continue;
      ny.setAttribute("src", src);
      ny.setAttribute("alt", (el.getAttribute("alt") ?? "").slice(0, 200));
      const ur = /(?:^|;)width:(\d+)px/.exec(stil);
      const attr = Number.parseInt(el.getAttribute("width") ?? "", 10);
      const bredd = Number.isFinite(attr) && attr > 0 ? attr : ur ? Number(ur[1]) : null;
      stil = stil
        .split(";")
        .filter((s) => s && !/^(width|height|max-width):/.test(s))
        .join(";");
      if (bredd) {
        const b = klampaBredd(bredd);
        ny.setAttribute("width", String(b));
        stil = `${stil ? `${stil};` : ""}width:${b}px;max-width:100%;height:auto`;
      }
      stil = `${stil ? `${stil};` : ""}border:0`;
    }
    if (stil) ny.setAttribute("style", stil);
    ut.appendChild(ny);
    if (tag !== "img" && tag !== "br" && tag !== "hr") bygg(el, dok, ny);
  }
}

/** Den rena HTML:en, som backenden bygger den. Bara i webbläsaren (DOMParser). */
export function rensaHtml(html: string): string {
  if (typeof window === "undefined" || !html) return "";
  const dok = new DOMParser().parseFromString(`<body>${html}</body>`, "text/html");
  const ut = document.implementation.createHTMLDocument("");
  const rot = ut.createElement("div");
  bygg(dok.body, ut, rot);
  return rot.innerHTML;
}

export { LOGGA_V2_SRC, medNyLogga } from "@/lib/crm/signaturlogga";

/** Har signaturen någon text? En signatur med bara en bild sparas inte (backenden kräver en rad). */
export function harText(html: string): boolean {
  if (typeof window === "undefined") return html.replace(/<[^>]*>/g, "").trim().length > 0;
  const dok = new DOMParser().parseFromString(`<body>${html}</body>`, "text/html");
  return (dok.body.textContent ?? "").replace(/ /g, " ").trim().length > 0;
}

/** Filen som base64 utan prefix, för uppladdningen. */
export function somBase64(blob: Blob): Promise<string> {
  return new Promise((ok, fel) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).replace(/^data:[^,]*,/, ""));
    r.onerror = () => fel(r.error);
    r.readAsDataURL(blob);
  });
}

/**
 * En bild från datorn krymps i webbläsaren när den är större än mejlet behöver (en
 * signaturbild visas aldrig bredare än 600 px; dubbel upplösning för skarpa skärmar).
 * En GIF lämnas som den är, så att en animation behålls.
 */
export async function krympBild(fil: File, maxBredd = 1200): Promise<{ blob: Blob; mime: string; bredd: number }> {
  const url = URL.createObjectURL(fil);
  try {
    const bild = await new Promise<HTMLImageElement>((ok, fel) => {
      const b = new Image();
      b.onload = () => ok(b);
      b.onerror = () => fel(new Error("bild"));
      b.src = url;
    });
    const bredd = bild.naturalWidth || 200;
    if (fil.type === "image/gif" || bredd <= maxBredd) return { blob: fil, mime: fil.type, bredd };
    const skala = maxBredd / bredd;
    const duk = document.createElement("canvas");
    duk.width = maxBredd;
    duk.height = Math.round((bild.naturalHeight || maxBredd) * skala);
    duk.getContext("2d")?.drawImage(bild, 0, 0, duk.width, duk.height);
    const mime = fil.type === "image/jpeg" ? "image/jpeg" : "image/png";
    const blob = await new Promise<Blob>((ok, fel) => duk.toBlob((b) => (b ? ok(b) : fel(new Error("duk"))), mime, 0.9));
    return { blob, mime, bredd: maxBredd };
  } finally {
    URL.revokeObjectURL(url);
  }
}
