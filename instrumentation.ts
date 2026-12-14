import type { Instrumentation } from "next";

/**
 * Fel när servern ritar en sida eller kör en route når Snajp direkt (Antons
 * beställning 2026-11-30, docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md § 2.3).
 *
 * Next anropar `onRequestError` för varje fel servern fångar. Felet blir ett
 * plattformsärende och ett prioriterat mejl i backenden
 * (snajp-support/app/felrapport.py), avdubblat så att samma fel ger ett ärende.
 *
 * Rapporten bär sökvägen (utan frågesträng, med id:n utbytta), metoden, vilken
 * sorts kod som föll och Nexts opaka `digest`, och med `GRANSKARE_PA` på också
 * spårets filnamn, funktioner och rader. Aldrig felmeddelandet eller
 * rubrikerna: de kan bära kunddata.
 */
export const onRequestError: Instrumentation.onRequestError = async (err, request, context) => {
  try {
    // Bara i Node-körningen: där finns backendens adress och master-nyckeln.
    if (process.env.NEXT_RUNTIME !== "nodejs") return;
    const { granskarePa, rapportkropp, sparUrFel } = await import("@/lib/felrapport");
    const digest = typeof err === "object" && err !== null && "digest" in err ? String((err as { digest?: unknown }).digest ?? "") : "";
    // Spåret (filnamn, funktioner, rader, aldrig meddelandet) bara när GRANSKARE_PA är på.
    const spar = granskarePa() ? sparUrFel(err) : null;
    const kropp = rapportkropp({ kod: 500, vag: request.path, metod: request.method, referens: digest, feltyp: "fetch", spar });
    if (!kropp) return;
    const { skickaTillBackenden } = await import("@/lib/felrapport-server");
    await skickaTillBackenden({ ...kropp, kalla: "webbserver", feltyp: sort(context.routeType) });
  } catch {
    // Rapporten får aldrig bli ett nytt fel i felhanteringen.
  }
};

function sort(routeType: string): string {
  return ["render", "route", "action", "proxy"].includes(routeType) ? routeType : "server";
}
