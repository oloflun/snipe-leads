/**
 * Paketflikens vägar till servern (steg 5.16): SAMMA server actions som dagens
 * `/admin/paket`, inga nya ändpunkter och ingen väg genom kundproxyn. Vyn tar källan
 * som ett värde, så att förhandsvisningen kan svara ur minnet med exakt samma form
 * (som Plattformens, lib/crm/plattformkalla.ts).
 *
 * Grinden sitter i varje action, inte i vyn:
 * - `bytPaket` (lib/actions/paket.ts) frågar `getPlatformAdmin()` och skriver genom
 *   `admin_set_workspace_products` (migration 080), som själv grindar på platform_admins.
 * - `hamtaTillagg`, `sattTillagg` (lib/actions/tillagg.ts) likadant, genom
 *   `admin_workspace_addons` och `set_workspace_addons` (migration 063).
 * - `sattKundStatus` (lib/actions/kundstatus.ts) frågar `getPlatformAdmin()` och kräver
 *   master-nyckeln; backendens `PUT /api/admin/tenants/{id}/status` kräver den själv.
 */
import { bytPaket } from "@/lib/actions/paket";
import { hamtaTillagg, sattTillagg } from "@/lib/actions/tillagg";
import { sattKundStatus } from "@/lib/actions/kundstatus";
import type { Paketkalla } from "@/lib/crm/adminpaket";

export const PAKETKALLA: Paketkalla = {
  bytPaket,
  hamtaTillagg,
  sattTillagg,
  sattStatus: sattKundStatus
};
