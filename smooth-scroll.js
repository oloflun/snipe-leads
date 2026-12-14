// The project's ONE Lenis instance, driven by GSAP's ticker. Import once, early:
//   import lenis from "./smooth-scroll.js";
// CSS: bundlers `import "lenis/dist/lenis.css"` in the app entry; static HTML
// links node_modules/lenis/dist/lenis.css (importmap: design skill,
// references/scroll/toolchain.md).
// House values, not Lenis defaults (references/scroll/devices.md, measured):
//   respectReducedMotion:false - motion always plays (F-011)
//   anchors:true               - in-page links keep working
//   autoRaf:false              - gsap.ticker is the only RAF loop
//   lerp .075 / wheel .6       - house pace (Anton 2026-09-25)
//   lagSmoothing(500, 33)      - not 0: one stalled frame made scrollTo jump 490-724 px (V3g)
//   allowNestedScroll:true     - a scrollable panel (the chat in the corner) scrolls itself;
//                                Lenis otherwise cancels the wheel event and the panel is dead
//   stopInertiaOnNavigate:true - a link clicked mid-glide: the next page starts at its top
//
// NO FALLBACK TO NATIVE SCROLL (Sebbe 2026-12-14, see docs/BESLUT.md). Between
// 2026-11-23 and 2026-12-14 this file handed the scroll back to the browser when
// frames were dropped, and remembered it for the session. On snajp.se that was the
// stutter: a busy second while the page loaded was enough, and from then on every
// page moved in steps of 100 px per wheel notch while GSAP moved the photographs one
// frame behind. A dropped frame under Lenis costs one frame; the handover cost the
// whole visit. If the page gets heavy, make the page lighter.
import Lenis from "lenis";
import { gsap, ScrollTrigger } from "./gsap.js";

// One scroll owner, also across a dev server's hot reload: if this module is
// evaluated again while a Lenis already drives the window, reuse it. A second
// instance fought the first for scrollTop and read as jitter (2026-10-18).
const finns = typeof window !== "undefined";
const existing = finns ? window.__lenis : undefined;

// The instance outlives a client-side navigation. Inside the app the window stands still
// and a container scrolls (lib/hjulscroll.ts): Lenis cancelled the wheel there, and the
// whole workspace was dead to the mouse wheel. Returning false leaves the event untouched.
let pa = true;
/** Let Lenis smooth the window on this page, or leave the wheel alone (lib/mjukscroll.ts). */
export function satMjukscroll(v) {
  pa = v;
}

const lenis = existing || new Lenis({
  autoRaf: false,
  anchors: true,
  respectReducedMotion: false,
  allowNestedScroll: true,
  stopInertiaOnNavigate: true,
  lerp: 0.075,
  wheelMultiplier: 0.6,
  virtualScroll: () => pa,
});

if (!existing) {
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(500, 33);
  if (finns) window.__lenis = lenis; // jump tests: lenis.scrollTo(el, { immediate: true })
}

export default lenis;
