import React from "react";
import { Composition } from "remotion";
import { Film, FILM_LANGD } from "./Film";
import { LeadsRen, LEADSREN_LANGD } from "./filmer/LeadsRen";
import { Support, SUPPORT_LANGD } from "./filmer/Support";
import { FPS } from "./tema";

/**
 * Tre filmer, var och en i två format: 9:16 (reel) och 4:5 (inlägg).
 * I film två och tre är 4:5-filen exakt mittbeskärningen av 9:16-filen.
 */
const FILMER = [
  { id: "Iris", komponent: Film, langd: FILM_LANGD },
  { id: "Support", komponent: Support, langd: SUPPORT_LANGD },
  { id: "LeadsRen", komponent: LeadsRen, langd: LEADSREN_LANGD }
] as const;

export const Root: React.FC = () => (
  <>
    {FILMER.map((f) => (
      <React.Fragment key={f.id}>
        <Composition id={`${f.id}-9x16`} component={f.komponent} durationInFrames={f.langd} fps={FPS} width={1080} height={1920} defaultProps={{ hojd: 1920 }} />
        <Composition id={`${f.id}-4x5`} component={f.komponent} durationInFrames={f.langd} fps={FPS} width={1080} height={1350} defaultProps={{ hojd: 1350 }} />
      </React.Fragment>
    ))}
  </>
);
