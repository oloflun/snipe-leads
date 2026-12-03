import { AdminPaketVy } from "@/components/crm/app/admin/paket/AdminPaketVy";

/**
 * Paket och avtal (steg 5.16, AD-100 till AD-105, IN-094, IN-095, KV-171). Bara
 * plattformsadmin: grinden står i ../layout.tsx. Vyn hämtar själv genom adminproxyn
 * (`/api/admin/tenants`) och skriver genom dagens server actions
 * (lib/crm/adminpaketkalla.ts), som var och en kräver plattformsadmin.
 */
export default function Page() {
  return <AdminPaketVy />;
}
