import { AdminLoggVy } from "@/components/crm/app/admin/logg/AdminLoggVy";

/**
 * Logg (steg 5.16, AD-080 till AD-094, AD-130, AD-131, KV-172, LK-134): Körningar,
 * Händelser, Testkörningar och Kostnad, med `?flik=` i adressen. Bara plattformsadmin:
 * grinden står i ../layout.tsx. Vyn hämtar själv genom adminproxyn.
 */
export default function Page() {
  return <AdminLoggVy />;
}
