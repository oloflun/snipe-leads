"use client";

/**
 * Tavlans rullning i sidled (Antons punkt 6, 2026-11-28: "väldigt svår att
 * navigera sidledes, scrollen fungerar inte automatiskt eller gör att man råkar
 * klicka på någon av rutorna").
 *
 * - Hjulet: ett lodrätt hjul över tavlan rullar i sidled, utom över en kolumns
 *   kort som själva kan rulla dit hjulet pekar. Shift och styrplattans sidledsdrag
 *   rullar alltid i sidled.
 * - Dra i tom yta (mellan korten, i kolumnens huvud): tavlan följer pekaren, med
 *   gripmarkör. Bara mus; på pekskärm rullar fingret som vanligt.
 * - Medan ett kort dras rullar tavlan själv när pekaren närmar sig en kant.
 * - `rorde()` säger om pekaren flyttats mer än en liten bit sedan den trycktes ned,
 *   så att ett försök att dra aldrig öppnar kortet.
 * - `steg(-1 | 1)` rullar en kolumn åt gången (pilarna i vyraden), och `kanter`
 *   säger om det finns mer åt vänster och höger.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { glid, hjulsteg } from "@/lib/hjulscroll";

const KANTZON = 64;
const MAXFART = 18;
const KLICKGRANS = 5;
/** En kolumn (288 px) och mellanrummet (12 px). */
const KOLUMNSTEG = 300;

/** Element som själva tar emot pekaren: där startar ingen panorering. */
const INTERAKTIV = ".crm-tavla-kort, button, a, input, textarea, select, [role='button'], [role='menu']";

export function useTavlarullning() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [kanter, setKanter] = useState({ vanster: false, hoger: false });
  const nedtryck = useRef<{ x: number; y: number } | null>(null);
  const rordeRef = useRef(false);
  const fart = useRef(0);
  const ram = useRef<number | null>(null);

  const mat = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const vanster = el.scrollLeft > 1;
    const hoger = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
    setKanter((k) => (k.vanster === vanster && k.hoger === hoger ? k : { vanster, hoger }));
  }, []);

  // Ref-callback: tavlan monteras först när svaret kommit.
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const satt = useCallback((nod: HTMLDivElement | null) => {
    ref.current = nod;
    setEl(nod);
  }, []);

  useEffect(() => {
    if (!el) return;
    mat();
    const observerare = new ResizeObserver(mat);
    observerare.observe(el);

    // Hjulet. Icke-passiv lyssnare, så att sidledsrullningen kan ta över det lodräta hjulet.
    const hjul = (e: WheelEvent) => {
      if (el.scrollWidth <= el.clientWidth) return;
      const sidled = Math.abs(e.deltaX) > Math.abs(e.deltaY);
      if (sidled) return; // Styrplattans sidledsdrag rullar redan rätt.
      if (!e.shiftKey) {
        // Över en kolumns kort som kan rulla åt hjulets håll: låt kolumnen rulla.
        const lista = (e.target as HTMLElement | null)?.closest<HTMLElement>(".crm-tavla-kortlista");
        if (lista && lista.scrollHeight > lista.clientHeight) {
          const nerat = e.deltaY > 0;
          const kanNer = lista.scrollTop + lista.clientHeight < lista.scrollHeight - 1;
          const kanUpp = lista.scrollTop > 0;
          if ((nerat && kanNer) || (!nerat && kanUpp)) return;
        }
      }
      e.preventDefault();
      // Samma mjuka glidning som resten av appen (lib/hjulscroll.ts).
      glid(el, "x", hjulsteg(e.deltaY, e.deltaMode, el.clientWidth));
    };
    el.addEventListener("wheel", hjul, { passive: false });

    // Panorering med musen i tom yta.
    let pan: { x: number; start: number; id: number } | null = null;
    const ned = (e: PointerEvent) => {
      nedtryck.current = { x: e.clientX, y: e.clientY };
      rordeRef.current = false;
      if (e.pointerType !== "mouse" || e.button !== 0) return;
      if ((e.target as HTMLElement | null)?.closest(INTERAKTIV)) return;
      pan = { x: e.clientX, start: el.scrollLeft, id: e.pointerId };
    };
    const flytt = (e: PointerEvent) => {
      const n = nedtryck.current;
      if (n && Math.hypot(e.clientX - n.x, e.clientY - n.y) > KLICKGRANS) rordeRef.current = true;
      if (!pan || e.pointerId !== pan.id) return;
      const dx = e.clientX - pan.x;
      if (!el.hasAttribute("data-panorerar")) {
        if (Math.abs(dx) < 3) return;
        el.setAttribute("data-panorerar", "");
        el.setPointerCapture(pan.id);
      }
      el.scrollLeft = pan.start - dx;
    };
    const upp = (e: PointerEvent) => {
      if (pan && e.pointerId === pan.id) {
        if (el.hasPointerCapture(pan.id)) el.releasePointerCapture(pan.id);
        el.removeAttribute("data-panorerar");
        pan = null;
      }
    };
    el.addEventListener("pointerdown", ned);
    el.addEventListener("pointermove", flytt);
    el.addEventListener("pointerup", upp);
    el.addEventListener("pointercancel", upp);
    el.addEventListener("scroll", mat, { passive: true });

    // Kanterna medan ett kort dras: farten växer ju närmare kanten pekaren är.
    const stoppa = () => {
      fart.current = 0;
      if (ram.current != null) cancelAnimationFrame(ram.current);
      ram.current = null;
    };
    const rulla = () => {
      if (fart.current === 0) return stoppa();
      el.scrollLeft += fart.current;
      ram.current = requestAnimationFrame(rulla);
    };
    const over = (e: DragEvent) => {
      const r = el.getBoundingClientRect();
      const vanster = e.clientX - r.left;
      const hoger = r.right - e.clientX;
      fart.current = vanster < KANTZON ? -MAXFART * (1 - vanster / KANTZON) : hoger < KANTZON ? MAXFART * (1 - hoger / KANTZON) : 0;
      if (fart.current !== 0 && ram.current == null) ram.current = requestAnimationFrame(rulla);
    };
    el.addEventListener("dragover", over);
    el.addEventListener("drop", stoppa);
    el.addEventListener("dragend", stoppa);
    // Ett drag som lämnar tavlan (pekaren utanför) slutar rulla.
    const lamna = (e: DragEvent) => {
      if (!el.contains(e.relatedTarget as Node | null)) stoppa();
    };
    el.addEventListener("dragleave", lamna);
    // Ett drag ger aldrig ett klick på kortet efteråt.
    const dragStart = () => {
      rordeRef.current = true;
    };
    el.addEventListener("dragstart", dragStart);

    return () => {
      observerare.disconnect();
      stoppa();
      el.removeEventListener("wheel", hjul);
      el.removeEventListener("pointerdown", ned);
      el.removeEventListener("pointermove", flytt);
      el.removeEventListener("pointerup", upp);
      el.removeEventListener("pointercancel", upp);
      el.removeEventListener("scroll", mat);
      el.removeEventListener("dragover", over);
      el.removeEventListener("drop", stoppa);
      el.removeEventListener("dragend", stoppa);
      el.removeEventListener("dragleave", lamna);
      el.removeEventListener("dragstart", dragStart);
    };
  }, [el, mat]);

  const steg = useCallback((riktning: -1 | 1) => {
    ref.current?.scrollBy({ left: riktning * KOLUMNSTEG, behavior: "smooth" });
  }, []);

  /** Flyttades pekaren sedan den trycktes ned? Då var det ett drag, inte ett klick. */
  const rorde = useCallback(() => rordeRef.current, []);

  return { satt, kanter, steg, rorde };
}
