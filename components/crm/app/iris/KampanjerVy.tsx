"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CalendarClock, CircleCheck, CircleSlash, FilePen, Hash, Megaphone, MessageSquareReply, Plus, SearchX, Send, Tag, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useToast } from "@astryxdesign/core/Toast";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { ErbjudandenSida } from "@/components/crm/app/iris/Erbjudanden";
import { Kolumnrubrik, Objektikon, Postchip, Prick, Tabellskelett, Vyval, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Kravlankar, useKravlank } from "@/components/crm/app/Kravlankar";
import { unikaKravlankar, type Kravlank, type Kravsvar } from "@/lib/crm/beredskap";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { TIDSZON } from "@/components/crm/app/Tradvy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { IrisFel, meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import {
  HOPPSKAL,
  KAMPANJSTATUS,
  foljKampanjutskick,
  hamtaKampanj,
  hamtaKampanjer,
  postlage,
  skapaKampanj,
  startaKampanjutskick,
  type Kampanj,
  type Kampanjdetalj,
  type Kampanjsvar,
  type Utskicksforlopp
} from "@/lib/crm/iris/kampanjer";
import { useLocale, type Localized } from "@/lib/i18n";
import { taligHamtning } from "@/lib/leads/pollning";

/** Sidans två vyer, i adressen som `?vy=` (Kampanjer = ingen parameter). */
export type Kampanjvy = "kampanjer" | "erbjudanden";
const VYNAMN: Record<Kampanjvy, Localized> = {
  kampanjer: { sv: "Kampanjer", en: "Campaigns" },
  erbjudanden: { sv: "Erbjudanden", en: "Offers" }
};

/** Kampanjernas förlopp hämtas om så här ofta medan någon köar utkast eller ett utskick går (LU-161, som dagens vy). */
const POLL_MS = 4000;
const KALLA = "crm-iris-kampanjer";
/** Förloppets region i kampanjens panel: fokus landar där när bekräftelsen stängs. */
const FORLOPP_ID = "crm-kampanj-forlopp";

const OKANT_FEL: Localized = { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." };
/** Felet på ett språk. Ett Error med "svenska / english" (dagens lib/leads) delas vid snedstrecket. */
function felLokal(e: unknown): Localized {
  if (e instanceof CrmFel) return e.text;
  if (e instanceof Error && e.message) {
    const [sv, en] = e.message.split(" / ");
    return { sv, en: en ?? sv };
  }
  return OKANT_FEL;
}
const felText = (e: unknown, text: (v: Localized) => string) => text(felLokal(e));

/**
 * Ett utskick per kampanj, i localStorage (alla flikar ser det): `jobb` medan det
 * pågår, sedan utfallet med de stoppade bolagen och skälen tills någon stänger
 * det. Lagringen kan vara blockerad: då syns förloppet bara i fliken som startade.
 */
type Utskicksminne = {
  jobb?: string;
  namn?: string;
  skickade?: number;
  vantar?: number;
  /** `krav` sparas som backenden gav det: länken räknas när utfallet ritas, för den som tittar då. */
  stoppade?: { company_name: string | null; skal: string | null; krav?: Kravsvar | null }[];
  fel?: Localized;
  klart?: string;
};
const MINNE = "snajp:crm:kampanjutskick:";
function lasMinnen(): Record<string, Utskicksminne> {
  const ut: Record<string, Utskicksminne> = {};
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const nyckel = window.localStorage.key(i);
      if (!nyckel?.startsWith(MINNE)) continue;
      const varde = JSON.parse(window.localStorage.getItem(nyckel) ?? "null") as Utskicksminne | null;
      if (varde && typeof varde === "object") ut[nyckel.slice(MINNE.length)] = varde;
    }
  } catch {
    // Blockerad eller trasig lagring: inget minne.
  }
  return ut;
}
function skrivMinne(kampanjId: string, minne: Utskicksminne | null) {
  try {
    if (minne) window.localStorage.setItem(`${MINNE}${kampanjId}`, JSON.stringify(minne));
    else window.localStorage.removeItem(`${MINNE}${kampanjId}`);
  } catch {
    // Blockerad lagring: förloppet och utfallet syns ändå i den här fliken.
  }
}
function utan<T>(post: Record<string, T>, nyckel: string): Record<string, T> {
  if (!(nyckel in post)) return post;
  const kopia = { ...post };
  delete kopia[nyckel];
  return kopia;
}

/** Sätter eller tar bort parametrar i adressen utan att ladda om. */
function skrivAdress(andra: Record<string, string | null>) {
  const q = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(andra)) {
    if (v) q.set(k, v);
    else q.delete(k);
  }
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/** Det kampanjen hoppade över, i klartext ("3 ingen mejladress, 1 har redan ett utkast som väntar"), översatt där skälet är känt. */
const hoppadeText = (hoppade: Record<string, number> | undefined, tal: (n: number) => string, text: (v: Localized) => string) =>
  Object.entries(hoppade ?? {})
    .map(([skal, n]) => `${tal(n)} ${HOPPSKAL[skal] ? text(HOPPSKAL[skal]) : skal}`)
    .join(", ");

/**
 * Iris › Kampanjer (steg 4.10, LU-160 till LU-162): massutskick till en lista
 * kunden redan har, och vyn Erbjudanden (`?vy=erbjudanden`, `Erbjudanden.tsx`).
 * Beteendet följer dagens `components/leads/Kampanjer.tsx`; formen är
 * verktygslådans: sidhuvud med Ny kampanj, vyrad, tabell (rader på telefon),
 * räknefot, kampanjens panel (`?kampanj=<id>`) och dialogen i BolagFormulars form.
 *
 * - Förloppet ("Köar utkast 12 av 40") räknas ur databasen och hämtas om var
 *   4:e sekund medan någon köar; det står kvar efter en omladdning.
 * - Godkänn och skicka går genom `Bekraftelse` och ett serverjobb med förlopp
 *   ("Skickar 3 av 10"), ett per kampanj så att två kan gå samtidigt. Jobbet och
 *   sedan utfallet minns sig per kampanj i localStorage: förloppet syns i en annan
 *   flik och efter en omladdning, och utfallet med de stoppade bolagen och skälen
 *   står kvar tills det stängs. Varje jobb följs en gång (ref per jobb-id), och
 *   följningen avbryts när vyn lämnas.
 *
 * Kundbesök: skapa en kampanj ändrar kundens riktiga utkastkö och har inget
 * testläge (KampanjRequest vägrar okända fält, så proxyns `is_test` ger 422),
 * och utskicket skickar på riktigt. Båda är stängda under ett kundbesök och i läsrollen.
 */
export function KampanjerVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const params = useSearchParams();
  const visa = useToast();
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);
  const skriv = useSkrivratt();
  const skickaRatt = useSkrivratt("skicka");
  const { impersonation, arLasare } = useDashboard();
  // Kampanjen har inget provmejl: under ett kundbesök säger förklaringen bara att inget skickas.
  const skicka: Skrivratt =
    impersonation && !arLasare
      ? {
          far: false,
          skal: text({
            sv: "Du tittar som kunden. Under ett kundbesök skickas inget mejl och kundens utkast ändras inte.",
            en: "You are viewing as the customer. During a customer visit no email is sent and the customer's drafts do not change."
          })
        }
      : skickaRatt;

  // ---- Vyn i adressen -------------------------------------------------------------------
  const adressensVy = params?.get("vy") === "erbjudanden" ? "erbjudanden" : "kampanjer";
  const [vy, setVyState] = useState<Kampanjvy>(adressensVy);
  useEffect(() => setVyState(adressensVy), [adressensVy]);
  const setVy = (v: Kampanjvy) => {
    setVyState(v);
    skrivAdress({ vy: v === "kampanjer" ? null : v, kampanj: null, erbjudande: null });
  };

  // ---- Kampanjerna --------------------------------------------------------------------------
  const [data, setData] = useState<Kampanjsvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [pollfel, setPollfel] = useState<unknown>(null);
  const nr = useRef(0);
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const svar = await hamtaKampanjer();
      if (mitt === nr.current) {
        setData(svar);
        setFel(null);
      }
      return svar;
    } catch (e) {
      if (mitt === nr.current) setFel(e);
      return null;
    }
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const pagarNagot = (data?.kampanjer ?? []).some((k) => k.status === "pagar");
  // Kampanjernas tal (skickade, att granska) följer också med medan ett utskick är känt.
  const [utskick, setUtskick] = useState<Record<string, Utskicksforlopp | null>>({});
  const pollar = pagarNagot || Object.keys(utskick).length > 0;
  useEffect(() => {
    if (!pollar) return;
    const tyst = taligHamtning(hamtaKampanjer);
    let vantar = false;
    const id = window.setInterval(() => {
      if (document.hidden || vantar) return;
      vantar = true;
      const mitt = ++nr.current;
      tyst()
        .then(
          (s) => {
            if (s && mitt === nr.current) {
              setData(s);
              setPollfel(null);
            }
          },
          (e) => {
            if (mitt === nr.current) setPollfel(e);
          }
        )
        .finally(() => {
          vantar = false;
        });
    }, POLL_MS);
    return () => window.clearInterval(id);
  }, [pollar]);

  // ---- Besked ---------------------------------------------------------------------------------
  const [besked, setBesked] = useState<{ text: string; fel: boolean; orsaker?: string[]; lankar?: Kravlank[] } | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  // Kravet bakom ett stopp (mejlvalet, företagsnamnet) blir en länk till fältet, eller beskedet att en admin behöver välja.
  const kravlankFor = useKravlank(bas);
  const sag = useCallback(
    (b: { text: string; fel: boolean; orsaker?: string[]; lankar?: Kravlank[] }) => {
      setBesked(b);
      setStatusbesked(b.text);
      if (!b.fel) visa({ body: b.text, uniqueID: "iris-kampanjer" });
    },
    [visa]
  );

  // En kampanj som köat klart, eller föll, sägs upp i statusregionen.
  const forra = useRef<Map<string, string> | null>(null);
  useEffect(() => {
    if (!data) return;
    const f = forra.current;
    forra.current = new Map(data.kampanjer.map((k) => [k.id, k.status]));
    if (!f) return;
    const nya = data.kampanjer
      .filter((k) => f.get(k.id) === "pagar" && k.status !== "pagar")
      .map((k) => (k.status === "klar" ? text({ sv: `Kampanjen ${k.namn} har köat sina utkast.`, en: `The campaign ${k.namn} has queued its drafts.` }) : text({ sv: `Kampanjen ${k.namn} stannade.`, en: `The campaign ${k.namn} stopped.` })));
    if (nya.length) setStatusbesked(nya.join(" "));
  }, [data, text]);

  // ---- Sök och sortering -----------------------------------------------------------------------
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLocaleLowerCase(sprak));
  const [ordning, setOrdning] = useState<"nyast" | "namn">("nyast");
  const visade = useMemo(() => {
    const urval = (data?.kampanjer ?? []).filter(
      (k) => !sokord || [k.namn, k.amne, k.kalla.namn].some((s) => (s ?? "").toLocaleLowerCase(sprak).includes(sokord))
    );
    return [...urval].sort((a, b) => (ordning === "namn" ? a.namn.localeCompare(b.namn, "sv") : (b.skapad ?? "").localeCompare(a.skapad ?? "")));
  }, [data, sokord, ordning, sprak]);

  // ---- Panelen (?kampanj=) ------------------------------------------------------------------------
  const [oppenId, setOppenId] = useState<string | null>(params?.get("kampanj") ?? null);
  useEffect(() => {
    const p = params?.get("kampanj") ?? null;
    if (p) setOppenId(p);
  }, [params]);
  const oppna = (k: Kampanj) => {
    setOppenId(k.id);
    skrivAdress({ kampanj: k.id });
  };
  const stang = () => {
    setOppenId(null);
    setPanelstopp(null);
    skrivAdress({ kampanj: null });
  };
  // Ett stopp när utskicket startas från panelen står i panelens fot, där knappen
  // trycktes, inte i listan bakom panelen (bildfynd B4, granskningen av P2).
  const [panelstopp, setPanelstopp] = useState<Panelstopp | null>(null);

  // ---- Ny kampanj --------------------------------------------------------------------------------
  const [ny, setNy] = useState(false);
  useEffect(() => {
    if (params?.get("ny") === "1") {
      setNy(true);
      skrivAdress({ ny: null });
    }
  }, [params]);

  // ---- Godkänn och skicka (LU-162) ---------------------------------------------------------------
  const [bekrafta, setBekrafta] = useState<Kampanjdetalj | null>(null);
  const [utfall, setUtfall] = useState<Record<string, Utskicksminne>>({});
  // Ett jobb följs en gång, var vyn än monteras om (språkbyte, återbesök): nyckeln är jobbets id.
  const foljer = useRef(new Map<string, AbortController>());
  const folj = useCallback(
    (kampanjId: string, jobb: string, namn?: string) => {
      if (foljer.current.has(jobb)) return;
      const styrning = new AbortController();
      foljer.current.set(jobb, styrning);
      setUtskick((u) => ({ ...u, [kampanjId]: u[kampanjId] ?? null }));
      void foljKampanjutskick(jobb, (f) => setUtskick((u) => ({ ...u, [kampanjId]: f })), styrning.signal)
        .then(
          (r): Utskicksminne | null => (r ? { namn, skickade: r.skickade, vantar: r.vantar_pa_fonstret, stoppade: r.stoppade } : null),
          (e): Utskicksminne | null => (styrning.signal.aborted ? null : { namn, fel: felLokal(e) })
        )
        .then((res) => {
          if (styrning.signal.aborted || !res) return;
          const minne = { ...res, klart: new Date().toISOString() };
          skrivMinne(kampanjId, minne);
          setUtfall((u) => ({ ...u, [kampanjId]: minne }));
          meddelaLeadsUppdaterade(KALLA);
        })
        .finally(() => {
          if (foljer.current.get(jobb) === styrning) foljer.current.delete(jobb);
          if (styrning.signal.aborted) return;
          setUtskick((u) => utan(u, kampanjId));
          void hamta();
        });
    },
    [hamta]
  );
  // Utskicken i minnet följs vidare, också de som startats i en annan flik (händelsen storage).
  useEffect(() => {
    const las = () => {
      const minnen = lasMinnen();
      setUtfall(Object.fromEntries(Object.entries(minnen).filter(([, m]) => !m.jobb)));
      for (const [id, m] of Object.entries(minnen)) if (m.jobb) folj(id, m.jobb, m.namn);
    };
    las();
    const vidAndring = (e: StorageEvent) => {
      if (!e.key || e.key.startsWith(MINNE)) las();
    };
    window.addEventListener("storage", vidAndring);
    const pagaende = foljer.current;
    return () => {
      window.removeEventListener("storage", vidAndring);
      for (const styrning of pagaende.values()) styrning.abort();
      pagaende.clear();
    };
  }, [folj]);
  const stangUtfall = (kampanjId: string) => {
    skrivMinne(kampanjId, null);
    setUtfall((u) => utan(u, kampanjId));
  };

  async function oppnaSkicka(id: string) {
    try {
      setBekrafta(await hamtaKampanj(id));
    } catch (e) {
      sag({ fel: true, text: felText(e, text) });
    }
  }
  async function skickaKampanjen() {
    if (!bekrafta || !skicka.far || bekrafta.id in utskick) return;
    const { id, namn } = bekrafta;
    setBekrafta(null);
    setUtskick((u) => ({ ...u, [id]: null }));
    setPanelstopp(null);
    stangUtfall(id);
    // Knappen som öppnade bekräftelsen är upptagen nu: fokus till förloppet i panelen.
    window.setTimeout(() => document.getElementById(FORLOPP_ID)?.focus({ preventScroll: true }), 60);
    try {
      const { job_id } = await startaKampanjutskick(id);
      skrivMinne(id, { jobb: job_id, namn });
      folj(id, job_id, namn);
    } catch (e) {
      setUtskick((u) => utan(u, id));
      // Stoppat före start (409 `krav`: mejlvalet är inte gjort): kravet följer med felet.
      stoppIPanel(id, { text: felText(e, text), lankar: unikaKravlankar([kravlankFor(e instanceof IrisFel ? e.krav : null)]) });
    }
  }
  // Panelen är öppen för kampanjen: stoppet står där. Annars i listan, som förut.
  function stoppIPanel(id: string, b: { text: string; lankar?: Kravlank[] }) {
    if (oppenId === id) {
      setPanelstopp({ id, ...b });
      setStatusbesked(b.text);
    } else sag({ fel: true, ...b });
  }

  // Ett nytt utfall sägs upp i statusregionen; bannern står kvar tills den stängs.
  const kandaUtfall = useRef<Set<string> | null>(null);
  const kampanjnamn = (id: string, m?: Utskicksminne) => m?.namn ?? data?.kampanjer.find((k) => k.id === id)?.namn ?? text({ sv: "Kampanjen", en: "The campaign" });
  const utfallsrubrik = (id: string, m: Utskicksminne) => {
    const namn = kampanjnamn(id, m);
    if (m.fel) return `${namn}: ${text(m.fel)}`;
    const skickade = m.skickade ?? 0;
    const vantar = m.vantar ?? 0;
    const stoppade = m.stoppade?.length ?? 0;
    const delar = [
      skickade === 1 ? text({ sv: "1 skickat", en: "1 sent" }) : text({ sv: `${tal(skickade)} skickade`, en: `${tal(skickade)} sent` }),
      vantar === 0
        ? null
        : vantar === 1
          ? text({ sv: "1 skickas i tur och ordning från kön (vardagar från 08:00)", en: "1 goes out in turn from the queue (weekdays from 08:00)" })
          : text({ sv: `${tal(vantar)} skickas i tur och ordning från kön (vardagar från 08:00)`, en: `${tal(vantar)} go out in turn from the queue (weekdays from 08:00)` }),
      stoppade === 0 ? null : stoppade === 1 ? text({ sv: "1 skickades inte", en: "1 was not sent" }) : text({ sv: `${tal(stoppade)} skickades inte`, en: `${tal(stoppade)} were not sent` })
    ].filter(Boolean);
    return `${namn}: ${delar.join(", ")}.`;
  };
  useEffect(() => {
    const forra = kandaUtfall.current;
    kandaUtfall.current = new Set(Object.keys(utfall));
    if (!forra) return;
    const nya = Object.entries(utfall).filter(([id]) => !forra.has(id));
    if (nya.length) setStatusbesked(nya.map(([id, m]) => utfallsrubrik(id, m)).join(" "));
    // Bara när utfallen ändras; rubriken räknas med det språk som gäller då.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [utfall]);

  const vyvalet = smal ? (
    <Selector
      label={text({ sv: "Vy", en: "View" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={vy}
      onChange={(v) => v && setVy(v as Kampanjvy)}
      options={(["kampanjer", "erbjudanden"] as const).map((v) => ({ value: v, label: text(VYNAMN[v]) }))}
    />
  ) : (
    <Vyval
      value={vy}
      onChange={setVy}
      label={text({ sv: "Vy", en: "View" })}
      val={(["kampanjer", "erbjudanden"] as const).map((v) => ({ v, namn: text(VYNAMN[v]), antal: v === "kampanjer" && data ? tal(data.kampanjer.length) : undefined }))}
    />
  );

  // Sidhuvudet räknar kampanjerna i båda vyerna.
  if (vy === "erbjudanden") return <ErbjudandenSida vyval={vyvalet} antal={data ? tal(data.kampanjer.length) : undefined} bas={bas} />;

  // ---- Raden ---------------------------------------------------------------------------------------
  const statusEtikett = (k: Kampanj) => {
    if (k.status === "pagar") {
      const n = k.utfall ? `${tal(k.utfall.koade)} / ${tal(k.totalt)}` : "";
      return <Badge variant="yellow" label={`${text(KAMPANJSTATUS.pagar)} ${n}`.trim()} icon={<Prick ton="ockra" pulserar />} />;
    }
    if (k.id in utskick) {
      const f = utskick[k.id];
      return <Badge variant="yellow" label={f ? text({ sv: `Skickar ${tal(f.klara)} av ${tal(f.totalt)}`, en: `Sending ${tal(f.klara)} of ${tal(f.totalt)}` }) : text({ sv: "Skickar", en: "Sending" })} icon={<Prick ton="ockra" pulserar />} />;
    }
    if (k.status === "fel") return <Badge variant="red" label={text(KAMPANJSTATUS.fel)} icon={<Prick ton="fara" />} />;
    if (k.status === "avbruten") return <Badge variant="neutral" label={text(KAMPANJSTATUS.avbruten)} icon={<Prick ton="mineral" />} />;
    if ((k.utfall?.vantar ?? 0) > 0) return <Badge variant="yellow" label={text({ sv: "Väntar på ditt ja", en: "Waiting for your yes" })} icon={<Prick ton="ockra" />} />;
    return <Badge variant="neutral" label={text(KAMPANJSTATUS.klar)} icon={<Prick ton="mossa" />} />;
  };
  const talcell = (n: number | null | undefined, svag = false) => (
    <span className={`text-[0.875rem] tabular-nums ${svag ? "text-ink-muted" : "text-ink2"}`}>{n == null ? "-" : tal(n)}</span>
  );
  const underrad = (k: Kampanj) => {
    const hopp = hoppadeText(k.hoppade, tal, text);
    return [k.kalla.namn, k.amne].filter(Boolean).join(" · ") + (hopp ? text({ sv: ` · Hoppades över: ${hopp}`, en: ` · Skipped: ${hopp}` }) : "");
  };

  const kolumner: TableColumn<Kampanj>[] = [
    {
      key: "namn",
      header: <Kolumnrubrik ikon={Megaphone}>{text({ sv: "Kampanj", en: "Campaign" })}</Kolumnrubrik>,
      // Namnet tar det som blir över: minst 240, så att de sju fasta kolumnerna ryms i 1165 px.
      width: proportional(1, { minWidth: 240 }),
      renderCell: (k) => (
        <span className="flex min-w-0 flex-col items-start">
          <button type="button" onClick={() => oppna(k)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2 text-left">
            <Objektikon objekt="kampanjer" storlek={20} />
            <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{k.namn}</span>
          </button>
          {k.status === "fel" && k.fel ? (
            <span className="max-w-full truncate pl-8 text-[0.8125rem] text-danger" title={k.fel}>
              {k.fel}
            </span>
          ) : (
            <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted" title={underrad(k)}>
              {underrad(k)}
            </span>
          )}
        </span>
      )
    },
    { key: "status", header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Status", en: "Status" })}</Kolumnrubrik>, width: pixel(212), renderCell: statusEtikett },
    {
      key: "koade",
      header: <Kolumnrubrik ikon={Users}>{text({ sv: "Köade", en: "Queued" })}</Kolumnrubrik>,
      width: pixel(88),
      renderCell: (k) => (
        <span className="text-[0.875rem] tabular-nums text-ink2">
          {k.utfall ? tal(k.utfall.koade) : "-"}
          <span className="text-ink-muted"> / {tal(k.totalt)}</span>
        </span>
      )
    },
    { key: "vantar", header: <Kolumnrubrik ikon={FilePen}>{text({ sv: "Att granska", en: "To review" })}</Kolumnrubrik>, width: pixel(116), renderCell: (k) => talcell(k.utfall?.vantar) },
    { key: "skickade", header: <Kolumnrubrik ikon={Send}>{text({ sv: "Skickade", en: "Sent" })}</Kolumnrubrik>, width: pixel(104), renderCell: (k) => talcell(k.utfall?.skickade) },
    { key: "svar", header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Svar", en: "Replies" })}</Kolumnrubrik>, width: pixel(76), renderCell: (k) => talcell(k.utfall?.svar) },
    { key: "stoppade", header: <Kolumnrubrik ikon={CircleSlash}>{text({ sv: "Stoppade", en: "Stopped" })}</Kolumnrubrik>, width: pixel(104), renderCell: (k) => talcell(k.utfall?.stoppade, true) },
    {
      key: "skapad",
      header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Skapad", en: "Created" })}</Kolumnrubrik>,
      width: pixel(152),
      renderCell: (k) => <Timestamp timezoneID={TIDSZON} value={k.skapad} format="relative" color="secondary" />
    }
  ];

  // Summorna gäller raderna som visas, som antalet bredvid (sökningen smalnar av båda).
  const summa = (f: "vantar" | "skickade" | "svar") => visade.reduce((s, k) => s + (k.utfall?.[f] ?? 0), 0);
  const fot = (
    <div className="crm-raknefot">
      {pagarNagot ? (
        <span className="inline-flex shrink-0 items-center gap-1.5">
          <Prick ton="ockra" pulserar />
          <span className="crm-raknefot-etikett">{text({ sv: "Uppdateras live", en: "Updating live" })}</span>
        </span>
      ) : null}
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Kampanjer", en: "Campaigns" })}</span> <span className="crm-raknefot-tal">{tal(visade.length)}</span>
      </span>
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Att granska", en: "To review" })}</span> <span className="crm-raknefot-tal">{tal(summa("vantar"))}</span>
      </span>
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Skickade", en: "Sent" })}</span> <span className="crm-raknefot-tal">{tal(summa("skickade"))}</span>
      </span>
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Svar", en: "Replies" })}</span> <span className="crm-raknefot-tal">{tal(summa("svar"))}</span>
      </span>
    </div>
  );

  const nyKnapp = (variant: "primary" | "secondary") => (
    <Button
      label={text({ sv: "Ny kampanj", en: "New campaign" })}
      variant={variant}
      icon={<Icon icon={Plus} size="sm" />}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
      onClick={() => setNy(true)}
    />
  );
  const tomt = sokord ? (
    <EmptyState
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={text({ sv: "Ingen kampanj matchar sökningen", en: "No campaign matches the search" })}
      description={text({ sv: "Sökningen går på namnet, ämnesraden och mottagarna.", en: "The search covers the name, the subject line and the recipients." })}
      actions={<Button label={text({ sv: "Rensa sökningen", en: "Clear the search" })} variant="secondary" onClick={() => setSok("")} />}
    />
  ) : (
    <EmptyState
      icon={<Icon icon={Megaphone} size="lg" color="secondary" />}
      title={text({ sv: "Inga kampanjer än", en: "No campaigns yet" })}
      description={text({ sv: "Skicka ett utskick till en lista ni redan har, till exempel er kundlista eller en körnings leads.", en: "Send an outreach to a list you already have, for example your customer list or a run's leads." })}
      actions={nyKnapp("secondary")}
    />
  );

  const oppen = data?.kampanjer.find((k) => k.id === oppenId) ?? null;

  return (
    <>
      <Sida
        objekt="kampanjer"
        rubrik={text({ sv: "Kampanjer", en: "Campaigns" })}
        antal={data ? tal(data.kampanjer.length) : undefined}
        atgarder={nyKnapp("primary")}
        vyrad={vyvalet}
        vyradHoger={
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
            <div className="w-full min-w-0 sm:w-[220px] sm:flex-none">
              <TextInput type="search" label={text({ sv: "Sök kampanjer", en: "Search campaigns" })} isLabelHidden placeholder={text({ sv: "Namn, ämne eller lista", en: "Name, subject or list" })} startIcon="search" hasClear value={sok} onChange={setSok} width="100%" controlClassName="crm-sokfalt" />
            </div>
            <Selector
              label={text({ sv: "Sortera", en: "Sort" })}
              isLabelHidden
              variant="ghost"
              size="md"
              value={ordning}
              onChange={(v) => v && setOrdning(v as "nyast" | "namn")}
              options={[
                { value: "nyast", label: text({ sv: "Senast skapad", en: "Newest first" }) },
                { value: "namn", label: text({ sv: "Namn A till Ö", en: "Name A to Z" }) }
              ]}
            />
          </div>
        }
      >
        <div className="crm-bolag">
          <div role="status" className="sr-only">
            {statusbesked}
          </div>
          {besked ? (
            <div className="px-4 pt-3 sm:px-6">
              <Banner
                status={besked.fel ? "error" : "success"}
                container="card"
                title={besked.text}
                description={
                  besked.orsaker?.length || besked.lankar?.length ? (
                    <>
                      {besked.orsaker?.length ? besked.orsaker.join("; ") : null}
                      <Kravlankar lankar={besked.lankar} />
                    </>
                  ) : undefined
                }
                endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
              />
            </div>
          ) : null}
          {Object.entries(utfall).map(([id, m]) => (
            <div key={id} className="px-4 pt-3 sm:px-6">
              <Banner
                status={m.fel || m.stoppade?.length ? "error" : "success"}
                container="card"
                title={utfallsrubrik(id, m)}
                description={
                  m.stoppade?.length ? (
                    <>
                      {m.stoppade.map((x) => `${x.company_name ?? "?"}${x.skal ? `: ${x.skal}` : ""}`).join("; ")}
                      {/* Vägen till fältet bakom stoppen, en per krav. */}
                      <Kravlankar lankar={unikaKravlankar(m.stoppade.map((x) => kravlankFor(x.krav)))} />
                    </>
                  ) : undefined
                }
                endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => stangUtfall(id)} />}
              />
            </div>
          ))}
          {pollfel ? (
            <div className="px-4 pt-3 sm:px-6">
              <Felruta fel={pollfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta().then((s) => s && setPollfel(null))} />} />
            </div>
          ) : null}
          {fel && !data ? (
            <div className="p-4 sm:p-6">
              <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
            </div>
          ) : !data ? (
            <Tabellskelett rader={5} kolumner={smal ? 2 : 6} markering={false} label={text({ sv: "Hämtar kampanjerna", en: "Loading the campaigns" })} />
          ) : smal ? (
            visade.length === 0 ? (
              <div className="py-10">{tomt}</div>
            ) : (
              <>
                <div className="px-2">
                  <List hasDividers density="balanced" edge="padded">
                    {visade.map((k) => (
                      <ListItem
                        key={k.id}
                        label={<span className="font-semibold text-ink">{k.namn}</span>}
                        description={
                          <span className="flex flex-col gap-1">
                            <span>{underrad(k)}</span>
                            {k.utfall ? (
                              <span className="tabular-nums">
                                {[
                                  text({ sv: `${tal(k.utfall.vantar)} att granska`, en: `${tal(k.utfall.vantar)} to review` }),
                                  k.utfall.skickade === 1 ? text({ sv: "1 skickat", en: "1 sent" }) : text({ sv: `${tal(k.utfall.skickade)} skickade`, en: `${tal(k.utfall.skickade)} sent` }),
                                  k.utfall.svar === 1 ? text({ sv: "1 svar", en: "1 reply" }) : text({ sv: `${tal(k.utfall.svar)} svar`, en: `${tal(k.utfall.svar)} replies` })
                                ].join(", ")}
                              </span>
                            ) : null}
                            <span>{statusEtikett(k)}</span>
                          </span>
                        }
                        startContent={<Objektikon objekt="kampanjer" storlek={32} />}
                        onClick={() => oppna(k)}
                      />
                    ))}
                  </List>
                </div>
                {fot}
              </>
            )
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<Kampanj>
                data={visade}
                columns={kolumner}
                idKey="id"
                density="balanced"
                dividers="rows"
                hasHover
                textOverflow="truncate"
                emptyState={<div className="py-12">{tomt}</div>}
              />
              {visade.length > 0 ? fot : null}
            </div>
          )}
        </div>
      </Sida>

      <KampanjPanel
        id={oppenId}
        kampanj={oppen}
        bas={bas}
        skicka={skicka}
        skickar={oppenId != null && oppenId in utskick}
        forlopp={oppenId != null ? (utskick[oppenId] ?? null) : null}
        stopp={panelstopp && panelstopp.id === oppenId ? panelstopp : null}
        stangStopp={() => setPanelstopp(null)}
        stang={stang}
        oppnaSkicka={(id) => void oppnaSkicka(id)}
      />

      <NyKampanj
        oppen={ny}
        data={data}
        skriv={skriv}
        stang={() => setNy(false)}
        skapad={(k) => {
          setNy(false);
          sag({ fel: false, text: text({ sv: `Kampanjen ${k.namn} är skapad. Iris köar utkasten nu, och de hamnar i granskningen.`, en: `The campaign ${k.namn} is created. Iris is queuing the drafts now, and they go to review.` }) });
          void hamta().then(() => oppna(k));
        }}
      />

      <Bekraftelse
        oppen={bekrafta != null}
        titel={(() => {
          const n = bekrafta?.poster.filter((p) => p.status === "awaiting_review").length ?? 0;
          return n === 1 ? text({ sv: "1 utkast godkänns och skickas:", en: "1 draft is approved and sent:" }) : text({ sv: `${tal(n)} utkast godkänns och skickas:`, en: `${tal(n)} drafts are approved and sent:` });
        })()}
        poster={(bekrafta?.poster ?? [])
          .filter((p) => p.status === "awaiting_review")
          .map((p) => ({ id: p.queue_item_id ?? p.email ?? p.company_name ?? "", namn: p.company_name ?? p.email ?? "?", under: p.email, amne: bekrafta?.amne, utdrag: (bekrafta?.text ?? "").split(/(?<=[.!?])\s/)[0] ?? null }))}
        forklaring={text({
          sv: "Mejlen går ut i tur och ordning genom samma spärrar som allt annat: avregistreringen, sändfönstret (vardagar 08 till 16) och dagens tak. Det som inte hinner i dag skickas från kön. Ett skickat mejl går inte att ta tillbaka.",
          en: "The emails go out in turn through the same checks as everything else: unsubscribes, the sending window (weekdays 08 to 16) and today's cap. What does not fit today goes out from the queue. A sent email cannot be taken back."
        })}
        handling={text({ sv: "Godkänn och skicka", en: "Approve and send" })}
        kanBekrafta={skicka.far && !(bekrafta != null && bekrafta.id in utskick)}
        upptagen={false}
        bekrafta={() => void skickaKampanjen()}
        stang={() => setBekrafta(null)}
      />
    </>
  );
}

// ---------------------------------------------------------------------------------------------
// Kampanjens panel (?kampanj=<id>)
// ---------------------------------------------------------------------------------------------

/** Ett stopp vid start som hör till kampanjens panel (bildfynd B4). */
type Panelstopp = { id: string; text: string; lankar?: Kravlank[] };

const ETIKETT_BRED = { position: "start" as const, width: 160 };
const ETIKETT_SMAL = { position: "start" as const, width: 136 };

function KampanjPanel({
  id,
  kampanj,
  bas,
  skicka,
  skickar,
  forlopp,
  stopp,
  stangStopp,
  stang,
  oppnaSkicka
}: Readonly<{
  id: string | null;
  kampanj: Kampanj | null;
  bas: string;
  skicka: Skrivratt;
  skickar: boolean;
  forlopp: Utskicksforlopp | null;
  stopp: Panelstopp | null;
  stangStopp: () => void;
  stang: () => void;
  oppnaSkicka: (id: string) => void;
}>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [detalj, setDetalj] = useState<Kampanjdetalj | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const status = kampanj?.status;
  const vantar = kampanj?.utfall?.vantar;
  const skickade = kampanj?.utfall?.skickade;
  useEffect(() => {
    if (!id) {
      setDetalj(null);
      return;
    }
    let avbruten = false;
    setFel(null);
    hamtaKampanj(id).then(
      (d) => !avbruten && setDetalj(d),
      (e) => !avbruten && setFel(e)
    );
    return () => {
      avbruten = true;
    };
    // Mottagarna hämtas om när kampanjens tal ändras (köningen och utskicket flyttar dem).
  }, [id, status, vantar, skickade]);

  const k = detalj ?? kampanj;
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const ikon = (i: typeof Hash) => <Icon icon={i} size="sm" color="inherit" />;
  const u = detalj?.utfall ?? kampanj?.utfall ?? null;
  const n = u?.vantar ?? 0;
  const hopp = Object.entries(k?.hoppade ?? {});

  return (
    <Drawer isOpen={id != null} onOpenChange={(o) => !o && stang()} label={k ? k.namn : text({ sv: "Kampanjen", en: "The campaign" })} width={560} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon objekt="kampanjer" storlek={32} />}
            title={k ? <span className="crm-postnamn">{k.namn}</span> : <Skeleton width={200} height={22} radius="rounded" />}
            subtitle={k ? <span className="text-[0.8125rem] text-ink-muted">{k.kalla.namn}</span> : undefined}
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus flex flex-col gap-6 px-5 pb-6 pt-2">
              {fel && !k ? (
                <Felruta fel={fel} />
              ) : !k ? (
                <div className="flex flex-col gap-3 pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar kampanjen", en: "Loading the campaign" })}>
                  <Skeleton width="55%" height={14} radius="rounded" />
                  <Skeleton width="100%" height={120} radius={3} />
                </div>
              ) : (
                <>
                  <MetadataList title={text({ sv: "Kampanj", en: "Campaign" })} label={ETIKETT}>
                    <MetadataListItem label={text({ sv: "Mottagare", en: "Recipients" })} icon={ikon(Users)}>
                      {k.kalla.namn}
                      <span className="text-ink-muted">{k.totalt === 1 ? text({ sv: ", 1 bolag", en: ", 1 company" }) : text({ sv: `, ${tal(k.totalt)} bolag`, en: `, ${tal(k.totalt)} companies` })}</span>
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Status", en: "Status" })} icon={ikon(Tag)}>
                      {/* Samma läge som listans etikett: ett pågående utskick och utkast som väntar går före "Klar". */}
                      {k.status === "fel" && k.fel ? (
                        <span className="text-danger">{`${text(KAMPANJSTATUS.fel)}: ${k.fel}`}</span>
                      ) : skickar && k.status !== "pagar" ? (
                        forlopp ? text({ sv: `Skickar ${tal(forlopp.klara)} av ${tal(forlopp.totalt)}`, en: `Sending ${tal(forlopp.klara)} of ${tal(forlopp.totalt)}` }) : text({ sv: "Skickar", en: "Sending" })
                      ) : k.status === "klar" && (k.utfall?.vantar ?? 0) > 0 ? (
                        text({ sv: "Väntar på ditt ja", en: "Waiting for your yes" })
                      ) : (
                        text(KAMPANJSTATUS[k.status])
                      )}
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Skapad", en: "Created" })} icon={ikon(CalendarClock)}>
                      <Timestamp timezoneID={TIDSZON} value={k.skapad} format="date_time" />
                    </MetadataListItem>
                  </MetadataList>

                  <MetadataList title={text({ sv: "Utfall", en: "Outcome" })} label={ETIKETT}>
                    <MetadataListItem label={text({ sv: "Köade", en: "Queued" })} icon={ikon(Users)}>
                      <span className="tabular-nums">{u ? `${tal(u.koade)} / ${tal(k.totalt)}` : "-"}</span>
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Att granska", en: "To review" })} icon={ikon(FilePen)}>
                      <span className="tabular-nums">{u ? tal(u.vantar) : "-"}</span>
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Skickade", en: "Sent" })} icon={ikon(Send)}>
                      <span className="tabular-nums">{u ? tal(u.skickade) : "-"}</span>
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Svar", en: "Replies" })} icon={ikon(MessageSquareReply)}>
                      <span className="tabular-nums">{u ? tal(u.svar) : "-"}</span>
                    </MetadataListItem>
                    <MetadataListItem label={text({ sv: "Stoppade", en: "Stopped" })} icon={ikon(CircleSlash)}>
                      <span className="tabular-nums">{u ? tal(u.stoppade) : "-"}</span>
                    </MetadataListItem>
                    {hopp.length ? (
                      <MetadataListItem label={text({ sv: "Hoppades över", en: "Skipped" })} icon={ikon(CircleCheck)}>
                        {hoppadeText(k.hoppade, tal, text)}
                      </MetadataListItem>
                    ) : null}
                  </MetadataList>

                  <section aria-labelledby="crm-kampanjens-text" className="flex flex-col gap-2">
                    <h3 id="crm-kampanjens-text" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
                      {text({ sv: "Mejlet", en: "The email" })}
                    </h3>
                    <article className="flex flex-col gap-3 rounded-[16px] border border-ink/[0.08] px-4 py-3.5" aria-label={text({ sv: "Mejlet som mottagaren ser det", en: "The email as the recipient sees it" })}>
                      <p className="text-[0.9375rem] font-semibold text-ink">{k.amne}</p>
                      <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{`${text({ sv: "Hej Förnamn,", en: "Hej <first name>," })}\n\n${k.text}`}</p>
                    </article>
                    <Text type="supporting" color="secondary">
                      {text({ sv: "Förnamnet står med när kontakten är styrkt, annars \"Hej,\". Signaturen och avregistreringsraden läggs på automatiskt.", en: "The first name is included when the contact is verified, otherwise \"Hej,\". The signature and the unsubscribe line are added automatically." })}
                    </Text>
                  </section>

                  <section aria-labelledby="crm-kampanjens-mottagare" className="flex flex-col gap-2">
                    <h3 id="crm-kampanjens-mottagare" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
                      {text({ sv: "Mottagarna", en: "The recipients" })}
                      {detalj ? <span className="font-normal text-ink-muted"> {tal(detalj.poster.length)}</span> : null}
                    </h3>
                    {!detalj ? (
                      <Skeleton width="100%" height={96} radius={3} />
                    ) : detalj.poster.length === 0 ? (
                      <Text type="supporting" color="secondary">
                        {k.status === "pagar" ? text({ sv: "Iris köar de första utkasten.", en: "Iris is queuing the first drafts." }) : text({ sv: "Inga utkast köades.", en: "No drafts were queued." })}
                      </Text>
                    ) : (
                      <ul className="crm-kallkort flex max-h-[22rem] flex-col overflow-y-auto rounded-[16px] px-3 py-1.5">
                        {detalj.poster.map((p, i) => (
                          <li key={p.queue_item_id ?? `${p.email}-${i}`} className="flex min-w-0 items-center justify-between gap-3 border-b border-ink/[0.07] py-2 last:border-b-0">
                            <span className="flex min-w-0 flex-col">
                              {p.prospect_id ? (
                                <Postchip namn={p.company_name ?? p.email ?? "?"} storlek="sm" vikt="lugn" href={`${bas}/leads/alla?lead=${encodeURIComponent(p.prospect_id)}`} />
                              ) : (
                                <Postchip namn={p.company_name ?? p.email ?? "?"} storlek="sm" vikt="lugn" />
                              )}
                              {p.email ? <span className="min-w-0 truncate pl-1 text-[0.8125rem] text-ink-muted">{p.email}</span> : null}
                            </span>
                            <span className="shrink-0 text-[0.8125rem] text-ink2">{text(postlage(p))}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                </>
              )}
            </div>
          </LayoutContent>
        }
        footer={
          k ? (
            <LayoutFooter hasDivider>
              <div className="flex w-full flex-col gap-3">
                {skickar ? (
                  <div id={FORLOPP_ID} tabIndex={-1} role="status" className="flex flex-col gap-1.5 outline-none">
                    <Text type="supporting" color="secondary">
                      {forlopp ? text({ sv: `Skickar ${tal(forlopp.klara)} av ${tal(forlopp.totalt)}`, en: `Sending ${tal(forlopp.klara)} of ${tal(forlopp.totalt)}` }) : text({ sv: "Utskicket startar", en: "The send is starting" })}
                    </Text>
                    <ProgressBar label={text({ sv: "Utskickets förlopp", en: "Send progress" })} isLabelHidden value={forlopp?.klara ?? 0} max={Math.max(forlopp?.totalt ?? 1, 1)} />
                  </div>
                ) : null}
                {stopp ? (
                  <div data-kampanjstopp>
                    <Banner
                      status="error"
                      container="card"
                      title={stopp.text}
                      description={stopp.lankar?.length ? <Kravlankar lankar={stopp.lankar} /> : undefined}
                      endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={stangStopp} />}
                    />
                  </div>
                ) : null}
                <HStack gap={2} vAlign="center" justify="between" wrap="wrap">
                  <Button label={text({ sv: "Öppna utkasten", en: "Open the drafts" })} variant="ghost" icon={<Icon icon={FilePen} size="sm" />} href={`${bas}/leads/utkast`} />
                  {n > 0 ? (
                    <Button
                      label={text({ sv: `Godkänn och skicka ${tal(n)}`, en: `Approve and send ${tal(n)}` })}
                      variant="primary"
                      icon={<Icon icon={Send} size="sm" />}
                      isDisabled={!skicka.far || skickar}
                      isLoading={skickar}
                      tooltip={skicka.skal ?? undefined}
                      onClick={() => oppnaSkicka(k.id)}
                    />
                  ) : null}
                </HStack>
              </div>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}

// ---------------------------------------------------------------------------------------------
// Ny kampanj (LU-160)
// ---------------------------------------------------------------------------------------------

const NAMN_MAX = 80;
const AMNE_MAX = 120;
const TEXT_MAX = 3000;

function NyKampanj({
  oppen,
  data,
  skriv,
  stang,
  skapad
}: Readonly<{ oppen: boolean; data: Kampanjsvar | null; skriv: Skrivratt; stang: () => void; skapad: (k: Kampanj) => void }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [falt, setFalt] = useState({ namn: "", kalla: "", amne: "", text: "" });
  const [faltfel, setFaltfel] = useState<Partial<Record<keyof typeof falt, string>>>({});
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (!oppen) return;
    setFaltfel({});
    setFel(null);
  }, [oppen]);
  const stangOmFri = () => {
    if (!sparar) stang();
  };
  const andra = (k: keyof typeof falt, v: string) => {
    setFalt((f) => ({ ...f, [k]: v }));
    setFaltfel((f) => ({ ...f, [k]: undefined }));
  };

  const kallor = [
    ...(data?.listor.length
      ? [
          {
            type: "section" as const,
            title: text({ sv: "Listor", en: "Lists" }),
            options: data.listor.map((l) => ({
              value: `lista:${l.id}`,
              label: l.titel ?? text({ sv: "Lista utan namn", en: "Untitled list" }),
              description: l.antal === 1 ? text({ sv: "1 bolag", en: "1 company" }) : text({ sv: `${tal(l.antal)} bolag`, en: `${tal(l.antal)} companies` })
            }))
          }
        ]
      : []),
    ...(data?.korningar.length
      ? [
          {
            type: "section" as const,
            title: text({ sv: "Körningars leads", en: "Leads from runs" }),
            options: data.korningar.map((k) => ({
              value: `korning:${k.job_id}`,
              label: text({ sv: `Körningen ${k.datum}`, en: `The run ${k.datum}` }),
              description:
                k.levererade == null ? undefined : k.levererade === 1 ? text({ sv: "1 lead", en: "1 lead" }) : text({ sv: `${tal(k.levererade)} leads`, en: `${tal(k.levererade)} leads` })
            }))
          }
        ]
      : [])
  ];

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !skriv.far) return;
    const f: Partial<Record<keyof typeof falt, string>> = {};
    if (!falt.namn.trim()) f.namn = text({ sv: "Ge kampanjen ett namn.", en: "Give the campaign a name." });
    if (!falt.kalla) f.kalla = text({ sv: "Välj en lista eller en körning som mottagare.", en: "Choose a list or a run as recipients." });
    if (!falt.amne.trim()) f.amne = text({ sv: "Skriv en ämnesrad.", en: "Write a subject line." });
    if (!falt.text.trim()) f.text = text({ sv: "Skriv texten efter hälsningen.", en: "Write the text after the greeting." });
    setFaltfel(f);
    if (Object.keys(f).length) return;
    const [typ, id] = falt.kalla.split(":");
    setSparar(true);
    setFel(null);
    try {
      const k = await skapaKampanj({ namn: falt.namn.trim(), amne: falt.amne.trim(), text: falt.text.trim(), ...(typ === "lista" ? { list_id: id } : { job_id: id }) });
      setFalt({ namn: "", kalla: "", amne: "", text: "" });
      skapad(k);
    } catch (orsak) {
      // Serverns fel som gäller mottagarna står vid fältet (422 utan bolag, 409 säljlistan, 404 okänd källa).
      const t = felText(orsak, text);
      if (orsak instanceof CrmFel && [404, 409, 422].includes(orsak.status) && /lista|körning|källa|bolag/i.test(t)) setFaltfel({ kalla: t });
      else setFel(t);
    } finally {
      setSparar(false);
    }
  }

  const ingaKallor = data != null && data.listor.length === 0 && data.korningar.length === 0;
  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={640}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Ny kampanj", en: "New campaign" })}
            subtitle={text({ sv: "Utkasten hamnar i granskningen. Inget skickas förrän du godkänt dem.", en: "The drafts go to review. Nothing is sent until you approve them." })}
            onOpenChange={(o) => !o && stangOmFri()}
          />
        }
        content={
          <LayoutContent>
            <form id="crm-ny-kampanj" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <TextInput
                  label={text({ sv: "Kampanjens namn", en: "Campaign name" })}
                  placeholder={text({ sv: "Vårens erbjudande", en: "Spring offer" })}
                  value={falt.namn}
                  onChange={(v) => andra("namn", v.slice(0, NAMN_MAX))}
                  isDisabled={sparar || !skriv.far}
                  status={faltfel.namn ? { type: "error", message: faltfel.namn } : undefined}
                  width="100%"
                />
                <Selector
                  label={text({ sv: "Mottagare", en: "Recipients" })}
                  placeholder={data == null ? text({ sv: "Hämtar listorna", en: "Loading the lists" }) : text({ sv: "Välj en lista eller en körning", en: "Choose a list or a run" })}
                  value={falt.kalla || undefined}
                  onChange={(v) => andra("kalla", v ?? "")}
                  options={kallor}
                  isDisabled={sparar || !skriv.far || data == null || ingaKallor}
                  status={faltfel.kalla ? { type: "error", message: faltfel.kalla } : undefined}
                  width="100%"
                />
              </div>
              {ingaKallor ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "Det finns ingen lista eller körning att skicka till än. Importera en lista under Listor först.", en: "There is no list or run to send to yet. Import a list under Lists first." })}
                </Text>
              ) : null}
              <TextInput
                label={text({ sv: "Ämnesrad", en: "Subject line" })}
                value={falt.amne}
                onChange={(v) => andra("amne", v.slice(0, AMNE_MAX))}
                isDisabled={sparar || !skriv.far}
                status={faltfel.amne ? { type: "error", message: faltfel.amne } : undefined}
                width="100%"
              />
              <TextArea
                label={text({ sv: "Text efter hälsningen", en: "Text after the greeting" })}
                description={text({ sv: `Signaturen och avregistreringsraden läggs på automatiskt. ${tal(falt.text.length)} av ${tal(TEXT_MAX)} tecken.`, en: `The signature and the unsubscribe line are added automatically. ${tal(falt.text.length)} of ${tal(TEXT_MAX)} characters.` })}
                value={falt.text}
                onChange={(v) => andra("text", v.slice(0, TEXT_MAX))}
                rows={7}
                maxLength={TEXT_MAX}
                isDisabled={sparar || !skriv.far}
                status={faltfel.text ? { type: "error", message: faltfel.text } : undefined}
                width="100%"
              />
              <div className="crm-kallkort rounded-[16px] p-4 text-[0.875rem] leading-relaxed text-ink2">
                {text({
                  sv: "Varje mottagare får \"Hej\" med sitt förnamn när kontakten är styrkt, annars \"Hej,\", och sedan er text, utan research. Högst 1 000 mottagare. Bolag utan mejladress, dubbletter och bolag som redan har ett utkast som väntar hoppas över. Säljlistan går inte att välja.",
                  en: "Each recipient gets \"Hej\" with their first name when the contact is verified, otherwise \"Hej,\", followed by your text, without research. At most 1,000 recipients. Companies without an email address, duplicates and companies that already have a draft waiting are skipped. The sales list cannot be chosen."
                })}
              </div>
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-ny-kampanj" variant="primary" label={text({ sv: "Skapa kampanj", en: "Create campaign" })} icon={<Icon icon={Megaphone} size="sm" />} isLoading={sparar} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
