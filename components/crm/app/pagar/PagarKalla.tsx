"use client";

/**
 * Det som pågår just nu, delat av hela CRM:et (NYTT MÖNSTER, Antons beställning
 * 2026-12-03, docs/BESLUT.md): rutan i sidofältet (`Pagarkort`) och widgeten på
 * översikterna (`PagarWidget`) läser samma läge härifrån, så att de aldrig säger
 * två olika saker.
 *
 * Källorna, i prioritetsordning (lib/crm/pagar.ts):
 * 1. Överlämnade samtal där kunden väntar på en människa. Listan är den som redan
 *    hämtas (`GET /chattar`, kundtjanst/overlamnadeRaknare.ts): räknarens läsning vid start
 *    och varje minut när fliken syns, och medan Överlämnade är öppen vyns egen läsning var
 *    10:e sekund, som vyn lämnar in hel (`meddelaOverlamnadeLista`). Inget eget anrop.
 * 2. Iris-körningar: `GET /leads/korningar?limit=5`, samma ändpunkt som Körningar.
 *    En gång vid start och vid varje vybyte (som synkens läge), och var tredje sekund
 *    (Körningars takt) bara medan en körning pågår eller är köad och fliken syns. Efter
 *    serverfel eller nätfel i rad väntar den 6, 12, 24, 48 och sedan högst 60 sekunder;
 *    vid 401, 403 och 404 slutar den. På Körningar och körningens sida hämtar vyn själv:
 *    där läser rutan om högst var femtonde sekund när vyn säger att något rört sig, och
 *    direkt när vyn säger att en körning blivit klar.
 * 3. Synken: det delade synkläget (synklage.tsx), som ramen redan hämtar.
 *
 * Grindarna är navigeringens (lib/crm/navigering.ts: `narbar`): utan produkten
 * Support inga samtal, utan Leads inga körningar, utan tillägget Snajp CRM ingen synk.
 * Webbplatsbedömningen finns inte i någon av källorna.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useNotiser } from "@/components/crm/app/Notiser";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { foljOverlamnadeLista, overlamnadeLista } from "@/components/crm/app/kundtjanst/overlamnadeRaknare";
import { useSkrivratt, type Ton } from "@/components/crm/app/kit";
import { avslutar, klara, pagar as synkPagar, useSynklage } from "@/components/crm/app/synklage";
import { SYSTEMNAMN } from "@/lib/crm/api";
import { attRatta } from "@/lib/crm/felkoder";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { arbetar, korningsTyp, lage as korningslage, pagar as korningPagar, type KorningsRad } from "@/lib/crm/iris/korning";
import { kanalnamn, kundnamn, sorterade, vantar, type Chatt } from "@/lib/crm/overlamnade";
import {
  AVSLUTADE_NYCKEL,
  STANGD_NYCKEL,
  arStangd,
  avslutade,
  efterFel,
  lagringsnyckel,
  lasAvslutade,
  lasStangd,
  nastaPuls,
  ordna,
  pollasKorningar,
  senast as senastKlart,
  stangda,
  vantaTill,
  type Avslutat,
  type Pagande
} from "@/lib/crm/pagar";
import { useLocale } from "@/lib/i18n";

/** En post i rutan: läget ur lib/crm/pagar.ts och orden att visa det med. */
export type Pagarpost = Pagande & {
  /** Vad det är, kort: "Synk från HubSpot", "Iris letar leads". */
  vad: string;
  /** För vem eller vilken: kundens namn, körningens typ. Kan vara tom. */
  vem: string;
  /** Hur långt det kommit, i ord: "574 av 900 poster". Kan vara tom. */
  hur: string;
  /** Tiden som visas: när det började eller blev klart (ISO), eller null. */
  tidpunkt: string | null;
  href: string;
  /** Handlingen i widgeten: "Svara", "Se körningen". */
  handling: string;
  ton: Ton | "fara";
};

type Pagarlage = {
  /** Det som pågår eller just blev klart, i rutans ordning. */
  poster: Pagarpost[];
  aktuell: Pagarpost | null;
  ovriga: Pagarpost[];
  /** Hur många av posterna som pågår. */
  pagar: number;
  /** Det senaste som blev klart, hur länge sedan det än var (tomläget). */
  senast: Pagarpost | null;
  /** Allt som blivit klart, hur länge sedan det än var: widgetens tomläge väljer sitt slag ur det. */
  allaKlara: Pagarpost[];
  /** Körningarna som hämtades, nyast först, eller null (ingen Leads, eller inte hämtat än). */
  korningar: KorningsRad[] | null;
  /**
   * Ryms rutan under menyn (Pagarkort mäter det)? Annars står den som en rad i sidofältets
   * fot (PagarFotrad), så att det syns att något pågår även när menyn behöver hela höjden.
   */
  ryms: boolean;
  setRyms: (ryms: boolean) => void;
  /** Har den som tittar stängt rutan (minns i webbläsaren tills något nytt börjar pågå)? */
  stangd: boolean;
  stang: () => void;
  oppna: () => void;
};

const TOMT: Pagarlage = { poster: [], aktuell: null, ovriga: [], pagar: 0, senast: null, allaKlara: [], korningar: null, ryms: true, setRyms: () => undefined, stangd: false, stang: () => undefined, oppna: () => undefined };
const Kontext = createContext<Pagarlage>(TOMT);

/** Läget. Utanför ramen (tester, vyer utan skal): inget pågår. */
export const usePagar = () => useContext(Kontext);

/** Rutan behöver bara de senaste: det som pågår står alltid överst i liggaren. */
const GRANS = 5;
/** Avsändaren på körningshändelserna, så att rutan inte läser om på sin egen signal. */
const KALLA = "crm-pagar";

const ms = (iso: string | null | undefined): number | null => {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : null;
};

/** Iris-körningarna, hämtade sparsamt: se filens början. */
function useKorningar(pa: boolean, bas: string): KorningsRad[] | null {
  const vag = usePathname() ?? "";
  const [rader, setRader] = useState<KorningsRad[] | null>(null);
  const nr = useRef(0);
  const stoppad = useRef(false);
  const felIRad = useRef(0);
  const senast = useRef<number | null>(null);
  const vantande = useRef(0);
  const sett = useRef<Map<string, boolean>>(new Map());
  // På Körningar och körningens sida hämtar vyn själv och säger till när en körning blivit klar.
  const egenVy = vag === `${bas}/iris/korningar` || vag.startsWith(`${bas}/iris/korningar/`);
  const egenVyRef = useRef(egenVy);
  egenVyRef.current = egenVy;

  const hamta = useCallback(async () => {
    if (!pa || stoppad.current) return;
    const mitt = ++nr.current;
    senast.current = Date.now();
    try {
      const s = await irisAnrop<{ korningar?: KorningsRad[] }>(`/leads/korningar?limit=${GRANS}`);
      if (mitt !== nr.current) return;
      felIRad.current = 0;
      const nya = s?.korningar ?? [];
      // En körning som arbetade förra gången och inte gör det nu är klar: översikterna och listorna läser om.
      // På Körningar-sidorna säger vyn det själv, så att signalen bara går en gång.
      const blevKlar = nya.some((r) => sett.current.get(r.job_id) === true && !arbetar(r));
      sett.current = new Map(nya.map((r) => [r.job_id, arbetar(r)]));
      if (blevKlar && !egenVyRef.current) window.dispatchEvent(new CustomEvent("snipra:leads-korning-klar", { detail: KALLA }));
      setRader(nya);
    } catch (e) {
      if (mitt !== nr.current) return;
      // 401, 403 och 404: arbetsytan når inte körningarna, sluta fråga. Serverfel och nätfel: vänta allt längre.
      if (efterFel((e as { status?: number })?.status) === "stopp") stoppad.current = true;
      else felIRad.current += 1;
      setRader((forr) => forr ?? []);
    }
  }, [pa]);

  /** En hämtning nu, utom på Körningar-sidorna: där högst var femtonde sekund. */
  const begar = useCallback(() => {
    if (!egenVyRef.current) {
      void hamta();
      return;
    }
    if (vantande.current) return;
    const d = vantaTill(senast.current, Date.now());
    if (d === 0) {
      void hamta();
      return;
    }
    vantande.current = window.setTimeout(() => {
      vantande.current = 0;
      void hamta();
    }, d);
  }, [hamta]);
  useEffect(
    () => () => {
      window.clearTimeout(vantande.current);
      vantande.current = 0;
    },
    []
  );

  // Vid start och vid varje vybyte, som synkens läge: en körning som startats någon annanstans syns direkt.
  useEffect(() => {
    begar();
  }, [begar, vag]);

  // Medan en körning står i ett läge rutan visar (pågår eller köad; inte pausad eller vilande): nästa
  // hämtning först när förra svarat, och inte när fliken är dold. Efter fel i rad väntar den allt längre
  // (nastaPuls: 3, 6, 12, 24, 48, sedan 60 s). Inte på Körningar-sidorna, där vyn hämtar själv.
  const visas = pa && pollasKorningar((rader ?? []).map(korningslage));
  useEffect(() => {
    if (!visas || egenVy) return;
    let aktiv = true;
    let timer = 0;
    const varv = async () => {
      if (stoppad.current) return;
      if (document.visibilityState === "visible") await hamta();
      if (aktiv && !stoppad.current) timer = window.setTimeout(() => void varv(), nastaPuls(felIRad.current));
    };
    timer = window.setTimeout(() => void varv(), nastaPuls(felIRad.current));
    return () => {
      aktiv = false;
      window.clearTimeout(timer);
    };
  }, [visas, egenVy, hamta]);

  // Körningar och körningens sida säger när något rört sig (läses om högst var femtonde sekund) eller
  // blivit klart (läses om direkt: det händer en gång per körning).
  useEffect(() => {
    if (!pa) return;
    const steg = (e: Event) => {
      if ((e as CustomEvent).detail !== KALLA) begar();
    };
    const klar = (e: Event) => {
      if ((e as CustomEvent).detail !== KALLA) void hamta();
    };
    window.addEventListener("snipra:leads-korning-steg", steg);
    window.addEventListener("snipra:leads-korning-klar", klar);
    return () => {
      window.removeEventListener("snipra:leads-korning-steg", steg);
      window.removeEventListener("snipra:leads-korning-klar", klar);
    };
  }, [pa, hamta, begar]);

  return pa ? rader : null;
}

/**
 * De överlämnade samtalen där kunden väntar, ur räknarens lista, och de som nyss
 * slutat vänta. Bara id och tid sparas (i flikens lagring, under en nyckel per arbetsyta
 * och vy), aldrig ett namn. Minnen från en annan arbetsyta i samma flik tas bort.
 */
function useSamtal(pa: boolean, nyckel: string): { vantande: Chatt[]; slutade: (Avslutat & { namn: string | null })[] } {
  const { overlamnade: antal } = useNotiser();
  const [lista, setLista] = useState<Chatt[] | null>(null);
  const [minne, setMinne] = useState<Avslutat[]>([]);
  const namn = useRef<Map<string, string>>(new Map());
  const forr = useRef<string[] | null>(null);

  useEffect(() => {
    try {
      const lagring = window.sessionStorage;
      for (let i = lagring.length - 1; i >= 0; i--) {
        const k = lagring.key(i);
        if (k && k !== nyckel && (k === AVSLUTADE_NYCKEL || k.startsWith(`${AVSLUTADE_NYCKEL}:`))) lagring.removeItem(k);
      }
      setMinne(lasAvslutade(lagring.getItem(nyckel)));
    } catch {
      /* utan lagring står utfallet kvar tills sidan laddas om */
    }
  }, [nyckel]);

  useEffect(() => {
    if (!pa) return;
    setLista(overlamnadeLista());
    return foljOverlamnadeLista(() => setLista(overlamnadeLista()));
  }, [pa]);

  // Listan och talet kommer ur samma läsning (räknarens, eller vyns medan Överlämnade är öppen). Talet är en
  // sista spärr: faller en läsning nollar räknaren talet, och då står inget gammalt samtal som väntande.
  const vantande = useMemo(() => (pa && lista ? sorterade(lista).filter(vantar).slice(0, antal) : []), [pa, lista, antal]);

  // Bara när listan själv lästs om: ett samtal som väntade och inte gör det nu har slutat vänta.
  useEffect(() => {
    if (!pa || !lista) return;
    const nu = sorterade(lista).filter(vantar);
    for (const c of lista) namn.current.set(c.customer_id, c.customer_name ?? "");
    const ids = nu.map((c) => c.customer_id);
    if (forr.current) {
      const tidigare = forr.current;
      setMinne((m) => {
        const nytt = avslutade(tidigare, ids, m, Date.now());
        try {
          window.sessionStorage.setItem(nyckel, JSON.stringify(nytt));
        } catch {
          /* inget att spara i */
        }
        return nytt;
      });
    }
    forr.current = ids;
  }, [pa, lista, nyckel]);

  const slutade = useMemo(() => (pa ? minne.map((m) => ({ ...m, namn: namn.current.get(m.id) || null })) : []), [pa, minne]);
  return { vantande, slutade };
}

export function PagarKalla({
  bas,
  samtal,
  korningar: korningarPa,
  children
}: Readonly<{
  bas: string;
  /** Arbetsytan har produkten Support och räknaren är på (Notiser.tsx). */
  samtal: boolean;
  /** Arbetsytan har produkten Leads. */
  korningar: boolean;
  children: React.ReactNode;
}>) {
  const { text, locale } = useLocale();
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);
  const skriv = useSkrivratt();
  const { korningar: synkar, anslutningar } = useSynklage();
  const irisrader = useKorningar(korningarPa, bas);
  // Lagringen per arbetsyta och vy (INV-SEC-014:s identitet): Byt kund och en annan inloggning ser aldrig den förras.
  const { identitet } = useDashboard();
  const samtalsnyckel = lagringsnyckel(AVSLUTADE_NYCKEL, identitet);
  const stangdnyckel = lagringsnyckel(STANGD_NYCKEL, identitet);
  const { vantande, slutade } = useSamtal(samtal, samtalsnyckel);

  // Ett utfall står kvar en stund: klockan går så att det försvinner av sig självt, utan någon hämtning.
  const [nu, setNu] = useState(() => Date.now());
  const [ryms, setRyms] = useState(true);
  useEffect(() => {
    const t = window.setInterval(() => setNu(Date.now()), 30_000);
    return () => window.clearInterval(t);
  }, []);

  const alla = useMemo<Pagarpost[]>(() => {
    const ut: Pagarpost[] = [];

    // 1. Samtalen.
    for (const c of vantande) {
      const kanal = kanalnamn(c.channel);
      ut.push({
        id: `samtal:${c.customer_id}`,
        slag: "samtal",
        lage: "pagar",
        tid: ms(c.overlamnad_at ?? c.updated_at),
        forlopp: null,
        vad: text({ sv: "Samtal väntar på svar", en: "Conversation waiting for a reply" }),
        vem: text(kundnamn(c.customer_name)),
        hur: kanal ? text(kanal) : text({ sv: "Webbchatten", en: "Web chat" }),
        tidpunkt: c.overlamnad_at ?? c.updated_at ?? null,
        href: `${bas}/kundtjanst/overlamnade?samtal=${encodeURIComponent(c.customer_id)}`,
        handling: skriv.far ? text({ sv: "Svara", en: "Reply" }) : text({ sv: "Öppna samtalet", en: "Open the conversation" }),
        ton: "ockra"
      });
    }
    for (const s of slutade) {
      ut.push({
        id: `samtal:${s.id}`,
        slag: "samtal",
        lage: "klart",
        tid: s.tid,
        forlopp: null,
        vad: text({ sv: "Samtalet är tillbaka hos supportagenten", en: "The conversation is back with the support agent" }),
        vem: s.namn ? text(kundnamn(s.namn)) : "",
        hur: "",
        tidpunkt: new Date(s.tid).toISOString(),
        href: `${bas}/kundtjanst/overlamnade`,
        handling: text({ sv: "Öppna Överlämnade", en: "Open Handed over" }),
        ton: "mossa"
      });
    }

    // 2. Iris-körningarna: de som arbetar eller väntar på tur, och de som blivit klara.
    for (const r of irisrader ?? []) {
      const l = korningslage(r);
      const k = r.korning;
      const typ = `${text(korningsTyp(r))}${r.is_test ? text({ sv: ", test", en: ", test" }) : ""}`;
      const href = `${bas}/iris/korningar/${encodeURIComponent(r.job_id)}`;
      const leads = k?.mal ? text({ sv: `${tal(k.levererade)} av ${tal(k.mal)} leads`, en: `${tal(k.levererade)} of ${tal(k.mal)} leads` }) : "";
      if (korningPagar(r)) {
        // En pausad, vilande eller avbruten körning arbetar inte: den hör hemma i Körningar, inte här.
        if (l !== "pagar" && l !== "koad") continue;
        ut.push({
          id: `korning:${r.job_id}`,
          slag: "korning",
          lage: "pagar",
          tid: ms(r.created_at),
          forlopp: l === "pagar" && k?.mal ? { klara: k.levererade, totalt: k.mal } : null,
          vad: l === "koad" ? text({ sv: "Körningen väntar på tur", en: "The run is waiting its turn" }) : text({ sv: "Iris letar leads", en: "Iris is finding leads" }),
          vem: typ,
          hur: l === "koad" ? text({ sv: "Börjar strax", en: "Starts shortly" }) : leads || text({ sv: "Letar bolag som matchar målgruppen", en: "Looking for companies that match the target group" }),
          tidpunkt: r.created_at,
          href,
          handling: text({ sv: "Se körningen", en: "See the run" }),
          ton: "ockra"
        });
        continue;
      }
      const slut = r.completed_at ?? r.updated_at;
      if (!slut) continue;
      const fel = l === "fel" || l === "stannade";
      ut.push({
        id: `korning:${r.job_id}`,
        slag: "korning",
        lage: fel ? "fel" : "klart",
        tid: ms(slut),
        forlopp: k?.mal ? { klara: k.levererade, totalt: k.mal } : null,
        vad:
          l === "fel"
            ? text({ sv: "Körningen misslyckades", en: "The run failed" })
            : l === "stannade"
              ? text({ sv: "Körningen stannade utan leads", en: "The run stalled without leads" })
              : text({ sv: "Körningen är klar", en: "The run is done" }),
        vem: typ,
        hur: leads,
        tidpunkt: slut,
        href,
        handling: text({ sv: "Se körningen", en: "See the run" }),
        ton: fel ? "fara" : "mossa"
      });
    }

    // 3. Synken: den senaste körningen, och en till som går om den inte är den senaste.
    const synkposter = (synkar ?? []).filter((k, i) => i === 0 || synkPagar(k));
    for (const k of synkposter) {
      const anslutning = k.connection_id ? anslutningar[k.connection_id] : undefined;
      const system = anslutning ? (SYSTEMNAMN[anslutning.system] ?? anslutning.name) : null;
      const href = `${bas}/synk?korning=${encodeURIComponent(k.id)}`;
      const handling = text({ sv: "Se synken", en: "See the sync" });
      if (synkPagar(k)) {
        const matbar = k.status !== "queued" && k.counts.total > 0 && !avslutar(k);
        ut.push({
          id: `synk:${k.id}`,
          slag: "synk",
          lage: "pagar",
          tid: ms(k.created_at),
          forlopp: matbar ? { klara: klara(k), totalt: k.counts.total } : null,
          vad: system ? text({ sv: `Synk från ${system}`, en: `Sync from ${system}` }) : text({ sv: "Synken", en: "The sync" }),
          vem: "",
          hur: avslutar(k)
            ? text({ sv: "Avslutar", en: "Finishing" })
            : k.status === "queued" || k.counts.total === 0
              ? text({ sv: "Synkar nu", en: "Syncing now" })
              : text({ sv: `${tal(klara(k))} av ${tal(k.counts.total)} poster`, en: `${tal(klara(k))} of ${tal(k.counts.total)} records` }),
          tidpunkt: k.created_at,
          href,
          handling,
          ton: "ockra"
        });
        continue;
      }
      const slut = k.completed_at ?? k.created_at;
      if (!slut) continue;
      const fel = k.status === "failed";
      const rattas = fel ? 0 : attRatta(k);
      ut.push({
        id: `synk:${k.id}`,
        slag: "synk",
        lage: fel ? "fel" : "klart",
        tid: ms(slut),
        forlopp: !fel && k.counts.total > 0 ? { klara: klara(k), totalt: k.counts.total } : null,
        vad: fel
          ? system
            ? text({ sv: `Synken från ${system} misslyckades`, en: `The sync from ${system} failed` })
            : text({ sv: "Synken misslyckades", en: "The sync failed" })
          : system
            ? text({ sv: `Synken från ${system} är klar`, en: `The sync from ${system} is done` })
            : text({ sv: "Synken är klar", en: "The sync is done" }),
        vem: "",
        hur: fel
          ? ""
          : rattas > 0
            ? rattas === 1
              ? text({ sv: "1 post att rätta", en: "1 record to fix" })
              : text({ sv: `${tal(rattas)} poster att rätta`, en: `${tal(rattas)} records to fix` })
            : k.counts.total === 1
              ? text({ sv: "1 post", en: "1 record" })
              : text({ sv: `${tal(k.counts.total)} poster`, en: `${tal(k.counts.total)} records` }),
        tidpunkt: slut,
        href,
        handling,
        ton: fel ? "fara" : rattas > 0 ? "ockra" : "mossa"
      });
    }
    return ut;
  }, [vantande, slutade, irisrader, synkar, anslutningar, bas, skriv.far, tal, text]);

  // Den stängda rutan: id:na på det som pågick när den stängdes, i webbläsarens lagring.
  const [sparat, setSparat] = useState<string[] | null>(null);
  useEffect(() => {
    try {
      setSparat(lasStangd(window.localStorage.getItem(stangdnyckel)));
    } catch {
      /* privat fönster: rutan är öppen */
    }
  }, [stangdnyckel]);
  const stangd = arStangd(sparat, alla);
  // Något nytt har börjat pågå sedan rutan stängdes: den visas igen, och valet glöms.
  useEffect(() => {
    if (sparat == null || stangd) return;
    setSparat(null);
    try {
      window.localStorage.removeItem(stangdnyckel);
    } catch {
      /* inget att glömma i */
    }
  }, [sparat, stangd, stangdnyckel]);
  const stang = useCallback(() => {
    const ids = stangda(alla);
    setSparat(ids);
    try {
      window.localStorage.setItem(stangdnyckel, JSON.stringify(ids));
    } catch {
      /* utan lagring är rutan stängd tills sidan laddas om */
    }
  }, [alla, stangdnyckel]);
  const oppna = useCallback(() => {
    setSparat(null);
    try {
      window.localStorage.removeItem(stangdnyckel);
    } catch {
      /* inget att glömma i */
    }
  }, [stangdnyckel]);

  const varde = useMemo<Pagarlage>(() => {
    const { aktuell, ovriga, pagar } = ordna(alla, nu);
    return {
      poster: aktuell ? [aktuell, ...ovriga] : [],
      aktuell,
      ovriga,
      pagar,
      senast: senastKlart(alla),
      allaKlara: alla.filter((p) => p.lage !== "pagar"),
      korningar: irisrader,
      ryms,
      setRyms,
      stangd,
      stang,
      oppna
    };
  }, [alla, nu, irisrader, ryms, stangd, stang, oppna]);

  return <Kontext.Provider value={varde}>{children}</Kontext.Provider>;
}
