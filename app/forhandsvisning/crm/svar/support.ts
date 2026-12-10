/**
 * Förhandsvisningens svar för supportagentens inställningar (steg 5.3), i
 * backendens form:
 *
 * - `GET /rules` → `{ rules: [{ category, label, mode }] }`; `PUT /rules` `{ category, mode }` →
 *   `{ category, mode }`, 422 "Okänt fack." (snajp-support/app/api/rules.py).
 * - `GET`/`PUT /support/config` → värdena med `options` och `orsaker`; PUT slår ihop fältvis
 *   och svarar med allt, pydantics 422 för okända fält och ämnesområde över 600 tecken
 *   (api/support_config.py, schemas.SupportConfigRequest).
 * - `GET /agent/onskemal/support`, `POST .../forhandsgranska`, `PUT`, `POST .../aterstall/{id}`
 *   (api/leads.py), med supportagentens egna versioner.
 * - `GET /inbox/mailboxes` → `{ mailboxes, kan_synka }` utan lösenord; `GET /inbox/mailboxes/upptack`
 *   → `{ provider, host, leverantor, guide }`; `POST /inbox/mailboxes` → `{ connected, mailbox }`,
 *   422 när inloggningen nekas (Googles längdbesked), 400 för okänd leverantör utan värd;
 *   `DELETE /inbox/mailboxes/{id}` → `{ deleted }` eller 404 "Inkorgen finns inte.";
 *   `POST /inbox/sync` → `{ fetched, processed, connected, processing, error }` (api/inbox.py).
 *
 * Lägen i adressen, för bilderna: `?inkorgar=tom` (ingen inkorg), `?inkorgar=app-losenord` (leadsinkorgen
 * kopplad med app-lösenord, kan inte skicka), `?inkorgar=fel` (listan går
 * inte att läsa), `?regler=fel` (inställningarna går inte att nå), `?hamtning=delvis` (en inkorg
 * går inte att läsa men de andra hämtas, som backenden svarar då: `fetched` från de andra och
 * `error` satt) och `?hamtning=fel` (`/inbox/sync` svarar 502).
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test), märkt som exempel här och bara här.
 * Inget lösenord sparas: kopplingen minns bara adressen. Skrivningar ändrar datan tills sidan
 * laddas om, så att flödet går att följa.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

const nu = Date.now();
const iso = (minuter: number) => new Date(nu - minuter * 6e4).toISOString();

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const vanta = (svar: () => Response, ms = 240) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
/** Testlägena i adressen (tomma listor, fel som går att se). Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);
const pydantisk = (loc: (string | number)[], type: string, msg: string) => json({ detail: [{ loc: ["body", ...loc], type, msg }] }, 422);

// ---------------------------------------------------------------------------
// Regler och inställningar
// ---------------------------------------------------------------------------

const FACK: [string, string][] = [
  ["teknisk_support", "Teknisk support"],
  ["garanti", "Garanti"],
  ["leverans", "Leverans"],
  ["utbildning", "Utbildning"],
  ["retur_reklamation", "Retur & reklamation"],
  ["betalning", "Betalning"],
  ["orderstatus", "Orderstatus"],
  ["ovrigt", "Övrigt"]
];

// Exempel: orderstatus och leverans får agenten svara på själv, betalning går alltid till en människa.
const REGLER: Record<string, string> = { orderstatus: "auto", leverans: "auto", betalning: "escalate" };

const KONFIG = {
  eskalering: { max_misslyckade: 2, sentimentgrans: 30, utanfor_amnet: "erbjud", frustration_raknas: true },
  tonlage: "standard",
  faktakontroll: "forsiktig",
  amnesomrade: "Exempel: frågor om växeln, mobilabonnemangen, leveranser av telefoner och fakturor.",
  sprak: "kundens"
} as Record<string, unknown> & { eskalering: Record<string, unknown> };

const ORSAKER = {
  bad_om_manniska: "Kunden bad om en människa.",
  utanfor_amnet: "Frågan låg utanför ämnesområdet.",
  saknar_svar: "Kunskapsbasen saknar svar på frågan."
};

function konfigsvar() {
  return {
    ...KONFIG,
    options: {
      tonlage: ["standard", "formell", "personlig", "kortfattad"],
      faktakontroll: ["tillatande", "forsiktig", "strikt", "ordagrant"],
      utanfor_amnet: ["erbjud", "eskalera"],
      max_misslyckade_tak: 5,
      amnesomrade_tak: 600,
      sprak: ["kundens", "svenska"]
    },
    orsaker: ORSAKER
  };
}

const TILLATNA = new Set(["eskalering", "tonlage", "faktakontroll", "amnesomrade", "sprak"]);

function sparaKonfig(kropp: Record<string, unknown>): Response {
  for (const k of Object.keys(kropp)) if (!TILLATNA.has(k)) return pydantisk([k], "extra_forbidden", "Extra inputs are not permitted");
  if (typeof kropp.amnesomrade === "string" && kropp.amnesomrade.length > 600) {
    return pydantisk(["amnesomrade"], "string_too_long", "String should have at most 600 characters");
  }
  if (kropp.eskalering && typeof kropp.eskalering === "object") {
    KONFIG.eskalering = { ...KONFIG.eskalering, ...(kropp.eskalering as Record<string, unknown>) };
  }
  for (const f of ["tonlage", "faktakontroll", "amnesomrade", "sprak"]) {
    const v = kropp[f];
    if (v != null) KONFIG[f] = typeof v === "string" ? v.trim() : v;
  }
  return json(konfigsvar());
}

// ---------------------------------------------------------------------------
// Önskemålen till supportagenten
// ---------------------------------------------------------------------------

let lopnr = 3;
const VERSIONER: { id: string; created_at: string; content: string; feedback: string }[] = [
  {
    id: "s2",
    created_at: iso(60 * 26),
    content: "Svara kort och vänligt. Hänvisa till felanmälan när växeln inte fungerar.\nSkriv aldrig att en reklamation är godkänd, säg att vi återkommer.",
    feedback: "Agenten lovade att en reklamation var godkänd. Det får den inte göra."
  },
  { id: "s1", created_at: iso(60 * 24 * 9), content: "Svara kort och vänligt. Hänvisa till felanmälan när växeln inte fungerar.", feedback: "Svaren blir för långa. Hänvisa till felanmälan vid fel på växeln." }
];

function bakaIn(dokument: string, feedback: string) {
  const ny = feedback.trim().replace(/\s+/g, " ");
  const rader = dokument.split("\n").filter(Boolean);
  const andringar = [{ typ: "lagg_till", ny, skal: "Önskemålet saknades i dokumentet." }] as { typ: string; befintlig?: string; ny?: string; skal?: string }[];
  if (rader.length > 1) {
    andringar.push({
      typ: "ersatt",
      befintlig: rader[0],
      ny: `${rader[0].replace(/\.$/, "")}, högst fyra meningar.`,
      skal: "Önskemålet om korta svar blir tydligare med ett tak."
    });
    rader[0] = andringar[1].ny ?? rader[0];
  }
  return {
    dokument: [...rader, ny].join("\n"),
    andringar,
    sammanfattning: "Önskemålet läggs till sist, och det första stycket skärps.",
    varning: /pris|rabatt/i.test(ny) ? "Agenten nämner aldrig ett pris som inte står i kunskapsbasen, oavsett önskemålen." : undefined
  };
}

function svaraOnskemal(rest: string, metod: string, kropp: Record<string, unknown>): Promise<Response> | null {
  if (rest === "" && metod === "GET") return vanta(() => json({ dokument: VERSIONER[0]?.content ?? "", max_tecken: 4000, historik: VERSIONER }));
  if (rest === "/forhandsgranska" && metod === "POST") {
    return vanta(() => {
      const feedback = String(kropp.feedback ?? "");
      if (!feedback.trim()) return pydantisk(["feedback"], "string_too_short", "String should have at least 1 character");
      return json(bakaIn(VERSIONER[0]?.content ?? "", feedback));
    }, 1100);
  }
  if (rest === "" && metod === "PUT") {
    return vanta(() => {
      const rad = { id: `s${lopnr++}`, created_at: new Date().toISOString(), content: String(kropp.dokument ?? ""), feedback: String(kropp.feedback ?? "") };
      VERSIONER.unshift(rad);
      return json({ id: rad.id, dokument: rad.content });
    }, 500);
  }
  const aterstall = rest.match(/^\/aterstall\/([^/]+)$/);
  if (aterstall && metod === "POST") {
    return vanta(() => {
      const gammal = VERSIONER.find((x) => x.id === decodeURIComponent(aterstall[1]));
      if (!gammal) return json({ detail: "Versionen finns inte." }, 404);
      const rad = { id: `s${lopnr++}`, created_at: new Date().toISOString(), content: gammal.content, feedback: `Återställd version från ${gammal.created_at}` };
      VERSIONER.unshift(rad);
      return json({ id: rad.id, dokument: rad.content });
    }, 500);
  }
  return null;
}

// ---------------------------------------------------------------------------
// Inkorgarna
// ---------------------------------------------------------------------------

type Inkorg = {
  id: string;
  address: string;
  provider: string;
  status: string;
  host: string;
  last_sync_at: string | null;
  last_error: string | null;
  kan_synka: boolean;
  syfte?: "support" | "leads" | "bada";
  skickar_fran?: boolean;
  kan_logga_in?: "google" | "microsoft" | null;
};

const INKORGAR: Inkorg[] = [
  {
    id: "b1000000-0000-4000-8000-000000000001",
    address: "support@exempelbolaget.test",
    provider: "gmail",
    status: "active",
    host: "imap.gmail.com",
    last_sync_at: iso(4),
    last_error: null,
    kan_synka: true
  },
  {
    id: "b1000000-0000-4000-8000-000000000002",
    address: "order@exempelbolaget.test",
    provider: "imap",
    status: "error",
    host: "mail.exempelbolaget.test",
    last_sync_at: iso(60 * 27),
    last_error: "Inloggningen nekades av mejlservern. Skapa ett nytt app-lösenord och koppla inkorgen igen.",
    kan_synka: true
  }
];
let inkorgsnr = 3;
let forstaHamtningen = true;

function upptack(adress: string) {
  const doman = adress.split("@")[1] ?? "";
  // Inloggningen hos Google och Microsoft är uppsatt i förhandsvisningen (inkorg_oauth.py).
  if (doman === "gmail.com" || doman === "googlemail.com") return { provider: "gmail", host: "imap.gmail.com", leverantor: "Gmail", guide: "google", inloggning: "google", app_losenord: true };
  if (["outlook.com", "hotmail.com", "live.com", "outlook.se", "hotmail.se"].includes(doman)) return { provider: "outlook", host: "outlook.office365.com", leverantor: "Outlook", guide: "microsoft", inloggning: "microsoft", app_losenord: false };
  if (["icloud.com", "me.com", "mac.com"].includes(doman)) return { provider: "imap", host: "imap.mail.me.com", leverantor: "iCloud", guide: "apple", inloggning: null, app_losenord: true };
  // Exempel: Exempelbolagets egen domän ligger hos Google Workspace (backenden läser MX-posten).
  if (doman === "exempelbolaget.test") return { provider: "gmail", host: "imap.gmail.com", leverantor: "Google Workspace", guide: "google", inloggning: "google", app_losenord: true };
  return null;
}

function koppla(kropp: Record<string, unknown>): Response {
  const adress = String(kropp.address ?? "").trim().toLowerCase();
  const losenord = String(kropp.app_losenord ?? "");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(adress)) return pydantisk(["address"], "string_pattern_mismatch", "String should match pattern");
  if (losenord.length < 6) return pydantisk(["app_losenord"], "string_too_short", "String should have at least 6 characters");
  const vard = typeof kropp.imap_host === "string" && kropp.imap_host.trim() ? kropp.imap_host.trim().toLowerCase() : null;
  const uppslag = vard ? null : upptack(adress);
  if (!uppslag && !vard) {
    return json({ detail: "Vi känner inte igen mejlleverantören. Ange IMAP-värden (står i din mejlleverantörs inställningar), eller hör av dig så hjälper vi till." }, 400);
  }
  const rensat = losenord.split(/\s+/).join("");
  if (uppslag?.provider === "gmail" && rensat.length !== 16) {
    return json(
      { detail: `Ett app-lösenord från Google är exakt 16 tecken, och det ni klistrade in är ${rensat.length} tecken. Gå tillbaka till Google-kontot och kopiera hela koden.` },
      422
    );
  }
  if (/fel/i.test(rensat)) return json({ detail: "Inloggningen nekades av mejlservern. Kontrollera adressen och app-lösenordet." }, 422);
  const provider = uppslag?.provider ?? "imap";
  const host = uppslag?.host ?? vard ?? "";
  const befintlig = INKORGAR.find((m) => m.address === adress);
  const rad: Inkorg = { id: befintlig?.id ?? `b1000000-0000-4000-8000-${String(inkorgsnr++).padStart(12, "0")}`, address: adress, provider, status: "active", host, last_sync_at: null, last_error: null, kan_synka: true };
  if (befintlig) Object.assign(befintlig, rad);
  else INKORGAR.push(rad);
  return json({ connected: true, mailbox: { id: rad.id, address: rad.address, provider: rad.provider, host: rad.host, kan_synka: true } });
}

function synka(): Response {
  const aktiva = INKORGAR.filter((m) => m.status !== "disabled");
  if (!aktiva.length) {
    return json({ fetched: 0, processed: 0, connected: false, processing: false, error: "Ingen inkorg är kopplad ännu. Koppla er Gmail, Outlook eller iCloud under Inställningar → Mejl." });
  }
  if (lage("hamtning") === "fel") return json({ detail: "Hämtningen gick inte att starta just nu." }, 502);
  const tidpunkt = new Date().toISOString();
  // Backenden synkar varje inkorg för sig och samlar felen; de som går att läsa hämtas ändå.
  const delvis = lage("hamtning") === "delvis";
  const fel: string[] = [];
  for (const m of aktiva) {
    if (delvis && m.address === "order@exempelbolaget.test") {
      m.last_error = "Inloggningen nekades av mejlservern. Skapa ett nytt app-lösenord och koppla inkorgen igen.";
      fel.push(m.last_error);
      continue;
    }
    m.last_sync_at = tidpunkt;
    m.last_error = null;
    m.status = "active";
  }
  // Exempel: den första hämtningen hittar tre olästa mejl (fyra i läget delvis), sedan inga nya.
  const hamtade = forstaHamtningen ? (delvis ? 4 : 3) : 0;
  forstaHamtningen = false;
  return json({ fetched: hamtade, processed: 0, connected: true, processing: hamtade > 0, error: fel.join(" ") || null });
}

/** De aktiva inkorgarnas adresser, som mejlinställningarna läser dem (svar/mejl.ts). `?inkorgar=tom`: ingen. */
export function forhandsInkorgar(): string[] {
  if (lage("inkorgar") === "tom" || lage("inkorgar") === "fel") return [];
  return INKORGAR.filter((m) => m.status === "active" && m.address).map((m) => m.address.toLowerCase());
}

function svaraInkorgar(v: string, metod: string, url: URL, kropp: Record<string, unknown>): Promise<Response> | null {
  if (v === "/inbox/mailboxes/upptack" && metod === "GET") {
    const adress = (url.searchParams.get("adress") ?? "").trim().toLowerCase();
    return vanta(() => json(upptack(adress) ?? { provider: null, host: null, leverantor: null, guide: "annan" }), 380);
  }
  if (v === "/inbox/mailboxes" && metod === "GET") {
    if (lage("inkorgar") === "fel") return vanta(() => json({ detail: "Inkorgarna gick inte att läsa just nu. Ladda om sidan om en stund." }, 503));
    // Som backenden: en nekad inloggning betyder att inkorgen behöver kopplas om. Exemplets fel är alltid en sådan.
    // `?inkorgar=app-losenord`: leadsinkorgen är kopplad med app-lösenord och kan inte skicka (Buddy i main
    // 2026-12-10). Raden säger det och erbjuder inloggningen hos Google, som ersätter lösenordet.
    const appLosenord: Inkorg[] = [{ ...INKORGAR[0], address: "salj@exempelbolaget.test", syfte: "leads", skickar_fran: false, kan_logga_in: "google" }];
    const kalla = lage("inkorgar") === "tom" ? [] : lage("inkorgar") === "app-losenord" ? appLosenord : INKORGAR;
    const rader = kalla.map((m) => ({ ...m, behover_kopplas_om: m.last_error != null }));
    return vanta(() => json({ mailboxes: rader, kan_synka: rader.some((m) => m.kan_synka) }));
  }
  if (v === "/inbox/mailboxes" && metod === "POST") return vanta(() => koppla(kropp), 1400);
  // Inloggningen: förhandsvisningen hoppar över leverantören och landar direkt på utfallet.
  if (/^\/inbox\/oauth\/(google|microsoft)\/start$/.test(v) && metod === "POST") {
    return vanta(() => json({ adress: "?inkorg=kopplad#mejl-satt" }), 500);
  }
  const id = v.match(/^\/inbox\/mailboxes\/([^/]+)$/);
  if (id && metod === "DELETE") {
    return vanta(() => {
      const i = INKORGAR.findIndex((m) => m.id === decodeURIComponent(id[1]));
      if (i < 0) return json({ detail: "Inkorgen finns inte." }, 404);
      INKORGAR.splice(i, 1);
      return json({ deleted: true });
    }, 500);
  }
  if (v === "/inbox/sync" && metod === "POST") return vanta(() => synka(), 1600);
  return null;
}

// ---------------------------------------------------------------------------

/** Svarar på supportagentens inställningar och inkorgarna, och `null` för allt annat. */
export function svaraSupport(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();

  if (v === "/rules" && metod === "GET") {
    if (lage("regler") === "fel") return vanta(() => json({ detail: "Reglerna gick inte att nå just nu. Ladda om sidan om en stund." }, 503));
    return vanta(() => json({ rules: FACK.map(([category, label]) => ({ category, label, mode: REGLER[category] ?? "draft" })) }));
  }
  if (v === "/rules" && metod === "PUT") {
    return vanta(() => {
      const category = String(kropp.category ?? "");
      const mode = String(kropp.mode ?? "");
      if (!["auto", "draft", "escalate"].includes(mode)) return pydantisk(["mode"], "literal_error", "Input should be 'auto', 'draft' or 'escalate'");
      if (!FACK.some(([c]) => c === category)) return json({ detail: "Okänt fack." }, 422);
      REGLER[category] = mode;
      return json({ category, mode });
    }, 420);
  }
  if (v === "/support/config" && metod === "GET") {
    if (lage("regler") === "fel") return vanta(() => json({ detail: "Kunde inte nå inställningarna (503)." }, 503));
    return vanta(() => json(konfigsvar()));
  }
  if (v === "/support/config" && metod === "PUT") return vanta(() => sparaKonfig(kropp), 420);

  const onskemal = v.match(/^\/agent\/onskemal\/support(\/.*)?$/);
  if (onskemal) return svaraOnskemal(onskemal[1] ?? "", metod, kropp);

  if (v.startsWith("/inbox/mailboxes") || v.startsWith("/inbox/oauth/") || v === "/inbox/sync") return svaraInkorgar(v, metod, url, kropp);
  return null;
}
