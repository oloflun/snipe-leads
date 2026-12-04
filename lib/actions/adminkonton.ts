"use server";

import { getPlatformAdmin } from "@/lib/auth/admin";
import { sql, sqlAsUser } from "@/lib/db";
import { appBasUrl } from "@/lib/mail";
import { RESET_TOKEN_GILTIG_MINUTER, nyResetToken } from "@/lib/reset-token";

/**
 * En kunds inloggningar i adminpanelen (Anton 2026-12-04: "Jag MÅSTE kunna lösa detta från
 * Adminpanelen och ha lite kontroll över sådana bitar för att HJÄLPA kunder"). Fallet: en
 * testarbetsyta utan lösenord och utan riktig e-post, som ingen kunde logga in i.
 *
 * Tre saker, alla bara för plattformsadmin (`getPlatformAdmin()` i varje action):
 *
 * - Se arbetsytans konton: e-post, roll, om lösenord finns.
 * - Ändra ett kontos inloggningsmejl, så att en riktig adress kopplas in.
 * - Skapa en engångslänk för att sätta lösenord (samma token och sida som Glömt lösenord,
 *   `/auth/reset`, 60 minuter). Länken visas för admin, som öppnar den själv eller skickar den.
 *   Ingen sätter ett lösenord åt kunden här, och inget lösenord passerar adminpanelen.
 *
 * Skydd: kontot måste höra till kundens arbetsyta (`workspaces.ss_tenant_id`), och en
 * plattformsadmins konto rörs aldrig härifrån: annars kunde en admin ta över en annan admins
 * inloggning. Varje ändring loggas i serverloggen med adminens och kontots id, utan adresser.
 *
 * Mejlbytet går genom databasfunktionen `admin_byt_inloggningsmejl` (migration 185), inte genom en
 * egen UPDATE: webbens roll får inte skriva `email` i `auth.users` (126), och funktionen prövar
 * samma skydd en gång till i databasen, med adminens identitet satt i transaktionen.
 */

export type Konto = {
  id: string;
  email: string | null;
  namn: string | null;
  roll: string | null;
  harLosenord: boolean;
  bekraftad: boolean;
  plattformsadmin: boolean;
  skapad: string | null;
};

const EPOST = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

async function kontonFor(tenantId: string): Promise<Konto[]> {
  const rader = await sql<{
    id: string;
    email: string | null;
    full_name: string | null;
    role: string | null;
    har_losenord: boolean;
    bekraftad: boolean;
    plattformsadmin: boolean;
    created_at: string | null;
  }>(
    `select u.id, u.email, p.full_name, p.role,
            coalesce(u.encrypted_password, '') <> '' as har_losenord,
            u.email_confirmed_at is not null as bekraftad,
            exists (select 1 from public.platform_admins a where a.user_id = u.id) as plattformsadmin,
            u.created_at::text as created_at
       from public.workspaces w
       join public.profiles p on p.workspace_id = w.id
       join auth.users u on u.id = p.id
      where w.ss_tenant_id = $1::uuid
      order by u.created_at`,
    [tenantId]
  );
  return rader.map((r) => ({
    id: r.id,
    email: r.email,
    namn: r.full_name,
    roll: r.role,
    harLosenord: r.har_losenord,
    bekraftad: r.bekraftad,
    plattformsadmin: r.plattformsadmin,
    skapad: r.created_at
  }));
}

/** Kontot, om det hör till kundens arbetsyta och inte är en plattformsadmin. Annars ett fel. */
async function kontoAttAndra(tenantId: string, userId: string): Promise<{ konto?: Konto; error?: string }> {
  const konto = (await kontonFor(tenantId)).find((k) => k.id === userId);
  if (!konto) return { error: "Kontot hör inte till den här kundens arbetsyta." };
  if (konto.plattformsadmin) return { error: "Ett plattformsadmins konto ändras inte härifrån." };
  return { konto };
}

/** Skälen `admin_byt_inloggningsmejl` (migration 185) svarar med när adressen inte byts. */
const MEJLBYTE_NEKAT: Record<string, string> = {
  ej_admin: "Bara plattformsadmin kan ändra en inloggning.",
  ogiltig: "Det är ingen giltig e-postadress.",
  inte_kundens: "Kontot hör inte till den här kundens arbetsyta.",
  plattformsadmin: "Ett plattformsadmins konto ändras inte härifrån.",
  upptagen: "Adressen används redan av ett annat konto."
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function hamtaKonton(tenantId: string): Promise<{ konton?: Konto[]; error?: string }> {
  const admin = await getPlatformAdmin();
  if (!admin) return { error: "Bara plattformsadmin kan se kundens inloggningar." };
  if (!UUID.test(tenantId)) return { error: "Kunden finns inte." };
  try {
    return { konton: await kontonFor(tenantId) };
  } catch (orsak) {
    console.error("[adminkonton] kunde inte läsa kontona", orsak);
    return { error: "Inloggningarna gick inte att läsa." };
  }
}

export async function andraInloggningsmejl(tenantId: string, userId: string, epost: string): Promise<{ success: boolean; konto?: Konto; error?: string }> {
  const admin = await getPlatformAdmin();
  if (!admin) return { success: false, error: "Bara plattformsadmin kan ändra en inloggning." };
  if (!UUID.test(tenantId) || !UUID.test(userId)) return { success: false, error: "Kontot finns inte." };
  const ny = epost.trim().toLowerCase();
  if (!EPOST.test(ny) || ny.length > 254) return { success: false, error: "Det är ingen giltig e-postadress." };
  try {
    const { konto, error } = await kontoAttAndra(tenantId, userId);
    if (!konto) return { success: false, error };
    // Funktionen bekräftar adressen (admin har tagit emot den av kunden) och tar bort kontots äldre
    // återställningslänkar, som gick till den gamla adressen. Den svarar med skälet när den vägrar.
    const [svar] = await sqlAsUser<{ utfall: string }>(
      admin.userId,
      "select public.admin_byt_inloggningsmejl($1::uuid, $2::uuid, $3::text) as utfall",
      [tenantId, userId, ny]
    );
    if (svar?.utfall !== "ok") return { success: false, error: MEJLBYTE_NEKAT[svar?.utfall ?? ""] ?? "Adressen gick inte att spara." };
    console.info(`[adminkonton] admin ${admin.userId} ändrade inloggningsmejlet för konto ${userId}`);
    return { success: true, konto: { ...konto, email: ny, bekraftad: true } };
  } catch (orsak) {
    console.error("[adminkonton] kunde inte ändra inloggningsmejlet", orsak);
    return { success: false, error: "Adressen gick inte att spara." };
  }
}

export async function skapaLosenordslank(tenantId: string, userId: string): Promise<{ success: boolean; lank?: string; giltigMinuter?: number; error?: string }> {
  const admin = await getPlatformAdmin();
  if (!admin) return { success: false, error: "Bara plattformsadmin kan skapa en länk." };
  if (!UUID.test(tenantId) || !UUID.test(userId)) return { success: false, error: "Kontot finns inte." };
  try {
    const { konto, error } = await kontoAttAndra(tenantId, userId);
    if (!konto) return { success: false, error };
    const { token, hash } = nyResetToken();
    await sql("delete from public.password_reset_tokens where user_id = $1", [userId]);
    await sql(
      `insert into public.password_reset_tokens (user_id, token_hash, expires_at)
       values ($1, $2, now() + make_interval(mins => $3))`,
      [userId, hash, RESET_TOKEN_GILTIG_MINUTER]
    );
    console.info(`[adminkonton] admin ${admin.userId} skapade en lösenordslänk för konto ${userId}`);
    return { success: true, lank: `${appBasUrl()}/auth/reset?token=${token}`, giltigMinuter: RESET_TOKEN_GILTIG_MINUTER };
  } catch (orsak) {
    console.error("[adminkonton] kunde inte skapa länken", orsak);
    return { success: false, error: "Länken gick inte att skapa." };
  }
}
