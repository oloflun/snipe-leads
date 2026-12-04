/**
 * Förhandsvisningens svar för Kvitton (steg 5.13), i kvittomotorns form
 * (snajp-support/app/api/kvitton.py, app/kvitton/sammanfattning.py, app/jobs/bakgrund.py):
 *
 * - `GET /kvitton/mejlkonto` → `{ kopplad, leverantor, adress, integritetsnotis }`.
 * - `GET /kvitton?fran=&till=` → `{ kvitton }`: periodens underlag och varje underlag utan datum.
 * - `GET /kvitton/sammanfattning?fran=&till=` → summorna som `sammanstall` räknar dem (bara klara).
 * - `POST /kvitton/skanning` → 202 `{ job_id, pagar }`; `GET /kvitton/skanning/{id}` →
 *   `{ status, forlopp: { lasta, totalt }, result, error }`. Skanningen lägger två nya underlag.
 * - `POST /kvitton/underlag` (multipart `fil`, `riktning`) → `{ underlag, status, granskningsstatus,
 *   brister, alla }`; 422 med backendens text för en fil som inte är ett kvitto (namn med "fel",
 *   .txt eller .docx) och för samma fil två gånger.
 * - `POST /kvitton/{id}/godkann` → `{ godkand, brister?, underlag }`; 404, 409 och 422 som backenden.
 * - `POST /kvitton/{id}/riktning` → `{ underlag }`; 409 för ett godkänt underlag.
 * - `DELETE /kvitton/period?fran=&till=` → `{ raderade }`, odaterade underlag med.
 * - `GET /kvitton/export.csv?fran=&till=` → semikolonseparerad CSV med BOM och filnamnet.
 * - `POST /kvitton/chat` → `{ reply, grundad, brister, verktygsanrop, latency_ms, forbehall }`.
 *
 * Skrivningarna ändrar den påhittade datan, så att flödet går att följa. Under `?besok=1` och
 * `?roll=lasare` svarar de som proxyn: 403 (lib/crm/kvittosparr.ts). Lägen i adressen, för
 * bilderna: `?kvitton=tom` (inga underlag), `fel` (motorn svarar inte, proxyns 503), `seg` (listan
 * dröjer, för laddningen); `?inkorg=ingen` (ingen kopplad inkorg, skanningen svarar 409);
 * `?skanning=fel` (skanningen faller halvvägs); `?chatt=fel` (assistenten svarar 503).
 *
 * Aldrig i den publika demon: där finns inga kvitton. Allt är påhittat (Exempel-bolag, domänen
 * .test), märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { kvittosparr } from "@/lib/crm/kvittosparr";

type Rad = {
  id: string;
  datum: string | null;
  motpart: string | null;
  filnamn: string | null;
  brutto: string | null;
  momssats: string | null;
  kategori: string | null;
  kategorietikett: string;
  riktning: "kostnad" | "intakt";
  status: string;
  betalstatus: string | null;
  kalla: string;
  mejl_amne: string | null;
  mejl_avsandare: string | null;
  valuta: string;
  belopp_original: string | null;
  anmarkning: string;
  granskningsstatus: string | null;
  klass: string | null;
  dokumenttyp: string | null;
  flaggor: string[];
  intern_notering: string;
  mojlig_dubblett_av: string | null;
  dokumentnummer: string | null;
  forfallodatum: string | null;
  falt: Record<string, unknown>;
};

const BAS = "/api/snajp-support/kvitton";
const FORBEHALL =
  "Förslag, inte bokföring. Kvittohanteraren läser av och sammanställer dina kvitton. Beloppen är avlästa maskinellt och ska granskas av en människa innan de används i bokföring eller deklaration.";
const INTEGRITETSNOTIS =
  "Endast läsbehörighet. Inget säljs eller delas med tredje part utöver AI-tjänsten som tolkar kvittotexten, under personuppgiftsbiträdesavtal. Mejlens text sparas inte, bara kvittofälten, avsändare, ämnesrad och en kontrollsumma.";
const ETIKETT: Record<string, string> = {
  drivmedel: "Drivmedel",
  biljett: "Resor och transport",
  kost_och_logi: "Kost och logi",
  representation: "Representation",
  kontorsmateriel: "Kontorsmateriel",
  programvara: "Programvara",
  forbrukningsinventarier: "Förbrukningsinventarier",
  datakommunikation: "Datakommunikation",
  ovrig_extern_kostnad: "Övrig extern kostnad"
};
const KATEGORIER = ["drivmedel", "biljett", "kost_och_logi", "representation", "kontorsmateriel", "programvara", "forbrukningsinventarier", "ovrig_extern_kostnad"];

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 260) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
/** Testlägena i adressen. Aldrig i den publika demon. */
const lage = (nyckel: string) => (typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel));

const lokal = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const dag = (sedan: number) => lokal(new Date(Date.now() - sedan * 86_400_000));

let nastaId = 100;
function rad(over: Partial<Rad>): Rad {
  const kategori = over.kategori === undefined ? "kontorsmateriel" : over.kategori;
  return {
    id: `kv-${++nastaId}`,
    datum: dag(3),
    motpart: "Exempelleverantören AB",
    filnamn: null,
    brutto: "100.00",
    momssats: "0.25",
    kategori,
    kategorietikett: kategori ? (ETIKETT[kategori] ?? kategori) : "Okategoriserat",
    riktning: "kostnad",
    status: "klar",
    betalstatus: "betald",
    kalla: "mejl",
    mejl_amne: null,
    mejl_avsandare: null,
    valuta: "SEK",
    belopp_original: null,
    anmarkning: "",
    granskningsstatus: "KLAR_FÖR_GRANSKNING",
    klass: "kvitto",
    dokumenttyp: "kvitto",
    flaggor: [],
    intern_notering: "",
    mojlig_dubblett_av: null,
    dokumentnummer: null,
    forfallodatum: null,
    falt: {},
    ...over
  };
}

/** Exempelunderlagen, tolv veckor bakåt: utlägg, kundfakturor och några som väntar på granskning. */
function startdata(): Rad[] {
  const mejl = (motpart: string, amne: string, avsandare: string, over: Partial<Rad>) => rad({ motpart, mejl_amne: amne, mejl_avsandare: avsandare, kalla: "mejl", filnamn: amne, ...over });
  const fil = (motpart: string | null, filnamn: string, over: Partial<Rad>) => rad({ motpart, filnamn, kalla: "uppladdning", ...over });
  return [
    mejl("Exempelmacken AB", "Ditt kvitto från Exempelmacken", "kvitto@exempelmacken.test", { datum: dag(1), brutto: "742.50", kategori: "drivmedel" }),
    mejl("Exempeltåget AB", "Din resa Umeå till Stockholm", "biljett@exempeltaget.test", { datum: dag(2), brutto: "1189.00", momssats: "0.06", kategori: "biljett" }),
    mejl("Exempelhotellet", "Bokningsbekräftelse och kvitto", "bokning@exempelhotellet.test", { datum: dag(4), brutto: "1680.00", momssats: "0.12", kategori: "kost_och_logi" }),
    mejl("Kontorsexemplet AB", "Orderbekräftelse 20418", "order@kontorsexemplet.test", { datum: dag(6), brutto: "412.00", kategori: "kontorsmateriel" }),
    mejl("Exempelmolnet AB", "Faktura för molnlagring", "faktura@exempelmolnet.test", { datum: dag(8), brutto: "239.00", kategori: "programvara" }),
    mejl("Exempelkrogen", "Kvitto, lunchmöte", "kvitto@exempelkrogen.test", { datum: dag(11), brutto: "684.00", momssats: "0.12", kategori: "representation" }),
    mejl("Verktygsexemplet AB", "Ditt köp hos Verktygsexemplet", "kvitto@verktygsexemplet.test", { datum: dag(15), brutto: "1295.00", kategori: "forbrukningsinventarier" }),
    mejl("Exempelmacken AB", "Ditt kvitto från Exempelmacken", "kvitto@exempelmacken.test", { datum: dag(19), brutto: "688.20", kategori: "drivmedel" }),
    mejl("Exempelnätet AB", "Månadsfaktura bredband", "faktura@exempelnatet.test", { datum: dag(24), brutto: "499.00", kategori: "ovrig_extern_kostnad", betalstatus: "obetald", forfallodatum: dag(-12), dokumentnummer: "88412" }),
    mejl("Exempeltåget AB", "Din resa Stockholm till Umeå", "biljett@exempeltaget.test", { datum: dag(33), brutto: "1189.00", momssats: "0.06", kategori: "biljett" }),
    mejl("Kontorsexemplet AB", "Orderbekräftelse 19977", "order@kontorsexemplet.test", { datum: dag(38), brutto: "1856.00", kategori: "kontorsmateriel" }),
    mejl("Exempelmolnet AB", "Faktura för molnlagring", "faktura@exempelmolnet.test", { datum: dag(39), brutto: "239.00", kategori: "programvara" }),
    mejl("Exempelhotellet", "Bokningsbekräftelse och kvitto", "bokning@exempelhotellet.test", { datum: dag(45), brutto: "2240.00", momssats: "0.12", kategori: "kost_och_logi" }),
    mejl("Exempelmacken AB", "Ditt kvitto från Exempelmacken", "kvitto@exempelmacken.test", { datum: dag(52), brutto: "801.10", kategori: "drivmedel" }),
    mejl("Exempelmolnet AB", "Faktura för molnlagring", "faktura@exempelmolnet.test", { datum: dag(69), brutto: "239.00", kategori: "programvara" }),
    mejl("Exempelkrogen", "Kvitto, kundmiddag", "kvitto@exempelkrogen.test", { datum: dag(74), brutto: "1420.00", momssats: "0.12", kategori: "representation" }),
    // Kundfakturor (intäkter).
    fil("Kundexemplet AB", "faktura-1042.pdf", { datum: dag(5), brutto: "18750.00", kategori: null, riktning: "intakt", klass: "kundfaktura", dokumenttyp: "faktura", dokumentnummer: "1042", betalstatus: "obetald", forfallodatum: dag(-25) }),
    fil("Exempelkunden i Norr AB", "faktura-1039.pdf", { datum: dag(17), brutto: "9375.00", kategori: null, riktning: "intakt", klass: "kundfaktura", dokumenttyp: "faktura", dokumentnummer: "1039" }),
    fil("Kundexemplet AB", "faktura-1031.pdf", { datum: dag(40), brutto: "15000.00", kategori: null, riktning: "intakt", klass: "kundfaktura", dokumenttyp: "faktura", dokumentnummer: "1031" }),
    fil("Exempelföreningen", "faktura-1024.pdf", { datum: dag(63), brutto: "6250.00", kategori: null, riktning: "intakt", klass: "kundfaktura", dokumenttyp: "faktura", dokumentnummer: "1024" }),
    // Det som väntar på en människa.
    mejl("Exempelleverantören AB", "Faktura 5531, nya betalningsuppgifter", "ekonomi@exempelleverantoren.test", {
      datum: dag(2),
      brutto: "12480.00",
      status: "granska_manuellt",
      granskningsstatus: "PRIORITERAD_GRANSKNING",
      flaggor: ["misstänkt_bedrägeri", "förfaller_snart"],
      anmarkning: "Bankgirot skiljer sig från leverantörens tidigare fakturor. Kontrollera det med leverantören innan något betalas.",
      betalstatus: "obetald",
      forfallodatum: dag(-4),
      dokumentnummer: "5531",
      kategori: "ovrig_extern_kostnad"
    }),
    mejl("Exempelparkeringen", "Din parkering är avslutad", "noreply@exempelparkeringen.test", {
      datum: dag(3),
      brutto: null,
      momssats: null,
      kategori: "biljett",
      status: "granska_manuellt",
      granskningsstatus: "KRÄVER_MANUELL_HÄMTNING",
      flaggor: ["saknar_obligatoriska_fält"],
      anmarkning: "Mejlet säger att kvittot finns i parkeringsappen. Hämta det där och ladda upp det."
    }),
    mejl("Exempel Software Inc.", "Your receipt from Exempel Software", "billing@exempelsoftware.test", {
      datum: dag(9),
      brutto: null,
      momssats: null,
      kategori: "programvara",
      valuta: "USD",
      belopp_original: "49.00 USD",
      betalstatus: null,
      status: "granska_manuellt",
      granskningsstatus: "BEHÖVER_GRANSKNING",
      flaggor: ["utländsk_valuta", "utländsk_leverantör", "omvänd_skattskyldighet"],
      anmarkning: "Beloppet är i dollar och räknas inte om automatiskt. Ange beloppet i kronor."
    }),
    fil(null, "kvitto-foto.jpg", {
      datum: null,
      brutto: "356.00",
      kategori: null,
      betalstatus: null,
      status: "granska_manuellt",
      granskningsstatus: "BEHÖVER_GRANSKNING",
      flaggor: ["oläsligt", "tvetydigt_datum"],
      anmarkning: "Bilden är svårläst. Datum och butik gick inte att läsa säkert."
    }),
    mejl("Kontorsexemplet AB", "Orderbekräftelse 20418", "order@kontorsexemplet.test", {
      datum: dag(6),
      brutto: "412.00",
      status: "granska_manuellt",
      granskningsstatus: "KLAR_FÖR_GRANSKNING",
      flaggor: ["möjlig_dubblett"],
      anmarkning: "Liknar kvittot från Kontorsexemplet AB samma dag på samma belopp."
    })
  ];
}

let data: Rad[] | null = null;
function lista(): Rad[] {
  if (data == null) data = lage("kvitton") === "tom" ? [] : startdata();
  return data;
}

const iPerioden = (r: Rad, fran: string | null, till: string | null) => r.datum == null || ((!fran || r.datum >= fran) && (!till || r.datum <= till));

// ---- Summorna, i ören, som sammanstall ----------------------------------------------
const ore = (v: string | null) => {
  if (v == null) return 0;
  const [h, d = ""] = v.split(".");
  return Number(h) * 100 + Number((d + "00").slice(0, 2));
};
const kr = (n: number) => `${Math.floor(n / 100)}.${String(n % 100).padStart(2, "0")}`;
const moms = (r: Rad) => {
  const s = r.momssats ? Number(r.momssats) : 0;
  const p = Math.round(s * 100);
  return p ? Math.round((ore(r.brutto) * p) / (100 + p)) : 0;
};
const visa = (n: number) => `${kr(n).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, " ")} kr`;

function sammanstall(rader: Rad[], fran: string, till: string) {
  const utlagg = rader.filter((r) => r.riktning !== "intakt");
  const intakter = rader.filter((r) => r.riktning === "intakt");
  const klara = utlagg.filter((r) => r.status === "klar" && r.brutto != null);
  const per = new Map<string, { kategori: string; etikett: string; antal: number; summa: number }>();
  for (const r of klara) {
    const k = r.kategori ?? "";
    const p = per.get(k) ?? { kategori: k, etikett: k ? (ETIKETT[k] ?? k) : "Okategoriserat", antal: 0, summa: 0 };
    p.antal += 1;
    p.summa += ore(r.brutto);
    per.set(k, p);
  }
  const iKlara = intakter.filter((r) => r.status === "klar" && r.brutto != null);
  const obet = iKlara.filter((r) => r.betalstatus === "obetald");
  const totalt = klara.reduce((a, r) => a + ore(r.brutto), 0);
  const ingaende = klara.reduce((a, r) => a + moms(r), 0);
  const granska = utlagg.length - klara.length;
  return {
    fran,
    till,
    antal: utlagg.length,
    antal_klara: klara.length,
    antal_granska: granska,
    totalt: kr(totalt),
    moms: kr(ingaende),
    per_kategori: [...per.values()].sort((a, b) => b.summa - a.summa).map((p) => ({ ...p, summa: kr(p.summa) })),
    intakter: {
      antal: intakter.length,
      antal_klara: iKlara.length,
      antal_granska: intakter.length - iKlara.length,
      totalt: kr(iKlara.reduce((a, r) => a + ore(r.brutto), 0)),
      moms: kr(iKlara.reduce((a, r) => a + moms(r), 0)),
      antal_obetalda: obet.length,
      obetalt: kr(obet.reduce((a, r) => a + ore(r.brutto), 0))
    },
    text: klara.length
      ? `${fran} till ${till}: ${klara.length} avlästa kvitton på ${visa(totalt)}, varav ${visa(ingaende)} ingående moms.${granska ? ` ${granska} väntar på granskning och räknas inte in.` : ""}`
      : `${fran} till ${till}: inga avlästa kvitton än.`,
    forbehall: FORBEHALL
  };
}

// ---- Skanningen ----------------------------------------------------------------------
type Jobb = { start: number; fran: string | null; till: string | null; klar: boolean };
const jobb = new Map<string, Jobb>();
const SKANNADE = 8;
const STEG_MS = 900;

function handelser() {
  return [
    { mejl_id: "m1", avsandare: "Exempelmacken AB", amne: "Ditt kvitto från Exempelmacken", datum: dag(0), utfall: "kvitto", belopp: "655.40", kategori: "drivmedel", motpart: "Exempelmacken AB", granskningsstatus: "KLAR_FÖR_GRANSKNING" },
    { mejl_id: "m2", avsandare: "Exempelnyheter", amne: "Veckans erbjudanden", datum: dag(0), utfall: "ej_kvitto" },
    { mejl_id: "m3", avsandare: "Exempeltåget AB", amne: "Din resa Umeå till Stockholm", datum: dag(2), utfall: "redan_last" },
    { mejl_id: "m4", avsandare: "Exempel Cloud Ltd", amne: "Invoice 2026-118", datum: dag(0), utfall: "kvitto_granska", belopp: null, belopp_original: "19.00 EUR", granskningsstatus: "BEHÖVER_GRANSKNING" },
    { mejl_id: "m5", avsandare: "Kim Exempel", amne: "Lunch på fredag?", datum: dag(1), utfall: "ej_kvitto" },
    { mejl_id: "m6", avsandare: "Exempelhotellet", amne: "Bokningsbekräftelse och kvitto", datum: dag(4), utfall: "redan_last" },
    { mejl_id: "m7", avsandare: "Exempelbutiken", amne: "Kvitto bifogat", datum: dag(1), utfall: "fel" },
    { mejl_id: "m8", avsandare: "Exempelmolnet AB", amne: "Faktura för molnlagring", datum: dag(8), utfall: "redan_last" }
  ];
}

function laggTillSkannade() {
  lista().unshift(
    rad({ datum: dag(0), motpart: "Exempelmacken AB", mejl_amne: "Ditt kvitto från Exempelmacken", mejl_avsandare: "kvitto@exempelmacken.test", filnamn: "Ditt kvitto från Exempelmacken", brutto: "655.40", kategori: "drivmedel" }),
    rad({
      datum: dag(0),
      motpart: "Exempel Cloud Ltd",
      mejl_amne: "Invoice 2026-118",
      mejl_avsandare: "billing@exempelcloud.test",
      filnamn: "Invoice 2026-118",
      brutto: null,
      momssats: null,
      valuta: "EUR",
      belopp_original: "19.00 EUR",
      kategori: "programvara",
      betalstatus: null,
      status: "granska_manuellt",
      granskningsstatus: "BEHÖVER_GRANSKNING",
      flaggor: ["utländsk_valuta", "utländsk_leverantör"],
      anmarkning: "Beloppet är i euro och räknas inte om automatiskt. Ange beloppet i kronor."
    })
  );
}

function lasJobb(id: string) {
  const j = jobb.get(id);
  if (!j) return json({ detail: "Jobbet finns inte eller har städats bort." }, 404);
  const lasta = Math.min(SKANNADE, Math.floor((Date.now() - j.start) / STEG_MS));
  if (lage("skanning") === "fel" && lasta >= 3) {
    return json({ status: "failed", forlopp: { lasta: 3, totalt: SKANNADE }, result: null, error: "Gmail svarade inte på hämtningen. Prova igen om en stund." });
  }
  if (lasta < SKANNADE) return json({ status: "processing", forlopp: lasta ? { lasta, totalt: SKANNADE } : null, result: null, error: null });
  if (!j.klar) {
    j.klar = true;
    laggTillSkannade();
  }
  const rader = lista().filter((r) => iPerioden(r, j.fran, j.till));
  const fran = j.fran ?? dag(30);
  const till = j.till ?? dag(0);
  const s = sammanstall(rader, fran, till);
  return json({
    status: "completed",
    forlopp: { lasta: SKANNADE, totalt: SKANNADE },
    result: { genomlasta: SKANNADE, nya_kvitton: 2, redan_lasta: 3, misslyckade: 1, handelser: handelser(), kvitton: rader, sammanfattning: s, text: s.text, forbehall: FORBEHALL, integritetsnotis: INTEGRITETSNOTIS },
    error: null
  });
}

// ---- Godkännandet ----------------------------------------------------------------------
function godkann(r: Rad, kropp: Record<string, unknown>): Response {
  if (r.status === "klar") return json({ detail: "Kvittot är redan godkänt. Rensa perioden och läs in det igen för att rätta det." }, 409);
  const betal = kropp.betalstatus;
  if (betal !== undefined && betal !== "betald" && betal !== "obetald") return json({ detail: "Betalstatus ska vara betald eller obetald." }, 422);
  if (kropp.datum !== undefined && !/^\d{4}-\d{2}-\d{2}$/.test(String(kropp.datum))) return json({ detail: "Datum ska vara ÅÅÅÅ-MM-DD." }, 422);
  if (kropp.brutto !== undefined && !/^\d+(\.\d{1,2})?$/.test(String(kropp.brutto).replace(/\s/g, "").replace(",", "."))) return json({ detail: "Beloppet går inte att tolka." }, 422);
  if (kropp.momssats !== undefined && !["0.25", "0.12", "0.06", "0"].includes(String(kropp.momssats))) return json({ detail: "Momssatsen ska vara 25, 12, 6 eller 0 %." }, 422);
  if (kropp.kategori !== undefined && !KATEGORIER.includes(String(kropp.kategori))) return json({ detail: `Okänd kategori. Välj en av: ${KATEGORIER.join(", ")}.` }, 422);
  if (typeof kropp.brutto === "string") r.brutto = kropp.brutto.replace(/\s/g, "").replace(",", ".");
  if (typeof kropp.momssats === "string") r.momssats = kropp.momssats;
  if (typeof kropp.datum === "string") r.datum = kropp.datum;
  if (typeof kropp.motpart === "string") r.motpart = kropp.motpart;
  if (typeof kropp.kategori === "string") {
    r.kategori = kropp.kategori;
    r.kategorietikett = ETIKETT[kropp.kategori] ?? kropp.kategori;
  }
  if (typeof betal === "string") r.betalstatus = betal;
  const brister = [
    r.brutto == null ? "belopp i kronor saknas" : null,
    r.momssats == null ? "momssats saknas" : null,
    r.datum == null ? "datum saknas" : null,
    r.motpart == null ? "motpart saknas" : null,
    r.kategori == null && r.riktning !== "intakt" ? "kategori saknas" : null,
    r.betalstatus == null ? "betalstatus saknas" : null
  ].filter((b): b is string => b != null);
  if (brister.length) return json({ godkand: false, brister, underlag: r });
  r.status = "klar";
  r.anmarkning = "Godkänt manuellt.";
  return json({ godkand: true, underlag: r });
}

// ---- Uppladdningen ----------------------------------------------------------------------
let uppladdade = 0;
async function underlag(init?: RequestInit): Promise<Response> {
  const form = init?.body instanceof FormData ? init.body : null;
  const fil = form?.get("fil");
  const riktning = String(form?.get("riktning") ?? "kostnad");
  await new Promise((r) => setTimeout(r, 700));
  if (riktning !== "kostnad" && riktning !== "intakt") return json({ detail: "Riktningen ska vara kostnad eller intakt." }, 422);
  if (!(fil instanceof File)) return json({ detail: "Ingen fil." }, 422);
  if (/fel|\.txt$|\.docx?$/i.test(fil.name)) {
    const tips = riktning === "intakt" ? "" : " Är det en faktura ni skickat till en kund? Ladda upp den med Ladda upp kundfaktura.";
    return json({ detail: `Filen ser inte ut att vara ett kvitto eller en leverantörsfaktura, så den sparades inte.${tips}` }, 422);
  }
  const fore = lista().find((r) => r.filnamn === fil.name && r.kalla === "uppladdning");
  if (fore) return json({ detail: `Samma fil är redan uppladdad (${fil.name}, ${fore.datum ?? "utan datum"}). Dubbletten sparades inte.` }, 422);
  uppladdade += 1;
  const intakt = riktning === "intakt";
  const ny = rad({
    datum: dag(0),
    filnamn: fil.name,
    kalla: "uppladdning",
    motpart: intakt ? "Kundexemplet AB" : "Exempelleverantören AB",
    brutto: intakt ? "12500.00" : uppladdade % 2 ? "845.00" : "129.00",
    riktning: intakt ? "intakt" : "kostnad",
    kategori: intakt ? null : "kontorsmateriel",
    klass: intakt ? "kundfaktura" : "kvitto",
    ...(uppladdade % 2 === 0 && !intakt
      ? { status: "granska_manuellt", granskningsstatus: "BEHÖVER_GRANSKNING", flaggor: ["osäker_klassning"], anmarkning: "Osäkert om det här är kontorsmateriel eller förbrukningsinventarier." }
      : {})
  });
  lista().unshift(ny);
  return json({ underlag: ny, status: ny.status, granskningsstatus: ny.granskningsstatus, brister: [], alla: [ny], forbehall: FORBEHALL });
}

// ---- Assistenten ----------------------------------------------------------------------
function chatt(init?: RequestInit): Response {
  let fraga = "";
  try {
    fraga = String((JSON.parse(String(init?.body ?? "{}")) as { meddelande?: unknown }).meddelande ?? "").trim();
  } catch {
    fraga = "";
  }
  if (!fraga) return json({ detail: "Skriv en fråga." }, 422);
  if (lage("chatt") === "fel") return json({ offline: true, error: "Kvittohanteraren har svårt att nå sin motor just nu. Den brukar vara tillbaka inom en minut. Vänta en liten stund och prova igen." }, 503);
  const f = fraga.toLowerCase();
  const manad = { fran: `${dag(0).slice(0, 8)}01`, till: dag(0) };
  const rader = lista().filter((r) => r.datum != null && r.datum >= manad.fran && r.datum <= manad.till && r.status === "klar" && r.riktning !== "intakt");
  const svar = (reply: string, grundad = true) =>
    json({ reply, grundad, brister: grundad ? [] : ["en siffra gick inte att härleda"], verktygsanrop: grundad ? 1 : 0, latency_ms: 840, forbehall: FORBEHALL });
  if (/prognos|nästa år|gissa/.test(f)) {
    return svar("Jag kan bara svara med siffror som går att hämta ur dina kvitton. Fråga gärna om en period, en kategori eller ett enskilt kvitto.", false);
  }
  if (/resor|resa|travel/.test(f)) {
    const resor = rader.filter((r) => r.kategori === "biljett" || r.kategori === "kost_och_logi");
    return svar(`Under perioden ${manad.fran} till ${manad.till} har ni lagt ${visa(resor.reduce((a, r) => a + ore(r.brutto), 0))} på resor, fördelat på ${resor.length} kvitton (transport och logi). Kvitton som väntar på granskning räknas inte in.`);
  }
  if (/granska|review/.test(f)) {
    const vantar = lista().filter((r) => r.status !== "klar");
    return svar(`${vantar.length} underlag väntar på granskning:\n${vantar.map((r) => `- ${r.motpart ?? r.filnamn ?? "Kvitto"} (${r.datum ?? "utan datum"}): ${r.anmarkning}`).join("\n")}`);
  }
  if (/moms|vat/.test(f)) {
    return svar(`Kvittona från ${manad.fran} till ${manad.till} innehåller ${visa(rader.reduce((a, r) => a + moms(r), 0))} i ingående moms, fördelat på ${rader.length} avlästa kvitton.`);
  }
  return svar(`Från ${manad.fran} till ${manad.till} finns ${rader.length} avlästa kvitton på ${visa(rader.reduce((a, r) => a + ore(r.brutto), 0))}. Fråga gärna om en kategori, momsen eller vad som väntar på granskning.`);
}

/** Svarar på kvittovägarna, och `null` för allt annat. */
export function svaraKvitton(url: URL, init?: RequestInit): Promise<Response> | null {
  if (url.pathname !== BAS && !url.pathname.startsWith(`${BAS}/`)) return null;
  if (typeof window !== "undefined" && arPublikDemo(window.location.pathname)) return null;
  const v = url.pathname.slice(BAS.length) || "/";
  const metod = (init?.method ?? "GET").toUpperCase();
  const fran = url.searchParams.get("fran");
  const till = url.searchParams.get("till");
  const motorn = () => json({ offline: true, error: "Kvittohanteraren har svårt att nå sin motor just nu. Den brukar vara tillbaka inom en minut. Vänta en liten stund och prova igen." }, 503);

  // Proxyns skrivspärr (lib/crm/kvittosparr.ts): läsrollen och kundbesöket skriver inget.
  const sparr = kvittosparr(metod, v.slice(1), { arLasare: lage("roll") === "lasare", impersonerar: lage("besok") === "1" });
  if (sparr) return vanta(() => json(sparr.kropp, sparr.status));

  if (metod === "GET" && v === "/mejlkonto") {
    return vanta(() => (lage("inkorg") === "ingen" ? json({ kopplad: false, integritetsnotis: INTEGRITETSNOTIS }) : json({ kopplad: true, leverantor: "gmail", adress: "kvitton@exempelbolaget.test", integritetsnotis: INTEGRITETSNOTIS })));
  }
  if (metod === "GET" && v === "/") {
    if (lage("kvitton") === "fel") return vanta(motorn, 500);
    return vanta(() => json({ kvitton: lista().filter((r) => iPerioden(r, fran, till)), forbehall: FORBEHALL, integritetsnotis: INTEGRITETSNOTIS }), lage("kvitton") === "seg" ? 30_000 : 320);
  }
  if (metod === "GET" && v === "/sammanfattning") {
    if (lage("kvitton") === "fel") return vanta(motorn, 500);
    if (!fran || !till) return vanta(() => json({ detail: "fran och till krävs." }, 422));
    return vanta(() => json(sammanstall(lista().filter((r) => iPerioden(r, fran, till)), fran, till)));
  }
  if (metod === "POST" && v === "/skanning") {
    if (lage("inkorg") === "ingen") {
      return vanta(() => json({ detail: "Ingen mejlinkorg är kopplad ännu. Koppla Gmail eller Outlook under Inställningar, eller ladda upp kvitton manuellt." }, 409));
    }
    const pagande = [...jobb.entries()].find(([, j]) => !j.klar && Date.now() - j.start < SKANNADE * STEG_MS + 5000);
    if (pagande) return vanta(() => json({ job_id: pagande[0], pagar: true }, 202));
    const id = `skanning-${jobb.size + 1}`;
    jobb.set(id, { start: Date.now(), fran, till, klar: false });
    return vanta(() => json({ job_id: id, pagar: false }, 202));
  }
  const skanning = /^\/skanning\/([^/]+)$/.exec(v);
  if (metod === "GET" && skanning) return vanta(() => lasJobb(decodeURIComponent(skanning[1])));
  if (metod === "POST" && v === "/underlag") return underlag(init);
  const atgard = /^\/([^/]+)\/(godkann|riktning)$/.exec(v);
  if (metod === "POST" && atgard) {
    const r = lista().find((x) => x.id === decodeURIComponent(atgard[1]));
    if (!r) return vanta(() => json({ detail: "Kvittot finns inte." }, 404));
    let kropp: Record<string, unknown> = {};
    try {
      kropp = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
    } catch {
      kropp = {};
    }
    if (atgard[2] === "godkann") return vanta(() => godkann(r, kropp), 600);
    return vanta(() => {
      if (kropp.riktning !== "kostnad" && kropp.riktning !== "intakt") return json({ detail: "Riktningen ska vara kostnad eller intakt." }, 422);
      if (r.status === "klar") return json({ detail: "Underlaget är redan godkänt. Rensa perioden och läs in det igen för att ändra det." }, 409);
      r.riktning = kropp.riktning;
      if (r.riktning === "intakt") {
        r.kategori = null;
        r.kategorietikett = "Okategoriserat";
      }
      return json({ underlag: r });
    }, 500);
  }
  if (metod === "DELETE" && v === "/period") {
    if (!fran || !till) return vanta(() => json({ detail: "fran och till krävs." }, 422));
    return vanta(() => {
      const fore = lista().length;
      data = lista().filter((r) => !iPerioden(r, fran, till));
      return json({ raderade: fore - data.length });
    }, 700);
  }
  if (metod === "GET" && v === "/export.csv") {
    if (!fran || !till) return vanta(() => json({ detail: "fran och till krävs." }, 422));
    const rubrik = ["Datum", "Typ", "Motpart", "Belopp (SEK)", "Originalbelopp", "Moms", "Kategori", "Källa", "Status", "Anmärkning"];
    const rader = lista()
      .filter((r) => iPerioden(r, fran, till))
      .map((r) => [r.datum ?? "", r.riktning === "intakt" ? "Intäkt" : "Kostnad", r.motpart ?? r.filnamn ?? "", r.brutto ?? "", r.belopp_original ?? "", r.momssats ?? "", r.riktning === "intakt" ? "Kundfaktura" : r.kategorietikett, r.kalla, r.status, r.anmarkning]);
    const csv = "﻿" + [rubrik, ...rader].map((rad_) => rad_.map((c) => (/[;"\n]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c)).join(";")).join("\r\n");
    return vanta(() => new Response(csv, { status: 200, headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": `attachment; filename="kvitton-${fran}-${till}.csv"` } }), 500);
  }
  if (metod === "POST" && v === "/chat") return vanta(() => chatt(init), 1100);
  return vanta(() => json({ detail: "Sidan finns inte." }, 404));
}
