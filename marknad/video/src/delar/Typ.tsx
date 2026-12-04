import React from "react";
import { Img, staticFile, useCurrentFrame } from "remotion";
import { FRISKRIVNING } from "../data";
import { farg, inn, mellan, pop, sans, serif } from "../tema";

/**
 * Byggstenar för film två och tre (support och den rena leadsfilmen).
 *
 * Ytan de ritas i är 1080×1240 och ligger mitt i bilden: i 9:16 börjar den
 * 330 px ner, i 4:5 45 px ner. 4:5-filen är därmed exakt mittbeskärningen av
 * 9:16-filen, så en reel som Instagram beskär till 4:5 i flödet visar samma
 * bild som inlägget, och inget hamnar under Reels knappfält.
 */
export const YTA2 = 1240;

/** In- och uttoning för en scen: stiger in, lyfter ut med lätt oskärpa. */
export function scenIO(frame: number, langd: number, inRutor = 10, utRutor = 8): React.CSSProperties {
  const a = mellan(frame, [0, inRutor], [0, 1]);
  const b = mellan(frame, [langd - utRutor, langd], [0, 1], inn);
  return {
    opacity: a * (1 - b),
    transform: `translateY(${(1 - a) * 46 - b * 46}px)`,
    filter: b > 0 ? `blur(${b * 6}px)` : undefined
  };
}

/** Text som strömmar fram: de första tecknen synliga, resten håller platsen. */
export const Strom: React.FC<{ text: string; frame: number; start: number; perRuta?: number }> = ({
  text,
  frame,
  start,
  perRuta = 2.4
}) => {
  const n = Math.max(0, Math.min(text.length, Math.floor((frame - start) * perRuta)));
  return (
    <>
      <span>{text.slice(0, n)}</span>
      <span style={{ opacity: 0 }}>{text.slice(n)}</span>
    </>
  );
};

/**
 * Rubrikrader som kommer ett ord i taget. `*ord*` blir accent: ockra och
 * kursiv Fraunces. En sträng per rad, så att radbrytningen är bestämd.
 */
export const Rader: React.FC<{
  rader: string[];
  fran: number;
  x?: number;
  y: number;
  storlek?: number;
  farg?: string;
  perOrd?: number;
  typ?: "serif" | "sans";
  vikt?: number;
  radhojd?: number;
  centrerad?: boolean;
}> = ({ rader, fran, x = 80, y, storlek = 80, farg: f = farg.paper, perOrd = 4, typ = "serif", vikt = 500, radhojd = 1.08, centrerad = false }) => {
  const frame = useCurrentFrame();
  let index = 0;
  return (
    <div
      style={{
        position: "absolute",
        left: centrerad ? 0 : x,
        right: centrerad ? 0 : undefined,
        top: y,
        textAlign: centrerad ? "center" : "left",
        fontFamily: typ === "serif" ? serif : sans,
        fontSize: storlek,
        lineHeight: radhojd,
        fontWeight: vikt,
        letterSpacing: typ === "serif" ? -storlek * 0.022 : -storlek * 0.012,
        color: f
      }}
    >
      {rader.map((rad, r) => {
        let accent = false;
        return (
          <div key={r} style={{ whiteSpace: "nowrap" }}>
            {rad.split(" ").map((ord, i) => {
              let o = ord;
              const borjar = o.startsWith("*");
              if (borjar) {
                accent = true;
                o = o.slice(1);
              }
              const slutar = o.endsWith("*");
              if (slutar) o = o.slice(0, -1);
              const arAccent = accent;
              if (slutar) accent = false;
              const start = fran + index * perOrd;
              index += 1;
              const t = mellan(frame, [start, start + 10], [0, 1]);
              return (
                <span
                  key={i}
                  style={{
                    display: "inline-block",
                    marginRight: storlek * 0.24,
                    opacity: t,
                    transform: `translateY(${(1 - t) * storlek * 0.35}px)`,
                    color: arAccent ? farg.ochre : undefined,
                    fontStyle: arAccent && typ === "serif" ? "italic" : undefined,
                    fontWeight: arAccent && typ === "serif" ? 400 : undefined
                  }}
                >
                  {o}
                </span>
              );
            })}
          </div>
        );
      })}
    </div>
  );
};

export const Chip: React.FC<{
  text: string;
  fran: number;
  ton?: "moss" | "ochre" | "bla" | "ink" | "ljus";
  storlek?: number;
  ikon?: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ text, fran, ton = "moss", storlek = 28, ikon, style }) => {
  const frame = useCurrentFrame();
  const p = pop(frame, fran);
  const bak = { moss: farg.mossLjus, ochre: farg.ochre, bla: farg.blaLjus, ink: farg.ink, ljus: "oklch(0.965 0.008 88 / 0.14)" }[ton];
  const fram = { moss: farg.moss, ochre: farg.ink, bla: farg.bla, ink: farg.paper, ljus: farg.paper }[ton];
  if (frame < fran) return null;
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: storlek * 0.4,
        height: storlek * 2.1,
        padding: `0 ${storlek * 0.85}px`,
        borderRadius: 999,
        background: bak,
        color: fram,
        border: ton === "ljus" ? "2px solid oklch(0.965 0.008 88 / 0.35)" : undefined,
        fontFamily: sans,
        fontSize: storlek,
        fontWeight: 600,
        whiteSpace: "nowrap",
        transform: `scale(${p})`,
        opacity: Math.min(1, p),
        transformOrigin: "left center",
        ...style
      }}
    >
      {ikon}
      {text}
    </div>
  );
};

export const Bock: React.FC<{ storlek?: number; farg?: string }> = ({ storlek = 26, farg: f = farg.moss }) => (
  <svg width={storlek} height={storlek} viewBox="0 0 24 24" fill="none" stroke={f} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 12.5 L9.5 18 L20 6.5" />
  </svg>
);

/** Raden som säger att exemplen är påhittade. Ligger sist i ytan. */
export const Fotnot: React.FC<{ ljus?: boolean; opacity?: number }> = ({ ljus = false, opacity = 1 }) => (
  <div
    style={{
      position: "absolute",
      left: 0,
      right: 0,
      top: YTA2 - 52,
      textAlign: "center",
      fontFamily: sans,
      fontSize: 27,
      fontWeight: 500,
      color: ljus ? farg.inkSvag : "oklch(0.965 0.008 88 / 0.72)",
      opacity
    }}
  >
    {FRISKRIVNING}
  </div>
);

/** Slutbilden: symbolen, två rader, ett steg. Ritas på papper. */
export const Slutbild: React.FC<{ rad1: string; rad2: string; under: string }> = ({ rad1, rad2, under }) => {
  const frame = useCurrentFrame();
  const symbol = pop(frame, 4);
  const cta = pop(frame, 34);
  const puls = frame > 56 ? 1 + Math.sin((frame - 56) / 7) * 0.012 : 1;
  return (
    <>
      <div style={{ position: "absolute", left: 0, right: 0, top: 110, display: "flex", justifyContent: "center" }}>
        <Img
          src={staticFile("symbol-svart.svg")}
          style={{ width: 250, transform: `scale(${symbol}) rotate(${(1 - symbol) * -12}deg)`, opacity: Math.min(1, symbol) }}
        />
      </div>
      <Rader rader={[rad1, rad2]} fran={12} y={400} storlek={104} farg={farg.ink} centrerad perOrd={4} />
      <div style={{ position: "absolute", left: 0, right: 0, top: 730, display: "flex", justifyContent: "center" }}>
        <div
          style={{
            background: farg.ink,
            color: farg.paper,
            fontFamily: sans,
            fontSize: 44,
            fontWeight: 600,
            padding: "32px 54px",
            borderRadius: 999,
            transform: `scale(${cta * puls})`,
            opacity: Math.min(1, cta),
            boxShadow: "0 24px 60px oklch(0.15 0.016 252 / 0.22)",
            whiteSpace: "nowrap"
          }}
        >
          Prova demon: <span style={{ color: farg.ochre }}>snajp.se/demo</span>
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 890,
          textAlign: "center",
          fontFamily: sans,
          fontSize: 31,
          color: farg.inkDov,
          opacity: Math.min(1, cta)
        }}
      >
        {under}
      </div>
    </>
  );
};
