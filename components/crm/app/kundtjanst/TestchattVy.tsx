"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, FileText, Lightbulb, MessageSquarePlus, ThumbsDown, ThumbsUp } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Chattvy, type Chattinlagg } from "@/components/crm/app/Chattvy";
import { Objektikon, Prick, useSkrivratt } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Sida } from "@/components/crm/app/Sida";
import { LÄSBARA } from "@/components/settings/Kunskapsbas";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import {
  FELTEXTER,
  KB_MAX_ARTIKLAR,
  KB_RUBRIK_MAX,
  KB_RUBRIK_MIN,
  KB_TEXT_MAX,
  KB_TEXT_MIN,
  MAX_FRAGA,
  MAX_RATTNING,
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
  kandText,
  kanSkicka,
  kbArtiklar,
  kbFilslag,
  nastaSandning,
  nedskalning,
  nyaForslag,
  nyaMedarbetarsvar,
  pdfForStor,
  sammanfoga,
  samtalspollning,
  skickaOchVanta,
  slumpad,
  titelUrFilnamn,
  type KbHinder,
  type Miljo,
  type Misslyckad,
  type RaForslag,
  type Samtalssvar,
  type Text
} from "@/lib/crm/chatt";
import { kvarAttFyllaI } from "@/lib/crm/larande";
import { useLocale } from "@/lib/i18n";
import { glomSessionsId, harSessionsId, sessionsId } from "@/lib/sessionslagring";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { useArendegrans, useArendeText, useArendetakText } from "@/components/crm/app/testlage/TestlageKalla";

/** Startfrågorna i testchatten: de passar vilket bolag som helst (SU-075). */
const STARTFRAGOR: Text[] = [
  { sv: "Vad kan ni hjälpa mig med?", en: "What can you help me with?" },
  { sv: "Vad kostar det?", en: "What does it cost?" },
  { sv: "Hur kommer jag igång?", en: "How do I get started?" },
  { sv: "Hur kommer jag i kontakt med er?", en: "How do I get in touch with you?" }
];

/**
 * Kortet med en fil på väg in i kunskapsbasen (SU-082): förhandsvisning först, ett klick sist.
 * Rubriken går att rätta i kortet, och en text längre än backendens 8000 tecken
 * sparas som flera artiklar (`kbArtiklar`).
 */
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

/** Agentens förslag i flödet (SU-083). Varje handling har sin egen väntstatus, så att rätt knapp snurrar. */
type ForslagKort = {
  id: string;
  slag: "forslag";
  forslagId: string;
  rubrik: string;
  brodtext: string;
  status: "oppet" | "oppnar" | "sparar" | "avfardar" | "sparat" | "avfardat" | "arende" | "fel";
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
  | KbKort
  | ForslagKort;

type Feedback = { fas: "vila" | "rattar" | "skickar" | "skickad" | "fel"; text?: string };

/** Id för ett inlägg i flödet (inte klient-id:t, som `nastaSandning` ger). */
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

/** Varför dokumentkortet inte kan sparas som det står (backendens gränser, SU-082). */
function hindertext(hinder: KbHinder, delar: number): Text {
  switch (hinder) {
    case "rubrik_kort":
      return { sv: `Rubriken behöver minst ${KB_RUBRIK_MIN} tecken.`, en: `The title needs at least ${KB_RUBRIK_MIN} characters.` };
    case "rubrik_lang":
      return { sv: `Rubriken får vara högst ${KB_RUBRIK_MAX} tecken.`, en: `The title can be at most ${KB_RUBRIK_MAX} characters.` };
    case "text_kort":
      return { sv: `Texten behöver minst ${KB_TEXT_MIN} tecken.`, en: `The text needs at least ${KB_TEXT_MIN} characters.` };
    case "for_manga":
      return {
        sv: `Texten blir ${delar} delar, och högst ${KB_MAX_ARTIKLAR} går att lägga till på en gång. Dela upp filen och lägg till den i omgångar.`,
        en: `The text becomes ${delar} parts, and at most ${KB_MAX_ARTIKLAR} can be added at once. Split the file and add it in rounds.`
      };
    default:
      return { sv: "Det finns ingen text att lägga till.", en: "There is no text to add." };
  }
}

/** Läsrollens förklaring när proxyn svarat 403 innan vyn visste om rollen. */
const LASROLL_TEXT: Text = { sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." };

/**
 * Testchatten (steg 5.8, `/dashboard/support/testchatt`, SU-007 och SU-070 till SU-088):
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
  // Arbetsytan är inte kopplad till agenterna (SU-008): ett läge i stället för det tomma läget, och fältet stängt.
  const [ejAktiverad, setEjAktiverad] = useState(false);

  // Testläget (steg 7 C, TESTLAGE.md § 1.4): högst 10 supportärenden per dygn och 5 meddelanden från kunden per
  // ärende. Ett nytt samtal är ett nytt ärende. Meddelandena räknas ur samtalets egna (kundens) meddelanden,
  // inte ur ett anrop; backenden räknar ändå själv och svarar 429 om gränsen nåtts.
  const { lasOm } = useTestlage();
  const arende = useArendegrans();
  const arendetak = useArendetakText();
  const arendetext = useArendeText();
  // En bubbla vars fråga aldrig kom fram (nätfel, ett tak i proxyn eller backenden) räknas inte: backenden
  // har inte räknat den, och annars stängs fältet så att frågan inte går att skicka om.
  const [ejFramme, setEjFramme] = useState<ReadonlySet<string>>(() => new Set());
  const misslyckadBubbla = useRef<string | null>(null);
  const egna = inlagg.filter((i) => i.slag === "egen" && !ejFramme.has(i.id)).length;
  const egnaRef = useRef(egna);
  egnaRef.current = egna;
  const meddelandenSlut = arende.aktiv && egna >= arende.maxMeddelanden;
  // Ett nytt ärende går inte att starta när dygnets är gjorda; ett pågående samtal går att fortsätta.
  const nyttArendeStangt = arende.aktiv && arende.slut;
  const testlageStopp = useRef(false);
  testlageStopp.current = meddelandenSlut || (egna === 0 && nyttArendeStangt);

  const misslyckat = useRef<Misslyckad | null>(null);
  const oppnad = useRef(Date.now());
  const kandaForslag = useRef(new Set<string>());
  const visade = useRef(new Set<string>());
  const kbFilRef = useRef<HTMLInputElement>(null);

  // Väntetiderna i sändningskedjan, så att de kan rensas när vyn lämnas.
  const timrar = useRef(new Set<number>());
  useEffect(() => {
    const aktiva = timrar.current;
    return () => {
      aktiva.forEach((id) => window.clearTimeout(id));
      aktiva.clear();
    };
  }, []);
  const miljo = useMemo<Miljo>(
    () => ({
      hamta: (url, init, ms) => hamtaMedTidsgrans(url, init, ms),
      vila: (ms) =>
        new Promise<void>((ok) => {
          const id = window.setTimeout(() => {
            timrar.current.delete(id);
            ok();
          }, ms);
          timrar.current.add(id);
        }),
      levande: () => alive.current
    }),
    []
  );

  const lagg = useCallback((...nya: Inlagg[]) => setInlagg((nu) => [...nu, ...nya]), []);
  const andra = useCallback(<T extends Inlagg>(id: string, gor: (i: T) => T) => setInlagg((nu) => nu.map((i) => (i.id === id ? gor(i as T) : i))), []);
  const system = useCallback((t: Text) => lagg({ id: nyttId(), slag: "system", text: t }), [lagg]);

  // ---- Samtalet: överlämningen och omladdningen (SU-078, SU-079) -------------------------------

  const hamtaSamtal = useCallback(async (): Promise<Samtalssvar | null> => {
    try {
      const r = await posta("/api/snajp-support/testchatt/samtal", { customer_email: identitet(sessionsId(SESSIONSNYCKEL)) });
      if (!r.ok) return null;
      return (await lasJson(r)) as Samtalssvar | null;
    } catch {
      // En missad hämtning visas inte: nästa varv försöker igen.
      return null;
    }
  }, []);

  // En kedja i taget, städad när vyn lämnas (`samtalspollning` i lib/crm/chatt.ts).
  const pollning = useRef<ReturnType<typeof samtalspollning> | null>(null);
  useEffect(() => {
    const p = samtalspollning({
      hamta: hamtaSamtal,
      paSvar: (svar) => {
        const nya = nyaMedarbetarsvar(svar?.meddelanden ?? [], visade.current);
        if (!nya.length) return;
        nya.forEach((r) => visade.current.add(r.id));
        lagg(...nya.map((r): Inlagg => ({ id: r.id, slag: "medarbetare", text: r.content })));
      },
      klocka: { nu: () => Date.now(), satt: (gor, ms) => window.setTimeout(gor, ms), rensa: (id) => window.clearTimeout(id as number) }
    });
    pollning.current = p;
    return () => {
      p.stoppa();
      pollning.current = null;
    };
  }, [hamtaSamtal, lagg]);
  const startaPollning = useCallback(() => pollning.current?.starta(), []);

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
      // Bara supportens kunskapsartiklar: samma ändpunkt bär Iris marknadsinsikter (nyaForslag filtrerar).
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
      andra<ForslagKort>(kortId, (k) => ({ ...k, status: handling === "avfard" ? "avfardar" : handling === "arende" ? "oppnar" : "sparar" }));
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
      if (!kanSkicka(fraga, upptagen) || !verktyg.fraga || lasrollSvar || ejAktiverad) return;
      if (testlageStopp.current) return;
      // Samtalets första meddelande i vyn är (oftast) ett nytt ärende: läget läses om efteråt.
      const nyttArende = egnaRef.current === 0;
      const trimmad = fraga.trim();
      // Samma text och samma bild som nyss inte kom fram är ett omförsök: samma klient-id, ingen andra bubbla.
      // Bytt eller borttagen bild är en ny fråga, med den bild som står i förhandsvisningen nu (SU-074).
      const bilden = bild;
      const { klientId, omforsok } = nastaSandning(misslyckat.current, trimmad, bilden);
      misslyckat.current = null;
      // Bubblan den här sändningen hör till: en ny, eller den som inte kom fram förra gången.
      const forsokt = omforsok ? misslyckadBubbla.current : null;
      misslyckadBubbla.current = null;
      const bubbla = omforsok ? null : nyttId();
      const denna = bubbla ?? forsokt;
      if (bubbla) lagg({ id: bubbla, slag: "egen", text: trimmad, bild: bilden });
      setVarde("");
      setBild(null);
      setUpptagen(true);
      setFas(null);
      const u = await skickaOchVanta({
        kropp: chattkropp({ fraga: trimmad, klientId, sessionId: sessionsId(SESSIONSNYCKEL), bild: bilden }),
        miljo,
        vaknar: setVaknar,
        fas: setFas
      });
      if (u.slag === "avbruten" || !alive.current) return;
      setUpptagen(false);
      setVaknar(false);
      setFas(null);
      // Omförsöket räknas igen tills motsatsen visat sig nedan.
      if (forsokt) setEjFramme((nu) => { const kvar = new Set(nu); kvar.delete(forsokt); return kvar; });
      // Testläget: ett nytt ärende, eller en spärr (429), ändrar vad som är kvar i dag.
      if (nyttArende || u.slag === "fel") lasOm();

      if (u.slag === "svar") {
        setOffline(false);
        // Ett tomt svar: en människa äger samtalet och agenten tiger. Ingen tom bubbla (SU-078).
        if (u.svar) lagg({ id: nyttId(), slag: "agent", text: u.svar, runId: u.runId });
        if (u.overlamnad) startaPollning();
        void uppdateraForslag();
        return;
      }
      if (u.slag === "lasroll") {
        setLasrollSvar(true);
        return;
      }
      if (u.slag === "ej_aktiverad") {
        // Frågan kom aldrig fram: bubblan tas bort, och läget ersätter det tomma läget.
        if (bubbla) setInlagg((nu) => nu.filter((i) => i.id !== bubbla));
        setEjAktiverad(true);
        return;
      }
      if (u.slag === "offline") {
        setOffline(true);
        system(u.text);
      } else if (u.slag === "tidsgrans") {
        system(slumpad(TIMEOUT_TEXTER));
      } else {
        // Tekniska detaljer går till konsolen, aldrig till bubblan (SU-073).
        if (u.orsak) console.error(u.orsak);
        system(u.text ?? slumpad(FELTEXTER));
      }
      if ((u.slag === "offline" || u.slag === "fel") && !u.mottaget) {
        // Frågan kom aldrig fram: texten och bilden tillbaka, och nästa försök känns igen som samma fråga.
        misslyckat.current = { text: trimmad, bild: bilden, klientId };
        if (denna) {
          misslyckadBubbla.current = denna;
          setEjFramme((nu) => new Set(nu).add(denna));
        }
        setVarde((nu) => nu || trimmad);
        setBild((nu) => nu ?? bilden);
      }
    },
    [bild, ejAktiverad, lagg, lasOm, lasrollSvar, miljo, startaPollning, system, upptagen, uppdateraForslag, verktyg.fraga]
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
    async (kort: KbKort, artiklar: { title: string; content: string }[]) => {
      if (!artiklar.length) return;
      andra<KbKort>(kort.id, (k) => ({ ...k, status: "sparar", fel: null }));
      try {
        // Samma väg som kunskapsbasen i inställningarna. Klicket här är godkännandet: agenten skriver aldrig själv.
        // En lång text går som flera artiklar i samma anrop (högst 50, prövat i kortet).
        const r = await posta("/api/snajp-support/kb", { articles: artiklar });
        if (!r.ok) {
          const k = await lasJson(r);
          const reserv: Text = { sv: "Texten gick inte att spara. Försök igen om en stund.", en: "The text could not be saved. Try again in a moment." };
          const detalj = typeof k?.detail === "string" ? k.detail : null;
          const fel: Text =
            r.status === 422 && !detalj
              ? { sv: "Texten passar inte kunskapsbasen: rubriken ska vara 3 till 200 tecken och texten 10 till 8 000.", en: "The text does not fit the knowledge base: the title must be 3 to 200 characters and the text 10 to 8,000." }
              : detalj
                ? (kandText(detalj) ?? reserv)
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
          // Bara backendens kända meningar visas; en okänd kan vara teknisk och ger reserven.
          const detalj = typeof k?.detail === "string" ? kandText(k.detail) : null;
          andra<KbKort>(id, (x) => ({ ...x, status: "fel", fel: detalj ?? reserv }));
          return;
        }
        const varning =
          typeof k?.varning === "string" && k.varning
            ? backendtext(k.varning, { sv: "", en: "Read the preview carefully before you add it." })
            : null;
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

  const andraTitel = useCallback(
    (id: string, titel: string) => andra<KbKort>(id, (k) => ({ ...k, titel, ...(k.status === "fel" ? { status: "forhandsvisning" as const, fel: null } : {}) })),
    [andra]
  );

  // ---- Det som ritas ---------------------------------------------------------------------------

  const avstangd = lasrollSvar
    ? text(LASROLL_TEXT)
    : !verktyg.fraga
      ? lasratt.skal
      : ejAktiverad
        ? text({ sv: "Du kan skriva här när arbetsytan är aktiverad.", en: "You can write here once the workspace is activated." })
        : meddelandenSlut
          ? text({
              sv: `Det här ärendet har ${arende.maxMeddelanden} meddelanden, som är gränsen i testläget. Starta ett nytt samtal för att fortsätta.`,
              en: `This case has ${arende.maxMeddelanden} messages, which is the limit in test mode. Start a new conversation to continue.`
            })
          : egna === 0 && nyttArendeStangt
            ? arendetak(arende)
            : null;
  const kundskal = kundratt.skal ?? text(LASROLL_TEXT);

  // Testlägets rad under fältet: ärenden kvar i dag och gränsen per ärende, och i ett pågående samtal
  // hur många meddelanden som är kvar i det.
  const testlagestips = arende.aktiv
    ? egna > 0
      ? `${arendetext(arende)} ${text({ sv: `${arende.maxMeddelanden - egna} av ${arende.maxMeddelanden} meddelanden kvar i det här ärendet.`, en: `${arende.maxMeddelanden - egna} of ${arende.maxMeddelanden} messages left in this case.` })}`
      : arendetext(arende)
    : undefined;

  /** Nytt samtal: en ny sessionsidentitet, alltså ett nytt ärende hos backenden. Det gamla samtalet finns kvar där. */
  const nyttSamtal = () => {
    glomSessionsId(SESSIONSNYCKEL);
    misslyckat.current = null;
    setInlagg([]);
    setFeedback({});
    setVarde("");
    setBild(null);
  };

  const flode: Chattinlagg[] = useMemo(
    () =>
      inlagg.map((i): Chattinlagg => {
        if (i.slag === "egen") return { id: i.id, slag: "egen", text: i.text, bild: i.bild };
        if (i.slag === "medarbetare") return i;
        if (i.slag === "system") return { id: i.id, slag: "system", text: text(i.text) };
        if (i.slag === "kb")
          return {
            id: i.id,
            slag: "kort",
            innehall: <KbKortVy kort={i} far={verktyg.dokument} skal={kundskal} onTitel={(t) => andraTitel(i.id, t)} onLaggTill={(a) => void laggTillIKb(i, a)} />
          };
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
    [andraTitel, avgorForslag, feedback, inlagg, kundskal, laggTillIKb, satt, skickaFeedback, text, verktyg.dokument, verktyg.forslagsval, verktyg.tummar]
  );

  const vantar = upptagen ? text(vaknar ? VAKNAR : fastext(fas)) : null;
  const arbetsyta = workspaceName ?? text({ sv: "Din arbetsyta", en: "Your workspace" });

  const tomt = ejAktiverad ? (
    <div className="m-auto w-full max-w-lg">
      <ArbetsytanAktiveras yta={text({ sv: "Testchatten", en: "The test chat" })} />
    </div>
  ) : aterhamtar ? (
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
        tips={testlagestips}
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
            {/* Testläget: vägen till ett nytt samtal (ett nytt ärende), bredvid fältet. Stängd med skäl och tid när dygnets ärenden är gjorda. */}
            {arende.aktiv && egna > 0 ? (
              <Button
                variant={meddelandenSlut ? "primary" : "secondary"}
                isIconOnly={!meddelandenSlut}
                label={text({ sv: "Nytt samtal", en: "New conversation" })}
                tooltip={nyttArendeStangt ? arendetak(arende) : text({ sv: "Ett nytt samtal är ett nytt ärende", en: "A new conversation is a new case" })}
                icon={<Icon icon={MessageSquarePlus} size="sm" />}
                isDisabled={upptagen || nyttArendeStangt || !verktyg.fraga}
                onClick={nyttSamtal}
              />
            ) : null}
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

/**
 * En textfil eller PDF på väg in i kunskapsbasen: det som lästes ut, rubriken att
 * rätta, och ett klick (SU-082). Backendens gränser prövas här (`kbArtiklar`):
 * en text över 8000 tecken blir flera artiklar, och det som inte går att spara
 * stänger knappen med skälet. Utan text finns ingen knapp.
 */
function KbKortVy({
  kort,
  far,
  skal,
  onTitel,
  onLaggTill
}: Readonly<{ kort: KbKort; far: boolean; skal: string; onTitel: (t: string) => void; onLaggTill: (artiklar: { title: string; content: string }[]) => void }>) {
  const { text } = useLocale();
  const plan = kbArtiklar(kort.titel, kort.innehall, (i, n) => text({ sv: `del ${i} av ${n}`, en: `part ${i} of ${n}` }));
  const rubrikfel = plan.hinder === "rubrik_kort" || plan.hinder === "rubrik_lang" ? text(hindertext(plan.hinder, plan.delar)) : null;
  const ovrigtHinder = plan.hinder && plan.hinder !== "text_tom" && !rubrikfel ? text(hindertext(plan.hinder, plan.delar)) : null;
  const sparar = kort.status === "sparar";
  const sparad = kort.status === "sparad";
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
          {kort.innehall ? (
            <TextInput
              label={text({ sv: "Rubrik i kunskapsbasen", en: "Title in the knowledge base" })}
              size="sm"
              value={kort.titel}
              onChange={(v) => onTitel(v)}
              isDisabled={!far || sparar || sparad}
              disabledMessage={!far ? skal : undefined}
              status={rubrikfel ? { type: "error", message: rubrikfel } : undefined}
            />
          ) : null}
          {kort.varning ? <p className="text-warning">{text(kort.varning)}</p> : null}
          <div className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-[10px] bg-paper px-3 py-2 text-ink2" tabIndex={0} aria-label={text({ sv: "Texten som lästes ut", en: "The extracted text" })}>
            {kort.innehall || text({ sv: "(ingen text hittades i filen)", en: "(no text found in the file)" })}
          </div>
          {kort.sidor || plan.delar > 1 ? (
            <span className="text-[0.8125rem] text-ink-muted">
              {kort.sidor ? (kort.sidor === 1 ? text({ sv: "1 sida", en: "1 page" }) : text({ sv: `${kort.sidor} sidor`, en: `${kort.sidor} pages` })) : null}
              {kort.sidor && plan.delar > 1 ? " · " : null}
              {plan.delar > 1
                ? text({
                    sv: `Längre än ${KB_TEXT_MAX.toLocaleString("sv-SE")} tecken: blir ${plan.delar} artiklar i kunskapsbasen, en per del.`,
                    en: `Longer than ${KB_TEXT_MAX.toLocaleString("en-GB")} characters: becomes ${plan.delar} articles in the knowledge base, one per part.`
                  })
                : null}
            </span>
          ) : null}
          {kort.innehall ? (
            <div role="status" className="flex flex-wrap items-center gap-3">
              {sparad ? (
                <span className="inline-flex items-center gap-1.5 text-ink2">
                  <Prick ton="mossa" />
                  {plan.delar > 1
                    ? text({ sv: `Tillagt i kunskapsbasen som ${plan.delar} artiklar.`, en: `Added to the knowledge base as ${plan.delar} articles.` })
                    : text({ sv: "Tillagt i kunskapsbasen.", en: "Added to the knowledge base." })}
                </span>
              ) : (
                <Button
                  variant="secondary"
                  size="sm"
                  label={text({ sv: "Lägg till i kunskapsbasen", en: "Add to knowledge base" })}
                  icon={<Icon icon={Check} size="sm" />}
                  isLoading={sparar}
                  isDisabled={!far || Boolean(plan.hinder)}
                  tooltip={!far ? skal : (rubrikfel ?? ovrigtHinder ?? undefined)}
                  onClick={() => onLaggTill(plan.artiklar)}
                />
              )}
              {ovrigtHinder && !sparad ? <span className="text-ink-muted">{ovrigtHinder}</span> : null}
              {kort.status === "fel" && kort.fel ? <span className="text-danger">{text(kort.fel)}</span> : null}
            </div>
          ) : null}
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
  const arbetar = kort.status === "oppnar" || kort.status === "sparar" || kort.status === "avfardar";
  const avgjort = kort.status === "arende" || kort.status === "sparat" || kort.status === "avfardat";
  const kvar = kvarAttFyllaI(kort.brodtext);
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
            <Button variant="primary" size="sm" label={text({ sv: "Öppna som ärende", en: "Open as case" })} isLoading={kort.status === "oppnar"} isDisabled={!far || arbetar} tooltip={far ? undefined : skal} onClick={() => onBeslut("arende")} />
            <Button variant="secondary" size="sm" label={text({ sv: "Spara som kunskapsartikel", en: "Save as knowledge article" })} isLoading={kort.status === "sparar"} isDisabled={!far || arbetar || kvar} tooltip={!far ? skal : kvar ? text({ sv: "Fyll i det som står inom hakparentes i Lärande först.", en: "Fill in the parts in square brackets in Learning first." }) : undefined} onClick={() => onBeslut("godkann")} />
            <Button variant="ghost" size="sm" label={text({ sv: "Avfärda", en: "Dismiss" })} isLoading={kort.status === "avfardar"} isDisabled={!far || arbetar} tooltip={far ? undefined : skal} onClick={() => onBeslut("avfard")} />
          </>
        ) : null}
        {kort.status === "fel" ? <span className="w-full text-danger">{text({ sv: "Kunde inte spara. Försök igen.", en: "Could not save. Try again." })}</span> : null}
      </div>
    </div>
  );
}
