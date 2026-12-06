/**
 * Förhandsvisningens svar för Iris kampanjer, erbjudanden och bolagssöket (steg 4.10
 * och 4.12), i leads-API:ts form:
 *
 * - `GET  /leads/kampanjer` → `{ kampanjer, listor, korningar }` (leads_kampanjer.py)
 * - `GET  /leads/kampanjer/{id}` → kampanjen med `utfall` och `poster`
 * - `POST /leads/kampanjer` → 202, kampanjen med `utfall: null`. Okända fält (även `is_test`,
 *   som proxyn lägger på under ett kundbesök) ger 422, som KampanjRequest (`extra: forbid`).
 * - `POST /leads/kampanjer/{id}/skicka-jobb` → 202 `{ job_id, pagar }`, förloppet i
 *   `GET /leads/jobb/{id}` (korningar.ts)
 * - `GET|PUT /leads/erbjudanden`. Demolänkens klick och besök har ingen kundväg (SEC-08): de svarar
 *   svar/admin.ts under `/api/admin/tenants/{id}/demolank`, som i backenden.
 * - `GET  /leads/sok?q=` → `{ traffar }` (leads_uppfoljningar.py:sok), utan webbplatsbedömningen
 *
 * En kampanj köar sina utkast medan man tittar: varje hämtning köar några till. Påhittade bolag
 * och personer (domänen .test), märkta som exempel här och bara här. Skrivningar ändrar datan
 * tills sidan laddas om.
 */
import { stoppatJobb } from "./beredskap";
import { RADER, nyttId } from "./iris";
import { sparaWebbplats, webbplatsen } from "./webblank";
import { nyttUtskicksjobb } from "./korningar";

type Utfall = { koade: number; vantar: number; skickade: number; svar: number; stoppade: number };
type Post = { queue_item_id: string | null; prospect_id: string | null; status: string; company_name: string; email: string; sent_at: string | null; svar: boolean };
type Kampanj = {
  id: string;
  namn: string;
  amne: string;
  text: string;
  kalla: { list_id: string | null; job_id: string | null; namn: string };
  skapad: string;
  status: "pagar" | "klar" | "fel" | "avbruten";
  totalt: number;
  hoppade?: Record<string, number>;
  fel?: string;
  poster: Post[];
};

const iso = (timmar: number) => new Date(Date.now() - timmar * 36e5).toISOString();
const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 200) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

// Exempel: inga riktiga bolag eller listor.
const LISTOR = [
  { id: "00000000-0000-4000-e100-000000000001", titel: "Befintliga kunder", kalla: "crm", antal: 48 },
  { id: "00000000-0000-4000-e100-000000000002", titel: "Förlorade affärer 2025", kalla: "import", antal: 31 },
  { id: "00000000-0000-4000-e100-000000000003", titel: "Bygg i Halland", kalla: "sok", antal: 25 }
];
const KORNINGAR = [
  { job_id: "00000000-0000-4000-e200-000000000001", datum: iso(30).slice(0, 16).replace("T", " "), levererade: 10 },
  { job_id: "00000000-0000-4000-e200-000000000002", datum: iso(200).slice(0, 16).replace("T", " "), levererade: 8 }
];

const mejl = (namn: string) => `info@${namn.toLowerCase().replace(/ ab$/, "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z]+/g, "")}.test`;
function poster(fran: number, antal: number, lage: (i: number) => Partial<Post>): Post[] {
  return Array.from({ length: antal }, (_, i) => {
    const r = RADER[(fran + i) % RADER.length];
    return { queue_item_id: nyttId("e300"), prospect_id: r.id, status: "awaiting_review", company_name: r.company_name, email: r.contact_email ?? mejl(r.company_name), sent_at: null, svar: false, ...lage(i) };
  });
}

const KAMPANJER: Kampanj[] = [
  {
    id: "00000000-0000-4000-e400-000000000001",
    namn: "Julerbjudande till kunderna",
    amne: "Ett tack inför jul",
    text: "Tack för i år. Som kund hos oss får ni en kostnadsfri genomgång av växeln i december, så att allt fungerar inför helgerna.\n\nSvara på mejlet så bokar vi en tid.",
    kalla: { list_id: LISTOR[0].id, job_id: null, namn: "Befintliga kunder" },
    skapad: iso(0.02),
    status: "pagar",
    totalt: 18,
    poster: poster(0, 4, () => ({}))
  },
  {
    id: "00000000-0000-4000-e400-000000000002",
    namn: "Återkoppling förlorade affärer",
    amne: "Ett nytt förslag",
    text: "Vi pratade förra året om telefonin hos er. Sedan dess har vi sänkt priset för mindre bolag, och jag tror att det kan passa er bättre nu.\n\nVill du att jag skickar ett nytt förslag?",
    kalla: { list_id: LISTOR[1].id, job_id: null, namn: "Förlorade affärer 2025" },
    skapad: iso(26),
    status: "klar",
    totalt: 31,
    hoppade: { "ingen mejladress": 3, "har redan ett utkast som väntar": 1 },
    poster: poster(3, 27, (i) => (i < 9 ? { status: "awaiting_review" } : i < 25 ? { status: "sent", sent_at: iso(20 - i / 4), svar: i % 6 === 0 } : { status: "blocked" }))
  },
  {
    id: "00000000-0000-4000-e400-000000000003",
    namn: "Höstens nyhetsbrev",
    amne: "Nyheter i höst",
    text: "Vi har lanserat mobilabonnemang med fri surf för företag. Hör av dig om du vill veta mer.",
    kalla: { list_id: null, job_id: KORNINGAR[1].job_id, namn: "Körningen " + KORNINGAR[1].datum.slice(0, 10) },
    skapad: iso(400),
    status: "klar",
    totalt: 8,
    poster: poster(11, 8, (i) => ({ status: "sent", sent_at: iso(390 - i), svar: i === 2 }))
  },
  {
    id: "00000000-0000-4000-e400-000000000004",
    namn: "Provkampanj Kungsbacka",
    amne: "Hej från oss",
    text: "En kort hälsning.",
    kalla: { list_id: LISTOR[2].id, job_id: null, namn: "Bygg i Halland" },
    skapad: iso(700),
    status: "avbruten",
    totalt: 25,
    poster: poster(20, 6, () => ({ status: "sent", sent_at: iso(690) }))
  }
];

const utfall = (p: Post[]): Utfall => ({
  koade: p.length,
  vantar: p.filter((x) => x.status === "awaiting_review").length,
  skickade: p.filter((x) => x.sent_at).length,
  svar: p.filter((x) => x.svar).length,
  stoppade: p.filter((x) => x.status === "blocked").length
});
const utan = ({ poster: p, ...k }: Kampanj) => ({ ...k, utfall: utfall(p) });

/** Den pågående kampanjen köar tre utkast per hämtning, tills alla mottagare har ett. */
function koa() {
  for (const k of KAMPANJER) {
    if (k.status !== "pagar") continue;
    const kvar = k.totalt - 2 - k.poster.length;
    if (kvar <= 0) {
      Object.assign(k, { status: "klar", hoppade: { "ingen mejladress": 2 } });
      continue;
    }
    k.poster.push(...poster(k.poster.length, Math.min(3, kvar), () => ({})));
  }
}

// ---- Erbjudanden -----------------------------------------------------------------------------

const arm = (nyckel: string, namn: string, skickade: number, svar: number, moten: number, lage: "leder" | "for_tidigt") => ({
  nyckel,
  namn,
  utkast: skickade + 4,
  skickade,
  svar,
  positiva: Math.round(svar / 2),
  moten,
  ja: Math.round(svar / 2),
  nej: Math.round(svar / 4),
  kanske: Math.round(svar / 4),
  fragor: 0,
  klick: Math.round(skickade / 5),
  besok: Math.round(skickade / 9),
  svarsfrekvens: skickade ? svar / skickade : null,
  positiv_andel: svar ? 0.5 : null,
  ja_andel: svar ? 0.5 : null,
  nej_andel: svar ? 0.25 : null,
  kanske_andel: svar ? 0.25 : null,
  klick_andel: skickade ? 0.2 : null,
  besok_andel: skickade ? 0.11 : null,
  lage
});

const ERBJUDANDEN = {
  katalog: [
    { nyckel: "gratis_prov", namn: "Testa gratis", form: "rak", egen: false },
    { nyckel: "garanti", namn: "Garanti", form: "rak", egen: false },
    { nyckel: "pilot", namn: "Begränsad pilot", form: "fraga", egen: false },
    { nyckel: "eget-hostpris", namn: "Höstpris på växeln", form: "fraga", egen: true }
  ] as { nyckel: string; namn: string; form: "rak" | "fraga"; egen: boolean }[],
  produkter: ["Företagsväxel", "Mobilabonnemang"],
  aktiva: [
    { nyckel: "gratis_prov", vikt: 3 },
    { nyckel: "eget-hostpris", vikt: 1 }
  ],
  villkor: {
    gratis_prov: { Företagsväxel: "En månads växel utan kostnad, utan bindningstid. Handling: svara på mejlet så kopplar vi upp er.", Mobilabonnemang: "" },
    garanti: "",
    pilot: "",
    "eget-hostpris": { Företagsväxel: "20 % rabatt första året för bolag som tecknar före årsskiftet.", Mobilabonnemang: "20 % rabatt första året." }
  } as Record<string, string | Record<string, string>>,
  egna: { "eget-hostpris": { namn: "Höstpris på växeln", form: "fraga" } } as Record<string, { namn: string; form: "rak" | "fraga" }>,
  demo: { Företagsväxel: "https://exempelbolaget.test/demo" } as string | Record<string, string>,
  resultat: {
    armar: [arm("gratis_prov", "Testa gratis", 64, 11, 3, "leder"), arm("eget-hostpris", "Höstpris på växeln", 22, 2, 0, "for_tidigt")],
    ledare: "gratis_prov",
    min_skickade: 30,
    strukturer: [arm("a", "A", 52, 8, 2, "for_tidigt"), arm("b", "B", 34, 5, 1, "for_tidigt")],
    struktur_ledare: null,
    struktur_p_varde: 0.62
  }
};

// ---- Svaren ------------------------------------------------------------------------------------

/** Svarar på kampanjernas, erbjudandenas och sökets vägar, och `null` för allt annat. */
export function svaraKampanjer(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (!vag.startsWith("/api/snajp-support/leads/")) return null;
  const v = vag.replace("/api/snajp-support/leads", "");
  if (!v.startsWith("/kampanjer") && v !== "/erbjudanden" && v !== "/sok") return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const kropp = (() => {
    try {
      return typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  })();

  if (v === "/sok") {
    const q = (url.searchParams.get("q") ?? "").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
    if (q.length > 100) return vanta(() => json({ detail: "Sökningen får vara högst 100 tecken." }, 422));
    if (q.length < 2) return vanta(() => json({ traffar: [] }));
    const siffror = q.replace(/\D/g, "");
    const traffar = RADER.filter((r) => r.origin !== "example")
      .map((r) => {
        const namn = r.company_name.toLowerCase();
        const falt = [r.contact_name, r.contact_email, r.website, r.ort].map((x) => (x ?? "").toLowerCase()).join(" ");
        const rang = namn.startsWith(q) ? 0 : namn.includes(q) ? 1 : falt.includes(q) ? 2 : siffror.length >= 4 && (r.orgnr ?? "").includes(siffror) ? 3 : null;
        return rang == null ? null : { rang, r };
      })
      .filter((t): t is { rang: number; r: (typeof RADER)[number] } => t != null)
      .sort((a, b) => a.rang - b.rang || a.r.company_name.localeCompare(b.r.company_name, "sv"))
      .slice(0, 20)
      // Samma fält som backenden: webbplatsbedömningen följer aldrig med (LR-081).
      .map(({ r }) => ({
        id: r.id,
        company_name: r.company_name,
        ort: r.ort,
        contact_name: r.contact_name,
        contact_email: r.contact_email,
        orgnr: r.orgnr,
        status: r.status,
        arkiverad: Boolean(r.arkiverad_at),
        skickade: r.skickat_at ? 1 : 0,
        senast_skickat: r.skickat_at,
        thread_id: null,
        svarat: r.status === "replied"
      }));
    return vanta(() => json({ traffar }), 160);
  }

  if (v === "/erbjudanden") {
    if (metod === "PUT") {
      return vanta(() => {
        const tillatna = new Set(["aktiva", "villkor", "egna", "demo", "webbplats", "amnesrader"]);
        if (Object.keys(kropp).some((k) => !tillatna.has(k))) return json({ detail: [{ msg: "Extra inputs are not permitted" }] }, 422);
        const aktiva = (kropp.aktiva as { nyckel: string; vikt: number }[] | undefined) ?? ERBJUDANDEN.aktiva;
        const villkor = (kropp.villkor as Record<string, string | Record<string, string>> | undefined) ?? ERBJUDANDEN.villkor;
        for (const a of aktiva) {
          const vk = villkor[a.nyckel];
          const ifyllt = typeof vk === "string" ? vk.trim() : Object.values(vk ?? {}).some((x) => x.trim());
          if (a.vikt > 0 && !ifyllt) return json({ detail: "Ett påslaget erbjudande måste ha villkor." }, 422);
        }
        const egna = (kropp.egna as Record<string, { namn: string; form: "rak" | "fraga" }> | undefined) ?? ERBJUDANDEN.egna;
        ERBJUDANDEN.aktiva = aktiva;
        ERBJUDANDEN.villkor = villkor;
        ERBJUDANDEN.egna = egna;
        if (kropp.demo !== undefined) ERBJUDANDEN.demo = kropp.demo as string | Record<string, string>;
        // Tillägget Spårad webbplatslänk (svar/webblank.ts): utan tillägget svarar backenden 403.
        if (kropp.webbplats !== undefined) {
          if (webbplatsen() === undefined) {
            return json({ detail: { code: "addon_missing", meddelande: "Spårad webbplatslänk är ett tillägg. Hör av er till oss så slår vi på det.", message: "Tracked website link is an add-on. Get in touch and we will switch it on." } }, 403);
          }
          sparaWebbplats(kropp.webbplats);
        }
        ERBJUDANDEN.katalog = [
          ...ERBJUDANDEN.katalog.filter((k) => !k.egen),
          ...Object.entries(egna).map(([nyckel, e]) => ({ nyckel, namn: e.namn, form: e.form, egen: true }))
        ];
        return json({ ...ERBJUDANDEN, webbplats: webbplatsen() ?? undefined });
      }, 300);
    }
    return vanta(() => json({ ...ERBJUDANDEN, webbplats: webbplatsen() ?? undefined }));
  }

  // ---- Kampanjerna ------------------------------------------------------------------------------
  if (v === "/kampanjer" && metod === "GET") {
    return vanta(() => {
      koa();
      return json({ kampanjer: KAMPANJER.map(utan), listor: LISTOR, korningar: KORNINGAR });
    });
  }
  if (v === "/kampanjer" && metod === "POST") {
    return vanta(() => {
      const tillatna = new Set(["namn", "amne", "text", "list_id", "job_id"]);
      if (Object.keys(kropp).some((k) => !tillatna.has(k))) return json({ detail: [{ msg: "Extra inputs are not permitted" }] }, 422);
      const namn = String(kropp.namn ?? "").trim();
      const amne = String(kropp.amne ?? "").trim();
      const text = String(kropp.text ?? "").trim();
      if (!namn || !amne || !text) return json({ detail: [{ msg: "String should have at least 1 character" }] }, 422);
      if (Boolean(kropp.list_id) === Boolean(kropp.job_id)) return json({ detail: [{ msg: "Value error, Välj en lista eller en körning som mottagare." }] }, 422);
      const lista = LISTOR.find((l) => l.id === kropp.list_id);
      const korning = KORNINGAR.find((k) => k.job_id === kropp.job_id);
      if (kropp.list_id && !lista) return json({ detail: "Listan finns inte." }, 404);
      if (kropp.job_id && !korning) return json({ detail: "Körningen finns inte." }, 404);
      const k: Kampanj = {
        id: nyttId("e400"),
        namn,
        amne,
        text,
        kalla: { list_id: lista?.id ?? null, job_id: korning?.job_id ?? null, namn: lista ? lista.titel : `Körningen ${korning!.datum.slice(0, 10)}` },
        skapad: new Date().toISOString(),
        status: "pagar",
        totalt: lista?.antal ?? korning?.levererade ?? 0,
        poster: []
      };
      KAMPANJER.unshift(k);
      const { poster: _p, ...ut } = k;
      return json({ ...ut, utfall: null }, 202);
    }, 400);
  }
  const m = v.match(/^\/kampanjer\/([^/]+)(\/skicka-jobb)?$/);
  if (!m) return null;
  const k = KAMPANJER.find((x) => x.id === decodeURIComponent(m[1]));
  if (!k) return vanta(() => json({ detail: "Kampanjen finns inte." }, 404));
  if (!m[2] && metod === "GET") return vanta(() => json({ ...utan(k), poster: k.poster }));
  if (m[2] && metod === "POST") {
    return vanta(() => {
      const krav = stoppatJobb();
      if (krav) return krav;
      const vantande = k.poster.filter((p) => p.status === "awaiting_review");
      const job = nyttUtskicksjobb(vantande.length, () => {
        const stoppade: { company_name: string; skal: string }[] = [];
        let skickade = 0;
        let iKon = 0;
        vantande.forEach((p, i) => {
          if (i === 1) {
            p.status = "blocked";
            stoppade.push({ company_name: p.company_name, skal: `${p.email} har avregistrerat sig. Avregistreringen gäller hela tenanten och är permanent.` });
          } else if (i % 4 === 3) {
            p.status = "approved";
            iKon += 1;
          } else {
            Object.assign(p, { status: "sent", sent_at: new Date().toISOString() });
            skickade += 1;
          }
        });
        return { skickade, vantar_pa_fonstret: iKon, stoppade };
      });
      return json({ job_id: job, pagar: false }, 202);
    });
  }
  return null;
}
