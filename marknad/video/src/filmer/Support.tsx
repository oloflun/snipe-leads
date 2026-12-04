import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, staticFile, useCurrentFrame } from "remotion";
import { farg, inn, mellan, pop, sans, serif, ut } from "../tema";
import { Yta, YtaKontext, useYta } from "../delar/Yta";
import { Panel } from "../delar/Panel";
import { Bock, Chip, Fotnot, Rader, Slutbild, Strom, scenIO } from "../delar/Typ";

/**
 * Supportfilmen: natten då kontoret är stängt och kunden ändå får svar.
 *
 *   Natt        0–75    23:47, kontoret är stängt, kunden skriver
 *   Svaret     75–210   agenten svarar på sekunder, ur kunskapsbasen
 *   Språk     210–345   engelska i chatten, svenska i mejlen
 *   Lämna     345–465   återbetalningen går till en människa, med underlag
 *   Morgon    465–570   papperet sveper in: det som hände medan du sov
 *   Slut      570–660   symbolen, en mening, ett steg
 *
 * Allt innehåll är påhittat. Påståendena följer det sajten säger om
 * agenten: svenska och engelska, chatt och mejl, svar ur kundens egen
 * kunskapsbas, och återbetalningar går alltid till en människa.
 */
export const SUPPORT_LANGD = 660;
const MORGON = 465;

const Bubbla: React.FC<{
  sida: "kund" | "agent";
  fran: number;
  children: React.ReactNode;
  bredd?: number;
}> = ({ sida, fran, children, bredd = 740 }) => {
  const frame = useCurrentFrame();
  if (frame < fran) return null;
  const p = pop(frame, fran);
  const kund = sida === "kund";
  return (
    <div style={{ display: "flex", justifyContent: kund ? "flex-end" : "flex-start", marginBottom: 22 }}>
      <div
        style={{
          maxWidth: bredd,
          padding: "24px 30px",
          borderRadius: 30,
          borderBottomRightRadius: kund ? 8 : 30,
          borderBottomLeftRadius: kund ? 30 : 8,
          background: kund ? farg.ink : farg.vit,
          border: kund ? "none" : `1.5px solid ${farg.linje}`,
          color: kund ? farg.paper : farg.ink,
          fontFamily: sans,
          fontSize: 38,
          lineHeight: 1.36,
          transform: `scale(${0.7 + p * 0.3})`,
          opacity: Math.min(1, p),
          transformOrigin: kund ? "right bottom" : "left bottom"
        }}
      >
        {children}
      </div>
    </div>
  );
};

const Skriver: React.FC<{ fran: number; till: number }> = ({ fran, till }) => {
  const frame = useCurrentFrame();
  if (frame < fran || frame >= till) return null;
  return (
    <div style={{ display: "flex", marginBottom: 22 }}>
      <div style={{ padding: "26px 30px", borderRadius: 30, borderBottomLeftRadius: 8, background: farg.vit, border: `1.5px solid ${farg.linje}`, display: "flex", gap: 10 }}>
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            style={{
              width: 16,
              height: 16,
              borderRadius: 8,
              background: farg.inkSvag,
              transform: `translateY(${Math.sin((frame - fran) / 2.2 - i * 0.9) * 7}px)`,
              opacity: 0.5 + 0.5 * Math.sin((frame - fran) / 2.2 - i * 0.9)
            }}
          />
        ))}
      </div>
    </div>
  );
};

const Chatt: React.FC<{
  y: number;
  hojd: number;
  klocka: string;
  kanal?: string;
  children: React.ReactNode;
}> = ({ y, hojd, klocka, kanal = "Chatten på er hemsida", children }) => (
  <Panel x={70} y={y} bredd={940} hojd={hojd}>
    <div style={{ height: 112, padding: "0 38px", display: "flex", alignItems: "center", gap: 22, borderBottom: `1px solid ${farg.linje}` }}>
      <div style={{ width: 68, height: 68, borderRadius: 34, background: farg.ink, display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto" }}>
        <Img src={staticFile("symbol-vit.svg")} style={{ width: 40 }} />
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 32, fontWeight: 600 }}>Supportagenten</div>
        <div style={{ fontSize: 25, color: farg.inkDov, display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 13, height: 13, borderRadius: 7, background: farg.moss, display: "inline-block" }} />
          {kanal}
        </div>
      </div>
      <div style={{ fontFamily: serif, fontSize: 36, color: farg.inkDov, fontVariantNumeric: "tabular-nums" }}>{klocka}</div>
    </div>
    <div style={{ padding: "34px 38px 0" }}>{children}</div>
  </Panel>
);

const Klocka: React.FC<{ storlek?: number }> = ({ storlek = 26 }) => (
  <svg width={storlek} height={storlek} viewBox="0 0 24 24" fill="none" stroke={farg.moss} strokeWidth="2.6" strokeLinecap="round">
    <circle cx="12" cy="13" r="8" />
    <path d="M12 9 V13 L14.5 15 M9.5 2.5 H14.5" />
  </svg>
);

// -- Scenerna -------------------------------------------------------------------

const Natt: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 75, 8, 8);
  const kolon = Math.floor(frame / 15) % 2 === 0 ? 1 : 0.25;
  return (
    <Yta style={io}>
      <div
        style={{
          position: "absolute",
          left: 76,
          top: 110,
          fontFamily: serif,
          fontSize: 330,
          lineHeight: 1,
          fontWeight: 500,
          letterSpacing: -12,
          color: farg.paper,
          fontVariantNumeric: "tabular-nums",
          opacity: mellan(frame, [0, 10], [0, 1]),
          transform: `scale(${mellan(frame, [0, 14], [1.12, 1])})`,
          transformOrigin: "left center"
        }}
      >
        23<span style={{ opacity: kolon, color: farg.ochre }}>:</span>47
      </div>
      <Rader rader={["Kontoret är stängt.", "*Kunden skriver ändå.*"]} fran={12} y={470} storlek={84} perOrd={4} />
      <div style={{ position: "absolute", left: 70, right: 70, top: 760 }}>
        <div style={{ textAlign: "right", fontFamily: sans, fontSize: 26, color: "oklch(0.965 0.008 88 / 0.7)", marginBottom: 12, opacity: mellan(frame, [40, 48], [0, 1]) }}>
          Johan · chatten på er hemsida
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <div
            style={{
              maxWidth: 760,
              padding: "28px 34px",
              borderRadius: 34,
              borderBottomRightRadius: 8,
              background: farg.paper,
              color: farg.ink,
              fontFamily: sans,
              fontSize: 40,
              lineHeight: 1.35,
              boxShadow: "0 30px 70px oklch(0.10 0.016 252 / 0.5)",
              transform: `scale(${0.7 + pop(frame, 40) * 0.3})`,
              opacity: Math.min(1, pop(frame, 40)),
              transformOrigin: "right bottom"
            }}
          >
            Hej! Var är mitt paket? Det skulle ha kommit i dag.
          </div>
        </div>
      </div>
      <Fotnot />
    </Yta>
  );
};

const SVAR_1 = "Hej Johan! Paketet lämnade lagret i går och levereras i morgon före klockan 12. Du följer det här: spårningslänk.";

const Svaret: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 135);
  const sek = Math.min(4, Math.max(0, Math.floor((frame - 12) / 7)));
  return (
    <Yta style={io}>
      <Rader rader={["Svar på sekunder.", "*Dygnet runt.*"]} fran={4} y={36} storlek={84} />
      <Chatt y={262} hojd={720} klocka="23:47">
        <Bubbla sida="kund" fran={0}>
          Hej! Var är mitt paket? Det skulle ha kommit i dag.
        </Bubbla>
        <Skriver fran={10} till={38} />
        <Bubbla sida="agent" fran={38}>
          <Strom text={SVAR_1} frame={frame} start={38} perRuta={3.4} />
        </Bubbla>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 14, marginTop: 6 }}>
          <Chip text={`Svar på ${sek} sekunder`} fran={76} storlek={31} ikon={<Klocka storlek={30} />} />
          <Chip text="Ur er egen kunskapsbas" fran={84} storlek={31} ton="ochre" />
        </div>
      </Chatt>
      <Fotnot />
    </Yta>
  );
};

const SVAR_EN = "Yes, we do. Delivery to Norway takes 3 to 5 working days.";
const SVAR_MEJL = "Hej Anna! Självklart. Skicka tillbaka jackan med returetiketten i paketet, så skickar vi storlek M samma dag som den kommer in.";

const Sprak: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 135);
  const mejl = pop(frame, 60);
  return (
    <Yta style={io}>
      <Rader rader={["Svenska och engelska.", "*Chatt och mejl.*"]} fran={4} y={36} storlek={84} />
      <Chatt y={250} hojd={450} klocka="00:12">
        <Bubbla sida="kund" fran={6}>
          Do you ship to Norway?
        </Bubbla>
        <Skriver fran={14} till={26} />
        <Bubbla sida="agent" fran={26}>
          <Strom text={SVAR_EN} frame={frame} start={26} perRuta={3.4} />
        </Bubbla>
      </Chatt>
      {frame >= 60 ? (
        <div style={{ opacity: Math.min(1, mejl), transform: `translate(${(1 - mejl) * 260}px, ${(1 - mejl) * 40}px) rotate(${(1 - mejl) * 3}deg)` }}>
          <Panel x={110} y={722} bredd={900} hojd={446} style={{ background: farg.vit }}>
            <div style={{ padding: "26px 38px 0" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 26, color: farg.inkDov }}>
                <span>Mejl · från Anna Lindqvist</span>
                <span style={{ fontFamily: serif, fontSize: 32 }}>01:30</span>
              </div>
              <div style={{ fontSize: 38, fontWeight: 600, marginTop: 10, paddingBottom: 16, borderBottom: `1px solid ${farg.linje}` }}>
                Byta storlek på order 1042
              </div>
              <div style={{ fontSize: 33, lineHeight: 1.4, marginTop: 16 }}>
                <Strom text={SVAR_MEJL} frame={frame} start={70} perRuta={3.6} />
              </div>
              <div style={{ marginTop: 18 }}>
                <Chip text="Besvarat automatiskt" fran={108} ikon={<Bock />} />
              </div>
            </div>
          </Panel>
        </div>
      ) : null}
      <Fotnot />
    </Yta>
  );
};

const SVAR_LAMNA = "Det här ska en kollega titta på. Jag har lämnat över till Maria med hela ärendet, så du slipper förklara igen.";

const Lamna: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 120);
  const kort = pop(frame, 70);
  return (
    <Yta style={io}>
      <Rader rader={["Hittar aldrig på.", "*Lämnar över när det behövs.*"]} fran={4} y={36} storlek={70} />
      <Chatt y={236} hojd={640} klocka="02:05">
        <Bubbla sida="kund" fran={6}>
          Jag har blivit dubbeldragen på kortet. Jag vill ha pengarna tillbaka.
        </Bubbla>
        <Skriver fran={16} till={30} />
        <Bubbla sida="agent" fran={30}>
          <Strom text={SVAR_LAMNA} frame={frame} start={30} perRuta={3.4} />
        </Bubbla>
      </Chatt>
      {frame >= 70 ? (
        <div
          style={{
            position: "absolute",
            left: 110,
            top: 912,
            width: 860,
            padding: "26px 32px",
            boxSizing: "border-box",
            borderRadius: 30,
            background: farg.paper,
            border: `3px solid ${farg.ochre}`,
            boxShadow: "0 30px 70px oklch(0.10 0.016 252 / 0.5)",
            display: "flex",
            alignItems: "center",
            gap: 24,
            fontFamily: sans,
            color: farg.ink,
            transform: `translateY(${(1 - kort) * 70}px) scale(${0.92 + kort * 0.08})`,
            opacity: Math.min(1, kort)
          }}
        >
          <div style={{ width: 84, height: 84, borderRadius: 42, background: farg.ochre, fontFamily: serif, fontSize: 44, display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto" }}>M</div>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 34, fontWeight: 600 }}>Överlämnat till Maria</div>
            <div style={{ fontSize: 28, color: farg.inkDov, marginTop: 4 }}>Samtalet och kvittot följer med</div>
          </div>
          <div style={{ fontSize: 26, fontWeight: 600, padding: "10px 20px", borderRadius: 999, background: farg.ochreSvag }}>Till en människa</div>
        </div>
      ) : null}
      <Fotnot />
    </Yta>
  );
};

const RAPPORT: { tal: number; text: string }[] = [
  { tal: 42, text: "frågor besvarade direkt" },
  { tal: 5, text: "utkast väntar på ditt ja" },
  { tal: 3, text: "lämnade till dig, med underlag" }
];

const Morgon: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 105, 1, 8);
  return (
    <Yta style={io}>
      <div
        style={{
          position: "absolute",
          left: 80,
          top: 40,
          fontFamily: serif,
          fontSize: 120,
          lineHeight: 1,
          color: farg.ink,
          letterSpacing: -4,
          fontVariantNumeric: "tabular-nums",
          opacity: mellan(frame, [8, 18], [0, 1])
        }}
      >
        07<span style={{ color: farg.ochre }}>:</span>30
      </div>
      <Rader rader={["Medan du sov:"]} fran={12} y={190} storlek={104} farg={farg.ink} />
      <div style={{ position: "absolute", left: 80, top: 390, width: 920 }}>
        {RAPPORT.map((r, i) => {
          const start = 26 + i * 12;
          const t = mellan(frame, [start, start + 12], [0, 1]);
          const tal = Math.round(mellan(frame, [start, start + 18], [0, r.tal], ut));
          return (
            <div
              key={r.text}
              style={{
                display: "flex",
                alignItems: "baseline",
                gap: 34,
                padding: "22px 0 26px",
                borderTop: `1.5px solid ${farg.linje}`,
                borderBottom: i === RAPPORT.length - 1 ? `1.5px solid ${farg.linje}` : undefined,
                opacity: t,
                transform: `translateY(${(1 - t) * 30}px)`
              }}
            >
              <span style={{ fontFamily: serif, fontSize: 150, lineHeight: 1, fontWeight: 500, color: farg.ochre, width: 210, textAlign: "right", letterSpacing: -5, fontVariantNumeric: "tabular-nums" }}>{tal}</span>
              <span style={{ fontFamily: sans, fontSize: 46, fontWeight: 500, color: farg.ink }}>{r.text}</span>
            </div>
          );
        })}
      </div>
      <Fotnot ljus />
    </Yta>
  );
};

const Slut: React.FC = () => (
  <Yta>
    <Slutbild rad1="Kundtjänst som" rad2="*aldrig stänger.*" under="Supportagenten från Snajp. På svenska och engelska." />
  </Yta>
);

const Natthimmel: React.FC = () => {
  const frame = useCurrentFrame();
  const { topp } = useYta();
  const mitt = topp + 620;
  const svep = mellan(frame, [MORGON, MORGON + 20], [0, 1]);
  return (
    <AbsoluteFill style={{ background: farg.inkDjup }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(900px circle at ${24 + Math.sin(frame / 150) * 8}% ${mitt - 380}px, oklch(0.48 0.12 252 / 0.30), transparent 62%),
            radial-gradient(760px circle at ${82 + Math.cos(frame / 170) * 8}% ${mitt + 420}px, oklch(0.74 0.16 64 / 0.13), transparent 62%)`
        }}
      />
      <AbsoluteFill style={{ background: farg.paper, clipPath: `circle(${svep * 1600}px at 540px ${mitt}px)` }} />
    </AbsoluteFill>
  );
};

export const Support: React.FC<{ hojd: number; ljud?: boolean }> = ({ hojd, ljud = true }) => (
  <YtaKontext.Provider value={{ topp: hojd >= 1900 ? 330 : 45, hojd }}>
    <AbsoluteFill>
      <Natthimmel />
      <Sequence durationInFrames={75}>
        <Natt />
      </Sequence>
      <Sequence from={75} durationInFrames={135}>
        <Svaret />
      </Sequence>
      <Sequence from={210} durationInFrames={135}>
        <Sprak />
      </Sequence>
      <Sequence from={345} durationInFrames={120}>
        <Lamna />
      </Sequence>
      <Sequence from={MORGON} durationInFrames={105}>
        <Morgon />
      </Sequence>
      <Sequence from={570} durationInFrames={90}>
        <Slut />
      </Sequence>
      {ljud ? <Audio src={staticFile("ljud-support.wav")} /> : null}
    </AbsoluteFill>
  </YtaKontext.Provider>
);
