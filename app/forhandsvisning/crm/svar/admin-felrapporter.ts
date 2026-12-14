/**
 * Förhandsvisningens svar för felrapporterna och demoförfrågningarna på Admin-översikten
 * (`/forhandsvisning/crm/admin`), i adminproxyns och backendens form
 * (snajp-support/app/api/admin_plattformsarenden.py, plattformsarenden.py:adminvy):
 *
 * - `GET /api/admin/plattformsarenden` → `{ arenden }`
 * - `GET /api/admin/plattformsarenden/{id}/bild` → `{ bild }`, 404 utan bild
 * - `POST /api/admin/plattformsarenden/{id}/status` → hela ärendet med den nya händelsen.
 * - `POST /api/admin/plattformsarenden/{id}/ka/stoppa` → hela ärendet med varven, det
 *   aktuella stoppat (den kodande agenten, planen 2026-12-04 del L4).
 * - `GET /api/admin/ka/lage` och `POST /api/admin/ka/paus` → agentens paus, spärr och
 *   månadskostnad (planen 2026-12-13, uppgift 1.9), med `?agent=` för lägena (se `agent`).
 *   Samma regler som backenden: 422 utan meddelande för Stäng och Fråga kunden (utom för en
 *   demoförfrågan, som får en intern händelse), och testversionen töms vid Ute och Stängd.
 *
 * Lägen i adressen: `?felrapporter=tom` (inga ärenden), `?felrapporter=fel` (listan svarar
 * 503, som när master-nyckeln saknas), `?felrapporter=sparfel` (lägesbytet svarar 503).
 * `?admin=tom` tömmer också listan, som resten av översikten.
 *
 * Den kodande agentens spår (`ka_varv`): F-057 granskas, F-056 är i sitt andra varv hos
 * kunden med en förhandsvisning, F-055 eskalerades av grinden, F-053 är löst och F-058 är
 * inte tagen. Stoppa-knappen syns i panelen för varje kundärende som inte är stängt.
 *
 * Exempel: alla namn, bolag och adresser är påhittade, märkta som exempel här och bara här.
 * Ändringarna lever i minnet tills sidan laddas om.
 */

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const uuid = (n: number) => `00000000-0000-4000-c000-${String(n).padStart(12, "0")}`;

/** En liten skärmbild (240 x 120, png) som kundens bild. Exempel. */
const BILD =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAPAAAAB4CAIAAABD1OhwAAABZUlEQVR42u3aoQ2AMBRF0Y5TyRgMh+4QaIZgFCymqgkIHAJDQkp7kjtBc9R/DXnfpGYKnkBAS0BLQEtAC2gJaAloCWgJaAEtAS0BLQEtAS2gHzpKlj4LaAENtICWgJaAFtBAC2igBbQEtAS0gAZaQL8HHYdRt9AEGmgBDTTQQAMNNNBAAw20gAYaaKCBBtqwIqAloCWgBTTQAhpoAS0BLQEtoIEW0EALaKlF0Muc1HlAC2igBTTQAhpoAS2gne0koAU00AIaaAEtAS0BLaCBFtCGFfMH0AIaaAENtIAGGmiggQba2U4CWkADLaCBFtAS0BLQAhpoAQ20gJaAloAW0EALaKAFtAS0BLSu1in+NKAFNNBAAw000EALaKAFNNACGmiggQYaaKAFNNACGmgBDbR8TgJaQEtAS0ALaKAFNNACWqobtFRzQAtoCWgJaAloAS0BLQEtAS0BLaAloCWgJaAloNVVJ1qmXaqfyDF6AAAAAElFTkSuQmCC";

type Handelse = { tid: string; typ: string; status: string | null; meddelande: string | null; synlig_for_kund: boolean; aktor: string | null };
type Arende = Record<string, unknown> & {
  id: string;
  status: string;
  testversion_url: string | null;
  updated_at: string;
  demoforfragan: boolean;
  stoppat_utskick?: boolean;
  handelser: Handelse[];
};

const skapad = (timmar: number): Handelse => ({ tid: iso(timmar), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: true, aktor: "kund" });
const byte = (timmar: number, status: string, meddelande: string | null): Handelse => ({ tid: iso(timmar), typ: "status", status, meddelande, synlig_for_kund: true, aktor: "plattformsadmin" });

function rapport(
  nr: number,
  status: string,
  timmar: number,
  falt: { namn: string; slug: string; sida: string; gjorde: string; hande: string; vantade: string; vy?: string; roll?: string; bild?: boolean; besok?: boolean; test?: string | null },
  handelser: Handelse[] = [skapad(timmar)]
): Arende {
  return {
    id: uuid(nr),
    nummer: `F-0${nr}`,
    status,
    sida: falt.sida,
    gjorde: falt.gjorde,
    created_at: iso(timmar),
    updated_at: handelser.length > 1 ? handelser[handelser.length - 1].tid : iso(timmar),
    vantar_pa_kund: status === "behover_mer" || status === "redo_att_testa",
    testversion_url: falt.test ?? null,
    rapportor_user_id: `00000000-0000-4000-d000-0000000000${nr}`,
    rapportor_namn: falt.namn,
    kund_workspace_id: `00000000-0000-4000-e000-0000000000${nr}`,
    kund_tenant_slug: falt.slug,
    vy: falt.vy ?? "egen",
    roll: falt.roll ?? "owner",
    besok_av_admin: falt.besok ?? false,
    hande: falt.hande,
    vantade: falt.vantade,
    har_bild: falt.bild ?? false,
    demoforfragan: false,
    kalla: "kund",
    ka_varv: [],
    handelser
  };
}

/** Ett varv i backendens form (plattformsarenden.py: kavy_admin). Exempel. */
function varv(n: number, lage: string, timmar: number, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    varv: n,
    slag: "rattning",
    lage,
    granskarvarv: 0,
    gren: `ka/f-0xx-v${n}`,
    andringsbegaran: null,
    version: null,
    grind: null,
    granskare: null,
    bilder: 0,
    har_underlag: true,
    forhandsvisning_url: null,
    eskalering: null,
    kostnad_ore: 0,
    forsok: 0,
    created_at: iso(timmar + 1),
    updated_at: iso(timmar),
    ...extra
  };
}

const GRIND_OK = { godkand: true, brister: [] };

/** En demoförfrågan i backendens form (demoforfragan.py: `hande` med fälten överst). */
function demo(nr: number, status: string, timmar: number, f: { namn: string; foretag: string; epost: string; tid: string; vad: string }, handelser?: Handelse[]): Arende {
  const hande = [
    `Namn: ${f.namn}`,
    `Företag: ${f.foretag}`,
    `E-post: ${f.epost}`,
    `Tid som passar: ${f.tid}`,
    "Från sidan: /boka-demo",
    "",
    "Vad de vill titta på:",
    `  ${f.vad}`,
    "",
    "Förfrågan är också sparad i demo_requests. Svara besökaren från Snajps inkorg och stäng ärendet."
  ].join("\n");
  return {
    ...rapport(nr, status, timmar, {
      namn: "Demoformuläret",
      slug: "snajp-plattformen",
      sida: "/boka-demo",
      gjorde: "Bokade en demo",
      hande,
      vantade: "Att någon på Snajp hör av sig och bokar en tid.",
      vy: "system",
      roll: "system"
    }),
    demoforfragan: true,
    kalla: "system",
    handelser: handelser ?? [{ tid: iso(timmar), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" }]
  };
}

/** Kravens rubriker så som backenden skickar dem (snajp-support/app/leads/beredskap.py, KRAV). */
const KRAVRUBRIK: Record<string, { sv: string; en: string }> = {
  mejlval: { sv: "Hur ni skickar mejl", en: "How you send email" },
  policylank: { sv: "Länk till er integritetspolicy", en: "Link to your privacy policy" },
  svarsvag: { sv: "Vart svaren går", en: "Where replies go" }
};

/**
 * Ett stoppat utskick i backendens form (leads/stoppat_utskick.py, P4): ett ärende per kund och
 * krav med räknarna (`stopp`), aldrig mottagaren.
 */
function stopp(
  nr: number,
  status: string,
  timmar: number,
  krav: string,
  slug: string,
  handelser?: Handelse[],
  rakning: { antal: number; dygn: number } = { antal: 1, dygn: 1 }
): Arende {
  const forst = iso(timmar).slice(0, 10);
  const senast = (handelser?.length ? handelser[handelser.length - 1].tid : iso(timmar)).slice(0, 10);
  return {
    ...rapport(nr, status, timmar, {
      namn: "Snajp, utskicken",
      slug,
      sida: krav === "fot" ? "/dashboard" : `/dashboard/installningar/${krav === "policylank" ? "foretaget" : "mejl"}`,
      gjorde: `Utskicken stoppas av kravet ${krav}.`,
      hande: `Kundens utskick stoppas av kravet ${krav}. Ärendet räknar stoppen och dygnen och stängs av sig självt när kravet är uppfyllt. Mottagare, ämne och mejltext står med flit inte här.`,
      vantade: "Att kundens utskick går.",
      vy: "stoppat_utskick",
      roll: "system"
    }),
    stoppat_utskick: true,
    stopp: { krav, rubrik: KRAVRUBRIK[krav] ?? null, antal: rakning.antal, dygn: rakning.dygn, forst, senast },
    kalla: "system",
    handelser: handelser ?? [{ tid: iso(timmar), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" }]
  };
}

function startlista(): Arende[] {
  return [
    rapport(58, "mottagen", 3, {
      namn: "Kim Exempel",
      slug: "exempelbolaget",
      sida: "/dashboard/leads/alla",
      gjorde: "Öppnade ett lead i listan och tryckte på Utkast.",
      hande: "Panelen öppnades men utkastet var tomt.\nEfter en omladdning syntes det.",
      vantade: "Att utkastet skulle synas direkt.",
      bild: true
    }),
    rapport(
      57,
      "undersoks",
      26,
      { namn: "Alex Prov", slug: "provhandeln", sida: "/dashboard/support/arenden", gjorde: "Sökte efter ett ärende på kundens namn.", hande: "Sökningen gav inga träffar fast ärendet fanns.", vantade: "Att ärendet skulle hittas." },
      [skapad(26), byte(20, "undersoks", "Tack, vi tittar på sökningen.")]
    ),
    rapport(
      56,
      "redo_att_testa",
      70,
      {
        namn: "Robin Låtsas",
        slug: "latsasbygg",
        sida: "/dashboard/leads/korningar",
        gjorde: "Startade en körning med tio leads.",
        hande: "Förloppet stod still på 0 av 10 i en timme.",
        vantade: "Att förloppet skulle röra sig.",
        test: "https://test-56.exempel.test/dashboard/leads/korningar"
      },
      [skapad(70), byte(60, "undersoks", null), byte(30, "rattning_pagar", null), byte(6, "redo_att_testa", "Rättningen finns i testversionen. Pröva gärna.")]
    ),
    rapport(
      55,
      "behover_mer",
      96,
      { namn: "Sam Skiss", slug: "skissforetaget", sida: "/dashboard/kvitton", gjorde: "Laddade upp ett kvitto.", hande: "Det stod att filen inte gick att läsa.", vantade: "Att kvittot skulle läsas in." },
      [skapad(96), byte(80, "behover_mer", "Vilket filformat hade kvittot?")]
    ),
    rapport(
      54,
      "rattning_pagar",
      120,
      {
        namn: "Plattformsadmin",
        slug: "fiktiva-fastigheter",
        sida: "/dashboard/installningar/iris",
        gjorde: "Sparade målgruppen under ett kundbesök.",
        hande: "Sparat stod kvar, men orten försvann efter omladdning.",
        vantade: "Att orten skulle sparas.",
        vy: "kund",
        besok: true
      },
      [skapad(120), byte(110, "undersoks", null), byte(100, "rattning_pagar", null)]
    ),
    rapport(
      53,
      "kund_godkand",
      150,
      { namn: "Kim Exempel", slug: "exempelbolaget", sida: "/dashboard/oversikt", gjorde: "Bytte språk till engelska.", hande: "Två rubriker stod kvar på svenska.", vantade: "Att allt skulle bytas." },
      [skapad(150), byte(140, "redo_att_testa", "Testa gärna i testversionen."), { tid: iso(130), typ: "utslag", status: "kund_godkand", meddelande: "Ser bra ut nu.", synlig_for_kund: true, aktor: "kund" }]
    ),
    rapport(
      50,
      "i_main",
      400,
      { namn: "Alex Prov", slug: "provhandeln", sida: "/dashboard/support", gjorde: "Öppnade Support-översikten.", hande: "Diagrammet visade fel vecka.", vantade: "Att veckan skulle stämma." },
      [skapad(400), byte(380, "i_main", "Rättningen är ute i Snajp.")]
    ),
    rapport(
      49,
      "stangd",
      500,
      { namn: "Sam Skiss", slug: "skissforetaget", sida: "/dashboard/bolag", gjorde: "Importerade en fil.", hande: "Importen tog lång tid.", vantade: "Att den skulle gå fortare." },
      [skapad(500), byte(480, "stangd", "Importen gör vad den ska: stora filer tar några minuter, och förloppet syns.")]
    ),
    stopp(62, "mottagen", 2, "mejlval", "exempelbolaget", undefined, { antal: 4, dygn: 1 }),
    stopp(
      61,
      "mottagen",
      50,
      "policylank",
      "provhandeln",
      [
        { tid: iso(50), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(26), typ: "stoppat_utskick", status: "mottagen", meddelande: "Utskicken stoppades igen.", synlig_for_kund: false, aktor: "system" },
        { tid: iso(4), typ: "stoppat_utskick", status: "mottagen", meddelande: "Utskicken stoppades igen.", synlig_for_kund: false, aktor: "system" }
      ],
      { antal: 17, dygn: 3 }
    ),
    stopp(47, "stangd", 40, "svarsvag", "skissforetaget", [
      { tid: iso(40), typ: "skapad", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
      { tid: iso(38), typ: "status", status: "stangd", meddelande: "Kravet är uppfyllt: ärendet stängdes av sig självt.", synlig_for_kund: false, aktor: "system" }
    ]),
    demo(60, "mottagen", 1, { namn: "Robin Exempel", foretag: "Exempelverkstaden AB", epost: "robin@exempelverkstaden.test", tid: "Tisdag förmiddag", vad: "Hur supportagenten svarar på mejl." }),
    demo(
      59,
      "undersoks",
      30,
      { namn: "Kim Påhitt", foretag: "Mockupmedia AB", epost: "kim@mockupmedia.test", tid: "(inte angivet)", vad: "Leads i Norrland." },
      [
        { tid: iso(30), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(28), typ: "status", status: "undersoks", meddelande: "Mejlat och föreslagit torsdag.", synlig_for_kund: false, aktor: "plattformsadmin" }
      ]
    ),
    demo(
      48,
      "stangd",
      300,
      { namn: "Alex Låtsas", foretag: "Påhittade Partners HB", epost: "alex@pahittade.test", tid: "Fredag", vad: "Kvitton." },
      [
        { tid: iso(300), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" },
        { tid: iso(290), typ: "status", status: "stangd", meddelande: "Ingen kund får meddelandet: besökaren kontaktas på den e-postadress som står i ärendet.", synlig_for_kund: false, aktor: "plattformsadmin" }
      ]
    )
  ];
}

/** Den kodande agentens spår på exemplen (se rubriken). */
function medVarv(arenden: Arende[]): Arende[] {
  const spar: Record<string, Record<string, unknown>[]> = {
    // F-057: en körning dog och räknades med hela taket (150 kr), den andra kostade 42 kr.
    [uuid(57)]: [varv(1, "granskas", 18, { andringsbegaran: 412, version: "a1b2c3d", grind: GRIND_OK, forsok: 1, kostnad_ore: 19200 })],
    [uuid(56)]: [
      varv(1, "nytt_varv", 40, { andringsbegaran: 398, version: "9f8e7d6", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, forhandsvisning_url: "https://forhand-56-1.exempel.test", kostnad_ore: 6100 }),
      varv(2, "hos_kunden", 6, { andringsbegaran: 405, version: "5c4b3a2", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 4, forhandsvisning_url: "https://forhand-56-2.exempel.test", granskarvarv: 1, kostnad_ore: 3800 })
    ],
    [uuid(55)]: [
      varv(1, "eskalerad", 80, {
        andringsbegaran: 377,
        version: "1a2b3c4",
        eskalering: "grinden_fallde",
        kostnad_ore: 5200,
        grind: { godkand: false, brister: [{ regel: "spärrad fil", var: "lib/auth.ts" }, { regel: "nytt beroende", var: "components/crm/app/kvitton/Lista.tsx:4" }] }
      })
    ],
    [uuid(53)]: [varv(1, "lost", 130, { andringsbegaran: 350, version: "0f0e0d0", grind: GRIND_OK, granskare: { beslut: "ja", skal: [] }, bilder: 2, kostnad_ore: 2900 })]
  };
  return arenden.map((x) => (spar[x.id] ? { ...x, ka_varv: spar[x.id] } : x));
}

let ARENDEN: Arende[] | null = null;
const lista = () => (ARENDEN ??= medVarv(startlista()));

/**
 * Den kodande agentens paus, spärr och månadskostnad (`GET /api/admin/ka/lage`, planen
 * 2026-12-13 uppgift 1.9) i backendens form. Läget i adressen: `?agent=pausad`,
 * `?agent=sakringen`, `?agent=manadstaket`, `?agent=av` eller `?agent=fel` (läget går inte
 * att läsa); utan värde tar agenten nya ärenden. `?agent=pausfel` låter pausen svara 503.
 * Månadens kostnad är summan av exemplens varv, 372 kr av 1 500 kr.
 */
type Agent = {
  pa: boolean;
  pausad: boolean;
  pausad_at: string | null;
  aterupptagen_at: string | null;
  sparr: string | null;
  sparr_at: string | null;
  manadens_kostnad_ore: number;
  tak_ore_manad: number;
  tak_ore_korning: number;
};
let AGENT: Agent | null = null;
function agent(lage: string | null): Agent {
  if (AGENT) return AGENT;
  const grund: Agent = {
    pa: lage !== "av",
    pausad: lage === "pausad",
    pausad_at: lage === "pausad" ? iso(2) : null,
    aterupptagen_at: null,
    sparr: lage === "sakringen" || lage === "manadstaket" ? lage : null,
    sparr_at: lage === "sakringen" || lage === "manadstaket" ? iso(1) : null,
    manadens_kostnad_ore: lage === "manadstaket" ? 152400 : 37200,
    tak_ore_manad: 150000,
    tak_ore_korning: 15000
  };
  return (AGENT = grund);
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const NYCKEL_SAKNAS = { error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false };

/** Svarar på felrapporternas vägar, och `null` för allt annat. */
export function svaraAdminFelrapporter(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  const arAgent = vag === "/api/admin/ka/lage" || vag === "/api/admin/ka/paus";
  if (!arAgent && vag !== "/api/admin/plattformsarenden" && !vag.startsWith("/api/admin/plattformsarenden/")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const sok = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
  const lage = sok.get("felrapporter");
  const tom = lage === "tom" || sok.get("admin") === "tom";
  const vanta = (svar: () => Response, ms = 300) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  if (arAgent) {
    const agentlage = sok.get("agent");
    if (vag === "/api/admin/ka/lage" && metod === "GET") {
      if (agentlage === "fel") return vanta(() => json(NYCKEL_SAKNAS, 503));
      return vanta(() => json(agent(agentlage)));
    }
    if (vag === "/api/admin/ka/paus" && metod === "POST") {
      return vanta(() => {
        if (agentlage === "pausfel") return json(NYCKEL_SAKNAS, 503);
        let kropp: { pausad?: unknown } = {};
        try {
          kropp = JSON.parse(typeof init?.body === "string" ? init.body : "{}");
        } catch {
          return json({ detail: "Ogiltig kropp." }, 422);
        }
        if (typeof kropp.pausad !== "boolean") return json({ detail: "pausad ska vara sant eller falskt." }, 422);
        const nu = new Date().toISOString();
        const fore = agent(agentlage);
        // Samma regler som backenden: återupptagandet nollställer säkringen, månadstaket står kvar.
        AGENT = kropp.pausad
          ? { ...fore, pausad: true, pausad_at: nu }
          : { ...fore, pausad: false, aterupptagen_at: nu, sparr: fore.sparr === "sakringen" ? null : fore.sparr, sparr_at: fore.sparr === "sakringen" ? null : fore.sparr_at };
        return json(AGENT);
      }, 500);
    }
    return vanta(() => json({ error: "Hittades inte." }, 404));
  }

  if (vag === "/api/admin/plattformsarenden") {
    if (metod !== "GET") return vanta(() => json({ error: "Hittades inte." }, 404));
    if (lage === "fel") return vanta(() => json(NYCKEL_SAKNAS, 503));
    return vanta(() => json({ arenden: tom ? [] : lista() }));
  }

  const bild = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/bild$/);
  if (bild && metod === "GET") {
    const x = lista().find((a) => a.id === decodeURIComponent(bild[1]));
    if (!x || !x.har_bild) return vanta(() => json({ detail: "Ärendet har ingen bild." }, 404));
    return vanta(() => json({ bild: BILD }), 500);
  }

  const status = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/status$/);
  if (status && metod === "POST") {
    return vanta(() => {
      if (lage === "sparfel") return json(NYCKEL_SAKNAS, 503);
      const x = lista().find((a) => a.id === decodeURIComponent(status[1]));
      if (!x) return json({ detail: "Ärendet finns inte." }, 404);
      let kropp: { status?: string; meddelande_till_kund?: string | null; testversion_url?: string | null } = {};
      try {
        kropp = JSON.parse(typeof init?.body === "string" ? init.body : "{}");
      } catch {
        return json({ detail: "Ogiltig kropp." }, 422);
      }
      const ny = String(kropp.status ?? "");
      const meddelande = (kropp.meddelande_till_kund ?? "").trim() || null;
      const tid = new Date().toISOString();
      if (x.demoforfragan || x.stoppat_utskick) {
        x.handelser = [
          ...x.handelser,
          { tid, typ: "status", status: ny, meddelande: meddelande ?? "Ingen kund får meddelandet: besökaren kontaktas på den e-postadress som står i ärendet.", synlig_for_kund: false, aktor: "plattformsadmin" }
        ];
      } else {
        if ((ny === "stangd" || ny === "behover_mer") && !meddelande) {
          return json({ detail: "Skriv ett meddelande till kunden när ärendet stängs eller behöver mer." }, 422);
        }
        x.handelser = [...x.handelser, { tid, typ: "status", status: ny, meddelande, synlig_for_kund: true, aktor: "plattformsadmin" }];
        if (ny === "i_main" || ny === "stangd") x.testversion_url = null;
        else if (kropp.testversion_url != null) x.testversion_url = kropp.testversion_url;
      }
      x.status = ny;
      x.updated_at = tid;
      x.vantar_pa_kund = ny === "behover_mer" || ny === "redo_att_testa";
      return json(x);
    }, 700);
  }
  const stopp = vag.match(/^\/api\/admin\/plattformsarenden\/([^/]+)\/ka\/stoppa$/);
  if (stopp && metod === "POST") {
    return vanta(() => {
      if (lage === "sparfel") return json(NYCKEL_SAKNAS, 503);
      const x = lista().find((a) => a.id === decodeURIComponent(stopp[1]));
      if (!x) return json({ detail: "Ärendet finns inte." }, 404);
      const varven = [...((x.ka_varv as Record<string, unknown>[] | undefined) ?? [])];
      const sista = varven[varven.length - 1];
      const slut = ["lost", "nytt_varv", "aterstalls", "aterstalld", "eskalerad", "stoppad", "utgangen"];
      if (sista && !slut.includes(String(sista.lage))) varven[varven.length - 1] = { ...sista, lage: "stoppad", updated_at: new Date().toISOString() };
      else varven.push(varv((Number(sista?.varv) || 0) + 1, "stoppad", 0, { gren: null, har_underlag: false }));
      x.ka_varv = varven;
      x.handelser = [...x.handelser, { tid: new Date().toISOString(), typ: "status", status: x.status, meddelande: "Den kodande agenten stoppades.", synlig_for_kund: false, aktor: "plattformsadmin" }];
      return json(x);
    }, 500);
  }
  return vanta(() => json({ error: "Hittades inte." }, 404));
}
