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
 */

export type Ytalage = { yta?: Yta; error?: string; migrationSaknas?: boolean };

/** 42883 är Postgres `undefined_function`: migration 169 är inte körd i miljön. */
function saknarMigration(error: unknown): boolean {
  const fel = error as { code?: string; message?: string } | null;
  if (fel?.code === "42883") return true;
  return /(set_workspace_yta|admin_workspace_yta)\b.*does not exist/i.test(fel?.message ?? "");
}

function felText(error: unknown): string {
  if (saknarMigration(error)) {
    return "Läget kan inte läsas eller sparas: databasfunktionerna från migration 169 (db/migrations/20261129090000_169_workspace_yta.sql) finns inte i den här miljön.";
  }
  const text = (error as Error)?.message ?? "";
  if (text.includes("arbetsytan finns inte")) {
    return "Kunden har ingen arbetsyta kopplad till sig, eller så saknas behörighet.";
  }
  return text || "Läget kunde inte sparas.";
}

export async function hamtaYta(tenantId: string): Promise<Ytalage> {
  if (!crmForKunder()) return { error: "Växlingen till Snajp CRM är avstängd i den här miljön (CRM_FOR_KUNDER)." };
  const admin = await getPlatformAdmin();
  if (!admin) return { error: "Bara plattformsadmin kan se läget." };
  try {
    const rader = await sqlAsUser<{ admin_workspace_yta: string }>(admin.userId, "select public.admin_workspace_yta($1::uuid)", [tenantId]);
    const yta = rader[0]?.admin_workspace_yta;
    return { yta: arYta(yta) ? yta : "klassisk" };
  } catch (error) {
    return { error: felText(error), migrationSaknas: saknarMigration(error) };
  }
}

export async function sattYta(tenantId: string, yta: string): Promise<Ytalage> {
  if (!crmForKunder()) return { error: "Växlingen till Snajp CRM är avstängd i den här miljön (CRM_FOR_KUNDER)." };
  const admin = await getPlatformAdmin();
  if (!admin) return { error: "Bara plattformsadmin kan flytta en kund." };
  if (!arYta(yta)) return { error: `Okänt läge: ${yta}.` };
  let skrivet: string | undefined;
  try {
    const rader = await sqlAsUser<{ set_workspace_yta: string }>(admin.userId, "select public.set_workspace_yta($1::uuid, $2::text)", [tenantId, yta]);
    skrivet = rader[0]?.set_workspace_yta;
  } catch (error) {
    return { error: felText(error), migrationSaknas: saknarMigration(error) };
  }
  // Läget avgör kundens layout och omdirigeringar, renderade på servern.
  revalidatePath("/", "layout");
  // Läses tillbaka ur svaret, inte ur det som skickades (samma regel som tillagg.ts).
  return { yta: arYta(skrivet) ? skrivet : "klassisk" };
}
