/**
 * Förhandsvisningens svar för Paket och avtal (steg 5.16), i adminproxyns och dagens
 * server actions form:
 *
 * - `GET /api/admin/tenants` → `{ tenants }` (list_tenants_with_stats med status, products,
 *   avtal_signerat och trial_slut). Svarar bara på sidan `/admin/paket`, så att
 *   Admin-översiktens svar (svar/admin.ts) står orörda.
 * - Källan `FORHANDS_PAKETKALLA` i `lib/actions/paket.ts`, `tillagg.ts` och `kundstatus.ts`
 *   form: paketbytet, tilläggen och kontoläget ändrar den påhittade datan, och listan läses
 *   om efteråt, så att flödet går att följa (byta, ångra, pausa, öppna igen).
 *
 * Lägen i adressen: `?paket=tom` (inga kunder), `?paket=fel` (proxyn svarar 503, som när
 * master-nyckeln saknas) och `?paket=migration` (migration 063 och 080 saknas: tilläggen
 * går inte att läsa och paketet inte att byta).
 *
 * Exempel: alla bolag är påhittade, märkta som exempel här och bara här.
 */
import type { AddonKey } from "@/lib/addons";
import type { Kontolage, Paketkalla } from "@/lib/crm/adminpaket";
import { KVITTO_TILLAGG, PRODUKTER_FOR_PAKET, arPaketId } from "@/lib/pricing";

const nu = Date.now();
const dagar = (n: number) => new Date(nu + n * 86_400_000).toISOString().slice(0, 10);
const M = 1_000_000;

type Kund = {
  id: string;
  slug: string;
  name: string;
  status: Kontolage;
  products: string[] | null;
  addons: AddonKey[];
  avtal_signerat: string | null;
  trial_slut: string | null;
  /** Arbetsytans namn när det skiljer sig från kundens (app/tenants/arbetsytekoppling.py). */
  arbetsyta?: string;
  /** En föräldralös kopia: arbetsytan ligger under den här kunden. */
  kopiaAv?: number;
};

const id = (n: number) => `00000000-0000-4000-a000-0000000000${String(n).padStart(2, "0")}`;

const KUNDER: Kund[] = [
  { id: id(1), slug: "exempelbolaget", name: "Exempelbolaget AB", status: "aktiv", products: ["leads", "support"], addons: ["crm", "leadlists"], avtal_signerat: dagar(-210), trial_slut: null, arbetsyta: "Exempelbolagets arbetsyta" },
  // Som Antons fall 2026-12-04: en kopia med arbetsytans namn men utan arbetsyta.
  { id: id(10), slug: "kund-0a1b2c3d", name: "Exempelbolagets arbetsyta", status: "aktiv", products: null, addons: [], avtal_signerat: null, trial_slut: null, kopiaAv: 1 },
  { id: id(2), slug: "provhandeln", name: "Provhandeln i Norr AB", status: "aktiv", products: ["support", "bookkeeping"], addons: ["inbox", "kb_autoingest"], avtal_signerat: dagar(-120), trial_slut: null },
  { id: id(3), slug: "latsasbygg", name: "Låtsasbygg AB", status: "aktiv", products: ["leads"], addons: [], avtal_signerat: null, trial_slut: dagar(24) },
  { id: id(4), slug: "fiktiva-fastigheter", name: "Fiktiva Fastigheter AB", status: "pausad", products: ["leads"], addons: ["leadlists"], avtal_signerat: dagar(-300), trial_slut: null },
  { id: id(5), slug: "pahittade-partners", name: "Påhittade Partners HB", status: "aktiv", products: ["bookkeeping"], addons: [], avtal_signerat: null, trial_slut: dagar(-3) },
  { id: id(6), slug: "skissforetaget", name: "Skissföretaget AB", status: "aktiv", products: null, addons: [], avtal_signerat: null, trial_slut: null },
  { id: id(7), slug: "exempelverkstaden", name: "Exempelverkstaden AB", status: "aktiv", products: ["support"], addons: ["multilang"], avtal_signerat: dagar(-40), trial_slut: null },
  { id: id(8), slug: "testkund-exempel", name: "Testarbetsyta Exempel", status: "aktiv", products: ["leads"], addons: [], avtal_signerat: null, trial_slut: null },
  { id: id(9), slug: "mockupmedia", name: "Mockupmedia AB", status: "avstangd", products: ["support"], addons: [], avtal_signerat: dagar(-400), trial_slut: null }
];

function lage(): string | null {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("paket");
}

const vanta = <T>(svar: () => T, ms = 450) => new Promise<T>((r) => setTimeout(() => r(svar()), ms));

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Raden som backendens list_tenants_with_stats ger den (aktivitetstalen behövs inte här men står med). */
const rad = (k: Kund) => ({
  id: k.id,
  slug: k.slug,
  name: k.name,
  status: k.status,
  active: k.status === "aktiv",
  products: k.products ? [...k.products] : null,
  tickets: 0,
  escalated: 0,
  runs: 0,
  test_runs: 0,
  tokens_in: 2 * M,
  tokens_out: M,
  errors: 0,
  last_activity: null,
  avtal_signerat: k.avtal_signerat,
  trial_slut: k.trial_slut,
  arbetsyta: k.products ? (k.arbetsyta ?? k.name) : null,
  arbetsytans_kund: k.kopiaAv
    ? { id: id(k.kopiaAv), namn: KUNDER.find((x) => x.id === id(k.kopiaAv!))?.name ?? "", arbetsyta: k.name }
    : null
});

/** Svarar på kundlistan på sidan Paket och avtal, och `null` för allt annat. */
export function svaraAdminPaket(url: URL, init?: RequestInit): Promise<Response> | null {
  if (typeof window === "undefined" || !window.location.pathname.includes("/admin/paket")) return null;
  if ((init?.method ?? "GET").toUpperCase() !== "GET" || url.pathname !== "/api/admin/tenants") return null;
  const l = lage();
  if (l === "fel") {
    return vanta(() => json({ error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false }, 503), 300);
  }
  return vanta(() => json({ tenants: l === "tom" ? [] : KUNDER.map(rad) }), 300);
}

const MIGRATION_080 =
  "Paketet kan inte bytas: databasfunktionen från migration 080 (db/migrations/20261001090000_080_paket_admin.sql) finns inte i den här miljön. Kör `python scripts/railway_migrate.py --env development --apply` (eller --env main) och ladda om sidan.";
const MIGRATION_063 =
  "Tilläggen kan inte läsas eller sparas: databasfunktionerna från migration 063 (db/migrations/063_workspace_addons_admin.sql) finns inte i den här miljön. Kör `python scripts/railway_migrate.py --env development --apply` (eller --env main) och ladda om sidan.";

const kund = (tenantId: string) => KUNDER.find((k) => k.id === tenantId);

/** Paketen, tilläggen och kontoläget ur minnet, i samma form som dagens server actions. */
export const FORHANDS_PAKETKALLA: Paketkalla = {
  async bytPaket(tenantId, paketId, kvittotillagg) {
    return vanta(() => {
      if (lage() === "migration") return { success: false, error: MIGRATION_080, migrationSaknas: true };
      const k = kund(tenantId);
      if (!k || !k.products) return { success: false, error: "Kunden har ingen arbetsyta kopplad till sig, eller så saknas behörighet." };
      if (!arPaketId(paketId)) return { success: false, error: `Okänt paket: ${paketId}.` };
      const paket: string[] = [...PRODUKTER_FOR_PAKET[paketId]];
      if (kvittotillagg && !paket.includes(KVITTO_TILLAGG.kraver)) return { success: false, error: "Kvittohanteraren är ett tillägg till Support. Välj ett paket med Support först." };
      k.products = kvittotillagg ? [...paket, KVITTO_TILLAGG.produkt] : paket;
      return { success: true, products: [...k.products] };
    }, 700);
  },
  async hamtaTillagg(tenantId) {
    return vanta(() => {
      if (lage() === "migration") return { error: MIGRATION_063, migrationSaknas: true };
      const k = kund(tenantId);
      // Som databasfunktionen: en kund utan arbetsyta har inga tillägg att läsa.
      if (!k || !k.products) return { error: "Kunden har ingen arbetsyta kopplad till sig, eller så saknas behörighet." };
      return { addons: [...k.addons] };
    }, 500);
  },
  async sattTillagg(tenantId, addons) {
    return vanta(() => {
      const k = kund(tenantId);
      if (!k) return { success: false, error: "Kunden har ingen arbetsyta kopplad till sig, eller så saknas behörighet." };
      k.addons = addons as AddonKey[];
      return { success: true, addons: [...k.addons] };
    }, 600);
  },
  async sattStatus(tenantId, status, orsak) {
    return vanta(() => {
      const k = kund(tenantId);
      if (!k) return { error: "Backenden svarade 404." };
      if (status !== "aktiv" && !orsak.trim()) return { error: "Orsaken saknas." };
      k.status = status;
      return { status, active: status === "aktiv" };
    }, 700);
  }
};
