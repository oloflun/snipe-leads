/**
 * Mjuk hjulscroll i allt som rullar inuti en sida: CRM:ets blad, listor, menyer,
 * dialoger, chattpanelen och kanbantavlan (Sebbe 2026-12-14: samma mjuka scroll på
 * hela Snajp, och hjulet ska fungera i varje flik).
 *
 * De publika sidorna scrollar fönstret och sköts av Lenis (smooth-scroll.js). I
 * produkten står fönstret still och en behållare rullar, ofta flera på samma sida.
 * I stället för en Lenis per behållare finns EN lyssnare, som vid varje hjulsteg
 * letar upp den behållare webbläsaren själv hade rullat och glider den dit. En ny vy
 * får det utan att göra något. Takten är husets, samma tal som i smooth-scroll.js.
 *
 * Allt annat än hjulet är webbläsarens eget: tangentbord, rullningslist, pekskärm,
 * zoom (ctrl) och sidled (shift, styrplattan). Flyttas behållaren av något annat
 * medan den glider (listan dras, en vy hoppar till en rad) släpper glidningen.
 */
export const TAKT = 0.075;
export const HJUL = 0.6;
/** Så länge efter senaste hjulsteget stannar hjulet i samma behållare, också vid dess slut. */
const SPARR_MS = 180;

type Axel = "x" | "y";

/** Nästa läge i glidningen. Samma kurva som Lenis, oberoende av skärmens bildfrekvens. */
export function nastaLage(nu: number, mal: number, sekunder: number): number {
  const nytt = nu + (mal - nu) * (1 - Math.exp(-TAKT * 60 * sekunder));
  return Math.abs(mal - nytt) < 0.5 ? mal : nytt;
}

/** Hjulets steg i bildpunkter: Firefox räknar i rader, vissa möss i sidor. */
export function hjulsteg(delta: number, lage: number, sida: number): number {
  return delta * (lage === 1 ? 100 / 6 : lage === 2 ? sida : 1) * HJUL;
}

/** Finns det något kvar att rulla åt det hållet? */
export function kanRulla(lage: number, max: number, steg: number): boolean {
  return steg > 0 ? lage < max - 1 : lage > 0.5;
}

type Glidning = { axel: Axel; mal: number; lage: number; skrivet: number };
const glidningar = new Map<Element, Glidning>();
let ram = 0;
let forra = 0;

const lasa = (el: Element, axel: Axel) => (axel === "y" ? el.scrollTop : el.scrollLeft);
const storst = (el: Element, axel: Axel) => (axel === "y" ? el.scrollHeight - el.clientHeight : el.scrollWidth - el.clientWidth);

function bildruta(nu: number) {
  // En bildruta som dröjt räknas som högst två: glidningen fortsätter, den hoppar inte ikapp.
  const sekunder = Math.min(nu - forra, 34) / 1000;
  forra = nu;
  for (const [el, g] of glidningar) {
    if (!el.isConnected || Math.abs(lasa(el, g.axel) - g.skrivet) > 2) {
      glidningar.delete(el);
      continue;
    }
    g.mal = Math.max(0, Math.min(g.mal, storst(el, g.axel)));
    g.lage = nastaLage(g.lage, g.mal, sekunder);
    el.scrollTo({ [g.axel === "y" ? "top" : "left"]: g.lage, behavior: "instant" });
    g.skrivet = lasa(el, g.axel);
    if (g.lage === g.mal) glidningar.delete(el);
  }
  ram = glidningar.size ? requestAnimationFrame(bildruta) : 0;
}

/** Glid behållaren ett steg. Anropas igen under glidningen flyttas målet, farten bryts inte. */
export function glid(el: Element, axel: Axel, steg: number): void {
  const pagar = glidningar.get(el);
  const lage = lasa(el, axel);
  const fran = pagar?.axel === axel ? pagar : { axel, mal: lage, lage, skrivet: lage };
  fran.mal = Math.max(0, Math.min(fran.mal + steg, storst(el, axel)));
  glidningar.set(el, fran);
  if (!ram) {
    forra = performance.now();
    ram = requestAnimationFrame(bildruta);
  }
}

/** Behållaren webbläsaren hade rullat, eller null när den ska få sköta steget själv. */
function hittaBehallare(e: WheelEvent, steg: number, fonstret: boolean): Element | null {
  const rot = document.scrollingElement;
  for (const nod of e.composedPath()) {
    if (!(nod instanceof HTMLElement)) continue;
    if (nod instanceof HTMLSelectElement) return null;
    if (nod === document.body || nod === document.documentElement) break;
    const stil = getComputedStyle(nod);
    const max = storst(nod, "y");
    if (max > 1 && (stil.overflowY === "auto" || stil.overflowY === "scroll")) {
      if (kanRulla(nod.scrollTop, max, steg)) return nod;
      if (stil.overscrollBehaviorY !== "auto") return null;
    }
    // En dialog eller fast panel för aldrig hjulet vidare till sidan bakom.
    if (stil.position === "fixed") return null;
  }
  if (!fonstret || !rot) return null;
  // En öppen dialog låser sidan med overflow: hidden.
  const last = [document.documentElement, document.body].some((el) => /hidden|clip/.test(getComputedStyle(el).overflowY));
  return !last && kanRulla(rot.scrollTop, storst(rot, "y"), steg) ? rot : null;
}

/**
 * Börja lyssna. `fonstret` säger om även sidans egen scroll ska glidas här; falskt där
 * Lenis äger den, så att två ägare aldrig drar i samma scroll. Returnerar en avanmälan.
 */
export function startaHjulscroll(fonstret: boolean): () => void {
  let senast: { el: Element; tid: number } | null = null;

  const hjul = (e: WheelEvent) => {
    if (e.defaultPrevented || !e.cancelable || e.ctrlKey || e.shiftKey) return;
    if (e.deltaY === 0 || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    const steg = hjulsteg(e.deltaY, e.deltaMode, innerHeight);
    const spar = fonstret && senast && e.timeStamp - senast.tid < SPARR_MS && e.composedPath().includes(senast.el) ? senast.el : null;
    const el = spar ?? hittaBehallare(e, steg, fonstret);
    if (!el) return;
    e.preventDefault();
    senast = { el, tid: e.timeStamp };
    glid(el, "y", steg);
  };

  window.addEventListener("wheel", hjul, { passive: false });
  return () => {
    window.removeEventListener("wheel", hjul);
    glidningar.clear();
  };
}
