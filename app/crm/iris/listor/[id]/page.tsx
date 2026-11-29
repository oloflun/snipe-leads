import { ListaVy } from "@/components/crm/app/iris/ListaVy";

/** En lista med sina bolag (steg 4.9). */
export default async function Page({ params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <ListaVy id={decodeURIComponent(id)} />;
}
