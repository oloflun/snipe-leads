import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { LEADS, SVAR, UTKAST } from "../data";
import { farg, inn, mellan, pop, sans, serif, ut } from "../tema";
import { Yta, YtaKontext, useYta } from "../delar/Yta";
import { LeadRad, RADHOJD } from "../delar/LeadRad";
import { Markor } from "../delar/Markor";
import { Bock, Chip, Fotnot, Rader, Slutbild, scenIO } from "../delar/Typ";

/**
 * Den rena leadsfilmen: ljus, typografisk, fyra steg och ett löfte.
 *
 *   Krok        0–90    Era nästa kunder finns redan
 *   Hittar     90–195   1  Iris hittar bolagen
 *   Läser     195–300   2  Läser på om vart och ett
 *   Skriver   300–420   3  Skriver ett personligt mejl
 *   Godkänn   420–495   4  Du godkänner, ett klick
 *   Svar      495–570   Svaren kommer till dig
 *   Slut      570–660   symbolen, en mening, ett steg
 *
 * Allt innehåll är påhittat. Stegen är de sajten beskriver: urval ur
 * bolagsregistret, läsning på bolagets egen webbplats, ett personligt mejl
 * på svenska, och en människa som godkänner.
 */
export const LEADSREN_LANGD = 660;

const STEG = [
  { fran: 90, till: 195 },
  { fran: 195, till: 300 },
  { fran: 300, till: 420 },
  { fran: 420, till: 495 }
];

const KORT = { x: 70, y: 270, b: 940, h: 830 };

const Kort: React.FC<{ children: React.ReactNode; hojd?: number; style?: React.CSSProperties }> = ({ children, hojd = KORT.h, style }) => (
  <div
    style={{
      position: "absolute",
      left: KORT.x,
      top: KORT.y,
      width: KORT.b,
      height: hojd,
      background: farg.vit,
      borderRadius: 36,
      border: `1.5px solid ${farg.linje}`,
      boxShadow: "0 40px 90px oklch(0.20 0.018 252 / 0.12)",
      color: farg.ink,
      fontFamily: sans,
      overflow: "hidden",
      ...style
    }}
  >
    {children}
  </div>
);

/** Stegrubriken: siffran i ockra och en rad i Fraunces. */
const Steg: React.FC<{ nr: number; rader: string[] }> = ({ nr, rader }) => {
  const frame = useCurrentFrame();
  const p = pop(frame, 2);
  return (
    <>
      <div
        style={{
          position: "absolute",
          left: 80,
          top: 78,
          width: 96,
          height: 96,
          borderRadius: 48,
          background: farg.ochre,
          color: farg.ink,
          fontFamily: serif,
          fontSize: 58,
          fontWeight: 500,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transform: `scale(${p})`,
          opacity: Math.min(1, p)
        }}
      >
        {nr}
      </div>
      <Rader rader={rader} fran={5} x={206} y={rader.length > 1 ? 52 : 86} storlek={rader.length > 1 ? 68 : 72} farg={farg.ink} perOrd={3} />
    </>
  );
};

// -- Scenerna -------------------------------------------------------------------

const Krok: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 90, 1, 9);
  const streck = mellan(frame, [26, 44], [0, 1]);
  return (
    <Yta style={io}>
      <Rader rader={["Era nästa kunder", "finns redan."]} fran={2} y={270} storlek={114} farg={farg.ink} perOrd={4} radhojd={1.06} />
      <div style={{ position: "absolute", left: 84, top: 536, width: 300 * streck, height: 10, borderRadius: 5, background: farg.ochre }} />
      <Rader rader={["*Ni har bara inte hunnit*", "*skriva till dem.*"]} fran={40} y={600} storlek={84} farg={farg.ink} perOrd={3} />
    </Yta>
  );
};

const SOK = "Byggföretag i Göteborg";

const Hittar: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 105);
  const skrivet = SOK.slice(0, Math.max(0, Math.floor((frame - 8) / 1.3)));
  const antal = Math.round(mellan(frame, [50, 82], [0, 50], ut));
  return (
    <Yta style={io}>
      <Steg nr={1} rader={["Iris hittar bolagen."]} />
      <Kort>
        <div style={{ margin: "36px 40px 0", height: 96, borderRadius: 18, border: `2px solid ${frame < 40 ? farg.ochre : farg.linje}`, boxShadow: frame < 40 ? `0 0 0 5px ${farg.ochreSvag}` : "none", display: "flex", alignItems: "center", gap: 18, padding: "0 28px", fontSize: 38, fontWeight: 500 }}>
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke={farg.inkSvag} strokeWidth="2.4" strokeLinecap="round">
            <circle cx="11" cy="11" r="7" />
            <path d="M16.5 16.5 L21 21" />
          </svg>
          <span style={{ whiteSpace: "pre" }}>{skrivet}</span>
          {frame < 40 && frame % 16 < 9 ? <span style={{ width: 3, height: 44, background: farg.ink, marginLeft: -12 }} /> : null}
        </div>
        <div style={{ margin: "22px 40px 0", display: "flex", gap: 14 }}>
          <Chip text="Göteborg" fran={38} ton="ink" />
          <Chip text="Bygg & anläggning" fran={42} ton="ink" />
          <Chip text="10–50 anställda" fran={46} ton="ink" />
        </div>
        <div style={{ margin: "30px 40px 0", paddingTop: 22, borderTop: `1px solid ${farg.linje}`, display: "flex", alignItems: "baseline", justifyContent: "space-between", opacity: mellan(frame, [48, 56], [0, 1]) }}>
          <span style={{ fontSize: 32, fontWeight: 600 }}>Bolag som passar er</span>
          <span style={{ fontFamily: serif, fontSize: 76, lineHeight: 1, fontWeight: 500, color: farg.ochre, fontVariantNumeric: "tabular-nums" }}>{antal}</span>
        </div>
        <div style={{ position: "absolute", left: 40, right: 40, top: 392, height: 4 * RADHOJD + 20, overflow: "hidden", maskImage: "linear-gradient(to bottom, black 78%, transparent 100%)", WebkitMaskImage: "linear-gradient(to bottom, black 78%, transparent 100%)" }}>
          {LEADS.slice(0, 5).map((lead, i) => {
            const t = mellan(frame, [54 + i * 5, 64 + i * 5], [0, 1]);
            return <LeadRad key={lead.bolag} lead={lead} index={i} bredd={860} opacity={t} forskjutning={(1 - t) * 50} />;
          })}
        </div>
      </Kort>
    </Yta>
  );
};

const Laser: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 105);
  const skan = mellan(frame, [14, 58], [0, 1], (t) => t);
  const skanY = 96 + skan * 350;
  const traff = mellan(frame, [36, 46], [0, 1]);
  const rad = (b: number, key: number) => <div key={key} style={{ height: 18, width: `${b}%`, borderRadius: 9, background: farg.linje, marginTop: 16 }} />;
  return (
    <Yta style={io}>
      <Steg nr={2} rader={["Läser på om", "vart och ett."]} />
      <Kort>
        <div style={{ padding: "32px 40px 0", display: "flex", alignItems: "center", gap: 20 }}>
          <div style={{ width: 64, height: 64, borderRadius: 32, background: farg.mossLjus, color: farg.moss, fontFamily: serif, fontSize: 36, display: "flex", alignItems: "center", justifyContent: "center" }}>A</div>
          <div>
            <div style={{ fontSize: 36, fontWeight: 600 }}>{UTKAST.bolag}</div>
            <div style={{ fontSize: 27, color: farg.inkDov }}>Mölndal · 13 anställda</div>
          </div>
        </div>
        {/* Bolagets egen sajt, förenklad: en webbläsarruta med en läsbar mening. */}
        <div style={{ position: "relative", margin: "28px 40px 0", height: 462, borderRadius: 22, border: `1.5px solid ${farg.linje}`, background: farg.paper, overflow: "hidden" }}>
          <div style={{ height: 64, borderBottom: `1px solid ${farg.linje}`, display: "flex", alignItems: "center", gap: 10, padding: "0 22px" }}>
            {[0, 1, 2].map((i) => (
              <span key={i} style={{ width: 14, height: 14, borderRadius: 7, background: farg.linje }} />
            ))}
            <span style={{ marginLeft: 14, flex: 1, height: 38, borderRadius: 19, background: farg.vit, border: `1px solid ${farg.linjeSvag}`, display: "flex", alignItems: "center", padding: "0 18px", fontSize: 23, color: farg.inkDov }}>
              lundsundbygg.example/nyheter
            </span>
          </div>
          <div style={{ padding: "26px 30px" }}>
            <div style={{ fontFamily: serif, fontSize: 46, fontWeight: 500 }}>Vi har flyttat!</div>
            {rad(92, 1)}
            <div style={{ marginTop: 18, fontSize: 31, lineHeight: 1.4 }}>
              <span
                style={{
                  backgroundImage: `linear-gradient(${farg.ochreSvag}, ${farg.ochreSvag})`,
                  backgroundRepeat: "no-repeat",
                  backgroundSize: `${traff * 100}% 100%`,
                  borderRadius: 6,
                  boxDecorationBreak: "clone",
                  WebkitBoxDecorationBreak: "clone"
                }}
              >
                Sedan i oktober finns vi i nya, större lokaler i Mölndal.
              </span>
            </div>
            {rad(84, 2)}
            {rad(70, 3)}
            {rad(88, 4)}
            {rad(62, 5)}
          </div>
          {frame >= 14 && frame <= 60 ? (
            <div style={{ position: "absolute", left: 0, right: 0, top: skanY, height: 70, background: `linear-gradient(to bottom, transparent, ${farg.ochreSvag})`, borderBottom: `4px solid ${farg.ochre}` }} />
          ) : null}
        </div>
        <div style={{ margin: "26px 40px 0", display: "flex", flexWrap: "wrap", gap: 14 }}>
          <Chip text="Nyhet: ny lokal i Mölndal" fran={50} ton="ochre" storlek={31} />
          <Chip text="Källa: bolagets egen sajt" fran={58} storlek={31} ikon={<Bock storlek={30} />} />
        </div>
      </Kort>
    </Yta>
  );
};

const Skriver: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 120);
  const tecken = Math.max(0, Math.floor((frame - 10) * 4.2));
  const markering = mellan(frame, [70, 84], [0, 1]);
  let kvar = tecken;
  const delar = UTKAST.delar.map((d) => {
    const visat = d.text.slice(0, Math.max(0, kvar));
    kvar -= d.text.length;
    return { ...d, visat };
  });
  const klart = tecken >= UTKAST.delar.reduce((s, d) => s + d.text.length, 0);
  return (
    <Yta style={io}>
      <Steg nr={3} rader={["Skriver ett", "personligt mejl."]} />
      <Kort>
        <div style={{ padding: "34px 44px 0" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 27, color: farg.inkDov }}>
            <span>Till: {UTKAST.till}</span>
            <span style={{ fontWeight: 600, color: farg.moss }}>Utkast 1 av 50</span>
          </div>
          <div style={{ marginTop: 22, paddingBottom: 22, borderBottom: `1px solid ${farg.linje}`, fontSize: 44, fontWeight: 600 }}>{UTKAST.amne}</div>
          <div style={{ marginTop: 26, fontSize: 35, lineHeight: 1.44, whiteSpace: "pre-wrap" }}>
            {delar.map((d, i) =>
              d.markera ? (
                <span
                  key={i}
                  style={{
                    backgroundImage: `linear-gradient(${farg.ochreSvag}, ${farg.ochreSvag})`,
                    backgroundRepeat: "no-repeat",
                    backgroundSize: `${markering * 100}% 100%`,
                    boxDecorationBreak: "clone",
                    WebkitBoxDecorationBreak: "clone",
                    borderRadius: 6
                  }}
                >
                  {d.visat}
                </span>
              ) : (
                <span key={i}>{d.visat}</span>
              )
            )}
            {!klart && frame >= 10 ? <span style={{ display: "inline-block", width: 3, height: 38, background: farg.ink, verticalAlign: -6, marginLeft: 2 }} /> : null}
          </div>
        </div>
        <div style={{ position: "absolute", left: 44, bottom: 40 }}>
          <Chip text="Byggt på det Iris läste på deras sajt" fran={80} ton="ochre" storlek={31} />
        </div>
      </Kort>
    </Yta>
  );
};

const AMNEN = [
  { amne: UTKAST.amne, bolag: UTKAST.bolag },
  { amne: "Tre nya i produktionen", bolag: LEADS[1].bolag },
  { amne: "Servicelöftet på nya hemsidan", bolag: LEADS[2].bolag }
];

const Godkann: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 75);
  const KLICK = 36;
  const klickat = frame >= KLICK;
  const knapp = { x: KORT.x + 40, y: KORT.y + 506, b: KORT.b - 80, h: 116 };
  return (
    <Yta style={io}>
      <Steg nr={4} rader={["Du godkänner.", "*Ett klick.*"]} />
      <Kort hojd={664}>
        <div style={{ padding: "18px 40px 0" }}>
          {AMNEN.map((a, i) => {
            const bock = klickat ? pop(frame, KLICK + 2 + i * 3) : 0;
            return (
              <div key={a.amne} style={{ display: "flex", alignItems: "center", gap: 24, padding: "24px 0", borderBottom: `1px solid ${farg.linje}` }}>
                <div style={{ width: 52, height: 52, borderRadius: 26, border: `2.5px solid ${klickat ? farg.moss : farg.linje}`, background: klickat ? farg.mossLjus : "transparent", display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto" }}>
                  <div style={{ transform: `scale(${bock})`, display: "flex" }}>
                    <Bock storlek={30} />
                  </div>
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 34, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{a.amne}</div>
                  <div style={{ fontSize: 26, color: farg.inkDov }}>{a.bolag}</div>
                </div>
              </div>
            );
          })}
          <div style={{ fontSize: 27, color: farg.inkDov, marginTop: 18 }}>och 47 utkast till</div>
        </div>
        <div
          style={{
            position: "absolute",
            left: 40,
            top: 506,
            width: knapp.b,
            height: knapp.h,
            borderRadius: 20,
            background: klickat ? farg.moss : farg.ink,
            color: farg.paper,
            fontSize: 42,
            fontWeight: 600,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 16,
            transform: `scale(${frame >= KLICK && frame < KLICK + 6 ? 0.96 : 1})`
          }}
        >
          {klickat ? (
            <>
              <Bock storlek={40} farg={farg.paper} /> 50 skickade
            </>
          ) : (
            "Godkänn och skicka alla 50"
          )}
        </div>
      </Kort>
      {Array.from({ length: 12 }, (_, i) => {
        const start = KLICK + 1 + i * 1.3;
        const t = mellan(frame, [start, start + 20], [0, 1], ut);
        const vinkel = (-125 + (i / 11) * 70) * (Math.PI / 180);
        const avst = 120 + t * (460 + (i % 4) * 90);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: 540 + Math.cos(vinkel) * avst - 28,
              top: knapp.y + 58 + Math.sin(vinkel) * avst - 20,
              width: 56,
              height: 40,
              borderRadius: 8,
              background: farg.vit,
              border: `3px solid ${farg.ochre}`,
              opacity: t > 0 ? Math.max(0, 1 - t * 1.15) : 0,
              transform: `rotate(${(i % 2 ? 1 : -1) * t * 35}deg) scale(${0.6 + t * 0.6})`
            }}
          >
            <svg width="50" height="34" viewBox="0 0 50 34">
              <path d="M2 4 L25 20 L48 4" fill="none" stroke={farg.ochre} strokeWidth="3" />
            </svg>
          </div>
        );
      })}
      <Markor
        punkter={[
          { frame: 8, x: 960, y: 1180 },
          { frame: 32, x: 640, y: knapp.y + 66 },
          { frame: 75, x: 640, y: knapp.y + 66 }
        ]}
        klick={[KLICK]}
        synligFran={8}
      />
    </Yta>
  );
};

const Svaren: React.FC = () => {
  const frame = useCurrentFrame();
  const io = scenIO(frame, 75);
  const toner = { ochre: [farg.ochre, farg.ink], moss: [farg.mossLjus, farg.moss], bla: [farg.blaLjus, farg.bla] } as const;
  return (
    <Yta style={io}>
      <Rader rader={["Svaren kommer", "*till din inkorg.*"]} fran={3} y={60} storlek={96} farg={farg.ink} perOrd={3} />
      <div style={{ position: "absolute", left: 70, top: 360, width: 940 }}>
        {[0, 1, 2, 3].map((i) => {
          const s = SVAR[i];
          const p = pop(frame, 10 + i * 11);
          if (frame < 10 + i * 11) return null;
          return (
            <div
              key={i}
              style={{
                height: 160,
                marginBottom: 20,
                borderRadius: 30,
                background: farg.vit,
                border: `1.5px solid ${farg.linje}`,
                boxShadow: "0 24px 60px oklch(0.20 0.018 252 / 0.10)",
                display: "flex",
                alignItems: "center",
                gap: 24,
                padding: "0 34px",
                fontFamily: sans,
                color: farg.ink,
                transform: `translateY(${(1 - p) * -40}px) scale(${0.92 + p * 0.08})`,
                opacity: Math.min(1, p)
              }}
            >
              <div style={{ width: 84, height: 84, borderRadius: 42, background: toner[s.ton][0], color: toner[s.ton][1], fontFamily: serif, fontSize: 42, display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto" }}>{s.namn[0]}</div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 31, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  <span style={{ width: 14, height: 14, borderRadius: 7, background: farg.ochre, flex: "0 0 auto" }} />
                  {s.namn} · {s.bolag.replace(" AB", "")}
                </div>
                <div style={{ fontSize: 31, color: farg.inkDov, marginTop: 6, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{s.text}</div>
              </div>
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
    <Slutbild rad1="Fler kundmöten." rad2="*Mindre letande.*" under="Iris, leadsagenten från Snajp. På svenska." />
  </Yta>
);

/** De fyra stegens förlopp: en tunn linje överst i ytan. */
const Forlopp: React.FC = () => {
  const frame = useCurrentFrame();
  const synlig = mellan(frame, [90, 100], [0, 1]) * (1 - mellan(frame, [495, 505], [0, 1]));
  if (synlig <= 0) return null;
  return (
    <Yta>
      <div style={{ position: "absolute", left: 80, top: 14, width: 920, display: "flex", gap: 14, opacity: synlig }}>
        {STEG.map((s, i) => (
          <div key={i} style={{ flex: 1, height: 8, borderRadius: 4, background: farg.linje, overflow: "hidden" }}>
            <div style={{ width: `${mellan(frame, [s.fran, s.till], [0, 100], (t) => t)}%`, height: "100%", background: farg.ochre }} />
          </div>
        ))}
      </div>
    </Yta>
  );
};

const Papper: React.FC = () => {
  const frame = useCurrentFrame();
  const { topp } = useYta();
  const mitt = topp + 620;
  return (
    <AbsoluteFill style={{ background: farg.paper }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(900px circle at ${78 + Math.sin(frame / 160) * 8}% ${mitt - 420}px, oklch(0.74 0.16 64 / 0.13), transparent 62%),
            radial-gradient(1000px circle at ${18 + Math.cos(frame / 180) * 8}% ${mitt + 460}px, oklch(0.48 0.12 252 / 0.07), transparent 62%)`
        }}
      />
    </AbsoluteFill>
  );
};

export const LeadsRen: React.FC<{ hojd: number; ljud?: boolean }> = ({ hojd, ljud = true }) => (
  <YtaKontext.Provider value={{ topp: hojd >= 1900 ? 330 : 45, hojd }}>
    <AbsoluteFill>
      <Papper />
      <Forlopp />
      <Sequence durationInFrames={90}>
        <Krok />
      </Sequence>
      <Sequence from={90} durationInFrames={105}>
        <Hittar />
      </Sequence>
      <Sequence from={195} durationInFrames={105}>
        <Laser />
      </Sequence>
      <Sequence from={300} durationInFrames={120}>
        <Skriver />
      </Sequence>
      <Sequence from={420} durationInFrames={75}>
        <Godkann />
      </Sequence>
      <Sequence from={495} durationInFrames={75}>
        <Svaren />
      </Sequence>
      <Sequence from={570} durationInFrames={90}>
        <Slut />
      </Sequence>
      {ljud ? <Audio src={staticFile("ljud-leadsren.wav")} /> : null}
    </AbsoluteFill>
  </YtaKontext.Provider>
);
