/**
 * Förhandsvisningens svar för Iris konversationer (steg 4.6), i leads-API:ts form
 * (snajp-support/app/api/leads_konversationer.py och inbox.py):
 *
 * - `GET  /leads/konversationer` → `{ konversationer, antal, sammanfattning }`
 * - `GET  /leads/konversationer/{id}` → `{ trad, meddelanden, externa, samtal, handelser, utkast, aterkom_forfallet, generering, forslag_mote, signatur }`
 * - `POST /leads/konversationer/{id}/last` → `{ lasta, olasta }`
 * - `PUT  /leads/konversationer/{id}/utkast` `{ subject, brodtext }` → `{ message_id, handlingar }`
 * - `POST /leads/konversationer/{id}/utkast/valj` `{ vinkel }` → `{ message_id }` (ett annat av Iris förslag)
 * - `POST /leads/konversationer/{id}/utkast/tid` `{ start }` → `{ message_id, brodtext }` (en tid människan valt)
 * - `POST /leads/konversationer/{id}/utkast/skicka` `{ bekraftat_handlingar }` → `{ utfall, besked, skal }` (409 utan bekräftelse)
 * - `POST /leads/konversationer/{id}/utkast/kassera` → `{ kasserat }`
 * - `POST /leads/konversationer/{id}/utkast/{message_id}/aterstall` → `{ aterstallt }`
 * - `POST /leads/konversationer/{id}/utkast/generera` `{ instruktion }` → 202 `{ job_id, pagar }`; klart efter några sekunder
 * - `POST /leads/konversationer/{id}/steg` `{ steg, aterkom_datum }` → `{ steg, kasserat }` (422 för Återkom utan datum)
 * - `POST /leads/konversationer/{id}/extern` `{ riktning, text, tid }` → 201 `{ ok }`
 * - `GET  /inbox?klass=lead&q=` → `{ emails, category_counts, status_counts, visar_test_i_arenden }` (q söker i ämne, brödtext och avsändarens adress)
 * - `POST /inbox/{id}/hanterad` `{ hanterad }` → `{ email_id, hanterad_at }` (404 för ett okänt mejl)
 *
 * Notiserna (`/leads/notiser...`, svar/skalet.ts) läses ur samma händelser, så att
 * en tråd som öppnas släcker sina notiser i klockan och räknaren.
 *
 * Påhittade bolag ur Iris-listan (svar/iris.ts), märkta som exempel här och bara
 * här. Skrivningar ändrar datan tills sidan laddas om.
 */
import { stoppatSvar } from "./beredskap";
import { RADER, type Rad } from "./iris";
import { exempelutkast } from "./iris-utkast";
import { SIGNATUR, SVANS } from "./utkast";

const nu = Date.now();
const iso = (minuter: number) => new Date(nu - minuter * 6e4).toISOString();
const dag = (dagar: number) => new Date(nu + dagar * 864e5).toISOString().slice(0, 10);

type Typ = "svar" | "skickat" | "kasserat" | "utkast";
type Medd = {
  id: string;
  typ: Typ;
  subject: string | null;
  body: string;
  tid: string;
  kasserad_at: string | null;
  ko?: "awaiting_review" | "queued";
  /** Den som svarade (migration 175), bara på svar. */
  avsandare_epost?: string | null;
  avsandare_namn?: string | null;
  /** Iris förslag på samma svar, och vad svaret handlade om (svarston.py). Bara på utkast. */
  forslag?: { vinkel: string; text: string }[];
  mejltyp?: string;
  behover_manniska?: boolean;
};
type Extern = { nyckel: string; kalla: "citat" | "manuell"; riktning: "outbound" | "inbound"; avsandare: string | null; text: string; amne: string | null; tid: string; tid_ur_citat: boolean };
type Handelse = { id: string; typ: string; kalla: "kod" | "manuell"; detalj: Record<string, unknown>; tid: string; notis: boolean; last: boolean };
type Steg = "svarat" | "mote" | "aterkom" | "ej_intresserad" | "kontakta_inte";
type Konv = {
  thread_id: string;
  rad: Rad;
  steg: Steg;
  svarsklass: string | null;
  aterkom_datum: string | null;
  meddelanden: Medd[];
  externa: Extern[];
  samtal: { id: string; utfall: string; anteckning: string | null; aterkom_datum: string | null; tid: string }[];
  handelser: Handelse[];
  generering: { startad: number | null; fel: string | null; startad_at: string | null };
  /** Trådens svarsadress (migration 175): den som svarat när det inte är kontakten. */
  svarsadress?: string | null;
  svarsnamn?: string | null;
};

let lopnr = 1;
const nyttId = (serie: string) => `00000000-0000-4000-${serie}-${String(200000000000 + lopnr++).slice(-12)}`;
const tradId = (i: number) => `00000000-0000-4000-c000-${String(100000000000 + i).slice(-12)}`;
const amne = (r: Rad) => r.amne ?? exempelutkast(r.company_name).amne;
const forman = (r: Rad) => r.contact_name?.split(" ")[0] ?? "";
const hej = (r: Rad) => (forman(r) ? `Hej ${forman(r)},` : "Hej,");
const forstaMejl = (r: Rad) => `${r.brodtext ?? exempelutkast(r.company_name).brodtext}\n\nVänliga hälsningar\n\n${SVANS}`;

function handelse(typ: string, minuter: number, detalj: Record<string, unknown> = {}, notis = false, last = true, kalla: "kod" | "manuell" = "kod"): Handelse {
  return { id: nyttId("d000"), typ, kalla, detalj, tid: iso(minuter), notis, last };
}

/** Meningar som påstår att något redan är gjort (konversation.handlingspastaenden, förenklad för exemplen). */
function handlingar(text: string): string[] {
  const fras = /\b(?:jag|vi) har (?:skickat|bokat|bifogat)\b|inbjudan är skickad|\bbifogar\b|I've sent|please find attached/i;
  return text
    .split(/(?<=[.!?])\s+|\n+/)
    .map((m) => m.trim())
    .filter((m) => m && fras.test(m));
}

function utdrag(body: string, langd = 220) {
  const i = body.search(/^(?:Den|On)\s[^\n]*\b(?:skrev|wrote)\b|^>/m);
  const rad = (i > 0 ? body.slice(0, i) : body).split(/\s+/).join(" ").trim();
  return rad.length > langd ? `${rad.slice(0, langd)}…` : rad;
}

// ---------------------------------------------------------------------------
// Exempel: sju konversationer. Tre att göra (svar med utkast, utkast som påstår
// en handling, återkontakt som passerat), resten i sina steg.
// ---------------------------------------------------------------------------
function konv(i: number, steg: Steg, delar: (r: Rad, k: Konv) => void, status: string): Konv {
  const r = RADER[i];
  r.status = status;
  const skickat = r.skickat_at ?? iso(60 * 24 * 3);
  r.skickat_at = skickat;
  const k: Konv = {
    thread_id: tradId(i),
    rad: r,
    steg,
    svarsklass: null,
    aterkom_datum: null,
    meddelanden: [{ id: nyttId("e200"), typ: "skickat", subject: amne(r), body: forstaMejl(r), tid: skickat, kasserad_at: null }],
    externa: [],
    samtal: [],
    handelser: [],
    generering: { startad: null, fel: null, startad_at: null }
  };
  delar(r, k);
  // Det första mejlet gick ut före det första svaret, oavsett vad listans exempel säger om utskicket.
  const forstaSvar = k.meddelanden.filter((m) => m.typ === "svar").map((m) => m.tid).sort()[0];
  if (forstaSvar && forstaSvar < k.meddelanden[0].tid) k.meddelanden[0].tid = new Date(new Date(forstaSvar).getTime() - 864e5).toISOString();
  return k;
}

/** Iris två till tre förslag (2026-12-13): samma hälsning, olika nästa steg. */
const forslagen = (r: Rad, delar: Record<string, string>) => Object.entries(delar).map(([vinkel, t]) => ({ vinkel, text: `${hej(r)}\n\n${t}` }));

const KONVERSATIONER: Konv[] = [
  konv(5, "svarat", (r, k) => {
    const forslag = forslagen(r, {
      samtal: "Absolut! Priset beror lite på vilken växel ni har i dag, så det enklaste är att vi tar tio minuter så att du får en siffra som stämmer. Hur ser torsdag ut för dig?",
      fraga: "Absolut! För att siffran ska stämma behöver jag bara veta en sak: ska alla tolv ha både växel och mobil?"
    });
    k.svarsklass = "fraga";
    k.meddelanden.push({
      id: nyttId("e300"),
      typ: "svar",
      subject: `Sv: ${amne(r)}`,
      body: `Hej Kim,\n\nTack för mejlet. Det låter intressant, vi ser över växeln efter sommaren. Kan du skicka ett prisexempel för tolv användare?\n\nMvh ${forman(r)}\n\nDen 12 nov. 2026 skrev Kim Exempel <kim@exempelbolaget.test>:\n> ${hej(r)}\n> Jag såg att ni har vuxit.`,
      tid: iso(38),
      kasserad_at: null
    });
    k.meddelanden.push({
      id: nyttId("e400"),
      typ: "utkast",
      subject: `Sv: ${amne(r)}`,
      body: forslag[0].text,
      tid: iso(34),
      kasserad_at: null,
      forslag,
      mejltyp: "pris",
      behover_manniska: true
    });
    k.handelser.push(
      handelse("svar", 38, {}, true, false),
      handelse("klassad", 37, { klass: "fraga" }),
      handelse("utkast", 34, {}, true, false),
      handelse("overlamnat", 33, { klass: "fraga", eskalerat: ["pris"] }, true, false)
    );
  }, "replied"),
  konv(2, "svarat", (r, k) => {
    k.svarsklass = "invandning";
    // Två personer i tråden (fel 4): mejlet gick till bolagets info-adress, och en kollega svarade.
    // Hon blir trådens svarsadress; kontakten står kvar på leadet (svar/iris.ts, svarade_senast).
    k.svarsadress = r.svarade_senast?.epost ?? null;
    k.svarsnamn = r.svarade_senast?.namn ?? null;
    // Saras första svar gjorde henne till svarsadress, och vårt svar gick till henne:
    // "Vårt mejl till" visar hennes adress (lib/leads/konversation.ts: mottagareVid).
    k.meddelanden.push(
      {
        id: nyttId("e300"),
        typ: "svar",
        subject: `Sv: ${amne(r)}`,
        body: `Hej,\n\nJag tar det här åt oss på Låtsas Logistik. Vad kostar det ungefär?\n\nHälsningar\nSara Prov`,
        tid: iso(60 * 30),
        kasserad_at: null,
        avsandare_epost: k.svarsadress,
        avsandare_namn: k.svarsnamn
      },
      {
        id: nyttId("e500"),
        typ: "skickat",
        subject: `Sv: ${amne(r)}`,
        body: `Hej Sara,\n\nTack för frågan. Priset beror på hur många ni är. Hur många användare gäller det?\n\nVänliga hälsningar\n\n${SVANS}`,
        tid: iso(60 * 26),
        kasserad_at: null
      }
    );
    k.meddelanden.push({
      id: nyttId("e300"),
      typ: "svar",
      subject: `Sv: ${amne(r)}`,
      body: `Hej,\n\nVi har redan en leverantör, men skicka gärna en prislista så jämför vi.\n\nHälsningar\nSara Prov\n\nOn 18 nov. 2026 Kim Exempel wrote:\n> Hej, jag såg att ni har vuxit.`,
      tid: iso(60 * 3),
      kasserad_at: null,
      avsandare_epost: k.svarsadress,
      avsandare_namn: k.svarsnamn
    });
    k.externa.push({
      nyckel: nyttId("f000"),
      kalla: "citat",
      riktning: "outbound",
      avsandare: "kim.mobil@exempelbolaget.test",
      text: "Hej igen! Ringde dig i morse men kom inte fram. Hör av dig när det passar.",
      amne: null,
      tid: iso(60 * 20),
      tid_ur_citat: true
    });
    k.meddelanden.push({
      id: nyttId("e400"),
      typ: "utkast",
      subject: `Sv: ${amne(r)}`,
      body: `Hej Sara,\n\nTack för svaret. Jag har bifogat prislistan, så kan ni jämföra i lugn och ro.\n\nSäg till om något är oklart, så ringer jag upp.`,
      tid: iso(60 * 2 + 50),
      kasserad_at: null
    });
    k.handelser.push(
      // Svarshanteringen loggar att svaret gjorde Sara till trådens svarsadress (svar.py, migration 175).
      handelse("svar", 60 * 30, { svarsadress: true, avsandare_epost: k.svarsadress, avsandare_namn: k.svarsnamn }, true, true),
      handelse("klassad", 60 * 30 - 1, { klass: "fraga" }),
      handelse("skickat", 60 * 26, { utfall: "sent" }, false, true, "manuell"),
      handelse("svar", 60 * 3, { last_i_brevladan: true, svarsadress: true, avsandare_epost: k.svarsadress, avsandare_namn: k.svarsnamn }, true, false),
      handelse("klassad", 60 * 3 - 1, { klass: "invandning" }),
      handelse("utkast", 60 * 2 + 50, { oppnat: true }, true, false)
    );
  }, "replied"),
  konv(23, "aterkom", (r, k) => {
    k.svarsklass = "aterkom";
    k.aterkom_datum = dag(-2);
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: "Hej, hör av er efter nyår, då har vi budgeten klar.\n\nHälsningar", tid: iso(60 * 24 * 40), kasserad_at: null });
    k.handelser.push(handelse("svar", 60 * 24 * 40, {}, true, true), handelse("klassad", 60 * 24 * 40 - 1, { klass: "aterkom" }), handelse("steg", 60 * 24 * 40 - 2, { fran: "svarat", till: "aterkom" }));
  }, "replied"),
  konv(13, "mote", (r, k) => {
    k.svarsklass = "positivt";
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: `Hej!\n\nGärna ett möte. Tisdag kl. 10 passar bra, skicka en inbjudan.\n\nHälsningar ${forman(r)}`, tid: iso(60 * 26), kasserad_at: null });
    k.meddelanden.push({ id: nyttId("e500"), typ: "skickat", subject: `Sv: ${amne(r)}`, body: `${hej(r)}\n\nToppen. Inbjudan till tisdag kl. 10 kommer från mig i dag.\n\nVänliga hälsningar\n\n${SVANS}`, tid: iso(60 * 24), kasserad_at: null });
    k.samtal.push({ id: nyttId("b000"), utfall: "mote", anteckning: "Bekräftade tiden på telefon.", aterkom_datum: null, tid: iso(60 * 22) });
    // Mötet som post (del E): prospektets tid lästes ut, och bekräftelsen med kalenderfilen gjorde det bekräftat.
    const m = r.mote;
    k.handelser.push(
      handelse("svar", 60 * 26, {}, true, true),
      handelse("klassad", 60 * 26 - 1, { klass: "positivt" }),
      handelse("mote_forslag", 60 * 26 - 2, { riktning: "prospektet", start: m?.start, slut: m?.slut, slag: "fonster" }),
      handelse("overlamnat", 60 * 26 - 3, {}, true, true),
      handelse("skickat", 60 * 24, { utfall: "sent" }, false, true, "manuell"),
      handelse("mote", 60 * 24 - 1, { start: m?.start, slut: m?.slut, satt: "fonster", lage: "bekraftad" }, true, true)
    );
  }, "meeting"),
  konv(8, "svarat", (r, k) => {
    k.svarsklass = "positivt";
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: "Hej, det låter bra. Ring mig gärna nästa vecka.", tid: iso(60 * 50), kasserad_at: null });
    // Tid förhandlas (del E): ett ja utan tid. Utan kopplad kalender föreslår Iris en dag och låter tiden vara öppen.
    const forslag = forslagen(r, {
      dag: "Kul att höra! Jag ringer gärna nästa vecka, hur ser det ut för dig på tisdag?",
      oppen: "Vad roligt! Jag ringer dig nästa vecka. Är det någon dag som passar extra bra?",
      demo: "Kul! Det är nog enklast att jag visar hur det ser ut. Har du en halvtimme nästa vecka, så kör vi det på skärm i stället för telefon?"
    });
    k.meddelanden.push({
      id: nyttId("e400"),
      typ: "utkast",
      subject: `Sv: ${amne(r)}`,
      body: forslag[0].text,
      tid: iso(60 * 49),
      kasserad_at: null,
      forslag,
      mejltyp: "intresserad",
      ko: "awaiting_review"
    });
    k.handelser.push(handelse("svar", 60 * 50, {}, true, true), handelse("klassad", 60 * 50 - 1, { klass: "positivt" }), handelse("utkast", 60 * 49, {}, true, false));
  }, "replied"),
  konv(14, "svarat", (r, k) => {
    // Förhandling: Iris skriver inget utkast, och svarsrutan säger varför.
    k.svarsklass = "fraga";
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: `Hej,\n\nVi kan tänka oss att byta, men då behöver vi 20 procents rabatt första året. Går det?\n\nMvh ${forman(r)}`, tid: iso(60 * 7), kasserad_at: null });
    k.handelser.push(
      handelse("svar", 60 * 7, {}, true, true),
      handelse("klassad", 60 * 7 - 1, { klass: "fraga" }),
      handelse("overlamnat", 60 * 7 - 2, { klass: "fraga", eskalerat: ["forhandling"] }, true, false)
    );
  }, "replied"),
  konv(11, "mote", (r, k) => {
    // Ett äldre lead i Möte bokat utan tid (beslut 5): mötesposten har läget Utan tid.
    k.svarsklass = "positivt";
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: "Ja, vi tar ett möte. Jag hör av mig om tid.", tid: iso(60 * 24 * 12), kasserad_at: null });
    k.handelser.push(handelse("svar", 60 * 24 * 12, {}, true, true), handelse("klassad", 60 * 24 * 12 - 1, { klass: "positivt" }), handelse("mote", 60 * 24 * 12 - 2, {}, true, true));
  }, "meeting"),
  konv(20, "ej_intresserad", (r, k) => {
    k.svarsklass = "negativt";
    k.aterkom_datum = dag(180);
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: "Tack, men vi är inte intresserade just nu.", tid: iso(60 * 24 * 5), kasserad_at: null });
    k.meddelanden.push({
      id: nyttId("e400"),
      typ: "kasserat",
      subject: `Sv: ${amne(r)}`,
      body: `${hej(r)}\n\nTack för beskedet. Får jag höra av mig längre fram, om läget ändras?`,
      tid: iso(60 * 24 * 5 - 10),
      kasserad_at: iso(60 * 24 * 4)
    });
    k.handelser.push(
      handelse("svar", 60 * 24 * 5, {}, true, true),
      handelse("klassad", 60 * 24 * 5 - 1, { klass: "negativt" }),
      handelse("utkast", 60 * 24 * 5 - 10, {}, true, true),
      handelse("utkast_kasserat", 60 * 24 * 4, { orsak: "steg:ej_intresserad" }, false, true, "manuell"),
      handelse("steg", 60 * 24 * 4, { fran: "svarat", till: "ej_intresserad" }, false, true, "manuell")
    );
  }, "lost"),
  konv(16, "kontakta_inte", (r, k) => {
    k.svarsklass = "avregistrering";
    k.meddelanden.push({ id: nyttId("e300"), typ: "svar", subject: `Sv: ${amne(r)}`, body: "Ta bort mig från era utskick, tack.", tid: iso(60 * 24 * 8), kasserad_at: null });
    k.handelser.push(handelse("svar", 60 * 24 * 8, {}, true, true), handelse("klassad", 60 * 24 * 8 - 1, { klass: "avregistrering" }));
  }, "suppressed")
];

/** Mejl i inkorgen som klassningen lagt på leads: två svar och ett nytt lead som skrivit själv. */
const INKORG = [
  {
    id: "00000000-0000-4000-e900-000000000001",
    subject: `Sv: ${amne(RADER[5])}`,
    from_name: RADER[5].contact_name ?? "Sam Exempel",
    from_email: RADER[5].contact_email ?? "kontakt@exempel.test",
    body_text: KONVERSATIONER[0].meddelanden[1].body,
    received_at: iso(38),
    status: "lead",
    klass: "lead",
    classification: null,
    attachment_count: 0,
    hanterad_at: null as string | null
  },
  {
    id: "00000000-0000-4000-e900-000000000002",
    subject: "Intresserade av er växellösning",
    from_name: "Robin Exempel",
    from_email: "robin@nyttexempel.test",
    body_text: "Hej,\n\nVi är tolv personer och funderar på att byta växel. Kan ni ringa mig på 070-174 06 42?\n\nRobin Exempel\nNytt Exempel AB",
    received_at: iso(60 * 5),
    status: "lead",
    klass: "lead",
    classification: null,
    attachment_count: 2,
    hanterad_at: null as string | null
  },
  {
    id: "00000000-0000-4000-e900-000000000003",
    subject: `Sv: ${amne(RADER[2])}`,
    // Kollegan som svarade (fel 4), inte kontaktens info-adress.
    from_name: RADER[2].svarade_senast?.namn ?? RADER[2].contact_name,
    from_email: RADER[2].svarade_senast?.epost ?? RADER[2].contact_email ?? "info@exempel.test",
    // Det senaste svaret (index 3: Saras första svar och vårt svar ligger före).
    body_text: KONVERSATIONER[1].meddelanden[3].body,
    received_at: iso(60 * 3),
    status: "lead",
    klass: "lead",
    classification: null,
    attachment_count: 1,
    hanterad_at: iso(60 * 2) as string | null
  }
];

// ---------------------------------------------------------------------------
// Läsning, i backendens form
// ---------------------------------------------------------------------------
const idag = () => new Date().toISOString().slice(0, 10);
const vantande = (k: Konv) => [...k.meddelanden].reverse().find((m) => m.typ === "utkast") ?? null;
const senasteSvar = (k: Konv) => [...k.meddelanden].reverse().find((m) => m.typ === "svar") ?? null;
const olasta = (k: Konv) => k.handelser.filter((h) => h.notis && !h.last).length;
const forfallet = (k: Konv) => Boolean(k.aterkom_datum && k.aterkom_datum <= idag() && (k.steg === "aterkom" || k.steg === "ej_intresserad"));

function attGora(k: Konv) {
  if (k.steg === "kontakta_inte") return olasta(k) > 0;
  if (k.steg === "ej_intresserad") return olasta(k) > 0 || forfallet(k);
  return olasta(k) > 0 || vantande(k) != null || forfallet(k);
}

/** En pågående omskrivning blir klar efter några sekunder: det väntande utkastet ersätts av ett nytt. */
function framat(k: Konv) {
  if (k.generering.startad == null || Date.now() - k.generering.startad < 6000) return;
  k.generering.startad = null;
  const fore = vantande(k);
  if (fore) {
    fore.typ = "kasserat";
    fore.kasserad_at = new Date().toISOString();
    k.handelser.push(handelse("utkast_ersatt", 0, {}));
  }
  const r = k.rad;
  const omskrivna = forslagen(r, {
    dag: "Tack för svaret! Ska vi ta en halvtimme nästa vecka? Torsdag funkar fint för mig, hur ser det ut för dig?",
    oppen: "Tack för svaret! Jag tar gärna en halvtimme och visar hur det skulle funka hos er. När passar det dig bäst?"
  });
  k.meddelanden.push({
    id: nyttId("e600"),
    typ: "utkast",
    subject: `Sv: ${amne(r)}`,
    body: omskrivna[0].text,
    tid: new Date().toISOString(),
    kasserad_at: null,
    forslag: omskrivna,
    mejltyp: fore?.mejltyp ?? "intresserad",
    behover_manniska: fore?.behover_manniska
  });
  k.handelser.push(handelse("utkast", 0, { omskrivet: true }, true, true));
}

function listrad(k: Konv) {
  framat(k);
  const r = k.rad;
  const svar = senasteSvar(k);
  const u = vantande(k);
  const tider = [svar?.tid, u?.tid, ...k.meddelanden.filter((m) => m.typ === "skickat").map((m) => m.tid), ...k.handelser.map((h) => h.tid)].filter(Boolean) as string[];
  return {
    thread_id: k.thread_id,
    prospect_id: r.id,
    company_name: r.company_name,
    contact_name: r.contact_name,
    contact_email: r.contact_email,
    steg: k.steg,
    svarsklass: k.svarsklass,
    aterkom_datum: k.aterkom_datum,
    aterkom_forfallet: forfallet(k),
    senaste_svar: svar ? { utdrag: utdrag(svar.body), tid: svar.tid } : null,
    utkast: u ? { message_id: u.id, subject: u.subject, tid: u.tid, flaggat: handlingar(u.body).length > 0 } : null,
    olasta: olasta(k),
    antal_meddelanden: k.meddelanden.length,
    mote: r.mote ?? null,
    att_gora: attGora(k),
    senast: tider.sort().pop() ?? null
  };
}

function lista() {
  const rader = KONVERSATIONER.map(listrad).sort((a, b) => String(b.senast).localeCompare(String(a.senast)));
  const antal: Record<string, number> = { alla: 0, att_gora: 0, utkast: 0, svarat: 0, mote: 0, aterkom: 0, ej_intresserad: 0, kontakta_inte: 0 };
  for (const r of rader) {
    antal.alla += 1;
    antal[r.steg] += 1;
    antal.att_gora += r.att_gora ? 1 : 0;
    antal.utkast += r.utkast ? 1 : 0;
  }
  return {
    konversationer: rader,
    antal,
    sammanfattning: {
      nya_svar: rader.filter((r) => r.olasta && r.senaste_svar).length,
      utkast_vantar: antal.utkast,
      moten: antal.mote,
      // De äldre i Möte bokat utan bekräftad tid (del E): delsiffran till Möten bokade.
      moten_utan_tid: rader.filter((r) => r.steg === "mote" && !["bekraftad", "inbjuden", "accepterad", "genomford"].includes(r.mote?.lage ?? "")).length,
      aterkom_idag: rader.filter((r) => r.aterkom_forfallet).length
    }
  };
}

function trad(k: Konv) {
  framat(k);
  const r = k.rad;
  const u = vantande(k);
  const egna = k.meddelanden.filter((m) => m.typ === "skickat").map((m) => m.body);
  const motestext = [...k.externa.filter((e) => e.riktning === "outbound").map((e) => e.text), ...egna.slice(-2)].join("\n");
  return {
    trad: {
      id: k.thread_id,
      prospect_id: r.id,
      company_name: r.company_name,
      contact_name: r.contact_name,
      contact_role: r.contact_role,
      contact_email: r.contact_email,
      contact_phone: r.contact_phone,
      website: r.website,
      status: r.status,
      steg: k.steg,
      svarsklass: k.svarsklass,
      aterkom_datum: k.aterkom_datum,
      svarsadress: k.svarsadress ?? null,
      svarsnamn: k.svarsnamn ?? null
    },
    meddelanden: k.meddelanden.map((m) => ({
      id: m.id,
      typ: m.typ,
      subject: m.subject,
      body: m.body,
      tid: m.tid,
      kasserad_at: m.kasserad_at,
      avsandare_epost: m.typ === "svar" ? (m.avsandare_epost ?? null) : null,
      avsandare_namn: m.typ === "svar" ? (m.avsandare_namn ?? null) : null
    })),
    externa: [...k.externa].sort((a, b) => a.tid.localeCompare(b.tid)),
    samtal: k.samtal,
    handelser: k.handelser.map((h) => ({ id: h.id, typ: h.typ, kalla: h.kalla, detalj: h.detalj, tid: h.tid, olast: h.notis && !h.last })).sort((a, b) => a.tid.localeCompare(b.tid)),
    utkast: u ? { message_id: u.id, subject: u.subject ?? "", brodtext: u.body, svans: SVANS, tid: u.tid, handlingar: handlingar(u.body), ko_status: u.ko ?? "awaiting_review", forslag: (u.forslag ?? []).map((f) => ({ ...f, valt: f.text === u.body })), mejltyp: u.mejltyp ?? null, behover_manniska: u.behover_manniska ?? false, skal: null, anmarkningar: [] } : null,
    aterkom_forfallet: forfallet(k),
    generering: { pagar: k.generering.startad != null, fel: k.generering.fel, startad_at: k.generering.startad_at },
    // Bannern tas bort när systemet självt avgör: finns en mötespost är frågan besvarad (del E).
    forslag_mote: !r.mote && k.steg !== "mote" && /inbjudan|teams|invite|calendar|kalender/i.test(motestext),
    mote: r.mote ?? null,
    signatur: SIGNATUR
  };
}

// ---------------------------------------------------------------------------
// Notiserna, som svar/skalet.ts visar i klockan och räknaren
// ---------------------------------------------------------------------------
const NOTISTYPER = new Set(["svar", "utkast", "mote", "mote_andrat", "overlamnat"]);

export function notiser(grans: number) {
  return KONVERSATIONER.flatMap((k) =>
    k.handelser
      .filter((h) => h.notis && NOTISTYPER.has(h.typ))
      .map((h) => ({
        id: h.id,
        typ: h.typ,
        tid: h.tid,
        last: h.last,
        thread_id: k.thread_id,
        prospect_id: k.rad.id,
        company_name: k.rad.company_name,
        klass: h.typ === "svar" ? k.svarsklass : null,
        oppnat: Boolean(h.detalj.oppnat)
      }))
  )
    .sort((a, b) => b.tid.localeCompare(a.tid))
    .slice(0, grans);
}

export const olastaNotiser = () => KONVERSATIONER.reduce((s, k) => s + olasta(k), 0);

/** Markerar notiserna lästa: de angivna, eller alla. Svarar med antalet. */
export function markeraNotiserLasta(ids: string[] | null): number {
  let n = 0;
  for (const k of KONVERSATIONER) {
    for (const h of k.handelser) {
      if (h.notis && !h.last && (!ids || ids.includes(h.id))) {
        h.last = true;
        n++;
      }
    }
  }
  return n;
}

// ---------------------------------------------------------------------------
// Svaren
// ---------------------------------------------------------------------------
function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}
const fel = (status: number, detail: string) => json({ detail }, status);

function kropp<T>(init?: RequestInit): T {
  try {
    return JSON.parse(String(init?.body ?? "{}")) as T;
  } catch {
    return {} as T;
  }
}

/**
 * En tid utan zon är svensk tid, som i backenden (`tid.replace(tzinfo=STOCKHOLM)`): räknas om till
 * UTC med Stockholms förskjutning just den dagen. En tid med zon lämnas som den är.
 */
function svenskTid(v: string): string {
  if (/(?:Z|[+-]\d{2}:?\d{2})$/.test(v)) return new Date(v).toISOString();
  const somUtc = new Date(`${v.length === 16 ? `${v}:00` : v}Z`);
  const delar = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Stockholm", hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(somUtc);
  const d = Object.fromEntries(delar.map((x) => [x.type, x.value]));
  const iStockholm = Date.UTC(Number(d.year), Number(d.month) - 1, Number(d.day), Number(d.hour), Number(d.minute), Number(d.second));
  return new Date(somUtc.getTime() - (iStockholm - somUtc.getTime())).toISOString();
}

const AVSLUTANDE = new Set<Steg>(["mote", "ej_intresserad", "kontakta_inte"]);
const STATUS_FOR_STEG: Record<Steg, string> = { svarat: "replied", aterkom: "replied", mote: "meeting", ej_intresserad: "lost", kontakta_inte: "suppressed" };

/** Svarar på konversationernas och leadsinkorgens vägar, och `null` för allt annat. */
export function svaraKonversationer(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  if (!url.pathname.startsWith("/api/snajp-support/")) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const vanta = (svar: () => Response) => new Promise<Response>((r) => setTimeout(() => r(svar()), 220));

  if (v === "/inbox" && metod === "GET" && url.searchParams.get("klass") === "lead") {
    // Som storage.list_emails: q söker i ämne, brödtext och avsändarens adress.
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
    const emails = INKORG.filter((e) => !q || [e.subject, e.body_text, e.from_email].some((f) => f?.toLowerCase().includes(q)));
    return vanta(() => json({ emails, category_counts: {}, status_counts: { lead: emails.length }, visar_test_i_arenden: false }));
  }
  const hanterad = v.match(/^\/inbox\/([^/]+)\/hanterad$/);
  if (hanterad && metod === "POST") {
    return vanta(() => {
      const e = INKORG.find((x) => x.id === decodeURIComponent(hanterad[1]));
      if (!e) return fel(404, "Mejlet finns inte.");
      const b = kropp<{ hanterad?: boolean }>(init);
      e.hanterad_at = b.hanterad === false ? null : new Date().toISOString();
      return json({ email_id: e.id, hanterad_at: e.hanterad_at });
    });
  }
  if (v === "/leads/konversationer" && metod === "GET") return vanta(() => json(lista()));

  const m = v.match(/^\/leads\/konversationer\/([^/]+)(\/.*)?$/);
  if (!m) return null;
  const k = KONVERSATIONER.find((x) => x.thread_id === decodeURIComponent(m[1]));
  const rest = m[2] ?? "";
  if (!k) return vanta(() => fel(404, "Konversationen finns inte."));

  if (rest === "" && metod === "GET") return vanta(() => json(trad(k)));
  if (rest === "/last" && metod === "POST") {
    return vanta(() => {
      let lasta = 0;
      for (const h of k.handelser) {
        if (h.notis && !h.last) {
          h.last = true;
          lasta++;
        }
      }
      return json({ lasta, olasta: olastaNotiser() });
    });
  }
  if (rest === "/utkast" && metod === "PUT") {
    return vanta(() => {
      const b = kropp<{ subject?: string; brodtext?: string }>(init);
      const u = vantande(k);
      if (!u) return fel(409, "Konversationen har inget utkast att spara.");
      if (!b.subject?.trim()) return json({ detail: [{ msg: "Ämnet får inte vara tomt." }] }, 422);
      u.subject = b.subject.trim();
      u.body = String(b.brodtext ?? "").trim();
      k.handelser.push(handelse("utkast_redigerat", 0, { message_id: u.id }, false, true, "manuell"));
      return json({ message_id: u.id, handlingar: handlingar(u.body) });
    });
  }
  if (rest === "/utkast/valj" && metod === "POST") {
    return vanta(() => {
      const u = vantande(k);
      const f = u?.forslag?.find((x) => x.vinkel === kropp<{ vinkel?: string }>(init).vinkel);
      if (!u) return fel(409, "Konversationen har inget utkast att ändra.");
      if (!f) return fel(404, "Förslaget finns inte längre.");
      u.body = f.text;
      k.handelser.push(handelse("utkast_redigerat", 0, { message_id: u.id, vinkel: f.vinkel }, false, true, "manuell"));
      return json({ message_id: u.id, handlingar: handlingar(u.body) });
    });
  }
  if (rest === "/utkast/tid" && metod === "POST") {
    return vanta(() => {
      const u = vantande(k);
      const start = new Date(svenskTid(String(kropp<{ start?: string }>(init).start ?? "")));
      if (!u) return fel(409, "Konversationen har inget utkast att ändra.");
      if (start.getTime() <= Date.now()) return fel(422, "Tiden har redan passerat. Välj en senare tid.");
      const datum = start.toLocaleDateString("sv-SE", { weekday: "long", day: "numeric", month: "long", timeZone: "Europe/Stockholm" });
      const klocka = (d: Date) => d.toLocaleTimeString("sv-SE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Stockholm" }).replace(":", ".");
      const fraga = `Passar ${datum} kl. ${klocka(start)}?`;
      // Frågan texten slutar med ersätts (svarston.med_fraga).
      const meningar = u.body.split(/(?<=[.!?])(?<!kl\.)\s+(?=\S)/);
      u.body = meningar[meningar.length - 1].endsWith("?") ? u.body.slice(0, u.body.length - meningar[meningar.length - 1].length) + fraga : `${u.body}\n\n${fraga}`;
      k.handelser.push(handelse("utkast_redigerat", 0, { message_id: u.id, tid: start.toISOString() }, false, true, "manuell"));
      return json({ message_id: u.id, brodtext: u.body });
    });
  }
  if (rest === "/utkast/skicka" && metod === "POST") {
    return vanta(() => {
      const u = vantande(k);
      if (!u) return fel(409, "Konversationen har inget utkast att skicka.");
      if (handlingar(u.body).length && !kropp<{ bekraftat_handlingar?: boolean }>(init).bekraftat_handlingar) {
        return fel(409, "Utkastet påstår att något redan är gjort. Kontrollera det och bekräfta innan du skickar.");
      }
      // Ett krav som stoppar varje utskick: utkastet står kvar, och svaret bär kravet.
      const krav = stoppatSvar(null);
      if (krav) return krav;
      if (k === KONVERSATIONER[1]) {
        // Exemplet för sändfönstret: godkänt, köat, skickas vardagar från 08:00 (backendens requeued).
        u.ko = "queued";
        k.handelser.push(handelse("skickat", 0, { message_id: u.id, utfall: "requeued" }, false, true, "manuell"));
        return json({ utfall: "requeued", besked: "Godkänt. Mejlet skickas i tur och ordning från kön, vardagar från 08:00.", skal: null });
      }
      u.typ = "skickat";
      u.body = `${u.body}\n\nHälsningar,\n\n${SVANS}`;
      u.tid = new Date().toISOString();
      if (k.steg === "aterkom" || k.steg === "ej_intresserad") k.aterkom_datum = null;
      k.handelser.push(handelse("skickat", 0, { message_id: u.id, utfall: "sent" }, false, true, "manuell"));
      return json({ utfall: "sent", besked: "Skickat.", skal: null });
    });
  }
  if (rest === "/utkast/kassera" && metod === "POST") {
    return vanta(() => {
      const u = vantande(k);
      if (!u) return fel(409, "Konversationen har inget utkast att kassera.");
      u.typ = "kasserat";
      u.kasserad_at = new Date().toISOString();
      k.handelser.push(handelse("utkast_kasserat", 0, { message_id: u.id, orsak: "manuellt" }, false, true, "manuell"));
      return json({ kasserat: u.id });
    });
  }
  const aterstall = rest.match(/^\/utkast\/([^/]+)\/aterstall$/);
  if (aterstall && metod === "POST") {
    return vanta(() => {
      const mal = k.meddelanden.find((x) => x.id === decodeURIComponent(aterstall[1]) && x.typ === "kasserat");
      if (!mal) return fel(409, "Det här utkastet går inte att återställa.");
      const u = vantande(k);
      if (u) {
        u.typ = "kasserat";
        u.kasserad_at = new Date().toISOString();
        k.handelser.push(handelse("utkast_kasserat", 0, { message_id: u.id, orsak: "aterstallning" }, false, true, "manuell"));
      }
      mal.typ = "utkast";
      mal.kasserad_at = null;
      // Ett återställt utkast står sist, som backendens nya köpost.
      k.meddelanden.splice(k.meddelanden.indexOf(mal), 1);
      k.meddelanden.push(mal);
      k.handelser.push(handelse("utkast_aterstallt", 0, { message_id: mal.id }, false, true, "manuell"));
      return json({ aterstallt: mal.id });
    });
  }
  if (rest === "/utkast/generera" && metod === "POST") {
    return vanta(() => {
      if (k.generering.startad != null) return json({ pagar: true }, 202);
      k.generering = { startad: Date.now(), fel: null, startad_at: new Date().toISOString() };
      k.handelser.push(handelse("generering_startad", 0, {}, false, true, "manuell"));
      return json({ job_id: nyttId("j000"), pagar: true }, 202);
    });
  }
  if (rest === "/steg" && metod === "POST") {
    return vanta(() => {
      const b = kropp<{ steg?: Steg; aterkom_datum?: string | null }>(init);
      const nytt = b.steg;
      if (!nytt || !(nytt in STATUS_FOR_STEG)) return json({ detail: [{ msg: "Okänt steg." }] }, 422);
      if (nytt === "aterkom" && !b.aterkom_datum) return fel(422, "Återkom kräver ett datum.");
      const fore = k.steg;
      let kasserat: string | null = null;
      const u = vantande(k);
      if (AVSLUTANDE.has(nytt) && u) {
        u.typ = "kasserat";
        u.kasserad_at = new Date().toISOString();
        kasserat = u.id;
        k.handelser.push(handelse("utkast_kasserat", 0, { message_id: u.id, orsak: `steg:${nytt}` }, false, true, "manuell"));
      }
      k.steg = nytt;
      k.rad.status = STATUS_FOR_STEG[nytt];
      k.aterkom_datum = nytt === "aterkom" ? (b.aterkom_datum ?? null) : nytt === "ej_intresserad" ? (b.aterkom_datum ?? dag(182)) : null;
      k.handelser.push(handelse("steg", 0, { fran: fore, till: nytt, aterkom_datum: k.aterkom_datum }, false, true, "manuell"));
      if (nytt === "mote" && fore !== "mote") k.handelser.push(handelse("mote", 0, {}, true, true, "manuell"));
      return json({ steg: nytt, kasserat });
    });
  }
  if (rest === "/extern" && metod === "POST") {
    return vanta(() => {
      const b = kropp<{ riktning?: "outbound" | "inbound"; text?: string; tid?: string | null }>(init);
      if (!b.text?.trim()) return json({ detail: [{ msg: "Texten får inte vara tom." }] }, 422);
      const tid = b.tid ? svenskTid(b.tid) : null;
      const h = handelse("extern", 0, { riktning: b.riktning ?? "outbound", text: b.text.trim(), tid }, false, true, "manuell");
      k.handelser.push(h);
      k.externa.push({ nyckel: h.id, kalla: "manuell", riktning: b.riktning ?? "outbound", avsandare: null, text: b.text.trim(), amne: null, tid: tid ?? h.tid, tid_ur_citat: false });
      return json({ ok: true }, 201);
    });
  }
  return null;
}
