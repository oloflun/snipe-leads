/**
 * Förhandsvisningens svar för Integrationer (steg 5.4), i backendens form
 * (snajp-support/app/api/integrationer.py, app/integrationer/lagring.py `offentlig`,
 * modell.py) och proxyns (app/api/snajp-support/_auth.ts):
 *
 * - `GET /integrationer` → `{ integrationer, kontextvarden, handelser }`, varje
 *   integration med `hemligheter` som namn till `[hemlighet]` (aldrig ett värde).
 * - `POST /integrationer` (201): Pydantic först (`typ` http eller mcp, `namn` 1 till 80,
 *   `beskrivning` högst 500), hemlighetsnamnet (422), konfigen (422 med förklaringen,
 *   här bara https och minst en förfrågan), hemligheter konfigen använder men som inte
 *   sparas (422 med listan) och namnet unikt oavsett skiftläge (409).
 * - `PATCH /integrationer/{id}`: bara skickade fält; nycklarna slås ihop (null tar
 *   bort), konfigen prövas mot det som blir kvar. 404 "Integrationen finns inte.".
 * - `DELETE /integrationer/{id}` → `{ borttagen: true }`, 404.
 * - `GET /integrationer/{id}/verktyg`: HTTP ur konfigen (verktygsnamn, argument,
 *   skrivande, händelse, synlighet); MCP en påhittad server (502 i läget `mcpfel`).
 * - `POST /integrationer/{id}/prova`: 409 för en skrivande förfrågan utan
 *   `tillat_skrivning`, annars `{ resultat, logg }`; MCP utan verktyg `{ ansluten, verktyg }`.
 * - Läsrollen: proxyns 403 `{ error, kod: "lasroll" }` på varje skrivning, också provet.
 *
 * Lägen i adressen, för bilderna: `?integrationer=tom`, `?integrationer=fel` (listan går
 * inte att hämta), `?integrationer=dubblett` (409 vid ny), `?integrationer=okand` (422
 * från konfigen vid ny eller ändring), `?integrationer=provfel` (provet svarar 404 från
 * kundens system) och `?integrationer=mcpfel` (MCP-servern svarar inte, 502).
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test), märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { KONTEXTNAMN, arSkrivande, platshallareI, saknadeHemligheter, verktygsnamn } from "@/lib/crm/integrationer";

type Rad = {
  id: string;
  typ: "http" | "mcp";
  namn: string;
  beskrivning: string;
  konfig: Record<string, unknown>;
  hemlighetsnamn: string[];
  aktiv: boolean;
  created_at: string;
  updated_at: string;
};
type Forfragan = {
  name: string;
  description?: string;
  method?: string;
  url: string;
  headers?: Record<string, string>;
  body?: unknown;
  placeholders?: { key: string; type?: string; description?: string; default?: unknown; enum?: unknown[] }[];
  skrivande?: boolean;
};

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

/** Pythons repr av en sträng, som backendens `{namn!r}`: dubbla citattecken när namnet bär en apostrof. */
const pyRepr = (t: string) => (t.includes("'") && !t.includes('"') ? `"${t}"` : `'${t}'`);

const LASROLL = { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" };
const OFFLINE = {
  offline: true,
  error: "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen."
};
const PROXYNS_422 = "Uppgifterna gick inte att läsa. Kontrollera det du fyllt i och försök igen.";
const HANDELSER = {
  arende_eskalerat: ["handelse.orsak", "handelse.orsakskod", "handelse.samtal", "handelse.meddelanden", "handelse.senaste_meddelande", "handelse.arendelank", "handelse.tidpunkt"]
};
const HEMLIGHETSNAMN = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
const sedan = (dagar: number) => new Date(Date.now() - dagar * 86_400_000).toISOString();

let rader: Rad[] | null = null;
let nasta = 10;
function data(): Rad[] {
  rader ??= [
    {
      id: "in-1",
      typ: "http",
      namn: "Webbutiken",
      beskrivning: "Ordrar och leveranser",
      konfig: {
        requests: [
          {
            name: "Orderstatus",
            description: "Hämtar status och leveransdatum för en order.",
            method: "GET",
            url: "https://api.exempel.test/v1/orders/{{ordernummer}}?email={{kund.email}}",
            headers: { Authorization: "Bearer {{hemlighet.token}}" },
            placeholders: [{ key: "ordernummer", type: "string", description: "Kundens ordernummer" }],
            responsePath: "order"
          },
          {
            name: "Avboka order",
            description: "Avbokar en order som inte har skickats.",
            method: "POST",
            url: "https://api.exempel.test/v1/orders/{{ordernummer}}/avboka",
            headers: { Authorization: "Bearer {{hemlighet.token}}" },
            body: { orsak: "{{orsak}}" },
            placeholders: [
              { key: "ordernummer", type: "string", description: "Kundens ordernummer" },
              { key: "orsak", type: "string", description: "Varför kunden avbokar", default: "Kunden ångrade köpet" }
            ]
          },
          {
            name: "Skapa ärende",
            method: "POST",
            url: "https://arenden.exempel.test/api/tickets",
            headers: { Authorization: "Basic {{hemlighet.token}}" },
            body: { subject: "Från Snajp: {{handelse.orsak}}", comment: "{{handelse.samtal}}", requester: "{{kund.email}}" }
          }
        ],
        handelser: { arende_eskalerat: "Skapa ärende" }
      },
      hemlighetsnamn: ["token"],
      aktiv: true,
      created_at: sedan(30),
      updated_at: sedan(6)
    },
    // Samma id som Iris CRM-synk pekar på i förhandsvisningen (svar/installningar.ts, `crm_synk.integration_id`).
    {
      id: "00000000-0000-4000-9000-000000000001",
      typ: "http",
      namn: "HubSpot, exempel",
      beskrivning: "",
      konfig: {
        requests: [
          {
            name: "Sök kontakt",
            description: "Hittar kontakten med kundens e-post.",
            method: "GET",
            url: "https://crm.exempel.test/v3/contacts?email={{kund.email}}",
            headers: { Authorization: "Bearer {{hemlighet.api_key}}" }
          }
        ],
        handelser: {}
      },
      hemlighetsnamn: ["api_key"],
      aktiv: true,
      created_at: sedan(60),
      updated_at: sedan(20)
    },
    {
      id: "in-2",
      typ: "mcp",
      namn: "CRM",
      beskrivning: "Kunder och avtal",
      konfig: { url: "https://mcp.exempel.test/mcp", transport: "streamable_http", auth_header_name: "Authorization", headers: {}, tillatna_verktyg: [], skrivande_verktyg: ["uppdatera_kund"] },
      hemlighetsnamn: ["auth"],
      aktiv: true,
      created_at: sedan(14),
      updated_at: sedan(14)
    }
  ];
  return rader;
}

function offentlig(r: Rad) {
  return {
    id: r.id,
    typ: r.typ,
    namn: r.namn,
    beskrivning: r.beskrivning,
    konfig: r.konfig,
    hemligheter: Object.fromEntries([...r.hemlighetsnamn].sort().map((n) => [n, "[hemlighet]"])),
    aktiv: r.aktiv,
    created_at: r.created_at,
    updated_at: r.updated_at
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

const pydantic = (loc: string[], type: string, msg: string, input: unknown) => json({ detail: [{ type, loc: ["body", ...loc], msg, input }], error: PROXYNS_422 }, 422);

function hemlighetsfel(h: unknown): Response | null {
  for (const n of Object.keys((h && typeof h === "object" ? h : {}) as object)) {
    if (!HEMLIGHETSNAMN.test(n)) return json({ detail: `Hemlighetsnamnet '${n}' får bara innehålla bokstäver, siffror och _.` }, 422);
  }
  return null;
}

/** `_validera`: konfigen (här bara det viktigaste) och hemligheterna den använder. */
function konfigfel(typ: "http" | "mcp", konfig: Record<string, unknown>, hemlighetsnamn: string[]): Response | null {
  if (lage("integrationer") === "okand") return json({ detail: "requests.0.responsePath: responsePath 'order[' är inte ett giltigt JMESPath-uttryck." }, 422);
  if (typ === "http") {
    const requests = Array.isArray(konfig.requests) ? (konfig.requests as Forfragan[]) : [];
    if (requests.length === 0) return json({ detail: "requests: List should have at least 1 item after validation, not 0" }, 422);
    const fel = requests.findIndex((r) => typeof r.url !== "string" || !r.url.toLowerCase().startsWith("https://"));
    if (fel >= 0) return json({ detail: `requests.${fel}: ${requests[fel].name}: bara https-adresser är tillåtna.` }, 422);
  } else if (typeof konfig.url !== "string" || !konfig.url.toLowerCase().startsWith("https://")) {
    return json({ detail: "url: Bara https-adresser är tillåtna." }, 422);
  }
  const saknas = saknadeHemligheter(typ, konfig, hemlighetsnamn);
  if (saknas.length) {
    return json({ detail: `Konfigurationen använder hemligheter som inte är sparade: ${saknas.map((n) => `{{hemlighet.${n}}}`).join(", ")}. Lägg till dem under hemligheter.` }, 422);
  }
  return null;
}

/** `HttpForfragan.json_schema`: deklarerade argument först, sedan odeklarerade som text; nycklar och kontext räknas inte. */
function schema(r: Forfragan, hemligheter: string[]) {
  const anvanda = platshallareI([r.url, r.headers ?? {}, r.body ?? null]);
  const properties: Record<string, Record<string, unknown>> = {};
  const required: string[] = [];
  const deklarerade = new Set((r.placeholders ?? []).map((p) => p.key));
  for (const p of r.placeholders ?? []) {
    if (hemligheter.includes(p.key) || !anvanda.includes(p.key)) continue;
    properties[p.key] = { type: p.type ?? "string", ...(p.description ? { description: p.description } : {}), ...(p.enum ? { enum: p.enum } : {}), ...(p.default != null ? { default: p.default } : {}) };
    if (p.default == null) required.push(p.key);
  }
  for (const n of anvanda) {
    if (n.includes(".") || deklarerade.has(n) || hemligheter.includes(n) || n === "kanal") continue;
    properties[n] = { type: "string" };
    required.push(n);
  }
  return { type: "object", properties, required, additionalProperties: false };
}

const MCP_VERKTYG = [
  { namn: "sok_kund", beskrivning: "Söker en kund på e-post eller namn.", argument: { type: "object", properties: { fraga: { type: "string", description: "E-post eller namn" } }, required: ["fraga"] }, skrivande: false },
  { namn: "hamta_avtal", beskrivning: "Hämtar kundens avtal och förnyelsedatum.", argument: { type: "object", properties: { kund_id: { type: "string" } }, required: ["kund_id"] }, skrivande: false },
  { namn: "uppdatera_kund", beskrivning: "Ändrar kundens adress eller telefon.", argument: { type: "object", properties: { kund_id: { type: "string" }, telefon: { type: "string" } }, required: ["kund_id"] }, skrivande: true }
];

function verktyg(r: Rad) {
  if (r.typ === "mcp") return MCP_VERKTYG.map((v) => ({ ...v, synligt_for_agenten: true }));
  const requests = (r.konfig.requests ?? []) as Forfragan[];
  const handelser = (r.konfig.handelser ?? {}) as Record<string, string>;
  const bundna = new Set(Object.values(handelser));
  return requests.map((q) => ({
    namn: verktygsnamn(q.name),
    forfragan: q.name,
    beskrivning: q.description || q.name,
    argument: schema(q, r.hemlighetsnamn),
    skrivande: arSkrivande(q.method ?? "GET", q.skrivande ?? null),
    handelse: Object.entries(handelser).find(([, n]) => n === q.name)?.[0] ?? null,
    synligt_for_agenten: !bundna.has(q.name)
  }));
}

const logg = (verktyg: string, ok: boolean, status: number | null, data: string, skrivande: boolean, fel: string | null = null) => ({
  verktyg,
  ok,
  status,
  fel,
  simulerad: false,
  skrivande,
  latens_ms: 140 + Math.round(Math.random() * 120),
  tecken: data.length
});

function prova(r: Rad, k: Record<string, unknown>): Response {
  const onskat = String(k.verktyg ?? "").trim();
  const tillat = k.tillat_skrivning === true;
  const argument = (k.argument && typeof k.argument === "object" ? k.argument : {}) as Record<string, unknown>;
  const kontext = (k.kontext && typeof k.kontext === "object" ? k.kontext : {}) as Record<string, unknown>;
  if (r.typ === "mcp") {
    if (lage("integrationer") === "mcpfel") return json({ detail: "MCP-servern svarade inte (ConnectTimeout)." }, 502);
    if (!onskat) return json({ ansluten: true, verktyg: MCP_VERKTYG.map((v) => v.namn) });
    const v = MCP_VERKTYG.find((x) => x.namn === onskat);
    if (!v) return json({ detail: `Servern har inget verktyg som heter '${onskat}'.` }, 404);
    if (v.skrivande && !tillat) return json({ detail: "Verktyget ändrar data. Skicka tillat_skrivning: true om provet ska genomföras." }, 409);
    const data = JSON.stringify(v.namn === "sok_kund" ? { kunder: [{ id: "k-1", namn: "Kim Exempel", epost: "kim@exempelbolaget.test" }] } : { ok: true }, null, 2);
    return json({ resultat: { verktyg: v.namn, data }, logg: logg(v.namn, true, null, data, v.skrivande) });
  }
  const requests = (r.konfig.requests ?? []) as Forfragan[];
  const q = requests.find((x) => x.name === onskat || verktygsnamn(x.name) === onskat);
  if (!q) return json({ detail: `Förfrågan '${onskat}' finns inte i integrationen.` }, 404);
  const skrivande = arSkrivande(q.method ?? "GET", q.skrivande ?? null);
  if (skrivande && !tillat) {
    return json({ detail: "Förfrågan ändrar data i ert system. Skicka tillat_skrivning: true om provet verkligen ska genomföras." }, 409);
  }
  const namn = verktygsnamn(q.name);
  if (lage("integrationer") === "provfel") {
    return json({ resultat: { verktyg: namn, fel: "Systemet svarade 404 Not Found" }, logg: logg(namn, false, 404, "", skrivande, "Systemet svarade 404 Not Found") });
  }
  const order = String(argument.ordernummer ?? "1042");
  const data = JSON.stringify(
    q.name === "Orderstatus"
      ? { nummer: order, status: "Skickad", leveransdatum: "2026-12-04", kund: String(kontext["kund.email"] ?? "kim@exempelbolaget.test") }
      : q.name === "Avboka order"
        ? { nummer: order, avbokad: true }
        : { ticket: { id: 5521, status: "new" } },
    null,
    2
  );
  return json({ resultat: { verktyg: namn, data, status: 200 }, logg: logg(namn, true, 200, data, skrivande) });
}

export function svaraIntegrationer(url: URL, init?: RequestInit): Promise<Response> | null {
  const bas = "/api/snajp-support/integrationer";
  if (url.pathname !== bas && !url.pathname.startsWith(`${bas}/`)) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const delar = url.pathname.slice(bas.length).split("/").filter(Boolean).map(decodeURIComponent);
  const lageVal = lage("integrationer");
  const [id, handling] = delar;
  const rad = id ? data().find((r) => r.id === id) : undefined;

  if (metod === "GET" && delar.length === 0) {
    if (lageVal === "fel") return vanta(() => json(OFFLINE, 503));
    return vanta(() => json({ integrationer: lageVal === "tom" ? [] : data().map(offentlig), kontextvarden: KONTEXTNAMN, handelser: HANDELSER }));
  }
  if (metod === "GET" && handling === "verktyg" && delar.length === 2) {
    if (!rad) return vanta(() => json({ detail: "Integrationen finns inte." }, 404));
    if (rad.typ === "mcp" && lageVal === "mcpfel") return vanta(() => json({ detail: "MCP-servern svarade inte (ConnectTimeout)." }, 502), 900);
    return vanta(() => json({ verktyg: verktyg(rad) }), rad.typ === "mcp" ? 700 : 260);
  }
  if (metod === "GET") return null;
  if (lage("roll") === "lasare") return vanta(() => json(LASROLL, 403));

  if (metod === "POST" && delar.length === 0) {
    const k = lasKropp(init) ?? {};
    if (k.typ !== "http" && k.typ !== "mcp") return vanta(() => pydantic(["typ"], "literal_error", "Input should be 'http' or 'mcp'", k.typ));
    const namn = typeof k.namn === "string" ? k.namn : "";
    if (namn.length < 1) return vanta(() => pydantic(["namn"], "string_too_short", "String should have at least 1 character", namn));
    if (namn.length > 80) return vanta(() => pydantic(["namn"], "string_too_long", "String should have at most 80 characters", namn));
    if (typeof k.beskrivning === "string" && k.beskrivning.length > 500) return vanta(() => pydantic(["beskrivning"], "string_too_long", "String should have at most 500 characters", k.beskrivning));
    const hfel = hemlighetsfel(k.hemligheter);
    if (hfel) return vanta(() => hfel);
    const hemligheter = Object.entries((k.hemligheter ?? {}) as Record<string, unknown>)
      .filter(([, v]) => typeof v === "string" && v !== "")
      .map(([n]) => n);
    const konfig = (k.konfig && typeof k.konfig === "object" ? k.konfig : {}) as Record<string, unknown>;
    const kfel = konfigfel(k.typ, konfig, hemligheter);
    if (kfel) return vanta(() => kfel);
    const ren = namn.trim();
    if (lageVal === "dubblett" || data().some((r) => r.namn.toLowerCase() === ren.toLowerCase())) {
      return vanta(() => json({ detail: `Det finns redan en integration som heter ${pyRepr(ren)}.` }, 409));
    }
    const nu = new Date().toISOString();
    const ny: Rad = { id: `in-${nasta++}`, typ: k.typ, namn: ren, beskrivning: String(k.beskrivning ?? "").trim(), konfig, hemlighetsnamn: hemligheter, aktiv: k.aktiv !== false, created_at: nu, updated_at: nu };
    data().push(ny);
    return vanta(() => json(offentlig(ny), 201), 520);
  }

  if (metod === "POST" && handling === "prova" && delar.length === 2) {
    if (!rad) return vanta(() => json({ detail: "Integrationen finns inte." }, 404));
    const k = lasKropp(init) ?? {};
    return vanta(() => prova(rad, k), 1200);
  }

  if (metod === "PATCH" && delar.length === 1) {
    if (!rad) return vanta(() => json({ detail: "Integrationen finns inte." }, 404));
    const k = lasKropp(init) ?? {};
    if (typeof k.namn === "string" && (k.namn.length < 1 || k.namn.length > 80)) {
      return vanta(() => pydantic(["namn"], k.namn === "" ? "string_too_short" : "string_too_long", "String length is out of range", k.namn));
    }
    let namn = new Set(rad.hemlighetsnamn);
    if (k.hemligheter != null) {
      const hfel = hemlighetsfel(k.hemligheter);
      if (hfel) return vanta(() => hfel);
      namn = new Set(rad.hemlighetsnamn);
      for (const [n, v] of Object.entries(k.hemligheter as Record<string, unknown>)) {
        if (v === null || v === "") namn.delete(n);
        else namn.add(n);
      }
    }
    const konfig = (k.konfig && typeof k.konfig === "object" ? k.konfig : rad.konfig) as Record<string, unknown>;
    const kfel = konfigfel(rad.typ, konfig, [...namn]);
    if (kfel) return vanta(() => kfel);
    if (typeof k.namn === "string") {
      const ren = k.namn.trim();
      if (data().some((r) => r.id !== rad.id && r.namn.toLowerCase() === ren.toLowerCase())) return vanta(() => json({ detail: `Det finns redan en integration som heter ${pyRepr(ren)}.` }, 409));
      rad.namn = ren;
    }
    if (typeof k.beskrivning === "string") rad.beskrivning = k.beskrivning.trim();
    if (k.konfig && typeof k.konfig === "object") rad.konfig = konfig;
    if (typeof k.aktiv === "boolean") rad.aktiv = k.aktiv;
    rad.hemlighetsnamn = [...namn];
    rad.updated_at = new Date().toISOString();
    return vanta(() => json(offentlig(rad)), 420);
  }

  if (metod === "DELETE" && delar.length === 1) {
    if (!rad) return vanta(() => json({ detail: "Integrationen finns inte." }, 404));
    rader = data().filter((r) => r.id !== id);
    return vanta(() => json({ borttagen: true }), 380);
  }
  return null;
}
