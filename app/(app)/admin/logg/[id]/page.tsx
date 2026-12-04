import { KorningsparVy } from "@/components/crm/app/admin/logg/KorningsparVy";

/**
 * En körnings stegspår (steg 5.16, AD-084): stegen i ordning med utfall, grindar och
 * var körningen stannade. Bara plattformsadmin: grinden står i ../../layout.tsx.
 */
export default async function Page({ params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <KorningsparVy id={decodeURIComponent(id)} />;
}
