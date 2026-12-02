"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, FileText, Lightbulb, ThumbsDown, ThumbsUp } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Chattvy, type Chattinlagg } from "@/components/crm/app/Chattvy";
import { Objektikon, Prick, useSkrivratt } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Sida } from "@/components/crm/app/Sida";
import { LÄSBARA } from "@/components/settings/Kunskapsbas";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import {
  FELTEXTER,
  JOBBPOLL_OMFORSOK_MS,
  MAX_FRAGA,
  MAX_RATTNING,
  POLL_FORSOK,
  SAND_OMFORSOK_MS,
  SESSIONSNYCKEL,
  TIMEOUT_TEXTER,
  VAKNAR,
  backendtext,
  chattkropp,
  chattverktyg,
  fastext,
  forslagsinnehall,
  historik,
  identitet,
  kanSkicka,
  kbFilslag,
  nastaSamtalspaus,
  nedskalning,
  nyaForslag,
  nyaMedarbetarsvar,
  omforsokbar,
  pdfForStor,
  pollpaus,
  sammanfoga,
  slumpad,
  titelUrFilnamn,
  tolkaJobb,
  tolkaSandsvar,
  type Jobbutfall,
  type RaForslag,
  type Samtalsrad,
  type Text
} from "@/lib/crm/chatt";
import { KUNDFELKODER } from "@/lib/leads/felkoder";
import { useLocale } from "@/lib/i18n";
import { harSessionsId, sessionsId } from "@/lib/sessionslagring";

/** Startfrågorna i testchatten: de passar vilket bolag som helst (SU-075). */
const STARTFRAGOR: Text[] = [
  { sv: "Vad kan ni hjälpa mig med?", en: "What can you help me with?" },
  { sv: "Vad kostar det?", en: "What does it cost?" },
  { sv: "Hur kommer jag igång?", en: "How do I get started?" },
  { sv: "Hur kommer jag i kontakt med er?", en: "How do I get in touch with you?" }
];

/** Kortet med en fil på väg in i kunskapsbasen (SU-082): förhandsvisning först, ett klick sist. */
type KbKort = {
  id: string;
  slag: "kb";
  kalla: "text" | "pdf";
  filnamn: string;
  titel: string;
  innehall: string;
  sidor?: number;
  varning?: Text | null;
  status: "extraherar" | "forhandsvisning" | "sparar" | "sparad" | "fel";
  fel?: Text | null;
};

/** Agentens förslag i flödet (SU-083). */
type ForslagKort = {
  id: string;
  slag: "forslag";
  forslagId: string;
  rubrik: string;
  brodtext: string;
  status: "oppet" | "sparar" | "avfardar" | "sparat" | "avfardat" | "arende" | "fel";
};

/**
 * Flödet. Systemets besked bär båda språken, så att de följer ett språkbyte;
 * agentens och medarbetarens svar står som de skrevs.
 */
type Inlagg =
  | { id: string; slag: "egen"; text: string; bild?: string | null }
  | { id: string; slag: "agent"; text: string; runId: string | null }
  | { id: string; slag: "medarbetare"; text: string }
  | { id: string; slag: "system"; text: Text }
  | { id: string; slag: "ej_aktiverad" }
  | KbKort
  | ForslagKort;

type Feedback = { fas: "vila" | "rattar" | "skickar" | "skickad" | "fel"; text?: string };

/** Ett fel vars mening är skriven för människor och får visas som den är (SU-073). */
class Visbart extends Error {
  constructor(readonly besked: Text) {
    super(besked.sv);
  }
}

const vila = (ms: number) => new Promise((r) => window.setTimeout(r, ms));
const nyttId = () => crypto.randomUUID();

/** Hämtning med tidsgräns: ett anrop som aldrig får svar ska inte hålla chatten på "arbetar". */
async function hamtaMedTidsgrans(url: string, init: RequestInit, ms: number): Promise<Response> {
  const avbryt = new AbortController();
  const t = window.setTimeout(() => avbryt.abort(), ms);
  try {
    return await fetch(url, { cache: "no-store", ...init, signal: avbryt.signal });
  } finally {
    window.clearTimeout(t);
  }
}
const lasJson = async (r: Response): Promise<Record<string, unknown> | null> => (await r.json().catch(() => null)) as Record<string, unknown> | null;
const posta = (url: string, kropp: unknown, ms = 20_000) =>
  hamtaMedTidsgrans(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(kropp) }, ms);

/** Ett jobb, med omförsök efter 1, 2 och 4 s vid nätfel och 5xx (SU-071). */
async function hamtaJobb(url: string): Promise<Jobbutfall> {
  for (let forsok = 0; ; forsok += 1) {
    let status: number | null = null;
    let kropp: Record<string, unknown> | null = null;
    try {
      const r = await hamtaMedTidsgrans(url, {}, 25_000);
      status = r.status;
      kropp = await lasJson(r);
    } catch {
      status = null;
    }
    if (!omforsokbar(status, kropp)) return tolkaJobb(status as number, kropp);
    if (forsok >= JOBBPOLL_OMFORSOK_MS.length) throw new Error(`Testchatt: jobb gick inte att hamta (${status ?? "natfel"})`);
    await vila(JOBBPOLL_OMFORSOK_MS[forsok]);
  }
}

/** Bilden till en data-URL, nedskalad till högst 1024 px eller omkodad när den är över 1,5 MB (SU-074). */
async function bildTillDataUrl(fil: File): Promise<string> {
  const dataUrl = await new Promise<string>((ok, nej) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => nej(new Error("Testchatt: bilden gick inte att lasa"));
    r.readAsDataURL(fil);
  });
  const bild = await new Promise<HTMLImageElement>((ok, nej) => {
    const el = new Image();
    el.onload = () => ok(el);
    el.onerror = () => nej(new Error("Testchatt: bilden gick inte att tolka"));
    el.src = dataUrl;
  });
  const { behovs, skala } = nedskalning(bild.width, bild.height, dataUrl.length);
  if (!behovs) return dataUrl;
  const duk = document.createElement("canvas");
  duk.width = Math.round(bild.width * skala);
  duk.height = Math.round(bild.height * skala);
  duk.getContext("2d")?.drawImage(bild, 0, 0, duk.width, duk.height);
  return duk.toDataURL("image/jpeg", 0.85);
}

/** Läsrollens förklaring när proxyn svarat 403 innan vyn visste om rollen. */
const LASROLL_TEXT: Text = { sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." };

/**
 * Testchatten (steg 5.8, `/crm/kundtjanst/testchatt`, SU-007 och SU-070 till SU-088):
 * supportagenten på riktigt, mot arbetsytans egen kunskapsbas, i chattvyn (Chattvy.tsx).
 *
 * Anropen går till de INLOGGADE rutterna under `/api/snajp-support/testchatt`, där
 * tenanten tas ur sessionen och `is_test` och `arbetsyta` sätts av rutten (SU-084,
 * SU-087); aldrig till den anonyma `/chat`. Beteendet följer dagens
 * `components/snajp/SupportChat.tsx` i läget `testMode`: jobbpollningen med skeden,
 * kallstarten, felen för människor, bilden, startfrågorna, överlämningen med
 * medarbetarens svar, samtalet kvar efter en omladdning, tummarna med rättning,
 * dokument till kunskapsbasen och agentens förslag i flödet. Logiken står i
 * `lib/crm/chatt.ts`.
 *
 * Läsrollen ser vyn men skriver ingenting (proxyn svarar 403, SU-200): fältet är
 * avstängt med skälet. Under ett kundbesök går frågan som test, men kundens
 * kunskapsbas, återkoppling och förslag ändras inte.
 */
export function TestchattVy() {
  const { text, locale } = useLocale();
  const { arLasare, impersonation, workspaceName } = useDashboard();
  const verktyg = chattverktyg({ lasare: arLasare, besok: Boolean(impersonation) });
  // Skälet när något är avstängt: läsrollen för allt, kundbesöket för det som ändrar kundens data.
  const lasratt = useSkrivratt("test");
  const kundratt = useSkrivratt("stangt");

  const localeRef = useRef(locale);
  localeRef.current = locale;
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const [inlagg, setInlagg] = useState<Inlagg[]>([]);
  const [varde, setVarde] = useState("");
  const [bild, setBild] = useState<string | null>(null);
  const [upptagen, setUpptagen] = useState(false);
  const [vaknar, setVaknar] = useState(false);
  const [fas, setFas] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  // Proxyn svarade läsroll: ett läge från och med nu, inte ett fel (SU-200).
  const [lasrollSvar, setLasrollSvar] = useState(false);
  const [feedback, setFeedback] = useState<Record<string, Feedback>>({});
  const [aterhamtar, setAterhamtar] = useState(false);

  const misslyckat = useRef<{ text: string; klientId: string; bild: string | null } | null>(null);
  const oppnad = useRef(Date.now());
  const kandaForslag = useRef(new Set<string>());
  const visade = useRef(new Set<string>());
  const pollTimer = useRef<number | null>(null);
  const pollStart = useRef(0);
  const kbFilRef = useRef<HTMLInputElement>(null);
  useEffect(
    () => () => {
      if (pollTimer.current) window.clearTimeout(pollTimer.current);
    },
    []
  );

  const lagg = useCallback((...nya: Inlagg[]) => setInlagg((nu) => [...nu, ...nya]), []);
  const andra = useCallback(<T extends Inlagg>(id: string, gor: (i: T) => T) => setInlagg((nu) => nu.map((i) => (i.id === id ? gor(i as T) : i))), []);
  const system = useCallback((t: Text) => lagg({ id: nyttId(), slag: "system", text: t }), [lagg]);

  // ---- Samtalet: överlämningen och omladdningen (SU-078, SU-079) -------------------------------

  const hamtaSamtal = useCallback(async (): Promise<{ overlamnad?: boolean; meddelanden?: Samtalsrad[] } | null> => {
    try {
      const r = await posta("/api/snajp-support/testchatt/samtal", { customer_email: identitet(sessionsId(SESSIONSNYCKEL)) });
      if (!r.ok) return null;
      return (await lasJson(r)) as { overlamnad?: boolean; meddelanden?: Samtalsrad[] } | null;
    } catch {
      // En missad hämtning visas inte: nästa varv försöker igen.
      return null;
    }
  }, []);

  const startaPollning = useCallback(() => {
    if (pollTimer.current) return;
    pollStart.current = Date.now();
    const varv = async () => {
      pollTimer.current = null;
      if (!alive.current) return;
      const svar = await hamtaSamtal();
      if (!alive.current) return;
      const nya = nyaMedarbetarsvar(svar?.meddelanden ?? [], visade.current);
      if (nya.length) {
        nya.forEach((r) => visade.current.add(r.id));
        lagg(...nya.map((r): Inlagg => ({ id: r.id, slag: "medarbetare", text: r.content })));
      }
      // Samtalet lämnat tillbaka till agenten, eller fönstret har stått för länge.
      const paus = nastaSamtalspaus(Date.now() - pollStart.current);
      if ((svar && !svar.overlamnad) || paus == null) return;
      pollTimer.current = window.setTimeout(() => void varv(), paus);
    };
    pollTimer.current = window.setTimeout(() => void varv(), nastaSamtalspaus(0) ?? 4000);
  }, [hamtaSamtal, lagg]);

  useEffect(() => {
    // Den som aldrig chattat i fliken har inget samtal; läsrollen får inte ens hämta det (POST).
    if (arLasare || !harSessionsId(SESSIONSNYCKEL)) return;
    let avbruten = false;
    setAterhamtar(true);
    void (async () => {
      const svar = await hamtaSamtal();
      if (avbruten) return;
      setAterhamtar(false);
      const rader = svar?.meddelanden ?? [];
      if (!rader.length) return;
      rader.forEach((r) => visade.current.add(r.id));
      // Svaren ur historiken bär inget run_id: tummarna står bara på svar ur den här fliken (SU-081).
      const hamtad = historik(rader).map((h): Inlagg =>
        h.slag === "agent" ? { id: h.id, slag: "agent", text: h.text, runId: null } : h.slag === "egen" ? { id: h.id, slag: "egen", text: h.text } : { id: h.id, slag: "medarbetare", text: h.text }
      );
      setInlagg((nu) => sammanfoga(nu, hamtad));
      if (svar?.overlamnad) startaPollning();
    })();
    return () => {
      avbruten = true;
    };
  }, [arLasare, hamtaSamtal, startaPollning]);

  // ---- Agentens förslag (SU-083) ---------------------------------------------------------------

  const uppdateraForslag = useCallback(async () => {
    try {
      const r = await hamtaMedTidsgrans("/api/snajp-support/agent/forslag?status=ny", {}, 20_000);
      if (!r.ok) return;
      const kropp = (await lasJson(r)) as { suggestions?: RaForslag[] } | null;
      const nya = nyaForslag(kropp?.suggestions ?? [], kandaForslag.current, oppnad.current);
      if (!nya.length || !alive.current) return;
      nya.forEach((f) => kandaForslag.current.add(f.id));
      lagg(...nya.map((f): Inlagg => ({ id: nyttId(), slag: "forslag", forslagId: f.id, status: "oppet", ...forslagsinnehall(f) })));
    } catch {
      // Förslag är en bonus i flödet: en misslyckad hämtning syns inte.
    }
  }, [lagg]);

  const avgorForslag = useCallback(
    async (kortId: string, forslagId: string, handling: "godkann" | "avfard" | "arende") => {
      andra<ForslagKort>(kortId, (k) => ({ ...k, status: handling === "avfard" ? "avfardar" : "sparar" }));
      try {
        const r = await posta(`/api/snajp-support/agent/forslag/${encodeURIComponent(forslagId)}/${handling}`, {});
        if (!r.ok) throw new Error(`Testchatt: forslag svarade ${r.status}`);
        andra<ForslagKort>(kortId, (k) => ({ ...k, status: handling === "godkann" ? "sparat" : handling === "arende" ? "arende" : "avfardat" }));
      } catch (e) {
        console.error(e);
        andra<ForslagKort>(kortId, (k) => ({ ...k, status: "fel" }));
      }
    },
    [andra]
  );

  // ---- Sändningen (SU-070 till SU-073) ---------------------------------------------------------

  const skicka = useCallback(
    async (fraga: string) => {
      if (!kanSkicka(fraga, upptagen) || !verktyg.fraga || lasrollSvar) return;
      const trimmad = fraga.trim();
      // Samma text som nyss inte kom fram är ett omförsök: samma klient-id och bild, ingen andra bubbla.
      const omforsok = misslyckat.current?.text === trimmad ? misslyckat.current : null;
      const klientId = omforsok?.klientId ?? nyttId();
      const bilden = omforsok ? omforsok.bild : bild;
      misslyckat.current = null;
      if (!omforsok) lagg({ id: nyttId(), slag: "egen", text: trimmad, bild: bilden });
      setVarde("");
      setBild(null);
      setUpptagen(true);
      setFas(null);
      let mottaget = false;
      try {
        const kropp = chattkropp({ fraga: trimmad, klientId, sessionId: sessionsId(SESSIONSNYCKEL), bild: bilden });
        let utfall = null as ReturnType<typeof tolkaSandsvar> | null;
        // Kallstart: offline görs om en gång, med en förklarande text i väntbubblan (SU-072).
        for (let forsok = 0; ; forsok += 1) {
          const r = await posta("/api/snajp-support/testchatt", kropp, 45_000);
          utfall = tolkaSandsvar(r.status, await lasJson(r));
          if (utfall.slag !== "offline" || forsok >= SAND_OMFORSOK_MS.length) break;
          setVaknar(true);
          await vila(SAND_OMFORSOK_MS[forsok]);
          if (!alive.current) return;
        }
        setVaknar(false);
        if (utfall.slag === "offline") {
          setOffline(true);
          system(utfall.text);
          return;
        }
        if (utfall.slag === "lasroll") {
          setLasrollSvar(true);
          return;
        }
        if (utfall.slag === "ej_aktiverad") {
          lagg({ id: nyttId(), slag: "ej_aktiverad" });
          return;
        }
        if (utfall.slag === "fel") throw new Visbart(utfall.text ?? slumpad(FELTEXTER));
        mottaget = true;

        const url = `/api/snajp-support/testchatt/jobb/${encodeURIComponent(utfall.jobId)}`;
        for (let forsok = 0; forsok < POLL_FORSOK; forsok += 1) {
          await vila(pollpaus(forsok));
          if (!alive.current) return;
          const jobb = await hamtaJobb(url);
          if (!alive.current) return;
          if (jobb.slag === "borta") throw new Visbart(slumpad(FELTEXTER));
          if (jobb.slag === "skur") {
            await vila(5000);
            continue;
          }
          if (jobb.slag === "offline") {
            setOffline(true);
            system(jobb.text);
            return;
          }
          if (jobb.slag === "vantar") {
            if (jobb.fas) setFas(jobb.fas);
            continue;
          }
          if (jobb.slag === "misslyckat") {
            // En känd kod har sin text på båda språken; annars backendens mening, och reserven.
            const reserv = slumpad(FELTEXTER);
            const kand = jobb.kod && Object.prototype.hasOwnProperty.call(KUNDFELKODER, jobb.kod) ? KUNDFELKODER[jobb.kod] : null;
            throw new Visbart(kand ?? (jobb.text ? backendtext(jobb.text, reserv) : reserv));
          }
          setOffline(false);
          // Ett tomt svar: en människa äger samtalet och agenten tiger. Ingen tom bubbla (SU-078).
          if (jobb.svar) lagg({ id: nyttId(), slag: "agent", text: jobb.svar, runId: jobb.runId });
          if (jobb.overlamnad) startaPollning();
          void uppdateraForslag();
          return;
        }
        throw new Visbart(slumpad(TIMEOUT_TEXTER));
      } catch (e) {
        // Tekniska detaljer går till konsolen, aldrig till bubblan (SU-073).
        if (!(e instanceof Visbart)) console.error(e);
        system(e instanceof Visbart ? e.besked : slumpad(FELTEXTER));
      } finally {
        setUpptagen(false);
        setVaknar(false);
        setFas(null);
        if (!mottaget) {
          // Frågan kom aldrig fram: texten tillbaka i fältet, och nästa försök känns igen som samma fråga.
          misslyckat.current = { text: trimmad, klientId, bild: bilden };
          setVarde((nu) => nu || trimmad);
        }
      }
    },
    [bild, lagg, lasrollSvar, startaPollning, system, upptagen, uppdateraForslag, verktyg.fraga]
  );

  // ---- Bilden (SU-074) -------------------------------------------------------------------------

  const valjBild = useCallback(async (fil: File) => {
    if (!fil.type.startsWith("image/")) return;
    try {
      setBild(await bildTillDataUrl(fil));
    } catch (e) {
      console.error(e);
      setBild(null);
    }
  }, []);

  // ---- Dokument till kunskapsbasen (SU-082) ----------------------------------------------------

  const laggTillIKb = useCallback(
    async (kort: KbKort) => {
      andra<KbKort>(kort.id, (k) => ({ ...k, status: "sparar", fel: null }));
      try {
        // Samma väg som kunskapsbasen i inställningarna. Klicket här är godkännandet: agenten skriver aldrig själv.
        const r = await posta("/api/snajp-support/kb", { articles: [{ title: kort.titel, content: kort.innehall }] });
        if (!r.ok) {
          const k = await lasJson(r);
          const reserv: Text = { sv: "Texten gick inte att spara. Försök igen om en stund.", en: "The text could not be saved. Try again in a moment." };
          const detalj = typeof k?.detail === "string" ? k.detail : null;
          const fel: Text =
            r.status === 422 && !detalj
              ? { sv: "Texten passar inte kunskapsbasen: rubriken ska vara 3 till 200 tecken och texten 10 till 8 000.", en: "The text does not fit the knowledge base: the title must be 3 to 200 characters and the text 10 to 8,000." }
              : detalj
                ? backendtext(detalj, reserv)
                : reserv;
          andra<KbKort>(kort.id, (x) => ({ ...x, status: "fel", fel }));
          return;
        }
        andra<KbKort>(kort.id, (x) => ({ ...x, status: "sparad" }));
      } catch (e) {
        console.error(e);
        andra<KbKort>(kort.id, (x) => ({ ...x, status: "fel", fel: { sv: "Texten gick inte att spara. Försök igen om en stund.", en: "The text could not be saved. Try again in a moment." } }));
      }
    },
    [andra]
  );

  const valjKbFil = useCallback(
    async (fil: File) => {
      const slag = kbFilslag(fil.name, LÄSBARA);
      if (slag === "stods_inte") {
        system({
          sv: `Filformatet stöds inte. Läsbara format är ${LÄSBARA.join(", ")} och PDF.`,
          en: `The file format is not supported. Readable formats are ${LÄSBARA.join(", ")} and PDF.`
        });
        return;
      }
      if (slag === "text") {
        // Läses i webbläsaren och går bara till kortet, aldrig in i frågan.
        const innehall = (await fil.text()).trim();
        if (!innehall) {
          system({ sv: `${fil.name} verkar vara tom och lades inte till.`, en: `${fil.name} seems to be empty and was not added.` });
          return;
        }
        lagg({ id: nyttId(), slag: "kb", kalla: "text", filnamn: fil.name, titel: titelUrFilnamn(fil.name), innehall, status: "forhandsvisning" });
        return;
      }
      if (pdfForStor(fil.size)) {
        system({ sv: `${fil.name} är för stor. Taket för PDF är ungefär 8 MB.`, en: `${fil.name} is too large. The limit for PDF is about 8 MB.` });
        return;
      }
      const id = nyttId();
      lagg({ id, slag: "kb", kalla: "pdf", filnamn: fil.name, titel: titelUrFilnamn(fil.name), innehall: "", status: "extraherar" });
      const reserv: Text = { sv: "PDF:en gick inte att läsa. Prova en annan fil, eller klistra in texten.", en: "The PDF could not be read. Try another file, or paste the text." };
      try {
        const dataUrl = await new Promise<string>((ok, nej) => {
          const r = new FileReader();
          r.onload = () => ok(String(r.result));
          r.onerror = () => nej(new Error("Testchatt: PDF gick inte att lasa i webblasaren"));
          r.readAsDataURL(fil);
        });
        const r = await posta("/api/snajp-support/kb/extrahera", { filename: fil.name, data_url: dataUrl }, 60_000);
        const k = await lasJson(r);
        if (!r.ok) {
          const detalj = typeof k?.detail === "string" ? k.detail : null;
          andra<KbKort>(id, (x) => ({ ...x, status: "fel", fel: detalj ? backendtext(detalj, reserv) : reserv }));
          return;
        }
        const varning = typeof k?.varning === "string" && k.varning ? backendtext(k.varning, { sv: "", en: "Read the preview carefully before you add it: the text layer looks thin." }) : null;
        andra<KbKort>(id, (x) => ({ ...x, status: "forhandsvisning", innehall: typeof k?.text === "string" ? k.text : "", sidor: typeof k?.sidor === "number" ? k.sidor : undefined, varning }));
      } catch (e) {
        console.error(e);
        andra<KbKort>(id, (x) => ({ ...x, status: "fel", fel: reserv }));
      }
    },
    [andra, lagg, system]
  );

  // ---- Återkopplingen (SU-081) -----------------------------------------------------------------

  const satt = useCallback((id: string, f: Partial<Feedback>) => setFeedback((nu) => ({ ...nu, [id]: { ...(nu[id] ?? { fas: "vila" }), ...f } })), []);
  const skickaFeedback = useCallback(
    async (id: string, runId: string, verdict: "good" | "bad", rattning?: string) => {
      satt(id, { fas: "skickar" });
      try {
        const r = await posta("/api/snajp-support/agent/feedback", { run_id: runId, verdict, corrected_output: rattning?.trim() ? rattning.trim() : undefined });
        if (!r.ok) throw new Error(`Testchatt: feedback svarade ${r.status}`);
        satt(id, { fas: "skickad" });
      } catch (e) {
        console.error(e);
        satt(id, { fas: "fel" });
      }
    },
    [satt]
  );

  // ---- Det som ritas ---------------------------------------------------------------------------

  const avstangd = lasrollSvar ? text(LASROLL_TEXT) : verktyg.fraga ? null : lasratt.skal;
  const kundskal = kundratt.skal ?? text(LASROLL_TEXT);

  const flode: Chattinlagg[] = useMemo(
    () =>
      inlagg.map((i): Chattinlagg => {
        if (i.slag === "egen") return { id: i.id, slag: "egen", text: i.text, bild: i.bild };
        if (i.slag === "medarbetare") return i;
        if (i.slag === "system") return { id: i.id, slag: "system", text: text(i.text) };
        if (i.slag === "ej_aktiverad") return { id: i.id, slag: "kort", innehall: <div className="w-full"><ArbetsytanAktiveras yta={text({ sv: "Testchatten", en: "The test chat" })} /></div> };
        if (i.slag === "kb") return { id: i.id, slag: "kort", innehall: <KbKortVy kort={i} far={verktyg.dokument} skal={kundskal} onLaggTill={() => void laggTillIKb(i)} /> };
        if (i.slag === "forslag") return { id: i.id, slag: "kort", innehall: <ForslagKortVy kort={i} far={verktyg.forslagsval} skal={kundskal} onBeslut={(h) => void avgorForslag(i.id, i.forslagId, h)} /> };
        const runId = i.runId;
        return {
          id: i.id,
          slag: "agent",
          text: i.text,
          // Tummarna bara på ett svar som bär ett run_id (SU-081).
          under: runId ? (
            <Tummar
              id={i.id}
              lage={feedback[i.id] ?? { fas: "vila" }}
              far={verktyg.tummar}
              skal={kundskal}
              onBra={() => void skickaFeedback(i.id, runId, "good")}
              onOppna={() => satt(i.id, { fas: "rattar" })}
              onText={(t) => satt(i.id, { text: t })}
              onSkicka={() => void skickaFeedback(i.id, runId, "bad", feedback[i.id]?.text)}
              onHoppaOver={() => void skickaFeedback(i.id, runId, "bad")}
            />
          ) : undefined
        };
      }),
    [avgorForslag, feedback, inlagg, kundskal, laggTillIKb, satt, skickaFeedback, text, verktyg.dokument, verktyg.forslagsval, verktyg.tummar]
  );

  const vantar = upptagen ? text(vaknar ? VAKNAR : fastext(fas)) : null;
  const arbetsyta = workspaceName ?? text({ sv: "Din arbetsyta", en: "Your workspace" });

  const tomt = aterhamtar ? (
    <div role="status" className="m-auto inline-flex items-center gap-2 text-[0.875rem] text-ink-muted">
      <span aria-hidden className="inline-flex">
        <Spinner size="sm" aria-label={text({ sv: "Hämtar samtalet", en: "Loading the conversation" })} />
      </span>
      {text({ sv: "Hämtar samtalet", en: "Loading the conversation" })}
    </div>
  ) : (
    <div className="m-auto flex max-w-lg flex-col items-center gap-5 py-4 text-center">
      <Objektikon objekt="testchatt" storlek={32} />
      <p className="text-[0.9375rem] leading-6 text-ink2">
        {text({
          sv: "Testa agenten mot din egen kunskapsbas. Körningar här märks som test och räknas inte som kundtrafik.",
          en: "Test the agent against your own knowledge base. Runs here are marked as test and do not count as customer traffic."
        })}
      </p>
      <div className="flex flex-wrap justify-center gap-2">
        {STARTFRAGOR.map((f) => (
          <Button key={f.sv} variant="secondary" size="sm" label={text(f)} isDisabled={Boolean(avstangd)} tooltip={avstangd ?? undefined} onClick={() => void skicka(text(f))} />
        ))}
      </div>
    </div>
  );

  return (
    <Sida
      objekt="testchatt"
      rubrik={text({ sv: "Testchatt", en: "Test chat" })}
      utfyllnad="tavla"
      vyrad={
        // AI-upplysningen står alltid ovanför samtalet (AI-förordningen art. 50.1), kod och inte modellens ord (SU-076).
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.875rem] leading-5">
          <Prick ton={offline ? "fara" : "mossa"} pulserar={!offline} />
          <span className="font-semibold text-ink">Snajp Support</span>
          <span className="text-ink-muted">
            {text({ sv: "AI-assistent", en: "AI assistant" })} · {offline ? text({ sv: "Offline", en: "Offline" }) : text({ sv: "Online", en: "Online" })}
            {/* Arbetsytans namn i stället för ett varumärke: i test finns bara arbetsytan. */}
            <span className="hidden md:inline"> · {arbetsyta}</span>
          </span>
        </span>
      }
    >
      <Chattvy
        etikett={text({ sv: "Samtal med supportagenten", en: "Conversation with the support agent" })}
        inlagg={flode}
        vantar={vantar}
        tomt={tomt}
        varde={varde}
        onVarde={setVarde}
        onSkicka={(t) => void skicka(t)}
        upptagen={upptagen}
        avstangd={avstangd}
        maxLangd={MAX_FRAGA}
        bild={bild}
        onValjBild={(f) => void valjBild(f)}
        onTaBortBild={() => setBild(null)}
        verktyg={
          <>
            <input
              ref={kbFilRef}
              type="file"
              accept={[...LÄSBARA, ".pdf"].join(",")}
              hidden
              onChange={(e) => {
                const fil = e.target.files?.[0];
                e.target.value = "";
                if (fil) void valjKbFil(fil);
              }}
            />
            <Button
              variant="secondary"
              isIconOnly
              label={text({ sv: "Lägg till dokument i kunskapsbasen", en: "Add a document to the knowledge base" })}
              tooltip={avstangd ?? (verktyg.dokument ? text({ sv: "Textfil eller PDF till kunskapsbasen", en: "Text file or PDF to the knowledge base" }) : kundskal)}
              icon={<Icon icon={FileText} size="sm" />}
              isDisabled={Boolean(avstangd) || !verktyg.dokument}
              onClick={() => kbFilRef.current?.click()}
            />
          </>
        }
      />
    </Sida>
  );
}

/** Tumme upp skickar direkt; tumme ned öppnar rättningen (SU-081). */
function Tummar({
  id,
  lage,
  far,
  skal,
  onBra,
  onOppna,
  onText,
  onSkicka,
  onHoppaOver
}: Readonly<{
  id: string;
  lage: Feedback;
  far: boolean;
  skal: string;
  onBra: () => void;
  onOppna: () => void;
  onText: (t: string) => void;
  onSkicka: () => void;
  onHoppaOver: () => void;
}>) {
  const { text } = useLocale();
  if (lage.fas === "skickad") {
    return (
      <p role="status" className="inline-flex items-center gap-1.5 text-[0.8125rem] text-ink-muted">
        <Icon icon={Check} size="xsm" color="inherit" />
        {text({ sv: "Återkopplingen är sparad. Nästa testsvar tar hänsyn till den.", en: "The feedback is saved. The next test answer takes it into account." })}
      </p>
    );
  }
  const skickar = lage.fas === "skickar";
  return (
    <div className="flex w-full max-w-[min(85%,40rem)] flex-col gap-2">
      <div className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          isIconOnly
          label={text({ sv: "Bra svar", en: "Good answer" })}
          tooltip={far ? text({ sv: "Bra svar", en: "Good answer" }) : skal}
          icon={<Icon icon={ThumbsUp} size="sm" />}
          isDisabled={!far || skickar}
          onClick={onBra}
        />
        <Button
          variant="ghost"
          size="sm"
          isIconOnly
          label={text({ sv: "Dåligt svar", en: "Bad answer" })}
          tooltip={far ? text({ sv: "Dåligt svar", en: "Bad answer" }) : skal}
          icon={<Icon icon={ThumbsDown} size="sm" />}
          isDisabled={!far || skickar}
          onClick={onOppna}
        />
        {lage.fas === "fel" ? (
          <span role="status" className="ml-1 text-[0.8125rem] text-danger">
            {text({ sv: "Kunde inte skicka. Försök igen.", en: "Could not send. Try again." })}
          </span>
        ) : null}
      </div>
      {lage.fas === "rattar" || (lage.fas === "skickar" && lage.text != null) ? (
        <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4" id={`rattning-${id}`}>
          <TextArea
            label={text({ sv: "Vad borde agenten ha svarat? (frivilligt)", en: "What should the agent have answered? (optional)" })}
            value={lage.text ?? ""}
            onChange={(v) => onText(v)}
            rows={3}
            htmlMaxLength={MAX_RATTNING}
            isDisabled={skickar}
          />
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" size="sm" label={text({ sv: "Skicka rättning", en: "Send correction" })} isLoading={skickar} onClick={onSkicka} />
            <Button variant="secondary" size="sm" label={text({ sv: "Hoppa över", en: "Skip" })} isDisabled={skickar} onClick={onHoppaOver} />
          </div>
        </div>
      ) : null}
    </div>
  );
}

/** En textfil eller PDF på väg in i kunskapsbasen: det som lästes ut, och ett klick (SU-082). */
function KbKortVy({ kort, far, skal, onLaggTill }: Readonly<{ kort: KbKort; far: boolean; skal: string; onLaggTill: () => void }>) {
  const { text } = useLocale();
  return (
    <div className="crm-kallkort flex w-full max-w-[min(90%,40rem)] flex-col gap-3 rounded-[16px] p-4 text-[0.875rem] leading-6">
      <div className="flex min-w-0 items-center gap-2">
        <Badge variant="neutral" label={kort.kalla === "pdf" ? "PDF" : text({ sv: "Textfil", en: "Text file" })} />
        <span className="min-w-0 truncate text-ink2">{kort.filnamn}</span>
      </div>
      {kort.status === "extraherar" ? (
        <p role="status" className="inline-flex items-center gap-2 text-ink-muted">
          <span aria-hidden className="inline-flex">
            <Spinner size="sm" aria-label={text({ sv: "Läser ut texten", en: "Extracting the text" })} />
          </span>
          {text({ sv: "Läser ut texten…", en: "Extracting the text…" })}
        </p>
      ) : kort.status === "fel" && !kort.innehall ? (
        <p role="status" className="text-danger">
          {kort.fel ? text(kort.fel) : null}
        </p>
      ) : (
        <>
          <span className="font-semibold text-ink">{kort.titel}</span>
          {kort.varning ? <p className="text-warning">{text(kort.varning)}</p> : null}
          <div className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-[10px] bg-paper px-3 py-2 text-ink2" tabIndex={0} aria-label={text({ sv: "Texten som lästes ut", en: "The extracted text" })}>
            {kort.innehall || text({ sv: "(ingen text hittades i filen)", en: "(no text found in the file)" })}
          </div>
          {kort.sidor ? (
            <span className="text-[0.8125rem] text-ink-muted">
              {kort.sidor === 1 ? text({ sv: "1 sida", en: "1 page" }) : text({ sv: `${kort.sidor} sidor`, en: `${kort.sidor} pages` })}
            </span>
          ) : null}
          <div role="status" className="flex flex-wrap items-center gap-3">
            {kort.status === "sparad" ? (
              <span className="inline-flex items-center gap-1.5 text-ink2">
                <Prick ton="mossa" />
                {text({ sv: "Tillagt i kunskapsbasen.", en: "Added to the knowledge base." })}
              </span>
            ) : (
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Lägg till i kunskapsbasen", en: "Add to knowledge base" })}
                icon={<Icon icon={Check} size="sm" />}
                isLoading={kort.status === "sparar"}
                isDisabled={!far}
                tooltip={far ? undefined : skal}
                onClick={onLaggTill}
              />
            )}
            {kort.status === "fel" && kort.fel ? <span className="text-danger">{text(kort.fel)}</span> : null}
          </div>
        </>
      )}
    </div>
  );
}

/** Agentens förslag i flödet: öppna som ärende, spara som kunskapsartikel eller avfärda (SU-083). */
function ForslagKortVy({
  kort,
  far,
  skal,
  onBeslut
}: Readonly<{ kort: ForslagKort; far: boolean; skal: string; onBeslut: (h: "godkann" | "avfard" | "arende") => void }>) {
  const { text } = useLocale();
  const arbetar = kort.status === "sparar" || kort.status === "avfardar";
  const avgjort = kort.status === "arende" || kort.status === "sparat" || kort.status === "avfardat";
  return (
    <div className="crm-kallkort flex w-full max-w-[min(90%,40rem)] flex-col gap-3 rounded-[16px] p-4 text-[0.875rem] leading-6">
      <div className="flex items-center gap-2">
        <Objektikon ikon={Lightbulb} ton="ockra" storlek={24} />
        <span className="font-medium text-ink2">{text({ sv: "Agenten behöver undersöka det här innan den svarar", en: "The agent needs to look into this before it answers" })}</span>
      </div>
      <div className="flex flex-col gap-1">
        <span className="font-semibold text-ink">{kort.rubrik}</span>
        {kort.brodtext ? <span className="whitespace-pre-wrap text-ink2">{kort.brodtext}</span> : null}
      </div>
      <div role="status" className="flex flex-wrap items-center gap-2">
        {kort.status === "arende" ? (
          <span className="inline-flex items-center gap-1.5 text-ink2">
            <Prick ton="mossa" />
            {text({ sv: "Öppnat som ärende, att återkomma till när ni har underlag att svara med.", en: "Opened as a case, to come back to when you have source material to answer with." })}
          </span>
        ) : kort.status === "sparat" ? (
          <span className="inline-flex items-center gap-1.5 text-ink2">
            <Prick ton="mossa" />
            {text({ sv: "Sparad som kunskapsartikel.", en: "Saved as a knowledge article." })}
          </span>
        ) : kort.status === "avfardat" ? (
          <span className="text-ink-muted">{text({ sv: "Avfärdat.", en: "Dismissed." })}</span>
        ) : null}
        {!avgjort ? (
          <>
            <Button variant="primary" size="sm" label={text({ sv: "Öppna som ärende", en: "Open as case" })} isLoading={kort.status === "sparar"} isDisabled={!far || arbetar} tooltip={far ? undefined : skal} onClick={() => onBeslut("arende")} />
            <Button variant="secondary" size="sm" label={text({ sv: "Spara som kunskapsartikel", en: "Save as knowledge article" })} isDisabled={!far || arbetar} tooltip={far ? undefined : skal} onClick={() => onBeslut("godkann")} />
            <Button variant="ghost" size="sm" label={text({ sv: "Avfärda", en: "Dismiss" })} isLoading={kort.status === "avfardar"} isDisabled={!far || arbetar} tooltip={far ? undefined : skal} onClick={() => onBeslut("avfard")} />
          </>
        ) : null}
        {kort.status === "fel" ? <span className="w-full text-danger">{text({ sv: "Kunde inte spara. Försök igen.", en: "Could not save. Try again." })}</span> : null}
      </div>
    </div>
  );
}
