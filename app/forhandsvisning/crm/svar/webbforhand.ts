/**
 * Webbplatsbedömningen i förhandsvisningen: påhittad data och reglerna för att visa den.
 *
 * HEMLIG (CLAUDE.md, Antons beslut 2026-10-08): bedömningen syns bara för
 * plattformsadmin och webbyråkunderna. Därför bor den i en egen modul som
 * Forhandsvisning.tsx hämtar med en dynamisk import, och BARA när sidan inte är den
 * publika demon (/demo). Demons kod bär varken datan, gradgränserna eller
 * veckolistan (lib/crm/publikdemo.test.ts fäller om orden står i en fil demon
 * importerar statiskt). Modulen fyller registret i svar/forhandstillagg.ts; där
 * svarar svarsfilerna utan att veta vad fälten är.
 *
 * Grindarna, som förut: Iris leads bär `webbrevision` (och prospektet `webbniva`)
 * bara med `?webb=1` i sidans adress, som hos en webbyrå. Listorna visar
 * webbpoolens veckolista, och `?bedomning=dold` tar bort `webbniva` och
 * `webbrevision` ur raderna, som när backenden (webbpool.dolj) döljer bedömningen
 * för en kund. `lan` och veckolistans `signal_detalj` står kvar, precis som i
 * backenden: det är gränssnittet som inte får visa dem då. Varje svar prövar
 * dessutom att sidan inte är den publika demon.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Lista, Listrad } from "@/lib/crm/iris/listor";
import { FORHANDSTILLAGG } from "./forhandstillagg";
import { RADER } from "./iris";
import { BOLAG } from "./iris-utkast";
import { forhandsrad, laggForhandslista, lid } from "./listor";

type Webbrevision = { modernitet: number; brister: string[]; layout_era: string; pagespeed: { mobil: { prestanda: number; lcp_s: number } } };

const BRISTER = ["Liten text i menyn", "Ingen mobilanpassning", "Bilderna laddar långsamt", "Kontaktuppgifter syns inte på startsidan", "Föråldrad layout med tabeller"];

const iDemon = () => typeof window === "undefined" || arPublikDemo(window.location.pathname);
const fraga = (nyckel: string) => (typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get(nyckel));
/** Iris leads bär bedömningen bara med `?webb=1`, och aldrig i den publika demon. */
const webbSynlig = () => !iDemon() && fraga("webb") === "1";

function webbniva(modernitet: number): string {
  return modernitet <= 2 ? "akut" : modernitet <= 5 ? "dalig" : modernitet <= 8 ? "bra" : "mycket_bra";
}

/** Bedömningen per Iris-lead (förhandsvisningens fasta bolag i svar/iris.ts), på id:t. */
const PER_LEAD = new Map<string, Webbrevision>();

let installerad = false;

/** Fyller registret och lägger webbpoolens veckolista. En gång, och aldrig i den publika demon. */
export function installera(): void {
  if (installerad || iDemon()) return;
  installerad = true;

  BOLAG.forEach((_, i) => {
    const r = RADER[i];
    if (!r || !r.website) return;
    PER_LEAD.set(r.id, {
      modernitet: 1 + ((i * 3) % 10),
      brister: [BRISTER[i % BRISTER.length]],
      layout_era: i % 2 ? "tabeller" : "tidig responsiv",
      pagespeed: { mobil: { prestanda: 30 + ((i * 13) % 60), lcp_s: 2 + ((i * 7) % 60) / 10 } }
    });
  });

  // Webbpoolens veckolista: bara den här bär bedömningen. De två sista har nivåerna utan etikett som
  // backenden också skriver (webbpool.py): `okand` (gick inte att bedöma) och `avvecklad` (skälet i platshallare).
  laggForhandslista(
    { id: lid(4), titel: "Webbleads vecka 47, 2026", antal: 200, status: "klar", kalla: "webbpool", created_at: new Date(Date.now() - 50 * 36e5).toISOString(), completed_at: new Date(Date.now() - 50 * 36e5).toISOString() },
    Array.from({ length: 10 }, (_, i) => {
      const niva = (["akut", "dalig", "akut", "dalig", "mycket_bra", "akut", "dalig", "dalig", "okand", "avvecklad"] as const)[i];
      const m = [2, 4, 1, 5, 9, 2, 3, 4, null, null][i];
      const brist = ["Parkerad domän", "Ingen mobilanpassning", "Sidan svarar inte", "Föråldrad layout", "Tydlig och snabb", "Under konstruktion", "Långsam laddning, 7,8 s", "Saknar kontaktsida", null, null][i];
      const platshallare = i === 0 ? "Parkerad domän" : niva === "avvecklad" ? "Under avveckling" : null;
      const etikett = ({ akut: "Akut", dalig: "Dålig", mycket_bra: "Inspiration", bra: "Bra" } as Record<string, string>)[niva];
      return forhandsrad(i + 9, {
        source_name: "webbpool",
        source_url: null,
        contact_name: null,
        contact_role: null,
        contact_email: null,
        contact_phone: null,
        contact_level: null,
        signal: null,
        signal_detalj: [etikett, m != null ? `modernitet ${m}/10` : null, platshallare ?? brist].filter(Boolean).join(" · ") || null,
        webbniva: niva,
        webbrevision: { modernitet: m, brister: brist ? [brist] : [], platshallare },
        lan: i % 3 === 0 ? "hallands-lan" : "vastra-gotalands-lan"
      } as Partial<Listrad>);
    })
  );

  FORHANDSTILLAGG.listrad = (id) => {
    const w = PER_LEAD.get(id);
    return webbSynlig() && w ? { webbrevision: { modernitet: w.modernitet, brister: w.brister.slice(0, 1) } } : null;
  };
  FORHANDSTILLAGG.prospekt = (id) => {
    const w = PER_LEAD.get(id);
    return webbSynlig() && w ? { webbrevision: w, webbniva: webbniva(w.modernitet) } : null;
  };
  FORHANDSTILLAGG.rensa = <T extends object>(rad: T): T => {
    // `lan` står kvar, som i backenden; kopian till säljlistan tar bort den själv (svar/listor.ts).
    const { webbniva: _n, webbrevision: _r, ...kvar } = rad as T & { webbniva?: unknown; webbrevision?: unknown };
    void _n;
    void _r;
    return kvar as T;
  };
  FORHANDSTILLAGG.dold = () => iDemon() || fraga("bedomning") === "dold";
  FORHANDSTILLAGG.listaSyns = (lista: Lista) => !iDemon() || lista.kalla !== "webbpool";
}
