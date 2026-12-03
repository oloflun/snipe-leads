import { AdminOversiktVy } from "@/components/crm/app/admin/AdminOversiktVy";
import { getWorkspaceContext } from "@/lib/workspace";

export const dynamic = "force-dynamic";

/**
 * Admin-översikten (steg 5.14, AD-020 till AD-027). Bara plattformsadmin: grinden står i
 * layout.tsx bredvid. Vyn hämtar själv genom adminproxyn (`/api/admin/tenants`, `/events`,
 * `/plattformsarenden`, `/tenants/{id}/demolank`), så att samma vy går att visa i
 * förhandsvisningen. Servern lämnar bara adminens egen arbetsyta (tenant-id och slug), så att
 * demolänken utan kundbesök visar den.
 */
export default async function Page() {
  const egen = (await getWorkspaceContext())?.workspace;
  return <AdminOversiktVy egen={{ id: egen?.ss_tenant_id ?? null, slug: egen?.slug ?? null }} />;
}
