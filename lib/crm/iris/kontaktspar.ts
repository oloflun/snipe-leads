/**
 * Efterkontrollens spår och Gör till lead (P8, gränssnittet). Ren logik och
 * texter, så att de går att pröva utan React.
 *
 * Formen är backendens (docs/plan-buddy/p8.md, "Till gränssnittets byggare";
 * snajp-support/app/leads/efterkontroll.py). Spåret bär aldrig
 * webbplatsbedömningen (betyg, nivå, platshållarskäl): en sajt som inte
 * används står som `ej_vald`, utan skäl, och texten här säger inte varför.
 *
 * Kostnaden (`kostnad`) och felets klassnamn skickar backenden aldrig till
 * kunden (efterkontroll.spar_for_kund, efterkontroll_for_kund); komponenten
 * visar dem bara för plattformsadmin om de ändå finns. Driftens skäl för ett
 * stängt steg (nyckel, kredit, avstängt) säger kunden bara neutralt
 * (lib/crm/drift.ts, samma regel som kunskapsbasen).
 *
 * Koderna som härleds ur webbplatsbedömningen (`avvecklat`, `inte_bolagets`)
 * blir `ej_vald` i backenden för den som inte får se bedömningen.
 */
import type { Localized } from "../../i18n.tsx";
import { driftval } from "../drift.ts";

export type Provat = { url: string; utfall?: string | null; via?: string | null };
export type Sparsteg = {
  steg: string;
  kallor?: string[] | null;
  provat?: Provat[] | null;
  tysta?: number | null;
  traff?: string | null;
  redan_sokt?: boolean | null;
};
export type Kontaktspar = {
  v?: number;
  tid?: string | null;
  nar?: string | null;
  utfall?: string | null;
  webbplats?: string | null;
  kontakt?: { contact_email?: string | null; contact_phone?: string | null; kalla?: string | null } | null;
  steg?: Sparsteg[] | null;
  kostnad?: { sokningar?: number; js_sidor?: number } | null;
  stangt?: { steg: string; skal: string }[] | null;
  ofullstandig?: boolean | null;
  omprova?: boolean | null;
  dagliga?: number | null;
};

/** Varför ett ringbolag inte kan bli lead (`efterkontroll.lead_hinder`). null: det kan. */
export type LeadHinder = "avslutat" | "saknar_mejl" | "ogiltig_adress" | "saknar_webbplats";

/** Spårets rubrik: vad kontrollen hittade. */
export const UTFALL: Record<string, Localized> = {
  mejl: { sv: "Hittade en mejladress", en: "Found an email address" },
  telefon: { sv: "Hittade ett telefonnummer", en: "Found a phone number" },
  sajt_utan_kontakt: { sv: "Hittade webbplatsen men ingen kontakt", en: "Found the website but no contact" },
  ingen_sajt: { sv: "Ingen webbplats hittades", en: "No website found" },
  avvecklat: { sv: "Bolaget är avvecklat", en: "The company has been wound up" },
  // En kund som inte får se webbplatsbedömningen ser `avvecklat` så här (backenden byter koden).
  ej_vald: { sv: "Webbplatsen valdes inte", en: "The website was not chosen" }
};

/** När bolaget kontrollerades. */
export const NAR: Record<string, Localized> = {
  fore_placering: { sv: "Kontrollerad under körningen", en: "Checked during the run" },
  efter_korning: { sv: "Kontrollerad efter körningen", en: "Checked after the run" },
  dagligt: { sv: "Kontrollerad i dagens svep", en: "Checked in today's sweep" }
};

/** Stegen, billigast först. */
export const STEG: Record<string, Localized> = {
  register: { sv: "Registren", en: "The registers" },
  gissning: { sv: "Gissade adresser", en: "Guessed addresses" },
  sokning: { sv: "Sökning", en: "Search" },
  sajt: { sv: "Webbplatsen", en: "The website" },
  kontroll: { sv: "Kontrollen", en: "The check" },
  js: { sv: "JavaScript-läsningen", en: "Reading with JavaScript" }
};

/**
 * En prövad adress, kort. `ej_vald` är neutral med flit: skälet är
 * webbplatsbedömningens och visas inte (CLAUDE.md, webbplatsbedömningen är hemlig).
 */
export const PROVAT: Record<string, Localized> = {
  svarar_inte: { sv: "svarar inte", en: "does not respond" },
  inte_bolagets: { sv: "är inte bolagets", en: "is not the company's" },
  inte_startsida: { sv: "är ingen startsida", en: "is not a home page" },
  doman_utan_namn: { sv: "bär inte bolagets namn", en: "does not carry the company's name" },
  omdirigerar: { sv: "leder till en annan adress", en: "leads to another address" },
  kraver_js: { sv: "kräver JavaScript", en: "needs JavaScript" },
  fel_bolag: { sv: "gäller ett annat bolag", en: "is about another company" },
  annan_ort: { sv: "har en adress på en annan ort", en: "has an address in another town" },
  ej_vald: { sv: "valdes inte", en: "was not chosen" },
  avvecklat: { sv: "säger att bolaget är avvecklat", en: "says the company has been wound up" },
  godkand: { sv: "godkänd", en: "accepted" },
  tom: { sv: "gav inget", en: "gave nothing" }
};

/** Sajtstegets sidor bär `via` i stället för ett utfall. */
export const VIA: Record<string, Localized> = {
  direkt: { sv: "läst", en: "read" },
  // Backenden skriver "js" (efterkontroll.py); "javascript" står kvar för äldre spår.
  js: { sv: "läst med JavaScript", en: "read with JavaScript" },
  javascript: { sv: "läst med JavaScript", en: "read with JavaScript" }
};

/** Varför ett steg inte kördes. */
export const STANGT: Record<string, Localized> = {
  avstangt: { sv: "det är avstängt här", en: "it is turned off here" },
  nyckel_saknas: { sv: "tjänsten saknar sin nyckel", en: "the service has no key" },
  kredit_slut: { sv: "krediten är slut", en: "the credit has run out" },
  tak: { sv: "taket för dygnet nåddes", en: "the daily limit was reached" },
  tak_bolag: { sv: "taket för bolaget nåddes", en: "the limit for the company was reached" },
  ej_tillganglig: { sv: "tjänsten svarade inte", en: "the service did not respond" },
  tid: { sv: "tiden räckte inte", en: "there was not enough time" }
};

const ord = (tabell: Record<string, Localized>, nyckel: string | null | undefined): Localized | null =>
  nyckel ? (tabell[nyckel] ?? { sv: nyckel, en: nyckel }) : null;

export const utfallText = (s: Pick<Kontaktspar, "utfall"> | null | undefined) => ord(UTFALL, s?.utfall);
export const narText = (s: Pick<Kontaktspar, "nar"> | null | undefined) => ord(NAR, s?.nar);
export const stegnamn = (steg: string) => ord(STEG, steg) as Localized;

/** Hur spåret ska tonas: grönt när kontrollen gav en kontakt, neutralt annars, varning för avvecklat. */
export function sparton(s: Pick<Kontaktspar, "utfall"> | null | undefined): "green" | "neutral" | "yellow" {
  if (s?.utfall === "mejl" || s?.utfall === "telefon") return "green";
  if (s?.utfall === "avvecklat") return "yellow";
  return "neutral";
}

/** En prövad adress i klartext: "elresurser.se svarar inte". */
export function provatText(p: Provat): Localized {
  const adress = p.url.replace(/^https?:\/\//, "").replace(/\/$/, "");
  const vad = p.utfall ? ord(PROVAT, p.utfall) : p.via ? ord(VIA, p.via) : null;
  return vad ? { sv: `${adress} ${vad.sv}`, en: `${adress} ${vad.en}` } : { sv: adress, en: adress };
}

/** Raderna under ett steg: de prövade adresserna, de tysta gissningarna och en redan gjord sökning. */
export function stegrader(st: Sparsteg): Localized[] {
  const ut: Localized[] = [];
  if (st.redan_sokt) ut.push({ sv: "Körningen hade redan sökt bolaget.", en: "The run had already searched for the company." });
  for (const p of st.provat ?? []) ut.push(provatText(p));
  const n = st.tysta ?? 0;
  if (n > 0) {
    const forst = (st.provat ?? []).length > 0;
    ut.push(
      n === 1
        ? { sv: `${forst ? "och " : ""}1 gissad adress som inte svarade`, en: `${forst ? "and " : ""}1 guessed address that did not respond` }
        : { sv: `${forst ? "och " : ""}${n} gissade adresser som inte svarade`, en: `${forst ? "and " : ""}${n} guessed addresses that did not respond` }
    );
  }
  if (st.steg === "register" && !ut.length && (st.kallor ?? []).length) {
    ut.push(st.traff ? { sv: `Gav ${st.traff}`, en: `Gave ${st.traff}` } : { sv: "Gav ingen webbplats.", en: "Gave no website." });
  }
  return ut;
}

/** Skälen kunden ser som de är: taket och tiden säger något om kundens egen körning. */
const STANGT_FOR_KUNDEN = ["tak", "tak_bolag", "tid"] as const;

/**
 * Ett steg som inte kördes: "Sökning: kördes inte, taket för dygnet nåddes."
 * Driftens skäl (nyckel, kredit, avstängt, tjänsten svarade inte) ser bara
 * plattformsadmin (`admin`); kunden får "kördes inte den här gången".
 */
export function stangtText(st: { steg: string; skal: string }, admin = false): Localized {
  const namn = stegnamn(st.steg);
  const neutral = { sv: `${namn.sv}: kördes inte den här gången.`, en: `${namn.en}: did not run this time.` };
  const exakt = STANGT[st.skal] ? { sv: `${namn.sv}: kördes inte, ${STANGT[st.skal].sv}.`, en: `${namn.en}: did not run, ${STANGT[st.skal].en}.` } : undefined;
  return driftval(st.skal, admin, exakt ?? (admin ? { sv: `${namn.sv}: kördes inte, ${st.skal}.`, en: `${namn.en}: did not run, ${st.skal}.` } : undefined), neutral, STANGT_FOR_KUNDEN);
}

/** De stängda stegen som rader, utan dubbletter (två driftskäl på samma steg blir en rad för kunden). */
export function stangtRader(stangt: { steg: string; skal: string }[] | null | undefined, admin: boolean): Localized[] {
  const sedda = new Set<string>();
  const ut: Localized[] = [];
  for (const st of stangt ?? []) {
    const t = stangtText(st, admin);
    if (sedda.has(t.sv)) continue;
    sedda.add(t.sv);
    ut.push(t);
  }
  return ut;
}

/** Koderna som härleds ur webbplatsbedömningen (efterkontroll.HARLEDDA_KODER). */
const HARLEDDA_KODER = new Set(["avvecklat", "inte_bolagets"]);

/**
 * Spåret så som backenden skickar det till en kund (efterkontroll.spar_for_kund),
 * för förhandsvisningens svar: aldrig kostnaden, och de härledda koderna som
 * `ej_vald` för den som inte får se webbplatsbedömningen.
 */
export function sparForKund(spar: Kontaktspar | null | undefined, farSeWebb: boolean): Kontaktspar | null {
  if (!spar) return null;
  const { kostnad: _kostnad, ...ut } = spar;
  if (farSeWebb) return ut;
  return {
    ...ut,
    utfall: ut.utfall && HARLEDDA_KODER.has(ut.utfall) ? "ej_vald" : ut.utfall,
    steg: ut.steg?.map((st) => ({ ...st, provat: st.provat?.map((p) => (p.utfall && HARLEDDA_KODER.has(p.utfall) ? { ...p, utfall: "ej_vald" } : p)) }))
  };
}

/** Spårets korta rad på listraden: rubriken och när, och "Prövas igen" bara när `omprova` är sann. */
export function kortrad(s: Kontaktspar | null | undefined): Localized | null {
  const u = utfallText(s);
  if (!s || !u) return null;
  const n = narText(s);
  const delar: Localized[] = [u];
  if (n) delar.push({ sv: n.sv.charAt(0).toLowerCase() + n.sv.slice(1), en: n.en.charAt(0).toLowerCase() + n.en.slice(1) });
  const t = { sv: delar.map((d) => d.sv).join(", "), en: delar.map((d) => d.en).join(", ") };
  if (s.omprova) return { sv: `${t.sv}. Prövas igen.`, en: `${t.en}. Will be tried again.` };
  return { sv: `${t.sv}.`, en: `${t.en}.` };
}

/** Kostnaden, bara för plattformsadmin: "1 sökning, 2 sidor med JavaScript". */
export function kostnadText(s: Pick<Kontaktspar, "kostnad"> | null | undefined): Localized | null {
  const k = s?.kostnad;
  if (!k) return null;
  const so = k.sokningar ?? 0;
  const js = k.js_sidor ?? 0;
  return {
    sv: `${so} ${so === 1 ? "sökning" : "sökningar"}, ${js} ${js === 1 ? "sida" : "sidor"} med JavaScript`,
    en: `${so} ${so === 1 ? "search" : "searches"}, ${js} ${js === 1 ? "page" : "pages"} with JavaScript`
  };
}

/** Varför knappen Gör till lead saknas på raden. */
export const LEAD_HINDER: Record<LeadHinder, Localized> = {
  avslutat: { sv: "Samtalet är avslutat, så bolaget blir inte lead.", en: "The call is closed, so the company does not become a lead." },
  saknar_mejl: { sv: "Bolaget har ingen mejladress. Ett lead behöver en adress att skriva till.", en: "The company has no email address. A lead needs an address to write to." },
  ogiltig_adress: {
    sv: "Mejladressen duger inte för ett utkast, till exempel en privat adress eller en adress till ekonomi, HR eller en robot.",
    en: "The email address cannot be used for a draft, for example a private address or one for finance, HR or a robot."
  },
  saknar_webbplats: { sv: "Ni kräver en webbplats för leads, och bolaget har ingen.", en: "You require a website for leads, and the company has none." }
};

export const hinderText = (h: string | null | undefined): Localized | null => (h ? (LEAD_HINDER[h as LeadHinder] ?? { sv: h, en: h }) : null);

/** Felen från `POST /leads/prospects/{id}/gor-till-lead`, på koden. Status 429 och 503 har ingen kod. */
export const GOR_FEL: Record<string, Localized> = {
  finns_inte: { sv: "Bolaget finns inte längre i listan.", en: "The company is no longer in the list." },
  inte_ringbolag: { sv: "Bolaget står inte på ringlistan längre.", en: "The company is no longer on the call list." },
  avslutat: LEAD_HINDER.avslutat,
  saknar_mejl: LEAD_HINDER.saknar_mejl,
  ogiltig_adress: LEAD_HINDER.ogiltig_adress,
  saknar_webbplats: LEAD_HINDER.saknar_webbplats,
  kundbesok: { sv: "Under ett kundbesök blir inget bolag lead: klicket ändrar kundens riktiga leads.", en: "During a customer visit no company becomes a lead: the click changes the customer's real leads." }
};

/**
 * Backendens mening på svenska, och vår egen engelska när backenden bara har
 * svenska (en `detail`-sträng blir `{sv, sv}` i irisAnrop).
 */
function medEngelska(reserv: Localized | null, egen: Localized): Localized {
  if (!reserv) return egen;
  return { sv: reserv.sv, en: reserv.en && reserv.en !== reserv.sv ? reserv.en : egen.en };
}

/** Felets text: koden först, sedan status (budget, ingen modell), sist backendens egen mening. */
export function gorFeltext(status: number | null, kod: string | null, reserv: Localized | null): Localized {
  if (kod && GOR_FEL[kod]) return GOR_FEL[kod];
  if (status === 429) return medEngelska(reserv, { sv: "Budgeten för i dag är slut. Försök igen i morgon.", en: "Today's budget has run out. Try again tomorrow." });
  if (status === 503) return { sv: "Ingen språkmodell svarar just nu. Bolaget står kvar på ringlistan. Försök igen om en stund.", en: "No language model is responding right now. The company stays on the call list. Try again in a moment." };
  return medEngelska(reserv, { sv: "Bolaget blev inte lead. Det står kvar på ringlistan. Försök igen.", en: "The company did not become a lead. It stays on the call list. Try again." });
}

/** Förloppet för ett bolag som blir lead, ur jobbets läge (`GET /leads/jobb/{id}`). */
export type Leadlage = "koad" | "research" | "klar" | "fel" | "okant";

export function leadlage(status: string | null | undefined, finns: boolean): Leadlage {
  if (!finns) return "okant";
  if (status === "completed") return "klar";
  if (status === "failed") return "fel";
  if (status === "processing") return "research";
  return "koad";
}

export const LEADLAGE: Record<Leadlage, Localized> = {
  koad: { sv: "Blir lead: väntar på sin tur.", en: "Becoming a lead: waiting for its turn." },
  research: { sv: "Blir lead: Iris läser om bolaget och skriver ett utkast.", en: "Becoming a lead: Iris is reading about the company and writing a draft." },
  klar: { sv: "Lead. Utkastet väntar på granskning.", en: "Lead. The draft is waiting for review." },
  fel: { sv: "Researchen föll. Leadet finns kvar i Leads och kan processas om där.", en: "The research failed. The lead remains in Leads and can be processed again there." },
  okant: {
    sv: "Förloppet går inte längre att följa här. Bolaget står i Leads; saknas utkastet kan det processas om där.",
    en: "The progress can no longer be followed here. The company is in Leads; if the draft is missing, it can be processed again there."
  }
};

/**
 * Rutans ton: grön bara när leadet är klart, röd när researchen föll, och
 * neutral när utfallet är okänt (jobbet städat efter en timme, 404): det kan
 * ha försvunnit innan researchen kördes (granskningen S6).
 */
export function leadton(l: Leadlage | "redan"): "success" | "error" | "info" {
  if (l === "klar" || l === "redan") return "success";
  if (l === "fel") return "error";
  return "info";
}

/** Det andra klicket i ett dubbelklick, eller ett bolag som redan blivit lead i en annan flik (200, `andrad: false`). */
export const REDAN_LEAD: Localized = { sv: "Bolaget var redan lead. Det står i Leads.", en: "The company was already a lead. It is in Leads." };

/** Körningens efterkontroll (`korning.efterkontroll`). */
export type Efterkontroll = {
  status?: "pagar" | "klar" | "fallen" | (string & {});
  totalt?: number;
  klara?: number;
  hittade?: { mejl?: number; telefon?: number; sajt?: number } | null;
  kostnad?: { sokningar?: number; js_sidor?: number } | null;
  stangt?: { steg: string; skal: string }[] | null;
  fore_placering?: { provade?: number; till_iris?: number; sokningar?: number; js_sidor?: number } | null;
  startad?: string | null;
  /** När svepet senast skrev sitt förlopp (backenden sätter det vid varje bolag). */
  uppdaterad?: string | null;
  klar_at?: string | null;
  /** Felets klassnamn: aldrig i kundens svar (efterkontroll_for_kund). */
  fel?: string | null;
  /** Stabil kod för ett fallet svep: `omstart` (tjänsten startades om) eller `fel`. */
  fel_kod?: string | null;
};

/**
 * Så länge ett svep får stå tyst innan sidan slutar följa det. Svepet skriver
 * sitt förlopp efter varje bolag, och ett bolag tar högst några minuter; tystnad
 * längre än så betyder att svepet inte lever (backenden märker det vid nästa
 * uppstart, granskningen S3).
 */
export const SVEP_TYST_MS = 15 * 60_000;

/** Står svepet som pågående men har inte rapporterat på SVEP_TYST_MS? */
export function svepHanger(e: Efterkontroll | null | undefined, nu: number = Date.now()): boolean {
  if (e?.status !== "pagar") return false;
  const senast = Date.parse(e.uppdaterad ?? e.startad ?? "");
  return Number.isFinite(senast) && nu - senast > SVEP_TYST_MS;
}

/** Svepets rad: "Kontrollerar bolagen: 2 av 6", "Klar: 6 bolag kontrollerade", "Föll". */
export function svepText(e: Efterkontroll | null | undefined, nu: number = Date.now()): Localized | null {
  if (!e?.status) return null;
  const totalt = e.totalt ?? 0;
  const klara = e.klara ?? 0;
  if (svepHanger(e, nu)) {
    return {
      sv: `Kontrollen efter körningen har inte rapporterat på en kvart (${klara} av ${totalt} klara) och följs inte längre här. Bolagen som inte hanns prövas igen i det dagliga svepet.`,
      en: `The check after the run has not reported for a quarter of an hour (${klara} of ${totalt} done) and is no longer followed here. The companies not reached are tried again in the daily sweep.`
    };
  }
  if (e.status === "fallen" && e.fel_kod === "omstart") {
    return { sv: "Kontrollen efter körningen avbröts när tjänsten startades om. Bolagen prövas igen i det dagliga svepet.", en: "The check after the run was interrupted when the service restarted. The companies are tried again in the daily sweep." };
  }
  if (e.status === "pagar") return { sv: `Kontrollerar bolagen efter körningen: ${klara} av ${totalt}.`, en: `Checking the companies after the run: ${klara} of ${totalt}.` };
  if (e.status === "fallen") return { sv: "Kontrollen efter körningen föll. Bolagen prövas igen i det dagliga svepet.", en: "The check after the run failed. The companies are tried again in the daily sweep." };
  if (totalt === 0) return { sv: "Inga bolag behövde kontrolleras efter körningen.", en: "No companies needed checking after the run." };
  return totalt === 1
    ? { sv: "Klar: 1 bolag kontrollerat efter körningen.", en: "Done: 1 company checked after the run." }
    : { sv: `Klar: ${totalt} bolag kontrollerade efter körningen.`, en: `Done: ${totalt} companies checked after the run.` };
}

/** Vad svepet hittade: "1 mejladress, 1 webbplats". Tomt när det inte hittat något. */
export function hittadeText(e: Efterkontroll | null | undefined): Localized | null {
  const h = e?.hittade;
  if (!h) return null;
  const sv: string[] = [];
  const en: string[] = [];
  const m = h.mejl ?? 0;
  const t = h.telefon ?? 0;
  const s = h.sajt ?? 0;
  if (m) {
    sv.push(`${m} ${m === 1 ? "mejladress" : "mejladresser"}`);
    en.push(`${m} ${m === 1 ? "email address" : "email addresses"}`);
  }
  if (t) {
    sv.push(`${t} telefonnummer`);
    en.push(`${t} ${t === 1 ? "phone number" : "phone numbers"}`);
  }
  if (s) {
    sv.push(`${s} ${s === 1 ? "webbplats" : "webbplatser"}`);
    en.push(`${s} ${s === 1 ? "website" : "websites"}`);
  }
  if (!sv.length) return null;
  return { sv: `Hittade ${sv.join(", ")}.`, en: `Found ${en.join(", ")}.` };
}

/** Kostnaden under körningen (bara plattformsadmin), eller null när inget kostade. */
export function foreKostnad(e: Efterkontroll | null | undefined): Localized | null {
  const f = e?.fore_placering;
  if (!f || !((f.sokningar ?? 0) + (f.js_sidor ?? 0))) return null;
  return kostnadText({ kostnad: { sokningar: f.sokningar ?? 0, js_sidor: f.js_sidor ?? 0 } });
}

/** Kontrollen före placeringen: "9 bolag kontrollerades under körningen, 2 blev Iris-leads". */
export function foreText(e: Efterkontroll | null | undefined): Localized | null {
  const f = e?.fore_placering;
  if (!f || !f.provade) return null;
  const p = f.provade;
  const i = f.till_iris ?? 0;
  return {
    sv: `${p} bolag kontrollerades under körningen, ${i} fick en mejladress och gick till Iris.`,
    en: `${p} ${p === 1 ? "company was" : "companies were"} checked during the run, ${i} got an email address and went to Iris.`
  };
}

/** `korning.listspar_fel`: listspåret sparades inte. Visas som ett fel i körningens rapport. */
export const LISTSPAR_FEL: Localized = {
  sv: "Bolagen utan mejladress kunde inte sparas i listorna för den här körningen. Ringlistan och Ej kvalificerade saknar dem.",
  en: "The companies without an email address could not be saved to the lists for this run. The call list and Not qualified are missing them."
};
