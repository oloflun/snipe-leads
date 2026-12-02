import { KunderVy } from "@/components/crm/app/admin/kunder/KunderVy";

/**
 * Kunder (steg 5.15, AD-030 till AD-036). Bara plattformsadmin: grinden står i
 * `app/crm/admin/layout.tsx`. Vyn hämtar själv genom adminproxyn (`/api/admin/tenants`),
 * så att samma vy går att visa i förhandsvisningen.
 */
export default function Page() {
  return <KunderVy />;
}
