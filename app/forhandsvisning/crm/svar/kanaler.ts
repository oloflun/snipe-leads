/**
 * Förhandsvisningens svar för Kanaler (steg 5.4), i backendens form
 * (snajp-support/app/api/kanaler.py, app/kanaler/lagring.py `offentlig`) och proxyns
 * (app/api/snajp-support/_auth.ts):
 *
 * - `GET /kanaler` → `{ anslutningar, kanaler, webhook_bas }`. Varje anslutning med
 *   `hemligheter` som namn till `[hemlighet]` (aldrig ett värde), `webhook_url` och
 *   `saknade_hemligheter`; `kanaler` med adaptrarnas krav och vad id:t betyder.
 * - `POST /kanaler` (201): Pydantic först (`extern_id` 1 till 200, `namn` högst 80;
 *   422 med listan), sedan okänd kanal (422), hemlighetsnamnet (422), okända
 *   inställningar (422 "Okända inställningar för …") och dubbletten (409). Tomma
 *   nycklar sparas inte.
 * - `PATCH /kanaler/{id}`: bara skickade fält; nycklarna slås ihop (null tar bort).
 *   404 "Anslutningen finns inte.".
 * - `DELETE /kanaler/{id}` → `{ borttagen: true }`, 404.
 * - `POST /kanaler/{id}/prova` → `{ ok, besked }` (200 också när det inte fungerar),
 *   "Saknar hemligheter: …" när en krävd nyckel saknas.
 * - Läsrollen: proxyns 403 `{ error, kod: "lasroll" }` på varje skrivning.
 *
 * Lägen i adressen, för bilderna: `?kanaler=tom` (inga anslutningar), `?kanaler=fel`
 * (listan går inte att hämta, proxyns offline), `?kanaler=utanadress` (miljön saknar
 * en publik adress: inga webhookadresser), `?kanaler=provfel` (WhatsApp-provet
 * faller), `?kanaler=dubblett` (varje ny anslutning är redan ansluten hos en annan
 * kund, 409) och `?kanaler=okand` (ny anslutning svarar 422 okänd inställning).
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test), märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

type Kanal = "whatsapp" | "messenger" | "slack" | "teams";
type Rad = {
  id: string;
  kanal: Kanal;
  namn: string;
  extern_id: string;
  konfig: Record<string, string>;
  /** Bara namnen: förhandsvisningen har inga värden att hålla. */
  hemlighetsnamn: string[];
  aktiv: boolean;
  created_at: string;
  updated_at: string;
};

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const LASROLL = { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" };
const OFFLINE = {
  offline: true,
  error: "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen."
};
const PROXYNS_422 = "Uppgifterna gick inte att läsa. Kontrollera det du fyllt i och försök igen.";

/** `kanaler.ADAPTRAR`: krav och vad id:t betyder, som backenden svarar (svenska). */
const KRAV: Record<Kanal, { hemligheter: string[]; extern_id: string }> = {
  whatsapp: { hemligheter: ["access_token", "app_secret", "verify_token"], extern_id: "Numrets phone_number_id i Meta (WhatsApp Manager > API-inställningar)" },
  messenger: { hemligheter: ["access_token", "app_secret", "verify_token"], extern_id: "Facebook-sidans id" },
  slack: { hemligheter: ["bot_token", "signing_secret"], extern_id: "Arbetsytans team_id (börjar med T)" },
  teams: { hemligheter: ["app_password"], extern_id: "Botens Microsoft App ID" }
};
const TILLATNA_KONFIG: Record<Kanal, string[]> = { whatsapp: ["graph_version"], messenger: ["graph_version"], slack: [], teams: ["app_tenant_id"] };
const HEMLIGHETSNAMN = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
const BAS = "https://api.exempel.test";

const sedan = (dagar: number) => new Date(Date.now() - dagar * 86_400_000).toISOString();

let rader: Rad[] | null = null;
let nasta = 10;
function data(): Rad[] {
  rader ??= [
    { id: "kn-1", kanal: "whatsapp", namn: "Kundtjänst", extern_id: "109876543210", konfig: {}, hemlighetsnamn: ["access_token", "app_secret", "verify_token"], aktiv: true, created_at: sedan(40), updated_at: sedan(12) },
    { id: "kn-2", kanal: "slack", namn: "Interna frågor", extern_id: "T0EXEMPEL", konfig: {}, hemlighetsnamn: ["bot_token"], aktiv: true, created_at: sedan(9), updated_at: sedan(9) },
    { id: "kn-3", kanal: "teams", namn: "", extern_id: "exempel-bot-0001", konfig: { app_tenant_id: "exempel-tenant" }, hemlighetsnamn: ["app_password"], aktiv: false, created_at: sedan(70), updated_at: sedan(3) }
  ];
  return rader;
}

const utanAdress = () => lage("kanaler") === "utanadress";
const webhook = (r: Rad) => (utanAdress() ? null : `${BAS}/api/kanaler/${r.kanal}/exempel/${r.id}/webhook`);

function offentlig(r: Rad) {
  return {
    id: r.id,
    kanal: r.kanal,
    namn: r.namn,
    extern_id: r.extern_id,
    konfig: r.konfig,
    hemligheter: Object.fromEntries([...r.hemlighetsnamn].sort().map((n) => [n, "[hemlighet]"])),
    aktiv: r.aktiv,
    created_at: r.created_at,
    updated_at: r.updated_at,
    webhook_url: webhook(r),
    saknade_hemligheter: KRAV[r.kanal].hemligheter.filter((h) => !r.hemlighetsnamn.includes(h))
  };
}

function lasKropp(init?: RequestInit): Record<string, unknown> | null {
  try {
    const v: unknown = JSON.parse(String(init?.body ?? ""));
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** Pydantics fel i FastAPI:s 422-form, med proxyns `error`. */
const pydantic = (loc: string[], type: string, msg: string, input: unknown) => json({ detail: [{ type, loc: ["body", ...loc], msg, input }], error: PROXYNS_422 }, 422);

function konfigfel(kanal: Kanal, konfig: unknown): Response | null {
  const k = (konfig && typeof konfig === "object" ? konfig : {}) as Record<string, unknown>;
  const okanda = Object.keys(k).filter((n) => !TILLATNA_KONFIG[kanal].includes(n)).sort();
  if (okanda.length) return json({ detail: `Okända inställningar för ${kanal}: ${okanda.join(", ")}.` }, 422);
  for (const [n, v] of Object.entries(k)) {
    if (typeof v !== "string" || v.length > 100 || !/^[A-Za-z0-9._-]*$/.test(v)) return json({ detail: `${n} har ett ogiltigt värde.` }, 422);
  }
  return null;
}

function hemlighetsfel(h: unknown): Response | null {
  for (const n of Object.keys((h && typeof h === "object" ? h : {}) as object)) {
    if (!HEMLIGHETSNAMN.test(n)) return json({ detail: `Hemlighetsnamnet '${n}' är ogiltigt.` }, 422);
  }
  return null;
}

/** Kanalernas besked vid provet (`kontrollera` i whatsapp.py, slack.py, teams.py, messenger.py). */
function provsvar(r: Rad): { ok: boolean; besked: string; webhook_url?: string | null } {
  const saknas = KRAV[r.kanal].hemligheter.filter((h) => !r.hemlighetsnamn.includes(h));
  if (saknas.length) return { ok: false, besked: `Saknar hemligheter: ${saknas.join(", ")}.` };
  if (r.kanal === "whatsapp" && lage("kanaler") === "provfel") return { ok: false, besked: "Åtkomsttoken har gått ut eller dragits tillbaka. Skapa en ny i Meta-appen." };
  const besked =
    r.kanal === "whatsapp"
      ? `Ansluten till Exempelbolaget AB (+46 70 174 06 00).`
      : r.kanal === "messenger"
        ? "Ansluten till sidan Exempelbolaget AB."
        : r.kanal === "slack"
          ? "Ansluten till Exempelbolaget som snajp."
          : "Botens app-ID och klienthemlighet godkändes av Microsoft Entra.";
  return { ok: true, besked, webhook_url: webhook(r) };
}

export function svaraKanaler(url: URL, init?: RequestInit): Promise<Response> | null {
  const bas = "/api/snajp-support/kanaler";
  if (url.pathname !== bas && !url.pathname.startsWith(`${bas}/`)) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const delar = url.pathname.slice(bas.length).split("/").filter(Boolean).map(decodeURIComponent);
  const lageVal = lage("kanaler");

  if (metod === "GET" && delar.length === 0) {
    if (lageVal === "fel") return vanta(() => json(OFFLINE, 503));
    return vanta(() =>
      json({
        anslutningar: lageVal === "tom" ? [] : data().map(offentlig),
        kanaler: KRAV,
        webhook_bas: utanAdress() ? null : BAS
      })
    );
  }
  if (metod === "GET") return null;
  if (lage("roll") === "lasare") return vanta(() => json(LASROLL, 403));

  if (metod === "POST" && delar.length === 0) {
    const k = lasKropp(init) ?? {};
    const externId = typeof k.extern_id === "string" ? k.extern_id : undefined;
    if (externId === undefined) return vanta(() => pydantic(["extern_id"], "missing", "Field required", k));
    if (externId.length < 1) return vanta(() => pydantic(["extern_id"], "string_too_short", "String should have at least 1 character", externId));
    if (externId.length > 200) return vanta(() => pydantic(["extern_id"], "string_too_long", "String should have at most 200 characters", externId));
    if (typeof k.namn === "string" && k.namn.length > 80) return vanta(() => pydantic(["namn"], "string_too_long", "String should have at most 80 characters", k.namn));
    const kanal = String(k.kanal ?? "");
    if (!(kanal in KRAV)) return vanta(() => json({ detail: "Okänd kanal. Tillåtna: whatsapp, messenger, slack, teams." }, 422));
    const hfel = hemlighetsfel(k.hemligheter);
    if (hfel) return vanta(() => hfel);
    if (lageVal === "okand") return vanta(() => json({ detail: `Okända inställningar för ${kanal}: graph_version_x.` }, 422));
    const kfel = konfigfel(kanal as Kanal, k.konfig);
    if (kfel) return vanta(() => kfel);
    const ren = externId.trim();
    if (lageVal === "dubblett" || data().some((r) => r.kanal === kanal && r.extern_id === ren)) {
      return vanta(() => json({ detail: `${kanal} med id ${ren} är redan ansluten (här eller hos en annan kund).` }, 409));
    }
    const nu = new Date().toISOString();
    const hemligheter = (k.hemligheter && typeof k.hemligheter === "object" ? k.hemligheter : {}) as Record<string, unknown>;
    const rad: Rad = {
      id: `kn-${nasta++}`,
      kanal: kanal as Kanal,
      namn: typeof k.namn === "string" ? k.namn.trim() : "",
      extern_id: ren,
      konfig: (k.konfig ?? {}) as Record<string, string>,
      hemlighetsnamn: Object.entries(hemligheter)
        .filter(([, v]) => typeof v === "string" && v !== "")
        .map(([n]) => n),
      aktiv: k.aktiv !== false,
      created_at: nu,
      updated_at: nu
    };
    data().push(rad);
    return vanta(() => json(offentlig(rad), 201), 500);
  }

  const [id, handling] = delar;
  const rad = data().find((r) => r.id === id);

  if (metod === "POST" && handling === "prova" && delar.length === 2) {
    if (!rad) return vanta(() => json({ detail: "Anslutningen finns inte." }, 404));
    return vanta(() => json(provsvar(rad)), 1100);
  }

  if (metod === "PATCH" && delar.length === 1) {
    if (!rad) return vanta(() => json({ detail: "Anslutningen finns inte." }, 404));
    const k = lasKropp(init) ?? {};
    if (typeof k.namn === "string" && k.namn.length > 80) return vanta(() => pydantic(["namn"], "string_too_long", "String should have at most 80 characters", k.namn));
    if (k.hemligheter != null) {
      const hfel = hemlighetsfel(k.hemligheter);
      if (hfel) return vanta(() => hfel);
    }
    if (k.konfig != null) {
      const kfel = konfigfel(rad.kanal, k.konfig);
      if (kfel) return vanta(() => kfel);
    }
    if (typeof k.namn === "string") rad.namn = k.namn.trim();
    if (k.konfig != null) rad.konfig = k.konfig as Record<string, string>;
    if (typeof k.aktiv === "boolean") rad.aktiv = k.aktiv;
    if (k.hemligheter && typeof k.hemligheter === "object") {
      const namn = new Set(rad.hemlighetsnamn);
      for (const [n, v] of Object.entries(k.hemligheter as Record<string, unknown>)) {
        if (v === null || v === "") namn.delete(n);
        else namn.add(n);
      }
      rad.hemlighetsnamn = [...namn];
    }
    rad.updated_at = new Date().toISOString();
    return vanta(() => json(offentlig(rad)), 380);
  }

  if (metod === "DELETE" && delar.length === 1) {
    if (!rad) return vanta(() => json({ detail: "Anslutningen finns inte." }, 404));
    rader = data().filter((r) => r.id !== id);
    return vanta(() => json({ borttagen: true }), 380);
  }
  return null;
}
