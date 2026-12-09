/**
 * Förhandsvisningens svar för Inställningar › Mejl och rutan Välj hur ni skickar
 * (planen 2026-12-04, P2 och tillägg A), i backendens form
 * (snajp-support/app/api/mejl.py, app/leads/avsandare.py: `oversikt`,
 * app/api/sending_domains_api.py):
 *
 * - `GET /mejl` → valet, hur mejlen går i dag, avsändarna och de tre sätten med läge.
 * - `PUT /mejl/val` `{ mejlval, vidare_till? }` → översikten. 422 `vidare_till` när svaren
 *   saknar adress, 409 `snajp_adress_saknas` när Snajp-adresser inte går att välja.
 * - `PUT /mejl/avsandare/{id}` `{ namn?, svarslage?, vidare_till?, standard? }` → översikten.
 * - `GET /sending-domain` → `{ domain }`; `POST /sending-domain` → domänen med DNS-rader;
 *   `POST /sending-domain/verify` → läget `pending`. Det blir aldrig `verified` av ett tryck till: DNS
 *   slår inte igenom på sekunder, och förhandsvisningen ska inte lova det (granskningen av P2,
 *   småsak). Det kontrollerade läget visas med `?mejl=doman-klar`.
 *
 * Vem som får skriva är proxyns sak i appen (lib/crm/mejl.ts: `mejlsparr`); här svarar
 * `?roll=saljare` 403 `bara_agare` och `?besok=1` 403 `kundbesok`, som de gör där.
 *
 * Lägen i adressen (`?mejl=`, flera med komma; `?mejllage=` under Leads › Konversationer, där
 * `?mejl=` är vyns eget), för bilderna:
 * `tomt` (inget val gjort: rutan visas och inget utskick går), `utan-doman` (Snajp-adresser
 * går inte att välja), `doman` (egen domän vald, raderna väntar), `doman-klar` (domänen är
 * kontrollerad), `mottagning` (Snajp tar emot svaren), `utan-svar` (Snajp-adressen är vald men
 * svaren har ingen adress: med `?inkorgar=tom` stoppas utskicken av svarsvägen) och `fel`
 * (översikten går inte att läsa).
 * Inkorgarna är de som svar/support.ts visar (`?inkorgar=tom`: ingen kopplad).
 * Utan parametern har kunden valt Snajp-adressen och allt är klart.
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test). Skrivningar ändrar datan tills sidan
 * laddas om, så att flödet går att följa.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { BARA_AGARE_TEXT, type Avsandare, type Domankonfig, type Mejloversikt, type Mejlval } from "@/lib/crm/mejl";
import { forhandsInkorgar } from "./support";

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const vanta = (svar: () => Response, ms = 240) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

const fraga = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

// `?mejllage=` går före: under Leads › Konversationer är `?mejl=` vyns eget (det öppnade mejlet).
const lagen = () => new Set((fraga("mejllage") ?? fraga("mejl") ?? "").split(",").map((x) => x.trim()).filter(Boolean));

const FORETAG = "Exempelbolaget AB";
/** Exempel: Snajps avsändardomän läses ur en miljövariabel i backenden och står aldrig i koden. */
const SNAJPADRESS = "exempelbolaget@utskick.exempel.test";
const SNAJP_ID = "a5000000-0000-4000-8000-000000000001";
const DOMAN_ID = "a5000000-0000-4000-8000-000000000002";

type Tillstand = {
  mejlval: Mejlval | null;
  snajp: { namn: string; vidare_till: string | null; svarslage: "via_snajp" | "direkt" } | null;
  doman: (Domankonfig & { namn: string }) | null;
  /** Inkorgarnas egna namn och standardval, per adress. */
  inkorgsnamn: Record<string, string>;
  standard: string | null;
  kontroller: number;
};

let tillstand: Tillstand | null = null;

function dnsrader(doman: string, klar: boolean) {
  const status = klar ? "verified" : "not_started";
  return [
    { record: "SPF", name: "send", type: "MX", ttl: "Auto", status, value: "feedback-smtp.eu-west-1.exempel.test", priority: 10 },
    { record: "SPF", name: "send", type: "TXT", ttl: "Auto", status, value: "v=spf1 include:exempel.test ~all" },
    { record: "DKIM", name: "resend._domainkey", type: "TXT", ttl: "Auto", status, value: `p=EXEMPELRAD-FOR-${doman.toUpperCase()}` }
  ];
}

function nyDoman(doman: string, lokaldel: string, namn: string, svar: string, klar: boolean): Tillstand["doman"] {
  return { sending_domain: doman, from_local_part: lokaldel, from_name: namn, reply_to: svar, status: klar ? "verified" : "not_started", dns_records: dnsrader(doman, klar), namn };
}

function data(): Tillstand {
  if (tillstand) return tillstand;
  const l = lagen();
  const utanDoman = l.has("utan-doman");
  const medDoman = l.has("doman") || l.has("doman-klar");
  tillstand = {
    mejlval: l.has("tomt") || utanDoman ? null : medDoman ? "egen_doman" : "snajp_adress",
    snajp: utanDoman ? null : { namn: "", vidare_till: l.has("tomt") || l.has("utan-svar") ? null : "kim@exempelbolaget.test", svarslage: "via_snajp" },
    doman: medDoman ? nyDoman("exempelbolaget.test", "hej", FORETAG, "kim@exempelbolaget.test", l.has("doman-klar")) : null,
    inkorgsnamn: {},
    standard: null,
    kontroller: 0
  };
  return tillstand;
}

const domanAv = (adress: string) => adress.split("@")[1] ?? "";

/** Översikten som backenden räknar den (avsandare.py: `synka`, `valj`, `oversikt`). */
function oversikt(): Mejloversikt {
  const t = data();
  const inkorgar = forhandsInkorgar();
  const mottagning = lagen().has("mottagning");
  const domanKlar = t.doman?.status === "verified";
  const godkanda = new Set([...(domanKlar && t.doman ? [t.doman.sending_domain] : []), ...(t.snajp ? [domanAv(SNAJPADRESS)] : [])]);
  const egenAdress = domanKlar && t.doman ? `${t.doman.from_local_part}@${t.doman.sending_domain}` : null;

  const rader: Avsandare[] = [];
  if (egenAdress && t.doman) {
    rader.push({ id: DOMAN_ID, namn: t.doman.namn, adress: egenAdress, slag: "egen", svarslage: "direkt", vidare_till: t.doman.reply_to, standard: false, skickar_fran: egenAdress });
  }
  inkorgar.forEach((adress, i) => {
    const fran = godkanda.has(domanAv(adress)) ? adress : t.snajp ? SNAJPADRESS : null;
    rader.push({ id: `a5000000-0000-4000-8000-0000000001${String(i).padStart(2, "0")}`, namn: t.inkorgsnamn[adress] ?? "", adress, slag: "inkorg", svarslage: "direkt", vidare_till: null, standard: false, skickar_fran: fran });
  });
  if (t.snajp) {
    rader.push({ id: SNAJP_ID, namn: t.snajp.namn, adress: SNAJPADRESS, slag: "snajp", svarslage: t.snajp.svarslage, vidare_till: t.snajp.vidare_till, standard: false, skickar_fran: SNAJPADRESS });
  }

  // Standarden följer valet när en rad av rätt slag finns, annars Snajp-adressen.
  const onskat = t.mejlval === "egen_doman" ? "egen" : t.mejlval === "inkorg" ? "inkorg" : t.mejlval === "snajp_adress" ? "snajp" : null;
  const avSlaget = rader.filter((r) => r.slag === onskat);
  const standard = t.mejlval ? (avSlaget.find((r) => r.id === t.standard) ?? avSlaget[0] ?? rader.find((r) => r.slag === "snajp") ?? null) : null;
  if (standard) standard.standard = true;

  const idag: Mejloversikt["idag"] = { hinder: null, fran_adress: null, fran_namn: null, svar_till: null, svarsvag: null, svar_syns: false, slag: null, avsandare_id: null };
  if (!t.mejlval) idag.hinder = "mejlval";
  else {
    const rad = [standard, ...avSlaget, rader.find((r) => r.slag === "snajp")].find((r) => r?.skickar_fran) ?? null;
    if (!rad?.skickar_fran) idag.hinder = "saknas";
    else {
      idag.fran_adress = rad.skickar_fran;
      idag.fran_namn = rad.namn || FORETAG;
      idag.slag = rad.slag;
      idag.avsandare_id = rad.id;
      const franSnajp = domanAv(rad.skickar_fran) === domanAv(SNAJPADRESS);
      if (inkorgar.length) {
        idag.svar_till = inkorgar[0];
        idag.svarsvag = "inkorg";
        idag.svar_syns = true;
      } else if (rad.svarslage === "via_snajp" && mottagning) {
        idag.svarsvag = "via_snajp";
        idag.svar_syns = true;
      } else if (rad.vidare_till) {
        idag.svar_till = rad.vidare_till;
        idag.svarsvag = "vidare";
      } else if (franSnajp) idag.hinder = "svarsvag";
      else idag.svarsvag = "egen_doman";
    }
  }

  return {
    mejlval: t.mejlval,
    idag,
    avsandare: rader,
    satt: {
      egen_doman: { tillganglig: true, klar: domanKlar, doman: t.doman?.sending_domain ?? null, status: t.doman?.status ?? null },
      inkorg: { tillganglig: true, klar: inkorgar.length > 0, inkorgar, fran_inkorgen: rader.some((r) => r.slag === "inkorg" && r.skickar_fran === r.adress), microsoft365: "tillganglig", inloggning: ["google", "microsoft"], smtp: false },
      snajp_adress: { tillganglig: Boolean(t.snajp), skal: t.snajp ? null : "doman_saknas", adress: t.snajp ? SNAJPADRESS : null, klar: Boolean(t.snajp) }
    },
    behover_svarsadress: Boolean(t.snajp && !inkorgar.length && !t.snajp.vidare_till),
    mottagning
  };
}

/** Hindret för utskick just nu, som beredskapen och autopilotens grind läser det (svar/beredskap.ts, svar/installningar.ts). */
export function forhandsMejl(): Mejloversikt {
  return oversikt();
}

const FEL: Record<string, { status: number; sv: string; en: string }> = {
  kundbesok: { status: 403, sv: "Under ett kundbesök ändras inte kundens mejlinställningar.", en: "The customer's email settings are not changed during a customer visit." },
  bara_agare: { status: 403, sv: BARA_AGARE_TEXT.sv, en: BARA_AGARE_TEXT.en },
  vidare_till: { status: 422, sv: "Ange en mejladress dit svaren ska gå, till exempel namn@bolaget.se.", en: "Enter an email address for the replies, for example name@company.com." },
  snajp_adress_saknas: {
    status: 409,
    sv: "Snajp-adressen går inte att välja än. Välj egen domän eller koppla inkorgen.",
    en: "The Snajp address cannot be chosen yet. Choose your own domain or connect your inbox."
  },
  standard_slag: {
    status: 409,
    sv: "Adressen hör till ett annat sätt att skicka. Byt sätt för att göra den till standard.",
    en: "The address belongs to another way of sending. Change the way to make it the default."
  },
  finns_inte: { status: 404, sv: "Avsändaren finns inte.", en: "The sender does not exist." },
  namn: { status: 422, sv: "Namnet får vara högst 120 tecken.", en: "The name can be at most 120 characters." }
};

const fel = (kod: string) => json({ kod, error: FEL[kod].sv, detail: { kod, code: kod, message: FEL[kod].en, message_en: FEL[kod].en, meddelande: FEL[kod].sv } }, FEL[kod].status);

const ADRESS = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** En adress dit svar kan gå: aldrig på Snajps egen domän, där svaret hade gått runt i en ring. */
function svarsadress(text: string): string | null {
  const a = text.trim().toLowerCase();
  return ADRESS.test(a) && domanAv(a) !== domanAv(SNAJPADRESS) ? a : null;
}

/** Vem som får skriva, som proxyn avgör det i appen. Svarar felet, eller null. */
function sparr(url: URL): Response | null {
  if (fraga("besok") || url.searchParams.get("is_test") === "true") return fel("kundbesok");
  if (fraga("roll") === "saljare") return fel("bara_agare");
  return null;
}

function valj(kropp: Record<string, unknown>): Response {
  const t = data();
  const val = kropp.mejlval;
  if (val !== "egen_doman" && val !== "inkorg" && val !== "snajp_adress") return json({ detail: [{ loc: ["body", "mejlval"], type: "literal_error", msg: "Input should be 'egen_doman', 'inkorg' or 'snajp_adress'" }] }, 422);
  if (val === "snajp_adress" && !t.snajp) return fel("snajp_adress_saknas");
  const angiven = typeof kropp.vidare_till === "string" && kropp.vidare_till.trim() ? kropp.vidare_till : null;
  const vidare = angiven ? svarsadress(angiven) : null;
  if (angiven && !vidare) return fel("vidare_till");
  if (t.snajp) {
    if (!forhandsInkorgar().length && !(vidare || t.snajp.vidare_till)) return fel("vidare_till");
    if (vidare) t.snajp.vidare_till = vidare;
  }
  t.mejlval = val;
  t.standard = null;
  return json(oversikt());
}

function andraAvsandare(id: string, kropp: Record<string, unknown>): Response {
  const t = data();
  const rad = oversikt().avsandare.find((a) => a.id === id);
  if (!rad) return fel("finns_inte");
  let namn: string | undefined;
  if (typeof kropp.namn === "string") {
    namn = kropp.namn.split(/\s+/).filter(Boolean).join(" ");
    if (namn.length > 120) return fel("namn");
  }
  let vidare: string | null | undefined;
  if (typeof kropp.vidare_till === "string") {
    vidare = kropp.vidare_till.trim() ? svarsadress(kropp.vidare_till) : null;
    if (kropp.vidare_till.trim() && !vidare) return fel("vidare_till");
    if (vidare === null && rad.slag === "snajp" && !forhandsInkorgar().length) return fel("vidare_till");
  }
  if (kropp.standard === true) {
    const onskat = t.mejlval === "egen_doman" ? "egen" : t.mejlval === "inkorg" ? "inkorg" : t.mejlval === "snajp_adress" ? "snajp" : null;
    if (rad.slag !== onskat) return fel("standard_slag");
    t.standard = rad.id;
  }
  if (rad.slag === "snajp" && t.snajp) {
    if (namn !== undefined) t.snajp.namn = namn;
    if (vidare !== undefined) t.snajp.vidare_till = vidare;
    if (kropp.svarslage === "via_snajp" || kropp.svarslage === "direkt") t.snajp.svarslage = kropp.svarslage;
  } else if (rad.slag === "egen" && t.doman) {
    if (namn !== undefined) t.doman.namn = namn;
    if (vidare !== undefined) t.doman.reply_to = vidare;
  } else if (namn !== undefined) t.inkorgsnamn[rad.adress] = namn;
  return json(oversikt());
}

function laggTillDoman(kropp: Record<string, unknown>): Response {
  const doman = String(kropp.domain ?? "");
  if (!/^[a-z0-9][a-z0-9.-]+\.[a-z]{2,}$/.test(doman)) return json({ detail: [{ loc: ["body", "domain"], type: "string_pattern_mismatch", msg: "String should match pattern" }] }, 422);
  const t = data();
  t.doman = nyDoman(doman, String(kropp.from_local_part ?? "support"), String(kropp.from_name ?? ""), String(kropp.reply_to ?? ""), false);
  t.kontroller = 0;
  return json(t.doman);
}

/** Kontrollen startar (`pending`) och står kvar där: raderna hittas inte på några sekunder. */
function kontrollera(): Response {
  const t = data();
  if (!t.doman) return json({ detail: { kod: "ingen_doman", code: "ingen_doman", message: "Ingen egen domän är tillagd än.", meddelande: "Ingen egen domän är tillagd än.", message_en: "No custom domain has been added yet." } }, 404);
  t.kontroller += 1;
  // En redan kontrollerad domän (`?mejl=doman-klar`) behåller sitt läge, som i backenden.
  if (t.doman.status === "verified") return json(t.doman);
  t.doman = { ...t.doman, status: "pending", dns_records: dnsrader(t.doman.sending_domain, false) };
  return json(t.doman);
}

/** Svarar på mejlinställningarnas och domänens vägar, och `null` för allt annat. */
export function svaraMejl(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  if (v !== "/mejl" && !v.startsWith("/mejl/") && v !== "/sending-domain" && v !== "/sending-domain/verify") return null;
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();

  if (v === "/mejl" && metod === "GET") {
    if (lagen().has("fel")) return vanta(() => json({ detail: "Mejlinställningarna gick inte att läsa just nu. Ladda om sidan om en stund." }, 503));
    return vanta(() => json(oversikt()));
  }
  if (v === "/mejl/val" && metod === "PUT") return vanta(() => sparr(url) ?? valj(kropp), 420);
  const avsandare = v.match(/^\/mejl\/avsandare\/([^/]+)$/);
  if (avsandare && metod === "PUT") return vanta(() => sparr(url) ?? andraAvsandare(decodeURIComponent(avsandare[1]), kropp), 420);
  if (v === "/sending-domain" && metod === "GET") return vanta(() => json({ domain: data().doman }));
  if (v === "/sending-domain" && metod === "POST") return vanta(() => sparr(url) ?? laggTillDoman(kropp), 900);
  if (v === "/sending-domain/verify" && metod === "POST") return vanta(() => sparr(url) ?? kontrollera(), 1200);
  return vanta(() => json({ detail: "Not Found" }, 404));
}
