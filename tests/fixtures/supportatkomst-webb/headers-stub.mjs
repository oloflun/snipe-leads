// next/headers: cookien som testet satt (globalThis.__kakor).
export async function cookies() {
  const kakor = globalThis.__kakor ?? {};
  return {
    get: (namn) => (namn in kakor ? { name: namn, value: kakor[namn] } : undefined),
    set: (namn, varde) => {
      kakor[namn] = typeof varde === "object" ? varde.value : varde;
    },
    delete: (namn) => {
      delete kakor[namn];
    }
  };
}
export async function headers() {
  return new Headers();
}
