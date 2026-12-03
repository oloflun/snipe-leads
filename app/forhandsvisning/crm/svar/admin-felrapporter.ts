/**
 * Förhandsvisningens svar för felrapporterna och demoförfrågningarna på Admin-översikten
 * (`/forhandsvisning/crm/admin`), i adminproxyns och backendens form
 * (snajp-support/app/api/admin_plattformsarenden.py, plattformsarenden.py:adminvy):
 *
 * - `GET /api/admin/plattformsarenden` → `{ arenden }`
 * - `GET /api/admin/plattformsarenden/{id}/bild` → `{ bild }`, 404 utan bild
 * - `POST /api/admin/plattformsarenden/{id}/status` → hela ärendet med den nya händelsen.
 *   Samma regler som backenden: 422 utan meddelande för Stäng och Fråga kunden (utom för en
 *   demoförfrågan, som får en intern händelse), och testversionen töms vid Ute och Stängd.
 *
 * Lägen i adressen: `?felrapporter=tom` (inga ärenden), `?felrapporter=fel` (listan svarar
 * 503, som när master-nyckeln saknas), `?felrapporter=sparfel` (lägesbytet svarar 503).
 * `?admin=tom` tömmer också listan, som resten av översikten.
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
    handelser
  };
}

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
    handelser: handelser ?? [{ tid: iso(timmar), typ: "demoforfragan", status: "mottagen", meddelande: null, synlig_for_kund: false, aktor: "system" }]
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

let ARENDEN: Arende[] | null = null;
const lista = () => (ARENDEN ??= startlista());

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const NYCKEL_SAKNAS = { error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false };

/** Svarar på felrapporternas vägar, och `null` för allt annat. */
export function svaraAdminFelrapporter(url: URL, init?: RequestInit): Promise<Response> | null {
  const vag = url.pathname;
  if (vag !== "/api/admin/plattformsarenden" && !vag.startsWith("/api/admin/plattformsarenden/")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const sok = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
  const lage = sok.get("felrapporter");
  const tom = lage === "tom" || sok.get("admin") === "tom";
  const vanta = (svar: () => Response, ms = 300) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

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
      if (x.demoforfragan) {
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
  return vanta(() => json({ error: "Hittades inte." }, 404));
}
