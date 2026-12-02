"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, CheckCheck, CheckCircle2, Receipt, RefreshCw, Send, Undo2, UserRound } from "lucide-react";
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
import { Hinkstaplar, Kokort, Kolista, Korad, Koskelett } from "@/components/crm/app/Ko";
import { Objektikon, Panelkort, grannfokus, useSkrivratt, useSmal, type Objekt, type Skrivratt } from "@/components/crm/app/kit";
import { Kortfel, Radskelett } from "@/components/crm/app/oversiktdelar";
import { ArbetsytanAktiveras, Sida, arEjAktiverad } from "@/components/crm/app/Sida";
import { Ringdiagram, type Ringdel } from "@/components/crm/app/diagram";
import { useSparatBesked } from "@/components/crm/app/arbetsytenyckel";
import { hamtaKo, meddelaAttGora } from "@/components/crm/app/attGoraKoer";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import {
  KOER,
  SKRIVLAGE,
  aldsta,
  detaljvag,
  handlingsvagar,
  hinkar,
  kandSumma,
  kolank,
  koerFor,
  ordna,
  radhandlingar,
  total,
  utkastutfall,
  type Handling,
  type Ko,
  type Kolage,
  type Korad as Raden
} from "@/lib/crm/attgora";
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

/** Det senaste utfallet, i kön där åtgärden startades. Står kvar efter en omladdning (useSparatBesked). */
type Besked = { ko: Ko; text: Localized; ton: "ok" | "varning" | "fel" | "info"; pagar?: boolean };
const sparas = (b: Besked | null) => (b && !b.pagar ? b : null);

type Kodata = { rader: Raden[]; lage: NonNullable<Kolage> };

/** Det som pågår: en åtgärd i en rad. En i taget, så att inget skickas två gånger. */
type Arbete = { id: string; ko: Ko; handling: Handling };

/**
 * Att göra (steg 5.10, `/crm/att-gora`, OV-060 till OV-079, KV-170): kön över det som
 * väntar på ett beslut från en människa, från alla agenter arbetsytan har.
 *
 * - Ovanför köerna: vad som väntar per kö (ringen) och hur länge det väntat
 *   (åldershinkarna). Inga nyckeltal: översikten bär dem, och kön upprepar dem inte.
 * - Köerna i viktordning, ett kort per kö (Ko.tsx): Eskalerat, Svar att godkänna och
 *   Larm (Support), Svar från leads, Leadsutkast och Samtal i dag (Leads), Kvitton att
 *   granska (bara med produkten). Det som väntat längst står först.
 * - Åtgärden görs i raden: godkänn och skicka (efter en bekräftelse med mottagaren och
 *   texten), ta över, och bocka av. Allt annat görs i den vy raden leder till, med
 *   posten öppen (Ärenden, Konversationer, Utkast, Samtal).
 * - Förlopp och utfall står i kön där åtgärden startades, och utfallet står kvar efter
 *   en omladdning. Kön läses om efter varje åtgärd.
 *
 * Godkänn och skicka är ett utskick: stängt under ett kundbesök och för läsrollen, med
 * skälet utskrivet. Proxyn stoppar det också (`UTSKICK_VAGAR` i _auth.ts). Ta över och
 * bocka av ändrar kundens riktiga inkorg och är stängda på samma sätt.
 *
 * Beteendet följer dagens `components/leads/AttGora.tsx`; formen är översikternas.
 */
export function AttGoraVy({ bas = "/crm" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { products } = useDashboard();
  const smal = useSmal();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  const skicka = useSkrivratt("skicka");
  const stangt = useSkrivratt("stangt");
  const ratt = (h: Handling): Skrivratt => (SKRIVLAGE[h] === "skicka" ? skicka : stangt);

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
  useEffect(() => {
    if (laddat) meddelaAttGora(kant);
  }, [laddat, kant]);
  const ejAktiverad = koer.length > 0 && felade.length === koer.length && felade.every((k) => arEjAktiverad(fel[k]));

  // ---- Beskeden och åtgärderna ----------------------------------------------------------
  const [besked, setBesked, visaBesked] = useSparatBesked<Besked>("snajp.crm.attgora.besked", bas, sparas);
  const [arbete, setArbete] = useState<Arbete | null>(null);
  const arbetarRef = useRef(false);
  const [bekrafta, setBekrafta] = useState<Raden | null>(null);
  const [taOver, setTaOver] = useState<Raden | null>(null);

  const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });

  async function utfor(r: Raden, h: Handling) {
    if (arbetarRef.current || !ratt(h).far) return;
    arbetarRef.current = true;
    setArbete({ id: r.id, ko: r.ko, handling: h });
    const vagar = handlingsvagar(r, h);
    // Fokus till nästa rad när raden lämnar kön (svar från leads, godkänt, övertaget).
    const fokusVidare = grannfokus(document.querySelector(`[data-korad="${CSS.escape(`${r.ko}-${r.id}`)}"]`), "a.crm-uppgiftstitel");
    try {
      if (h === "godkann") {
        visaBesked({ ko: r.ko, text: { sv: "Skickar …", en: "Sending …" }, ton: "info", pagar: true });
        const v = vagar[0];
        if (r.ko === "utkast") {
          const s = await arendeAnrop<{ utfall?: string; besked?: string; skal?: string | null }>(v.vag, { method: "POST" });
          const u = utkastutfall(s);
          setBesked({ ko: r.ko, text: u.text, ton: u.ton });
          meddelaLeadsUppdaterade("crm-attgora");
        } else {
          await arendeAnrop(v.vag, { method: "POST", body: v.kropp });
          setBesked({ ko: r.ko, text: { sv: "Svaret är skickat. Ärendet är besvarat och stängt.", en: "The reply is sent. The case is answered and closed." }, ton: "ok" });
        }
        setBekrafta(null);
      } else if (h === "taover") {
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
      // Godkännandet skickar först: faller sändningen står utkastet kvar, och felet sägs här (OV-067).
      const t = feltext(e);
      setBesked({ ko: r.ko, text: h === "godkann" ? { sv: `Inget skickades. ${t.sv}`, en: `Nothing was sent. ${t.en}` } : t, ton: "fel" });
    } finally {
      arbetarRef.current = false;
      setArbete(null);
      await hamta(r.ko);
    }
  }

  // ---- Rader ---------------------------------------------------------------------------
  const atgarder = (r: Raden) => {
    const hs = radhandlingar(r);
    if (!hs.length) return null;
    return hs.map((h) => {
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
            onClick={() => setBekrafta(r)}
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
  };

  const belopp = (r: Raden) => {
    const k = r.kvitto;
    if (!k || k.brutto == null) return text({ sv: "Belopp saknas", en: "No amount" });
    return `${new Intl.NumberFormat(locale === "en" ? "en-GB" : "sv-SE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(k.brutto)} ${k.valuta}`;
  };

  const rad = (r: Raden) => {
    const objekt = RADIKON[r.ko];
    const rubrik = r.rubrik || (r.ko === "utkast" ? text({ sv: "Okänt bolag", en: "Unknown company" }) : r.ko === "kvitton" ? "-" : text({ sv: "(utan ämne)", en: "(no subject)" }));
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
      />
    );
  };

  // ---- En kö ---------------------------------------------------------------------------
  const kokort = (ko: Ko) => {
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
              href={`${bas}/iris/samtal`}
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
      innehall = <Kolista etikett={text(k.namn)} antal={ordnade.length}>{(tak) => ordnade.slice(0, tak).map(rad)}</Kolista>;
    }
    return (
      <Kokort
        key={ko}
        id={`ko-${ko}`}
        titel={text(k.namn)}
        antal={d ? d.lage.antal : null}
        forklaring={ko === "eskalerade" ? `${text(k.text)} ${text({ sv: "Nyhetsbrev och utskick sorteras bort i Ärenden.", en: "Newsletters and automated mail are cleared out in Cases." })}` : text(k.text)}
        lank={lank ? { etikett: text(KOLANK[ko]), href: lank } : null}
        larm={ko === "eskalerade"}
        // Skälet står vid kön som har åtgärder i raderna: utskicken har sitt eget (kundbesökets mejlförklaring).
        skal={d && d.rader.some((r) => radhandlingar(r).length > 0) ? (ko === "vantar" || ko === "utkast" ? skicka.skal : stangt.skal) : null}
        status={status}
      >
        {innehall}
      </Kokort>
    );
  };

  // ---- Ovanför köerna: vad som väntar och hur länge ---------------------------------------
  const delar: Ringdel[] = koer.map((k) => ({ nyckel: k, namn: KOER.find((x) => x.id === k)!.namn, antal: lage[k]?.antal ?? 0, farg: RING[k].farg, ton: RING[k].ton }));
  const tider = koer.flatMap((k) => lage[k]?.tider ?? []);
  const nu = Date.now();
  const aldst = aldsta(lage, koer);
  const harKvitton = koer.includes("kvitton");
  const tomt = laddat && summa === 0 && felade.length === 0;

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
      <Panelkort
        id="attgora-vad"
        titel={text({ sv: "Vad som väntar", en: "What is waiting" })}
        fot={
          felade.length
            ? text({ sv: "Köer som inte gick att läsa räknas inte, så summan är okänd. Ringen visar det som gick att hämta.", en: "Queues that could not be read are not counted, so the total is unknown. The ring shows what could be loaded." })
            : undefined
        }
      >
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
        fot={`${text({ sv: "Ärenden, svar och utkast efter tid sedan de kom in. Samtal har ingen tid.", en: "Cases, replies and drafts by time since they arrived. Calls have no time." })}${harKvitton ? ` ${text({ sv: "Kvitton bär kvittots datum, inte ankomsten, och räknas inte här.", en: "Receipts carry the receipt date, not the arrival, and are not counted here." })}` : ""}`}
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
  const godkannBesok = !skicka.far && skicka.skal;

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
          <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
            {koer.map(kokort)}
          </Grid>
        </div>
      )}

      <Bekraftelse
        oppen={b != null}
        titel={b?.ko === "utkast" ? text({ sv: "Godkänna och skicka mejlet?", en: "Approve and send the email?" }) : text({ sv: "Godkänna och skicka svaret?", en: "Approve and send the reply?" })}
        poster={
          b?.utkast
            ? [
                {
                  id: b.id,
                  namn: b.ko === "utkast" ? b.rubrik || b.utkast.mottagare || "-" : b.vem || b.utkast.mottagare || "-",
                  under: b.utkast.mottagare,
                  amne: b.utkast.amne,
                  utdrag: b.utkast.text.replace(/\s+/g, " ").slice(0, 280)
                }
              ]
            : []
        }
        kanBekrafta={Boolean(b?.utkast) && skicka.far}
        forklaring={
          godkannBesok
            ? (skicka.skal as string)
            : b?.ko === "utkast"
              ? text({
                  sv: "Mejlet godkänns som Iris skrev det och skickas, eller i tur och ordning från kön inom sändfönstret. Vill du ändra texten först, öppna utkastet.",
                  en: "The email is approved as Iris wrote it and is sent, or in turn from the queue within the send window. To change the text first, open the draft."
                })
              : text({
                  sv: "Svaret skickas till kunden som supportagenten skrev det, och ärendet stängs. Vill du ändra texten först, öppna ärendet.",
                  en: "The reply is sent to the customer as the support agent wrote it, and the case is closed. To change the text first, open the case."
                })
        }
        handling={text({ sv: "Godkänn och skicka", en: "Approve and send" })}
        upptagen={arbete?.handling === "godkann"}
        bekrafta={() => b && void utfor(b, "godkann")}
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
