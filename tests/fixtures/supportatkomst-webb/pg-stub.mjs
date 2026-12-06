// pg: databasen. Varje fråga skrivs i globalThis.__fragor och besvaras av
// globalThis.__svara(text, params) (rader), annars med noll rader.
export class Pool {
  async connect() {
    return {
      query: async (text, params = []) => this.query(text, params),
      release: () => undefined
    };
  }
  async query(text, params = []) {
    (globalThis.__fragor ??= []).push({ text, params });
    const rader = globalThis.__svara ? await globalThis.__svara(text, params) : [];
    return { rows: rader ?? [] };
  }
}
export default { Pool };
