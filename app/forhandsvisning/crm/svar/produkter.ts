/**
 * Förhandsvisningens svar för Leads › Produkter (planen P6 steg 7), i backendens form
 * (snajp-support/app/api/leads_produkter.py):
 *
 * - `GET|POST /leads/produkter`, `GET|PUT|DELETE /leads/produkter/{id}`
 * - `GET /leads/produkter/{id}/korningar` → `{ korningar }` (svar/korningar.ts, märkta med produkten)
 * - `GET|POST /leads/produkter/{id}/upplagg` → `{ upplagg, max_egna, val }`
 * - `GET|PUT|DELETE /leads/upplagg/{id}`, `PUT .../standard`, `POST .../exempel` (202)
 * - `GET|POST /leads/produkter/{id}/test`, `PUT /leads/tester/{id}`
 *
 * Lägena står i adressen, så att varje läge går att visa och fotografera:
 *
 * - `?produktlage=tom|en|flera|fel|laddar` (standard `flera`). `?produkter=` är redan
 *   arbetsytans produkter (Leads, Support) och används inte här.
 * - `?produkttest=inget|tidigt|ledare` (standard `tidigt`): testet för den första produkten.
 * - `?exempel=pagar|klar|fel` (standard `klar`): provutkastet på det första egna upplägget.
 *
 * Skrivningar nekas under ett kundbesök (`?besok=1`) med backendens 403 `kundbesok`, och
 * okända fält ger 422 som pydantic (`extra: forbid`). Påhittade produkter och bolag
 * (domänen .test), märkta som exempel här och bara här. Skrivningar ändrar datan tills
 * sidan laddas om.
 */
import { korningarForProdukt } from "./korningar";

type Lank = { etikett: string; url: string };
type Malgrupp = { segment: { bransch: string; varfor: string }[]; offentlig_sektor: boolean };
type Produktrad = { id: string; namn: string; nytta: string; instruktion: string; lankar: Lank[]; malgrupp: Malgrupp; avsandare_id: null; ordning: number; arkiverad: boolean; created_at: string; updated_at: string };
type Falt = { langd: string; oppning: string; delar: { del: string; pa: boolean }[]; avslut: string; amnesrad: string; instruktion: string; forebild: string };
type Exempel = { status: "pagar" | "klar" | "fel" | "avbrutet"; startad_at: string | null; klar_at: string | null; bolag: string; amne: string; text: string; fynd: { kod: string; beskrivning: string; beskrivning_en?: string }[]; fel: string | null };
type Upplaggsrad = { id: string; produkt_id: string; namn: string; bas: "a" | "b" | "eget"; last: boolean; standard: boolean; arkiverad: boolean; falt: Falt | null; exempel: Exempel | null; created_at: string; updated_at: string };
type Arm = { nyckel: string; upplagg_id: string; erbjudande: string | null; vikt: number };
type Testrad = { id: string; produkt_id: string; status: "aktivt" | "pausat" | "avslutat"; armar: Arm[]; created_at: string; avslutat_at: string | null };
type Rakning = { utkast: number; skickade: number; svar: number; positiva: number; moten: number; ja: number; nej: number; kanske: number; fragor: number };

const iso = (timmar: number) => new Date(Date.now() - timmar * 36e5).toISOString();
const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
const fel = (status: number, code: string, meddelande: string, message: string) => json({ detail: { code, message, meddelande } }, status);
const extra = () => json({ detail: [{ type: "extra_forbidden", loc: ["body"], msg: "Extra inputs are not permitted" }] }, 422);
const adressens = (namn: string) => new URLSearchParams(window.location.search).get(namn);

let lopnr = 100;
const nyttId = (serie: string) => `00000000-0000-4000-${serie}-${String(100000000000 + lopnr++).slice(-12)}`;

// ---- Exempeldata ------------------------------------------------------------------------------------

const P1 = "00000000-0000-4000-e500-000000000001";
const P2 = "00000000-0000-4000-e500-000000000002";
const P3 = "00000000-0000-4000-e500-000000000003";

const STANDARDFALT: Falt = {
  langd: "mellan",
  oppning: "verksamhet",
  delar: [
    { del: "ingang", pa: true },
    { del: "vad_vi_gor", pa: true },
    { del: "bevis", pa: false },
    { del: "erbjudande", pa: true },
    { del: "avslut", pa: true }
  ],
  avslut: "mote",
  amnesrad: "pastaende",
  instruktion: "",
  forebild: ""
};
const LANGDTAK: Record<string, number> = { kort: 90, mellan: 130, utforlig: 180 };

function produkt(id: string, namn: string, nytta: string, ordning: number, mer: Partial<Produktrad> = {}): Produktrad {
  return { id, namn, nytta, instruktion: "", lankar: [], malgrupp: { segment: [], offentlig_sektor: false }, avsandare_id: null, ordning, arkiverad: false, created_at: iso(900), updated_at: iso(40), ...mer };
}

let PRODUKTER: Produktrad[] = [];
let UPPLAGG: Upplaggsrad[] = [];
let TESTER: Testrad[] = [];
let BYGGD = "";

function lasta(produktId: string, standard: "a" | "b"): Upplaggsrad[] {
  return (["a", "b"] as const).map((bas) => ({
    id: nyttId(bas === "a" ? "e510" : "e511"),
    produkt_id: produktId,
    namn: bas === "a" ? "A, utförlig" : "B, kort och rakt på",
    bas,
    last: true,
    standard: bas === standard,
    arkiverad: false,
    falt: null,
    exempel: null,
    created_at: iso(900),
    updated_at: iso(900)
  }));
}

/** Provutkastet i adressens läge (`?exempel=`). */
function exempelI(lage: string | null): Exempel {
  const bolag = "Låtsasbygget i Norr AB";
  if (lage === "pagar") return { status: "pagar", startad_at: new Date().toISOString(), klar_at: null, bolag, amne: "", text: "", fynd: [], fel: null };
  if (lage === "fel") return { status: "fel", startad_at: iso(0.2), klar_at: iso(0.19), bolag, amne: "", text: "", fynd: [], fel: "tidsgrans" };
  return {
    status: "klar",
    startad_at: iso(3),
    klar_at: iso(2.98),
    bolag,
    amne: "Samtalen när ni är ute på bygget?",
    text:
      "Hej Kim,\n\nNi bygger om kök och badrum i Umeå, och de flesta av era kunder ringer medan ni står på ett jobb.\n\nVi kopplar era samtal till den som är ledig, och det som inte hinns med blir ett sms med namn och nummer. Det tar en kvart att sätta upp.\n\nVore det värt tio minuter nästa vecka att se hur det skulle fungera för er?\n\nVänliga hälsningar,\nKim Exempel",
    fynd: [{ kod: "lang_mening", beskrivning: "En mening har 31 ord. Taket är 25.", beskrivning_en: "A sentence is too long." }],
    fel: null
  };
}

function bygg() {
  const lage = adressens("produktlage") ?? "flera";
  const testlage = adressens("produkttest") ?? "tidigt";
  const nyckel = `${lage}|${testlage}|${adressens("exempel") ?? ""}`;
  if (BYGGD === nyckel) return;
  BYGGD = nyckel;
  lopnr = 100;
  const vaxel = produkt(P1, "Företagsväxel", "Alla samtal når rätt person, även när ni är ute på jobb.", 0, {
    instruktion: "Nämn att växeln sätts upp på en kvart och att den fungerar i mobilen.",
    lankar: [{ etikett: "Produktsidan", url: "https://exempelbolaget.test/vaxel" }],
    malgrupp: {
      segment: [
        { bransch: "Bygg", varfor: "Många samtal från kunder medan hantverkarna är ute." },
        { bransch: "Fastighetsservice", varfor: "Felanmälningar dygnet runt." }
      ],
      offentlig_sektor: false
    }
  });
  const mobil = produkt(P2, "Mobilabonnemang", "Ett pris per anställd och ingen bindningstid.", 1, {
    malgrupp: { segment: [{ bransch: "Transport", varfor: "Förare som ringer hela dagen." }], offentlig_sektor: true }
  });
  const larm = produkt(P3, "Larmtelefon", "Larm som når jouren direkt.", 2, { arkiverad: true });
  PRODUKTER = lage === "tom" ? [] : lage === "en" ? [vaxel] : [vaxel, mobil, larm];
  UPPLAGG = [];
  TESTER = [];
  for (const p of PRODUKTER) UPPLAGG.push(...lasta(p.id, p.id === P2 ? "b" : "a"));
  if (PRODUKTER.some((p) => p.id === P1)) {
    const kort = {
      id: "00000000-0000-4000-e512-000000000001",
      produkt_id: P1,
      namn: "Kort med fråga om samtalen",
      bas: "eget" as const,
      last: false,
      standard: false,
      arkiverad: false,
      falt: { ...STANDARDFALT, langd: "kort", oppning: "fraga", avslut: "fraga", amnesrad: "fraga", instruktion: "Skriv du-form. Nämn aldrig pris." },
      exempel: exempelI(adressens("exempel")),
      created_at: iso(300),
      updated_at: iso(3)
    };
    const handelse = {
      id: "00000000-0000-4000-e512-000000000002",
      produkt_id: P1,
      namn: "Händelse och möte",
      bas: "eget" as const,
      last: false,
      standard: false,
      arkiverad: false,
      // Utan delen Erbjudande: en arm med ett erbjudande på det här upplägget nekas (granskningen av P6, S3).
      falt: { ...STANDARDFALT, oppning: "handelse", delar: STANDARDFALT.delar.map((d) => (d.del === "erbjudande" ? { ...d, pa: false } : d)) },
      exempel: null,
      created_at: iso(200),
      updated_at: iso(200)
    };
    UPPLAGG.push(kort, handelse);
    const b = UPPLAGG.find((u) => u.produkt_id === P1 && u.bas === "b")!;
    if (testlage !== "inget") {
      TESTER.push({
        id: "00000000-0000-4000-e520-000000000001",
        produkt_id: P1,
        status: "aktivt",
        armar: [
          { nyckel: "arm1", upplagg_id: b.id, erbjudande: null, vikt: 1 },
          { nyckel: "arm2", upplagg_id: kort.id, erbjudande: "gratis_prov", vikt: 2 }
        ],
        created_at: iso(testlage === "ledare" ? 500 : 70),
        avslutat_at: null
      });
    }
    TESTER.push({
      id: "00000000-0000-4000-e520-000000000000",
      produkt_id: P1,
      status: "avslutat",
      armar: [
        { nyckel: "arm1", upplagg_id: UPPLAGG.find((u) => u.produkt_id === P1 && u.bas === "a")!.id, erbjudande: null, vikt: 1 },
        { nyckel: "arm2", upplagg_id: b.id, erbjudande: null, vikt: 1 }
      ],
      created_at: iso(1400),
      avslutat_at: iso(600)
    });
  }
}

// ---- Formerna API:t lämnar ---------------------------------------------------------------------------

const ERBJUDANDENAMN: Record<string, string> = { gratis_prov: "Testa gratis", "eget-hostpris": "Höstpris på växeln" };
/** Erbjudandena med villkor per produkt (samma som svar/kampanjer.ts har ifyllt). */
const ERBJUDBARA: Record<string, string[]> = { [P1]: ["gratis_prov", "eget-hostpris"], [P2]: ["eget-hostpris"] };

function medLage(p: Produktrad) {
  const egna = UPPLAGG.filter((u) => u.produkt_id === p.id && !u.arkiverad);
  const t = TESTER.find((x) => x.produkt_id === p.id && x.status !== "avslutat");
  return { ...p, upplagg: egna.map((u) => ({ id: u.id, namn: u.namn, bas: u.bas, standard: u.standard })), test: t ? { id: t.id, status: t.status, armar: t.armar.length } : null };
}

function upplaggUt(u: Upplaggsrad) {
  // A och B har inget tak i svaret, som i upplagg.for_kunden: deras längd sätts av Snajp.
  const tak = u.falt ? LANGDTAK[u.falt.langd] : null;
  let exempel = u.exempel;
  // Ett prov som pågått i över fem minuter är avbrutet (upplaggsexempel.for_kunden).
  if (exempel?.status === "pagar" && exempel.startad_at && Date.now() - Date.parse(exempel.startad_at) > 5 * 60_000) exempel = { ...exempel, status: "avbrutet" };
  return { id: u.id, produkt_id: u.produkt_id, namn: u.namn, bas: u.bas, last: u.last, standard: u.standard, arkiverad: u.arkiverad, falt: u.falt, ordtak: tak, exempel, created_at: u.created_at, updated_at: u.updated_at };
}

/** Räkningen per arm i adressens testläge: under 30 skickade är det för tidigt, med ledaren en tydlig skillnad. */
function rakning(t: Testrad, nyckel: string): Rakning {
  const ledare = adressens("produkttest") === "ledare" || t.status === "avslutat";
  const forst = nyckel === "arm1";
  if (ledare) return forst ? { utkast: 66, skickade: 61, svar: 6, positiva: 2, moten: 1, ja: 2, nej: 3, kanske: 1, fragor: 0 } : { utkast: 70, skickade: 64, svar: 15, positiva: 11, moten: 4, ja: 9, nej: 3, kanske: 2, fragor: 1 };
  return forst ? { utkast: 14, skickade: 12, svar: 2, positiva: 1, moten: 0, ja: 1, nej: 1, kanske: 0, fragor: 0 } : { utkast: 27, skickade: 21, svar: 4, positiva: 3, moten: 1, ja: 2, nej: 1, kanske: 1, fragor: 0 };
}
const andel = (a: number, b: number) => (b ? Math.round((a / b) * 1e4) / 1e4 : null);

function testUt(t: Testrad) {
  const armar = t.armar.map((a) => {
    const r = rakning(t, a.nyckel);
    const u = UPPLAGG.find((x) => x.id === a.upplagg_id);
    return {
      nyckel: a.nyckel,
      namn: u?.namn ?? "",
      ...r,
      svarsfrekvens: andel(r.svar, r.skickade),
      positiv_andel: andel(r.positiva, r.skickade),
      ja_andel: andel(r.ja, r.svar),
      nej_andel: andel(r.nej, r.svar),
      kanske_andel: andel(r.kanske, r.svar),
      fragor_andel: andel(r.fragor, r.svar),
      lage: "for_tidigt" as "leder" | "for_tidigt",
      upplagg_id: a.upplagg_id,
      erbjudande: a.erbjudande,
      erbjudande_namn: a.erbjudande ? (ERBJUDANDENAMN[a.erbjudande] ?? null) : null,
      vikt: a.vikt
    };
  });
  const harLedare = (adressens("produkttest") === "ledare" && t.status !== "avslutat") || t.status === "avslutat";
  const ledare = harLedare ? "arm2" : null;
  for (const a of armar) a.lage = a.nyckel === ledare ? "leder" : "for_tidigt";
  return { id: t.id, produkt_id: t.produkt_id, status: t.status, startat: t.created_at, avslutat: t.avslutat_at, armar, ledare, p_varde: harLedare ? 0.0118 : 0.4721, min_skickade: 30 };
}

const VAL = {
  langd: Object.entries(LANGDTAK).map(([varde, ordtak]) => ({ varde, ordtak })),
  oppning: ["verksamhet", "handelse", "fraga", "erbjudande"],
  delar: ["ingang", "vad_vi_gor", "bevis", "erbjudande", "avslut"],
  avslut: ["fraga", "mote", "demo", "mjukt"],
  amnesrad: ["fraga", "pastaende", "bolag_nytta"],
  instruktion_max: 400,
  forebild_max: 1500,
  namn_max: 60
};

// ---- Svaren ------------------------------------------------------------------------------------------

const FINNS_INTE = () => fel(404, "finns_inte", "Produkten finns inte.", "The product does not exist.");
const UPPLAGG_FINNS_INTE = () => fel(404, "finns_inte", "Upplägget finns inte.", "The format does not exist.");
const KUNDBESOK = () =>
  fel(403, "kundbesok", "Du tittar som kunden. I det läget ändras inte kundens produkter och upplägg.", "You are viewing as the customer. The customer's products and email formats are not changed in that mode.");

function validFalt(f: unknown): Falt | null {
  if (!f || typeof f !== "object") return null;
  const r = { ...STANDARDFALT, ...(f as Partial<Falt>) };
  if (!(r.langd in LANGDTAK) || !VAL.oppning.includes(r.oppning) || !VAL.avslut.includes(r.avslut) || !VAL.amnesrad.includes(r.amnesrad)) return null;
  if (!r.delar.some((d) => d.pa && (d.del === "vad_vi_gor" || d.del === "erbjudande"))) return null;
  if (r.instruktion.length > 400 || r.forebild.length > 1500) return null;
  return r;
}

/** Svarar på produkternas, uppläggens och testens vägar, och `null` för allt annat. */
export function svaraProdukter(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  if (!v.startsWith("/produkter") && !v.startsWith("/upplagg/") && !v.startsWith("/tester/")) return null;
  bygg();
  const lage = adressens("produktlage") ?? "flera";
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();
  const skriver = metod !== "GET";
  if (skriver && adressens("besok") === "1") return vanta(KUNDBESOK);
  if (lage === "laddar") return new Promise<Response>(() => {});
  if (lage === "fel" && !skriver) return vanta(() => new Response("Internal Server Error", { status: 500 }));

  // ---- Produkterna -------------------------------------------------------------------------------
  if (v === "/produkter" && metod === "GET") {
    const medArkiverade = url.searchParams.get("arkiverade") === "true";
    return vanta(() => json({ produkter: PRODUKTER.filter((p) => medArkiverade || !p.arkiverad).map(medLage), max: 8 }));
  }
  if (v === "/produkter" && metod === "POST") {
    return vanta(() => {
      const tillatna = new Set(["namn", "nytta", "instruktion", "lankar", "malgrupp"]);
      if (Object.keys(kropp).some((k) => !tillatna.has(k))) return extra();
      const namn = String(kropp.namn ?? "").trim();
      if (!namn) return json({ detail: [{ type: "string_too_short", loc: ["body", "namn"], msg: "String should have at least 1 character" }] }, 422);
      if (PRODUKTER.some((p) => !p.arkiverad && p.namn.toLowerCase() === namn.toLowerCase())) {
        return fel(409, "namn_upptaget", `Det finns redan en produkt som heter ${namn}.`, `There is already a product called ${namn}.`);
      }
      if (PRODUKTER.filter((p) => !p.arkiverad).length >= 8) return fel(409, "for_manga", "Ni har redan 8 produkter. Arkivera en för att lägga till en ny.", "You already have 8 products. Archive one to add a new one.");
      const p = produkt(nyttId("e500"), namn, String(kropp.nytta ?? ""), PRODUKTER.length, { created_at: new Date().toISOString(), updated_at: new Date().toISOString() });
      PRODUKTER.push(p);
      UPPLAGG.push(...lasta(p.id, "a"));
      return json(medLage(p), 201);
    }, 380);
  }
  const korningar = v.match(/^\/produkter\/([^/]+)\/korningar$/);
  if (korningar && metod === "GET") {
    const p = PRODUKTER.find((x) => x.id === korningar[1]);
    return vanta(() => (p ? json({ korningar: korningarForProdukt(p.id) }) : FINNS_INTE()));
  }
  const upplaggvag = v.match(/^\/produkter\/([^/]+)\/upplagg$/);
  if (upplaggvag) {
    const p = PRODUKTER.find((x) => x.id === upplaggvag[1]);
    if (!p) return vanta(FINNS_INTE);
    if (metod === "GET") return vanta(() => json({ upplagg: UPPLAGG.filter((u) => u.produkt_id === p.id && !u.arkiverad).map(upplaggUt), max_egna: 8, val: VAL }));
    if (metod === "POST") {
      return vanta(() => {
        if (Object.keys(kropp).some((k) => k !== "namn" && k !== "falt")) return extra();
        const namn = String(kropp.namn ?? "").trim();
        if (!namn || namn.length > 60) return fel(422, "namn", "Ge upplägget ett namn på högst 60 tecken.", "Give the format a name of at most 60 characters.");
        const falt = validFalt(kropp.falt ?? {});
        if (!falt) return fel(422, "falt", "Uppläggets fält har ett val som inte finns.", "The format's fields have a choice that does not exist.");
        const u: Upplaggsrad = { id: nyttId("e512"), produkt_id: p.id, namn, bas: "eget", last: false, standard: false, arkiverad: false, falt, exempel: null, created_at: new Date().toISOString(), updated_at: new Date().toISOString() };
        UPPLAGG.push(u);
        return json(upplaggUt(u), 201);
      }, 320);
    }
  }
  const testvag = v.match(/^\/produkter\/([^/]+)\/test$/);
  if (testvag) {
    const p = PRODUKTER.find((x) => x.id === testvag[1]);
    if (!p) return vanta(FINNS_INTE);
    const alla = TESTER.filter((t) => t.produkt_id === p.id);
    if (metod === "GET") {
      const oavslutat = alla.find((t) => t.status !== "avslutat");
      return vanta(() =>
        json({
          test: oavslutat ? testUt(oavslutat) : null,
          tidigare: alla.filter((t) => t.status === "avslutat").map(testUt),
          erbjudanden: (ERBJUDBARA[p.id] ?? []).map((nyckel) => ({ nyckel, namn: ERBJUDANDENAMN[nyckel] })),
          min_armar: 2,
          max_armar: 4,
          min_skickade: 30
        })
      );
    }
    if (metod === "POST") {
      return vanta(() => {
        if (alla.some((t) => t.status !== "avslutat")) return fel(409, "test_finns", "Produkten har redan ett test som inte är avslutat. Avsluta det innan du startar ett nytt.", "The product already has a test that has not ended. End it before starting a new one.");
        const armar = Array.isArray(kropp.armar) ? (kropp.armar as { upplagg_id?: string; erbjudande?: string | null; vikt?: number }[]) : [];
        if (armar.length < 2 || armar.length > 4) return json({ detail: [{ type: "too_short", loc: ["body", "armar"], msg: "List should have at least 2 items after validation" }] }, 422);
        const sedda = new Set<string>();
        for (const a of armar) {
          if (!UPPLAGG.some((u) => u.id === a.upplagg_id && u.produkt_id === p.id && !u.arkiverad)) return fel(422, "upplagg_saknas", "Upplägget finns inte bland produktens upplägg.", "The format is not one of the product's formats.");
          if (a.erbjudande && !(ERBJUDBARA[p.id] ?? []).includes(a.erbjudande)) return fel(422, "erbjudande_saknas", "Erbjudandet saknar villkor för produkten. Fyll i villkoren under Erbjudanden först.", "The offer has no terms for the product. Fill in the terms under Offers first.");
          const k = `${a.upplagg_id}|${a.erbjudande ?? ""}`;
          if (sedda.has(k)) return fel(422, "dubbel_arm", "Två armar är likadana. Varje arm ska skilja sig i upplägg eller erbjudande.", "Two arms are identical. Each arm must differ in format or offer.");
          sedda.add(k);
        }
        const t: Testrad = { id: nyttId("e520"), produkt_id: p.id, status: "aktivt", armar: armar.map((a, i) => ({ nyckel: `arm${i + 1}`, upplagg_id: String(a.upplagg_id), erbjudande: a.erbjudande ?? null, vikt: Number(a.vikt ?? 1) })), created_at: new Date().toISOString(), avslutat_at: null };
        TESTER.unshift(t);
        return json(testUt(t), 201);
      }, 380);
    }
  }
  const produktvag = v.match(/^\/produkter\/([^/]+)$/);
  if (produktvag) {
    const p = PRODUKTER.find((x) => x.id === produktvag[1]);
    if (!p) return vanta(FINNS_INTE);
    if (metod === "GET") return vanta(() => json(medLage(p)));
    if (metod === "PUT") {
      return vanta(() => {
        const tillatna = new Set(["namn", "nytta", "instruktion", "lankar", "malgrupp", "arkiverad"]);
        if (Object.keys(kropp).some((k) => !tillatna.has(k))) return extra();
        if (typeof kropp.namn === "string") {
          const namn = kropp.namn.trim();
          if (PRODUKTER.some((x) => x.id !== p.id && !x.arkiverad && x.namn.toLowerCase() === namn.toLowerCase())) {
            return fel(409, "namn_upptaget", `Det finns redan en produkt som heter ${namn}.`, `There is already a product called ${namn}.`);
          }
          p.namn = namn;
        }
        if (typeof kropp.nytta === "string") p.nytta = kropp.nytta;
        if (typeof kropp.instruktion === "string") p.instruktion = kropp.instruktion;
        if (Array.isArray(kropp.lankar)) {
          const lankar = kropp.lankar as Lank[];
          if (lankar.some((l) => !/^https?:\/\/[^\s<>"']{4,}$/i.test(l.url ?? ""))) return fel(422, "lank", "En länk ska börja med https:// eller http://.", "A link must start with https:// or http://.");
          p.lankar = lankar.map((l) => ({ etikett: (l.etikett ?? "").trim(), url: l.url.trim() }));
        }
        if (kropp.malgrupp && typeof kropp.malgrupp === "object") p.malgrupp = kropp.malgrupp as Malgrupp;
        if (kropp.arkiverad === false) p.arkiverad = false;
        p.updated_at = new Date().toISOString();
        return json(medLage(p));
      }, 320);
    }
    if (metod === "DELETE") {
      return vanta(() => {
        // Arkiveringen avslutar produktens test (produkter.arkivera) och lämnar produkten utan läget.
        p.arkiverad = true;
        for (const t of TESTER) if (t.produkt_id === p.id && t.status !== "avslutat") Object.assign(t, { status: "avslutat", avslutat_at: new Date().toISOString() });
        return json({ ...p });
      }, 320);
    }
  }

  // ---- Uppläggen ---------------------------------------------------------------------------------
  const exempelvag = v.match(/^\/upplagg\/([^/]+)\/exempel$/);
  if (exempelvag && metod === "POST") {
    const u = UPPLAGG.find((x) => x.id === exempelvag[1] && !x.arkiverad);
    if (!u) return vanta(UPPLAGG_FINNS_INTE);
    return vanta(() => {
      if (u.exempel?.status === "pagar" && upplaggUt(u).exempel?.status === "pagar") return fel(409, "pagar", "Ett provutkast skrivs redan för upplägget. Det tar oftast under en minut.", "A sample draft is already being written for this format. It usually takes less than a minute.");
      if (!korningarForProdukt(u.produkt_id).length && u.produkt_id !== P1) {
        return fel(409, "ingen_korning", "Det finns inget bolag att skriva provet mot än. Kör Iris en gång, så skrivs provet mot ett av bolagen.", "There is no company to write the sample for yet. Run Iris once, and the sample is written for one of the companies.");
      }
      const startad = new Date().toISOString();
      u.exempel = { status: "pagar", startad_at: startad, klar_at: null, bolag: "Låtsasbygget i Norr AB", amne: "", text: "", fynd: [], fel: null };
      // Provet blir klart efter några sekunder, som när utkastkedjan skrivit klart i bakgrunden.
      window.setTimeout(() => {
        if (u.exempel?.startad_at === startad) u.exempel = { ...exempelI("klar"), startad_at: startad, klar_at: new Date().toISOString() };
      }, 6000);
      return json(upplaggUt(u), 202);
    }, 300);
  }
  const standardvag = v.match(/^\/upplagg\/([^/]+)\/standard$/);
  if (standardvag && metod === "PUT") {
    const u = UPPLAGG.find((x) => x.id === standardvag[1] && !x.arkiverad);
    if (!u) return vanta(UPPLAGG_FINNS_INTE);
    return vanta(() => {
      for (const x of UPPLAGG) if (x.produkt_id === u.produkt_id) x.standard = x.id === u.id;
      return json(upplaggUt(u));
    });
  }
  const ettUpplagg = v.match(/^\/upplagg\/([^/]+)$/);
  if (ettUpplagg) {
    const u = UPPLAGG.find((x) => x.id === ettUpplagg[1]);
    if (!u) return vanta(UPPLAGG_FINNS_INTE);
    if (metod === "GET") return vanta(() => json(upplaggUt(u)), 160);
    const iTest = TESTER.some((t) => t.produkt_id === u.produkt_id && t.status !== "avslutat" && t.armar.some((a) => a.upplagg_id === u.id));
    if (u.last) return vanta(() => fel(409, "last", "A och B är låsta upplägg. Lägg till ett eget för att ändra något.", "A and B are locked formats. Add your own to change something."));
    if (iTest) return vanta(() => fel(409, "i_test", "Upplägget ingår i ett test som inte är avslutat. Avsluta testet först, så att mätningen håller.", "The format is part of a test that has not ended. End the test first, so the measurement holds."));
    if (metod === "PUT") {
      return vanta(() => {
        if (Object.keys(kropp).some((k) => k !== "namn" && k !== "falt")) return extra();
        if (typeof kropp.namn === "string") u.namn = kropp.namn.trim();
        if (kropp.falt !== undefined) {
          const falt = validFalt(kropp.falt);
          if (!falt) return fel(422, "falt", "Uppläggets fält har ett val som inte finns.", "The format's fields have a choice that does not exist.");
          // Ändrade fält tömmer provet (leads_produkter.andra_upplagg).
          if (JSON.stringify(falt) !== JSON.stringify(u.falt)) u.exempel = null;
          u.falt = falt;
        }
        u.updated_at = new Date().toISOString();
        return json(upplaggUt(u));
      }, 320);
    }
    if (metod === "DELETE") {
      return vanta(() => {
        if (u.standard) return fel(409, "standard", "Det här är produktens standardupplägg. Välj ett annat som standard först.", "This is the product's default format. Choose another one as default first.");
        u.arkiverad = true;
        return json(upplaggUt(u));
      }, 320);
    }
  }

  // ---- Testets läge -----------------------------------------------------------------------------
  const testlage = v.match(/^\/tester\/([^/]+)$/);
  if (testlage && metod === "PUT") {
    const t = TESTER.find((x) => x.id === testlage[1]);
    if (!t) return vanta(() => fel(404, "finns_inte", "Testet finns inte.", "The test does not exist."));
    return vanta(() => {
      if (t.status === "avslutat") return fel(409, "avslutat", "Testet är avslutat och startas inte om. Starta ett nytt test i stället.", "The test has ended and is not restarted. Start a new test instead.");
      const status = kropp.status;
      if (status !== "aktivt" && status !== "pausat" && status !== "avslutat") return json({ detail: [{ type: "literal_error", loc: ["body", "status"], msg: "Input should be 'aktivt', 'pausat' or 'avslutat'" }] }, 422);
      t.status = status;
      if (status === "avslutat") t.avslutat_at = new Date().toISOString();
      return json(testUt(t));
    }, 320);
  }
  return null;
}
