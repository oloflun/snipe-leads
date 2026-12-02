/**
 * Förhandsvisningens svar för testchatten (steg 5.8), i de inloggade rutternas och
 * backendens form (app/api/snajp-support/testchatt/*, snajp-support/app/api/chat.py,
 * leads.py och kb.py):
 *
 * - `POST /testchatt` → 202 `{ job_id, status: "processing" }`. Proxyns läsroll: 403
 *   `{ error, kod: "lasroll" }`. Proxyns offline: 503 `{ offline: true, error }`. Taket: 429
 *   `{ detail }`. Avtalsgrinden: 403 `{ detail }`. Arbetsytan inte aktiverad: 409 `{ error, kod:
 *   "ej_aktiverad" }`. (Den inloggade rutten prövar inte identiteten; det gör bara den anonyma.)
 * - `GET /testchatt/jobb/{id}` → `{ status, result, error }` med `fas` (laser, soker, skriver,
 *   kontrollerar) medan jobbet går och `error_kod` när felet är känt; 404 `{ detail }`; en utgången
 *   session 401 `{ error, kod: "ej_inloggad" }` som proxyn svarar.
 *   Resultatet bär som backendens `meta` (fack, sentiment, eskalering, källor), så att det syns
 *   att vyn inte visar det.
 * - `POST /testchatt/samtal` `{ customer_email }` → `{ overlamnad, meddelanden: [{ id, author,
 *   content, created_at }] }`; 422 när adressen inte är en chattsession. Samtalet ligger i
 *   sessionStorage, så att det finns kvar efter en omladdning som hos backenden.
 * - `GET /agent/forslag?status=ny` → `{ suggestions }`; `POST /agent/forslag/{id}/godkann` →
 *   `{ suggestion, created_article }`, `/avfard` → `{ suggestion }`, `/arende` → 201 `{ ticket,
 *   suggestion }`; 404 "Förslaget finns inte.".
 * - `POST /agent/feedback` `{ run_id, verdict, corrected_output? }` → 201 `{ feedback, eval_case }`.
 * - `POST /kb/extrahera` `{ filename, data_url }` → `{ text, sidor, varning }`; 422 `{ detail }`.
 *   `POST /kb` svarar svar/foretaget.ts.
 *
 * En fråga om en människa ("prata med en människa") lämnar över samtalet; medarbetarens svar
 * kommer några sekunder senare genom `/testchatt/samtal`. Efter det tiger agenten (tomt svar).
 * En fråga om pris eller något kunskapsbasen saknar ger ett förslag från agenten.
 *
 * Lägen i adressen, för bilderna: `?testchatt=offline` (motorn nås inte), `kallstart` (första
 * försöket offline, det andra går igenom), `kvot` (timtaket, 429), `avtal` (avtalsgrinden, 403),
 * `jobbfel` (jobbet faller med backendens mening), `kreditslut` (känd felkod), `borta` (jobbet
 * finns inte), `utloggad` (sessionen går ut medan jobbet hämtas), `ej_aktiverad` (arbetsytan är
 * inte kopplad), `feedbackfel` (återkopplingen faller som proxyn svarar på en ohanterad 500),
 * `extraherafel` (PDF:en går inte att läsa) och `snabb` (agenten svarar direkt). `?roll=lasare` ger proxyns 403 på varje skrivning.
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test, telefonserien 070-174 06 xx), märkt som
 * exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

type Rad = { id: string; author: "customer" | "agent" | "human"; content: string; created_at: string };
type Samtal = { rader: Rad[]; overlamnad: boolean; medarbetareVid: number | null; medarbetareSvarat: boolean };
type Jobb = { skapad: number; svar: string; overlamnad: boolean; runId: string; fel: { error: string; kod?: string } | null; bokford: boolean };
type Forslag = { id: string; kind: string; title: string; content: { title: string; content: string }; status: string; created_at: string };

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
/** Testlägena i adressen. Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const LASROLL = { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" };
const OFFLINE = {
  offline: true,
  error: "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen."
};

// ---- Samtalet, som backenden sparar det (ss_messages) ---------------------------------------

const SAMTALSNYCKEL = "forhandsvisning.crm.testchatt";

function lasSamtal(): Samtal {
  try {
    const s = JSON.parse(window.sessionStorage.getItem(SAMTALSNYCKEL) ?? "null") as Samtal | null;
    if (s && Array.isArray(s.rader)) return s;
  } catch {
    // Ingen lagring: samtalet gäller tills sidan laddas om.
  }
  return { rader: [], overlamnad: false, medarbetareVid: null, medarbetareSvarat: false };
}
let samtal: Samtal | null = null;
function hamtaSamtal(): Samtal {
  samtal ??= lasSamtal();
  return samtal;
}
function sparaSamtal() {
  try {
    window.sessionStorage.setItem(SAMTALSNYCKEL, JSON.stringify(hamtaSamtal()));
  } catch {
    // Se ovan.
  }
}
function laggTill(author: Rad["author"], content: string) {
  const s = hamtaSamtal();
  s.rader.push({ id: `m${s.rader.length + 1}`, author, content, created_at: new Date().toISOString() });
  sparaSamtal();
}

// ---- Agentens påhittade svar ----------------------------------------------------------------

const ENGELSKA = /\b(the|what|how|can|you|does|do|is|get)\b/i;

function svarFor(fraga: string, harBild: boolean): { svar: string; overlamnad: boolean; forslag: { title: string; content: string } | null } {
  const en = ENGELSKA.test(fraga);
  if (/människa|medarbetare|prata med någon|person|human|someone/i.test(fraga)) {
    return {
      svar: en
        ? "I am bringing in a colleague who takes over from here, in the same chat. The whole conversation comes along, so you do not have to start over."
        : "Jag kopplar in en kollega som tar över härifrån, i samma chatt. Hela samtalet följer med, så du behöver inte börja om.",
      overlamnad: true,
      forslag: null
    };
  }
  if (harBild) {
    return {
      svar: en
        ? "Thank you for the picture. I can see the item and have noted the damage. Tell me your order number and I will tell you how the return works."
        : "Tack för bilden. Jag ser varan och har noterat skadan. Berätta ditt ordernummer, så berättar jag hur returen går till.",
      overlamnad: false,
      forslag: null
    };
  }
  if (/hjälpa|help/i.test(fraga)) {
    return {
      svar: en
        ? "At Exempelbolaget AB we help small and medium-sized companies with bookkeeping, payroll and year-end accounts. Tell me what you need help with and I will describe how we usually set it up."
        : "Vi på Exempelbolaget AB hjälper små och medelstora företag med bokföring, lönehantering och bokslut. Berätta gärna vad du behöver hjälp med, så berättar jag hur vi brukar lägga upp det.",
      overlamnad: false,
      forslag: null
    };
  }
  if (/kost|pris|price|cost/i.test(fraga)) {
    return {
      svar: en
        ? "Ongoing bookkeeping starts at SEK 1,490 a month for a limited company with up to 50 entries. Year-end accounts are quoted separately, and I cannot find a price for them in the knowledge base."
        : "Löpande bokföring börjar på 1 490 kr i månaden för ett aktiebolag med upp till 50 verifikationer. Bokslut och årsredovisning offereras separat, och något pris för dem hittar jag inte i kunskapsbasen.",
      overlamnad: false,
      forslag: {
        title: en ? "Price for year-end accounts" : "Pris för bokslut och årsredovisning",
        content: en
          ? "Customers ask what year-end accounts cost. The knowledge base only has the monthly price for bookkeeping. Add a price range or describe how the quote is made."
          : "Kunder frågar vad bokslut och årsredovisning kostar. Kunskapsbasen har bara månadspriset för bokföring. Lägg till ett prisspann eller beskriv hur offerten tas fram."
      }
    };
  }
  if (/igång|started|start/i.test(fraga)) {
    return {
      svar: en
        ? "The easiest way is to book a first call of 20 minutes. We go through your company, agree on what we take care of, and you get access to our portal the same week."
        : "Det enklaste är att boka ett första samtal på 20 minuter. Vi går igenom bolaget, kommer överens om vad vi tar hand om, och du får tillgång till vår portal samma vecka.",
      overlamnad: false,
      forslag: null
    };
  }
  if (/kontakt|touch|reach/i.test(fraga)) {
    return {
      svar: en
        ? "You reach us at hej@exempelbolaget.test or on 070-174 06 12, weekdays 8 to 17."
        : "Du når oss på hej@exempelbolaget.test eller på 070-174 06 12, vardagar 8 till 17.",
      overlamnad: false,
      forslag: null
    };
  }
  return {
    svar: en
      ? "Good question. I cannot find anything about it in the knowledge base yet, so I do not want to guess. Add a document about it and I can answer next time."
      : "Bra fråga. Jag hittar inget om det i kunskapsbasen än, så jag vill inte gissa. Lägg gärna till ett dokument om det, så kan jag svara nästa gång.",
    overlamnad: false,
    forslag: {
      title: en ? "Answer missing in the knowledge base" : "Svar saknas i kunskapsbasen",
      content: en ? `A customer asked: "${fraga.slice(0, 120)}". Nothing in the knowledge base answers it.` : `En kund frågade: "${fraga.slice(0, 120)}". Inget i kunskapsbasen svarar på det.`
    }
  };
}

// ---- Jobben och förslagen -------------------------------------------------------------------

const JOBB = new Map<string, Jobb>();
const FORSLAG: Forslag[] = [];
let jobbnr = 0;
let forslagsnr = 0;
let feedbacknr = 0;
let forstaForsoket = true;

/** Skedena som backenden skriver på jobbet (chat.py: _FASER), med tid i millisekunder. */
const SKEDEN: [number, string][] = [
  [300, "laser"],
  [1300, "soker"],
  [2600, "skriver"],
  [3800, "kontrollerar"]
];
const KLAR_MS = 4800;

function jobbsvar(id: string): Response {
  const j = JOBB.get(id);
  if (!j || lage("testchatt") === "borta") return json({ detail: "Jobbet finns inte eller har städats bort." }, 404);
  // Proxyns svar när sessionen gått ut (lib/snajp/tenant.ts, svarForTenantfel).
  if (lage("testchatt") === "utloggad") return json({ error: "Du måste vara inloggad.", kod: "ej_inloggad" }, 401);
  const gatt = Date.now() - j.skapad;
  const klar = lage("testchatt") === "snabb" ? 0 : j.fel ? 2600 : KLAR_MS;
  if (gatt < klar) {
    const fas = [...SKEDEN].reverse().find(([ms]) => gatt >= ms)?.[1];
    return json({ status: "processing", result: null, error: null, ...(fas ? { fas } : {}) });
  }
  if (j.fel) return json({ status: "failed", result: null, error: j.fel.error, ...(j.fel.kod ? { error_kod: j.fel.kod } : {}) });
  if (!j.bokford) {
    j.bokford = true;
    const s = hamtaSamtal();
    if (j.svar) laggTill("agent", j.svar);
    if (j.overlamnad && !s.overlamnad) {
      s.overlamnad = true;
      s.medarbetareVid = Date.now() + 7000;
      sparaSamtal();
    }
  }
  return json({
    status: "completed",
    error: null,
    result: {
      reply: j.svar,
      run_id: j.runId,
      overlamnad: j.overlamnad,
      simulation: false,
      // Backendens bedömning följer med i svaret och stannar i klienten (SU-077).
      category_label: "Övrigt",
      sentiment: 0.1,
      escalated: j.overlamnad,
      kb_sources: [{ title: "Exempel: prislista", similarity: 0.82 }]
    }
  });
}

function nyttJobb(fraga: string, harBild: boolean): Response {
  const s = hamtaSamtal();
  laggTill("customer", fraga);
  const id = `jobb-${++jobbnr}`;
  const lageNu = lage("testchatt");
  // En människa äger samtalet: agenten tiger (tomt svar), som support_agent.py gör.
  const u = s.overlamnad ? { svar: "", overlamnad: true, forslag: null } : svarFor(fraga, harBild);
  const fel =
    lageNu === "jobbfel"
      ? { error: "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund." }
      : lageNu === "kreditslut"
        ? { error: "AI-kapaciteten är slut hos oss för tillfället — det beror inte på ditt ärende, och inget du skickat har gått förlorat ur ditt konto. Vi har larmats automatiskt och fyller på.", kod: "kreditslut" }
        : null;
  JOBB.set(id, { skapad: Date.now(), svar: u.svar, overlamnad: u.overlamnad, runId: `kor-${jobbnr}`, fel, bokford: false });
  if (u.forslag && !fel) {
    // Förslaget skapas medan agenten arbetar, efter att fliken öppnades.
    FORSLAG.unshift({
      id: `forslag-${++forslagsnr}`,
      kind: "kb_article",
      title: u.forslag.title,
      content: { title: u.forslag.title, content: u.forslag.content },
      status: "ny",
      created_at: new Date().toISOString()
    });
  }
  return json({ job_id: id, status: "processing" }, 202);
}

function las(init?: RequestInit): Record<string, unknown> {
  try {
    return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/** Svarar på testchattens vägar, och `null` för allt annat. */
export function svaraTestchatt(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  const mina = v.startsWith("/testchatt") || v.startsWith("/agent/forslag") || v === "/agent/feedback" || v === "/kb/extrahera";
  if (!mina) return null;
  // Proxyn tar ingen skrivning från läsrollen (app/api/snajp-support/_auth.ts), inte heller samtalets POST.
  if (metod !== "GET" && lage("roll") === "lasare") return vanta(() => json(LASROLL, 403), 120);
  const kropp = las(init);

  if (v === "/testchatt" && metod === "POST") {
    const l = lage("testchatt");
    if (l === "offline") return vanta(() => json(OFFLINE, 503), 400);
    if (l === "kallstart" && forstaForsoket) {
      forstaForsoket = false;
      return vanta(() => json(OFFLINE, 503), 400);
    }
    if (l === "kvot") return vanta(() => json({ detail: "Agenten har nått sitt tak för den här timmen. Försök igen om en stund." }, 429));
    if (l === "avtal") return vanta(() => json({ detail: "Tjänsten är inte öppnad ännu. Vi aktiverar den så snart allt är på plats med företaget — försök gärna igen senare." }, 403));
    if (l === "ej_aktiverad") {
      return vanta(() => json({ error: "Arbetsytan håller på att läggas upp. Det brukar ta någon minut. Ladda om sidan om en stund.", kod: "ej_aktiverad" }, 409));
    }
    const fraga = String(kropp.message ?? "").trim();
    if (!fraga) return vanta(() => json({ detail: [{ loc: ["body", "message"], type: "string_too_short", msg: "String should have at least 1 character" }] }, 422));
    const harBild = Array.isArray(kropp.attachments) && kropp.attachments.length > 0;
    return vanta(() => nyttJobb(fraga, harBild), 300);
  }

  const jobb = v.match(/^\/testchatt\/jobb\/([^/]+)$/);
  if (jobb && metod === "GET") return vanta(() => jobbsvar(decodeURIComponent(jobb[1])), 120);

  if (v === "/testchatt/samtal" && metod === "POST") {
    return vanta(() => {
      if (!String(kropp.customer_email ?? "").endsWith("@session.snajp.se")) return json({ detail: "Bara chattsessioner kan läsas tillbaka här." }, 422);
      const s = hamtaSamtal();
      if (s.overlamnad && !s.medarbetareSvarat && s.medarbetareVid != null && Date.now() >= s.medarbetareVid) {
        s.medarbetareSvarat = true;
        const en = s.rader.some((r) => r.author === "customer" && ENGELSKA.test(r.content));
        laggTill(
          "human",
          en
            ? "Hi, this is Kim Exempel at Exempelbolaget AB. I have read the conversation and will help you from here. What is your company called?"
            : "Hej, det är Kim Exempel på Exempelbolaget AB. Jag har läst samtalet och hjälper dig härifrån. Vad heter ditt bolag?"
        );
      }
      return json({ overlamnad: s.overlamnad, meddelanden: s.rader });
    }, 200);
  }

  if (v === "/agent/forslag" && metod === "GET") {
    const status = url.searchParams.get("status");
    return vanta(() => json({ suggestions: FORSLAG.filter((f) => !status || f.status === status) }));
  }
  const beslut = v.match(/^\/agent\/forslag\/([^/]+)\/(godkann|avfard|arende)$/);
  if (beslut && metod === "POST") {
    return vanta(() => {
      const f = FORSLAG.find((x) => x.id === decodeURIComponent(beslut[1]));
      if (!f) return json({ detail: "Förslaget finns inte." }, 404);
      if (beslut[2] === "godkann") {
        f.status = "godkand";
        return json({ suggestion: f, created_article: { id: `kb-${f.id}`, title: f.content.title } });
      }
      if (beslut[2] === "avfard") {
        f.status = "avfard";
        return json({ suggestion: f });
      }
      return json({ ticket: { id: `arende-${f.id}`, status: "open", subject: f.title }, suggestion: f }, 201);
    }, 500);
  }

  if (v === "/agent/feedback" && metod === "POST") {
    // Backendens ohanterade 500 är text, inte JSON: proxyn (_lib.ts) svarar då så här.
    if (lage("testchatt") === "feedbackfel") {
      return vanta(() => json({ error: "Svaret gick inte att tolka. Vänta en liten stund och prova igen.", upstreamStatus: 500 }, 500), 400);
    }
    return vanta(() => {
      if (!String(kropp.run_id ?? "")) return json({ detail: "Körningen finns inte." }, 404);
      const rattad = typeof kropp.corrected_output === "string" && kropp.corrected_output.trim();
      return json(
        {
          feedback: { id: `fb-${++feedbacknr}`, run_id: kropp.run_id, verdict: kropp.verdict, created_at: new Date().toISOString() },
          eval_case: rattad ? { id: `fall-${feedbacknr}` } : null
        },
        201
      );
    }, 450);
  }

  if (v === "/kb/extrahera" && metod === "POST") {
    return vanta(() => {
      if (lage("testchatt") === "extraherafel") return json({ detail: "PDF:en gick inte att läsa. Den kan vara skadad eller lösenordsskyddad. Prova en annan fil, eller klistra in texten." }, 422);
      const namn = String(kropp.filename ?? "");
      if (/skannad/i.test(namn)) {
        return json({ text: "", sidor: 3, varning: "Textlagret är tomt. Det här är troligen en skannad PDF utan maskinläsbar text. Klistra in texten för hand i stället." });
      }
      return json({
        text:
          "Exempel: Prislista 2026\n\nLöpande bokföring, aktiebolag upp till 50 verifikationer: 1 490 kr i månaden.\nLönehantering: 195 kr per lönespecifikation.\nBokslut och årsredovisning: från 6 900 kr, offereras efter verksamhetens storlek.\n\nPriserna gäller exklusive moms.",
        sidor: 2,
        varning: null
      });
    }, 1400);
  }

  return null;
}
