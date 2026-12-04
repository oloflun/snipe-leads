import { IrisOversiktVy } from "@/components/crm/app/iris/IrisOversiktVy";
import { ledGammalAdress, type Sokparametrar } from "@/lib/crm/omdirigering-server";

/**
 * Leads-översikten (steg 4.11). Samma adress som dagens Leads-sida, som styrde sina flikar
 * med `?vy=`, `?del=`, `?flik=` och `?lead=`: en sådan länk (ett mejl, en notis, ett
 * bokmärke) leds till rätt vy (lib/crm/omdirigering.ts: `leadsMal`). Utan dem visas översikten.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  await ledGammalAdress("/dashboard/leads", await searchParams, { bara: true });
  return <IrisOversiktVy />;
}
