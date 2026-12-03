import { KundVy } from "@/components/crm/app/admin/kunder/KundVy";

/**
 * En kunds sida (steg 5.15, AD-040 till AD-077) med flikarna i adressen (`?flik=`).
 * Bara plattformsadmin: grinden står i `app/(app)/admin/layout.tsx`. Adressen bär
 * tenantens UUID, som dagens `/admin/kunder/[id]`.
 */
export default async function Page({ params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <KundVy id={decodeURIComponent(id)} />;
}
