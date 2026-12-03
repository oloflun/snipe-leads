/**
 * Anropen för Kanaler och Integrationer i inställningarna (steg 5.4). Samma
 * ändpunkter som supportportalen (`support-webb/components/integrationer/`),
 * genom den inloggade proxyn `/api/snajp-support/...`: proxyn bär kundens nyckel
 * ur sessionen, svarar 403 på läsrollens skrivningar och märker kundbesökets
 * skrivningar som test (som `kanaler.py` och `integrationer.py` inte läser, se
 * `ratt` i lib/crm/kanaler.ts och lib/crm/integrationer.ts).
 *
 * Varje skrivning går genom inställningarnas skrivvakt (`installningsAnrop`,
 * INV-SEC-014). Webhookvägarna i `kanaler.py` är kanalernas egna och anropas
 * aldrig härifrån. Logiken utan gränssnitt står i kanaler.ts och integrationer.ts.
 */
import { CrmFel } from "@/lib/crm/api";
import { installningsAnrop } from "@/lib/crm/iris/installningar";
import type { Anslutning, Kanalprov, Kanalsvar } from "@/lib/crm/kanaler";
import type { Integration, Integrationssvar, Provsvar, Verktyg } from "@/lib/crm/integrationer";
import type { Localized } from "@/lib/i18n";

const id = (x: string) => encodeURIComponent(x);
const json = (kropp: unknown): RequestInit => ({ body: JSON.stringify(kropp) });

export const kanalanrop = {
  lista: () => installningsAnrop<Kanalsvar>("/kanaler"),
  skapa: (kropp: unknown) => installningsAnrop<Anslutning>("/kanaler", { method: "POST", ...json(kropp) }),
  andra: (a: string, kropp: unknown) => installningsAnrop<Anslutning>(`/kanaler/${id(a)}`, { method: "PATCH", ...json(kropp) }),
  taBort: (a: string) => installningsAnrop<{ borttagen?: boolean }>(`/kanaler/${id(a)}`, { method: "DELETE" }),
  prova: (a: string) => installningsAnrop<Kanalprov>(`/kanaler/${id(a)}/prova`, { method: "POST" })
};

export const integrationsanrop = {
  lista: () => installningsAnrop<Integrationssvar>("/integrationer"),
  skapa: (kropp: unknown) => installningsAnrop<Integration>("/integrationer", { method: "POST", ...json(kropp) }),
  andra: (i: string, kropp: unknown) => installningsAnrop<Integration>(`/integrationer/${id(i)}`, { method: "PATCH", ...json(kropp) }),
  taBort: (i: string) => installningsAnrop<{ borttagen?: boolean }>(`/integrationer/${id(i)}`, { method: "DELETE" }),
  verktyg: (i: string) => installningsAnrop<{ verktyg: Verktyg[] }>(`/integrationer/${id(i)}/verktyg`),
  prova: (i: string, kropp: { verktyg?: string; argument: Record<string, unknown>; kontext: Record<string, string>; tillat_skrivning: boolean }) =>
    installningsAnrop<Provsvar>(`/integrationer/${id(i)}/prova`, { method: "POST", ...json(kropp) })
};

/**
 * Felets text för den som tittar. Proxyns fel (läsroll, offline, sessionen) och
 * pydantics fältlista har redan sina två språk; backendens egna svenska meningar
 * går genom `oversatt` (kanalfel eller integrationsfel).
 */
export function felText(orsak: unknown, oversatt: (sv: string, status: number) => Localized): Localized {
  if (!(orsak instanceof CrmFel)) return { sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." };
  if (orsak.kod || orsak.falt.length > 0 || orsak.text.sv !== orsak.text.en) return orsak.text;
  return oversatt(orsak.text.sv, orsak.status);
}
