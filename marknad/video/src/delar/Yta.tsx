import React, { createContext, useContext } from "react";
import { BREDD } from "../tema";

/**
 * Scenytan: allt som ska läsas ritas här, bara bakgrund och ljuseffekter
 * går utanför.
 *
 * ## Varför ytan skalas in i mittkvadraten (Sebbe 2026-11-14)
 *
 * Första versionen lade ytan så att den rymdes i 4:5-mittbeskärningen av
 * 9:16. På Instagram hamnade rubrikerna ändå utanför bild: inläggsverktyget
 * beskär till en KVADRAT (1:1) om man inte trycker på förstoringspilarna,
 * och profilrutnätet beskär till 3:4. Ytan skalas därför ner och centreras
 * så att den ryms i den mittersta kvadraten med marginal. Då syns allt
 * oavsett om filmen visas som reel (9:16), inlägg (4:5), kvadrat (1:1) eller
 * i rutnätet (3:4), och inget hamnar under Reels knappar.
 */
export type YtaInfo = {
  /** Ytans överkant i bilden, i bildpunkter. */
  topp: number;
  /** Bildens höjd. */
  hojd: number;
  /** Ytans skala; 1 = ritad i full storlek. */
  skala: number;
  /** Ytans egen höjd, oskalad (1330 för Iris-filmen, 1240 för de andra). */
  ytaH: number;
};

/** Ytan ryms i en kvadrat på 1080 minus den här marginalen runt om. */
export const KVADRATMARGINAL = 48;

/** Ytans placering i en bild med höjden `hojd`, centrerad och skalad in i mittkvadraten. */
export function ytaFor(hojd: number, ytaH: number): YtaInfo {
  const ram = BREDD - 2 * KVADRATMARGINAL;
  const skala = Math.min(ram / BREDD, ram / ytaH);
  return { topp: (hojd - ytaH * skala) / 2, hojd, skala, ytaH };
}

export const YtaKontext = createContext<YtaInfo>(ytaFor(1920, 1240));

export const Yta: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => {
  const { topp, skala, ytaH } = useContext(YtaKontext);
  return (
    <div
      style={{
        position: "absolute",
        left: (BREDD - BREDD * skala) / 2,
        top: topp,
        width: BREDD,
        height: ytaH,
        transform: `scale(${skala})`,
        transformOrigin: "0 0"
      }}
    >
      <div style={{ position: "absolute", left: 0, top: 0, width: BREDD, height: ytaH, overflow: "visible", ...style }}>{children}</div>
    </div>
  );
};

export function useYta() {
  return useContext(YtaKontext);
}

/** En punkt i ytan (oskalad y) uttryckt i bildens koordinater: för ljuseffekter utanför ytan. */
export function iBild(y: number, info: YtaInfo): number {
  return info.topp + y * info.skala;
}
