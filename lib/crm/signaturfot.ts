/**
 * Kundens egen fot, den rena logiken (utan anrop, så att den går att testa för sig).
 * Speglar backendens `utskicksfot.bygg_fot` med `egen` och `egen_fot.normalisera`:
 * ändras formen där, ändra här.
 */

/** Kundens egen fot: raderna, och vad de två länkarna säger. Adresserna sätter backenden. */
export type Fotdelar = { text: string; policytext: string; avregistreringstext: string };

export const FOT_MAX_RADER = 6;
export const FOT_MAX_LANKTEXT = 120;

const lanktext = (t: string) => t.trim().replace(/:+$/, "").trim();

/**
 * Den egna fotens text: raderna, sedan de två länkarna som "text: adress". För
 * förhandsvisningen av osparade ändringar; `Mejlfot` visar den som i mejlet.
 */
export function byggEgenFot(delar: Fotdelar, med: { policyUrl: string; provlank: string; sprak: "sv" | "en" }): string {
  const rader = delar.text
    .split("\n")
    .map((rad) => rad.trim())
    .filter((rad) => rad && rad !== "--");
  return [
    "--",
    ...rader,
    `${lanktext(delar.policytext)}: ${med.policyUrl.trim()}`,
    `${lanktext(delar.avregistreringstext)}: ${med.provlank}${med.sprak === "en" ? "?l=en" : ""}`
  ].join("\n");
}

/** Samma fot, bortsett från blanksteg och tomma rader. */
export function likaFot(a: Fotdelar, b: Fotdelar): boolean {
  const ren = (d: Fotdelar) =>
    [
      d.text
        .split("\n")
        .map((r) => r.trim())
        .filter(Boolean)
        .join("\n"),
      lanktext(d.policytext),
      lanktext(d.avregistreringstext)
    ].join("\u0000");
  return ren(a) === ren(b);
}
