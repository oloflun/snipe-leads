// Typerna för smooth-scroll.js (allowJs är av): projektets ENDA Lenis-instans.
import type Lenis from "lenis";

declare const lenis: Lenis;
export default lenis;

/** Låter Lenis mjuka hjulet på den här sidan, eller lämnar det åt webbläsaren. */
export function satMjukscroll(pa: boolean): void;
