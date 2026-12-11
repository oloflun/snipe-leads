/**
 * Kundens egen fot, den rena logiken (utan anrop, så att den går att testa för sig).
 * Speglar backendens `utskicksfot.bygg_fot` med `egen` och `egen_fot.normalisera`:
 * ändras formen där, ändra här.
 */

/** Kundens egen fot: raderna, och vad de två länkarna säger. Adresserna sätter backenden. */
export type Fotdelar = { text: string; policytext: string; avregistreringstext: string };

export const FOT_MAX_RADER = 6;
export const FOT_MAX_LANKTEXT = 120;

/** Radbrytningar så som de kommer ur olika program (Windows, Word): alla räknas, som i backendens `_rader`. */
const RADBRYT = /\r\n?|[\n\v\f\u0085\u2028\u2029]/;

/** Texten rad för rad: blanksteg hopslagna, inga tomma rader och aldrig fotens avgränsare ("--") som egen rad. */
export function fotensRader(text: string): string[] {
  return text
    .split(RADBRYT)
    .map((rad) => rad.replace(/\s+/g, " ").trim())
    .filter((rad) => rad.replace(/ /g, "").replace(/^-+|-+$/g, "") !== "");
}

const lanktext = (t: string) => fotensRader(t).join(" ").replace(/:+$/, "").trim();

/**
 * Den egna fotens text: raderna, sedan de två länkarna som "text: adress". För
 * förhandsvisningen av osparade ändringar; `Mejlfot` visar den som i mejlet.
 */
export function byggEgenFot(delar: Fotdelar, med: { policyUrl: string; provlank: string; sprak: "sv" | "en" }): string {
  return [
    "--",
    ...fotensRader(delar.text),
    `${lanktext(delar.policytext)}: ${med.policyUrl.trim()}`,
    `${lanktext(delar.avregistreringstext)}: ${med.provlank}${med.sprak === "en" ? "?l=en" : ""}`
  ].join("\n");
}

/** Samma fot, bortsett från blanksteg och tomma rader. */
export function likaFot(a: Fotdelar, b: Fotdelar): boolean {
  const ren = (d: Fotdelar) =>
    [
      fotensRader(d.text).join("\n"),
      lanktext(d.policytext),
      lanktext(d.avregistreringstext)
    ].join("\u0000");
  return ren(a) === ren(b);
}
