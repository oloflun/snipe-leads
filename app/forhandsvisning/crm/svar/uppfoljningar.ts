/**
 * Förhandsvisningens svar för Iris uppföljningar (steg 4.7), i leads-API:ts form:
 *
 * - `GET  /leads/uppfoljningar` → `{ vantar, skrivs, forfallna, kommande, fel, skickade, antal, automatiskt }`
 *   (leads_uppfoljningar.py: `fordela`, `skickade_uppfoljningar`)
 * - `POST /leads/uppfoljningar/skapa` `{ prospect_ids }` → 202 `{ count, jobs, hoppade }`
 * - `GET  /leads/queue` lämnas till svar/utkast.ts; här läggs bara uppföljningens text på
 *   de leads vars uppföljning Iris skrivit klart, innan kön svarar.
 *
 * Samma påhittade bolag som Iris leads (svar/iris.ts): en uppföljning som väntar ligger i
 * granskningskön som i backenden, så att Godkänn, Avvisa och Spara i redigeraren går genom
 * svar/iris.ts och syns i Utkast också. Bolagen får sina uppföljningar först när vyn
 * Uppföljningar hämtar, så att de andra vyernas förhandsvisning är som förut.
 *
 * Exempel, märkta som sådana här och bara här. Skrivningar ändrar datan tills sidan laddas om.
 */
import { RADER, framat, nyttId, type Rad } from "./iris";
import { exempelutkast } from "./iris-utkast";

const DAG = 864e5;
/** Uppföljningar per tråd, det första mejlet oräknat (MAX_OUTBOUND - 1 i backenden). */
const AV = 4;
/** Väntan före nästa uppföljning efter n skickade (FOLLOW_UP_DELAYS); efter det första: kundens antal dagar. */
const VANTAN: Record<number, number> = { 2: 6, 3: 8, 4: 10 };
const KUNDENS_DAGAR = 4;
const AVSLUTADE = new Set(["replied", "meeting", "won", "lost", "suppressed"]);

/** Trådens läge per lead: skickade mejl, det senaste, och om automatiken är av för leadets typ. */
type Trad = { id: string; skickade: number; senast: string; avstangd?: boolean; fel?: string };
const TRADAR = new Map<string, Trad>();
/** Uppföljningar som gått ut, med numret i tråden. */
const SKICKADE: { id: string; rad: Rad; nummer: number; nar: string; svarat: boolean }[] = [];
/** Leads vars uppföljning Iris skriver (Skapa uppföljning): texten byts när jobbet är klart. */
const SKRIVNA = new Set<string>();

const sedan = (dagar: number) => new Date(Date.now() - dagar * DAG).toISOString();
const kort = (r: Rad) => r.company_name.replace(/ AB$/, "");

function uppfoljningstext(r: Rad, nummer: number) {
  const forman = r.contact_name?.split(" ")[0];
  const hej = `Hej${forman ? ` ${forman}` : ""},`;
  if (nummer >= AV) {
    return {
      amne: `Sv: ${r.amne ?? exempelutkast(r.company_name).amne}`,
      brodtext: `${hej}\n\nDet här blir mitt sista mejl. Om telefonin blir aktuell längre fram hör du bara av dig, så skickar jag ett förslag som passar ${kort(r)}.\n\nVänliga hälsningar`
    };
  }
  const vinkel = [
    `Jag skrev för en tid sedan om telefonin hos ${kort(r)}. Ett bolag i er storlek i ${r.ort} samlade växel och mobiler hos oss och sparade en dag i månaden på administration.`,
    `Många vi pratar med undrar om bytet blir krångligt. Vi flyttar numren åt er, och ni behåller dem hela vägen.`,
    `Det tar ungefär två veckor från ja till att allt är igång hos ${kort(r)}, och vi sköter flytten.`
  ][Math.min(nummer, 3) - 1];
  return {
    amne: `Sv: ${r.amne ?? exempelutkast(r.company_name).amne}`,
    brodtext: `${hej}\n\n${vinkel}\n\nVill du att jag skickar ett förslag?\n\nVänliga hälsningar`
  };
}

let forberedd = false;

/** Ger några kontaktade bolag trådar med uppföljningar, första gången vyn hämtar. */
function forbered() {
  if (forberedd) return;
  forberedd = true;
  const trad = (i: number, skickade: number, dagar: number, extra: Partial<Trad> = {}) => {
    const r = RADER[i];
    const senast = sedan(dagar);
    TRADAR.set(r.id, { id: nyttId("c100"), skickade, senast, ...extra });
    Object.assign(r, { status: "contacted", skickat_at: senast, utkast_status: "skickat", queue_item_id: null, skickas_tidigast: null });
    return r;
  };
  // Väntar på ditt ja: en uppföljning i granskningskön.
  for (const [i, skickade, dagar] of [
    [2, 1, 6],
    [8, 2, 9],
    [17, 1, 5]
  ] as const) {
    const r = trad(i, skickade, dagar);
    Object.assign(r, { ...uppfoljningstext(r, skickade), utkast_status: "vantar", queue_item_id: nyttId("9100"), senaste_handelse_at: sedan(0.2 + i / 100) });
  }
  // Godkänd och köad: står kvar i backendens fack `vantar` (osänd) med köpostens läge, tills den gått ut.
  {
    const r = trad(11, 1, 6);
    Object.assign(r, { ...uppfoljningstext(r, 1), utkast_status: "godkant", queue_item_id: nyttId("9100"), skickas_tidigast: new Date(Date.now() + 15 * 36e5).toISOString() });
  }
  // Nästa uppföljning: dags nu, kommande, avstängd för leadets typ, och en som inte gick att skriva.
  trad(16, 2, 7, { fel: "Affärskontexten saknas, uppföljningen kunde inte grundas." });
  trad(24, 1, 5);
  trad(26, 3, 3);
  trad(28, 1, 2);
  trad(23, 1, 6, { avstangd: true });
  // Skickade de senaste 30 dagarna.
  for (const [i, nummer, dagar, svarat] of [
    [16, 1, 7, false],
    [26, 2, 3, false],
    [26, 1, 11, false],
    [13, 1, 9, true],
    [20, 2, 14, false]
  ] as const) {
    SKICKADE.push({ id: nyttId("e200"), rad: RADER[i], nummer, nar: sedan(dagar), svarat });
  }
}

/** Jobben som blivit klara (framat) får uppföljningens text i stället för ett första mejl. */
function tillampa() {
  framat();
  for (const id of SKRIVNA) {
    const r = RADER.find((x) => x.id === id);
    const t = TRADAR.get(id);
    if (!r || !t || r.jobb) continue;
    SKRIVNA.delete(id);
    if (r.utkast_status === "vantar") Object.assign(r, uppfoljningstext(r, t.skickade));
  }
}

function bas(r: Rad, t: Trad) {
  return {
    prospect_id: r.id,
    thread_id: t.id,
    company_name: r.company_name,
    contact_email: r.contact_email,
    skickade: t.skickade,
    senast_skickat: t.senast,
    av: AV
  };
}

/** Facken som `fordela` lägger dem. */
function lista() {
  const nu = Date.now();
  const fack = { vantar: [] as unknown[], skrivs: [] as unknown[], forfallna: [] as { nasta: string }[], kommande: [] as { nasta: string; avstangd: boolean }[], fel: [] as unknown[] };
  for (const [id, t] of TRADAR) {
    const r = RADER.find((x) => x.id === id);
    if (!r || r.arkiverad_at) continue;
    const rad = bas(r, t);
    if (r.jobb === "utkast") {
      fack.skrivs.push({ ...rad, nummer: Math.min(t.skickade, AV) });
      continue;
    }
    const avslutad = AVSLUTADE.has(r.status);
    // Varje osänd uppföljning, med köpostens läge (utkast_lagen: ko_status), som `fordela`.
    const koStatus = r.utkast_status === "vantar" ? "awaiting_review" : r.utkast_status === "godkant" ? "queued" : r.utkast_status === "stoppat" ? "blocked" : null;
    if (koStatus && r.queue_item_id && !avslutad) {
      fack.vantar.push({ ...rad, nummer: Math.min(t.skickade, AV), queue_item_id: r.queue_item_id, ko_status: koStatus, subject: r.amne, body: r.brodtext ?? "", message_id: null });
      continue;
    }
    if (avslutad || t.skickade > AV) continue;
    if (t.fel) fack.fel.push({ ...rad, nummer: t.skickade, fel: t.fel });
    const dagar = t.avstangd ? 0 : KUNDENS_DAGAR;
    const vanta = (t.skickade === 1 ? dagar : VANTAN[t.skickade]) * DAG;
    const nasta = new Date(new Date(t.senast).getTime() + vanta).toISOString();
    const post = { ...rad, nummer: t.skickade, nasta, avstangd: dagar === 0 };
    if (dagar && new Date(nasta).getTime() <= nu) fack.forfallna.push(post);
    else fack.kommande.push(post);
  }
  fack.forfallna.sort((a, b) => a.nasta.localeCompare(b.nasta));
  fack.kommande.sort((a, b) => Number(a.avstangd) - Number(b.avstangd) || a.nasta.localeCompare(b.nasta));
  const skickade = SKICKADE.filter((s) => new Date(s.nar).getTime() >= nu - 30 * DAG)
    .sort((a, b) => b.nar.localeCompare(a.nar))
    .map((s) => ({
      message_id: s.id,
      thread_id: TRADAR.get(s.rad.id)?.id ?? s.id,
      prospect_id: s.rad.id,
      company_name: s.rad.company_name,
      contact_email: s.rad.contact_email,
      subject: uppfoljningstext(s.rad, s.nummer).amne,
      body: uppfoljningstext(s.rad, s.nummer).brodtext,
      skickat_at: s.nar,
      nummer: s.nummer,
      av: AV,
      svarat: s.svarat
    }));
  const alla = { ...fack, skickade };
  return { ...alla, antal: Object.fromEntries(Object.entries(alla).map(([k, v]) => [k, v.length])), automatiskt: true };
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Svarar på uppföljningarnas vägar, och `null` för allt annat. */
export function svaraUppfoljningar(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  if (v === "/queue" && metod === "GET") {
    // Kön svarar svar/utkast.ts; här får klara uppföljningar sin text först.
    if (window.location.pathname.includes("/leads/uppfoljningar")) forbered();
    tillampa();
    return null;
  }
  if (v === "/uppfoljningar" && metod === "GET") {
    forbered();
    return vanta(() => {
      tillampa();
      return json(lista());
    });
  }
  if (v === "/uppfoljningar/skapa" && metod === "POST") {
    forbered();
    const kropp = (() => {
      try {
        return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      } catch {
        return {};
      }
    })();
    return vanta(() => {
      const ids = Array.isArray(kropp.prospect_ids) ? (kropp.prospect_ids as string[]) : [];
      if (!ids.length || ids.length > 200) return json({ detail: "Välj mellan 1 och 200 leads." }, 422);
      const hoppade: Record<string, string[]> = {};
      const jobs: { job_id: string; prospect_id: string }[] = [];
      for (const id of new Set(ids)) {
        const r = RADER.find((x) => x.id === id);
        const t = TRADAR.get(id);
        const skal = !r || !t ? "inget_skickat" : AVSLUTADE.has(r.status) ? "avslutad" : t.skickade > AV ? "sekvensen_klar" : r.jobb === "utkast" ? "skrivs_redan" : r.utkast_status === "vantar" && r.queue_item_id ? "har_utkast" : null;
        if (skal || !r || !t) {
          (hoppade[skal ?? "inget_skickat"] ??= []).push(id);
          continue;
        }
        // Uppföljningen skrivs som ett jobb (backenden: `_lagg_prospektjobb`), klart efter några sekunder.
        Object.assign(r, { jobb: "utkast", klart_vid: Date.now() + 9000 + jobs.length * 2500, queue_item_id: null });
        t.fel = undefined;
        SKRIVNA.add(id);
        jobs.push({ job_id: nyttId("c000"), prospect_id: id });
      }
      return json({ count: jobs.length, jobs, hoppade }, 202);
    });
  }
  return null;
}
