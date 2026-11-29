"use server";

import { revalidatePath } from "next/cache";

import { getPlatformAdmin } from "@/lib/auth/admin";
import { sqlAsUser } from "@/lib/db";
import { arYta, crmForKunder, type Yta } from "@/lib/vaxling";

/**
 * Växlingen per arbetsyta (steg 6.1, punkt X-13): plattformsadminen flyttar en
 * kund mellan dagens arbetsyta och Snajp CRM, utan deploy och utan att andra kunder
 * påverkas. Samma form som tillagg.ts: grinden står i varje funktion, och
 * databasfunktionerna ur migration 169 grindar dessutom själva på platform_admins.
 *
 * Läget gör bara något när CRM_FOR_KUNDER=1 (lib/vaxling.ts). Med flaggan av svarar
 * båda funktionerna att växlingen är avstängd, och knappen visas inte.
 *
 * Felen svaras som en kod, inte som text: gränssnittet skriver texten på
 * användarens språk (components/admin/Ytavaljare.tsx: `YTAFEL`).
 */

/**
 * Varför läget inte kunde läsas eller sparas.
 * - `avstangd`: CRM_FOR_KUNDER är av i miljön.
 * - `behorighet`: den inloggade är inte plattformsadmin.
 * - `okantLage`: läget var varken `crm` eller `klassisk`.
 * - `migrationSaknas`: databasfunktionerna ur migration 169 finns inte i miljön.
 * - `saknas`: kunden har ingen arbetsyta, eller databasen nekade.
 * - `okant`: något annat; databasens text loggas på servern.
 */
export type Ytafel = "avstangd" | "behorighet" | "okantLage" | "migrationSaknas" | "saknas" | "okant";

export type Ytalage = { yta?: Yta; fel?: Ytafel };

/** 42883 är Postgres `undefined_function`: migration 169 är inte körd i miljön. */
function saknarMigration(error: unknown): boolean {
  const fel = error as { code?: string; message?: string } | null;
  if (fel?.code === "42883") return true;
  return /(set_workspace_yta|admin_workspace_yta)\b.*does not exist/i.test(fel?.message ?? "");
}

/** Databasens undantag (migration 169) som en kod. */
function felkod(error: unknown): Ytafel {
  if (saknarMigration(error)) return "migrationSaknas";
  const text = (error as Error)?.message ?? "";
  if (text.includes("arbetsytan finns inte")) return "saknas";
  if (text.includes("ingen inloggad användare")) return "behorighet";
  if (text.includes("okänt läge")) return "okantLage";
  console.error("[yta] läget kunde inte läsas eller sparas", text);
  return "okant";
}

export async function hamtaYta(tenantId: string): Promise<Ytalage> {
  if (!crmForKunder()) return { fel: "avstangd" };
  const admin = await getPlatformAdmin();
  if (!admin) return { fel: "behorighet" };
  try {
    const rader = await sqlAsUser<{ admin_workspace_yta: string }>(admin.userId, "select public.admin_workspace_yta($1::uuid)", [tenantId]);
    const yta = rader[0]?.admin_workspace_yta;
    return { yta: arYta(yta) ? yta : "klassisk" };
  } catch (error) {
    return { fel: felkod(error) };
  }
}

export async function sattYta(tenantId: string, yta: string): Promise<Ytalage> {
  if (!crmForKunder()) return { fel: "avstangd" };
  const admin = await getPlatformAdmin();
  if (!admin) return { fel: "behorighet" };
  if (!arYta(yta)) return { fel: "okantLage" };
  let skrivet: string | undefined;
  try {
    const rader = await sqlAsUser<{ set_workspace_yta: string }>(admin.userId, "select public.set_workspace_yta($1::uuid, $2::text)", [tenantId, yta]);
    skrivet = rader[0]?.set_workspace_yta;
  } catch (error) {
    return { fel: felkod(error) };
  }
  // Läget avgör kundens layout och omdirigeringar, renderade på servern.
  revalidatePath("/", "layout");
  // Läses tillbaka ur svaret, inte ur det som skickades (samma regel som tillagg.ts).
  return { yta: arYta(skrivet) ? skrivet : "klassisk" };
}
