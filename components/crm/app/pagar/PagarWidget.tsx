"use client";

import "@/components/crm/app/pagar/pagar.css";
import { useEffect, useMemo, useRef, useState } from "react";
import { MessagesSquare, Radar, RefreshCw } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Objektikon, Prick, type Objekt } from "@/components/crm/app/kit";
import { usePagar, type Pagarpost } from "@/components/crm/app/pagar/PagarKalla";
import { procent, type Pagarslag } from "@/lib/crm/pagar";
import { useLocale } from "@/lib/i18n";

const IKON = { samtal: MessagesSquare, korning: Radar, synk: RefreshCw } as const;
/** Slagets ikonplatta när det inte finns något förlopp att visa: samma som vyns i menyn. */
const OBJEKT: Record<Pagarslag, Objekt> = { samtal: "overlamnade", korning: "korningar", synk: "synk" };

/**
 * Förloppsringen i widgeten (NYTT MÖNSTER): andelen klart som en båge i ockra medan
 * något pågår, mossa när det blivit klart och varningsfärg när det slutat i fel.
 * Bågen glider kort till sitt nya läge när talet ändras (pagar.css), och står still
 * för den som valt minskad rörelse. Utan mätbart förlopp står slagets ikon i mitten.
 */
export function Forloppsring({ post, storlek = 64 }: Readonly<{ post: Pagarpost; storlek?: number }>) {
  const { text } = useLocale();
  const p = procent(post.forlopp);
  const linje = 6;
  const r = (storlek - linje) / 2;
  const omkrets = 2 * Math.PI * r;
  const fylld = p == null ? (post.lage === "pagar" ? 0 : 1) : p / 100;
  return (
    <span className={`crm-ring crm-ring-${post.lage} relative inline-flex shrink-0`} style={{ width: storlek, height: storlek }}>
      <svg width={storlek} height={storlek} viewBox={`0 0 ${storlek} ${storlek}`} aria-hidden className="-rotate-90">
        <circle className="crm-ring-spar" cx={storlek / 2} cy={storlek / 2} r={r} fill="none" strokeWidth={linje} />
        <circle
          className="crm-ring-bage"
          cx={storlek / 2}
          cy={storlek / 2}
          r={r}
          fill="none"
          strokeWidth={linje}
          strokeLinecap="round"
          strokeDasharray={omkrets}
          strokeDashoffset={omkrets * (1 - fylld)}
          // Vid noll ritar den rundade änden en prick: bågen syns först när något är klart.
          style={{ opacity: fylld > 0 ? 1 : 0 }}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center">
        {p != null ? (
          <span className="crm-tal text-[0.9375rem] leading-none tabular-nums text-ink">{text({ sv: `${p} %`, en: `${p}%` })}</span>
        ) : (
          <Icon icon={IKON[post.slag]} size="sm" color="secondary" />
        )}
      </span>
    </span>
  );
}

/**
 * Widgeten på översikterna (NYTT MÖNSTER, Antons beställning 2026-12-03: "som en
 * mobilwidget"): en sak i taget i klartext (vad, för vem, hur långt), förloppet som
 * en ring, och handlingen direkt i rutan. Samma läge som rutan i sidofältet
 * (PagarKalla.tsx), filtrerat på de slag som hör hemma i kortet den står i.
 *
 * Levande medan något pågår (pricken pulserar, ringen rör sig när talet ändras),
 * lugn när inget gör det: med `senast` säger den vad som hände senast, annars
 * ritas ingenting och kortet visar det det alltid visat. Står fler saker i kö
 * bläddrar "+N" till nästa.
 *
 * `alla`: en andra knapp till listan där allt av slaget står (Alla körningar).
 * `reserv`: det som står innan läget hämtats (kortets egen rad), så att inget hoppar.
 */
export function PagarWidget({
  slag,
  senast: visaSenast = false,
  alla,
  reserv = null
}: Readonly<{ slag: Pagarslag[]; senast?: boolean; alla?: { label: string; href: string }; reserv?: React.ReactNode }>) {
  const { text } = useLocale();
  const lage = usePagar();
  const poster = useMemo(() => lage.poster.filter((p) => slag.includes(p.slag)), [lage.poster, slag]);
  const [index, setIndex] = useState(0);
  const i = poster.length ? index % poster.length : 0;
  const farsk = poster[i] ?? null;
  // Tomläget: det senaste som blev klart av kortets slag, ur samma läge.
  const lugn = useMemo(() => {
    if (farsk || !visaSenast) return null;
    let basta: Pagarpost | null = null;
    for (const p of lage.allaKlara) {
      if (slag.includes(p.slag) && (!basta || (basta.tid ?? 0) < (p.tid ?? 0))) basta = p;
    }
    return basta;
  }, [farsk, visaSenast, lage.allaKlara, slag]);
  const post = farsk ?? lugn;

  // Det som sägs till skärmläsare: bara när det visade byter sak eller läge, inte vid varje steg i förloppet.
  const [besked, setBesked] = useState("");
  const nyckel = post ? `${post.id}:${post.lage}` : "";
  // Det som stod när sidan öppnades sägs inte: bara en ändring medan man tittar.
  const forsta = useRef(true);
  useEffect(() => {
    if (forsta.current) {
      forsta.current = !post;
      return;
    }
    if (!post || !farsk) return;
    setBesked(`${post.lage === "pagar" ? text({ sv: "Pågår nu", en: "In progress" }) : post.lage === "fel" ? text({ sv: "Slutade", en: "Ended" }) : text({ sv: "Klart", en: "Done" })}: ${post.vad}.`);
    // Bara nyckeln: texten byts med språket, och då ska inget sägas.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nyckel]);

  if (!post) return <>{reserv}</>;

  const igang = post.lage === "pagar";
  const samtal = post.slag === "samtal";
  // Säg vad som är sant: ett samtal pågår inte, det väntar på svar från er.
  const lageord = !farsk
    ? text({ sv: "Senast", en: "Latest" })
    : igang
      ? samtal
        ? text({ sv: "Väntar på svar", en: "Waiting for a reply" })
        : text({ sv: "Pågår nu", en: "In progress" })
      : post.lage === "fel"
        ? text({ sv: "Slutade nyss", en: "Just ended" })
        : text({ sv: "Klart nyss", en: "Just done" });
  // Ett samtal: kundens namn som rubrik, kanalen och hur länge under. Annars vad, och vem och hur långt under.
  const rubrik = samtal && igang && post.vem ? post.vem : post.vad;
  const under = samtal && igang ? post.hur : [post.vem, post.hur].filter(Boolean).join(" · ");
  const tidUnder = samtal && igang;
  const tid = post.tidpunkt ? <Timestamp value={post.tidpunkt} format="relative" isLive /> : null;
  const fler = poster.length - 1;

  return (
    <div className={`crm-widget crm-widget-${farsk ? post.lage : "lugn"} rounded-[16px] p-4`}>
      <div className="flex items-center gap-4">
        {/* Ringen bara när det finns ett förlopp att visa; annars slagets ikonplatta, som posternas i listorna. */}
        {post.forlopp ? <Forloppsring post={post} /> : <Objektikon objekt={OBJEKT[post.slag]} storlek={32} />}
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          {/* Raden bryts i stället för att kapa tiden (telefon). */}
          <span className="flex flex-wrap items-center gap-x-2 text-[0.8125rem] text-ink-muted">
            <span className="inline-flex items-center gap-2">
              <Prick ton={farsk ? post.ton : post.ton === "fara" ? "fara" : null} pulserar={igang} />
              <span>{lageord}</span>
            </span>
            {tid && !tidUnder ? (
              <>
                <span aria-hidden>·</span>
                <span>{tid}</span>
              </>
            ) : null}
          </span>
          <span className="crm-pagar-text text-[0.9375rem] font-semibold text-ink">{rubrik}</span>
          {under || (tid && tidUnder) ? (
            <span className="crm-pagar-text text-[0.8125rem] tabular-nums text-ink-muted">
              {under}
              {tid && tidUnder ? (
                <>
                  {under ? " · " : null}
                  {tid}
                </>
              ) : null}
            </span>
          ) : null}
        </div>
      </div>
      {/* Handlingarna sitter ihop till vänster: huvudhandlingen, listan, och "+N till" bredvid dem. */}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant={igang ? "primary" : "secondary"} label={post.handling} href={post.href} />
        {alla ? <Button size="sm" variant="ghost" label={alla.label} href={alla.href} /> : null}
        {fler > 0 ? (
          <Button
            size="sm"
            variant="ghost"
            label={fler === 1 ? text({ sv: "+1 till", en: "+1 more" }) : text({ sv: `+${fler} till`, en: `+${fler} more` })}
            tooltip={text({ sv: "Visa nästa", en: "Show the next one" })}
            onClick={() => setIndex(i + 1)}
          />
        ) : null}
      </div>
      <span role="status" className="sr-only">
        {besked}
      </span>
    </div>
  );
}
