"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCheck, CheckCircle2, Receipt, RefreshCw, Send, Undo2, UserRound } from "lucide-react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Text } from "@astryxdesign/core/Text";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Mejlvisning } from "@/components/crm/app/iris/Utkastredigerare";
import { Hinkstaplar, Kokort, Kolista, Korad, Koskelett } from "@/components/crm/app/Ko";
import { Objektikon, Panelkort, grannfokus, useSmal, type Objekt } from "@/components/crm/app/kit";
import { Kortfel, Radskelett } from "@/components/crm/app/oversiktdelar";
import { ArbetsytanAktiveras, Sida, arEjAktiverad } from "@/components/crm/app/Sida";
import { Ringdiagram, type Ringdel } from "@/components/crm/app/diagram";
import { useSparatBesked } from "@/components/crm/app/arbetsytenyckel";
import { hamtaKo, lasOmPost, meddelaAttGora } from "@/components/crm/app/attGoraKoer";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import {
  KOER,
  LASTAK,
  SKRIVLAGE,
  aldsta,
  antalText,
  detaljvag,
  far,
  godkannFel,
  godkannSparr,
  halvGrupp,
  handlingsvagar,
  hinkar,
  irisutfall,
  jamforUtkast,
  kandSumma,
  kolank,
  koerFor,
  ordna,
  radhandlingar,
  svarsamne,
  svarsutfall,
  total,
  totalFler,
  type Godkannutfall,
  type Handling,
  type Ko,
  type Kolage,
  type Korad as Raden
} from "@/lib/crm/attgora";
import type { Signatur } from "@/lib/crm/iris/utkast";
import { meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import { useLocale, type Localized } from "@/lib/i18n";

/** Ringens färg och ton per kö (dagens Att göra: eskalerat rött, svar ockra, larm bläck, leads blått, resten i rampsteg). */
const RING: Record<Ko, { farg: string; ton: Ringdel["ton"] }> = {
  eskalerade: { farg: "oklch(var(--danger))", ton: "fara" },
  vantar: { farg: "oklch(var(--ochre))", ton: "ockra" },
  larm: { farg: "oklch(var(--ink) / 0.55)", ton: null },
  leadsvar: { farg: "oklch(var(--chart-blue))", ton: "bla" },
  utkast: { farg: "oklch(var(--chart-ramp-6))", ton: "bla" },
  samtal: { farg: "oklch(var(--chart-ramp-4))", ton: "mossa" },
  kvitton: { farg: "oklch(var(--chart-ramp-2))", ton: "mineral" }
};

/** Radens ikon: posten den leder till (ärendet, svaret, utkastet, kvittot). */
const RADIKON: Record<Ko, Objekt | null> = { eskalerade: "arenden", vantar: "arenden", larm: "arenden", leadsvar: "konversationer", utkast: "utkast", samtal: "samtal", kvitton: null };

/** Köns länk till sin egen vy. */
const KOLANK: Record<Ko, Localized> = {
  eskalerade: { sv: "Ärenden", en: "Cases" },
  vantar: { sv: "Ärenden", en: "Cases" },
  larm: { sv: "Ärenden", en: "Cases" },
  leadsvar: { sv: "Konversationer", en: "Conversations" },
  utkast: { sv: "Utkast", en: "Drafts" },
  samtal: { sv: "Samtal", en: "Calls" },
  kvitton: { sv: "Öppna Kvitton", en: "Open Receipts" }
};

/** Raden under en kö som nådde sitt tak: kön ser inte allt, vyn gör det. */
const TAKRAD: Partial<Record<Ko, Localized>> = {
  eskalerade: { sv: `Kön visar de ${LASTAK.eskalerade} senaste. Fler finns i Ärenden.`, en: `The queue shows the latest ${LASTAK.eskalerade}. There are more in Cases.` },
  vantar: { sv: `Kön visar de ${LASTAK.vantar} senaste. Fler finns i Ärenden.`, en: `The queue shows the latest ${LASTAK.vantar}. There are more in Cases.` },
  larm: { sv: `Kön visar de ${LASTAK.larm} senaste. Fler finns i Ärenden.`, en: `The queue shows the latest ${LASTAK.larm}. There are more in Cases.` },
  leadsvar: { sv: `Kön räknar bland de ${LASTAK.leadsvar} senaste svaren. Fler finns i Konversationer.`, en: `The queue counts among the latest ${LASTAK.leadsvar} replies. There are more in Conversations.` },
  utkast: { sv: `Kön visar ${LASTAK.utkast} utkast. Fler finns i Utkast.`, en: `The queue shows ${LASTAK.utkast} drafts. There are more in Drafts.` }
};

/**
 * Varför en åtgärd är stängd (`far` i lib/crm/attgora.ts avgör, med samma ordning som
 * `useSkrivratt`). Kön har inget provmejl, så kundbesökets skäl för utskicken säger
 * bara att inget mejl skickas.
 */
const SKAL: Record<"lasroll" | "besok-skicka" | "besok-stangt", Localized> = {
  lasroll: { sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." },
  "besok-skicka": {
    sv: "Du tittar som kunden. Under ett kundbesök skickas inget mejl och kundens utkast ändras inte.",
    en: "You are viewing as the customer. During a customer visit no email is sent and the customer's drafts do not change."
  },
  "besok-stangt": {
    sv: "Du tittar som kunden. Under ett kundbesök ändras ingenting i kundens riktiga uppgifter.",
    en: "You are viewing as the customer. Nothing in the customer's real records changes during a customer visit."
  }
};

/** Det senaste utfallet, i kön där åtgärden startades. Står kvar efter en omladdning (useSparatBesked). */
type Besked = { ko: Ko; text: Localized; ton: "ok" | "varning" | "fel" | "info"; pagar?: boolean };
const sparas = (b: Besked | null) => (b && !b.pagar ? b : null);

type Kodata = { rader: Raden[]; lage: NonNullable<Kolage>; signatur?: Signatur | null };

/** Det som pågår: en åtgärd i en rad. En i taget, så att inget skickas två gånger. */
type Arbete = { id: string; ko: Ko; handling: Handling };

/**
 * Bekräftelsen före ett utskick. `visad` är posten som den står i dialogen: det är
 * den, och bara den, som får gå ut. `lage` säger vad som pågår (läser om posten,
 * skickar), `besked` det senaste utfallet i dialogen, och `kan` om Godkänn går att
 * trycka på igen (efter ett fel bara när ett nytt försök är säkert).
 */
type Bekraftas = {
  visad: Raden;
  signatur: Signatur | null;
  lage: "redo" | "laser" | "skickar";
  besked: { text: Localized; ton: "varning" | "fel" | "info" } | null;
  kan: boolean;
};

/**
 * Att göra (steg 5.10, `/dashboard/att-gora`, OV-060 till OV-079, KV-170): kön över det som
 * väntar på ett beslut från en människa, från alla agenter arbetsytan har.
 *
 * - Ovanför köerna: vad som väntar per kö (ringen) och hur länge det väntat
 *   (åldershinkarna), båda räknade per mejl som väntar. Ett avbockat mejl väntar inte.
 * - Köerna i viktordning, ett kort per kö (Ko.tsx): kundtjänstens köer till vänster,
 *   Leads och Kvitton till höger (OV-075); på telefon en kolumn i samma viktordning.
 * - Åtgärden görs i raden: godkänn och skicka, ta över, och bocka av. Allt annat görs
 *   i den vy raden leder till, med posten öppen (Ärenden, Konversationer, Utkast, Samtal).
 * - Förlopp och utfall står i kön där åtgärden startades, och utfallet står kvar efter
 *   en omladdning. Kön läses om efter varje åtgärd.
 *
 * Godkänn och skicka skickar ett riktigt mejl, och kön är aldrig en svagare väg dit än
 * Utkast och Ärenden: ett tomt utkast har ingen Godkänn (samma prövning som
 * utkastredigeraren), bekräftelsen visar hela mejlet som det går ut (för Iris med
 * signatur och fot) och säger om mejlet låg öppnat i brevlådan, och posten läses om
 * precis före sändningen: har den ändrats eller väntar den inte längre skickas
 * ingenting. Varje utfall sägs som i Utkast och Ärenden, och ett fel står i dialogen.
 *
 * Läsrollen och kundbesöket stänger åtgärderna med skälet utskrivet (`far`). Proxyn
 * stoppar utskicken också (`UTSKICK_VAGAR` i _auth.ts).
 *
 * Beteendet följer dagens `components/leads/AttGora.tsx`; formen är översikternas.
 */
export function AttGoraVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { products, arLasare, impersonation } = useDashboard();
  const smal = useSmal();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  /** Får åtgärden göras här och nu, och skälet utskrivet när inte. */
  const ratt = (h: Handling): { far: boolean; skal: string | null } => {
    const f = far(h, { lasare: Boolean(arLasare), besok: Boolean(impersonation) });
    if (f.far) return { far: true, skal: null };
    if (f.skal === "lasroll") return { far: false, skal: text(SKAL.lasroll) };
    return { far: false, skal: text(SKRIVLAGE[h] === "skicka" ? SKAL["besok-skicka"] : SKAL["besok-stangt"]) };
  };

  const koer = useMemo(() => koerFor(products), [products]);

  // ---- Köerna --------------------------------------------------------------------------
  const [data, setData] = useState<Partial<Record<Ko, Kodata>>>({});
  const [fel, setFel] = useState<Partial<Record<Ko, unknown>>>({});
  const nr = useRef<Partial<Record<Ko, number>>>({});
  const hamta = useCallback(async (ko: Ko) => {
    const mitt = (nr.current[ko] ?? 0) + 1;
    nr.current[ko] = mitt;
    try {
      const d = await hamtaKo(ko);
      if (nr.current[ko] !== mitt) return;
      setData((x) => ({ ...x, [ko]: d }));
      setFel((x) => ({ ...x, [ko]: undefined }));
    } catch (e) {
      if (nr.current[ko] !== mitt) return;
      setFel((x) => ({ ...x, [ko]: e }));
    }
  }, []);
  const hamtaAlla = useCallback(() => {
    for (const k of koer) void hamta(k);
  }, [koer, hamta]);
  useEffect(() => {
    hamtaAlla();
  }, [hamtaAlla]);

  // En kö som inte gick att läsa är okänd (null), aldrig noll.
  const lage = useMemo(() => {
    const l: Partial<Record<Ko, Kolage>> = {};
    for (const k of koer) {
      if (fel[k] && !data[k]) l[k] = null;
      else if (data[k]) l[k] = data[k].lage;
    }
    return l;
  }, [koer, data, fel]);
  const laddat = koer.every((k) => data[k] || fel[k]);
  const felade = koer.filter((k) => fel[k] && !data[k]);
  const summa = total(lage, koer);
  const kant = kandSumma(lage, koer);
  const fler = totalFler(lage, koer);
  useEffect(() => {
    if (laddat) meddelaAttGora(kant);
  }, [laddat, kant]);
  const ejAktiverad = koer.length > 0 && felade.length === koer.length && felade.every((k) => arEjAktiverad(fel[k]));

  // ---- Beskeden och åtgärderna ----------------------------------------------------------
  const [besked, setBesked, visaBesked] = useSparatBesked<Besked>("snajp.crm.attgora.besked", bas, sparas);
  const [arbete, setArbete] = useState<Arbete | null>(null);
  const arbetarRef = useRef(false);
  const [bekrafta, setBekrafta] = useState<Bekraftas | null>(null);
  const [taOver, setTaOver] = useState<Raden | null>(null);

  const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });
  /** Fokus till nästa rad när raden lämnar kön, annars till köns rubrik (aldrig till sidan). */
  const fokusFran = (r: Raden) => grannfokus(document.querySelector(`[data-korad="${CSS.escape(`${r.ko}-${r.id}`)}"]`), "a.crm-uppgiftstitel", `#ko-${r.ko}-fokus`);

  function oppnaBekraftelse(r: Raden) {
    if (arbetarRef.current || !ratt("godkann").far || godkannSparr(r)) return;
    setBekrafta({ visad: r, signatur: data.utkast?.signatur ?? null, lage: "redo", besked: null, kan: true });
  }

  /**
   * Godkänn och skicka, i dialogen. Posten läses om först: bara om det som står i
   * dialogen fortfarande är det som väntar skickas det. Utfallet står i dialogen när
   * inget gick ut (med Godkänn åter tryckbar bara när ett nytt försök är säkert), och
   * i kön när mejlet gick ut eller köades.
   */
  async function godkann() {
    const b = bekrafta;
    if (!b || arbetarRef.current || !ratt("godkann").far) return;
    const r = b.visad;
    const sparr = godkannSparr(r);
    if (sparr) {
      setBekrafta({ ...b, besked: { text: sparr, ton: "varning" }, kan: false });
      return;
    }
    arbetarRef.current = true;
    setArbete({ id: r.id, ko: r.ko, handling: "godkann" });
    setBekrafta({ ...b, lage: "laser", besked: null });
    const iDialogen = (besked: Bekraftas["besked"], kan: boolean, extra: Partial<Bekraftas> = {}) => setBekrafta((x) => (x ? { ...x, ...extra, lage: "redo", besked, kan } : x));
    const fokusVidare = fokusFran(r);
    try {
      // 1. Läs om posten, och skicka bara det som står i dialogen.
      let ny: Awaited<ReturnType<typeof lasOmPost>>;
      try {
        ny = await lasOmPost(r);
      } catch (e) {
        const t = feltext(e);
        iDialogen({ text: { sv: `Utkastet gick inte att läsa om, så inget skickades. ${t.sv}`, en: `The draft could not be reloaded, so nothing was sent. ${t.en}` }, ton: "fel" }, true);
        return;
      }
      const j = jamforUtkast(r, ny.rad, ny.full);
      if (j === "andrad" && ny.rad) {
        const nySparr = godkannSparr(ny.rad);
        iDialogen(
          {
            text: nySparr
              ? { sv: `Utkastet har ändrats sedan du öppnade rutan, och inget skickades. ${nySparr.sv}`, en: `The draft has changed since you opened this box, and nothing was sent. ${nySparr.en}` }
              : {
                  sv: "Utkastet har ändrats sedan du öppnade rutan, och inget skickades. Läs den nya texten nedan och godkänn igen om den stämmer.",
                  en: "The draft has changed since you opened this box, and nothing was sent. Read the new text below and approve again if it is right."
                },
            ton: "varning"
          },
          !nySparr,
          { visad: ny.rad, signatur: ny.signatur ?? b.signatur }
        );
        return;
      }
      if (j === "borta") {
        const t: Localized = {
          sv: "Utkastet väntar inte längre på godkännande, troligen hanterat från en annan flik eller av en kollega. Inget skickades härifrån.",
          en: "The draft is no longer waiting for approval, probably handled from another tab or by a colleague. Nothing was sent from here."
        };
        iDialogen({ text: t, ton: "varning" }, false);
        setBesked({ ko: r.ko, text: t, ton: "varning" });
        return;
      }
      if (j === "okand") {
        iDialogen(
          {
            text: {
              sv: `Utkastet syns inte bland de ${LASTAK.utkast} kön läser, så inget skickades härifrån. Öppna det i Utkast.`,
              en: `The draft is not among the ${LASTAK.utkast} the queue reads, so nothing was sent from here. Open it in Drafts.`
            },
            ton: "varning"
          },
          false
        );
        return;
      }

      // 2. Skicka.
      setBekrafta((x) => (x ? { ...x, lage: "skickar" } : x));
      visaBesked({ ko: r.ko, text: { sv: "Skickar …", en: "Sending …" }, ton: "info", pagar: true });
      const v = handlingsvagar(r, "godkann")[0];
      const mottagare = r.utkast?.mottagare || r.rubrik || "";
      let u: Godkannutfall;
      try {
        if (r.ko === "utkast") {
          u = irisutfall(await arendeAnrop<{ utfall?: string; besked?: string; skal?: string | null }>(v.vag, { method: "POST" }), mottagare);
        } else {
          await arendeAnrop(v.vag, { method: "POST", body: v.kropp });
          u = svarsutfall(mottagare);
        }
      } catch (e) {
        u = godkannFel(r.ko, e instanceof CrmFel ? { status: e.status, text: e.text } : null);
      }

      // 3. Okänt om något gick ut: läs om posten innan ett nytt försök släpps.
      if (u.lage === "okant") {
        try {
          const efter = await lasOmPost(r);
          const j2 = jamforUtkast(r, efter.rad, efter.full);
          if (j2 === "samma") {
            u = {
              ...u,
              text: {
                sv: `${u.text.sv} Posten är omläst: utkastet väntar fortfarande, så inget gick ut. Ett nytt försök är säkert.`,
                en: `${u.text.en} The item has been reloaded: the draft is still waiting, so nothing went out. Trying again is safe.`
              },
              igen: true
            };
          } else if (j2 === "borta") {
            u = {
              ...u,
              text: {
                sv: `${u.text.sv} Posten är omläst: utkastet väntar inte längre, så det gick troligen ut. Öppna posten och kontrollera innan du gör något mer.`,
                en: `${u.text.en} The item has been reloaded: the draft is no longer waiting, so it probably went out. Open the item and check before doing anything more.`
              },
              klar: true
            };
          } else {
            u = {
              ...u,
              text: {
                sv: `${u.text.sv} Posten är omläst men stämmer inte med det som visades. Öppna posten och kontrollera innan du gör något mer.`,
                en: `${u.text.en} The item has been reloaded but does not match what was shown. Open the item and check before doing anything more.`
              }
            };
          }
        } catch {
          u = {
            ...u,
            text: {
              sv: `${u.text.sv} Posten gick inte heller att läsa om. Öppna den och kontrollera innan du försöker igen.`,
              en: `${u.text.en} The item could not be reloaded either. Open it and check before you try again.`
            }
          };
        }
      }

      if (u.lage === "skickat" || u.lage === "koat") {
        setBesked({ ko: r.ko, text: u.text, ton: "ok" });
        setBekrafta(null);
        if (r.ko === "utkast") meddelaLeadsUppdaterade("crm-attgora");
        fokusVidare();
      } else {
        // Inget gick ut härifrån (eller det är okänt): utfallet står i dialogen, och i kön efter att den stängts.
        iDialogen({ text: u.text, ton: u.ton === "fel" ? "fel" : "varning" }, u.igen);
        setBesked({ ko: r.ko, text: u.text, ton: u.ton === "ok" ? "ok" : u.ton });
        if (r.ko === "utkast" && u.klar) meddelaLeadsUppdaterade("crm-attgora");
      }
    } finally {
      arbetarRef.current = false;
      setArbete(null);
      setBekrafta((x) => (x && x.lage !== "redo" ? { ...x, lage: "redo" } : x));
      await hamta(r.ko);
    }
  }

  /** Ta över, bocka av och ångra. */
  async function utfor(r: Raden, h: Exclude<Handling, "godkann">) {
    if (arbetarRef.current || !ratt(h).far) return;
    arbetarRef.current = true;
    setArbete({ id: r.id, ko: r.ko, handling: h });
    const vagar = handlingsvagar(r, h);
    const fokusVidare = fokusFran(r);
    let klara = 0;
    try {
      if (h === "taover") {
        await arendeAnrop(vagar[0].vag, { method: "POST" });
        setBesked({
          ko: r.ko,
          text: { sv: "Ärendet är ditt. Svara kunden från er egen brevlåda; utkastet skickas aldrig.", en: "The case is yours. Reply to the customer from your own mailbox; the draft is never sent." },
          ton: "ok"
        });
        setTaOver(null);
      } else {
        // Bocka av: en larmgrupp ett mejl i taget, med förloppet i kön.
        const n = vagar.length;
        for (const [i, v] of vagar.entries()) {
          if (n > 1) {
            visaBesked({
              ko: r.ko,
              text: h === "hanterad" ? { sv: `Bockar av ${i + 1} av ${n} larm …`, en: `Ticking off ${i + 1} of ${n} alerts …` } : { sv: `Ångrar ${i + 1} av ${n} larm …`, en: `Undoing ${i + 1} of ${n} alerts …` },
              ton: "info",
              pagar: true
            });
          }
          // eslint-disable-next-line no-await-in-loop
          await arendeAnrop(v.vag, { method: "POST", body: v.kropp });
          klara += 1;
        }
        const vad = r.rubrik || text({ sv: "(utan ämne)", en: "(no subject)" });
        setBesked({
          ko: r.ko,
          text:
            h === "ohanterad"
              ? { sv: `${vad} är markerat som ohanterat.`, en: `${vad} is marked as unhandled.` }
              : r.ko === "leadsvar"
                ? { sv: `${vad} är bockat av och har lämnat kön.`, en: `${vad} is ticked off and has left the queue.` }
                : { sv: `${vad} är markerat som hanterat. Det står kvar i kön tills ärendet byter status.`, en: `${vad} is marked as handled. It stays in the queue until the case changes status.` },
          ton: "ok"
        });
      }
      fokusVidare();
    } catch (e) {
      const t = feltext(e);
      // En larmgrupp som föll halvvägs säger hur långt den kom; kön läses om nedan.
      const n = vagar.length;
      setBesked({ ko: r.ko, text: h !== "taover" && n > 1 ? halvGrupp(h, klara, n, t) : t, ton: "fel" });
    } finally {
      arbetarRef.current = false;
      setArbete(null);
      await hamta(r.ko);
    }
  }

  // ---- Rader ---------------------------------------------------------------------------
  const atgarder = (r: Raden) => {
    const sparr = godkannSparr(r);
    const hs = radhandlingar(r);
    const knappar = hs.map((h) => {
      const rt = ratt(h);
      const upptagen = arbete?.id === r.id && arbete.handling === h && arbete.ko === r.ko;
      const annat = arbete != null && !upptagen;
      const av = !rt.far || annat;
      const vantaSkal = annat ? text({ sv: "En annan åtgärd pågår. Vänta tills den är klar.", en: "Another action is in progress. Wait until it is done." }) : null;
      if (h === "godkann") {
        return (
          <Button
            key={h}
            size="sm"
            variant="primary"
            label={text({ sv: "Godkänn och skicka", en: "Approve and send" })}
            icon={<Icon icon={Send} size="sm" />}
            isLoading={upptagen}
            isDisabled={av}
            tooltip={rt.skal ?? vantaSkal ?? undefined}
            onClick={() => oppnaBekraftelse(r)}
          />
        );
      }
      if (h === "taover") {
        return (
          <Button
            key={h}
            size="sm"
            variant="secondary"
            label={text({ sv: "Ta över", en: "Take over" })}
            icon={<Icon icon={UserRound} size="sm" />}
            isLoading={upptagen}
            isDisabled={av}
            tooltip={rt.skal ?? vantaSkal ?? text({ sv: "Utkastet avvisas och du svarar själv, utanför Snajp.", en: "The draft is rejected and you reply yourself, outside Snajp." })}
            onClick={() => setTaOver(r)}
          />
        );
      }
      return (
        <Button
          key={h}
          size="sm"
          variant="ghost"
          label={h === "hanterad" ? text({ sv: "Bocka av", en: "Tick off" }) : text({ sv: "Ångra", en: "Undo" })}
          icon={<Icon icon={h === "hanterad" ? CheckCircle2 : Undo2} size="sm" />}
          isLoading={upptagen}
          isDisabled={av}
          tooltip={
            rt.skal ??
            vantaSkal ??
            (h === "ohanterad"
              ? text({ sv: "Markera som ohanterat", en: "Mark as unhandled" })
              : r.antal > 1
                ? text({ sv: `Markerar alla ${r.antal} larm med samma ämne som hanterade`, en: `Marks all ${r.antal} alerts with the same subject as handled` })
                : text({ sv: "Markera som hanterat", en: "Mark as handled" }))
          }
          onClick={() => void utfor(r, h)}
        />
      );
    });
    // Ett utkast som inte går att skicka härifrån: länken till posten i stället för Godkänn, först i raden.
    const href = detaljvag(r, bas);
    if (sparr && href) {
      knappar.unshift(
        <Button
          key="oppna"
          size="sm"
          variant="secondary"
          label={r.ko === "utkast" ? text({ sv: "Öppna utkastet", en: "Open the draft" }) : text({ sv: "Öppna ärendet", en: "Open the case" })}
          endContent={<Icon icon={ArrowRight} size="sm" />}
          href={href}
        />
      );
    }
    return knappar.length ? knappar : null;
  };

  const belopp = (r: Raden) => {
    const k = r.kvitto;
    if (!k || k.brutto == null) return text({ sv: "Belopp saknas", en: "No amount" });
    return `${new Intl.NumberFormat(locale === "en" ? "en-GB" : "sv-SE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(k.brutto)} ${k.valuta}`;
  };

  const rad = (r: Raden) => {
    const objekt = RADIKON[r.ko];
    const rubrik = r.rubrik || (r.ko === "utkast" ? text({ sv: "Okänt bolag", en: "Unknown company" }) : r.ko === "kvitton" ? "-" : text({ sv: "(utan ämne)", en: "(no subject)" }));
    const sparr = godkannSparr(r);
    const under =
      r.ko === "kvitton" ? (
        <span className="truncate">{[r.kvitto?.kategori, r.kvitto?.datum].filter(Boolean).join(" · ")}</span>
      ) : (
        <>
          {r.antal > 1 ? (
            <span
              className="crm-chip inline-flex h-5 shrink-0 items-center rounded-[6px] px-1.5 text-[0.75rem] font-medium tabular-nums text-ink2"
              aria-label={text({ sv: `${r.antal} likadana`, en: `${r.antal} identical` })}
            >
              ×{r.antal}
            </span>
          ) : null}
          {r.test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
          {r.ko === "utkast" && r.utkast?.amne ? <span className="truncate">{r.utkast.amne}</span> : r.vem ? <span className="truncate">{r.vem}</span> : null}
          {/* SU-018, samma ord som Ärenden: brevlådans läge när mejlet hämtades. */}
          {r.brevlada === "besvarat" ? (
            <span className="text-[0.75rem] font-medium text-ink-muted">{text({ sv: "Besvarat i brevlådan", en: "Answered in the mailbox" })}</span>
          ) : r.brevlada === "oppnat" ? (
            <span className="text-[0.75rem] font-medium text-warning">{text({ sv: "Öppnat, obesvarat", en: "Opened, unanswered" })}</span>
          ) : null}
        </>
      );
    return (
      <Korad
        key={`${r.ko}-${r.id}`}
        id={`${r.ko}-${r.id}`}
        rubrik={rubrik}
        href={detaljvag(r, bas)}
        start={objekt ? <Objektikon objekt={objekt} storlek={24} /> : <Objektikon ikon={Receipt} ton="mineral" storlek={24} />}
        under={under}
        tid={r.tid}
        hanterad={r.hanterad && r.ko !== "leadsvar"}
        slut={r.ko === "kvitton" ? <span className="text-[0.875rem] tabular-nums text-ink">{belopp(r)}</span> : undefined}
        atgarder={atgarder(r)}
        notis={sparr ? text(sparr) : undefined}
      />
    );
  };

  // ---- En kö ---------------------------------------------------------------------------
  const kokort = (ko: Ko, fyll = true) => {
    const k = KOER.find((x) => x.id === ko)!;
    const d = data[ko];
    const f = fel[ko];
    const b = besked?.ko === ko ? besked : null;
    const lank = kolank(ko, bas);
    const status = b ? (
      <Banner
        status={b.ton === "fel" ? "error" : b.ton === "varning" ? "warning" : b.ton === "info" ? "info" : "success"}
        container="card"
        title={text(b.text)}
        endContent={b.pagar ? undefined : <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
      />
    ) : null;
    const takrad = d?.lage.fler && TAKRAD[ko] ? (
      <Text type="supporting" color="secondary">
        {text(TAKRAD[ko])}
      </Text>
    ) : null;
    let innehall: React.ReactNode;
    if (f && !d) {
      innehall = arEjAktiverad(f) ? <ArbetsytanAktiveras /> : <Kortfel igen={() => void hamta(ko)} />;
    } else if (!d) {
      innehall = <Koskelett />;
    } else if (ko === "samtal") {
      const n = tal(d.lage.antal);
      innehall =
        d.lage.antal > 0 ? (
          <ul className="-mx-2 flex flex-col">
            <Korad
              id="samtal-idag"
              rubrik={d.lage.antal === 1 ? text({ sv: "1 samtal att ringa i dag", en: "1 call to make today" }) : text({ sv: `${n} samtal att ringa i dag`, en: `${n} calls to make today` })}
              href={`${bas}/leads/samtal`}
              start={<Objektikon objekt="samtal" storlek={24} />}
              under={<span>{text({ sv: "Utfallet registreras under Samtal.", en: "The outcome is recorded under Calls." })}</span>}
            />
          </ul>
        ) : (
          <Text color="secondary">{text(k.tom)}</Text>
        );
    } else if (d.rader.length === 0) {
      innehall = <Text color="secondary">{text(k.tom)}</Text>;
    } else {
      const ordnade = ordna(d.rader);
      innehall = (
        <div className="flex flex-col gap-2">
          {/* Allt i kön är avbockat: inget väntar, men raderna står kvar nedtonade (OV-069). */}
          {d.lage.antal === 0 ? <Text color="secondary">{text(k.tom)}</Text> : null}
          <Kolista etikett={text(k.namn)} antal={ordnade.length}>
            {(tak) => ordnade.slice(0, tak).map(rad)}
          </Kolista>
          {takrad}
        </div>
      );
    }
    const skalHandling: Handling | null = d?.rader.flatMap((r) => radhandlingar(r))[0] ?? null;
    return (
      <Kokort
        key={ko}
        id={`ko-${ko}`}
        titel={text(k.namn)}
        antal={d ? d.lage.antal : null}
        fler={Boolean(d?.lage.fler)}
        forklaring={ko === "eskalerade" ? `${text(k.text)} ${text({ sv: "Nyhetsbrev och utskick sorteras bort i Ärenden.", en: "Newsletters and automated mail are cleared out in Cases." })}` : text(k.text)}
        lank={lank ? { etikett: text(KOLANK[ko]), href: lank } : null}
        larm={ko === "eskalerade"}
        fyll={fyll}
        // Skälet står vid kön som har åtgärder i raderna: utskicken har sitt eget (kundbesökets mejlförklaring).
        skal={skalHandling ? ratt(ko === "vantar" || ko === "utkast" ? "godkann" : skalHandling).skal : null}
        status={status}
      >
        {innehall}
      </Kokort>
    );
  };

  // ---- Ovanför köerna: vad som väntar och hur länge ---------------------------------------
  const delar: Ringdel[] = koer.map((k) => ({ nyckel: k, namn: KOER.find((x) => x.id === k)!.namn, antal: lage[k]?.antal ?? 0, farg: RING[k].farg, ton: RING[k].ton, fler: Boolean(lage[k]?.fler) }));
  const tider = koer.flatMap((k) => lage[k]?.tider ?? []);
  const nu = Date.now();
  const aldst = aldsta(lage, koer);
  const harKvitton = koer.includes("kvitton");
  const tomt = laddat && summa === 0 && felade.length === 0;

  const ringfot = [
    felade.length
      ? text({ sv: "Köer som inte gick att läsa räknas inte, så summan är okänd. Ringen visar det som gick att hämta.", en: "Queues that could not be read are not counted, so the total is unknown. The ring shows what could be loaded." })
      : null,
    fler ? text({ sv: "Ett plustecken betyder att kön bara läser de senaste: fler finns i sin vy.", en: "A plus sign means the queue only reads the latest: there are more in its view." }) : null
  ]
    .filter(Boolean)
    .join(" ");

  const ovan = tomt ? (
    <Card padding={5} className="crm-kort">
      <div aria-live="polite">
        <EmptyState
          icon={<Icon icon={CheckCheck} size="lg" color="secondary" />}
          title={text({ sv: "Inget väntar på dig", en: "Nothing is waiting for you" })}
          description={text({ sv: "Agenterna sköter resten. Nya beslut dyker upp här när de behöver ditt ja.", en: "The agents handle the rest. New decisions show up here when they need your yes." })}
        />
      </div>
    </Card>
  ) : (
    <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
      <Panelkort id="attgora-vad" titel={text({ sv: "Vad som väntar", en: "What is waiting" })} fot={ringfot || undefined}>
        {!laddat ? (
          <Radskelett antal={4} />
        ) : kant === 0 ? (
          <Text color="secondary">{text({ sv: "Inget i de köer som gick att läsa.", en: "Nothing in the queues that could be read." })}</Text>
        ) : (
          <Ringdiagram delar={delar} enhet={{ sv: "väntar", en: "waiting" }} etikett={{ sv: "Per kö", en: "Per queue" }} storlek={smal ? 168 : 184} utanMitt={felade.length > 0} />
        )}
      </Panelkort>
      <Panelkort
        id="attgora-alder"
        titel={text({ sv: "Hur länge det väntat", en: "How long it has waited" })}
        hoger={
          aldst != null ? (
            <Text type="supporting" color="secondary">
              {text({ sv: "äldst", en: "oldest" })} {new Intl.RelativeTimeFormat(locale === "en" ? "en-GB" : "sv-SE", { numeric: "auto" }).format(...relativt(aldst, nu))}
            </Text>
          ) : undefined
        }
        fot={`${text({ sv: "Ärenden, svar och utkast efter tid sedan de kom in, ett per mejl som väntar. Samtal har ingen tid.", en: "Cases, replies and drafts by time since they arrived, one per email that is waiting. Calls have no time." })}${harKvitton ? ` ${text({ sv: "Kvitton bär kvittots datum, inte ankomsten, och räknas inte här.", en: "Receipts carry the receipt date, not the arrival, and are not counted here." })}` : ""}`}
      >
        {!laddat ? (
          <Radskelett antal={4} />
        ) : tider.length === 0 ? (
          <Text color="secondary">{text({ sv: "Inget med en ankomsttid väntar.", en: "Nothing with an arrival time is waiting." })}</Text>
        ) : (
          <Hinkstaplar hinkar={hinkar(tider, nu)} />
        )}
      </Panelkort>
    </Grid>
  );

  // ---- Köerna i två kolumner (OV-075) ------------------------------------------------------
  // Kundtjänstens köer till vänster, Leads och Kvitton till höger. På telefon står kolumnerna
  // efter varandra, och ordningen är då viktordningen (registret: kundtjänst först).
  const vanster = koer.filter((k) => KOER.find((x) => x.id === k)?.agent === "kundtjanst");
  const hoger = koer.filter((k) => KOER.find((x) => x.id === k)?.agent !== "kundtjanst");
  const kolumner =
    vanster.length && hoger.length ? (
      <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
        <div className="flex min-w-0 flex-col gap-4">{vanster.map((k) => kokort(k, false))}</div>
        <div className="flex min-w-0 flex-col gap-4">{hoger.map((k) => kokort(k, false))}</div>
      </Grid>
    ) : (
      <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
        {koer.map((k) => kokort(k))}
      </Grid>
    );

  // ---- Sidan ---------------------------------------------------------------------------
  // Att göra står utanför menyn tills Anton valt plats: vägen tillbaka står i sidhuvudet, som i Lärande.
  const atgarderHuvud = (
    <>
      <Button
        variant="ghost"
        label={text({ sv: "Uppdatera", en: "Refresh" })}
        icon={<Icon icon={RefreshCw} size="sm" />}
        isIconOnly={smal}
        tooltip={smal ? text({ sv: "Uppdatera", en: "Refresh" }) : text({ sv: "Läser om alla köer", en: "Reloads every queue" })}
        isDisabled={arbete != null}
        onClick={hamtaAlla}
      />
      <Button variant="ghost" label={text({ sv: "Översikt", en: "Overview" })} icon={<Icon icon={ArrowLeft} size="sm" />} isIconOnly={smal} tooltip={smal ? text({ sv: "Översikt", en: "Overview" }) : undefined} href={`${bas}/oversikt`} />
    </>
  );

  const b = bekrafta;
  const v = b?.visad;
  const godkannRatt = ratt("godkann");
  const iris = v?.ko === "utkast";
  // Hela mejlet som det går ut, i en ruta som rullar inuti sig själv: knapparna står kvar synliga.
  const visning =
    v?.utkast ? (
      <div className="flex flex-col gap-3">
        {v.brevlada === "oppnat" ? (
          <Banner
            status="warning"
            container="card"
            title={text({ sv: "Öppnat i brevlådan, obesvarat", en: "Opened in the mailbox, unanswered" })}
            description={text({
              sv: "Mejlet låg öppnat men obesvarat i brevlådan när Snajp hämtade det. En kollega kan vara på väg att svara därifrån: titta i brevlådan först, så att kunden inte får två svar.",
              en: "The email was opened but unanswered in the mailbox when Snajp fetched it. A colleague may be about to reply from there: check the mailbox first, so that the customer does not get two replies."
            })}
          />
        ) : null}
        <div
          className="flex max-h-[min(24rem,38vh)] flex-col gap-3 overflow-y-auto rounded-[16px]"
          tabIndex={0}
          role="region"
          aria-label={iris ? text({ sv: "Mejlet som går ut", en: "The email that goes out" }) : text({ sv: "Svaret som går ut", en: "The reply that goes out" })}
        >
          <Mejlvisning
            amne={iris ? v.utkast.amne : svarsamne(v.rubrik)}
            brodtext={v.utkast.text}
            svans={iris ? v.utkast.svans : null}
            signatur={iris ? (b?.signatur ?? null) : null}
          />
        </div>
        <div role="status" aria-live="polite" className="empty:hidden">
          {b?.besked ? <Banner status={b.besked.ton === "fel" ? "error" : b.besked.ton === "info" ? "info" : "warning"} container="card" title={text(b.besked.text)} /> : null}
          {b?.lage === "laser" ? <Text type="supporting" color="secondary">{text({ sv: "Läser om utkastet …", en: "Reloading the draft …" })}</Text> : null}
        </div>
      </div>
    ) : null;

  return (
    // Inget antal i sidhuvudet: ringen bär totalen, och två tal som säger samma sak på samma sida är fel.
    <Sida objekt="attgora" rubrik={text({ sv: "Att göra", en: "To do" })} atgarder={atgarderHuvud} utfyllnad="sida">
      {koer.length === 0 ? (
        <div className="pt-4">
          <EmptyState
            icon={<Icon icon={CheckCheck} size="lg" color="secondary" />}
            title={text({ sv: "Inga agenter att vänta på", en: "No agents to wait for" })}
            description={text({ sv: "Arbetsytan har varken Leads eller Support. När en agent är påslagen samlas dess beslut här.", en: "The workspace has neither Leads nor Support. When an agent is switched on, its decisions gather here." })}
          />
        </div>
      ) : ejAktiverad ? (
        <div className="pt-4">
          <ArbetsytanAktiveras yta={text({ sv: "Att göra", en: "To do" })} />
        </div>
      ) : (
        <div className="flex flex-col gap-4 pt-4">
          {felade.length ? (
            <Banner
              status="warning"
              container="card"
              title={
                felade.length === 1
                  ? text({ sv: "En kö gick inte att läsa. De andra står som vanligt.", en: "One queue could not be read. The others are as usual." })
                  : text({ sv: `${felade.length} köer gick inte att läsa. De andra står som vanligt.`, en: `${felade.length} queues could not be read. The others are as usual.` })
              }
              endContent={<Button size="sm" variant="secondary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => felade.forEach((k) => void hamta(k))} />}
            />
          ) : null}
          {ovan}
          {kolumner}
        </div>
      )}

      <Bekraftelse
        oppen={b != null}
        titel={iris ? text({ sv: "Godkänna och skicka mejlet?", en: "Approve and send the email?" }) : text({ sv: "Godkänna och skicka svaret?", en: "Approve and send the reply?" })}
        poster={v?.utkast ? [{ id: v.id, namn: iris ? v.rubrik || v.utkast.mottagare || "-" : v.vem || v.utkast.mottagare || "-", under: v.utkast.mottagare }] : []}
        tillagg={visning}
        kanBekrafta={Boolean(v?.utkast) && godkannRatt.far && Boolean(b?.kan) && b?.lage === "redo" && !(v && godkannSparr(v))}
        forklaring={
          !godkannRatt.far
            ? (godkannRatt.skal ?? "")
            : iris
              ? text({
                  sv: "Mejlet ovan går ut som det står, med signatur och fot, direkt eller i tur och ordning från kön inom sändfönstret. Utkastet läses om precis före sändningen: har det ändrats skickas ingenting. Vill du ändra texten först, öppna utkastet.",
                  en: "The email above goes out as it stands, with signature and footer, directly or in turn from the queue within the send window. The draft is reloaded just before sending: if it has changed, nothing is sent. To change the text first, open the draft."
                })
              : text({
                  sv: "Svaret ovan skickas till kunden som det står, och ärendet stängs. Utkastet läses om precis före sändningen: har det ändrats skickas ingenting. Vill du ändra texten först, öppna ärendet.",
                  en: "The reply above is sent to the customer as it stands, and the case is closed. The draft is reloaded just before sending: if it has changed, nothing is sent. To change the text first, open the case."
                })
        }
        handling={text({ sv: "Godkänn och skicka", en: "Approve and send" })}
        upptagen={b != null && b.lage !== "redo"}
        bekrafta={() => void godkann()}
        stang={() => setBekrafta(null)}
      />
      <AlertDialog
        isOpen={taOver != null}
        onOpenChange={(o) => !o && arbete?.handling !== "taover" && setTaOver(null)}
        title={text({ sv: "Ta över ärendet?", en: "Take over the case?" })}
        description={text({
          sv: "Utkastet avvisas och skickas aldrig. Du svarar kunden själv från er egen brevlåda, och ärendet står som Manuellt övertaget.",
          en: "The draft is rejected and never sent. You reply to the customer yourself from your own mailbox, and the case shows as Taken over manually."
        })}
        actionLabel={text({ sv: "Ta över", en: "Take over" })}
        cancelLabel={text({ sv: "Avbryt", en: "Cancel" })}
        isActionLoading={arbete?.handling === "taover"}
        onAction={() => taOver && void utfor(taOver, "taover")}
      />
    </Sida>
  );
}

/** Tiden sedan `t` som värde och enhet för Intl.RelativeTimeFormat (minuter, timmar, dygn). */
function relativt(t: number, nu: number): [number, Intl.RelativeTimeFormatUnit] {
  const minuter = Math.max(1, Math.round((nu - t) / 60_000));
  if (minuter < 60) return [-minuter, "minute"];
  if (minuter < 1440) return [-Math.round(minuter / 60), "hour"];
  return [-Math.round(minuter / 1440), "day"];
}
