import { ProduktVy } from "@/components/crm/app/iris/ProduktVy";

export default async function Page({ params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <ProduktVy key={id} id={decodeURIComponent(id)} />;
}
