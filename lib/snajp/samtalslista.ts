/**
 * Lägger in ett sent svar på sin plats i samtalet.
 *
 * Chatten slutar vänta aktivt efter ungefär tre och en halv minut men hämtar
 * svaret i bakgrunden (components/snajp/SupportChat.tsx). Besökaren kan ha
 * ställt fler frågor under tiden, så svaret ska hamna efter SIN fråga, inte
 * sist, och beskedet "det tar längre än vanligt" ska bort.
 *
 * Inga importer, så att rotens testkörare kan läsa filen.
 */
export function laggInSvar<T extends { id: string }>(
  lista: T[],
  efterId: string,
  svar: T,
  taBortId?: string
): T[] {
  const kvar = taBortId ? lista.filter((post) => post.id !== taBortId) : [...lista];
  const plats = kvar.findIndex((post) => post.id === efterId);
  // Frågan finns inte kvar (samtalet har laddats om): svaret läggs sist.
  if (plats === -1) return [...kvar, svar];
  return [...kvar.slice(0, plats + 1), svar, ...kvar.slice(plats + 1)];
}
